#!/usr/bin/env python3
"""Initial placement of the discrete board (discrete/bldc_dual_driver_discrete.kicad_pcb).

Runs under KiCad's Python (needs the pcbnew module):

    tools/kicad-cli-bwrap.sh --python tools/gen_layout.py [--force]
    # or, with a native KiCad:  python3 tools/gen_layout.py [--force]

It reads the netlist written by tools/validate.sh
(discrete/build/bldc_dual_driver_discrete.net), loads every footprint from
lib/bldc_dual_driver.pretty, gives each its nets and its schematic link
(symbol path, so "Update PCB from Schematic" matches them), places it from the
table below, and draws the board outline.  No tracks or zones.

The board is a starting point for hand layout: once you edit it in KiCad, do
not run this again (it refuses to overwrite an existing board without --force).

Shape: a T.  Main bar W x H (front of the robot is the top edge, y = 0; the
wheels are behind the bottom edge), and a low "stem" below its centre that
fits between the wheels.

Board coordinates in this file are relative to the main bar's top-left corner
(ORIGIN), x right, y down, in mm; rotations in degrees, counter-clockwise.
"""

import argparse
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import find, find_all, parse  # noqa: E402

LIB = "bldc_dual_driver"
NETLIST = os.path.join(ROOT, "discrete", "build", "bldc_dual_driver_discrete.net")
BOARD = os.path.join(ROOT, "discrete", "bldc_dual_driver_discrete.kicad_pcb")

ORIGIN = (100.0, 100.0)
W, H = 90.0, 35.0              # main bar
STEM_W, STEM_L = 30.0, 30.0    # stem, centred under the bar
SX0 = (W - STEM_W) / 2         # stem left edge
CORNER_R = 1.0                 # outline corner radius

PLACE = {}                     # ref -> (x, y, rot)


def put(ref, x, y, rot=0):
    PLACE[ref] = (x, y, rot % 360)


def put_motor(m, parts):
    """parts: [(suffix, x, y, rot)] for motor 1 (left half).  Motor 2 is the
    mirror image about the board's vertical centre line (rotation mirrored
    too, which keeps two-pin parts and the symmetric packages lined up)."""
    for ref, x, y, rot in parts:
        r = "%s%d%s" % (ref[0], m, ref[1])
        if m == 1:
            put(r, x, y, rot)
        else:
            put(r, W - x, y, 180 - rot if rot % 180 else rot)


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------

def place_motor(m):
    parts = []
    # --- power stage: three half-bridge columns along the bottom edge ---------
    # column: caps + gate resistors / high-side FET / low-side FET / shunt,
    # with the phase pad beside the FETs (on the switch node).
    for i, x0 in enumerate((0.2, 10.3, 20.4)):          # phases A, B, C
        hs, ls = 1 + 2 * i, 2 + 2 * i
        parts += [
            (("C", "%02d" % (21 + 2 * i)), x0 + 2.6, 19.4, 0),    # 10 uF VBAT-GND
            (("C", "%02d" % (20 + 2 * i)), x0 + 6.3, 19.4, 0),    # 100 nF VBAT-GND
            (("R", "%02d" % hs), x0 + 8.6, 19.4, 90),             # HS gate resistor
            (("R", "%02d" % ls), x0 + 9.8, 19.4, 90),             # LS gate resistor
            (("Q", "%02d" % hs), x0 + 2.6, 23.2, 90),             # HS: drain up (VBAT)
            (("Q", "%02d" % ls), x0 + 2.6, 27.8, 90),             # LS: source down (shunt)
            (("RS", "%02d" % (1 + i)), x0 + 5.0, 32.6, 0),        # shunt, GND end right
            (("J", "%02d" % (1 + i)), x0 + 7.6, 25.6, 0),         # phase wire pad
            (("NT", "%02d" % (1 + i)), x0 + 9.6, 29.6, 0),        # Kelvin GND tie
        ]
    # --- DRV8323S and its local parts --------------------------------------
    dx, dy = 15.6, 8.0
    parts += [
        (("U", "01"), dx, dy, 0),
        (("C", "01"), dx - 4.7, dy - 2.0, 90),    # CPH-CPL
        (("C", "02"), dx - 6.3, dy - 2.0, 90),    # VCP
        (("C", "03"), dx - 4.7, dy + 1.8, 90),    # VM 100 nF
        (("C", "04"), dx - 6.5, dy + 1.9, 90),    # VM 10 uF
        (("C", "06"), dx - 1.6, dy - 4.6, 0),     # DVDD
        (("C", "05"), dx + 1.4, dy - 4.6, 0),     # +3V3
        (("C", "30"), dx + 3.5, dy - 4.6, 0),     # +3V3
        (("C", "10"), dx - 2.2, dy + 4.6, 0),     # Kelvin filters
        (("C", "11"), dx + 0.0, dy + 4.6, 0),
        (("C", "12"), dx + 2.2, dy + 4.6, 0),
        (("U", "02"), 26.0, 15.3, 0),             # LM75B right above the VBAT feed
    ]
    put_motor(m, parts)
    # encoder connector at the outer edge, below the mounting hole
    jx, jy = 3.6, 11.8
    put("J3" if m == 1 else "J4", jx if m == 1 else W - jx, jy, 270 if m == 1 else 90)
    put("R2" if m == 1 else "R3", (dx + 5.0) if m == 1 else W - dx - 5.0, dy - 1.0, 90)


def place_center():
    cx = W / 2
    # battery input: fuse at the bottom centre, battery pads on both sides of it
    put("F302", cx - 4.96, 29.0, 0)           # pins 1 (x) and 2 (x + 9.92)
    put("J301", cx - 11.4, 30.7)              # BATT+, next to fuse pin 1
    put("J303", cx + 11.4, 30.7)              # BATT-
    # bulk capacitors right above the fuse, feeding both bridges
    put("C301", cx - 6.3, 22.45)
    put("C302", cx + 6.3, 22.45)
    # 5 V buck: input cap, regulator, inductor, output caps
    put("C303", cx - 6.4, 13.2)               # 220 uF PSU input
    put("U301", cx + 3.5, 15.6, 0)
    put("L301", cx + 9.0, 15.2)
    put("C305", cx + 3.5, 11.6, 0)
    put("C306", cx + 3.5, 9.4, 0)
    put("C307", cx + 7.0, 11.4, 0)
    put("C308", cx + 12.5, 11.0, 0)
    put("C309", cx + 12.5, 8.8, 0)
    # wires that go up (CAN x 2, 5 V out) along the top edge, in the middle
    put("J1", cx - 9.8, 3.4, 180)          # openings toward the front edge
    put("U2", cx - 1.25, 3.0, 0)
    put("JP1", cx - 3.0, 7.3, 0)
    put("R8", cx + 0.6, 7.2, 0)
    put("C3", cx + 2.6, 7.2, 0)
    put("J2", cx + 7.0, 3.4, 180)
    put("J302", cx + 13.5, 3.7, 0)
    put("F301", cx + 20.8, 2.0, 0)            # 5 V out: polyfuse + Schottky
    put("D303", cx + 20.0, 7.4, 90)
    # left of the centre: PSU input diode, 3.3 V LDO, VBUS OR-ing, VBAT sense
    put("D301", 26.0, 2.4, 0)
    put("U403", 24.0, 7.0, 0)
    put("C421", 27.8, 7.0, 90)
    put("C422", 29.95, 7.6, 90)
    put("D302", 24.0, 10.6, 0)
    put("R301", 28.4, 10.4, 0)
    put("R302", 28.4, 11.6, 0)
    put("C304", 30.5, 11.0, 90)


def place_stem():
    cx = W / 2
    y0 = H                                    # stem top
    # RP2350B: decoupling ring, flash on the right, core regulator on the left
    ux, uy = cx, y0 + 7.4
    put("U401", ux, uy, 0)
    for i, c in enumerate(["C401", "C402", "C403", "C404", "C405", "C406", "C407"]):
        put(c, ux - 6.0 + 2.0 * i, uy - 6.6, 0)
    for i, c in enumerate(["C408", "C409", "C410", "C411"]):
        put(c, ux - 6.7, uy - 4.6 + 1.6 * i, 0)
    for i, c in enumerate(["C412", "C413", "C414", "C420"]):
        put(c, ux + 6.7, uy - 4.6 + 1.6 * i, 0)
    put("U402", cx + 10.7, y0 + 4.4, 90)
    put("C416", 35.9, y0 + 1.6, 90)
    put("L401", 35.9, y0 + 5.0, 90)
    put("C415", 35.9, y0 + 8.5, 90)
    put("C417", 33.4, y0 + 2.6, 90)
    put("R405", 33.4, y0 + 5.6, 90)
    put("C1", 33.4, y0 + 8.6, 90)
    put("C2", 31.2, y0 + 3.4, 90)
    for i, r in enumerate(("R1", "R4", "R5", "R6", "R7")):   # pull-ups / pull-downs
        put(r, 32.8 + 1.3 * i, y0 + 11.8, 90)
    # crystal under the RP2350B
    put("Y401", cx, y0 + 15.6, 0)
    put("C418", cx - 3.4, y0 + 15.6, 90)
    put("C419", cx + 3.4, y0 + 15.6, 90)
    put("R406", cx + 4.8, y0 + 15.6, 90)
    # rear edge: power switch, USB-C, RESET / BOOT
    put("SW301", 36.0, y0 + STEM_L - 5.65, 0)   # front face on the rear edge, lever out
    put("J401", cx + 2.3, y0 + 26.4, 0)
    put("R401", cx - 1.6, y0 + 19.0, 90)
    put("R402", cx - 0.4, y0 + 19.0, 90)
    put("R403", cx + 5.0, y0 + 19.0, 90)
    put("R404", cx + 6.2, y0 + 19.0, 90)
    put("D401", 38.5, y0 + 16.2, 0)
    put("SW401", 56.95, y0 + 18.0, 90)        # RESET
    put("SW402", 56.95, y0 + 25.7, 90)        # BOOT
    put("R408", 52.1, y0 + 15.2, 90)
    put("R409", 50.9, y0 + 15.2, 90)
    put("R407", 53.3, y0 + 15.2, 90)
    put("J402", 32.1, y0 + 21.35, 90)          # SWD pads (no header)
    # mounting holes: upper corners of the bar, sides of the stem
    put("H301", 2.8, 2.8)
    put("H302", W - 2.8, 2.8)
    put("H303", 32.8, y0 + 17.0)
    put("H304", 57.2, y0 + 11.6)


def build_placement():
    place_motor(1)
    place_motor(2)
    place_center()
    place_stem()


# ---------------------------------------------------------------------------
# Board writer
# ---------------------------------------------------------------------------

def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def outline():
    """T-shaped outline, clockwise from the top-left corner (relative coords)."""
    s0, s1, sb = SX0, SX0 + STEM_W, H + STEM_L
    return [(0, 0), (W, 0), (W, H), (s1, H), (s1, sb), (s0, sb), (s0, H), (0, H)]


def add_outline(board):
    pts = outline()
    n = len(pts)
    r = CORNER_R
    # convex corners get a rounded edge; the two inner corners stay sharp
    convex = [True, True, True, False, True, True, False, True]
    trimmed = []
    for i, (x, y) in enumerate(pts):
        px, py = pts[i - 1]
        nx, ny = pts[(i + 1) % n]
        if convex[i]:
            a = (x + r * sgn(px - x), y + r * sgn(py - y))
            b = (x + r * sgn(nx - x), y + r * sgn(ny - y))
            trimmed.append((a, (x, y), b))
        else:
            trimmed.append(((x, y), (x, y), (x, y)))
    for i in range(n):
        a, c, b = trimmed[i]
        if a != b:
            arc = pcbnew.PCB_SHAPE(board)
            arc.SetShape(pcbnew.SHAPE_T_ARC)
            mid = (c[0] + (a[0] + b[0] - 2 * c[0]) * 0.2929, c[1] + (a[1] + b[1] - 2 * c[1]) * 0.2929)
            arc.SetArcGeometry(mm(*a), mm(*mid), mm(*b))
            arc.SetLayer(pcbnew.Edge_Cuts)
            arc.SetWidth(pcbnew.FromMM(0.1))
            board.Add(arc)
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(mm(*b))
        seg.SetEnd(mm(*trimmed[(i + 1) % n][0]))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(pcbnew.FromMM(0.1))
        board.Add(seg)


def sgn(v):
    return (v > 0) - (v < 0)


def read_netlist(path):
    t = parse(open(path).read())
    comps = []
    for c in find_all(find(t, "components"), "comp"):
        sp = find(c, "sheetpath")
        props = {find(p, "name")[1]: (find(p, "value") or [None, ""])[1] for p in find_all(c, "property")}
        comps.append({
            "ref": find(c, "ref")[1],
            "value": find(c, "value")[1],
            "fp": find(c, "footprint")[1].split(":", 1)[1],
            "path": find(sp, "tstamps")[1] + find(c, "tstamps")[1],
            "props": props,
        })
    nets = {}
    for n in find_all(find(t, "nets"), "net"):
        nets[find(n, "name")[1]] = [(find(nd, "ref")[1], find(nd, "pin")[1]) for nd in find_all(n, "node")]
    return comps, nets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite an existing board")
    ap.add_argument("--netlist", default=NETLIST)
    ap.add_argument("--out", default=BOARD)
    a = ap.parse_args()
    if os.path.exists(a.out) and not a.force:
        sys.exit("%s exists (hand edits?): use --force to overwrite" % a.out)

    build_placement()
    comps, nets = read_netlist(a.netlist)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    pretty = os.path.join(ROOT, "lib", LIB + ".pretty")

    netinfo = {}
    for name in sorted(nets):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {}
    for name, nodes in nets.items():
        for ref, pin in nodes:
            pin_net[(ref, pin)] = name

    unplaced = []
    spare_x = W + 10
    for c in sorted(comps, key=lambda c: c["ref"]):
        fp = pcbnew.FootprintLoad(pretty, c["fp"])
        fp.SetFPID(pcbnew.LIB_ID(LIB, c["fp"]))
        fp.SetReference(c["ref"])
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        for k in ("LCSC", "MPN"):
            if c["props"].get(k):
                fp.SetField(k, c["props"][k])
        if "dnp" in c["props"]:
            fp.SetDNP(True)
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        board.Add(fp)
        if c["ref"] in PLACE:
            x, y, rot = PLACE[c["ref"]]
        else:
            unplaced.append(c["ref"])
            x, y, rot = spare_x, 5.0 * len(unplaced), 0
        fp.SetPosition(mm(x, y))
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            name = pin_net.get((c["ref"], pad.GetNumber()))
            if name:
                pad.SetNet(netinfo[name])

    stale = sorted(set(PLACE) - {c["ref"] for c in comps})
    add_outline(board)
    pcbnew.SaveBoard(a.out, board)
    print("wrote %s: %d footprints, %d nets, board %gx%g mm + stem %gx%g mm"
          % (os.path.relpath(a.out, ROOT), len(comps), len(nets), W, H, STEM_W, STEM_L))
    if unplaced:
        print("NOT PLACED (parked right of the board): " + " ".join(unplaced))
    if stale:
        print("placement entries without a part: " + " ".join(stale))
    return 1 if unplaced else 0


if __name__ == "__main__":
    sys.exit(main())
