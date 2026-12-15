#!/usr/bin/env python3
"""Simplified 3D models (STEP) for footprints that have none in KiCad's library.

Each model is aligned with its footprint in lib/bldc_dual_driver.pretty, with
dimensions from the part datasheets.  They are meant to show the board
realistically: body outline, height, pins, connector openings.  They are not
detailed mechanical CAD.

Coordinates: KiCad 3D convention (mm, footprint origin, Y = -footprint Y, Z up).

Usage:  python3 tools/gen_3d.py [OUTDIR]   (default lib/bldc_dual_driver.3dshapes)
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from step3d import Model, circle, rect, stadium  # noqa: E402

BLACK = (0.13, 0.13, 0.14)
DARK = (0.22, 0.22, 0.24)
SILVER = (0.70, 0.71, 0.74)
TIN = (0.88, 0.88, 0.90)
GOLD = (0.86, 0.69, 0.27)
YELLOW = (0.93, 0.76, 0.12)
COPPER = (0.80, 0.47, 0.25)
WHITE = (0.92, 0.92, 0.92)
IVORY = (0.93, 0.91, 0.84)


def qfn80():
    """RP2350B, QFN-80 10x10 mm, 0.4 mm pitch, 0.85 mm high (RP2350 datasheet ch. 14)."""
    m = Model("QFN-80-1EP_10x10mm_P0.4mm")
    m.box(-5, -5, 0.2, 5, 5, 0.85, DARK)
    m.box(-4.95, -4.95, 0.0, 4.95, 4.95, 0.2, DARK)
    for i in range(20):
        c = -3.8 + 0.4 * i
        m.box(-5.0, c - 0.1, 0, -4.6, c + 0.1, 0.2, TIN)    # left
        m.box(4.6, c - 0.1, 0, 5.0, c + 0.1, 0.2, TIN)      # right
        m.box(c - 0.1, -5.0, 0, c + 0.1, -4.6, 0.2, TIN)    # bottom
        m.box(c - 0.1, 4.6, 0, c + 0.1, 5.0, 0.2, TIN)      # top
    m.cyl(-4.1, 4.1, 0.3, 0.85, 0.87, WHITE)               # pin 1 (footprint top-left)
    return m


def xt60pw_m():
    """AMASS XT60PW-M, horizontal PCB male; housing 15.5 x 8.1 mm, mating face at
    footprint y = -16.35 (board edge), PCB pins at y = 0 and the support legs."""
    m = Model("AMASS_XT60PW-M_Horizontal")
    h = 8.1
    # housing outline (footprint Fab): rectangle with the rounded rear around the pins
    outline = [(-4.15, 16.35), (11.35, 16.35), (11.35, 2.15)]
    for i in range(1, 9):                     # rear right arc (centre 7.35, -2.15 in model Y)
        a = math.radians(-90 * i / 8)
        outline.append((7.35 + 4 * math.cos(a), 2.15 + 4 * math.sin(a)))
    outline.append((-0.15, -1.85))
    for i in range(1, 9):                     # rear left arc (centre -0.15, 2.15)
        a = math.radians(-90 - 90 * i / 8)
        outline.append((-0.15 + 4 * math.cos(a), 2.15 + 4 * math.sin(a)))
    m.prism(outline, 0.3, h, YELLOW)
    # chamfered mating face: XT60 "D" shape seen from the front (two chamfered top corners)
    face = [(-4.15, 0.3), (11.35, 0.3), (11.35, h - 2.0), (9.35, h), (-2.15, h), (-4.15, h - 2.0)]
    m.prism(face, 16.35, 16.45, YELLOW, plane="xz")
    # contact sockets in the mating face
    for x in (0.0, 7.2):
        m.prism(circle(x, 4.2, 2.1), 16.40, 16.50, BLACK, plane="xz")
        m.prism(circle(x, 4.2, 1.75), 16.45, 16.55, GOLD, plane="xz")
    # PCB pins and support legs
    for x in (0.0, 7.2):
        m.cyl(x, 0.0, 1.0, -3.0, 0.3, GOLD)
    for x in (-3.15, 10.35):
        m.box(x - 0.3, 5.2, -3.0, x + 0.3, 6.8, 0.3, YELLOW)
    return m


def xt30pw_m_in_combo():
    """AMASS XT30PW-M as fitted in the combined battery footprint (Battery_AMASS_XT60PW-M_XT30PW-M_Wire):
    pins at footprint (1.1, -3.25) and (6.1, -3.25), housing 10 x 5.2 mm, 9 mm deep, mating face at
    footprint y = -16.35 (board edge), side ears with the support pegs."""
    m = Model("AMASS_XT30PW-M_in_battery_footprint")
    h, cx, y0, y1 = 5.2, 3.6, 7.35, 16.35          # model y = -footprint y
    m.box(cx - 4.95, y0, 0.0, cx + 4.95, y1, h - 1.2, YELLOW)
    m.prism([(cx - 4.95, h - 1.2), (cx + 4.95, h - 1.2), (cx + 3.95, h), (cx - 3.95, h)], y0, y1, YELLOW,
            plane="xz")
    for x in (1.1, 6.1):
        m.prism(circle(x, 2.4, 1.1), y1 - 0.05, y1 + 0.05, BLACK, plane="xz")    # contact sockets
        m.box(x - 0.5, 3.25, 1.6, x + 0.5, y0, 2.4, GOLD)                       # pin out of the back...
        m.cyl(x, 3.25, 0.5, -3.0, 2.4, GOLD)                                     # ...and down
    for sx in (-1, 1):                                                           # ears and pegs
        x = cx + sx * 5.5
        m.box(x - 0.7, 12.25, 0.0, x + 0.7, 14.25, 1.5, YELLOW)
        m.cyl(x, 13.25, 0.45, -2.0, 0.0, YELLOW)
    return m


def ts1187a():
    """XKB TS-1187A-B-A-B tactile switch: 5.1 x 5.1 mm, 1.5 mm high, 4 gull-wing legs."""
    m = Model("SW_Push_1P1T_XKB_TS-1187A")
    m.box(-2.55, -2.55, 0.0, 2.55, 2.55, 0.7, BLACK)
    plate = [(-2.4, -1.4), (-1.4, -2.4), (1.4, -2.4), (2.4, -1.4), (2.4, 1.4), (1.4, 2.4), (-1.4, 2.4), (-2.4, 1.4)]
    m.prism(plate, 0.7, 0.85, SILVER)
    m.cyl(0, 0, 1.0, 0.85, 1.5, BLACK)
    for x in (-1, 1):
        for y in (-1, 1):
            m.box(x * 2.55, y * 1.6, 0.0, x * 3.35, y * 2.15, 0.2, SILVER)
    return m


def usb_c_hro_31_m_12():
    """Korean Hroparts TYPE-C-31-M-12, top-mount receptacle: 8.94 x 7.3 x 3.16 mm
    shell, opening at footprint y = +3.65 (front), SMD pins at the rear."""
    m = Model("USB_C_Receptacle_HRO_TYPE-C-31-M-12")
    w, h, zc = 8.94, 3.16, 1.58
    shell = [(x, z + zc) for x, z in stadium(w, h)]
    m.prism(shell, -3.65, 3.65, SILVER, plane="xz")
    opening = [(x, z + zc) for x, z in stadium(w - 0.6, h - 0.6)]
    m.prism(opening, -3.60, -3.70, BLACK, plane="xz")              # front face (model y = -3.65)
    m.prism(rect(-3.3, zc - 0.35, 3.3, zc + 0.35), -3.75, -1.2, DARK, plane="xz")   # tongue
    # rear SMD pins (footprint y = -4.045 -> model y = +4.045)
    for x, wpin in ((-3.25, 0.5), (-2.45, 0.5), (-1.75, 0.25), (-1.25, 0.25), (-0.75, 0.25), (-0.25, 0.25),
                    (0.25, 0.25), (0.75, 0.25), (1.25, 0.25), (1.75, 0.25), (2.45, 0.5), (3.25, 0.5)):
        m.box(x - wpin / 2, 3.65, 0.0, x + wpin / 2, 4.5, 0.15, TIN)
    # shell legs (THT)
    for x in (-4.32, 4.32):
        for y, ln in ((3.13, 1.7), (-1.05, 1.2)):
            m.box(x - 0.3, y - ln / 2, -1.6, x + 0.3, y + ln / 2, 0.5, SILVER)
    return m


def jst_ph_s2b_sm4():
    """JST S2B-PH-SM4-TB, 2-pin PH (2 mm) side-entry SMD header.  Body 6.0 mm
    wide, footprint y -1.6..4.4 (model y = -footprint y), opening at footprint
    y = +4.4.  Height 5.5 mm, the JLCPCB listing's figure (check the drawing)."""
    m = Model("JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal")
    h = 5.5
    m.box(-3.0, -4.4, 0.0, 3.0, 1.6, h, IVORY)
    m.box(-2.3, -4.45, 0.9, 2.3, -4.35, h - 0.9, BLACK)          # mating opening
    for x in (-1.0, 1.0):                                        # signal pins, out the back
        m.box(x - 0.25, 1.6, 0.0, x + 0.25, 4.3, 0.2, TIN)
        m.box(x - 0.25, 1.6, 0.0, x + 0.25, 1.8, 1.5, TIN)
    for sx in (-1, 1):                                           # retention tabs
        m.box(sx * 2.75, -4.2, 0.0, sx * 3.95, -1.6, 0.2, TIN)    # foot on the MP pad
        m.box(sx * 3.0, -4.2, 0.0, sx * 3.2, -1.6, 3.0, TIN)      # plate up the side
    return m


def solder_wire(name, core_d, od):
    """Wire inserted from the bottom (nothing sticks up in the camera's view):
    solder fillet on top, bare conductor through the board, then the
    insulation hanging below it (the board's bottom face is at z = -1.6)."""
    def build():
        m = Model(name)
        m.cyl(0, 0, core_d / 2 + 0.3, 0.0, 0.4, COPPER, n=20)       # fillet
        m.cyl(0, 0, core_d / 2, -3.6, 0.4, COPPER, n=20)
        m.cyl(0, 0, od / 2, -13.6, -3.6, BLACK, n=28)
        return m
    return build


def ss12d37():
    """G-Switch SS-12D37-G030, right angle: 8.7 x 4.7 x 4.4 mm body, front face 5.65 mm
    in front of the pin row (model -y), 2 x 2 mm lever 3 mm long, 3 bent pins, 2 legs."""
    m = Model("SW_Slide_SPDT_Angled_GSwitch_SS-12D37-G030")
    m.box(-4.35, -5.65, 0.0, 4.35, -0.95, 4.4, BLACK)
    m.box(-4.4, -5.0, 0.3, 4.4, -1.0, 4.1, SILVER)            # metal cover over the sides
    m.box(-1.0, -8.65, 1.2, 1.0, -5.65, 3.2, BLACK)            # lever (at mid travel)
    for x in (-2.0, 0.0, 2.0):
        m.box(x - 0.25, -0.95, 1.0, x + 0.25, 0.15, 1.3, SILVER)   # out of the back...
        m.box(x - 0.25, -0.15, -3.0, x + 0.25, 0.15, 1.3, SILVER)  # ...and down into the board
    for x in (-4.15, 4.15):
        m.box(x - 0.2, -4.0, -3.0, x + 0.2, -2.6, 0.5, SILVER)
    return m


MODELS = {
    # footprint name -> (model builder, model file name)
    "QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm_ThermalVias": (qfn80, "QFN-80-1EP_10x10mm_P0.4mm.step"),
    "AMASS_XT60PW-M_1x02_P7.20mm_Horizontal": (xt60pw_m, "AMASS_XT60PW-M_1x02_P7.20mm_Horizontal.step"),
    # second (hidden) model of the combined battery footprint, generated by gen_project.fp_batt_xt
    "_xt30pw_m_in_Battery_AMASS_XT60PW-M_XT30PW-M_Wire": (xt30pw_m_in_combo,
                                                          "AMASS_XT30PW-M_in_battery_footprint.step"),
    "SW_Push_1P1T_XKB_TS-1187A": (ts1187a, "SW_Push_1P1T_XKB_TS-1187A.step"),
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": (usb_c_hro_31_m_12, "USB_C_Receptacle_HRO_TYPE-C-31-M-12.step"),
    "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal": (jst_ph_s2b_sm4,
                                                         "JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal.step"),
    "SW_Slide_SPDT_Angled_GSwitch_SS-12D37-G030": (ss12d37, "SW_Slide_SPDT_Angled_GSwitch_SS-12D37-G030.step"),
    # phase wire, 1.5 mm^2: 1.7 mm conductor, 3.9 mm insulation
    "SolderWire-1.5sqmm_1x01_D1.7mm_OD3.9mm": (solder_wire("SolderWire-1.5sqmm_D1.7mm_OD3.9mm", 1.7, 3.9),
                                               "SolderWire-1.5sqmm_1x01_D1.7mm_OD3.9mm.step"),
    # battery wire, 2.5 mm^2: 2.4 mm conductor, 3.6 mm insulation
    "SolderWire-2.5sqmm_1x01_D2.4mm_OD3.6mm": (solder_wire("SolderWire-2.5sqmm_D2.4mm_OD3.6mm", 2.4, 3.6),
                                               "SolderWire-2.5sqmm_1x01_D2.4mm_OD3.6mm.step"),
}


def write_models(outdir):
    os.makedirs(outdir, exist_ok=True)
    for fp, (fn, fname) in MODELS.items():
        fn().write(os.path.join(outdir, fname))


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    write_models(sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "lib", "bldc_dual_driver.3dshapes"))
