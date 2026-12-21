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
# Geometry, measured from Waveshare's images (no dimensioned drawing was
# available): 18 x 23.5 mm board; side castellations 15.24 mm apart on a 2.54 mm
# pitch, the first ones (5V / GP0) 1.27 mm below the top edge; the bottom row
# on the 2.54 mm grid around the centre, about 0.4 mm below GP14 / GP8.
# VERIFY AGAINST A MODULE BEFORE ORDERING.  The land pads are long (they reach
# 0.4 mm past the module edge) so a small error still solders.
ZERO_W, ZERO_H = 18.0, 23.5
ZERO_COL_X = 7.62
ZERO_ROW0_Y = -ZERO_H / 2 + 1.27
ZERO_BOT_Y = ZERO_ROW0_Y + 8 * 2.54 + 0.4
ZERO_PAD_LONG, ZERO_PAD_SHORT = 2.4, 1.5


def zero_pad_xy(n):
    """Pad n (1..23) -> (x, y, long axis 'x'|'y') in footprint coordinates."""
    if n <= 9:
        return -ZERO_COL_X, ZERO_ROW0_Y + (n - 1) * 2.54, "x"
    if n <= 14:
        return -5.08 + (n - 10) * 2.54, ZERO_BOT_Y, "y"
    return ZERO_COL_X, ZERO_ROW0_Y + (23 - n) * 2.54, "x"


def fp_rp2350_zero():
    w2, h2 = ZERO_W / 2, ZERO_H / 2
    s = G.fp_header("Waveshare_RP2350-Zero",
                    "Waveshare RP2350-Zero, 18 x 23.5 mm, castellated, soldered flat (SMD). Pads counter-clockwise "
                    "from top-left (USB-C on top). Geometry measured from the pinout image: verify before ordering. "
                    "Keep the area under the module free of parts; vias under it must be tented",
                    "RP2350 RP2350A Waveshare Zero module castellated", "smd", -h2 - 1.6, h2 + 1.6)
    s += G.rect("F.SilkS", -w2 - 0.12, -h2 - 0.12, w2 + 0.12, h2 + 0.12, 0.12)
    s += G.rect("F.Fab", -w2, -h2, w2, h2, 0.1)
    s += G.rect("F.Fab", -4.5, -h2 - 1.0, 4.5, -h2 + 6.5, 0.1)        # USB-C receptacle
    s += G.rect("F.CrtYd", -w2 - 0.6, -h2 - 1.25, w2 + 0.6, h2 + 0.6, 0.05)
    s += ('  (fp_text user "USB" (at 0 %s 0) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
          % G._f(-h2 + 1.5))
    s += ('  (fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))\n')
    for n in range(1, 24):
        x, y, ax = zero_pad_xy(n)
        # the pad reaches 0.4 mm past the module edge
        if ax == "x":
            sx, sy = ZERO_PAD_LONG, ZERO_PAD_SHORT
            px = (w2 + 0.4 - ZERO_PAD_LONG / 2) * (1 if x > 0 else -1)
            py = y
        else:
            px, py = x, h2 + 0.4 - ZERO_PAD_LONG / 2
            sx, sy = ZERO_PAD_SHORT, ZERO_PAD_LONG
        shape = "rect" if n == 1 else "roundrect"
        rr = "" if n == 1 else " (roundrect_rratio 0.2)"
        s += ('  (pad "%d" smd %s (at %s %s) (size %s %s) (layers "F.Cu" "F.Paste" "F.Mask")%s)\n'
              % (n, shape, G._f(px), G._f(py), G._f(sx), G._f(sy), rr))
    s += ")\n"
    return s


def zero_symbol():
    pin = {nm: (str(i + 1), nm) for i, nm in enumerate(ZERO_PINS)}

    def p(nm, et="bidirectional"):
        return (pin[nm][0], nm, et)
    left = [p("5V", "power_in"), p("GND", "power_in"), p("3V3", "power_out"), None] + \
        [p(n) for n in ("GP29", "GP28", "GP27", "GP26", "GP15", "GP14")]
    right = [p("GP%d" % g) for g in range(0, 9)] + [None]
    bottom = [p("GP%d" % g) for g in (13, 12, 11, 10, 9)]
    s = G.ic_symbol("RP2350_Zero", "U", "RP2350-Zero", LIB + ":Waveshare_RP2350-Zero",
                    "https://www.waveshare.com/wiki/RP2350-Zero",
                    "Waveshare RP2350-Zero module (RP2350A), 18 x 23.5 mm, castellated, soldered flat. "
                    "GP16 drives the on-board WS2812; GP17-25 (bottom pads) unused",
                    left, right, (), bottom, width=20.32)
    G.set_prop(s, "LCSC", "")
    G.set_prop(s, "MPN", "Waveshare RP2350-Zero")
    return s


# --------------------------------------------------------------------------
# GPIO map
# --------------------------------------------------------------------------
GPIO = {
    0: "I2C_SDA", 1: "I2C_SCL",                 # I2C0 hw, LM75B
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
    sh.place("RP2350_Zero", "U1", 76.2, 76.2, nets=nets)
    sh.text("RP2350-Zero GPIO map:\n"
            "GP6/7/8 INHA/B/C (PWM 3A, 3B, 4A), GP4 ENABLE, GP5 nFAULT\n"
            "SPI1: GP10 SCK, GP11 MOSI, GP12 MISO; GP13 DRV nSCS, GP9 encoder CS\n"
            "I2C0: GP0 SDA, GP1 SCL (LM75B).  CAN via PIO (can2040): GP14 TX, GP15 RX\n"
            "ADC: GP26 SOA, GP27 SOB, GP28 SOC, GP29 VBAT sense.  GP2, GP3 spare.\n"
            "GP16 is the module's WS2812 LED; GP17-25 bottom pads unused.",
            40.64, 109.22)
    # 5 V in: external regulated 5 V -> D1 -> module 5 V pin (blocks USB VBUS
    # from back-feeding the external supply)
    sh.place("Conn_5V_OUT", "J6", 25.4, 152.4, nets={"1": "GND", "2": "+5V", "MP": "GND"}, value="5V IN")
    sh.place("B5819W", "D1", 63.5, 147.32, rot=180, nets={"2": "+5V", "1": "5V_MCU"})
    sh.place("C", "C33", 83.82, 152.4, nets={"1": "+3V3", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.place("C", "C34", 96.52, 152.4, nets={"1": "5V_MCU", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.flag("+5V", 45.72, 137.16)
    sh.flag("5V_MCU", 106.68, 137.16)
    sh.flag("GND", 116.84, 137.16)
    sh.text("J6: clean regulated 5 V in (JST PH 2 mm): 1 GND, 2 +5V.\n"
            "D1 stops the external 5 V and the module's USB VBUS from back-feeding each other\n"
            "(the module's 5 V pin is assumed to be wired to its USB VBUS).\n"
            "+3V3 comes from the module's regulator: DRV VREF, LM75B, CAN, encoder, pull-ups.",
            20.32, 165.1)

    # pull-ups / pull-downs (placed next to the module)
    pulls = [
        ("R10", "+3V3", "SPI_MISO", "4.7k", "C25900"),
        ("R11", "+3V3", "DRV_nFAULT", "10k", "C25744"),
        ("R12", "DRV_ENABLE", "GND", "10k", "C25744"),
        ("R13", "+3V3", "I2C_SDA", "4.7k", "C25900"),
        ("R14", "+3V3", "I2C_SCL", "4.7k", "C25900"),
    ]
    for i, (ref, a, b, val, lcsc) in enumerate(pulls):
        sh.place("R", ref, 132.08 + i * 10.16, 38.1, nets={"1": a, "2": b}, value=val, props={"LCSC": lcsc})
    sh.text("R10 SDO pull-up (open drain, shared SPI bus), R11 nFAULT pull-up,\n"
            "R12 keeps the driver disabled while the MCU boots, R13/R14 I2C pull-ups (at the MCU)",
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
    sh.place("Conn_SPI_GH6", "J7", 25.4, 203.2,
             nets={"1": "+3V3", "2": "ENC_CS", "3": "SPI_SCK", "4": "SPI_MOSI", "5": "SPI_MISO",
                   "6": "GND", "MP": "GND"}, value="ENC (SPI)")
    sh.text("Angle sensor (JST-GH 6p): 1 3V3, 2 CS, 3 SCK, 4 MOSI, 5 MISO, 6 GND.\n"
            "Shares SPI1 with the DRV8323S (mode 1); switch mode per device if needed.", 15.24, 220.98)
    sh.place("SN65HVD230", "U4", 81.28, 248.92,
             nets={"1": "CAN_TX", "4": "CAN_RX", "3": "+3V3", "2": "GND", "8": "GND", "5": "NC",
                   "6": "CANL", "7": "CANH"})
    sh.place("C", "C31", 63.5, 233.68, nets={"1": "+3V3", "2": "GND"}, value="100nF", props={"LCSC": "C1525"})
    sh.place("Conn_CAN_GH3", "J4", 132.08, 241.3, nets={"1": "CANH", "2": "CANL", "3": "GND", "MP": "GND"},
             value="CAN A")
    sh.place("Conn_CAN_GH3", "J5", 132.08, 266.7, nets={"1": "CANH", "2": "CANL", "3": "GND", "MP": "GND"},
             value="CAN B")
    sh.place("R", "R20", 106.68, 241.3, nets={"1": "CANH", "2": "CAN_TERM"}, value="120R",
             props={"LCSC": "C25079", "MPN": "0402WGF1200TCE"})
    sh.place("SolderJumper_2_Open", "JP1", 106.68, 256.54, rot=90, nets={"1": "CAN_TERM", "2": "CANL"},
             value="TERM")
    sh.text("CAN: Rs = GND (high speed). J4/J5 in parallel for daisy chaining.\n"
            "Close JP1 only on the bus end nodes (120R).", 55.88, 276.86)

    # battery
    sh.place("Conn_XT30", "J8", 177.8, 248.92, nets={"1": "GND", "2": "VBAT"}, value="XT30PW-M")
    sh.flag("VBAT", 193.04, 233.68)
    sh.place("CP", "C7", 203.2, 248.92, nets={"1": "VBAT", "2": "GND"}, value="100uF/35V",
             footprint="CP_Elec_6.3x7.7", props={"LCSC": "C72478", "MPN": "RVT1V101M0607"})
    sh.text("J8 battery (4S LiPo, 12.8-16.8 V): XT30PW-M, 1 = '-', 2 = '+'.\n"
            "C7: bus damping electrolytic (ripple is on the bridge ceramics).\n"
            "No fuse or switch on the board: fuse the battery lead.", 170.18, 264.16)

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
        ("C3", "VBAT", "GND", "100nF/50V", "C_0603_1608Metric", "C14663"),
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
                 value="PHASE_" + ph)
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
    for i in range(3):
        sh.place("MountingHole_M2", "H%d" % (i + 1), 381 + i * 10.16, 254)
    return sh


def library():
    syms = G.build_library(G.DEFAULT_SYM)
    keep = {"R", "R_Shunt", "C", "CP", "B5819W", "SN65HVD230", "LM75B", "SolderJumper_2_Open", "NetTie_2",
            "Conn_PhaseWire", "Conn_CAN_GH3", "Conn_SPI_GH6", "Conn_5V_OUT", "MountingHole_M2",
            "AON7544", "DRV8323S", "GND", "+3V3", "+5V", "VBAT", "PWR_FLAG"}
    syms = {k: v for k, v in syms.items() if k in keep}
    # the phase-wire pads are bare copper: not a BOM line (as their footprint says)
    G.find(syms["Conn_PhaseWire"], "in_bom")[1] = "no"
    G.set_prop(syms["Conn_5V_OUT"], "Value", "5V IN")
    G.set_prop(syms["Conn_5V_OUT"], "Description", "Regulated 5 V input. JST PH 2 mm, side entry, SMD "
               "(S2B-PH-SM4-TB; mates with a PHR-2 housing). Pin 1 = GND, pin 2 = 5 V")
    xt = G.stock_symbol(G.DEFAULT_SYM, "Connector_Generic", "Conn_01x02")
    G.rename_symbol(xt, "Conn_XT30")
    G.set_prop(xt, "Footprint", LIB + ":AMASS_XT30PW-M_1x02_P2.50mm_Horizontal")
    G.set_prop(xt, "Value", "XT30PW-M")
    G.set_prop(xt, "LCSC", "C431092")
    G.set_prop(xt, "MPN", "XT30PW-M")
    G.set_prop(xt, "Description", "AMASS XT30 PCB plug, right angle, 15 A. Pin 1 = '-' (GND), pin 2 = '+'")
    syms["Conn_XT30"] = xt
    syms["RP2350_Zero"] = zero_symbol()
    return syms


FOOTPRINTS = ["R_0402_1005Metric", "R_2512_6332Metric", "C_0402_1005Metric", "C_0603_1608Metric",
              "C_0805_2012Metric", "C_1206_3216Metric", "CP_Elec_6.3x7.7", "D_SOD-123",
              "SOIC-8_3.9x4.9mm_P1.27mm", "Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias",
              "DFN-8-1EP_3x3mm_P0.65mm_EP1.6x2.56mm_ThermalVias", "SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm",
              "NetTie-2_SMD_Pad0.5mm", "SolderWire-1.5sqmm_1x01_D1.7mm_OD3.9mm",
              "JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal", "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal",
              "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal", "MountingHole_2.2mm_M2"]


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
        open(os.path.join(out, name + ".kicad_mod"), "w").write(data)
    stock = os.path.join(G.DEFAULT_FPS, "Connector_AMASS.pretty", "AMASS_XT30PW-M_1x02_P2.50mm_Horizontal.kicad_mod")
    shutil.copy(stock, out)
    open(os.path.join(out, "Waveshare_RP2350-Zero.kicad_mod"), "w").write(fp_rp2350_zero())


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
    G.LIBSYMS = library()
    os.makedirs(os.path.join(ROOT, "lib"), exist_ok=True)
    G.write_library(G.LIBSYMS, os.path.join(ROOT, "lib", LIB + ".kicad_sym"))
    write_footprints()
    sh = schematic()
    sh.write([["sheet_instances", ["path", G.Q("/"), ["page", G.Q("1")]]]])
    path = os.path.join(ROOT, PROJECT + ".kicad_sch")
    txt = open(path).read().replace('"bldc-dual-driver"', '"single-driver"') \
        .replace("tools/gen_project.py", "tools/gen_single.py")
    open(path, "w").write(txt)
    write_project()
    bad = sh.check_labels()
    if bad:
        print("WARNING: labels used only once: %s" % bad)
    print("wrote %s, %d symbols, %d footprints" % (PROJECT, len(G.LIBSYMS), len(FOOTPRINTS) + 2))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
