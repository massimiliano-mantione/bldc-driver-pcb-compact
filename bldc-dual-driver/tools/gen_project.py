#!/usr/bin/env python3
"""Generate the bldc_dual_driver KiCad 10 projects.

Two variants share the motor / power design and the library:

  core  (default)  Waveshare Core2350B module            -> project root
  bare             bare RP2350B + flash, crystal, USB-C,  -> rp2350b-bare/
                   BOOT/RESET, SWD pads, 3.3 V LDO

Outputs of the core variant (relative to the project root):
  bldc_dual_driver.kicad_pro          project file (net classes)
  bldc_dual_driver.kicad_sch          root sheet: MCU, CAN, encoder ports, pulls
  power.kicad_sch                     battery input, switch, PSU, VBAT sense
  motor_driver.kicad_sch              one motor channel (instantiated twice)
  sym-lib-table / fp-lib-table        point at the project library only
  lib/bldc_dual_driver.kicad_sym      symbol library (all parts, both variants)
  lib/bldc_dual_driver.pretty/        footprint library (all footprints used)

The bare variant writes rp2350b-bare/bldc_dual_driver_bare.kicad_pro, its root
sheet, mcu.kicad_sch (RP2350B and support parts), and its own copies of
power.kicad_sch / motor_driver.kicad_sch.  Its lib tables point at ../lib.

The design data lives in this file (placements + pin->net maps), so the
schematic is reproducible.  Re-running overwrites the generated files; UUIDs
are derived from names so diffs stay small.

Usage:  python3 tools/gen_project.py [--variant core|bare|all] [--stock-symbols DIR] [--stock-footprints DIR]
"""

import argparse
import copy
import json
import os
import re
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import QStr, dumps, find, find_all, parse  # noqa: E402
import gen_3d  # noqa: E402

PROJECT = "bldc_dual_driver"
LIB = "bldc_dual_driver"
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATE = "2026-12-12"
REV = "0.1"

_FP = os.path.expanduser("~/.local/share/flatpak/runtime")
DEFAULT_SYM = _FP + "/org.kicad.KiCad.Library.Symbols/x86_64/stable/active/files/symbols"
DEFAULT_FPS = _FP + "/org.kicad.KiCad.Library.Footprints/x86_64/stable/active/files/footprints"

NS = uuid.UUID("6f1c0b52-3d1e-4c51-9a55-0d2b6a1e7c11")

# Per-variant state, set by set_variant().  The core variant keeps the
# original project name, output folder and UUIDs.
VARIANTS = {
    "core": dict(project="bldc_dual_driver", out=ROOT_DIR, lib_rel="lib", uid_prefix=""),
    "bare": dict(project="bldc_dual_driver_bare", out=os.path.join(ROOT_DIR, "rp2350b-bare"),
                 lib_rel="../lib", uid_prefix="bare"),
    # bare RP2350B + on-board 5 V buck: no external modules at all
    "discrete": dict(project="bldc_dual_driver_discrete", out=os.path.join(ROOT_DIR, "discrete"),
                     lib_rel="../lib", uid_prefix="discrete"),
}


def bare_mcu():
    """RP2350B and its support parts on the board (no Core2350B module)."""
    return VARIANT != "core"


def compact_board():
    """discrete: the compact layout (battery solder pads, M2 holes)."""
    return VARIANT == "discrete"


def dense_rules():
    """Board rules and net classes for the dense 4-layer boards (discrete and core)."""
    return VARIANT in ("discrete", "core")


def onboard_psu():
    """5 V buck on the board (no Mini560 module)."""
    return VARIANT == "discrete"


def psu_name():
    return "5 V buck (U301)" if onboard_psu() else "Mini560"
VARIANT = "core"
OUT_DIR = ROOT_DIR
LIB_REL = "lib"
UID_PREFIX = ""


def uid(*key):
    if UID_PREFIX:
        key = (UID_PREFIX,) + key
    return str(uuid.uuid5(NS, "/".join(str(k) for k in key)))


def Q(s):
    return QStr(s)


def num(v):
    v = round(v, 4)
    return float(v)


# --------------------------------------------------------------------------
# Symbol library
# --------------------------------------------------------------------------

_stock_cache = {}


def stock_lib(dirpath, lib):
    if lib not in _stock_cache:
        with open(os.path.join(dirpath, lib + ".kicad_sym")) as f:
            _stock_cache[lib] = parse(f.read())
    return _stock_cache[lib]


def stock_symbol(dirpath, lib, name):
    tree = stock_lib(dirpath, lib)
    for s in find_all(tree, "symbol"):
        if s[1] == name:
            sym = copy.deepcopy(s)
            ext = find(sym, "extends")
            if ext:
                parent = stock_symbol(dirpath, lib, ext[1])
                pname = parent[1]
                res = copy.deepcopy(parent)
                res[1] = Q(name)
                for sub in find_all(res, "symbol"):
                    sub[1] = Q(name + sub[1][len(pname):])
                for p in find_all(sym, "property"):
                    set_prop(res, p[1], p[2])
                return res
            return sym
    raise KeyError("%s:%s not found" % (lib, name))


def set_prop(sym, key, value, hide=True):
    for p in find_all(sym, "property"):
        if p[1] == key:
            p[2] = Q(value)
            return p
    p = [
        "property", Q(key), Q(value), ["at", "0", "0", "0"],
        ["show_name", "no"], ["do_not_autoplace", "no"],
    ]
    if hide:
        p.append(["hide", "yes"])
    p.append(["effects", ["font", ["size", "1.27", "1.27"]]])
    idx = max(i for i, c in enumerate(sym) if isinstance(c, list) and c[0] == "property") + 1
    sym.insert(idx, p)
    return p


def get_prop(sym, key):
    for p in find_all(sym, "property"):
        if p[1] == key:
            return str(p[2])
    return ""


def rename_symbol(sym, newname):
    old = str(sym[1])
    sym[1] = Q(newname)
    for sub in find_all(sym, "symbol"):
        sub[1] = Q(newname + sub[1][len(old):])
    return sym


def pin_text(etype, x, y, ang, name, number, hide=False):
    h = " (hide yes)" if hide else ""
    return (
        '(pin %s line (at %s %s %d) (length 2.54)%s '
        '(name "%s" (effects (font (size 1.27 1.27)))) '
        '(number "%s" (effects (font (size 1.27 1.27)))))'
        % (etype, _f(x), _f(y), ang, h, name, number)
    )


def _f(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def ic_symbol(name, ref, value, footprint, datasheet, description,
              left, right, top=(), bottom=(), width=20.32, pin_names_offset=1.016,
              tb_pitch=2.54, stacked=None):
    """Rectangle symbol.  Each side is a list of (number, name, etype) or None
    (gap).  Left/right listed top->bottom, top/bottom listed left->right.
    stacked: {visible pin number: [(number, name, etype), ...]} extra hidden
    pins placed on top of a visible pin (same net, e.g. several GND pads)."""
    p = 2.54
    n = max(len(left), len(right))
    half_h = (n - 1) / 2 * p + p
    half_w = width / 2
    y_top = half_h + (7.62 if top else 0)
    y_bot = -half_h - (7.62 if bottom else 0)
    pins = []
    where = {}

    def add(e, x, y, ang):
        pins.append(pin_text(e[2], x, y, ang, e[1], e[0]))
        where[e[0]] = (x, y, ang)

    for i, e in enumerate(left):
        if e:
            add(e, -half_w - p, ((n - 1) / 2 - i) * p, 0)
    for i, e in enumerate(right):
        if e:
            add(e, half_w + p, ((n - 1) / 2 - i) * p, 180)
    for side, ang, yy in ((top, 270, y_top + p), (bottom, 90, y_bot - p)):
        m = len(side)
        for j, e in enumerate(side):
            if e:
                add(e, (j - (m - 1) / 2) * tb_pitch, yy, ang)
    for vis, extra in (stacked or {}).items():
        x, y, ang = where[vis]
        for e in extra:
            # passive: hidden power_in pins would act as implicit global labels
            pins.append(pin_text("passive", x, y, ang, e[1], e[0], hide=True))
    text = """
(symbol "%(name)s"
  (pin_names (offset %(pno)s))
  (exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes)
  (duplicate_pin_numbers_are_jumpers no)
  (property "Reference" "%(ref)s" (at %(rx)s %(ry)s 0) (show_name no) (do_not_autoplace no) (effects (font (size 1.27 1.27)) (justify left)))
  (property "Value" "%(value)s" (at %(rx)s %(vy)s 0) (show_name no) (do_not_autoplace no) (effects (font (size 1.27 1.27)) (justify left)))
  (property "Footprint" "%(fp)s" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 1.27 1.27))))
  (property "Datasheet" "%(ds)s" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 1.27 1.27))))
  (property "Description" "%(desc)s" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 1.27 1.27))))
  (symbol "%(name)s_0_1"
    (rectangle (start %(x0)s %(y0)s) (end %(x1)s %(y1)s) (stroke (width 0.254) (type default)) (fill (type background))))
  (symbol "%(name)s_1_1" %(pins)s)
  (embedded_fonts no))
""" % dict(name=name, ref=ref, value=value, fp=footprint, ds=datasheet, desc=description,
           pno=_f(pin_names_offset), rx=_f(-half_w), ry=_f(y_top + (3.81 if top else 1.27)),
           vy=_f(y_bot - (3.81 if bottom else 1.27)),
           x0=_f(-half_w), y0=_f(y_top), x1=_f(half_w), y1=_f(y_bot), pins=" ".join(pins))
    return parse(text)


# Core2350B module pad numbering ------------------------------------------
# The module is a 25.4 x 25.4 mm board with a 10x10 grid of 2.54 mm holes:
# two rings (36 outer + 28 inner = 64 pads).  Waveshare's schematic shows
# the pads as four 2x8 headers; we number them 1..64 going counter-clockwise
# from the top-left corner: P1 (left edge) 1-16, P3 (bottom) 17-32,
# P4 (right) 33-48, P2 (top) 49-64.  Odd header pins are the outer ring.
CORE_BLOCKS = [
    ["GND", "GP0", "GP2", "GP1", "GP4", "GP3", "GP6", "GP5",
     "GP8", "GP7", "GP10", "GP9", "GP12", "GP11", "GP14", "GP13"],          # P1 left
    ["GND", "GP15", "GP17", "GP16", "GP19", "GP18", "GP21", "GP20",
     "GP23", "GP22", "GP25", "GP24", "GP27", "GP26", "GP29", "GP28"],       # P3 bottom
    ["GND", "GP30", "GP32", "GP31", "GP34", "GP33", "GP36", "GP35",
     "GP38", "GP37", "GP40", "GP39", "GP42", "GP41", "GP44", "GP43"],       # P4 right
    ["GND", "GP45", "GP47", "GP46", "BOOTSEL", "SWDIO", "USB_DM", "GND",
     "USB_DP", "SWCLK", "RUN", "ADC_VREF", "3V3_EN", "GND", "VBUS", "3V3"],  # P2 top
]


def core_pad_cell(n):
    """Grid cell (col,row) of pad n, top view, row 0 = edge with VBUS/3V3."""
    block, idx = divmod(n - 1, 16)
    k, even = divmod(idx, 2)
    if block == 0:
        return (0, k) if not even else (1, k)
    if block == 1:
        return (k, 9) if not even else (k, 8)
    if block == 2:
        return (9, 9 - k) if not even else (8, 9 - k)
    return (9 - k, 0) if not even else (9 - k, 1)


def core_pins():
    pins = {}
    for b, names in enumerate(CORE_BLOCKS):
        for i, nm in enumerate(names):
            pins[b * 16 + i + 1] = nm
    return pins


def core_symbol():
    pins = core_pins()
    by_name = {}
    for n, nm in pins.items():
        by_name.setdefault(nm, []).append(n)
    def pin(nm, et):
        return (str(by_name[nm][0]), nm, et)
    left = [pin("VBUS", "power_in"), None, pin("3V3", "power_out"), None,
            pin("3V3_EN", "input"), pin("ADC_VREF", "passive"), pin("RUN", "input"), pin("BOOTSEL", "input"),
            None, pin("SWCLK", "input"), pin("SWDIO", "bidirectional"), None,
            pin("USB_DP", "bidirectional"), pin("USB_DM", "bidirectional"), None]
    left += [pin("GP%d" % g, "bidirectional") for g in range(0, 16)]
    right = [pin("GP%d" % g, "bidirectional") for g in range(16, 48)]
    gnd = sorted(by_name["GND"])
    top = []
    bottom = [(str(gnd[0]), "GND", "power_in")]
    stacked = {str(gnd[0]): [(str(n), "GND", "power_in") for n in gnd[1:]]}
    return ic_symbol(
        "Core2350B", "U", "Core2350B", LIB + ":Waveshare_Core2350B",
        "https://www.waveshare.com/wiki/Core2350B0",
        "Waveshare Core2350B RP2350B core board (no-PSRAM variant), 64 pads on 2.54 mm grid, 25.4x25.4 mm",
        left, right, top, bottom, width=25.4, stacked=stacked)


def drv8323s_symbol():
    # DRV8323S, RTA (WQFN-40 6x6) pinout from TI SLVSDJ3D Table 6-3.
    L = [
        ("34", "INHA", "input"), ("36", "INHB", "input"), ("38", "INHC", "input"),
        None, None,
        ("35", "INLA", "input"), ("37", "INLB", "input"), ("39", "INLC", "input"),
        None,
        ("30", "ENABLE", "input"), ("31", "CAL", "input"),
        None,
        ("29", "~{SCS}", "input"), ("28", "SCLK", "input"),
        ("27", "SDI", "input"), ("26", "SDO", "open_collector"),
        ("25", "~{FAULT}", "open_collector"),
        None,
        ("23", "SOA", "output"), ("22", "SOB", "output"), ("21", "SOC", "output"),
        None,
        ("24", "VREF", "power_in"), ("33", "DVDD", "power_out"),
    ]
    R = [
        ("4", "VM", "power_in"), ("5", "VDRAIN", "input"),
        None,
        ("2", "CPH", "passive"), ("1", "CPL", "passive"), ("3", "VCP", "passive"),
        None,
        ("6", "GHA", "output"), ("7", "SHA", "passive"), ("8", "GLA", "output"),
        ("9", "SPA", "input"), ("10", "SNA", "input"),
        None,
        ("15", "GHB", "output"), ("14", "SHB", "passive"), ("13", "GLB", "output"),
        ("12", "SPB", "input"), ("11", "SNB", "input"),
        None,
        ("16", "GHC", "output"), ("17", "SHC", "passive"), ("18", "GLC", "output"),
        ("19", "SPC", "input"), ("20", "SNC", "input"),
    ]
    B = [("32", "AGND", "power_in"), ("40", "PGND", "power_in")]
    return ic_symbol(
        "DRV8323S", "U", "DRV8323SRTAR", LIB + ":Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias",
        "https://www.ti.com/lit/ds/symlink/drv8323.pdf",
        "65V 3-phase smart gate driver, SPI, 3x current-sense amplifiers, WQFN-40 (RTA)",
        L, R, (), B, width=20.32, tb_pitch=7.62, stacked={"40": [("41", "PAD", "power_in")]})


def mini560_symbol():
    return ic_symbol(
        "Mini560", "PS", "Mini560 5V", LIB + ":Mini560_Module",
        "", "Mini560 synchronous buck module, fixed 5 V out, up to ~20 V in (hand-soldered module)",
        [("1", "IN+", "power_in"), ("2", "IN-", "power_in")],
        [("3", "OUT+", "power_out"), ("4", "OUT-", "passive")], width=12.7)


def aon7544_symbol(sym_dir):
    s = stock_symbol(sym_dir, "Transistor_FET", "Q_NMOS_SSSGD_AvalancheRated")
    rename_symbol(s, "AON7544")
    # add D pins 6,7,8 + exposed pad 9 stacked (hidden) on pin 5
    unit = [u for u in find_all(s, "symbol") if any(isinstance(c, list) and c[0] == "pin" for c in u)][0]
    for n in ("6", "7", "8", "9"):
        unit.append(parse(pin_text("passive", 2.54, 5.08, 270, "D", n, hide=True)))
    set_prop(s, "Value", "AON7544")
    set_prop(s, "Footprint", LIB + ":DFN-8-1EP_3x3mm_P0.65mm_EP1.6x2.56mm_ThermalVias")
    set_prop(s, "Datasheet", "https://www.aosmd.com/res/datasheets/AON7544.pdf")
    set_prop(s, "Description", "30V 30A N-channel MOSFET, <5 mOhm @10V, DFN 3x3 EP (S=1-3, G=4, D=5-8+EP)")
    return s


SW_PSU_FP = "SW_Slide_SPDT_Angled_GSwitch_SS-12D37-G030"
BATT_FP = "Battery_AMASS_XT60PW-M_XT30PW-M_Wire"

# name -> (stock lib, stock name, footprint, lcsc, mpn, description override)
STOCK = {
    "R": ("Device", "R", "R_0402_1005Metric", "", ""),
    "R_Shunt": ("Device", "R", "R_2512_6332Metric", "C2994640", "HoLLR2512-3W-2mR-1%"),
    "C": ("Device", "C", "C_0402_1005Metric", "", ""),
    "CP": ("Device", "C_Polarized", "CP_Elec_8x10.5", "", ""),
    "SS34": ("Diode", "SS34", "D_SMA", "C8678", "SS34"),
    "B5819W": ("Device", "D_Schottky", "D_SOD-123", "C8598", "B5819W"),
    "SN65HVD230": ("Interface_CAN_LIN", "SN65HVD230", "SOIC-8_3.9x4.9mm_P1.27mm", "C12084", "SN65HVD230DR"),
    "LM75B": ("Sensor_Temperature", "LM75B", "SOIC-8_3.9x4.9mm_P1.27mm", "C34565", "LM75BD,118"),
    # G-Switch SS-12D37-G030: right-angle SPDT slide, DC 250 V 0.5 A (the C&K OS102011MA1Q
    # used before is only 100 mA at 12 V DC, below the 16.8 V battery)
    "SW_SPDT": ("Switch", "SW_SPDT", SW_PSU_FP, "C2848913", "SS-12D37-G030"),
    "SolderJumper_2_Open": ("Jumper", "SolderJumper_2_Open", "SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm", "", ""),
    "NetTie_2": ("Device", "NetTie_2", "NetTie-2_SMD_Pad0.5mm", "", ""),
    "Conn_PhaseWire": ("Connector_Generic", "Conn_01x01", "SolderWire-1.5sqmm_1x01_D1.7mm_OD3.9mm", "", ""),
    "Conn_XT60": ("Connector_Generic", "Conn_01x02", "AMASS_XT60PW-M_1x02_P7.20mm_Horizontal", "", "XT60PW-M"),
    "Conn_CAN_GH3": ("Connector_Generic_MountingPin", "Conn_01x03_MountingPin",
                     "JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal", "C514175", "SM03B-GHS-TB(LF)(SN)"),
    "Conn_SPI_GH6": ("Connector_Generic_MountingPin", "Conn_01x06_MountingPin",
                     "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal", "C133065", "SM06B-GHS-TB(LF)(SN)"),
    "Conn_5V_OUT": ("Connector_Generic_MountingPin", "Conn_01x02_MountingPin", "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal",
                    "C54582899", "XY-S2B-PH-SM4-TB"),
    "Fuse_Blade_Mini": ("Device", "Fuse", "Fuseholder_Blade_Mini_Keystone_3568", "C5249699", "3568"),
    "Polyfuse": ("Device", "Polyfuse", "Fuse_1206_3216Metric", "C126818", "1206L110THYR"),
    "Conn_SWD": ("Connector_Generic", "Conn_01x03", "PinHeader_1x03_P2.54mm_Vertical", "", ""),
    "MountingHole": ("Mechanical", "MountingHole", "MountingHole_3.2mm_M3", "", ""),
    "MountingHole_M2": ("Mechanical", "MountingHole", "MountingHole_2.2mm_M2", "", ""),
    "Conn_BattPad": ("Connector_Generic", "Conn_01x01", "SolderWire-2.5sqmm_1x01_D2.4mm_OD3.6mm", "", ""),
    # discrete board: battery XT60PW-M or XT30PW-M or wires, one footprint (fp_batt_xt)
    "Conn_Batt": ("Connector_Generic", "Conn_01x02", BATT_FP, "", "XT60PW-M / XT30PW-M / wires"),
    # discrete board: USB, SWD, BOOT and RUN to an off-board programming adapter
    "Conn_Prog_GH8": ("Connector_Generic_MountingPin", "Conn_01x08_MountingPin",
                      "JST_GH_SM08B-GHS-TB_1x08-1MP_P1.25mm_Horizontal", "C42376901", "SH-SM08B-GHS-TB(LF)(SN)"),
    # bare RP2350B variant (based on Raspberry Pi's RP2350 minimal design)
    "RP2350B": ("MCU_RaspberryPi", "RP2350B", "QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm_ThermalVias",
                "C42415655", "RP2350B"),
    "W25Q128JVS": ("Memory_Flash", "W25Q128JVS", "SOIC-8_5.3x5.3mm_P1.27mm", "C97521", "W25Q128JVSIQ"),
    "Crystal_GND24": ("Device", "Crystal_GND24", "Crystal_SMD_3225-4Pin_3.2x2.5mm", "C20625731", "ABM8-272-T3"),
    "SW_Push": ("Switch", "SW_Push", "SW_Push_1P1T_XKB_TS-1187A", "C318884", "TS-1187A-B-A-B"),
    "L_VREG": ("Device", "L", "L_Abracon_AOTA-B201610S", "C2042572", "VLS201612HBX-3R3M-1"),
    # ME6217C33M5G has the AP2112K pinout: 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT
    "ME6217C33": ("Regulator_Linear", "AP2112K-3.3", "SOT-23-5", "C427602", "ME6217C33M5G"),
    "AP63205WU": ("Regulator_Switching", "AP63205WU", "TSOT-23-6", "C2071056", "AP63205WU-7"),
    "L_Buck": ("Device", "L", "L_Sunlord_SWPA4030S", "C57269", "SWPA4030S4R7MT"),
    "USB_C_16P": ("Connector", "USB_C_Receptacle_USB2.0_16P", "USB_C_Receptacle_HRO_TYPE-C-31-M-12",
                  "C165948", "TYPE-C-31-M-12"),
    "GND": ("power", "GND", "", "", ""),
    "+1V1": ("power", "+1V1", "", "", ""),
    "+3V3": ("power", "+3V3", "", "", ""),
    "+5V": ("power", "+5V", "", "", ""),
    "VBUS": ("power", "VBUS", "", "", ""),
    "VBAT": ("power", "+BATT", "", "", ""),
    "PWR_FLAG": ("power", "PWR_FLAG", "", "", ""),
}

# footprints to copy from the stock library: name -> stock .pretty
STOCK_FOOTPRINTS = {
    "R_0402_1005Metric": "Resistor_SMD",
    "R_2512_6332Metric": "Resistor_SMD",
    "C_0402_1005Metric": "Capacitor_SMD",
    "C_0603_1608Metric": "Capacitor_SMD",
    "C_0805_2012Metric": "Capacitor_SMD",
    "C_1206_3216Metric": "Capacitor_SMD",
    "CP_Elec_8x10.5": "Capacitor_SMD",
    "CP_Elec_6.3x7.7": "Capacitor_SMD",
    "JST_GH_SM08B-GHS-TB_1x08-1MP_P1.25mm_Horizontal": "Connector_JST",
    "D_SMA": "Diode_SMD",
    "D_SOD-123": "Diode_SMD",
    "SOIC-8_3.9x4.9mm_P1.27mm": "Package_SO",
    "Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias": "Package_DFN_QFN",
    "DFN-8-1EP_3x3mm_P0.65mm_EP1.6x2.56mm_ThermalVias": "Package_DFN_QFN",
    "SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm": "Jumper",
    "NetTie-2_SMD_Pad0.5mm": "NetTie",
    "SolderWire-1.5sqmm_1x01_D1.7mm_OD3.9mm": "Connector_Wire",
    "AMASS_XT60PW-M_1x02_P7.20mm_Horizontal": "Connector_AMASS",
    "JST_GH_SM03B-GHS-TB_1x03-1MP_P1.25mm_Horizontal": "Connector_JST",
    "JST_GH_SM06B-GHS-TB_1x06-1MP_P1.25mm_Horizontal": "Connector_JST",
    "PinHeader_1x03_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal": "Connector_JST",
    "Fuse_1206_3216Metric": "Fuse",
    "Fuseholder_Blade_Mini_Keystone_3568": "Fuse",
    "MountingHole_3.2mm_M3": "MountingHole",
    "MountingHole_2.2mm_M2": "MountingHole",
    "SolderWire-2.5sqmm_1x01_D2.4mm_OD3.6mm": "Connector_Wire",
    "QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm_ThermalVias": "Package_DFN_QFN",
    "SOIC-8_5.3x5.3mm_P1.27mm": "Package_SO",
    "Crystal_SMD_3225-4Pin_3.2x2.5mm": "Crystal",
    "SW_Push_1P1T_XKB_TS-1187A": "Button_Switch_SMD",
    "L_Abracon_AOTA-B201610S": "Inductor_SMD",
    "SOT-23-5": "Package_TO_SOT_SMD",
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "Connector_USB",
    "TSOT-23-6": "Package_TO_SOT_SMD",
    "L_Sunlord_SWPA4030S": "Inductor_SMD",
}


def build_library(sym_dir):
    syms = {}
    for name, (lib, sname, fp, lcsc, mpn) in STOCK.items():
        s = stock_symbol(sym_dir, lib, sname)
        if name != sname:
            rename_symbol(s, name)
        if lib == "power":
            if name == "VBAT":
                set_prop(s, "Value", "VBAT")
                set_prop(s, "Description", "Power symbol: battery bus (4S LiPo, 12.8-16.8 V)")
            syms[name] = s
            continue
        set_prop(s, "Footprint", (LIB + ":" + fp) if fp else "")
        set_prop(s, "LCSC", lcsc)
        set_prop(s, "MPN", mpn)
        if name == "R_Shunt":
            set_prop(s, "Reference", "RS")
            set_prop(s, "Description", "Current shunt, 2512, 2 W")
        if name in ("SS34", "B5819W"):
            set_prop(s, "Value", name)
        if name == "B5819W":
            set_prop(s, "Description", "40V 1A Schottky diode, SOD-123")
        if name == "Conn_XT60":
            set_prop(s, "Value", "XT60PW-M")
            set_prop(s, "Description", "AMASS XT60 PCB plug, right angle. Pin 1 = '-' (GND), pin 2 = '+'")
        if name == "Fuse_Blade_Mini":
            set_prop(s, "Value", "30A ATM")
            set_prop(s, "Description", "PCB fuse holder for Mini (ATM/APM) blade fuses, 30 A, vertical entry "
                                       "(Keystone 3568). Fit a 30 A Mini blade fuse (not in the BOM)")
        if name == "Polyfuse":
            set_prop(s, "Value", "1.1A PTC")
            set_prop(s, "Description", "PTC resettable fuse, 1.1 A hold / 2.2 A trip, 8 V, 1206 "
                                       "(1206L110THYR; the rail is 5 V)")
        if name == "Conn_5V_OUT":
            set_prop(s, "Value", "5V OUT")
            set_prop(s, "Description", "5 V output for the main MCU board. JST PH 2 mm, side entry, SMD, 2 A "
                                       "(S2B-PH-SM4-TB; mates with a PHR-2 housing). "
                                       "Pin 1 = GND, pin 2 = 5 V (fused, reverse-blocked)")
        if name == "Conn_Batt":
            set_prop(s, "Value", "BATT")
            set_prop(s, "Description", "Battery input: AMASS XT60PW-M or XT30PW-M (right angle, bottom side), "
                                       "or 12-14 AWG wires in the XT60 holes. Pin 1 = '-' (GND), pin 2 = '+'")
        if name == "Conn_Prog_GH8":
            set_prop(s, "Value", "PROG")
            set_prop(s, "Description", "Programming / debug port to an off-board adapter (USB, SWD, BOOT, RUN). "
                                       "JST GH 1.25 mm, 8 pins, side entry, SMD")
        if name == "Conn_BattPad":
            set_prop(s, "Value", "BATT")
            set_prop(s, "Description", "Solder pad for a battery wire (2.5 mm^2 / 12-14 AWG)")
        if name == "Conn_PhaseWire":
            set_prop(s, "Value", "Phase")
            set_prop(s, "Description", "Solder pad for motor phase wire (1.5 mm^2 / 16 AWG)")
        if name == "Crystal_GND24":
            set_prop(s, "Value", "12MHz")
            set_prop(s, "Description", "12 MHz crystal, 10 pF load, 3225 (Abracon ABM8-272-T3, as in the RP2350 "
                                       "minimal design). Pins 1/3 crystal, 2/4 case GND")
        if name == "SW_Push":
            set_prop(s, "Description", "Tactile switch SPST-NO, 5.1x5.1 mm SMD (XKB TS-1187A-B-A-B)")
        if name == "L_VREG":
            set_prop(s, "Value", "3.3uH")
            set_prop(s, "Datasheet", "https://abracon.com/datasheets/AOTA-B201610S.pdf")
            set_prop(s, "Description", "3.3 uH inductor for the RP2350 core regulator. Fitted: TDK VLS201612HBX-3R3M-1 "
                                       "(non-polarised; deliberate deviation, the polarity-marked Abracon AOTA-B201610S3R3-101-T "
                                       "C42411119 was out of stock; check RP2350 guide limits). Footprint is the Abracon one")
        if name == "ME6217C33":
            set_prop(s, "Value", "ME6217C33M5G")
            set_prop(s, "Datasheet", "https://www.lcsc.com/product-detail/C427602.html")
            set_prop(s, "Description", "800 mA LDO, 3.3 V fixed, 2-6.5 V in, ceramic-cap stable, SOT-23-5 "
                                       "(1 VIN, 2 GND, 3 CE, 4 NC, 5 VOUT). Same LDO as the Core2350B")
        if name == "USB_C_16P":
            set_prop(s, "Value", "USB-C")
        if name == "AP63205WU":
            set_prop(s, "Value", "AP63205WU-7")
            set_prop(s, "Description", "2 A 1.1 MHz synchronous buck, fixed 5 V out, 3.8-32 V in (35 V abs max), "
                                       "TSOT-23-6 (1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 BST)")
        if name == "L_Buck":
            set_prop(s, "Value", "4.7uH")
            set_prop(s, "Description", "4.7 uH 2 A shielded power inductor, 4x4x3 mm (Sunlord SWPA4030S4R7MT)")
        if name == "W25Q128JVS":
            set_prop(s, "Value", "W25Q128JVSIQ")
        syms[name] = s
    syms["AON7544"] = aon7544_symbol(sym_dir)
    set_prop(syms["AON7544"], "LCSC", "C315567")
    set_prop(syms["AON7544"], "MPN", "AON7544")
    syms["DRV8323S"] = drv8323s_symbol()
    set_prop(syms["DRV8323S"], "LCSC", "C701784")
    set_prop(syms["DRV8323S"], "MPN", "DRV8323SRTAR")
    syms["Core2350B"] = core_symbol()
    set_prop(syms["Core2350B"], "LCSC", "")
    set_prop(syms["Core2350B"], "MPN", "Waveshare Core2350B (no PSRAM)")
    syms["Mini560"] = mini560_symbol()
    set_prop(syms["Mini560"], "LCSC", "")
    set_prop(syms["Mini560"], "MPN", "Mini560 5V")
    return syms


def write_library(syms, path):
    tree = ["kicad_symbol_lib", ["version", "20251024"], ["generator", Q("bldc_gen")],
            ["generator_version", Q("10.0")]]
    for name in sorted(syms):
        tree.append(syms[name])
    with open(path, "w") as f:
        f.write(dumps(tree) + "\n")


def symbol_pins(sym):
    """List of pins: dict(num, name, x, y, ang, hidden, etype) in lib coords."""
    out = []
    for sub in find_all(sym, "symbol"):
        for p in find_all(sub, "pin"):
            at = find(p, "at")
            hidden = any(isinstance(c, list) and c[0] == "hide" and c[1] == "yes" for c in p) or "hide" in p[1:3]
            out.append(dict(num=str(find(p, "number")[1]), name=str(find(p, "name")[1]),
                            x=float(at[1]), y=float(at[2]), ang=int(float(at[3])),
                            hidden=hidden, etype=p[1]))
    return out


# --------------------------------------------------------------------------
# Footprints
# --------------------------------------------------------------------------

def fp_header(name, descr, tags, attr, ref_y, val_y):
    return """(footprint "%s"
  (version 20260206) (generator "bldc_gen") (generator_version "10.0") (layer "F.Cu")
  (descr "%s") (tags "%s")
  (property "Reference" "REF**" (at 0 %s 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "%s" (at 0 %s 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (attr %s)
""" % (name, descr, tags, _f(ref_y), name, _f(val_y), attr)


def rect(layer, x0, y0, x1, y1, w):
    return ('  (fp_rect (start %s %s) (end %s %s) (stroke (width %s) (type solid)) (fill no) (layer "%s"))\n'
            % (_f(x0), _f(y0), _f(x1), _f(y1), _f(w), layer))


def fp_core2350b():
    s = fp_header("Waveshare_Core2350B",
                  "Waveshare Core2350B module, 25.4x25.4 mm, 64 plated holes on a 2.54 mm 10x10 grid (two rings). "
                  "Pads numbered P1 1-16 (left), P3 17-32 (bottom), P4 33-48 (right), P2 49-64 (top).",
                  "RP2350 RP2350B Waveshare Core2350B module", "through_hole", -14.2, 14.2)
    s += rect("F.SilkS", -12.82, -12.82, 12.82, 12.82, 0.12)
    s += rect("F.Fab", -12.7, -12.7, 12.7, 12.7, 0.1)
    s += rect("F.CrtYd", -13.2, -13.2, 13.2, 13.2, 0.05)
    s += ('  (fp_text user "${REFERENCE}" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))\n')
    s += ('  (fp_text user "USB FPC" (at 4.5 -8.5 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n')
    names = core_pins()
    for n in range(1, 65):
        c, r = core_pad_cell(n)
        x, y = (c - 4.5) * 2.54, (r - 4.5) * 2.54
        shape = "rect" if n == 1 else "circle"
        s += ('  (pad "%d" thru_hole %s (at %s %s) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % (n, shape, _f(x), _f(y)))
        if names[n] in ("GND",):
            pass
    s += ")\n"
    return s


# Mini560 module footprint.  !!! PLACEHOLDER GEOMETRY !!!
# Measured dimensions were not available; the values below are estimated from
# a product photo.  Measure your module and fix these constants.
MINI560_W = 20.0     # board length along the IN->OUT axis (mm)
MINI560_H = 12.0     # board width (mm)
MINI560_PAD_X = 8.6  # |x| of the terminal pads (centre)
MINI560_PAD_Y = 3.9  # |y| of the terminal pads (centre)


# G-Switch SS-12D37-G030 (datasheet drawing SS-12D37-VGXXX, 2016-05-29), right-angle
# mounting.  Origin: middle pin (common).  +y points out of the board edge: the
# body's front face (lever side) is at y = SS12_FRONT and goes on the edge line,
# the 2 x 2 mm lever overhangs by 3.0 mm (G030).
SS12_FRONT = 5.65      # pin row to front face (5.8 overall minus the 0.3 pin / 2)
SS12_BODY = (8.7, 4.7, 4.4)   # width, depth, height
SS12_LEVER = 3.0


def fp_ss12d37():
    name = SW_PSU_FP
    w, d = SS12_BODY[0] / 2, SS12_BODY[1]
    y0, y1 = SS12_FRONT - d, SS12_FRONT
    s = fp_header(name,
                  "G-Switch SS-12D37-G030 slide switch, SPDT, right angle, DC 250 V 0.5 A, 8.7x4.7x4.4 mm body, "
                  "3 mm lever; the front face goes on the board edge (Dwgs.User line)",
                  "slide switch SPDT right angle SS-12D37", "through_hole", -1.9, y1 + SS12_LEVER + 1.2)
    s += rect("F.Fab", -w, y0, w, y1, 0.1)
    s += rect("F.Fab", -1.0, y1, 1.0, y1 + SS12_LEVER, 0.1)
    s += rect("F.CrtYd", -5.05, -1.1, 5.05, y1 + SS12_LEVER + 0.25, 0.05)
    s += ('  (fp_line (start %s %s) (end %s %s) (stroke (width 0.1) (type dash)) (layer "Dwgs.User"))\n'
          % (_f(-w - 1), _f(y1), _f(w + 1), _f(y1)))
    s += ('  (fp_text user "board edge" (at 0 %s 0) (layer "Dwgs.User") (effects (font (size 0.6 0.6) (thickness 0.1))))\n'
          % _f(y1 - 0.6))
    # silkscreen: rear edge of the body and a pin-1 mark
    s += ('  (fp_line (start %s %s) (end %s %s) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))\n'
          % (_f(-w - 0.12), _f(y0 - 0.12), _f(w + 0.12), _f(y0 - 0.12)))
    s += ('  (fp_text user "${REFERENCE}" (at 0 %s 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
          % _f((y0 + y1) / 2))
    for n, x in (("1", -2.0), ("2", 0.0), ("3", 2.0)):
        s += ('  (pad "%s" thru_hole %s (at %s 0) (size 1.4 1.4) (drill 0.8) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % (n, "rect" if n == "1" else "circle", _f(x)))
    for x in (-4.15, 4.15):   # mounting legs: 0.7 x 1.7 mm slots, 3.3 mm in front of the pins
        s += ('  (pad "" thru_hole oval (at %s 3.3) (size 1.3 2.3) (drill oval 0.8 1.8) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % _f(x))
    s += ('  (model "../%s.3dshapes/%s.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n'
          % (LIB, name))
    s += ")\n"
    return s


# Battery input of the discrete board: one footprint for an AMASS XT60PW-M, an
# XT30PW-M or plain wires, so the choice is made at assembly.  Origin: XT60 pin 1.
# Both connectors are right angle with the mating face (-y) on the board edge
# (the female housing wraps around the male, so neither may sit back from it):
#   XT60PW-M: pins (0, 0) and (7.2, 0), 2.7 mm drill; face at y = -16.35.  The
#             same holes take 12-14 AWG wires (inserted from the side away from
#             the connector body).
#   XT30PW-M: pins 5 mm apart at y = -3.25, centred on the XT60 (x 1.1 and 6.1),
#             1.9 mm drill; its face (13.1 mm in front of its pins) also lands on
#             y = -16.35.
# The two rows put each pole on the same side for both connectors (same housing
# shape, mounted the same way up); pad 1 = '-' as in the XT60PW-M footprint.
# CHECK the polarity against real parts before soldering a connector.
BATT_XT60_FACE = 16.35
BATT_XT30 = ((1.1, -3.25), (6.1, -3.25))


def fp_batt_xt():
    name = BATT_FP
    s = fp_header(name,
                  "Battery input: AMASS XT60PW-M or XT30PW-M (right angle, mating face on the board edge, "
                  "Dwgs.User line), or 12-14 AWG wires in the XT60 holes. Pad 1 = '-', pad 2 = '+'",
                  "XT60 XT30 battery connector wire", "through_hole", 4.2, -17.6)
    f = BATT_XT60_FACE
    s += rect("F.Fab", -4.15, -f, 11.35, 1.85, 0.1)                       # XT60 housing
    s += rect("F.Fab", 3.6 - 4.95, -f, 3.6 + 4.95, BATT_XT30[0][1] - 4.1, 0.1)   # XT30 housing
    s += rect("F.CrtYd", -4.65, -f - 0.5, 11.85, 2.6, 0.05)
    s += ('  (fp_line (start -5.5 %s) (end 12.7 %s) (stroke (width 0.1) (type dash)) (layer "Dwgs.User"))\n'
          % (_f(-f), _f(-f)))
    s += ('  (fp_text user "board edge" (at 3.6 %s 0) (layer "Dwgs.User") '
          '(effects (font (size 0.6 0.6) (thickness 0.1))))\n' % _f(-f + 0.6))
    s += ('  (fp_text user "${REFERENCE}" (at 3.6 -10 0) (layer "F.Fab") '
          '(effects (font (size 1 1) (thickness 0.15))))\n')
    for txt, x in (("-", 0.0), ("+", 7.2)):
        s += ('  (fp_text user "%s" (at %s 3.2 0) (layer "F.SilkS") (effects (font (size 1.5 1.5) (thickness 0.25))))\n'
              % (txt, _f(x)))
    s += ('  (pad "1" thru_hole roundrect (at 0 0) (size 4.1 4.1) (drill 2.7) (layers "*.Cu" "*.Mask") '
          '(roundrect_rratio 0.1) (remove_unused_layers no))\n')
    s += ('  (pad "2" thru_hole circle (at 7.2 0) (size 4.1 4.1) (drill 2.7) (layers "*.Cu" "*.Mask") '
          '(remove_unused_layers no))\n')
    for n, (x, y) in zip(("1", "2"), BATT_XT30):
        s += ('  (pad "%s" thru_hole circle (at %s %s) (size 3.3 3.3) (drill 1.9) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % (n, _f(x), _f(y)))
    for x in (-3.15, 10.35):        # XT60 support legs
        s += ('  (pad "" thru_hole rect (at %s -6) (size 0.9 2) (drill oval 0.6 1.7) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % _f(x))
    for x in (3.6 - 5.5, 3.6 + 5.5):   # XT30 support pegs
        s += ('  (pad "" thru_hole circle (at %s %s) (size 1.4 1.4) (drill 1) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % (_f(x), _f(BATT_XT30[0][1] - 10)))
    s += ('  (model "../%s.3dshapes/%s" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n'
          % (LIB, gen_3d.MODELS["AMASS_XT60PW-M_1x02_P7.20mm_Horizontal"][1]))
    s += ('  (model "../%s.3dshapes/%s" (hide yes) (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n'
          % (LIB, gen_3d.MODELS["_xt30pw_m_in_" + name][1]))
    s += ")\n"
    return s


def fp_mini560():
    s = fp_header("Mini560_Module",
                  "Mini560 5V buck module, soldered flat or on pins. PLACEHOLDER GEOMETRY: verify against the real module.",
                  "Mini560 buck module", "through_hole", -MINI560_H / 2 - 1.5, MINI560_H / 2 + 1.5)
    w, h = MINI560_W / 2, MINI560_H / 2
    s += rect("F.SilkS", -w - 0.12, -h - 0.12, w + 0.12, h + 0.12, 0.12)
    s += rect("F.Fab", -w, -h, w, h, 0.1)
    s += rect("F.CrtYd", -w - 0.5, -h - 0.5, w + 0.5, h + 0.5, 0.05)
    s += ('  (fp_text user "VERIFY DIMENSIONS" (at 0 0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n')
    s += ('  (fp_text user "IN" (at %s 0 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
          % _f(-w + 1.6))
    s += ('  (fp_text user "OUT" (at %s 0 90) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
          % _f(w - 1.6))
    pads = [("1", -MINI560_PAD_X, MINI560_PAD_Y, "rect"),   # IN+
            ("2", -MINI560_PAD_X, -MINI560_PAD_Y, "oval"),  # IN-
            ("3", MINI560_PAD_X, MINI560_PAD_Y, "oval"),    # OUT+
            ("4", MINI560_PAD_X, -MINI560_PAD_Y, "oval")]   # OUT-
    for n, x, y, shape in pads:
        s += ('  (pad "%s" thru_hole %s (at %s %s) (size 2 3) (drill 1.1) (layers "*.Cu" "*.Mask") '
              '(remove_unused_layers no))\n' % (n, shape, _f(x), _f(y)))
    s += ")\n"
    return s


# 3D models the stock footprints point at but KiCad's 3D library does not ship.
# The nearest stock model where one fits; otherwise our own model from
# tools/gen_3d.py in lib/bldc_dual_driver.3dshapes.  KiCad resolves a relative
# model path against the footprint library folder, so "../<lib>.3dshapes/..."
# works from every variant project.
MODEL_SUBSTITUTES = {
    # 1.6x2.56 vs 1.55x2.4 mm exposed pad: same package body
    "DFN-8-1EP_3x3mm_P0.65mm_EP1.6x2.56mm_ThermalVias":
        "${KICAD10_3DMODEL_DIR}/Package_DFN_QFN.3dshapes/DFN-8-1EP_3x3mm_P0.65mm_EP1.55x2.4mm.step",
    # DRV8323 RHA0040B: 6x6 mm, 40 pins at 0.5 mm, 0.9 mm high
    "Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias":
        "${KICAD10_3DMODEL_DIR}/Package_DFN_QFN.3dshapes/QFN-40-1EP_6x6mm_P0.5mm_EP4.6x4.6mm.step",
}


def model_path(name):
    if name in gen_3d.MODELS:
        return "../%s.3dshapes/%s" % (LIB, gen_3d.MODELS[name][1])
    return MODEL_SUBSTITUTES.get(name)


def write_footprints(fp_dir, outdir):
    os.makedirs(outdir, exist_ok=True)
    gen_3d.write_models(os.path.join(os.path.dirname(outdir), LIB + ".3dshapes"))
    for name, lib in STOCK_FOOTPRINTS.items():
        src = os.path.join(fp_dir, lib + ".pretty", name + ".kicad_mod")
        with open(src) as f:
            data = f.read()
        if model_path(name):
            data, n = re.subn(r'\(model "[^"]*"', lambda m: '(model "%s"' % model_path(name), data, count=1)
            assert n == 1, name
        with open(os.path.join(outdir, name + ".kicad_mod"), "w") as f:
            f.write(data)
    with open(os.path.join(outdir, "Waveshare_Core2350B.kicad_mod"), "w") as f:
        f.write(fp_core2350b())
    with open(os.path.join(outdir, "Mini560_Module.kicad_mod"), "w") as f:
        f.write(fp_mini560())
    with open(os.path.join(outdir, SW_PSU_FP + ".kicad_mod"), "w") as f:
        f.write(fp_ss12d37())
    with open(os.path.join(outdir, BATT_FP + ".kicad_mod"), "w") as f:
        f.write(fp_batt_xt())


# --------------------------------------------------------------------------
# Schematic writer
# --------------------------------------------------------------------------

POWER_NETS = {"GND", "+3V3", "+5V", "VBUS", "VBAT", "+1V1"}
DOWN_POWER = {"GND"}           # symbols whose body hangs below the pin
GRID = 1.27


def snap(v):
    return round(round(v / GRID) * GRID, 4)


def rot_vec(x, y, rot):
    for _ in range((rot // 90) % 4):
        x, y = y, -x
    return x, y


def lib_dir_to_screen(ang):
    # stub direction (away from the body) in screen coords, before rotation
    return {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[ang]


def label_angle(d):
    return {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}[d]


def power_rot(net, d):
    if net in DOWN_POWER:
        return {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[d]
    return {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[d]


def eff(size=1.27, justify=None, hide=False):
    e = ["effects", ["font", ["size", _f(size), _f(size)]]]
    if justify:
        e.append(["justify"] + justify.split())
    return e


class Sheet:
    def __init__(self, fname, title, paper, instances, page_note=""):
        """instances: list of (path, suffix) — path is the sheet instance path
        ("/<root uuid>" for root, "/<root uuid>/<sheet uuid>" for sub sheets)."""
        self.fname = fname
        self.title = title
        self.paper = paper
        self.instances = instances
        self.uuid = uid("sheet-file", fname)
        self.items = []
        self.libs = set()
        self.pwr = 0
        self.labels = {}       # local label name -> count
        self.hier = {}         # hierarchical label name -> shape
        self.parts = []        # (ref template, libname, value, footprint, props)
        self.n = 0

    def _u(self, *k):
        self.n += 1
        return uid(self.fname, self.n, *k)

    # -- primitives -------------------------------------------------------
    def wire(self, a, b):
        self.items.append(["wire", ["pts", ["xy", num(a[0]), num(a[1])], ["xy", num(b[0]), num(b[1])]],
                           ["stroke", ["width", "0"], ["type", "default"]], ["uuid", Q(self._u("w"))]])

    def junction(self, p):
        self.items.append(["junction", ["at", num(p[0]), num(p[1])], ["diameter", "0"],
                           ["color", "0", "0", "0", "0"], ["uuid", Q(self._u("j"))]])

    def no_connect(self, p):
        self.items.append(["no_connect", ["at", num(p[0]), num(p[1])], ["uuid", Q(self._u("nc"))]])

    def label(self, net, p, d):
        """Attach net `net` at point p; d = direction pointing away from the part."""
        if net in POWER_NETS:
            self.power(net, p, power_rot(net, d))
            return
        ang = label_angle(d)
        just = "left bottom" if ang in (0, 90) else "right bottom"
        self.items.append(["label", Q(net), ["at", num(p[0]), num(p[1]), str(ang)],
                           eff(justify=just), ["uuid", Q(self._u("l", net))]])
        self.labels[net] = self.labels.get(net, 0) + 1

    def hier_label(self, net, shape, p, ang=180):
        just = "right" if ang == 180 else "left"
        self.items.append(["hierarchical_label", Q(net), ["shape", shape],
                           ["at", num(p[0]), num(p[1]), str(ang)], eff(justify=just),
                           ["uuid", Q(self._u("h", net))]])
        self.hier[net] = shape

    def port(self, net, shape, x, y, length=12.7):
        """Hierarchical label at (x,y) wired to a local label of the same name."""
        x, y = snap(x), snap(y)
        self.hier_label(net, shape, (x, y), 180)
        self.wire((x, y), (x + length, y))
        self.label(net, (x + length, y), (1, 0))

    def text(self, s, x, y, size=1.27):
        self.items.append(["text", Q(s), ["exclude_from_sim", "no"], ["at", num(x), num(y), "0"],
                           eff(size=size, justify="left top"), ["uuid", Q(self._u("t"))]])

    def power(self, net, p, rot):
        self.pwr += 1
        lib = "PWR_FLAG" if net == "PWR_FLAG" else net
        ref = "#FLG" if net == "PWR_FLAG" else "#PWR"
        self._symbol(lib, ref + "@%02d" % self.pwr, p[0], p[1], rot, value=net, power=True)

    # -- symbols ------------------------------------------------------------
    def _symbol(self, libname, ref, x, y, rot, value=None, footprint=None, props=None,
                power=False, dnp=False, refpos=None):
        sym = LIBSYMS[libname]
        self.libs.add(libname)
        props = dict(props or {})
        value = value if value is not None else get_prop(sym, "Value")
        fp = footprint if footprint is not None else get_prop(sym, "Footprint")
        if footprint and ":" not in footprint:
            fp = LIB + ":" + footprint
        in_bom = find(sym, "in_bom")[1] if find(sym, "in_bom") else "yes"
        if dnp:
            in_bom = "no"
        on_board = find(sym, "on_board")[1] if find(sym, "on_board") else "yes"
        u = self._u("s", ref)
        refs = [(path, ref.replace("@", suf)) for path, suf in self.instances]
        hide_rv = power
        if refpos is None:
            refpos = ((x + 2.54, y - 1.27, "left"), (x + 2.54, y + 1.27, "left"))
        (rx, ry, rj), (vx, vy, vj) = refpos
        node = ["symbol", ["lib_id", Q(LIB + ":" + libname)], ["at", num(x), num(y), str(rot)],
                ["unit", "1"], ["body_style", "1"], ["exclude_from_sim", "no"], ["in_bom", in_bom],
                ["on_board", on_board], ["in_pos_files", "yes"], ["dnp", "yes" if dnp else "no"],
                ["uuid", Q(u)]]

        def prop(k, v, px, py, hide, just=None):
            p = ["property", Q(k), Q(v), ["at", num(px), num(py), "0"], ["show_name", "no"],
                 ["do_not_autoplace", "no"]]
            if hide:
                p.append(["hide", "yes"])
            p.append(eff(justify=just))
            return p

        node.append(prop("Reference", refs[0][1], rx, ry, hide_rv, rj))
        node.append(prop("Value", value, vx, vy, False if not power else (libname == "PWR_FLAG" and False), vj))
        node.append(prop("Footprint", fp, x, y, True))
        node.append(prop("Datasheet", get_prop(sym, "Datasheet"), x, y, True))
        node.append(prop("Description", get_prop(sym, "Description"), x, y, True))
        if not power:
            for k in ("LCSC", "MPN"):
                props.setdefault(k, get_prop(sym, k))
            for k, v in props.items():
                node.append(prop(k, v, x, y, True))
        for pn in sorted({p["num"] for p in symbol_pins(sym)}, key=lambda s: (len(s), s)):
            node.append(["pin", Q(pn), ["uuid", Q(uid(u, "pin", pn))]])
        inst = ["project", Q(PROJECT)]
        for path, r in refs:
            inst.append(["path", Q(path), ["reference", Q(r)], ["unit", "1"]])
        node.append(["instances", inst])
        self.items.append(node)
        if not power and in_bom == "yes":
            self.parts.append(dict(refs=[r for _, r in refs], lib=libname, value=value, footprint=fp,
                                   lcsc=props.get("LCSC", ""), mpn=props.get("MPN", ""), dnp=dnp))
        return sym

    def place(self, libname, ref, x, y, rot=0, nets=None, value=None, footprint=None, props=None,
              stub=2.54, dnp=False, refpos=None):
        """Place a part and attach a net to every pin.

        nets: {pin number: net}.  net "NC" -> no-connect flag, "~" -> caller wires it.
        Pins stacked on the same spot (hidden duplicates) need only one entry.
        Returns {pin number: (x, y)} of pin connection points."""
        x, y = snap(x), snap(y)
        sym = LIBSYMS[libname]
        pins = symbol_pins(sym)
        pos = {}
        groups = {}
        for p in pins:
            dx, dy = rot_vec(p["x"], -p["y"], rot)
            pt = (round(x + dx, 4), round(y + dy, 4))
            pos[p["num"]] = pt
            groups.setdefault(pt, []).append(p)
        if refpos is None:
            xs = [pt[0] for pt in pos.values()] or [x]
            ys = [pt[1] for pt in pos.values()] or [y]
            if len(pins) == 2 and xs[0] == xs[1]:      # vertical 2-pin part
                refpos = ((x + 2.54, y - 1.27, "left"), (x + 2.54, y + 1.27, "left"))
            elif len(pins) == 2 and ys[0] == ys[1]:    # horizontal 2-pin part
                refpos = ((x, y - 3.81, None), (x, y + 3.81, None))
            elif len(pins) <= 1:
                refpos = ((x + 2.54, y - 2.54, "left"), (x + 2.54, y + 2.54, "left"))
            else:
                refpos = ((min(xs) + 2.54, min(ys) - 5.08, "left"), (min(xs) + 2.54, max(ys) + 5.08, "left"))
        self._symbol(libname, ref, x, y, rot, value=value, footprint=footprint, props=props, dnp=dnp,
                     refpos=refpos)
        self.dirs = {}
        for pt, group in groups.items():
            vis = [p for p in group if not p["hidden"]] or group
            for p in group:
                self.dirs[p["num"]] = rot_vec(*lib_dir_to_screen(vis[0]["ang"]), rot)
        nets = nets or {}
        unknown = set(nets) - set(pos)
        if unknown:
            raise ValueError("%s: unknown pins %s" % (ref, sorted(unknown)))
        for pt, group in groups.items():
            assigned = [nets[p["num"]] for p in group if p["num"] in nets]
            if not assigned:
                raise ValueError("%s (%s): pin(s) %s not assigned" % (ref, libname, [p["num"] for p in group]))
            if len(set(assigned)) != 1:
                raise ValueError("%s: stacked pins with different nets %s" % (ref, assigned))
            net = assigned[0]
            vis = [p for p in group if not p["hidden"]] or group
            d = rot_vec(*lib_dir_to_screen(vis[0]["ang"]), rot)
            if net == "NC":
                self.no_connect(pt)
            elif net == "~":
                pass
            else:
                end = (round(pt[0] + d[0] * stub, 4), round(pt[1] + d[1] * stub, 4))
                self.wire(pt, end)
                self.label(net, end, d)
        self.last_pos = pos
        return pos

    def tie(self, pts, net, d, stub=2.54):
        """Join pins on one side (same x, or same y) to one net with a single
        bus segment and one power symbol / label, instead of one per pin.
        pts: pin points; d: stub direction away from the part."""
        ends = [(round(p[0] + d[0] * stub, 4), round(p[1] + d[1] * stub, 4)) for p in pts]
        for p, e in zip(pts, ends):
            self.wire(p, e)
        horiz = d[1] == 0              # stubs horizontal -> bus runs vertically
        key = (lambda e: e[1]) if horiz else (lambda e: e[0])
        ends.sort(key=key)
        up = net not in DOWN_POWER
        # bus goes towards the power symbol: up for supplies, down for GND
        far = ends[0] if (up or not horiz) else ends[-1]
        tip_dir = ((0, -1) if up else (0, 1)) if horiz else d
        tip = (round(far[0] + tip_dir[0] * 2.54, 4), round(far[1] + tip_dir[1] * 2.54, 4))
        self.wire(ends[0], ends[-1]) if len(ends) > 1 else None
        self.wire(far, tip)
        for e in ends:
            if len(ends) > 1 and (e not in (ends[0], ends[-1]) or e == far):
                self.junction(e)
        self.label(net, tip, tip_dir)

    def flag(self, net, x, y):
        """PWR_FLAG on net: flag pin wired down to a power symbol / label."""
        x, y = snap(x), snap(y)
        self.power("PWR_FLAG", (x, y), 0)
        self.wire((x, y), (x, y + 2.54))
        self.label(net, (x, y + 2.54), (0, 1))

    # -- output ------------------------------------------------------------
    def sexp(self, extra=()):
        libsyms = ["lib_symbols"]
        for name in sorted(self.libs):
            s = copy.deepcopy(LIBSYMS[name])
            s[1] = Q(LIB + ":" + name)
            libsyms.append(s)
        tree = ["kicad_sch", ["version", "20260306"], ["generator", Q("eeschema")],
                ["generator_version", Q("10.0")], ["uuid", Q(self.uuid)], ["paper", Q(self.paper)],
                ["title_block", ["title", Q(self.title)], ["date", Q(DATE)], ["rev", Q(REV)],
                 ["company", Q("bldc-dual-driver")],
                 ["comment", "1", Q("Generated by tools/gen_project.py - edit the generator, not this file, "
                                    "or stop regenerating once hand edits start")]],
                libsyms]
        tree += self.items
        tree += list(extra)
        tree.append(["embedded_fonts", "no"])
        return tree

    def write(self, extra=()):
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, self.fname), "w") as f:
            f.write(dumps(self.sexp(extra)) + "\n")

    def check_labels(self):
        bad = {k: v for k, v in self.labels.items() if v < 2}
        return bad


def sheet_symbol(name, fname, x, y, w, h, pins, page, root_path, root_uuid, sheet_uuid):
    """pins: list of (name, shape, side 'L'/'R', y offset)"""
    node = ["sheet", ["at", num(x), num(y)], ["size", num(w), num(h)], ["exclude_from_sim", "no"],
            ["in_bom", "yes"], ["on_board", "yes"], ["dnp", "no"], ["fields_autoplaced", "yes"],
            ["stroke", ["width", "0.1524"], ["type", "solid"]], ["fill", ["color", "0", "0", "0", "0"]],
            ["uuid", Q(sheet_uuid)],
            ["property", Q("Sheetname"), Q(name), ["at", num(x), num(y - 0.7116), "0"], ["show_name", "no"],
             ["do_not_autoplace", "no"], eff(justify="left bottom")],
            ["property", Q("Sheetfile"), Q(fname), ["at", num(x), num(y + h + 0.5846), "0"], ["show_name", "no"],
             ["do_not_autoplace", "no"], eff(justify="left top")]]
    for pname, shape, side, oy in pins:
        px = x if side == "L" else x + w
        ang = 180 if side == "L" else 0
        node.append(["pin", Q(pname), shape, ["at", num(px), num(y + oy), str(ang)],
                     ["uuid", Q(uid(sheet_uuid, "pin", pname))],
                     eff(justify="left" if side == "L" else "right")])
    node.append(["instances", ["project", Q(PROJECT), ["path", Q(root_path), ["page", Q(page)]]]])
    return node


# --------------------------------------------------------------------------
# Design
# --------------------------------------------------------------------------

ROOT_UUID = SHEET_POWER = SHEET_M1 = SHEET_M2 = SHEET_MCU = None
# page numbers per variant: root is always 1
PAGES = {"core": dict(power="2", m1="3", m2="4"),
         "bare": dict(mcu="2", power="3", m1="4", m2="5"),
         "discrete": dict(mcu="2", power="3", m1="4", m2="5")}


def set_variant(name):
    """Point the module-level project state at one variant."""
    global VARIANT, PROJECT, OUT_DIR, LIB_REL, UID_PREFIX
    global ROOT_UUID, SHEET_POWER, SHEET_M1, SHEET_M2, SHEET_MCU
    v = VARIANTS[name]
    VARIANT, PROJECT, OUT_DIR, LIB_REL, UID_PREFIX = name, v["project"], v["out"], v["lib_rel"], v["uid_prefix"]
    ROOT_UUID = uid("sheet-file", PROJECT + ".kicad_sch")
    SHEET_POWER = uid("sheet-symbol", "power")
    SHEET_M1 = uid("sheet-symbol", "motor1")
    SHEET_M2 = uid("sheet-symbol", "motor2")
    SHEET_MCU = uid("sheet-symbol", "mcu")

# Motor sheet interface: (name, shape)
MOTOR_PORTS = [
    ("INHA", "input"), ("INHB", "input"), ("INHC", "input"),
    ("ENABLE", "input"), ("CAL", "input"),
    ("nSCS", "input"), ("SCLK", "input"), ("SDI", "input"), ("SDO", "output"),
    ("nFAULT", "output"),
    ("SOA", "output"), ("SOB", "output"), ("SOC", "output"),
    ("SDA", "bidirectional"), ("SCL", "input"), ("TEMP_A0", "input"),
]

# RP2350B GPIO allocation (Core2350B pads).  Based on docs/rp2350b-core-pins.csv
# with the changes documented in docs/design-notes.md.
GPIO = {
    16: "DRV_ENABLE", 17: "DRV_CAL", 18: "M1_nFAULT", 19: "M2_nFAULT",
    20: "M1_DRV_CS", 21: "M2_DRV_CS",
    22: "M1_PWM_A", 23: "M1_PWM_B", 24: "M1_PWM_C",
    25: "M2_PWM_A", 26: "M2_PWM_B", 27: "M2_PWM_C",
    28: "CAN_TX", 29: "CAN_RX",
    30: "ENC2_CS", 31: "SPI2_SCK", 32: "SPI2_MISO", 37: "SPI2_MOSI",
    33: "ENC1_CS", 34: "SPI1_SCK", 35: "SPI1_MOSI", 36: "SPI1_MISO",
    38: "I2C_SDA", 39: "I2C_SCL",
    41: "M1_SOA", 42: "M1_SOB", 43: "M1_SOC",
    44: "M2_SOA", 45: "M2_SOB", 46: "M2_SOC",
    47: "VBAT_SENSE",
}


def motor_sheet():
    sh = Sheet("motor_driver.kicad_sch", "Motor channel (DRV8323S + 3 half bridges)", "A3",
               [("/%s/%s" % (ROOT_UUID, SHEET_M1), "1"), ("/%s/%s" % (ROOT_UUID, SHEET_M2), "2")])
    # interface
    sh.text("Interface", 20.32, 30.48, 2)
    for i, (n, shape) in enumerate(MOTOR_PORTS):
        sh.port(n, shape, 25.4, 40.64 + i * 5.08)

    # gate driver
    drv = dict(zip(
        ["34", "35", "36", "37", "38", "39", "30", "31", "29", "28", "27", "26", "25", "23", "22", "21", "24", "33"],
        ["INHA", "~", "INHB", "~", "INHC", "~", "ENABLE", "CAL", "nSCS", "SCLK", "SDI", "SDO", "nFAULT",
         "SOA", "SOB", "SOC", "+3V3", "DVDD"]))
    drv.update({"4": "~", "5": "~", "2": "CPH", "1": "CPL", "3": "VCP",
                "6": "GHA", "7": "SHA", "8": "GLA", "9": "SPA", "10": "SNA",
                "15": "GHB", "14": "SHB", "13": "GLB", "12": "SPB", "11": "SNB",
                "16": "GHC", "17": "SHC", "18": "GLC", "19": "SPC", "20": "SNC",
                "32": "GND", "40": "GND", "41": "GND"})
    u = sh.place("DRV8323S", "U@01", 158.75, 139.7, nets=drv)
    sh.tie([u["35"], u["37"], u["39"]], "+3V3", sh.dirs["35"], stub=7.62)
    sh.tie([u["4"], u["5"]], "VBAT", sh.dirs["4"], stub=5.08)
    sh.text("DRV8323S configured over SPI:\n"
            "- PWM_MODE = 01b (3x PWM): INHx = phase PWM, INLx tied high (low = Hi-Z)\n"
            "- CSA_GAIN = 10b (20 V/V): 2 mOhm x 20 A x 20 = 0.8 V, inside the\n"
            "  0.25 V .. VREF-0.25 V linear range around VREF/2 = 1.65 V (40 V/V clips at ~17.5 A)\n"
            "- VREF = 3V3 so SOx matches the RP2350 ADC range",
            120.65, 193.04)

    # driver support caps
    caps = [
        ("C@01", "CPH", "CPL", "47nF/50V", "C_0603_1608Metric", "C1622"),
        ("C@02", "VBAT", "VCP", "1uF/25V", "C_0603_1608Metric", "C15849"),
        ("C@03", "VBAT", "GND", "100nF/50V", "C_0603_1608Metric", "C14663"),
        ("C@04", "VBAT", "GND", "10uF/50V X7R", "C_1206_3216Metric", "C89632"),
        ("C@05", "+3V3", "GND", "100nF", "C_0402_1005Metric", "C1525"),
        ("C@06", "DVDD", "GND", "1uF/25V", "C_0603_1608Metric", "C15849"),
    ]
    for i, (ref, a, b, val, fp, lcsc) in enumerate(caps):
        sh.place("C", ref, 127 + i * 15.24, 222.25, nets={"1": a, "2": b}, value=val, footprint=fp,
                 props={"LCSC": lcsc})
    sh.text("Cx01 CPH-CPL flying cap, Cx02 VCP-VM, Cx03/Cx04 VM bypass, Cx05 VREF, Cx06 DVDD (x = 1 / 2)",
            120.65, 238.76)
    if compact_board():
        # bus damping electrolytic, one per channel at its bridges (it replaces the single
        # 220 uF C301 of the other variants, which sat far from one of the two bridges)
        sh.place("CP", "C@07", 127 + 6 * 15.24, 222.25, nets={"1": "VBAT", "2": "GND"}, value="100uF/35V",
                 footprint="CP_Elec_6.3x7.7", props={"LCSC": "C72478", "MPN": "RVT1V101M0607"})
        sh.text("Cx07: bus damping electrolytic next to this channel's bridges (its ESR damps the\n"
                "battery-lead inductance against the bridge ceramics). Ripple is on the ceramics.",
                120.65, 245.11)

    # half bridges
    phases = "ABC"
    gate_r = 1
    for i, ph in enumerate(phases):
        x = 254 + i * 50.8
        xp = x + 2.54
        hs = sh.place("AON7544", "Q@%02d" % (2 * i + 1), x, 63.5,
                      nets={"1": "~", "4": "~", "5": "VBAT"})
        ls = sh.place("AON7544", "Q@%02d" % (2 * i + 2), x, 91.44,
                      nets={"1": "~", "4": "~", "5": "~"})
        # switch node
        mid = (xp, 77.47)
        sh.wire(hs["1"], mid)
        sh.wire(mid, ls["5"])
        sh.junction(mid)
        sh.wire(mid, (xp + 5.08, mid[1]))
        sh.wire((xp + 5.08, mid[1]), (xp + 10.16, mid[1]))
        sh.label("SH" + ph, (xp + 5.08, mid[1]), (0, -1))
        sh.place("Conn_PhaseWire", "J@%02d" % (i + 1), xp + 15.24, mid[1], nets={"1": "~"},
                 value="PHASE_" + ph)
        # gate resistors
        for fet, gnet, fname in ((hs, "GH" + ph, "H"), (ls, "GL" + ph, "L")):
            gx, gy = fet["4"]
            r = sh.place("R", "R@%02d" % gate_r, gx - 7.62, gy, rot=90, nets={"1": gnet, "2": "~"},
                         value="10R", props={"LCSC": "C25077"})
            sh.wire(r["2"], (gx, gy))
            gate_r += 1
        # low side source -> shunt
        tap = (xp, 100.33)
        sh.wire(ls["1"], tap)
        sh.junction(tap)
        sh.wire(tap, (xp - 7.62, tap[1]))
        sh.label("SP" + ph, (xp - 7.62, tap[1]), (-1, 0))
        rs = sh.place("R_Shunt", "RS@%02d" % (i + 1), xp, 107.95, nets={"1": "~", "2": "GND"},
                      value="2mR/2W 1%")
        sh.wire(tap, rs["1"])
        # Kelvin return of the shunt (net tie placed at the shunt GND pad in layout)
        sh.place("NetTie_2", "NT@%02d" % (i + 1), xp + 12.7, 120.65, nets={"1": "SN" + ph, "2": "GND"})
        sh.place("C", "C@%02d" % (10 + i), xp - 15.24, 113.03, nets={"1": "SP" + ph, "2": "SN" + ph},
                 value="1nF C0G", footprint="C_0402_1005Metric",
                 props={"LCSC": "C76947", "MPN": "GRM1555C1H102JA01D"})
        # bridge decoupling
        sh.place("C", "C@%02d" % (20 + 2 * i), xp + 12.7, 48.26, nets={"1": "VBAT", "2": "GND"},
                 value="100nF/50V", footprint="C_0603_1608Metric", props={"LCSC": "C14663"})
        # 50 V X7R 1206: keeps ~60 % of its capacitance at 16.8 V (a 25 V 0805 keeps 30-40 %)
        sh.place("C", "C@%02d" % (21 + 2 * i), xp + 27.94, 48.26, nets={"1": "VBAT", "2": "GND"},
                 value="10uF/50V X7R", footprint="C_1206_3216Metric",
                 props={"LCSC": "C89632", "MPN": "CL31B106KBHNNNE"})
    sh.text("Each half bridge: high side Q (odd), low side Q (even), 10R gate resistors,\n"
            "2 mOhm low-side shunt with Kelvin sense (SPx at the FET source pad, SNx via the\n"
            "net tie at the shunt GND pad), 1 nF C0G across SPx/SNx, local 100n + 10u bypass.",
            254, 132.08)

    # temperature sensor (address set by TEMP_A0 from the parent sheet)
    sh.place("LM75B", "U@02", 63.5, 215.9,
             nets={"1": "SDA", "2": "SCL", "3": "NC", "4": "GND", "5": "~", "6": "~",
                   "7": "TEMP_A0", "8": "+3V3"})
    lm = dict(sh.dirs)
    sh.tie([sh.last_pos["5"], sh.last_pos["6"]], "GND", lm["5"], stub=5.08)
    sh.place("C", "C@30", 88.9, 215.9, nets={"1": "+3V3", "2": "GND"}, value="100nF",
             props={"LCSC": "C1525"})
    sh.text("LM75B: place next to this channel's MOSFETs.\nA0 (TEMP_A0) = GND -> 0x48 (motor 1), 3V3 -> 0x49 (motor 2)",
            40.64, 238.76)
    return sh


def onboard_buck(sh):
    """5 V buck replacing the Mini560 (discrete variant): Diodes AP63205,
    typical application circuit of its datasheet (Fig. 1 / Table 3)."""
    u = sh.place("AP63205WU", "U301", 124.46, 116.84,
                 nets={"3": "~", "2": "~", "4": "GND", "5": "BUCK_SW", "6": "BUCK_BST", "1": "+5V"})
    sh.tie([u["3"], u["2"]], "VPSU", sh.dirs["3"])
    row = 88.9
    sh.place("C", "C305", 111.76, row, nets={"1": "VPSU", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.place("C", "C306", 124.46, row, nets={"1": "VPSU", "2": "GND"}, value="100nF/50V",
             footprint="C_0603_1608Metric", props={"LCSC": "C14663"})
    sh.place("C", "C307", 137.16, row, nets={"1": "BUCK_BST", "2": "BUCK_SW"}, value="100nF",
             props={"LCSC": "C1525"})
    sh.place("L_Buck", "L301", 149.86, row, nets={"1": "BUCK_SW", "2": "+5V"})
    sh.place("C", "C308", 162.56, row, nets={"1": "+5V", "2": "GND"}, value="22uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C45783"})
    sh.place("C", "C309", 175.26, row, nets={"1": "+5V", "2": "GND"}, value="22uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C45783"})
    sh.flag("+5V", 190.5, 78.74)      # the 5 V rail is driven through L301 (passive)


def power_sheet():
    sh = Sheet("power.kicad_sch", "Power input, 5V PSU and battery sense", "A4",
               [("/%s/%s" % (ROOT_UUID, SHEET_POWER), "3")])
    # battery input + bulk
    if compact_board():
        # XT60PW-M, XT30PW-M or wires, on the bottom side (one footprint takes any of them)
        sh.place("Conn_Batt", "J301", 33.02, 63.5, nets={"1": "GND", "2": "VBAT_IN"}, value="BATT XT60/XT30/wires")
    else:
        sh.place("Conn_XT60", "J301", 33.02, 63.5, nets={"1": "GND", "2": "VBAT_IN"}, value="XT60PW-M (BATT)")
    sh.place("Fuse_Blade_Mini", "F302", 71.12, 63.5, rot=90, nets={"1": "VBAT_IN", "2": "VBAT"})
    # one bulk electrolytic: its ESR damps the battery-lead inductance against the bridges'
    # ceramics (hot plug, braking), which the 30 V MOSFETs need; the ripple current is
    # carried by the ceramics at each half bridge
    if not compact_board():
        sh.place("CP", "C301", 91.44, 63.5, nets={"1": "VBAT", "2": "GND"}, value="220uF/35V low-ESR",
                 props={"LCSC": "C2162971", "MPN": "35TKV220M8X10.5"})
    sh.flag("VBAT", 134.62, 50.8)
    sh.flag("GND", 152.4, 50.8)
    sh.text("4S LiPo input (12.8-16.8 V), up to 2 x 18 A peak.\n"
            "VBAT goes straight to both motor channels.\n"
            "F302: 30 A Mini (ATM/APM) blade fuse right after the battery + (Keystone 3568 holder).\n" +
            ("J301 and F302 go on the bottom side. Bus damping: C107 / C207 at each motor's bridges\n"
             "(motor sheet), not here." if compact_board() else
             "C301: bus damping (ESR ~80 mOhm vs ~60 uF of bridge ceramics); ripple is on the ceramics."),
            25.4, 33.02)

    # PSU branch: switch -> Schottky -> cap -> Mini560
    sh.place("SW_SPDT", "SW301", 40.64, 114.3, nets={"2": "VBAT", "1": "VSW", "3": "NC"},
             value="PSU ON/OFF")
    sh.place("SS34", "D301", 66.04, 114.3, rot=180, nets={"2": "VSW", "1": "VPSU"})
    sh.place("C", "C303", 86.36, 116.84, nets={"1": "VPSU", "2": "GND"}, value="10uF/50V X7R",
             footprint="C_1206_3216Metric", props={"LCSC": "C89632", "MPN": "CL31B106KBHNNNE"})
    sh.flag("VPSU", 101.6, 101.6)
    if onboard_psu():
        onboard_buck(sh)
    else:
        sh.place("Mini560", "PS301", 124.46, 116.84,
                 nets={"1": "VPSU", "2": "GND", "3": "+5V", "4": "GND"})
    sh.place("B5819W", "D302", 165.1, 114.3, rot=180, nets={"2": "+5V", "1": "VBUS"})
    sh.flag("VBUS", 182.88, 101.6)
    if VARIANT == "core":
        vbus_note = ("D301 blocks reverse polarity into the PSU. D302 isolates the 5 V rail from\n"
                     "the Core2350B USB VBUS so USB can be plugged in while the board is powered.\n")
    else:
        vbus_note = ("D301 blocks reverse polarity into the PSU. D302 and D401 (MCU sheet) OR the\n"
                     "%s and the USB-C VBUS into VBUS, which feeds the 3.3 V LDO (U403):\n"
                     "USB can be plugged in while the board is powered, and neither back-feeds the other.\n"
                     % psu_name())
    sh.text("Switch only cuts the 5 V PSU (logic); the motor bus stays on VBAT.\n" + vbus_note +
            "SW301: G-Switch SS-12D37-G030, DC 250 V 0.5 A (>= 0.5 A at >= 30 VDC for the PSU input caps)." +
            ("\nU301 AP63205 (fixed 5 V, 2 A, 35 V max in) replaces the Mini560: datasheet Fig. 1 / Table 3\n"
             "values (10 uF in, 100 nF BST, 4.7 uH, 2 x 22 uF out). EN tied to VIN; FB is the 5 V sense.\n"
             "Layout: C305/C306 at VIN-GND, short SW node, C308/C309 return next to U301 GND."
             if onboard_psu() else ""),
            25.4, 135.89)

    # 5 V out to the main MCU board: polyfuse + reverse-blocking Schottky.  Taken
    # before D302, so this board's USB never feeds it, and the main boards' USB
    # (the ESP32-C3-Zero ties USB VBUS straight to its 5V pin) cannot back-feed
    # this board's 5 V rail.
    sh.place("Polyfuse", "F301", 190.5, 53.34, nets={"1": "+5V", "2": "5V_OUT_F"})
    sh.place("SS34", "D303", 205.74, 53.34, rot=90, nets={"2": "5V_OUT_F", "1": "5V_OUT"})
    sh.place("Conn_5V_OUT", "J302", 233.68, 50.8, nets={"1": "GND", "2": "5V_OUT", "MP": "NC"})
    sh.text("J302: 5 V to the main MCU board (JST PH, side entry, 2 A). 1 = GND, 2 = 5V_OUT.\n"
            "F301 1.1 A hold / 2.2 A trip polyfuse, D303 blocks current back from the main\n"
            "boards' USB. 5V_OUT is about 4.6 V at 1 A. Max ~1 A continuous (F301 hold).",
            167.64, 25.4)

    # battery voltage sense (after switch + diode: no drain when off)
    sh.place("R", "R301", 210.82, 106.68, nets={"1": "VPSU", "2": "VBAT_SENSE"}, value="100k 1%",
             props={"LCSC": "C25741"})
    sh.place("R", "R302", 210.82, 132.08, nets={"1": "VBAT_SENSE", "2": "GND"}, value="12k 1%",
             props={"LCSC": "C25752"})
    sh.place("C", "C304", 223.52, 132.08, nets={"1": "VBAT_SENSE", "2": "GND"}, value="100nF",
             props={"LCSC": "C1525"})
    sh.port("VBAT_SENSE", "output", 236.22, 101.6)
    sh.text("VBAT_SENSE = VPSU x 12k/112k\n16.8 V - 0.4 V diode -> 1.76 V\n(full scale 3.3 V = 30.8 V)",
            200.66, 147.32)

    # discrete board: 3 holes (the fuse holder takes the rear-left corner)
    for i in range(3 if compact_board() else 4):
        if compact_board():
            sh.place("MountingHole_M2", "H30%d" % (i + 1), 40.64 + i * 15.24, 172.72, nets={}, value="M2")
        else:
            sh.place("MountingHole", "H30%d" % (i + 1), 40.64 + i * 15.24, 172.72, nets={}, value="M3")
    return sh


def mcu_ports():
    """MCU sheet interface: (net, shape) for every used GPIO, in GPIO order."""
    inputs = {"M1_nFAULT", "M2_nFAULT", "SPI1_MISO", "SPI2_MISO", "CAN_RX", "VBAT_SENSE"}
    out = []
    for g in sorted(GPIO):
        n = GPIO[g]
        if n in inputs or "_SO" in n:
            shape = "input"
        elif n == "I2C_SDA":
            shape = "bidirectional"
        else:
            shape = "output"
        out.append((n, shape))
    return out


def mcu_sheet():
    """Bare RP2350B and the minimum it needs (bare variant).

    Follows Raspberry Pi's RP2350 minimal design example (R4): core regulator
    with the polarity-marked 3.3 uH inductor, 33R/4.7u VREG_AVDD filter,
    12 MHz crystal with 1k XOUT series resistor and 15 pF caps, W25Q128 QSPI
    flash, 27R USB series resistors, BOOTSEL via 1k on QSPI_SS, RUN button
    via 1k.  Added: USB-C CC pull-downs, USB VBUS OR-ing diode, 3.3 V LDO,
    RUN pull-up, unpopulated SWD header footprint."""
    title = ("RP2350B MCU: flash, crystal, core regulator, programming port, 3.3 V LDO" if compact_board() else
             "RP2350B MCU: flash, crystal, core regulator, USB-C, BOOT/RESET, SWD, 3.3 V LDO")
    sh = Sheet("mcu.kicad_sch", title, "A3", [("/%s/%s" % (ROOT_UUID, SHEET_MCU), "4")])
    sh.text("Interface", 330.2, 30.48, 2)
    for i, (n, shape) in enumerate(mcu_ports()):
        sh.port(n, shape, 342.9, 40.64 + i * 5.08)

    # --- RP2350B --------------------------------------------------------
    fixed = {"IOVDD": "~", "USB_OTP_VDD": "~", "ADC_AVDD": "~", "QSPI_IOVDD": "~", "VREG_VIN": "~",
             "DVDD": "~", "VREG_FB": "~", "VREG_PGND": "~", "GND": "~",
             "VREG_AVDD": "VREG_AVDD", "VREG_LX": "VREG_LX", "XIN": "XIN", "XOUT": "XOUT",
             "SWCLK": "SWCLK", "SWDIO": "SWDIO", "RUN": "RUN", "USB_DM": "USB_DM", "USB_DP": "USB_DP",
             "~{QSPI_SS}": "QSPI_SS", "QSPI_SCLK": "QSPI_SCLK", "QSPI_SD0": "QSPI_SD0", "QSPI_SD1": "QSPI_SD1",
             "QSPI_SD2": "QSPI_SD2", "QSPI_SD3": "QSPI_SD3"}
    nets = {}
    for p in symbol_pins(LIBSYMS["RP2350B"]):
        nm = p["name"].split("/")[0]
        nets[p["num"]] = GPIO.get(int(nm[4:]), "NC") if nm.startswith("GPIO") else fixed[nm]
    u = sh.place("RP2350B", "U401", 190.5, 167.64, nets=nets)
    d = dict(sh.dirs)
    # IOVDD x8 (stacked), USB_OTP_VDD, ADC_AVDD, QSPI_IOVDD, VREG_VIN
    sh.tie([u["68"], u["59"], u["69"], u["5"], u["64"]], "+3V3", d["68"], stub=5.08)
    # DVDD x3 (stacked) and VREG_FB: the 1.1 V core rail from the on-chip regulator
    sh.tie([u["65"], u["10"]], "+1V1", d["65"], stub=7.62)
    sh.tie([u["81"], u["62"]], "GND", d["81"])
    sh.text("GPIO nets go to the root sheet through the interface ports.\n"
            "Unused: GP0-GP15, GP40 (no-connect flags).", 167.64, 241.3)

    # --- decoupling and core regulator (top) ----------------------------
    for i in range(11):
        sh.place("C", "C4%02d" % (i + 1), 160.02 + i * 10.16, 35.56, nets={"1": "+3V3", "2": "GND"},
                 value="100nF", props={"LCSC": "C1525"})
    sh.text("C401-C411: one 100 nF per 3.3 V pin (8x IOVDD, ADC_AVDD, USB_OTP_VDD, QSPI_IOVDD)",
            157.48, 22.86)
    for i in range(3):
        sh.place("C", "C4%02d" % (12 + i), 160.02 + i * 10.16, 66.04, nets={"1": "+1V1", "2": "GND"},
                 value="100nF", props={"LCSC": "C1525"})
    sh.place("C", "C415", 200.66, 66.04, nets={"1": "+3V3", "2": "GND"}, value="4.7uF",
             footprint="C_0603_1608Metric", props={"LCSC": "C19666"})
    sh.place("C", "C416", 213.36, 66.04, nets={"1": "+1V1", "2": "GND"}, value="4.7uF",
             footprint="C_0603_1608Metric", props={"LCSC": "C19666"})
    sh.place("R", "R405", 231.14, 66.04, nets={"1": "+3V3", "2": "VREG_AVDD"}, value="33R",
             props={"LCSC": "C25105"})
    sh.place("C", "C417", 243.84, 66.04, nets={"1": "VREG_AVDD", "2": "GND"}, value="4.7uF",
             footprint="C_0603_1608Metric", props={"LCSC": "C19666"})
    sh.place("L_VREG", "L401", 261.62, 66.04, nets={"1": "VREG_LX", "2": "+1V1"})
    sh.flag("+1V1", 279.4, 55.88)
    sh.flag("VREG_AVDD", 292.1, 55.88)
    sh.text("C412-C414 DVDD, C415 VREG_VIN, C416 VREG output (1.1 V), R405/C417 VREG_AVDD RC filter.\n"
            "Copy the regulator layout of RP2350 datasheet Fig. 23 (Pico 2): L401 orientation\n"
            "matters (polarity-marked AOTA inductor, '+' end to VREG_LX), tight LX/PGND loop,\n"
            "C417 with its own GND via to the RP2350 GND pad.",
            157.48, 83.82)

    if compact_board():
        # --- programming port: the USB connector, BOOT/RESET buttons and SWD sit on an
        # off-board adapter; only what protects the RP2350 stays here
        sh.text("Programming port", 20.32, 30.48, 2)
        sh.place("Conn_Prog_GH8", "J401", 33.02, 60.96,
                 nets={"1": "USB_VBUS", "2": "USB_CONN_DM", "3": "USB_CONN_DP", "4": "GND", "5": "SWCLK",
                       "6": "SWDIO", "7": "RUN", "8": "BOOT_R", "MP": "NC"})
        sh.text("J401 (JST GH 8p): 1 VBUS, 2 D-, 3 D+, 4 GND, 5 SWCLK, 6 SWDIO, 7 RUN, 8 BOOT.\n"
                "Adapter: USB connector (5.1k CC pull-downs for USB-C), BOOT button BOOT -> GND,\n"
                "RESET button RUN -> 1k -> GND, SWD header. Keep the cable short (USB full speed).",
                55.88, 45.72)
    else:
        # --- USB-C (programming + USB CDC logging) --------------------------
        sh.text("USB-C", 20.32, 30.48, 2)
        sh.place("USB_C_16P", "J401", 33.02, 60.96,
                 nets={"A4": "USB_VBUS", "A5": "CC1", "B5": "CC2", "A6": "USB_CONN_DP", "B6": "USB_CONN_DP",
                       "A7": "USB_CONN_DM", "B7": "USB_CONN_DM", "A8": "NC", "B8": "NC", "A1": "GND", "SH": "GND"})
        sh.place("R", "R403", 25.4, 101.6, nets={"1": "CC1", "2": "GND"}, value="5.1k", props={"LCSC": "C25905"})
        sh.place("R", "R404", 38.1, 101.6, nets={"1": "CC2", "2": "GND"}, value="5.1k", props={"LCSC": "C25905"})
    sh.place("R", "R401", 50.8, 101.6, nets={"1": "USB_CONN_DP", "2": "USB_DP"}, value="27R",
             props={"LCSC": "C25100"})
    sh.place("R", "R402", 63.5, 101.6, nets={"1": "USB_CONN_DM", "2": "USB_DM"}, value="27R",
             props={"LCSC": "C25100"})
    sh.place("B5819W", "D401", 76.2, 101.6, rot=90, nets={"2": "USB_VBUS", "1": "VBUS"})
    sh.text(("" if compact_board() else "R403/R404: 5.1k CC pull-downs (USB-C sink, 5 V only).\n") +
            "R401/R402: 27R series, place next to the RP2350.\n"
            "D401: USB VBUS -> VBUS, ORed with the %s (D302)." % psu_name(),
            20.32, 116.84)

    # --- 3.3 V LDO ----------------------------------------------------
    sh.place("ME6217C33", "U403", 106.68, 101.6, nets={"1": "~", "3": "~", "2": "GND", "5": "+3V3", "4": "NC"})
    sh.tie([sh.last_pos["1"], sh.last_pos["3"]], "VBUS", sh.dirs["1"])
    sh.place("C", "C421", 88.9, 101.6, nets={"1": "VBUS", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.place("C", "C422", 124.46, 101.6, nets={"1": "+3V3", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.text("U403: 5 V (VBUS) -> 3.3 V, 800 mA. Load ~100-150 mA\n(MCU, CAN, LM75B x2, DRV8323S VREF, encoders): ~0.2 W.",
            83.82, 119.38)

    # --- crystal --------------------------------------------------------
    sh.text("12 MHz crystal", 20.32, 128.27, 2)
    sh.place("Crystal_GND24", "Y401", 50.8, 139.7, nets={"1": "XIN", "3": "XTAL_OUT", "2": "GND"})
    sh.place("C", "C418", 76.2, 139.7, nets={"1": "XIN", "2": "GND"}, value="15pF C0G", props={"LCSC": "C1548"})
    sh.place("C", "C419", 88.9, 139.7, nets={"1": "XTAL_OUT", "2": "GND"}, value="15pF C0G",
             props={"LCSC": "C1548"})
    sh.place("R", "R406", 101.6, 139.7, nets={"1": "XTAL_OUT", "2": "XOUT"}, value="1k",
             props={"LCSC": "C11702"})

    # --- QSPI flash -----------------------------------------------------
    sh.text("QSPI flash (16 MB)", 20.32, 160.02, 2)
    sh.place("W25Q128JVS", "U402", 50.8, 180.34,
             nets={"1": "QSPI_SS", "6": "QSPI_SCLK", "5": "QSPI_SD0", "2": "QSPI_SD1", "3": "QSPI_SD2",
                   "7": "QSPI_SD3", "8": "+3V3", "4": "GND"})
    sh.place("C", "C420", 76.2, 180.34, nets={"1": "+3V3", "2": "GND"}, value="100nF", props={"LCSC": "C1525"})

    # --- BOOTSEL / RESET ------------------------------------------------
    sh.text("BOOT (BOOTSEL) and RESET (RUN)", 20.32, 203.2, 2)
    sh.place("R", "R407", 25.4, 218.44, nets={"1": "QSPI_SS", "2": "BOOT_R"}, value="1k",
             props={"LCSC": "C11702"})
    if not compact_board():
        sh.place("SW_Push", "SW402", 45.72, 218.44, nets={"1": "BOOT_R", "2": "GND"}, value="BOOT")
    sh.place("R", "R409", 66.04, 218.44, nets={"1": "+3V3", "2": "RUN"}, value="10k", props={"LCSC": "C25744"})
    if compact_board():
        sh.place("C", "C423", 86.36, 218.44, nets={"1": "RUN", "2": "GND"}, value="100nF", props={"LCSC": "C1525"})
        sh.text("BOOT and RESET buttons are on the programming adapter (J401).\n"
                "R407 stays here, next to the flash: the cable never hangs directly on QSPI_SS.\n"
                "R409 + C423 keep RUN quiet: the RUN wire runs near the motor bridges.\n"
                "USB boot: hold BOOT, press RESET (or plug USB), release BOOT.",
                20.32, 231.14)
        return sh
    sh.place("SW_Push", "SW401", 86.36, 218.44, nets={"1": "RUN", "2": "RUN_R"}, value="RESET")
    sh.place("R", "R408", 106.68, 218.44, nets={"1": "RUN_R", "2": "GND"}, value="1k", props={"LCSC": "C11702"})
    sh.text("USB boot: hold BOOT, press RESET (or plug USB), release BOOT.\n"
            "R409 keeps RUN high on a noisy board (the minimal design leaves it to the internal pull-up).",
            20.32, 231.14)

    # --- SWD (footprint only) -------------------------------------------
    sh.place("Conn_SWD", "J402", 40.64, 256.54, nets={"1": "SWCLK", "2": "GND", "3": "SWDIO"},
             value="SWD (no header)", dnp=True)
    sh.text("J402: 2.54 mm SWD pads, header not fitted (DNP, not in the BOM).\n"
            "Solder a 1x3 header to use a Pico Debug Probe.",
            55.88, 252.73)
    return sh


def root_sheet(power, motor, mcu=None):
    sh = Sheet(PROJECT + ".kicad_sch", "BLDC dual driver - MCU, CAN, encoders", "A3",
               [("/" + ROOT_UUID, "")])
    pg = PAGES[VARIANT]
    extra = []
    if VARIANT == "core":
        core_mcu(sh)
    else:
        # MCU sheet symbol: one port per used GPIO net, wired to local labels
        x0, y0, w = 114.3, 99.06, 45.72
        mpins = [(net, shape, "R", 5.08 + i * 2.54) for i, (net, shape) in enumerate(mcu_ports())]
        hgt = 5.08 + len(mpins) * 2.54 + 2.54
        extra.append(sheet_symbol("MCU", mcu.fname, x0, y0, w, hgt, mpins, pg["mcu"], "/" + ROOT_UUID,
                                  ROOT_UUID, SHEET_MCU))
        for n, shape, side, oy in mpins:
            p = (x0 + w, y0 + oy)
            sh.wire(p, (p[0] + 2.54, p[1]))
            sh.label(n, (p[0] + 2.54, p[1]), (1, 0))
    sh.text("GP0-GP15 and GP40 (ADC0) are spare.\nPWM: M1 = GP22/23/24 (slices 3A/3B/4A), M2 = GP25/26/27 (4B/5A/5B)\n"
            "SPI bus 1 (RP2350 SPI0 hw): GP34 SCK, GP35 MOSI, GP36 MISO - drivers + encoder 1\n"
            "SPI bus 2 (PIO): GP31 SCK, GP37 MOSI, GP32 MISO, GP30 CS - encoder 2\n"
            "I2C1 hw: GP38 SDA, GP39 SCL.  CAN via PIO (can2040): GP28 TX, GP29 RX",
            101.6, 205.74)
    root_peripherals(sh)
    if VARIANT == "core":
        sh.place("Conn_SWD", "J5", 203.2, 182.88, nets={"1": "SWCLK", "2": "GND", "3": "SWDIO"},
                 value="SWD (optional)", dnp=False)

    # sheet symbols
    x0, w = 233.68, 40.64
    m_pins = []
    for i, (n, shape) in enumerate(MOTOR_PORTS):
        m_pins.append((n, shape, "L", 5.08 + i * 5.08))
    h = 5.08 * (len(MOTOR_PORTS) + 1)
    m_nets = {
        1: dict(INHA="M1_PWM_A", INHB="M1_PWM_B", INHC="M1_PWM_C", ENABLE="DRV_ENABLE", CAL="DRV_CAL",
                nSCS="M1_DRV_CS", SCLK="SPI1_SCK", SDI="SPI1_MOSI", SDO="SPI1_MISO", nFAULT="M1_nFAULT",
                SOA="M1_SOA", SOB="M1_SOB", SOC="M1_SOC", SDA="I2C_SDA", SCL="I2C_SCL", TEMP_A0="GND"),
        2: dict(INHA="M2_PWM_A", INHB="M2_PWM_B", INHC="M2_PWM_C", ENABLE="DRV_ENABLE", CAL="DRV_CAL",
                nSCS="M2_DRV_CS", SCLK="SPI1_SCK", SDI="SPI1_MOSI", SDO="SPI1_MISO", nFAULT="M2_nFAULT",
                SOA="M2_SOA", SOB="M2_SOB", SOC="M2_SOC", SDA="I2C_SDA", SCL="I2C_SCL", TEMP_A0="+3V3"),
    }
    for k, (title, su, y0, page) in enumerate((("Motor 1", SHEET_M1, 27.94, pg["m1"]),
                                               ("Motor 2", SHEET_M2, 129.54, pg["m2"]))):
        extra.append(sheet_symbol(title, motor.fname, x0, y0, w, h, m_pins, page, "/" + ROOT_UUID, ROOT_UUID, su))
        for n, shape, side, oy in m_pins:
            p = (x0, y0 + oy)
            sh.wire(p, (x0 - 2.54, p[1]))
            sh.label(m_nets[k + 1][n], (x0 - 2.54, p[1]), (-1, 0))
    yp = 231.14
    extra.append(sheet_symbol("Power", power.fname, x0, yp, w, 10.16, [("VBAT_SENSE", "output", "L", 5.08)],
                              pg["power"], "/" + ROOT_UUID, ROOT_UUID, SHEET_POWER))
    sh.wire((x0, yp + 5.08), (x0 - 2.54, yp + 5.08))
    sh.label("VBAT_SENSE", (x0 - 2.54, yp + 5.08), (-1, 0))
    return sh, extra


def core_mcu(sh):
    """Core2350B module (core variant)."""
    pins = core_pins()
    nets = {}
    for n, nm in pins.items():
        if nm == "GND":
            nets[str(n)] = "GND"
        elif nm == "VBUS":
            nets[str(n)] = "VBUS"
        elif nm == "3V3":
            nets[str(n)] = "+3V3"
        elif nm == "SWCLK":
            nets[str(n)] = "SWCLK"
        elif nm == "SWDIO":
            nets[str(n)] = "SWDIO"
        elif nm.startswith("GP") and int(nm[2:]) in GPIO:
            nets[str(n)] = GPIO[int(nm[2:])]
        else:
            nets[str(n)] = "NC"
    sh.place("Core2350B", "U1", 139.7, 139.7, nets=nets)


def root_peripherals(sh):
    """Pulls, rail decoupling, encoder ports and CAN (both variants)."""

    # pull-ups / pull-downs / rail decoupling (top row)
    pulls = [
        ("R1", "+3V3", "SPI1_MISO", "4.7k", "C25900", "DRV SDO open-drain pull-up"),
        ("R2", "+3V3", "M1_nFAULT", "10k", "C25744", ""),
        ("R3", "+3V3", "M2_nFAULT", "10k", "C25744", ""),
        ("R4", "DRV_ENABLE", "GND", "10k", "C25744", ""),
        ("R5", "DRV_CAL", "GND", "10k", "C25744", ""),
        ("R6", "+3V3", "I2C_SDA", "4.7k", "C25900", ""),
        ("R7", "+3V3", "I2C_SCL", "4.7k", "C25900", ""),
    ]
    for i, (ref, a, b, val, lcsc, _) in enumerate(pulls):
        sh.place("R", ref, 40.64 + i * 12.7, 38.1, nets={"1": a, "2": b}, value=val, props={"LCSC": lcsc})
    sh.place("C", "C1", 40.64 + 7 * 12.7, 38.1, nets={"1": "+3V3", "2": "GND"}, value="1uF/25V",
             footprint="C_0603_1608Metric", props={"LCSC": "C15849"})
    sh.place("C", "C2", 40.64 + 8 * 12.7, 38.1, nets={"1": "+3V3", "2": "GND"}, value="10uF/25V",
             footprint="C_0805_2012Metric", props={"LCSC": "C15850"})
    sh.text("R1 SDO pull-up (open drain), R2/R3 nFAULT pull-ups, R4/R5 keep drivers\n"
            "asleep / CAL low while the MCU boots, R6/R7 I2C pull-ups, C1/C2 3V3 rail",
            35.56, 58.42)

    # angle sensor ports (off-board sensors)
    sh.place("Conn_SPI_GH6", "J3", 30.48, 76.2,
             nets={"1": "+3V3", "2": "ENC1_CS", "3": "SPI1_SCK", "4": "SPI1_MOSI", "5": "SPI1_MISO",
                   "6": "GND", "MP": "NC"}, value="ENC1 (SPI bus 1)")
    sh.place("Conn_SPI_GH6", "J4", 30.48, 109.22,
             nets={"1": "+3V3", "2": "ENC2_CS", "3": "SPI2_SCK", "4": "SPI2_MOSI", "5": "SPI2_MISO",
                   "6": "GND", "MP": "NC"}, value="ENC2 (SPI bus 2)")
    sh.text("Angle sensor ports (JST-GH 6p): 1 3V3, 2 CS, 3 SCK, 4 MOSI, 5 MISO, 6 GND", 15.24, 124.46)

    # CAN
    sh.place("SN65HVD230", "U2", 50.8, 228.6,
             nets={"1": "CAN_TX", "4": "CAN_RX", "3": "+3V3", "2": "GND", "8": "GND", "5": "NC",
                   "6": "CANL", "7": "CANH"})
    sh.place("C", "C3", 30.48, 205.74, nets={"1": "+3V3", "2": "GND"}, value="100nF", props={"LCSC": "C1525"})
    sh.place("Conn_CAN_GH3", "J1", 109.22, 220.98, nets={"1": "CANH", "2": "CANL", "3": "GND", "MP": "NC"},
             value="CAN A")
    sh.place("Conn_CAN_GH3", "J2", 109.22, 248.92, nets={"1": "CANH", "2": "CANL", "3": "GND", "MP": "NC"},
             value="CAN B")
    sh.place("R", "R8", 81.28, 220.98, nets={"1": "CANH", "2": "CAN_TERM"}, value="120R",
             props={"LCSC": "C25079", "MPN": "0402WGF1200TCE"})
    sh.place("SolderJumper_2_Open", "JP1", 81.28, 236.22, rot=90, nets={"1": "CAN_TERM", "2": "CANL"},
             value="TERM")
    sh.text("CAN: Rs = GND (high-speed mode). J1/J2 are paralleled for daisy chaining.\n"
            "Close JP1 only on the bus end nodes (120R termination).", 25.4, 259.08)


# --------------------------------------------------------------------------
# Project file, lib tables, BOM
# --------------------------------------------------------------------------

def netclass(name, track, clearance, via_d=0.6, via_drill=0.3, priority=0):
    return {"bus_width": 12, "clearance": clearance, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "name": name, "pcb_color": "rgba(0, 0, 0, 0.000)", "priority": priority,
            "schematic_color": "rgba(0, 0, 0, 0.000)", "track_width": track, "tuning_profile": "",
            "via_diameter": via_d, "via_drill": via_drill, "wire_width": 6}


# Board design rules (discrete board): JLCPCB 4-layer standard process, with
# margin.  The footprints' thermal vias are 0.2 mm drills.
BOARD_RULES = {
    "rules": {
        "min_clearance": 0.1,
        "min_track_width": 0.1,
        "min_connection": 0.1,
        "min_via_diameter": 0.4,
        "min_via_annular_width": 0.1,
        "min_through_hole_diameter": 0.2,
        "min_hole_clearance": 0.2,
        "min_hole_to_hole": 0.25,
        "min_copper_edge_clearance": 0.3,
        "solder_mask_to_copper_clearance": 0.0,
        "min_silk_clearance": 0.0,
        "min_text_height": 0.6,
        "min_text_thickness": 0.1,
    },
    "track_widths": [0.0, 0.15, 0.2, 0.3, 0.5, 1.0, 2.0],
    "via_dimensions": [{"diameter": 0.0, "drill": 0.0}, {"diameter": 0.45, "drill": 0.25},
                       {"diameter": 0.6, "drill": 0.3}, {"diameter": 0.8, "drill": 0.4}],
}


def write_project():
    sheets = [[ROOT_UUID, "Root"]] + ([[SHEET_MCU, "MCU"]] if bare_mcu() else []) + \
        [[SHEET_POWER, "Power"], [SHEET_M1, "Motor 1"], [SHEET_M2, "Motor 2"]]
    pro = {
        "meta": {"filename": PROJECT + ".kicad_pro", "version": 3},
        "net_settings": {
            "classes": [
                # the discrete board is dense: 0.15 / 0.13 mm signals and 0.5 / 0.3 mm
                # vias (JLCPCB 4-layer standard), 0.25 mm gate drive
                netclass("Default", *((0.15, 0.13, 0.5) if dense_rules() else (0.2, 0.15, 0.6)),
                         priority=2147483647),
                # 0.2 mm: the DRV8323S / RP2350B pin gaps are 0.2-0.25 mm (16.8 V max)
                netclass("Power", 2.0, 0.2, via_d=0.8, via_drill=0.4, priority=0),
                netclass("Gate", *((0.25, 0.15, 0.5) if dense_rules() else (0.3, 0.2, 0.6)), priority=1),
                netclass("Kelvin", *((0.15, 0.13, 0.5) if dense_rules() else (0.2, 0.15, 0.6)), priority=2),
            ],
            "meta": {"version": 5},
            "net_colors": {},
            "netclass_assignments": {},
            "netclass_patterns": [
                {"netclass": "Power", "pattern": "VBAT"},
                {"netclass": "Power", "pattern": "*/VBAT_IN"},
                {"netclass": "Power", "pattern": "GND"},
                {"netclass": "Power", "pattern": "/Motor*/SH?"},
                {"netclass": "Power", "pattern": "/Motor*/SP?"},
                {"netclass": "Gate", "pattern": "/Motor*/G[HL]?"},
                {"netclass": "Gate", "pattern": "/Motor*/Net-(Q*"},
                {"netclass": "Kelvin", "pattern": "/Motor*/SN?"},
            ],
        },
        "sheets": sheets,
        "text_variables": {},
    }
    if dense_rules():
        pro["board"] = {"design_settings": BOARD_RULES}
    with open(os.path.join(OUT_DIR, PROJECT + ".kicad_pro"), "w") as f:
        json.dump(pro, f, indent=2)
        f.write("\n")
    with open(os.path.join(OUT_DIR, "sym-lib-table"), "w") as f:
        f.write('(sym_lib_table\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") '
                '(uri "${KIPRJMOD}/%s/%s.kicad_sym") (options "") (descr "Project symbols"))\n)\n'
                % (LIB, LIB_REL, LIB))
    with open(os.path.join(OUT_DIR, "fp-lib-table"), "w") as f:
        f.write('(fp_lib_table\n\t(version 7)\n\t(lib (name "%s") (type "KiCad") '
                '(uri "${KIPRJMOD}/%s/%s.pretty") (options "") (descr "Project footprints"))\n)\n'
                % (LIB, LIB_REL, LIB))


def generate(variant):
    set_variant(variant)
    motor = motor_sheet()
    power = power_sheet()
    mcu = mcu_sheet() if bare_mcu() else None
    root, extra = root_sheet(power, motor, mcu)
    root_extra = extra + [["sheet_instances", ["path", Q("/"), ["page", Q("1")]]]]
    sheets = [root, power, motor] + ([mcu] if mcu else [])
    for sh in sheets[1:]:
        sh.write()
    root.write(root_extra)
    write_project()
    ok = True
    for sh in sheets:
        bad = sh.check_labels()
        if bad:
            ok = False
            print("WARNING %s/%s: labels used only once: %s" % (variant, sh.fname, bad))
    print("%s: wrote %s" % (variant, os.path.relpath(os.path.join(OUT_DIR, PROJECT + ".kicad_pro"), ROOT_DIR)))
    return ok


def main():
    global LIBSYMS
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=tuple(VARIANTS) + ("all",), default="all")
    ap.add_argument("--stock-symbols", default=os.environ.get("KICAD10_SYMBOL_DIR", DEFAULT_SYM))
    ap.add_argument("--stock-footprints", default=os.environ.get("KICAD10_FOOTPRINT_DIR", DEFAULT_FPS))
    args = ap.parse_args()

    LIBSYMS = build_library(args.stock_symbols)
    os.makedirs(os.path.join(ROOT_DIR, "lib"), exist_ok=True)
    write_library(LIBSYMS, os.path.join(ROOT_DIR, "lib", LIB + ".kicad_sym"))
    write_footprints(args.stock_footprints, os.path.join(ROOT_DIR, "lib", LIB + ".pretty"))

    ok = True
    for v in (tuple(VARIANTS) if args.variant == "all" else (args.variant,)):
        ok = generate(v) and ok
    print("generated %d lib symbols, %d footprints" % (len(LIBSYMS), len(STOCK_FOOTPRINTS) + 4))
    return 0 if ok else 1


LIBSYMS = {}

if __name__ == "__main__":
    sys.exit(main())
