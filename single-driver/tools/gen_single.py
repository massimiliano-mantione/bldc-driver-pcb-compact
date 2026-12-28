#!/usr/bin/env python3
"""Generate the single-driver KiCad 10 project (one DRV8323S, one RP2350-Zero).

Reuses the symbol builder and the schematic writer of
../bldc-dual-driver/tools/gen_project.py, but writes its own library
(lib/single_driver.kicad_sym, lib/single_driver.pretty, lib/single_driver.3dshapes)
so this project does not depend on the dual-driver files at run time.

Outputs (relative to single-driver/):
  single_driver.kicad_pro / .kicad_sch   project and flat schematic
  sym-lib-table / fp-lib-table
  lib/single_driver.kicad_sym            symbols used here
  lib/single_driver.pretty/              footprints used here (+ RP2350-Zero)

Usage:  python3 tools/gen_single.py
"""

import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DUAL = os.path.join(os.path.dirname(ROOT), "bldc-dual-driver")
sys.path.insert(0, os.path.join(DUAL, "tools"))
import gen_project as G  # noqa: E402
from sexp import parse  # noqa: E402

LIB = "single_driver"
PROJECT = "single_driver"

# --------------------------------------------------------------------------
# RP2350-Zero (Waveshare) module
# --------------------------------------------------------------------------
# Pads numbered counter-clockwise from the top-left corner, top view, USB-C at
# the top: left column 1-9, bottom row 10-14 (left to right), right column
# 15-23 (bottom to top).  Pinout from Waveshare's RP2350-Zero pinout image
# (single-driver/docs/rp2350-zero-pins.png).
ZERO_PINS = ["5V", "GND", "3V3", "GP29", "GP28", "GP27", "GP26", "GP15", "GP14",
             "GP13", "GP12", "GP11", "GP10", "GP9",
             "GP8", "GP7", "GP6", "GP5", "GP4", "GP3", "GP2", "GP1", "GP0"]
# Geometry from Waveshare's dimensioned drawing (docs/rp2350-zero-dimensions.png):
# 18 x 23.5 mm board; side columns 15.24 mm apart (1.38 mm in from the edges),
# 2.54 mm pitch, the first pins (5V / GP0) 1.59 mm below the USB edge, so the
# last side pins (GP14 / GP8) are 1.59 mm above the bottom edge; the bottom row
# (GP13..GP9) on the same line, GP9 3.92 mm from the right edge.  Every pin is
# on a 2.54 mm grid: the module is mounted on 2.54 mm header pins.
ZERO_W, ZERO_H = 18.0, 23.5
ZERO_COL_X = 7.62
ZERO_ROW0_Y = -ZERO_H / 2 + 1.59
ZERO_BOT_Y = ZERO_ROW0_Y + 8 * 2.54
ZERO_PAD, ZERO_DRILL = 1.7, 1.0


def zero_pad_xy(n):
    """Pin n (1..23) -> (x, y) in footprint coordinates (USB-C at the top)."""
    if n <= 9:
        return -ZERO_COL_X, ZERO_ROW0_Y + (n - 1) * 2.54
    if n <= 14:
        return -5.08 + (n - 10) * 2.54, ZERO_BOT_Y
    return ZERO_COL_X, ZERO_ROW0_Y + (23 - n) * 2.54


def fp_rp2350_zero():
    w2, h2 = ZERO_W / 2, ZERO_H / 2
    s = G.fp_header("Waveshare_RP2350-Zero",
                    "Waveshare RP2350-Zero, 18 x 23.5 mm, on 2.54 mm header pins (through hole). Pins "
                    "counter-clockwise from top-left (USB-C on top), all on a 2.54 mm grid, from Waveshare's "
                    "dimensioned drawing. The module sits on the header spacer: parts under it must be low "
                    "(0402 / 0603); the courtyard covers only the pin rows",
                    "RP2350 RP2350A Waveshare Zero module header", "through_hole", -h2 - 1.6, h2 + 1.6)
    # no silkscreen: parts sit under the module; the outline is on F.Fab
    s += G.rect("F.Fab", -w2, -h2, w2, h2, 0.1)
    s += G.rect("F.Fab", -4.5, -h2 - 1.0, 4.5, -h2 + 6.5, 0.1)        # USB-C receptacle
    c = ZERO_PAD / 2 + 0.25
    x0, x1 = -ZERO_COL_X, ZERO_COL_X
    y0, y1 = ZERO_ROW0_Y, ZERO_BOT_Y
    s += G.rect("F.CrtYd", x0 - c, y0 - c, x0 + c, y1 + c, 0.05)        # left column
    s += G.rect("F.CrtYd", x1 - c, y0 - c, x1 + c, y1 + c, 0.05)        # right column
    s += G.rect("F.CrtYd", -5.08 - c, y1 - c, 5.08 + c, y1 + c, 0.05)  # bottom row (between the columns)
    s += ('  (fp_text user "USB" (at 0 %s 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
          % G._f(-h2 + 1.5))
    s += ('  (fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))\n')
    for n in range(1, 24):
        x, y = zero_pad_xy(n)
        shape = "rect" if n == 1 else "circle"
        s += ('  (pad "%d" thru_hole %s (at %s %s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask"))\n'
              % (n, shape, G._f(x), G._f(y), G._f(ZERO_PAD), G._f(ZERO_PAD), G._f(ZERO_DRILL)))
    s += ")\n"
    return s


def fp_flat_pad(name, w, l, nx, ny, descr):
    """Flat solder pad for a wire laid along it (wire along x): w (y) x l (x),
    copper and bare on both sides, joined by an nx x ny grid of 0.3 mm vias.
    Origin at the pad centre; the wire leaves toward -x."""
    s = G.fp_header(name, descr, "wire solder pad flat", "smd", -w / 2 - 1.0, w / 2 + 1.0)
    s = s.replace("(attr smd)", "(attr smd exclude_from_pos_files exclude_from_bom)")
    s += G.rect("F.Fab", -l / 2, -w / 2, l / 2, w / 2, 0.1)
    s += G.rect("F.CrtYd", -l / 2 - 0.25, -w / 2 - 0.25, l / 2 + 0.25, w / 2 + 0.25, 0.05)
    s += ('  (fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n')
    for side in ("F", "B"):
        s += ('  (pad "1" smd rect (at 0 0) (size %s %s) (layers "%s.Cu" "%s.Mask"))\n'
              % (G._f(l), G._f(w), side, side))
    px, py = (l - 1.6) / max(nx - 1, 1), (w - 1.6) / max(ny - 1, 1)
    for i in range(nx):
        for j in range(ny):
            x = -l / 2 + 0.8 + i * px
            y = -w / 2 + 0.8 + j * py
            s += ('  (pad "1" thru_hole circle (at %s %s) (size 0.6 0.6) (drill 0.3) (layers "*.Cu"))\n'
                  % (G._f(x), G._f(y)))
    s += ")\n"
    return s


PHASE_PAD = ("SolderPad_Flat_4.5x6mm", 4.5, 6.0, 4, 3,
             "Flat solder pad for a motor phase wire (1.5 mm^2 / 16 AWG laid along it), 4.5 x 6 mm, both "
             "sides, 12 vias. Meant to sit on a board tongue between two Edge.Cuts slots, so a heat-shrink "
             "sleeve can slide over the joint")
BATT_PAD = ("SolderPad_Flat_5x8mm", 5.0, 8.0, 6, 3,
            "Flat solder pad for the battery wire twisted with the EDF ESC lead (up to about 2.5 mm^2), "
            "5 x 8 mm, both sides, 18 vias. Meant to sit on a board tongue between two Edge.Cuts slots, so "
            "a heat-shrink sleeve can slide over the joint")


def zero_symbol():
    pin = {nm: (str(i + 1), nm) for i, nm in enumerate(ZERO_PINS)}

    def p(nm, et="bidirectional"):
        return (pin[nm][0], nm, et)
    left = [p(n) for n in ("GP29", "GP28", "GP27", "GP26", "GP15", "GP14")] + \
        [None, None, p("GND", "power_in")]
    right = [p("GP%d" % g) for g in range(0, 9)]
    top = [p("5V", "power_in"), None, p("3V3", "power_out")]
    bottom = [p("GP%d" % g) for g in (13, 12, 11, 10, 9)]
    s = G.ic_symbol("RP2350_Zero", "U", "RP2350-Zero", LIB + ":Waveshare_RP2350-Zero",
                    "https://www.waveshare.com/wiki/RP2350-Zero",
                    "Waveshare RP2350-Zero module (RP2350A), 18 x 23.5 mm, on 2.54 mm header pins. "
                    "GP16 drives the on-board WS2812; GP17-25 (bottom pads) unused",
                    left, right, top, bottom, width=20.32)
    G.set_prop(s, "LCSC", "")
    G.set_prop(s, "MPN", "Waveshare RP2350-Zero")
    return s


# --------------------------------------------------------------------------
# GPIO map
# --------------------------------------------------------------------------
GPIO = {
    0: "I2C_SDA", 1: "I2C_SCL",                 # I2C0 hw, LM75B
    2: "EDF_PWM",                               # PWM 1A / PIO (DShot)
    4: "DRV_ENABLE", 5: "DRV_nFAULT",
    6: "INHA", 7: "INHB", 8: "INHC",            # PWM 3A, 3B, 4A
    9: "ENC_CS", 10: "SPI_SCK", 11: "SPI_MOSI", 12: "SPI_MISO", 13: "DRV_nSCS",   # SPI1 hw
    14: "CAN_TX", 15: "CAN_RX",                 # PIO (can2040)
    26: "SOA", 27: "SOB", 28: "SOC", 29: "VBAT_SENSE",   # ADC0-3
}


def schematic():
    sh = G.Sheet(PROJECT + ".kicad_sch", "Single BLDC driver - DRV8323S + RP2350-Zero", "A3",
                 [("/" + G.ROOT_UUID, "")])

    # ---- MCU -------------------------------------------------------------
    nets = {}
    for i, nm in enumerate(ZERO_PINS):
        n = str(i + 1)
        if nm == "5V":
            nets[n] = "5V_MCU"
        elif nm == "GND":
            nets[n] = "GND"
        elif nm == "3V3":
            nets[n] = "+3V3"
        else:
            nets[n] = GPIO.get(int(nm[2:]), "NC")
    sh.place("RP2350_Zero", "U1", 76.2, 76.2, nets=nets,
             refpos=((90.17, 55.88, "left"), (90.17, 58.42, "left")))
    sh.text("RP2350-Zero GPIO map:\n"
            "GP6/7/8 INHA/B/C (PWM 3A, 3B, 4A), GP4 ENABLE, GP5 nFAULT\n"
            "SPI1: GP10 SCK, GP11 MOSI, GP12 MISO; GP13 DRV nSCS, GP9 encoder CS\n"
            "I2C0: GP0 SDA, GP1 SCL (LM75B).  CAN via PIO (can2040): GP14 TX, GP15 RX\n"
            "ADC: GP26 SOA, GP27 SOB, GP28 SOC, GP29 VBAT sense.\n"
            "GP2 EDF ESC signal (PWM slice 1A, or PIO for DShot).  GP3 spare.\n"
            "GP16 is the module's WS2812 LED; GP17-25 bottom pads unused.",
            40.64, 114.3)
    # 5 V in: external regulated 5 V -> D1 -> module 5 V pin.  The module ties
    # that pin straight to its USB VBUS (Waveshare schematic, no diode), so D1 is
    # a silicon diode, not a Schottky: it blocks USB -> J6, and its 0.7 V drop
    # keeps J6 below a live USB port's VBUS, so J6 doesn't feed the USB host
    sh.place("Conn_5V_XH2", "J6", 25.4, 152.4, nets={"1": "GND", "2": "+5V"}, value="5V IN")
    sh.place("1N4007W", "D1", 63.5, 147.32, rot=180, nets={"2": "+5V", "1": "5V_MCU"})
    sh.place("C", "C33", 83.82, 152.4, nets={"1": "+3V3", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.place("C", "C34", 96.52, 152.4, nets={"1": "5V_MCU", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.flag("+5V", 45.72, 137.16)
    sh.flag("5V_MCU", 106.68, 137.16)
    sh.flag("GND", 116.84, 137.16)
    sh.text("J6: clean regulated 5 V in (JST XH 2.5 mm, unlike the PH signal connectors): 1 GND, 2 +5V.\n"
            "The module's 5 V pin is its USB VBUS, with no diode in between. D1 (silicon, about 0.7 V)\n"
            "blocks USB from J6, and holds the module side below a live USB port's 4.75 V or more.\n"
            "+3V3 comes from the module's regulator: DRV VREF, LM75B, CAN, encoder, pull-ups.",
            20.32, 165.1)

    # pull-ups / pull-downs (placed next to the module)
    pulls = [
        ("R10", "+3V3", "SPI_MISO", "1.5k", "C25867"),
        ("R11", "+3V3", "DRV_nFAULT", "10k", "C25744"),
        ("R12", "DRV_ENABLE", "GND", "10k", "C25744"),
        ("R13", "+3V3", "I2C_SDA", "4.7k", "C25900"),
        ("R14", "+3V3", "I2C_SCL", "4.7k", "C25900"),
    ]
    for i, (ref, a, b, val, lcsc) in enumerate(pulls):
        sh.place("R", ref, 132.08 + i * 10.16, 38.1, nets={"1": a, "2": b}, value=val, props={"LCSC": lcsc})
    sh.text("R10: SDO pull-up (open drain, shared SPI bus)\n"
            "R11: nFAULT pull-up\n"
            "R12: keeps the driver disabled while the MCU boots\n"
            "R13/R14: I2C pull-ups (at the MCU)",
            127, 55.88)

    # VBAT sense divider (always on: about 150 uA from the battery)
    sh.place("R", "R15", 190.5, 38.1, nets={"1": "VBAT", "2": "VBAT_SENSE"}, value="100k 1%",
             props={"LCSC": "C25741"})
    sh.place("R", "R16", 203.2, 38.1, nets={"1": "VBAT_SENSE", "2": "GND"}, value="12k 1%",
             props={"LCSC": "C25752"})
    sh.place("C", "C32", 215.9, 38.1, nets={"1": "VBAT_SENSE", "2": "GND"}, value="100nF",
             props={"LCSC": "C1525"})
    sh.text("VBAT sense: 100k / 12k, full scale 30.8 V\n(16.8 V reads 1.80 V)", 187.96, 55.88)

    # ---- connectors ------------------------------------------------------
    sh.place("Conn_SPI_PH6", "J7", 25.4, 203.2,
             nets={"1": "+3V3", "2": "ENC_CS", "3": "SPI_SCK", "4": "SPI_MOSI", "5": "SPI_MISO",
                   "6": "GND"}, value="ENC (SPI)")
    sh.text("Angle sensor (JST PH 2 mm, 6p): 1 3V3, 2 CS, 3 SCK, 4 MOSI, 5 MISO, 6 GND.\n"
            "Shares SPI1 with the DRV8323S (mode 1); switch mode per device if needed.", 15.24, 220.98)
    sh.place("SN65HVD230", "U4", 81.28, 248.92,
             nets={"1": "CAN_TX", "4": "CAN_RX", "3": "+3V3", "2": "GND", "8": "GND", "5": "NC",
                   "6": "CANL", "7": "CANH"})
    sh.place("C", "C31", 63.5, 233.68, nets={"1": "+3V3", "2": "GND"}, value="100nF", props={"LCSC": "C1525"})
    sh.place("Conn_CAN_PH3", "J4", 132.08, 241.3, nets={"1": "CANH", "2": "CANL", "3": "GND"},
             value="CAN A")
    sh.place("Conn_CAN_PH3", "J5", 132.08, 266.7, nets={"1": "CANH", "2": "CANL", "3": "GND"},
             value="CAN B")
    sh.place("R", "R20", 106.68, 241.3, nets={"1": "CANH", "2": "CAN_TERM"}, value="120R",
             footprint="R_0805_2012Metric", props={"LCSC": "C17437", "MPN": "0805W8F1200T5E"})
    sh.place("SolderJumper_2_Open", "JP1", 106.68, 256.54, rot=90, nets={"1": "CAN_TERM", "2": "CANL"},
             value="TERM")
    sh.text("CAN: Rs = GND (high speed). J4/J5 (JST PH 2 mm, 3p) in parallel for daisy chaining.\n"
            "Close JP1 only on the bus end nodes (120R).", 55.88, 276.86)

    # battery: two flat solder pads on board tongues (right edge)
    sh.place("Conn_BattPad", "J10", 177.8, 241.3, nets={"1": "VBAT"}, value="BATT+",
             footprint=BATT_PAD[0])
    sh.place("Conn_BattPad", "J11", 177.8, 256.54, nets={"1": "GND"}, value="BATT-",
             footprint=BATT_PAD[0])
    sh.flag("VBAT", 193.04, 233.68)
    sh.place("CP", "C7", 203.2, 248.92, nets={"1": "VBAT", "2": "GND"}, value="100uF/35V",
             footprint="CP_Elec_6.3x7.7", props={"LCSC": "C46528106", "MPN": "118EC454"})
    sh.text("J10 / J11 battery (4S LiPo, 12.8-16.8 V): flat solder pads on board tongues, J10 '+', J11 '-'.\n"
            "The EDF ESC power leads are twisted into the battery wires before soldering.\n"
            "C7: bus damping, hybrid polymer, 35 mOhm, 2 A ripple (most ripple is on the bridge ceramics).\n"
            "No fuse or switch on the board: fuse the battery lead.", 170.18, 269.24)

    # EDF ESC / servo signal (servo-style 3-pin lead; ESC powered from the battery pads)
    sh.place("R", "R21", 226.06, 228.6, rot=90, nets={"1": "EDF_PWM", "2": "EDF_SIG"}, value="100R",
             props={"LCSC": "C25076"})
    sh.place("R", "R22", 248.92, 236.22, nets={"1": "EDF_SIG", "2": "GND"}, value="10k",
             props={"LCSC": "C25744"})
    sh.place("Conn_EDF", "J9", 266.7, 231.14, nets={"1": "EDF_SIG", "2": "+5V", "3": "GND"}, value="EDF ESC")
    sh.text("J9 EDF ESC / servo (2.54 mm header): 1 signal,\n"
            "2 +5V from J6, before D1 (servo supply; for an ESC with a BEC\n"
            "leave its middle pin unsoldered),\n"
            "3 GND. GP2 drives it (PWM 1A or PIO, e.g. DShot).\n"
            "R22 holds the line low while the MCU boots.", 220.98, 246.38)

    # ---- driver ----------------------------------------------------------
    drv = dict(zip(
        ["34", "35", "36", "37", "38", "39", "30", "31", "29", "28", "27", "26", "25", "23", "22", "21", "24", "33"],
        ["INHA", "~", "INHB", "~", "INHC", "~", "DRV_ENABLE", "GND", "DRV_nSCS", "SPI_SCK", "SPI_MOSI",
         "SPI_MISO", "DRV_nFAULT", "SOA", "SOB", "SOC", "+3V3", "DVDD"]))
    drv.update({"4": "~", "5": "~", "2": "CPH", "1": "CPL", "3": "VCP",
                "6": "GHA", "7": "SHA", "8": "GLA", "9": "SPA", "10": "SNA",
                "15": "GHB", "14": "SHB", "13": "GLB", "12": "SPB", "11": "SNB",
                "16": "GHC", "17": "SHC", "18": "GLC", "19": "SPC", "20": "SNC",
                "32": "GND", "40": "GND"})
    u = sh.place("DRV8323S", "U2", 254, 139.7, nets=drv)
    sh.tie([u["35"], u["37"], u["39"]], "+3V3", sh.dirs["35"], stub=7.62)
    sh.tie([u["4"], u["5"]], "VBAT", sh.dirs["4"], stub=5.08)
    sh.text("DRV8323S over SPI: PWM_MODE = 3x (INHx PWM, INLx tied high),\n"
            "CSA_GAIN = 20 V/V, VREF = 3V3. CAL is tied low: calibrate through\n"
            "the CSA_CAL_x bits instead.", 215.9, 190.5)
    caps = [
        ("C1", "CPH", "CPL", "47nF/50V", "C_0603_1608Metric", "C1622"),
        ("C2", "VBAT", "VCP", "1uF/25V", "C_0603_1608Metric", "C15849"),
        ("C3", "VBAT", "GND", "100nF/50V", "C_0402_1005Metric", "C307331"),
        ("C4", "VBAT", "GND", "10uF/50V X7R", "C_1206_3216Metric", "C89632"),
        ("C5", "+3V3", "GND", "100nF", "C_0402_1005Metric", "C1525"),
        ("C6", "DVDD", "GND", "1uF/25V", "C_0603_1608Metric", "C15849"),
    ]
    for i, (ref, a, b, val, fp, lcsc) in enumerate(caps):
        sh.place("C", ref, 220.98 + i * 12.7, 210.82, nets={"1": a, "2": b}, value=val, footprint=fp,
                 props={"LCSC": lcsc})

    # ---- half bridges ----------------------------------------------------
    for i, ph in enumerate("ABC"):
        x = 309.88 + i * 35.56
        hs, ls = 2 * i + 1, 2 * i + 2
        sh.place("AON7544", "Q%d" % hs, x, 63.5, nets={"1": "SH" + ph, "4": "~", "5": "VBAT"})
        g = sh.last_pos["4"]
        r = sh.place("R", "R%d" % hs, g[0] - 7.62, g[1], rot=90, nets={"1": "GH" + ph, "2": "~"},
                     value="10R", props={"LCSC": "C25077"})
        sh.wire(r["2"], g)
        sh.place("AON7544", "Q%d" % ls, x, 91.44, nets={"1": "SP" + ph, "4": "~", "5": "SH" + ph})
        g = sh.last_pos["4"]
        r = sh.place("R", "R%d" % ls, g[0] - 7.62, g[1], rot=90, nets={"1": "GL" + ph, "2": "~"},
                     value="10R", props={"LCSC": "C25077"})
        sh.wire(r["2"], g)
        sh.place("R_Shunt", "RS%d" % (i + 1), x + 2.54, 116.84, nets={"1": "SP" + ph, "2": "GND"},
                 value="2mR/2W 1%")
        sh.place("NetTie_2", "NT%d" % (i + 1), x + 15.24, 129.54, nets={"1": "SN" + ph, "2": "GND"})
        sh.place("C", "C%d" % (10 + i), x - 10.16, 129.54, nets={"1": "SP" + ph, "2": "SN" + ph},
                 value="1nF C0G", props={"LCSC": "C76947", "MPN": "GRM1555C1H102JA01D"})
        sh.place("C", "C%d" % (20 + 2 * i), x + 15.24, 50.8, nets={"1": "VBAT", "2": "GND"},
                 value="100nF/50V", footprint="C_0603_1608Metric", props={"LCSC": "C14663"})
        sh.place("C", "C%d" % (21 + 2 * i), x + 15.24, 76.2, nets={"1": "VBAT", "2": "GND"},
                 value="10uF/50V X7R", footprint="C_1206_3216Metric",
                 props={"LCSC": "C89632", "MPN": "CL31B106KBHNNNE"})
        sh.place("Conn_PhaseWire", "J%d" % (i + 1), x + 15.24, 101.6, nets={"1": "SH" + ph},
                 value="PHASE_" + ph, footprint=PHASE_PAD[0])
    sh.text("Each half bridge: high side Q (odd), low side Q (even), 10R gate resistors,\n"
            "2 mOhm low-side shunt with Kelvin sense (SPx at the shunt's FET-side pad, SNx through\n"
            "the net tie at its GND pad), 1 nF C0G across SPx/SNx at the driver, 100n + 10u bypass.",
            304.8, 144.78)

    # temperature sensor
    sh.place("LM75B", "U3", 330.2, 190.5,
             nets={"1": "I2C_SDA", "2": "I2C_SCL", "3": "NC", "4": "GND", "5": "GND", "6": "GND",
                   "7": "GND", "8": "+3V3"})
    sh.place("C", "C30", 360.68, 190.5, nets={"1": "+3V3", "2": "GND"}, value="100nF", props={"LCSC": "C1525"})
    sh.text("LM75B next to the MOSFETs, address 0x48.", 312.42, 213.36)

    # mounting holes
    for i in range(4):
        sh.place("MountingHole_M2", "H%d" % (i + 1), 337.82 + i * 15.24, 233.68)
    return sh


def library():
    syms = G.build_library(G.DEFAULT_SYM)
    keep = {"R", "R_Shunt", "C", "CP", "SN65HVD230", "LM75B", "SolderJumper_2_Open", "NetTie_2",
            "Conn_PhaseWire", "Conn_BattPad", "MountingHole_M2",
            "AON7544", "DRV8323S", "GND", "+3V3", "+5V", "VBAT", "PWR_FLAG"}
    syms = {k: v for k, v in syms.items() if k in keep}
    # the wire pads are bare copper: not BOM lines (as their footprints say)
    for k in ("Conn_PhaseWire", "Conn_BattPad"):
        G.find(syms[k], "in_bom")[1] = "no"
    G.set_prop(syms["Conn_PhaseWire"], "Footprint", LIB + ":" + PHASE_PAD[0])
    G.set_prop(syms["Conn_BattPad"], "Footprint", LIB + ":" + BATT_PAD[0])
    G.set_prop(syms["Conn_BattPad"], "Description", "Flat solder pad for the battery wire (with the EDF ESC lead "
               "twisted in)")
    # through-hole connectors, hand-soldered (stock generic symbols)
    for name, n, fp, val, desc in (
            ("Conn_CAN_PH3", 3, "JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical", "CAN",
             "CAN bus, JST PH 2 mm, 3 pins, vertical, through hole (B3B-PH-K). 1 CANH, 2 CANL, 3 GND"),
            ("Conn_SPI_PH6", 6, "JST_PH_B6B-PH-K_1x06_P2.00mm_Vertical", "ENC (SPI)",
             "Angle sensor SPI, JST PH 2 mm, 6 pins, vertical, through hole (B6B-PH-K). "
             "1 3V3, 2 CS, 3 SCK, 4 MOSI, 5 MISO, 6 GND"),
            ("Conn_5V_XH2", 2, "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "5V IN",
             "Regulated 5 V input, JST XH 2.5 mm, 2 pins, vertical, through hole (B2B-XH-A). "
             "Pin 1 = GND, pin 2 = 5 V"),
            ("Conn_EDF", 3, "PinHeader_1x03_P2.54mm_Vertical", "EDF ESC",
             "EDF ESC / servo, 2.54 mm pin header, 3 pins, vertical. 1 signal, 2 +5V (servo supply), 3 GND")):
        c = G.stock_symbol(G.DEFAULT_SYM, "Connector_Generic", "Conn_01x%02d" % n)
        G.rename_symbol(c, name)
        G.set_prop(c, "Footprint", LIB + ":" + fp)
        G.set_prop(c, "Value", val)
        G.set_prop(c, "LCSC", "")
        G.set_prop(c, "MPN", fp.split("_")[2] if fp.startswith("JST") else "")
        G.set_prop(c, "Description", desc)
        syms[name] = c
    d = G.stock_symbol(G.DEFAULT_SYM, "Device", "D")
    G.rename_symbol(d, "1N4007W")
    for k, v in (("Footprint", LIB + ":D_SOD-123"), ("Value", "1N4007W"), ("LCSC", "C3018540"), ("MPN", "1N4007W"),
                 ("Description", "Silicon rectifier diode, 1 A, SOD-123")):
        G.set_prop(d, k, v)
    syms["1N4007W"] = d
    syms["RP2350_Zero"] = zero_symbol()
    return syms


FOOTPRINTS = ["R_0402_1005Metric", "R_2512_6332Metric", "C_0402_1005Metric", "C_0603_1608Metric",
              "C_0805_2012Metric", "C_1206_3216Metric", "CP_Elec_6.3x7.7", "D_SOD-123",
              "SOIC-8_3.9x4.9mm_P1.27mm", "Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias",
              "DFN-8-1EP_3x3mm_P0.65mm_EP1.6x2.56mm_ThermalVias", "SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm",
              "NetTie-2_SMD_Pad0.5mm", "MountingHole_2.2mm_M2"]
STOCK_FPS = [("Connector_JST", "JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical"),
             ("Connector_JST", "JST_PH_B6B-PH-K_1x06_P2.00mm_Vertical"),
             ("Connector_JST", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"),
             ("Resistor_SMD", "R_0805_2012Metric"),
             ("Connector_PinHeader_2.54mm", "PinHeader_1x03_P2.54mm_Vertical")]


def write_footprints():
    src = os.path.join(DUAL, "lib", "bldc_dual_driver.pretty")
    out = os.path.join(ROOT, "lib", LIB + ".pretty")
    m3d_src = os.path.join(DUAL, "lib", "bldc_dual_driver.3dshapes")
    m3d = os.path.join(ROOT, "lib", LIB + ".3dshapes")
    os.makedirs(out, exist_ok=True)
    os.makedirs(m3d, exist_ok=True)
    for name in FOOTPRINTS:
        data = open(os.path.join(src, name + ".kicad_mod")).read()
        for model in re.findall(r'\(model "\.\./bldc_dual_driver\.3dshapes/([^"]+)"', data):
            shutil.copy(os.path.join(m3d_src, model), os.path.join(m3d, model))
        data = data.replace("../bldc_dual_driver.3dshapes/", "../%s.3dshapes/" % LIB)
        if name.startswith("Texas_RHA0040B"):
            # exposed-pad thermal vias: 0.3 mm drill (0.6 mm pad), 4 x 4 at 1 mm
            n = data.count("(size 0.5 0.5)\n\t\t(drill 0.2)")
            assert n == 16, n
            data = data.replace("(size 0.5 0.5)\n\t\t(drill 0.2)", "(size 0.6 0.6)\n\t\t(drill 0.3)")
        if name.startswith("DFN-8"):
            # exposed-pad thermal vias: 0.3 mm drill, same 0.5 mm pad (a wider
            # one would come too close to the source pins)
            data, n = re.subn(r"\(size 0\.5 0\.5\)(\s*)\(drill 0\.2\)", r"(size 0.5 0.5)\1(drill 0.3)", data)
            assert n == 6, n
        open(os.path.join(out, name + ".kicad_mod"), "w").write(data)
    # stale footprints of the first revision
    for f in os.listdir(out):
        keep = [n + ".kicad_mod" for n in FOOTPRINTS] + [n + ".kicad_mod" for _, n in STOCK_FPS] + \
            ["Waveshare_RP2350-Zero.kicad_mod", PHASE_PAD[0] + ".kicad_mod", BATT_PAD[0] + ".kicad_mod"]
        if f not in keep:
            os.remove(os.path.join(out, f))
    for lib, name in STOCK_FPS:
        shutil.copy(os.path.join(G.DEFAULT_FPS, lib + ".pretty", name + ".kicad_mod"), out)
    open(os.path.join(out, "Waveshare_RP2350-Zero.kicad_mod"), "w").write(fp_rp2350_zero())
    for name, w, l, nx, ny, descr in (PHASE_PAD, BATT_PAD):
        open(os.path.join(out, name + ".kicad_mod"), "w").write(fp_flat_pad(name, w, l, nx, ny, descr))


def write_project():
    nc = G.netclass
    pro = {
        "meta": {"filename": PROJECT + ".kicad_pro", "version": 3},
        "net_settings": {
            "classes": [
                nc("Default", 0.15, 0.13, 0.45, 0.25, priority=2147483647),
                nc("Power", 1.0, 0.2, via_d=0.6, via_drill=0.3, priority=0),
                nc("Gate", 0.3, 0.15, 0.45, 0.25, priority=1),
                nc("Kelvin", 0.2, 0.13, 0.45, 0.25, priority=2),
            ],
            "meta": {"version": 5},
            "net_colors": {},
            "netclass_assignments": {},
            "netclass_patterns": [
                {"netclass": "Power", "pattern": "VBAT"},
                {"netclass": "Power", "pattern": "GND"},
                {"netclass": "Power", "pattern": "/SH?"},
                {"netclass": "Power", "pattern": "/SP?"},
                {"netclass": "Gate", "pattern": "/G[HL]?"},
                {"netclass": "Gate", "pattern": "Net-(Q*"},
                {"netclass": "Gate", "pattern": "Net-(R?-Pad2)"},
                {"netclass": "Kelvin", "pattern": "/SN?"},
            ],
        },
        "board": {"design_settings": G.BOARD_RULES},
        "sheets": [[G.ROOT_UUID, "Root"]],
        "text_variables": {},
    }
    import json
    with open(os.path.join(ROOT, PROJECT + ".kicad_pro"), "w") as f:
        json.dump(pro, f, indent=2)
        f.write("\n")
    with open(os.path.join(ROOT, "sym-lib-table"), "w") as f:
        f.write('(sym_lib_table\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") '
                '(uri "${KIPRJMOD}/lib/%s.kicad_sym") (options "") (descr "Project symbols"))\n)\n' % (LIB, LIB))
    with open(os.path.join(ROOT, "fp-lib-table"), "w") as f:
        f.write('(fp_lib_table\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") '
                '(uri "${KIPRJMOD}/lib/%s.pretty") (options "") (descr "Project footprints"))\n)\n' % (LIB, LIB))


def main():
    G.LIB = LIB
    G.PROJECT = PROJECT
    G.OUT_DIR = ROOT
    G.UID_PREFIX = "single"
    G.ROOT_UUID = G.uid("sheet-file", PROJECT + ".kicad_sch")
    G.DATE, G.REV = "2026-12-28", "2.1"
    G.LIBSYMS = library()
    os.makedirs(os.path.join(ROOT, "lib"), exist_ok=True)
    G.write_library(G.LIBSYMS, os.path.join(ROOT, "lib", LIB + ".kicad_sym"))
    write_footprints()
    sh = schematic()
    sh.write([["sheet_instances", ["path", G.Q("/"), ["page", G.Q("1")]]]])
    path = os.path.join(ROOT, PROJECT + ".kicad_sch")
    txt = open(path).read().replace('"bldc-dual-driver"', '"single-driver"') \
        .replace("Generated by tools/gen_project.py - edit the generator, not this file, "
                 "or stop regenerating once hand edits start",
                 "Generated by tools/gen_single.py - edit the generator, not this file")
    open(path, "w").write(txt)
    write_project()
    bad = sh.check_labels()
    if bad:
        print("WARNING: labels used only once: %s" % bad)
    print("wrote %s, %d symbols, %d footprints" % (PROJECT, len(G.LIBSYMS), len(FOOTPRINTS) + len(STOCK_FPS) + 3))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
