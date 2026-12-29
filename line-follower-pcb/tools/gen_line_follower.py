#!/usr/bin/env python3
"""Generate the line-follower-pcb KiCad 10 project: the logic board of the line
follower robot (ESP32-P4, ESP32-C3, IMU, CAN, 5 V PSU, battery fuse).

The module boards come from ../parts-library (nickname parts_library).  The other
symbols and footprints are copied into lib/line_follower.*.  The schematic writer
is the one of ../bldc-dual-driver/tools/gen_project.py.

Usage:  python3 tools/gen_line_follower.py
Overwrites the .kicad_sch, library tables and lib/: stop using it
once the project is edited by hand in KiCad.
"""
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
sys.path[:0] = [os.path.join(REPO, "bldc-dual-driver", "tools"), os.path.join(REPO, "single-driver", "tools")]
import gen_project as G  # noqa: E402
import gen_single as S  # noqa: E402
from sexp import parse  # noqa: E402
from step3d import Model  # noqa: E402

LIB, PROJECT, PARTS = "line_follower", "line-follower-pcb", "parts_library"
MODULES = ["ESP32-P4-Pico", "ESP32-C3-OLED-0.42", "GY-BNO08X", "SN65HVD230-Module", "Mini560"]
PAD = ("SolderPad_Flat_10x8mm", 10.0, 8.0, 6, 7,
       "Flat solder pad for up to three 14 AWG (or two 12 AWG) wires side by side, 10 x 8 mm, both sides, 42 vias")

# name -> (stock symbol library, symbol, stock footprint library, footprint, value, MPN, description)
SWITCH_FP = "SW_Slide_SPDT_SS-12D10_P4.70mm"
PARTS_THT = {
    "Fuse_Blade_Mini": ("Device", "Fuse", "Fuse", "Fuseholder_Blade_Mini_Keystone_3568", "30A Mini blade", "3568",
                        "PCB holder for Mini (ATM/APM) blade fuses, 30 A, through hole (Keystone 3568). The fuse is bought apart"),
    "1N5822": ("Diode", "1N5822", "Diode_THT", "D_DO-201AD_P15.24mm_Horizontal", "1N5822", "1N5822",
               "Schottky diode, 40 V, 3 A, DO-201AD, through hole"),
    "1N5819": ("Diode", "1N5819", "Diode_THT", "D_DO-41_SOD81_P10.16mm_Horizontal", "1N5819", "1N5819",
               "Schottky diode, 40 V, 1 A, DO-41, through hole"),
    "1N4007": ("Diode", "1N4007", "Diode_THT", "D_DO-41_SOD81_P10.16mm_Horizontal", "1N4007", "1N4007",
               "Silicon rectifier diode, 1 A, DO-41, through hole"),
    "CP": ("Device", "C_Polarized", "Capacitor_THT", "CP_Radial_D10.0mm_P5.00mm", "330uF/35V low-ESR", "",
           "Electrolytic capacitor, radial 10 mm, 5 mm lead spacing, through hole"),
    "R": ("Device", "R", "Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal", "R", "",
          "Resistor, 1/4 W axial, through hole"),
    "Conn_5V_XH2": ("Connector_Generic", "Conn_01x02", "Connector_JST", "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", "5V OUT",
                    "B2B-XH-A", "5 V to a driver board, JST XH 2.5 mm, vertical, through hole. 1 GND, 2 +5V"),
    "Conn_CAN_PH3": ("Connector_Generic", "Conn_01x03", "Connector_JST", "JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical", "CAN",
                     "B3B-PH-K", "CAN bus to a driver board, JST PH 2 mm, vertical, through hole. 1 CANH, 2 CANL, 3 GND"),
    "Conn_DIST_PH4": ("Connector_Generic", "Conn_01x04", "Connector_JST", "JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical", "DISTANCE",
                      "B4B-PH-K", "MaixSense A010 UART, JST PH 2 mm, vertical, through hole. 1 TX (sensor output), "
                      "2 RX (sensor input), 3 GND, 4 +5V"),
    "Conn_IR": ("Connector_Generic", "Conn_01x03", "Connector_PinSocket_2.54mm", "PinSocket_1x03_P2.54mm_Vertical", "IR RECEIVER",
                "", "IR receiver, 3 holes at 2.54 mm. 1 OUT, 2 GND, 3 VS (3.3 V)"),
    "MountingHole_M2": ("Mechanical", "MountingHole", "MountingHole", "MountingHole_2.2mm_M2", "M2", "", "Mounting hole, 2.2 mm for M2"),
}

def pin_by_name(lib, name):
    return next(p["num"] for p in G.symbol_pins(G.LIBSYMS[lib]) if p["name"].split("/")[0] == name)


def library():
    base = G.build_library(G.DEFAULT_SYM)
    syms = {k: base[k] for k in ("GND", "+3V3", "+5V", "VBAT", "PWR_FLAG", "Conn_BattPad")}
    pad = syms["Conn_BattPad"]
    G.find(pad, "in_bom")[1] = "no"
    G.set_prop(pad, "Footprint", LIB + ":" + PAD[0])
    G.set_prop(pad, "Description", "Flat solder pad for the battery and driver power wires")
    for name, (slib, sname, _, fp, val, mpn, desc) in PARTS_THT.items():
        s = G.stock_symbol(G.DEFAULT_SYM, slib, sname)
        G.rename_symbol(s, name)
        for k, v in (("Footprint", LIB + ":" + fp), ("Value", val), ("MPN", mpn), ("Description", desc)):
            G.set_prop(s, k, v)
        syms[name] = s
    G.find(syms["MountingHole_M2"], "in_bom")[1] = "no"
    s = G.stock_symbol(G.DEFAULT_SYM, "Switch", "SW_SPDT")
    for k, v in (("Footprint", LIB + ":" + SWITCH_FP), ("Value", "SS-12D10"), ("MPN", "SS-12D10 / E-Switch 500SSP1S1M2QEA"),
                 ("Description", "Slide switch SPDT on-on, vertical, 3 pins in a row at 4.70 mm, 3 A or more")):
        G.set_prop(s, k, v)
    syms["SW_SPDT"] = s
    return syms


def module_symbols():
    tree = parse(open(os.path.join(REPO, "parts-library", "lib", PARTS + ".kicad_sym")).read())
    return {str(s[1]): s for s in G.find_all(tree, "symbol") if s[1] in MODULES}


def write_switch():
    """Vertical slide switch with three flat pins at 4.70 mm: XKB SS-12D10 (13 x 6.8 mm body,
    6.4 mm high), E-Switch 500 M2.  Origin: middle pin.  1.85 mm holes as E-Switch asks."""
    s = G.fp_header(SWITCH_FP, "Slide switch SPDT, vertical, 3 pins at 4.70 mm, 13 x 6.8 mm body: SS-12D10 "
                    "(XKB drawing X-SS-12D10G8), E-Switch 500 series with M2 terminals", "slide switch SPDT SS-12D10", "through_hole",
                    -4.6, 4.8)
    s += G.rect("F.Fab", -6.5, -3.4, 6.5, 3.4, 0.1) + G.rect("F.Fab", -3.05, -1.95, 3.05, 1.95, 0.1)
    s += G.rect("F.SilkS", -6.62, -3.52, 6.62, 3.52, 0.12) + G.rect("F.CrtYd", -6.75, -3.65, 6.75, 3.65, 0.05)
    s += '  (fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
    for n in (1, 2, 3):
        s += ('  (pad "%d" thru_hole %s (at %s 0) (size 2.8 2.8) (drill 1.85) (layers "*.Cu" "*.Mask") (remove_unused_layers no))\n'
              % (n, "rect" if n == 1 else "circle", G._f((n - 2) * 4.7)))
    s += '  (model "../%s.3dshapes/%s.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n)\n' % (LIB, SWITCH_FP)
    with open(os.path.join(ROOT, "lib", LIB + ".pretty", SWITCH_FP + ".kicad_mod"), "w") as f:
        f.write(s)
    m = Model(SWITCH_FP)
    m.box(-6.5, -3.1, 0, 6.5, 3.1, 6.2, (0.55, 0.1, 0.1))
    m.box(-6.5, -3.4, 1.5, 6.5, 3.4, 6.4, (0.75, 0.75, 0.75))
    m.box(-3.05, -1.95, 6.4, 0.85, 1.95, 11.4, (0.08, 0.08, 0.08))        # 5 mm lever
    for x in (-4.7, 0, 4.7):
        m.box(x - 0.4, -0.65, -3.5, x + 0.4, 0.65, 0, (0.8, 0.8, 0.8))
    os.makedirs(os.path.join(ROOT, "lib", LIB + ".3dshapes"), exist_ok=True)
    m.write(os.path.join(ROOT, "lib", LIB + ".3dshapes", SWITCH_FP + ".step"))


def write_footprints():
    out = os.path.join(ROOT, "lib", LIB + ".pretty")
    os.makedirs(out, exist_ok=True)
    for _, _, flib, fp, *_ in PARTS_THT.values():
        shutil.copyfile(os.path.join(G.DEFAULT_FPS, flib + ".pretty", fp + ".kicad_mod"), os.path.join(out, fp + ".kicad_mod"))
    with open(os.path.join(out, PAD[0] + ".kicad_mod"), "w") as f:
        f.write(S.fp_flat_pad(*PAD))


class Sheet(G.Sheet):
    """Keeps every field horizontal, and power net names beyond the symbol's tip."""
    extend = False

    def _symbol(self, libname, ref, x, y, rot, *a, power=False, **k):
        super()._symbol(libname, ref, x, y, rot, *a, power=power, **k)
        for p in G.find_all(self.items[-1], "property"):
            at = G.find(p, "at")
            if rot in (90, 270):
                at[3] = "90"
            if power and p[1] == "Value" and libname != "PWR_FLAG":
                up = (rot // 90 + (2 if libname in G.DOWN_POWER else 0)) % 4       # tip: up, left, down, right
                dx, dy = ((0, -4.2), (-3.4, 0), (0, 4.2), (3.4, 0))[up]
                at[1], at[2] = G.num(x + dx), G.num(y + dy)
                j = {1: "right", 3: "left"}.get(up)
                if rot == 90:           # KiCad mirrors the justification with the symbol
                    j = {"right": "left", "left": "right"}[j]
                G.find(p, "effects")[:] = G.eff(justify=j)

    def label(self, net, p, d):
        if self.extend and net not in G.POWER_NETS:       # clear of the power symbols' names
            q = (p[0] + d[0] * 7.62, p[1] + d[1] * 7.62)
            self.wire(p, q)
            p = q
        super().label(net, p, d)

    def net_label(self, net, p):
        """Name a drawn wire."""
        self.label(net, p, (1, 0))
        self.labels[net] = 2


def schematic():
    sh = Sheet(PROJECT + ".kicad_sch", "Line follower logic board", "A3", [("/" + G.ROOT_UUID, "")])

    def zone(title, x0, y0, x1, y1):
        sh.items.append(["rectangle", ["start", G.num(x0), G.num(y0)], ["end", G.num(x1), G.num(y1)],
                         ["stroke", ["width", "0.2"], ["type", "dash"]], ["fill", ["type", "none"]],
                         ["uuid", G.Q(sh._u("zone", title))]])
        sh.text(title, x0 + 2, y0 + 2, size=2.0)

    def module(lib, ref, x, y, nets):
        """Unlisted GND pins go to GND, every other unlisted pin is not connected."""
        full = {p["num"]: nets.get(p["num"], "GND" if p["name"] == "GND" else "NC") for p in G.symbol_pins(G.LIBSYMS[lib])}
        assert set(nets) <= set(full), (ref, nets)
        sh.extend = True
        sh.place(lib, ref, x, y, nets=full)
        sh.extend = False

    # ---- battery ---------------------------------------------------------
    zone("BATTERY AND FUSE", 14, 14, 160, 98)
    for i, (ref, net, val) in enumerate((("J1", "GND", "BAT1 - / MAIN -"), ("J2", "NC", "BAT1 + / BAT2 -"),
                                         ("J3", "~", "BAT2 +"), ("J4", "VBAT", "MAIN +"))):
        # pads drawn with the pin to the right
        sh.place("Conn_BattPad", ref, 38.1, 30.48 + i * 12.7, rot=180, nets={"1": net}, value=val,
                 refpos=((35.56, 29.21 + i * 12.7, "left"), (35.56, 31.75 + i * 12.7, "left")))
        if ref == "J3":
            j3 = sh.last_pos["1"]
    f = sh.place("Fuse_Blade_Mini", "F1", 71.12, 55.88, rot=90, nets={"1": "~", "2": "VBAT"})
    sh.wire(j3, f["1"])
    sh.net_label("BAT_FUSE", (48.26, 55.88))
    sh.flag("GND", 139.7, 38.1)
    sh.flag("VBAT", 124.46, 38.1)
    sh.text("Two 2S LiPo in series: 4S, 12.8-16.8 V.\n"
            "J1: battery 1 '-', plus the '-' wires of both drivers.\n"
            "J2: joins battery 1 '+' to battery 2 '-'.  No net on the board.\n"
            "J3: battery 2 '+'.  The only copper before the fuse.\n"
            "J4: '+' wires of both drivers, after the fuse.\n"
            "F1: Keystone 3568 holder, 30 A Mini blade fuse at most.", 66.04, 68.58)

    # ---- PSU -------------------------------------------------------------
    zone("5 V PSU", 164, 14, 406, 98)
    sw = sh.place("SW_SPDT", "SW1", 190.5, 38.1, rot=180, nets={"1": "VBAT", "2": "~", "3": "NC"},
                  refpos=((190.5, 30.48, None), (190.5, 45.72, None)))
    d = sh.place("1N5822", "D1", 223.52, 38.1, rot=180, nets={"2": "~", "1": "~"})
    c = sh.place("CP", "C1", 246.38, 41.91, nets={"1": "~", "2": "GND"})
    module("Mini560", "PS1", 304.8, 40.64, {"1": "~", "2": "GND", "3": "+5V", "4": "GND"})
    sh.wire(sw["2"], d["2"])
    sh.net_label("VSW", (200.66, 38.1))
    sh.wire(d["1"], c["1"])
    sh.wire(c["1"], (264.16, 38.1))
    sh.wire((264.16, 38.1), sh.last_pos["1"])
    sh.junction(c["1"])
    sh.power("PWR_FLAG", (264.16, 38.1), 0)
    sh.junction((264.16, 38.1))
    sh.net_label("VPSU", (271.78, 38.1))
    for ref, x, val in (("J5", 353.06, "5V LEFT"), ("J6", 386.08, "5V RIGHT")):
        sh.place("Conn_5V_XH2", ref, x, 40.64, nets={"1": "GND", "2": "+5V"}, value=val,
                 refpos=((x - 2.54, 31.75, "left"), (x - 2.54, 49.53, "left")))
    sh.text("SW1: slide switch, ON towards pin 1.  OFF cuts the PSU, so all the logic here and on both drivers.\n"
            "D1 and C1: when the motors pull VBAT down, C1 can only discharge into the PSU.\n"
            "PS1: Mini560, 5 V version.  EN open = on.", 170.18, 66.04)
    sh.text("J5 / J6: same plug and pinout as the drivers'\n5 V input (JST XH): 1 GND, 2 +5V.", 340.36, 66.04)

    # ---- C3 --------------------------------------------------------------
    zone("ESP32-C3: WIFI / OTA, IR, DISPLAY", 14, 102, 138, 206)
    io = lambda n: pin_by_name("ESP32-C3-OLED-0.42", n)
    module("ESP32-C3-OLED-0.42", "U2", 78.74, 137.16, {
        io("5V"): "5V_C3", io("3V3"): "3V3_C3", io("GPIO21"): "C3_TX", io("GPIO20"): "C3_RX",
        io("GPIO3"): "C3_TX_DIST", io("GPIO4"): "DIST_TX", io("GPIO10"): "IR_OUT"})
    sh.place("1N4007", "D3", 45.72, 170.18, rot=180, nets={"2": "+5V", "1": "5V_C3"})
    sh.place("R", "R1", 86.36, 170.18, rot=90, nets={"1": "C3_TX", "2": "P4_RX"}, value="1k")
    sh.place("R", "R2", 116.84, 170.18, rot=90, nets={"1": "C3_RX", "2": "P4_TX"}, value="1k")
    sh.text("UART0: GPIO21 TX, GPIO20 RX, to the P4 (OTA and data).  UART1: GPIO3 TX, GPIO4 RX, distance sensor.\n"
            "GPIO10: IR receiver (RMT).  Not used: GPIO5/6 (display), 8 (LED), 9 (BOOT), 2 (strapping).\n"
            "D3: the 5V pin is USB VBUS.  A silicon diode, so the PSU stays below a live USB port.\n"
            "R1, R2: limit the current into a board that is off while the other runs from USB.", 16.51, 182.88)

    # ---- P4 --------------------------------------------------------------
    zone("ESP32-P4: MAIN MCU", 142, 102, 272, 246)
    io4 = lambda n: pin_by_name("ESP32-P4-Pico", n)
    module("ESP32-P4-Pico", "U1", 208.28, 147.32, {
        io4("VSYS"): "5V_P4", io4("3V3"): "+3V3", io4("GPIO18"): "P4_TX", io4("GPIO17"): "P4_RX",
        io4("GPIO16"): "P4_TX_DIST", io4("GPIO15"): "DIST_TX", io4("GPIO20"): "CAN_TX", io4("GPIO21"): "CAN_RX",
        io4("GPIO22"): "IMU_RX", io4("GPIO23"): "IMU_TX", io4("GPIO32"): "IMU_INT", io4("GPIO33"): "IMU_RST"})
    sh.place("1N5819", "D2", 180.34, 200.66, rot=180, nets={"2": "+5V", "1": "5V_P4"})
    sh.text("GPIO18 TX, GPIO17 RX: UART to the C3.   GPIO16 TX, GPIO15 RX: distance sensor.\n"
            "GPIO22 TX, GPIO23 RX, GPIO32 INT, GPIO33 RST: IMU.   GPIO20 TX, GPIO21 RX: CAN (TWAI).\n"
            "5 V goes into VSYS; VBUS is the module's USB and stays open.  D2: USB on the\n"
            "P4 doesn't power the drivers.  +3V3 is the module's output: IMU and CAN only.\n"
            "Not used: GPIO46-48 (I/O supply is off until firmware enables LDO_VO4),\n"
            "GPIO24/25 (USB), GPIO7/8 (codec I2C).", 146.05, 212.09)

    # ---- IMU -------------------------------------------------------------
    zone("IMU (UART MODE)", 276, 102, 406, 170)
    module("GY-BNO08X", "U3", 342.9, 127, {
        "1": "+3V3", "2": "GND", "3": "IMU_RX", "4": "IMU_TX", "7": "IMU_INT", "8": "IMU_RST", "9": "+3V3", "10": "GND"})
    sh.text("PS1 = 1, PS0 = 0: UART (SHTP), 3 Mbit/s.\n"
            "In this mode SCL is the IMU's RX and SDA its TX.  ADO and CS are unused.\n"
            "INT falls just before each message: use it to timestamp the samples.", 279.4, 153.67)

    # ---- CAN -------------------------------------------------------------
    zone("CAN BUS", 276, 174, 406, 246)
    module("SN65HVD230-Module", "U4", 309.88, 198.12, {
        "1": "+3V3", "2": "GND", "3": "CAN_TX", "4": "CAN_RX", "5": "CANH", "6": "CANL"})
    for ref, x, val in (("J7", 360.68, "CAN LEFT"), ("J8", 391.16, "CAN RIGHT")):
        sh.place("Conn_CAN_PH3", ref, x, 195.58, nets={"1": "CANH", "2": "CANL", "3": "GND"}, value=val,
                 refpos=((x - 2.54, 186.69, "left"), (x - 2.54, 207.01, "left")))
    sh.text("REMOVE R2 (120 ohm, marked 121) FROM THE U4 MODULE: this board is the\n"
            "middle of the bus.  Close JP1 on both drivers, they are the two ends.\n"
            "J7 / J8: same plug and pinout as the drivers (JST PH): 1 CANH, 2 CANL, 3 GND.", 279.4, 223.52)

    # ---- sensors ---------------------------------------------------------
    zone("SENSOR CONNECTORS", 14, 210, 138, 282)
    sh.extend = True
    sh.place("Conn_IR", "J9", 40.64, 233.68, nets={"1": "IR_OUT", "2": "GND", "3": "3V3_C3"},
             refpos=((38.1, 224.79, "left"), (38.1, 243.84, "left")))
    sh.place("Conn_DIST_PH4", "J10", 76.2, 233.68, nets={"1": "DIST_TX", "2": "DIST_RX", "3": "GND", "4": "+5V"},
             refpos=((73.66, 224.79, "left"), (73.66, 246.38, "left")))
    sh.extend = False
    sh.place("R", "R3", 116.84, 226.06, rot=90, nets={"1": "P4_TX_DIST", "2": "DIST_RX"}, value="1k")
    sh.place("R", "R4", 116.84, 243.84, rot=90, nets={"1": "C3_TX_DIST", "2": "DIST_RX"}, value="1k")
    sh.text("J9: 1 OUT, 2 GND, 3 VS (3.3 V from the C3): TSOP382xx / VS1838B order.\n"
            "J10: MaixSense A010.  1 TX (sensor output), 2 RX (sensor input), 3 GND, 4 +5V.\n"
            "Both MCUs listen to the sensor.  Only one may drive its RX: the other keeps its\n"
            "TX pin as an input.  R3, R4 make a mistake harmless.", 16.51, 256.54)
    zone("MECHANICAL", 142, 250, 228, 282)
    for i in range(4):
        sh.place("MountingHole_M2", "H%d" % (i + 1), 152.4 + i * 19.05, 266.7)
    return sh


def write_project():
    """Written once: afterwards KiCad keeps its settings in the .kicad_pro."""
    nc = G.netclass
    pro = {"meta": {"filename": PROJECT + ".kicad_pro", "version": 3},
           "net_settings": {
               "classes": [nc("Default", 0.25, 0.2, priority=2147483647), nc("Power", 3.0, 0.3, 0.8, 0.4, priority=0),
                           nc("PSU", 1.5, 0.25, 0.8, 0.4, priority=1)],
               "meta": {"version": 5}, "net_colors": {}, "netclass_assignments": {},
               "netclass_patterns": [{"netclass": c, "pattern": p} for c, p in (
                   ("Power", "VBAT"), ("Power", "GND"), ("Power", "/BAT_*"),
                   ("PSU", "+5V"), ("PSU", "/VSW"), ("PSU", "/VPSU"), ("PSU", "/5V_*"))]},
           "board": {"design_settings": G.BOARD_RULES},
           "sheets": [[G.ROOT_UUID, "Root"]], "text_variables": {}}
    path = os.path.join(ROOT, PROJECT + ".kicad_pro")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(json.dumps(pro, indent=2) + "\n")
    for fname, tag, ext in (("sym-lib-table", "sym_lib_table", "kicad_sym"), ("fp-lib-table", "fp_lib_table", "pretty")):
        with open(os.path.join(ROOT, fname), "w") as f:
            f.write("(%s\n\t(version 7)\n" % tag)
            for name, where, descr in ((LIB, "lib", "Project parts"), (PARTS, "../parts-library/lib", "Plug-in module boards")):
                f.write('\t(lib (name "%s") (type "KiCad") (uri "${KIPRJMOD}/%s/%s.%s") (options "") (descr "%s"))\n'
                        % (name, where, name, ext, descr))
            f.write(")\n")


def main():
    G.LIB, G.PROJECT, G.OUT_DIR, G.UID_PREFIX = LIB, PROJECT, ROOT, "line-follower"
    G.ROOT_UUID = G.uid("sheet-file", PROJECT + ".kicad_sch")
    G.DATE, G.REV = "2026-12-29", "0.1"
    own = library()
    G.LIBSYMS = {**own, **module_symbols()}
    os.makedirs(os.path.join(ROOT, "lib"), exist_ok=True)
    G.write_library(own, os.path.join(ROOT, "lib", LIB + ".kicad_sym"))
    write_footprints()
    write_switch()
    sh = schematic()
    sh.write([["sheet_instances", ["path", G.Q("/"), ["page", G.Q("1")]]]])
    path = os.path.join(ROOT, PROJECT + ".kicad_sch")
    txt = open(path).read().replace('"bldc-dual-driver"', '"%s"' % PROJECT).replace(
        "Generated by tools/gen_project.py - edit the generator, not this file, or stop regenerating once hand edits start",
        "Generated by tools/gen_line_follower.py - stop regenerating once hand edits start")
    for m in MODULES:
        txt = txt.replace('"%s:%s"' % (LIB, m), '"%s:%s"' % (PARTS, m))
    open(path, "w").write(txt)
    write_project()
    bad = sh.check_labels()
    print("labels used only once: %s" % bad if bad else "wrote %s" % PROJECT)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
