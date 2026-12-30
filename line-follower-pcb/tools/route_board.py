#!/usr/bin/env python3
"""Router interface and pours for line-follower-pcb.kicad_pcb.

    tools/kicad-cli-bwrap.sh --python tools/route_board.py --export build/route_in.json
    python3 tools/router.py build/route_in.json build/route_out.json
    tools/kicad-cli-bwrap.sh --python tools/route_board.py --routes build/route_out.json

--export writes the copper geometry the router needs (pads, holes, the
heat-shrink slots of the back edge, the C3 antenna rule area as a fence,
the net class of every net).  --routes reads the router output back into
the board, adds the GND pours on F.Cu / B.Cu and the VBAT pour of the
power region, fills and saves.  The board must be the one place_board.py
wrote: once it is edited by hand in KiCad, stop running this.
"""

import argparse
import fnmatch
import json
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BOARD = os.path.join(ROOT, "line-follower-pcb.kicad_pcb")
PRO = os.path.join(ROOT, "line-follower-pcb.kicad_pro")
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)          # grid layer 0, 1

# VBAT pour: the power region at the back right (fuse, battery tongue J4,
# switch, PSU pins).  GND keeps 0.3 mm off it; the slots clip it.
VBAT_POUR = [(55.0, 47.0), (87.7, 47.0), (87.7, 68.7), (55.0, 68.7)]
POUR_INSET = 0.3


def mm(x, y, ox, oy):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ox + x), pcbnew.FromMM(oy + y))


def to_board(p, ox, oy):
    return pcbnew.ToMM(p.x) - ox, pcbnew.ToMM(p.y) - oy


def net_classes():
    """{net pattern -> class} from the project file, as a lookup function."""
    pro = json.load(open(PRO))
    pats = [(p["pattern"], p["netclass"]) for p in pro["net_settings"]["netclass_patterns"]]

    def cls(net):
        for pat, c in pats:
            if fnmatch.fnmatchcase(net, pat):
                return c
        return "Default"
    return cls


def outline_box(bd):
    """Board extent from the Edge.Cuts outline: (x0, y0, x1, y1) in KiCad mm."""
    xs, ys = [], []
    for s in bd.GetDrawings():
        if s.GetLayer() == pcbnew.Edge_Cuts:
            for v in (s.GetStart(), s.GetEnd()):
                xs.append(pcbnew.ToMM(v.x))
                ys.append(pcbnew.ToMM(v.y))
    return min(xs), min(ys), max(xs), max(ys)


def edge_slots(bd, ox, oy, H):
    """The heat-shrink slots notched into the back edge: (x0, x1, depth).
    A slot is a pair of walls joined by a horizontal Edge.Cuts segment
    inside the board (its inner end)."""
    out = []
    for s in bd.GetDrawings():
        if s.GetLayer() != pcbnew.Edge_Cuts or s.GetShape() != pcbnew.SHAPE_T_SEGMENT:
            continue
        a = to_board(s.GetStart(), ox, oy)
        b = to_board(s.GetEnd(), ox, oy)
        if abs(a[1] - b[1]) > 1e-6:
            continue
        y = a[1]
        if y < 1e-6 or abs(y - H) < 1e-6:
            continue                        # front / back edge, not a slot end
        out.append((min(a[0], b[0]), max(a[0], b[0]), H - y))
    return sorted(out)


def export_geometry(bd, path):
    x0, y0, x1, y1 = outline_box(bd)
    ox, oy = x0, y0
    W, H = x1 - x0, y1 - y0
    cls = net_classes()
    nets = sorted(str(n) for n in bd.GetNetsByName() if str(n))
    err = pcbnew.FromMM(0.005)
    items, holes = [], []

    def polys(obj, lay):
        ps = pcbnew.SHAPE_POLY_SET()
        obj.TransformShapeToPolygon(ps, lay, 0, err, pcbnew.ERROR_OUTSIDE)
        out = []
        for i in range(ps.OutlineCount()):
            rings = [ps.Outline(i)] + [ps.Hole(i, h) for h in range(ps.HoleCount(i))]
            out.append([[to_board(r.CPoint(j), ox, oy) for j in range(r.PointCount())] for r in rings])
        return out

    for fp in bd.GetFootprints():
        for p in fp.Pads():
            net = p.GetNetname() or "<nc:%s.%s>" % (fp.GetReference(), p.GetNumber())
            for li, lay in enumerate(LAYERS):
                if not p.IsOnLayer(lay):
                    continue
                for poly in polys(p, lay):
                    items.append({"net": net, "layer": li,
                                  "kind": "pad:%s.%s" % (fp.GetReference(), p.GetNumber()), "poly": poly})
            if p.HasHole():
                d = pcbnew.ToMM(min(p.GetDrillSizeX(), p.GetDrillSizeY()))
                holes.append(list(to_board(p.GetPosition(), ox, oy)) + [d, p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH])
    for t in bd.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            x, y = to_board(t.GetPosition(), ox, oy)
            d, drill = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)), pcbnew.ToMM(t.GetDrillValue())
            for li in (0, 1):
                r = d / 2
                items.append({"net": net, "layer": li, "kind": "via",
                              "poly": [[[x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r]]]})
            holes.append([x, y, drill, False])
        else:
            li = LAYERS.index(t.GetLayer())
            a, b = to_board(t.GetStart(), ox, oy), to_board(t.GetEnd(), ox, oy)
            w2 = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            if L < 1e-9:
                continue
            nx, ny = -dy / L * w2, dx / L * w2
            items.append({"net": net, "layer": li, "kind": "track",
                          "poly": [[[a[0] + nx, a[1] + ny], [b[0] + nx, b[1] + ny],
                                    [b[0] - nx, b[1] - ny], [a[0] - nx, a[1] - ny]]]})
    fences = []
    for z in bd.Zones():
        if not z.GetIsRuleArea():
            continue
        ol = z.Outline().Outline(0)
        poly = [to_board(ol.CPoint(j), ox, oy) for j in range(ol.PointCount())]
        fences.append({"nets": [n for n in nets if not n.startswith("unconnected-")],
                       "layers": [0, 1], "poly": poly})
    json.dump({"W": W, "H": H, "items": items, "holes": holes, "nets": nets,
               "net_class": {n: cls(n) for n in nets},
               "slots": edge_slots(bd, ox, oy, H), "fences": fences}, open(path, "w"))
    print("exported %d items, %d holes, %d slots, %d fences -> %s"
          % (len(items), len(holes), len(edge_slots(bd, ox, oy, H)), len(fences), path))


def import_routes(bd, path, ox, oy):
    r = json.load(open(path))
    ni = bd.GetNetInfo()
    nets = {str(n): ni.GetNetItem(str(n)) for n in bd.GetNetsByName() if str(n)}
    for net, li, pts, w in r["tracks"]:
        for a, b in zip(pts, pts[1:]):
            if abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(bd)
            t.SetLayer(LAYERS[li])
            t.SetStart(mm(a[0], a[1], ox, oy))
            t.SetEnd(mm(b[0], b[1], ox, oy))
            t.SetWidth(pcbnew.FromMM(w))
            t.SetNet(nets[net])
            t.SetLocked(False)
            bd.Add(t)
    for net, x, y, d, drill in r["vias"]:
        v = pcbnew.PCB_VIA(bd)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetPosition(mm(x, y, ox, oy))
        v.SetWidth(pcbnew.FromMM(d))
        v.SetDrill(pcbnew.FromMM(drill))
        v.SetNet(nets[net])
        v.SetLocked(False)
        bd.Add(v)
    print("imported %d tracks, %d vias" % (len(r["tracks"]), len(r["vias"])))
    if r.get("failed"):
        print("WARNING: the router did not finish: " + ", ".join(r["failed"]))


def add_zone(bd, net, layer, pts, prio, name, ox, oy):
    z = pcbnew.ZONE(bd)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetAssignedPriority(prio)
    z.SetZoneName(name)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetMinThickness(pcbnew.FromMM(0.2))
    # without this the zone keeps the 0.5 mm default off everything: that
    # seals the 0.84 mm gaps between the module's 2.54 mm pin rows and cuts
    # the fill into islands, leaving the stitching vias dangling
    z.SetLocalClearance(pcbnew.FromMM(0.3))
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(mm(x, y, ox, oy))
    bd.Add(z)
    return z


def finish(bd, ox, oy):
    """GND pours on F.Cu and B.Cu; VBAT pour over the power region.  The GND
    pour has the higher priority: it fills first, so the stitching vias and
    the PSU's GND pins inside the VBAT region stay connected; the VBAT pour
    fills second and keeps 0.3 mm off it."""
    _, _, x1, y1 = outline_box(bd)
    W, H = x1 - ox, y1 - oy
    gnd = [(POUR_INSET, POUR_INSET), (W - POUR_INSET, POUR_INSET),
           (W - POUR_INSET, H - POUR_INSET), (POUR_INSET, H - POUR_INSET)]
    ni = bd.GetNetInfo()
    nets = {str(n): ni.GetNetItem(str(n)) for n in bd.GetNetsByName() if str(n)}
    for lay in LAYERS:
        add_zone(bd, nets["GND"], lay, gnd, 1, "GND pour", ox, oy)
        add_zone(bd, nets["VBAT"], lay, VBAT_POUR, 0, "VBAT pour", ox, oy)
    bd.BuildConnectivity()
    pcbnew.ZONE_FILLER(bd).Fill(bd.Zones())
    bd.BuildConnectivity()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", help="write router input JSON")
    ap.add_argument("--routes", help="router output JSON to import, then pours and save")
    ap.add_argument("--out", default=BOARD)
    a = ap.parse_args()
    bd = pcbnew.LoadBoard(BOARD)
    ox, oy = outline_box(bd)[:2]
    if a.export:
        export_geometry(bd, a.export)
    if a.routes:
        import_routes(bd, a.routes, ox, oy)
        finish(bd, ox, oy)
        tb = bd.GetTitleBlock()
        tb.SetTitle("Line follower logic board")
        tb.SetRevision("0.1")
        tb.SetCompany("line-follower-pcb")
        tb.SetComment(0, "Plotted layers: ${LAYER}")
        tb.SetComment(1, "Routed by tools/router.py; pours by tools/route_board.py")
        pcbnew.SaveBoard(a.out, bd)
        print("saved %s" % a.out)


if __name__ == "__main__":
    main()