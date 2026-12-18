#!/usr/bin/env python3
"""Placement of the Core2350B board (bldc_dual_driver.kicad_pcb, root project).

The board with the Waveshare Core2350B module and the external Mini560 PSU.
Runs under KiCad's Python (needs the pcbnew module), like gen_layout.py:

    tools/kicad-cli-bwrap.sh --python tools/gen_layout_core.py [--force]

It reads the netlist written by tools/validate.sh (build/bldc_dual_driver.net),
loads every footprint from lib/bldc_dual_driver.pretty, gives each its nets and
its schematic link, places it from the table below and draws the outline.
No tracks or zones.  It refuses to overwrite an existing board without --force.

Names: "front" is the top edge (y = 0), "back" the bottom edge (y = H),
"left" / "right" as seen from the top.  Board coordinates are relative to the
top-left corner (ORIGIN), x right, y down, in mm.

Zones (see *Core board placement* in docs/design-notes.md):
  back, left and right   the six half bridges (3 columns per motor), phase
                         wire pads on the back edge;
  back, middle           XT60 + fuse holder on the bottom side (the high
                         current ingress), the PSU switch to its left, the
                         Mini560 and its diode / capacitor in front of the
                         switch;
  middle                 the two DRV8323S, each in front of its three columns;
  front right            the Core2350B (only its used pads are drilled), turned so its two pin rows with the
                         signals face the right and the front edges; ENC2 (J4)
                         on the right edge, ENC1 (J3) on the left edge;
  front                  CAN A / B, the CAN transceiver, 5 V out, SWD.
"""

import argparse
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen_layout as gl  # noqa: E402  (read_netlist, mm, edge_item helpers)

LIB = gl.LIB
NETLIST = os.path.join(ROOT, "build", "bldc_dual_driver.net")
BOARD = os.path.join(ROOT, "bldc_dual_driver.kicad_pcb")

W, H = 98.1, 59.5
PITCH = 8.4                     # half-bridge column pitch
X1 = 7.6                        # motor 1, left edge of phase A column
SW_X = 39.6                     # PSU switch, centre
XT_X = 47.6                     # XT60 courtyard, left edge
X2 = 65.6                       # motor 2, left edge of phase A column
CORNER_R = 1.0
HOLE = 3.8                      # mounting hole centres, from the edges
UX, UY = W - 20.3, 15.5         # Core2350B centre

PLACE = {}
EXCLUDE = {"J5"}               # SWD header: the module is programmed through its own 6-pin cable


def put(ref, x, y, rot=0, bottom=False):
    PLACE[ref] = (x, y, rot % 360, bottom)


def yb(d):
    """y of a point d mm in front of the back edge."""
    return H - d


def place_motor(m, x0):
    """Same cell as the discrete board: three columns from x0, the DRV8323S in
    front of them (centre x0 + 14.05, 23.2 from the back edge)."""
    def ref(prefix, n):
        return "%s%d%02d" % (prefix, m, n)

    for i in range(3):
        cx = x0 + i * PITCH
        hs, ls = 1 + 2 * i, 2 + 2 * i
        put(ref("R", hs), cx + 1.0, yb(17.6), 0)
        put(ref("R", ls), cx + 3.1, yb(17.6), 0)
        put(ref("C", 21 + 2 * i), cx + 2.4, yb(15.9), 0)
        put(ref("C", 20 + 2 * i), cx + 6.4, yb(15.9), 0)
        put(ref("Q", hs), cx + 2.15, yb(12.3), 90)
        put(ref("Q", ls), cx + 2.15, yb(7.9), 180)
        put(ref("RS", 1 + i), cx + 6.25, yb(10.3), 90)
        put(ref("NT", 1 + i), cx + 6.25, yb(14.65), 0)
        put(ref("J", 1 + i), cx + 2.6, yb(2.45), 0)
    dx, dy = x0 + 14.05 + (1.0 if m == 2 else 0.0), yb(23.2)
    put(ref("U", 1), dx, dy, 0)
    put(ref("C", 1), dx - 4.7, dy - 2.0, 90)
    put(ref("C", 2), dx - 6.3, dy - 2.0, 90)
    put(ref("C", 3), dx - 4.7, dy + 1.8, 90)
    put(ref("C", 4), dx - 6.9, dy + 1.9, 90)
    put(ref("C", 6), dx - 1.6, dy - 4.6, 0)
    put(ref("C", 5), dx + 1.4, dy - 4.6, 0)
    c10, c11 = (0.0, 1.85) if m == 1 else (-1.65, 0.25)
    put(ref("C", 10), dx + c10, dy + 5.6, 0)
    put(ref("C", 11), dx + c11, dy + 5.6, 0)
    put(ref("C", 12), dx + 3.75, dy + 4.15, 90)
    put("R2" if m == 1 else "R3", dx + 4.4, dy - 2.0, 90)
    put(ref("U", 2), x0 + (3.1 if m == 1 else 22.7), yb(22.2), 90)
    put(ref("C", 30), x0 + (3.1 if m == 1 else 22.7), yb(26.8), 0)


def place_power():
    """Back middle.  Bottom side: XT60 (face on the back edge) and fuse holder
    in front of its pins.  Top: the switch (lever out of the back edge), the
    PSU (IN pads toward the switch) with D301 / C303 between."""
    put("SW301", SW_X, yb(5.65), 0)
    put("J301", XT_X + 11.85, yb(16.35), 180)   # top side; pin 1 (-) right, pin 2 (+) left
    put("F302", XT_X + 4.65, yb(24.8), 0)   # top side; pin 1 in front of the XT60 +, pin 2 toward the right
    put("PS301", SW_X, yb(24.0), 90)
    put("D301", SW_X - 1.5, yb(11.0), 0)
    put("C303", SW_X + 4.7, yb(11.0), 0)
    put("C301", XT_X + 8.2, yb(31.6), 180)   # + pad (VBAT) on the right, above the fuse pin 2


def place_front():
    put("J3", 3.4, 15.0, 270)                 # ENC1, left edge, opening outward
    put("J4", W - 3.4, 15.0, 90)              # ENC2, right edge
    put("J1", 14.0, 3.6, 180)                 # CAN A, front edge
    put("J2", 24.0, 3.6, 180)                 # CAN B
    put("U2", 33.5, 4.0, 0)
    put("C3", 33.5, 8.2, 0)
    put("J302", 44.0, 5.2, 180)               # 5 V out
    put("D303", 44.0, 14.0, 90)
    put("F301", 44.0, 21.0, 90)
    put("JP1", 28.5, 10.5, 90)
    put("R8", 30.5, 10.5, 90)


def place_module():
    put("U1", UX, UY, 90)
    # small parts under the module (top side, 0402 / 0603 only)
    put("R1", UX + 3.0, UY - 6.3, 0)
    put("R6", UX - 0.5, UY - 6.3, 0)
    put("R7", UX - 2.6, UY - 6.3, 0)
    put("R4", UX + 6.8, UY + 6.0, 90)
    put("R5", UX + 5.3, UY + 6.0, 90)
    put("C1", UX - 6.3, UY + 4.6, 90)
    put("C2", UX - 6.3, UY + 0.0, 90)
    put("C304", UX - 6.3, UY - 6.0, 90)
    put("D302", UX - 14.6, UY + 8.0, 90)
    put("R301", 47.0, yb(31.0), 90)
    put("R302", 48.5, yb(31.0), 90)


def place_holes():
    put("H301", HOLE, HOLE)
    put("H302", W - HOLE, HOLE)
    put("H303", HOLE, H - HOLE)
    put("H304", W - HOLE, H - HOLE)


def build_placement():
    place_motor(1, X1)
    place_motor(2, X2)
    place_power()
    place_front()
    place_module()
    place_holes()


def mm(x, y):
    return gl.mm(x, y)


def add_outline(board):
    r = CORNER_R
    pts = [(0, 0), (W, 0), (W, H), (0, H)]
    n = len(pts)
    sgn = gl.sgn
    trimmed = []
    for i, (x, y) in enumerate(pts):
        px, py = pts[i - 1]
        nx, ny = pts[(i + 1) % n]
        trimmed.append(((x + r * sgn(px - x), y + r * sgn(py - y)), (x, y),
                        (x + r * sgn(nx - x), y + r * sgn(ny - y))))
    for i in range(n):
        a, c, b = trimmed[i]
        arc = gl.edge_item(board, pcbnew.SHAPE_T_ARC)
        mid = (c[0] + (a[0] + b[0] - 2 * c[0]) * 0.2929, c[1] + (a[1] + b[1] - 2 * c[1]) * 0.2929)
        arc.SetArcGeometry(mm(*a), mm(*mid), mm(*b))
        seg = gl.edge_item(board, pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(mm(*b))
        seg.SetEnd(mm(*trimmed[(i + 1) % n][0]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite an existing board")
    ap.add_argument("--netlist", default=NETLIST)
    ap.add_argument("--out", default=BOARD)
    a = ap.parse_args()
    if os.path.exists(a.out) and not a.force:
        sys.exit("%s exists (hand edits?): use --force to overwrite" % a.out)

    build_placement()
    comps, nets = gl.read_netlist(a.netlist)
    comps = [c for c in comps if c["ref"] not in EXCLUDE]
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
            x, y, rot, bottom = PLACE[c["ref"]]
        else:
            unplaced.append(c["ref"])
            x, y, rot, bottom = W + 10, 5.0 * len(unplaced), 0, False
        fp.SetPosition(mm(x, y))
        fp.SetOrientationDegrees(rot)
        if bottom:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        for pad in fp.Pads():
            name = pin_net.get((c["ref"], pad.GetNumber()))
            if name:
                pad.SetNet(netinfo[name])
        if c["ref"] == "U1":
            # only the used pads are drilled (right and front rows, 5 V, 3.3 V,
            # a few grounds): the module is soldered on those
            for pad in list(fp.Pads()):
                nm = pin_net.get(("U1", pad.GetNumber()), "")
                if nm.startswith("unconnected") or pad.GetNumber() == "1":
                    fp.Remove(pad)

    stale = sorted(set(PLACE) - {c["ref"] for c in comps})
    add_outline(board)
    pcbnew.SaveBoard(a.out, board)
    print("wrote %s: %d footprints, %d nets, board %gx%g mm"
          % (os.path.relpath(a.out, ROOT), len(comps), len(nets), W, H))
    if unplaced:
        print("NOT PLACED (parked right of the board): " + " ".join(unplaced))
    if stale:
        print("placement entries without a part: " + " ".join(stale))
    return 1 if unplaced else 0


if __name__ == "__main__":
    sys.exit(main())
