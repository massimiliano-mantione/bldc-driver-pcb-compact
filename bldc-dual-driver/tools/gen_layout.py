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
    """parts: [(suffix, x, y, rot[, flip])] for motor 1 (left half).  Motor 2 is
    the mirror image about the board's vertical centre line.  Rotations are
    mirrored too, which keeps two-pin parts and the symmetric packages lined
    up; flip=True instead turns the part by 180 degrees (rot 180 -> 0), for
    parts whose pin sides must swap left/right (the low-side FETs)."""
    for p in parts:
        ref, x, y, rot = p[:4]
        flip = len(p) > 4 and p[4]
        r = "%s%d%s" % (ref[0], m, ref[1])
        if m == 1:
            put(r, x, y, rot)
        elif flip:
            put(r, W - x, y, rot + 180)
        else:
            put(r, W - x, y, 180 - rot if rot % 180 else rot)


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------

DRV_X, DRV_Y = 19.8, 8.0        # DRV8323S centre (motor 1)
ENC_X, ENC_Y = 3.6, 11.6        # encoder connector J3 (motor 1)
PLUG_KEEPOUT = (6.85, 5.6, 11.6, 17.6)   # x0, y0, x1, y1 in front of J3


def place_motor(m):
    parts = []
    # --- power stage: three half-bridge columns along the bottom edge ---------
    # column, top to bottom: caps + gate resistors / high-side FET / low-side
    # FET with the shunt beside it / phase wire pad on the bottom edge.
    for i, x0 in enumerate((0.2, 10.3, 20.4)):          # phases A, B, C
        hs, ls = 1 + 2 * i, 2 + 2 * i
        parts += [
            (("C", "%02d" % (21 + 2 * i)), x0 + 2.6, 19.1, 0),    # 10 uF 1206 VBAT-GND
            (("C", "%02d" % (20 + 2 * i)), x0 + 6.5, 19.1, 0),    # 100 nF VBAT-GND
            (("R", "%02d" % hs), x0 + 8.6, 19.1, 90),             # HS gate resistor
            (("R", "%02d" % ls), x0 + 9.8, 19.1, 90),             # LS gate resistor
            # HS: drain (VBAT) up, source (phase) down
            (("Q", "%02d" % hs), x0 + 2.6, 22.7, 90),
            # LS: drain (phase) on the outer side, down to the pad; source on
            # the inner side, into the shunt
            (("Q", "%02d" % ls), x0 + 2.6, 27.1, 180, True),
            # shunt, vertical: SP end at the bottom next to the LS source,
            # GND end at the top with the Kelvin net tie
            (("RS", "%02d" % (1 + i)), x0 + 7.4, 24.7, 90),
            (("NT", "%02d" % (1 + i)), x0 + 9.75, 20.4, 0),
            # phase wire pad on the bottom edge (copper 0.45 mm from the edge)
            (("J", "%02d" % (1 + i)), x0 + 3.0, 32.55, 0),
        ]
    # --- DRV8323S and its local parts --------------------------------------
    dx, dy = DRV_X, DRV_Y
    parts += [
        (("U", "01"), dx, dy, 0),
        (("C", "01"), dx - 4.7, dy - 2.0, 90),    # CPH-CPL
        (("C", "02"), dx - 6.3, dy - 2.0, 90),    # VCP
        (("C", "03"), dx - 4.7, dy + 1.8, 90),    # VM 100 nF
        (("C", "04"), dx - 6.9, dy + 1.9, 90),    # VM 10 uF (1206)
        (("C", "06"), dx - 1.6, dy - 4.6, 0),     # DVDD
        (("C", "05"), dx + 1.4, dy - 4.6, 0),     # +3V3
        (("C", "30"), dx + 3.5, dy - 4.6, 0),     # +3V3
        (("C", "10"), dx - 2.2, dy + 4.6, 0),     # Kelvin filters
        (("C", "11"), dx + 0.0, dy + 4.6, 0),
        (("C", "12"), dx + 2.2, dy + 4.6, 0),
        # LM75B on the VBAT feed into the bridges, beside C301
        (("U", "02"), 34.8, 22.5, 90),
    ]
    put_motor(m, parts)
    # encoder connector on the outer edge, opening inward (the plug and cable
    # stay inside the board outline; PLUG_KEEPOUT keeps parts out of the way)
    put("J3" if m == 1 else "J4", ENC_X if m == 1 else W - ENC_X, ENC_Y, 90 if m == 1 else 270)
    put("R2" if m == 1 else "R3", (dx + 4.8) if m == 1 else W - dx - 4.8, dy + 2.0, 90)


def place_center():
    cx = W / 2
    # battery fuse at the bottom centre; the battery pads are on the stem's
    # sides (place_stem), the mounting holes on both sides of the fuse
    put("F302", cx - 4.96, 29.0, 0)           # pins 1 (x) and 2 (x + 9.92)
    put("H303", cx - 12.0, 29.6)             # clear of the zip tie's path
    put("H304", cx + 12.0, 29.6)
    # bulk (damping) capacitor right above the fuse, between the two bridges
    put("C301", cx, 22.45, 180)               # + pad right, above fuse pin 2 (VBAT)
    # 5 V buck: input cap, regulator, inductor, output caps
    put("C303", cx - 2.5, 14.0, 90)           # PSU input ceramic
    put("U301", cx + 3.5, 15.6, 0)
    put("L301", cx + 9.0, 15.2)
    put("C305", cx + 3.5, 11.6, 0)
    put("C306", cx + 3.5, 9.4, 0)
    put("C307", cx + 7.0, 11.4, 0)
    put("C308", cx + 12.2, 11.0, 0)
    put("C309", cx + 9.0, 8.8, 0)
    # wires that go up (CAN x 2, 5 V out) along the top edge, in the middle
    put("J1", cx - 9.8, 3.4, 180)          # openings toward the front edge
    put("U2", cx - 1.25, 3.0, 0)
    put("JP1", cx - 3.0, 7.3, 0)
    put("R8", cx + 0.6, 7.2, 0)
    put("C3", cx + 2.6, 7.2, 0)
    put("J2", cx + 7.0, 3.4, 180)
    put("J302", cx + 16.0, 5.0, 180)        # opening toward the front edge, like J1/J2
    put("F301", cx + 16.6, 11.6, 0)           # 5 V out: polyfuse + Schottky
    put("D303", cx + 16.6, 15.3, 0)
    # left of the centre: PSU input diode, 3.3 V LDO, VBUS OR-ing, VBAT sense
    put("D301", 27.5, 4.5, 90)
    put("U403", 27.5, 10.6, 0)
    put("C421", 31.0, 10.6, 90)
    put("C422", 33.2, 10.6, 90)
    put("D302", 27.8, 14.4, 0)
    put("R301", 32.4, 13.6, 0)
    put("R302", 32.4, 14.8, 0)
    put("C304", 34.4, 14.2, 90)
    # 3V3 bulk, DRV SDO pull-up, enable/CAL pull-downs, I2C pull-ups
    put("C1", 36.5, 9.0, 90)
    put("C2", 38.6, 9.0, 90)
    for i, r in enumerate(("R1", "R4", "R5", "R6", "R7")):
        put(r, 35.6 + 1.2 * i, 16.3, 90)


def place_stem():
    cx = W / 2
    y0 = H                                    # stem top
    # battery wire pads in the stem's upper corners, on the side edges
    put("J301", SX0 + 2.55, y0 + 3.6)         # BATT+ (to fuse pin 1, above)
    put("J303", SX0 + STEM_W - 2.55, y0 + 3.6)   # BATT-
    # RP2350B: decoupling ring, flash on the right, core regulator on the left
    ux, uy = cx, y0 + 10.5
    put("U401", ux, uy, 0)
    for i, c in enumerate(["C401", "C402", "C403", "C404", "C405", "C406", "C407"]):
        put(c, ux - 6.0 + 2.0 * i, uy - 6.6, 0)
    for i, c in enumerate(["C408", "C409", "C410", "C411"]):
        put(c, ux - 6.7, uy - 4.6 + 1.6 * i, 0)
    for i, c in enumerate(["C412", "C413", "C414", "C420"]):
        put(c, ux + 6.7, uy - 4.6 + 1.6 * i, 0)
    put("U402", 57.0, y0 + 11.6, 90)
    put("C416", 36.0, y0 + 7.7, 90)
    put("L401", 36.0, y0 + 11.0, 90)
    put("C415", 36.0, y0 + 14.4, 90)
    put("C417", 34.3, y0 + 8.0, 90)
    put("R405", 34.3, y0 + 11.0, 90)
    put("J402", 31.7, y0 + 9.4, 0)            # SWD, along the left edge
    # crystal under the RP2350B
    put("Y401", cx, y0 + 18.0, 0)
    put("C418", cx - 3.4, y0 + 18.0, 90)
    put("C419", cx + 3.4, y0 + 18.0, 90)
    put("R406", cx + 4.8, y0 + 18.0, 90)
    # rear edge: power switch, USB-C, RESET / BOOT
    put("SW301", 36.0, y0 + STEM_L - 5.65, 0)   # front face on the rear edge, lever out
    put("J401", cx + 1.6, y0 + 26.4, 0)
    put("R401", cx - 2.6, y0 + 20.5, 0)
    put("R402", cx - 0.6, y0 + 20.5, 0)
    put("R403", cx + 3.6, y0 + 20.5, 0)
    put("R404", cx + 5.6, y0 + 20.5, 0)
    put("SW401", 34.6, y0 + 20.0, 0)          # RESET
    put("R408", 39.6, y0 + 20.3, 90)
    put("R409", 40.8, y0 + 20.3, 90)
    put("SW402", 56.95, y0 + 25.0, 90)        # BOOT
    put("D401", 58.4, y0 + 18.75, 90)
    put("R407", 55.2, y0 + 18.7, 90)
    # mounting holes: upper corners of the bar (H303/H304 beside the fuse)
    put("H301", 2.8, 2.8)
    put("H302", W - 2.8, 2.8)


# Zip-tie slots for the battery leads: a pair in front of each battery pad
# (toward the bar, where the cells are), 4.8 mm apart, so a tie through them
# wraps the lead under the board 3-6 mm from its solder joint and takes the
# pull of plugging the battery off the joint.  1.2 x 2.8 mm, for 2.5 mm ties.
TIE_SLOT_W, TIE_SLOT_L, TIE_SLOT_Y = 1.2, 2.8, 33.0
TIE_SLOT_X = (SX0 - 0.4, SX0 + 5.6)       # left pad; the right one is mirrored


def tie_slots():
    out = []
    for x in TIE_SLOT_X:
        out += [(x, TIE_SLOT_Y, TIE_SLOT_W, TIE_SLOT_L),
                (W - x, TIE_SLOT_Y, TIE_SLOT_W, TIE_SLOT_L)]
    return out


def keepouts():
    """Rule areas (x0, y0, x1, y1, name): no footprints in front of the
    encoder connectors, where the plug and its cable go."""
    x0, y0, x1, y1 = PLUG_KEEPOUT
    return [(x0, y0, x1, y1, "J3 plug"), (W - x1, y0, W - x0, y1, "J4 plug")]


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


def edge_item(board, shape):
    item = pcbnew.PCB_SHAPE(board)
    item.SetShape(shape)
    item.SetLayer(pcbnew.Edge_Cuts)
    item.SetWidth(pcbnew.FromMM(0.1))
    board.Add(item)
    return item


def add_slot(board, cx, cy, w, l):
    """Oval cutout on Edge.Cuts, long side along y."""
    r = w / 2
    y0, y1 = cy - l / 2 + r, cy + l / 2 - r
    for x in (cx - r, cx + r):
        seg = edge_item(board, pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(mm(x, y0))
        seg.SetEnd(mm(x, y1))
    for yc, sign in ((y0, -1), (y1, 1)):
        arc = edge_item(board, pcbnew.SHAPE_T_ARC)
        arc.SetArcGeometry(mm(cx - r, yc), mm(cx, yc + sign * r), mm(cx + r, yc))


def add_keepouts(board):
    for x0, y0, x1, y1, name in keepouts():
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName(name)
        z.SetLayer(pcbnew.F_Cu)
        z.SetDoNotAllowFootprints(True)
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowZoneFills(False)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            ol.Append(mm(x, y))
        board.Add(z)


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
    add_keepouts(board)
    for slot in tie_slots():
        add_slot(board, *slot)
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
