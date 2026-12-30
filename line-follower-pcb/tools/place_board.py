"""Create line-follower-pcb.kicad_pcb: outline, placement, labels.  No routing.

    tools/kicad-cli-bwrap.sh sch export netlist -o build/line-follower-pcb.net line-follower-pcb.kicad_sch
    tools/kicad-cli-bwrap.sh --python tools/place_board.py [--force]

Coordinates in mm from the front left corner: x to the right, y to the BACK
(front edge at the top of the screen, as in single-driver).
Refuses to overwrite an existing board without --force.
"""
import os
import sys

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "bldc-dual-driver", "tools"))
from sexp import find, find_all, parse  # noqa: E402

NAME = "line-follower-pcb"
W, H = 88.0, 69.0
HOLE = 2.8                          # M2 hole centres from the edges, as on the driver
CX = W / 2
# heat-shrink slots: 1.5 mm gaps between the 10 mm battery tongue pads (pitch
# 11.5 mm) and at both ends of the tongue field, 9 mm deep from the back edge
SLOT_W, SLOT_DEPTH = 1.5, 9.0
SLOT_XS = [CX - 17.25 - 5.0 - SLOT_W + i * 11.5 for i in range(5)]
OX, OY = 100.0, 60.0                # board corner on the KiCad page
LIBS = {"line_follower": os.path.join(ROOT, "lib", "line_follower.pretty"),
        "parts_library": os.path.join(ROOT, "..", "parts-library", "lib", "parts_library.pretty")}

# ref: (x, y, rotation) of the footprint origin
PLACE = {
    # left: P4, USB-C to the front, its power / IMU / CAN pins to the middle
    "U1": (10.65, H / 2, 0),
    # right: C3 in front (USB-C to the front), PSU behind it with its input at the back, switch on the back edge
    "U2": (77.4, 16.65, 0), "PS1": (78.5, 46.7, 90), "SW1": (75.6, 65.2, 0),
    # front row: 5 V and CAN per driver, IR in the middle
    "J5": (25.0, 3.4, 0), "J7": (33.0, 3.2, 0), "J9": (CX - 2.54, 2.6, 90), "J8": (51.0, 3.2, 0), "J6": (60.5, 3.4, 0),
    # second row: distance sensor, 5 V diodes next to their modules
    "J10": (CX - 3.0, 10.6, 0), "D2": (23.4, 10.6, 0), "D3": (64.6, 10.6, 180),
    # IMU on the centre line, series resistors beside it
    "U3": (CX, 30.5, 0),
    "R3": (25.5, 28.5, 90), "R1": (58.6, 28.5, 90), "R2": (61.9, 28.5, 90), "R4": (65.2, 28.5, 90),
    "U4": (29.7, 37.5, 180),
    # power, back centre: pads, fuse in front of J3 / J4, then switch -> D1 -> C1 -> PSU
    "F1": (50.2, 52.3, 0), "D1": (66.45, 41.0, 270), "C1": (60.4, 43.0, 180),
    "J1": (CX - 17.25, H - 4.5, 90), "J2": (CX - 5.75, H - 4.5, 90), "J3": (CX + 5.75, H - 4.5, 90),
    "J4": (CX + 17.25, H - 4.5, 90),
    "H1": (HOLE, HOLE, 0), "H2": (W - HOLE, HOLE, 0), "H3": (HOLE, H - HOLE, 0), "H4": (W - HOLE, H - HOLE, 0),
}
# silkscreen: text, x, y, size.  Connectors: one label with the reference in it
LABELS = [
    ("J5 5V", 27.2, 8.0, 0.8), ("J7 CAN", 35.0, 7.6, 0.8), ("J9 IR", CX, 5.3, 0.8), ("J10 DISTANCE", CX, 7.3, 0.8),
    ("J8 CAN", 53.0, 7.6, 0.8), ("J6 5V", 61.75, 8.0, 0.8), ("ON", 67.6, 62.7, 0.7),
    ("J1 BAT1-/MAIN-", CX - 17.25, H - 9.7, 0.7), ("J2 BAT1+/BAT2-", CX - 5.75, H - 9.7, 0.7),
    ("J3 BAT2+", CX + 5.75, H - 9.7, 0.8), ("J4 MAIN+", CX + 17.25, H - 9.7, 0.8),
]
# reference positions of the other parts; modules and fuse: inside the outline
REFS = {"U1": (10.65, 34), "U2": (77.4, 18), "PS1": (78.5, 47), "U3": (CX, 23), "U4": (29.7, 44), "F1": (55.16, 52.6),
        "SW1": (78, 65.2 - 2.4), "D1": (66.45, 38.3), "D2": (28.5, 13.1), "D3": (59.5, 13.1), "C1": (57.9, 36.7),
        "R3": (25.5, 30.5), "R1": (58.6, 30.5), "R2": (61.9, 30.5), "R4": (65.2, 30.5)}


def pt(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))


def load(board):
    net = parse(open(os.path.join(ROOT, "build", NAME + ".net")).read())
    fps = {}
    for c in find_all(find(net, "components"), "comp"):
        ref, (lib, name) = str(find(c, "ref")[1]), find(c, "footprint")[1].split(":")
        fp = pcbnew.FootprintLoad(LIBS[lib], name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(str(find(c, "value")[1]))
        fp.SetPath(pcbnew.KIID_PATH(str(find(find(c, "sheetpath"), "tstamps")[1]) + str(find(c, "tstamps")[1])))
        fields = {str(find(f, "name")[1]): (str(f[2]) if len(f) > 2 else "") for f in find_all(find(c, "fields"), "field")}
        for k, v in fields.items():
            if k not in ("Reference", "Value", "Footprint"):
                fp.SetField(k, v)
        for f in fp.GetFields():
            if f.GetName() not in ("Reference", "Value"):
                f.SetVisible(False)
        board.Add(fp)
        fps[ref] = fp
    for n in find_all(find(net, "nets"), "net"):
        item = pcbnew.NETINFO_ITEM(board, str(find(n, "name")[1]))
        board.Add(item)
        for node in find_all(n, "node"):
            for pad in fps[str(find(node, "ref")[1])].Pads():
                if pad.GetNumber() == str(find(node, "pin")[1]):
                    pad.SetNet(item)
    return fps


def main():
    path = os.path.join(ROOT, NAME + ".kicad_pcb")
    if os.path.exists(path) and "--force" not in sys.argv:
        sys.exit("%s exists: use --force to overwrite it" % path)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(2)
    fps = load(board)
    assert set(fps) == set(PLACE), set(fps) ^ set(PLACE)
    for ref, (x, y, rot) in PLACE.items():
        fps[ref].SetPosition(pt(x, y))
        fps[ref].SetOrientationDegrees(rot)
        r = fps[ref].Reference()
        r.SetVisible(ref in REFS)
        if ref in REFS:
            r.SetPosition(pt(*REFS[ref]))
            r.SetTextAngleDegrees(0)
            r.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.8), pcbnew.FromMM(0.8)))
            r.SetTextThickness(pcbnew.FromMM(0.12))
    for g in fps["U4"].GraphicalItems():            # its pin names must turn with it
        if isinstance(g, pcbnew.PCB_TEXT):
            g.SetKeepUpright(False)
    # outline: the heat-shrink slots are notches cut into the back edge,
    # one polyline as on the committed board
    pts = [(0.0, H)]
    for x in SLOT_XS:
        pts += [(x, H), (x, H - SLOT_DEPTH), (x + SLOT_W, H - SLOT_DEPTH), (x + SLOT_W, H)]
    pts += [(W, H), (W, 0.0), (0.0, 0.0), (0.0, H)]
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pt(xa, ya))
        s.SetEnd(pt(xb, yb))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        board.Add(s)
    # no copper under the C3's antenna (between its last pins)
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    ls.AddLayer(pcbnew.F_Cu)
    ls.AddLayer(pcbnew.B_Cu)
    z.SetLayerSet(ls)
    z.SetZoneName("C3 antenna")
    x, y, _ = PLACE["U2"]
    o = z.Outline()
    o.NewOutline()
    for a, b in ((-6, 8), (6, 8), (6, 14), (-6, 14)):
        o.Append(pt(x + a, y + b))
    board.Add(z)
    for txt, x, y, size in LABELS:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(txt)
        t.SetPosition(pt(x, y))
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        t.SetTextThickness(pcbnew.FromMM(size * 0.15))
        board.Add(t)
    pcbnew.SaveBoard(path, board, True)         # True: leave the .kicad_pro alone


if __name__ == "__main__":
    main()
