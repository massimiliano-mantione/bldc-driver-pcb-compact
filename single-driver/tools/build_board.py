#!/usr/bin/env python3
"""Build single_driver.kicad_pcb: placement, power-stage copper, escape
routing, maze routing of the remaining nets, pours.

    tools/kicad-cli-bwrap.sh --python tools/build_board.py [--stage place|power|all]

Needs build/single_driver.net (tools/validate.sh writes it).  It overwrites
the board: once the board is edited by hand in KiCad, stop running it.
"""

import argparse
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout as L  # noqa: E402
from layout import B, F, IN1, IN2  # noqa: E402

GATE_W, GATE_W_PIN, KELVIN_W = 0.3, 0.2, 0.2


def report_overlaps(bd):
    """Courtyard overlaps between footprints (quick check before DRC)."""
    items = []
    for ref, fp in bd.fp.items():
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        if cy.OutlineCount():
            bb = cy.BBox()
            items.append((ref, pcbnew.ToMM(bb.GetLeft()) - 100, pcbnew.ToMM(bb.GetTop()) - 100,
                          pcbnew.ToMM(bb.GetRight()) - 100, pcbnew.ToMM(bb.GetBottom()) - 100))
    out = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            ox = min(a[3], b[3]) - max(a[1], b[1])
            oy = min(a[4], b[4]) - max(a[2], b[2])
            if ox > 0.05 and oy > 0.05:
                out.append("%s/%s %.2fx%.2f" % (a[0], b[0], ox, oy))
    for ref, x0, y0, x1, y1 in items:
        if x0 < -0.01 or y0 < -1.5 or x1 > L.W + 0.01 or y1 > L.H + 0.01:
            out.append("%s outside board (%.1f %.1f %.1f %.1f)" % (ref, x0, y0, x1, y1))
    return out


# ---------------------------------------------------------------------------
# Power stage
# ---------------------------------------------------------------------------

def cell_copper(bd, ph):
    c = L.CELLS[ph]
    refs = c["refs"]
    xy = lambda u, v: L.cell_xy(c, u, v)  # noqa: E731
    netkey = {"VBAT": "VBAT", "GND": "GND", "SH": "SH" + ph, "SP": "SP" + ph}
    for key, nk, prio, poly in L.CELL_ZONES:
        if nk == "GND":            # the cells' GND zones overlap: distinct priorities
            prio += {"A": 0, "B": 2, "C": 4}[ph]
        bd.zone(netkey[nk], F, [xy(u, v) for u, v in poly], prio, name="%s %s" % (ph, key))
    bd.zone("SH" + ph, B, [xy(u, v) for u, v in L.CELL_PH_BOTTOM], 5, name="%s phase bottom" % ph)
    for u, v in L.CELL_VBAT_VIAS:
        bd.via("VBAT", *xy(u, v), d=0.6, drill=0.3)
    # local stubs: gate resistor -> FET gate, Kelvin taps
    gate_hs = bd.pad_net(refs["HS"], 4)
    gate_ls = bd.pad_net(refs["LS"], 4)
    bd.track(gate_hs, [xy(1.45, -2.29), xy(1.45, -0.975)], GATE_W)
    bd.track(gate_ls, [xy(5.8, -2.29), xy(5.8, -0.975)], GATE_W)
    bd.track("SP" + ph, [xy(7.75, 0.0), xy(6.77, -0.98)], KELVIN_W)
    bd.track("SN" + ph, [xy(7.85, -6.75), xy(7.73, -6.87)], KELVIN_W)


GND_VIAS = []


def cell_gnd_vias(bd, ph, keep_off):
    """Stitching vias of the cell's GND zones, skipping spots too close to the
    given tracks (list of (net, [(x, y) ...], width))."""
    c = L.CELLS[ph]
    for u, v in L.CELL_GND_VIAS:
        x, y = L.cell_xy(c, u, v)
        if all(seg_dist_pts(x, y, pts) > 0.3 + w / 2 + 0.2 for net, pts, w in keep_off) \
                and all(math.hypot(x - a, y - b) > 0.9 for a, b in GND_VIAS):
            bd.via("GND", x, y, d=0.6, drill=0.3)
            GND_VIAS.append((x, y))


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def seg_dist_pts(x, y, pts):
    return min(seg_dist(x, y, *a, *b) for a, b in zip(pts, pts[1:]))


def orient_2pad(bd, ref, x, y, rot, net, toward):
    """Place a two-pad part at (x, y) turned `rot` or `rot` + 180, whichever
    puts its pad on `net` nearer the point `toward`."""
    fp = bd.fp[ref]
    fp.SetPosition(L.mm(x, y))
    for r in (rot, rot + 180):
        fp.SetOrientationDegrees(r % 360)
        for p in fp.Pads():
            if p.GetNetname().lstrip("/") == net.lstrip("/"):
                px, py = L.to_board(p.GetPosition())
                q = [L.to_board(o.GetPosition()) for o in fp.Pads() if o.GetNumber() != p.GetNumber()][0]
                if math.hypot(px - toward[0], py - toward[1]) < math.hypot(q[0] - toward[0], q[1] - toward[1]):
                    return
    raise RuntimeError("cannot orient %s" % ref)


def cell_lines(ph):
    """Line start points in board coordinates, GH..SN."""
    c = L.CELLS[ph]
    return [L.cell_xy(c, *L.LINE_START[k]) for k in L.LINES]


def to_frame(ph, pts):
    """Driver side frame of phase ph: (s, t) with t = distance from the pin tips."""
    if ph == "A":       # lines travel +x into the left pins
        tip = L.CX - L.PAD_TIP
        return [(y, tip - x) for x, y in pts]
    tip = L.CY + L.PAD_TIP   # lines travel -y into the bottom pins
    return [(x, y - tip) for x, y in pts]


def from_frame(ph, pts):
    if ph == "A":
        tip = L.CX - L.PAD_TIP
        return [(tip - t, s) for s, t in pts]
    tip = L.CY + L.PAD_TIP
    return [(s, tip + t) for s, t in pts]


def pin_tip_to_centre(ph, pts):
    """Last point (pin tip) moved to the pin centre."""
    x, y = pts[-1]
    if ph == "A":
        return pts[:-1] + [(x, y), (L.CX - 2.938, y)]
    return pts[:-1] + [(x, y), (x, L.CY + 2.938)]


def route_fan(bd, ph, tracks_out):
    """Phases A and C: the five lines on F.Cu from the cell to the driver."""
    c = L.CELLS[ph]
    starts = to_frame(ph, cell_lines(ph))
    pins = [to_frame(ph, [L.drv_pin(n)])[0][0] for n in L.PHASE_PINS[ph]]
    paths = L.fan(starts, pins, +1)
    for k, (line, path) in enumerate(zip(L.LINES, paths)):
        pts = from_frame(ph, path)
        net = line + ph
        w = GATE_W if line in ("GH", "SH", "GL") else KELVIN_W
        # the last straight run into the pin is thinner (0.5 mm pin pitch)
        body, last = pts[:-1], pts[-2:]
        bd.track(net, body, w)
        bd.track(net, pin_tip_to_centre(ph, last), GATE_W_PIN)
        tracks_out.append((net, pts, w))
    # Kelvin filter cap across SP/SN where both lines run straight
    sp, sn = paths[3], paths[4]
    t_lo = max(sp[1][1] if len(sp) > 2 else 0, sn[1][1] if len(sn) > 2 else 0)
    t_hi = min(sp[0][1], sn[0][1])
    assert t_hi - t_lo > 0.8, ("no room for the Kelvin filter", ph, t_lo, t_hi)
    tm = (t_lo + t_hi) / 2
    (x, y), = from_frame(ph, [((sp[0][0] + sn[0][0]) / 2, tm)])
    spt, = from_frame(ph, [(sp[0][0], tm)])
    orient_2pad(bd, c["filt"], x, y, 0 if ph != "A" else 270, "SP" + ph, spt)


# phase B: driver pins 15..11 escape down-left on F.Cu.  Fan rank k (left to
# right: SN, SP, GL, SH, GH) sets the pin-side straight run; SP and the lines
# right of it get extra run so the SN / SP diagonals end up one 0402 pitch
# apart (the Kelvin filter cap C11 sits across them at 45 degrees) and GL
# clears the cap's SP pad.
B_VIAS_X = {"GL": 21.3, "SH": 22.0, "GH": 22.7}
B_EXTRA = (0.0, 0.56, 0.76, 0.86, 0.96)
B_CAP_X = 21.4                       # C11 centre x
ROUTE_HINTS = {}                     # net -> [x, y]: where the router must land
ROUTE_FENCES = []                    # {nets, layer, poly}: no routing there for those nets


def route_b(bd, tracks_out):
    c = L.CELLS["B"]
    pins = [L.drv_pin(n) for n in L.PHASE_PINS["B"]]        # GH, SH, GL, SP, SN
    tip = L.CY + L.PAD_TIP
    pins_s = [p[0] for p in pins]
    order = sorted(range(5), key=lambda i: pins_s[i])         # left to right
    K = {}
    starts = {}
    for k, i in enumerate(order):
        line = L.LINES[i]
        b = pins_s[i]
        e = 0.6 + 0.3 * k + B_EXTRA[k]
        K[line] = b + tip + e                                 # diagonal x + y = K
        starts[line] = [(b, L.CY + 2.938), (b, tip), (b, tip + e)]
    h = 0.48 / math.sqrt(2)
    # Kelvin filter cap across the SN / SP diagonals
    my = (K["SN"] + K["SP"]) / 2 - B_CAP_X
    pad_sp = (B_CAP_X + h, my + h)
    pad_sn = (B_CAP_X - h, my - h)
    assert abs(pad_sp[0] + pad_sp[1] - K["SP"]) < 0.02 and abs(pad_sn[0] + pad_sn[1] - K["SN"]) < 0.02
    orient_2pad(bd, c["filt"], B_CAP_X, my, 315, "SPB", pad_sp)
    ends = {}
    for line in L.LINES:
        if line in ("SP", "SN"):
            pad = pad_sp if line == "SP" else pad_sn
            vx = pad[0] - 0.9
            pts = starts[line] + [(vx, K[line] - vx)]
            w = KELVIN_W
        else:
            vx = B_VIAS_X[line]
            pts = starts[line] + [(vx, K[line] - vx)]
            w = GATE_W
        ends[line] = pts
        if line == "GL":
            continue
        net = line + "B"
        bd.track(net, pts[:3], GATE_W_PIN)
        bd.track(net, pts[2:], w)
        bd.via(net, *pts[-1])
        tracks_out.append((net, pts, w))
    # GLB stays on F.Cu: down-left along its diagonal, straight down the gap
    # between the shunt RS2 and cell C's 100 nF, then left under the shunt's
    # body (between its pads) into R4 (cell R_L) pad 1
    gx, gy = L.cell_xy(c, *L.LINE_START["GL"])                # R_L pad 1
    rs_edge = L.cell_xy(c, L.CELL_FP["RS"][0] + 1.675, 0)[0]  # RS2 pad, right edge
    cs_edge = L.cell_xy(L.CELLS["C"], L.CELL_FP["CS"][0] - 0.475, 0)[0]
    xv = (rs_edge + cs_edge) / 2
    assert cs_edge - rs_edge >= GATE_W + 0.4 + 0.1, (rs_edge, cs_edge)
    p = ends["GL"]
    a = p[-1]
    k = a[0] + a[1]                                           # 45 degree line x + y = k
    pts = p[:3] + [a, (xv, k - xv), (xv, gy), (gx, gy)]
    bd.track("GLB", pts[:3], GATE_W_PIN)
    bd.track("GLB", pts[2:], GATE_W)
    tracks_out.append(("GLB", pts, GATE_W))
    # cell side: GH / SH down to vias in front of the cell; SP to a via
    # behind the GLB track, SN from the net tie to a via left of it
    # (GH and SH vias side by side: the gate loop runs as a pair on B.Cu)
    for line, path in (("GH", [(1.45, -3.31), (1.45, -4.1)]),
                       ("SH", [(2.65, -0.975), (2.65, -4.1)]),
                       ("SP", [(6.77, -0.98), (6.77, -2.25)]),
                       ("SN", [(7.85, -6.75), (6.6, -6.75)])):
        pts = [L.cell_xy(c, *q) for q in path]
        net = line + "B"
        bd.track(net, pts, GATE_W if line in ("GH", "SH") else KELVIN_W)
        bd.via(net, *pts[-1])
        if line == "SH":
            # the gate return lands here, next to GHB (not on the phase pour)
            ROUTE_HINTS["/SHB"] = list(pts[-1])
        tracks_out.append((net, pts, GATE_W))
    # GHB / SHB come in from the front of the cell, both on the same side of
    # the Kelvin pair (no gate loop around it): no B.Cu for them under the cell
    ROUTE_FENCES.append({"nets": ["/GHB", "/SHB"], "layer": 3,
                         "poly": [L.cell_xy(c, u, v) for u, v in ((-6, -3), (12.5, -3), (12.5, 8), (-6, 8))]})


# ---------------------------------------------------------------------------
# Driver: charge pump, supplies, logic escapes
# ---------------------------------------------------------------------------

def driver_local(bd, tracks_out):
    P = L.drv_pin
    tipL = L.CX - L.PAD_TIP
    # CPL (pin 1) and CPH (pin 2) up to C1 (pad 2 = CPL right, pad 1 = CPH left)
    c1p1, c1p2 = bd.pad("C1", 1), bd.pad("C1", 2)
    x1, y1 = P(1)
    bd.track("CPL", [(x1, y1), (c1p2[0], y1), c1p2], 0.25)
    x2, y2 = P(2)
    bd.track("CPH", [(x2, y2), (c1p1[0], y2), c1p1], 0.25)
    # VCP (pin 3) left to C2 pad 2
    x3, y3 = P(3)
    c2p2 = bd.pad("C2", 2)
    bd.track("VCP", [(x3, y3), (c2p2[0], y3)], 0.25)
    # VM (4) + VDRAIN (5) -> VBAT bar along y = 19.55 to C2 pad 1, via to In2
    x4, y4 = P(4)
    x5, y5 = P(5)
    bar = 19.62
    c2p1 = bd.pad("C2", 1)
    bd.track("VBAT", [(x4, y4), (tipL - 0.35, y4), (tipL - 0.35, y5), (x5, y5)], 0.2)
    bd.track("VBAT", [(tipL - 0.35, y4), (tipL - 0.35, bar), (c2p1[0], bar), c2p1], 0.3)
    bd.via("VBAT", 20.6, bar, d=0.6, drill=0.3)
    for ref in ("C3", "C4"):
        p1 = bd.pad(ref, 1)
        v = (p1[0] - 0.95, p1[1]) if ref == "C4" else (p1[0], p1[1] - 0.85)
        bd.track("VBAT", [p1, v], 0.4)
        bd.via("VBAT", *v, d=0.6, drill=0.3)
    # PGND (40), AGND (32), CAL (31) into the exposed pad
    x40, y40 = P(40)
    bd.track("GND", [(x40, y40), (x40, y40 + 0.44), (x40 + 0.55, y40 + 1.24)], 0.15)
    x32, y32 = P(32)
    x31, y31 = P(31)
    bd.track("GND", [(x32, y32), (x32, y32 + 1.3)], 0.2)
    bd.track("GND", [(x31, y31), (x31, y31 + 0.25), (x32 + 0.05, y31 + 0.75)], 0.2)
    # DVDD (33) up to C6 pad 1
    x33, y33 = P(33)
    c6p1 = bd.pad("C6", 1)
    bd.track("DVDD", [(x33, y33), (x33, c6p1[1] + 0.7), (c6p1[0], c6p1[1])], 0.25)
    # top-side logic: INHx to vias (row 1), INLx to +3V3 vias (row 2)
    row1, row2 = L.CY - L.PAD_TIP - 0.9, L.CY - L.PAD_TIP - 1.75
    for n in (34, 36, 38):
        x, y = P(n)
        net = {34: "INHA", 36: "INHB", 38: "INHC"}[n]
        bd.track(net, [(x, y), (x, row1)], 0.15)
        bd.via(net, x, row1)
    for n in (35, 37, 39):
        x, y = P(n)
        bd.track("+3V3", [(x, y), (x, row2)], 0.15)
        bd.via("+3V3", x, row2)
    xs = [P(n)[0] for n in (35, 37, 39)]
    bd.track("+3V3", [(min(xs), row2), (max(xs), row2)], 0.2, layer=IN2)
    # right side: stubs to two staggered via columns
    col = (L.CX + L.PAD_TIP + 0.6, L.CX + L.PAD_TIP + 1.35)
    names = {21: "SOC", 22: "SOB", 23: "SOA", 24: "+3V3", 25: "DRV_nFAULT", 26: "SPI_MISO",
             27: "SPI_MOSI", 28: "SPI_SCK", 29: "DRV_nSCS", 30: "DRV_ENABLE"}
    for n in range(21, 31):
        x, y = P(n)
        vx = col[(n + 1) % 2]
        bd.track(names[n], [(x, y), (vx, y)], 0.15)
        bd.via(names[n], vx, y)
    # VREF cap (C5) on the right, between the column-2 vias
    x24, y24 = P(24)
    c5p1 = bd.pad("C5", 1)
    bd.track("+3V3", [(col[1], y24), c5p1], 0.2)


def planes(bd):
    """In1 GND plane; In2 VBAT plane under the power stage."""
    bd.zone("GND", IN1, [(0, 0), (L.W, 0), (L.W, L.H), (0, L.H)], 0, name="GND plane")
    bd.zone("VBAT", IN2, VBAT_PLANE, 2, name="VBAT plane")


# In2 VBAT plane: cell A's VBAT side (top left) down the left edge to cells B
# and C along the rear, across to the bus capacitor and the XT30 '+';
# a tongue to the VM vias left of the driver.
VBAT_PLANE = [(1.0, 12.6), (15.0, 12.6), (15.0, 9.6), (21.3, 9.6), (21.3, 20.1), (17.0, 20.1), (17.0, 19.6),
              (12.8, 19.6), (12.8, 21.0), (6.3, 21.0), (6.3, 34.9), (17.2, 34.9), (17.2, 32.0), (35.4, 32.0),
              (35.4, 27.0), (44.2, 27.0), (44.2, 32.5), (48.6, 32.5), (48.6, 37.2), (44.2, 37.2), (44.2, 38.4),
              (17.2, 38.4), (17.2, 39.5), (1.0, 39.5)]


# ---------------------------------------------------------------------------
# Router interface: copper geometry out (JSON), tracks / vias back in
# ---------------------------------------------------------------------------

LAYERS = (F, IN1, IN2, B)
PLANE_ZONES = ("GND plane", "VBAT plane")


def _polys(ps):
    out = []
    for i in range(ps.OutlineCount()):
        rings = [ps.Outline(i)] + [ps.Hole(i, h) for h in range(ps.HoleCount(i))]
        out.append([[L.to_board(r.CPoint(j)) for j in range(r.PointCount())] for r in rings])
    return out


def export_geometry(bd, path):
    """Copper per layer (polygons with holes, net name), drill holes, plane
    outlines.  Board coordinates in mm."""
    import json
    err = pcbnew.FromMM(0.005)
    items = []
    holes = []
    vias = []

    def add(obj, net, kind, layers):
        for li, lay in enumerate(LAYERS):
            if lay not in layers:
                continue
            ps = pcbnew.SHAPE_POLY_SET()
            obj.TransformShapeToPolygon(ps, lay, 0, err, pcbnew.ERROR_OUTSIDE)
            ps.Simplify()
            for poly in _polys(ps):
                items.append({"net": net, "layer": li, "kind": kind, "poly": poly})
    for ref, fp in bd.fp.items():
        for p in fp.Pads():
            net = p.GetNetname() or "<nc:%s.%s>" % (ref, p.GetNumber())
            add(p, net, "pad:%s.%s" % (ref, p.GetNumber()), [lay for lay in LAYERS if p.IsOnLayer(lay)])
            if p.HasHole():
                d = pcbnew.ToMM(min(p.GetDrillSizeX(), p.GetDrillSizeY()))
                holes.append(list(L.to_board(p.GetPosition())) + [d, p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH])
    for t in bd.b.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            add(t, net, "via", LAYERS)
            vias.append([net] + list(L.to_board(t.GetPosition())) + [pcbnew.ToMM(t.GetWidth(F))])
            holes.append(list(L.to_board(t.GetPosition())) + [pcbnew.ToMM(t.GetDrillValue()), False])
        else:
            add(t, net, "track", [t.GetLayer()])
    planes = []
    for z in bd.b.Zones():
        if z.GetZoneName() in PLANE_ZONES:
            ol = z.Outline().Outline(0)
            planes.append({"net": z.GetNetname(), "layer": LAYERS.index(z.GetLayer()),
                           "outline": [L.to_board(ol.CPoint(j)) for j in range(ol.PointCount())]})
            continue
        for lay in LAYERS:
            if z.IsOnLayer(lay) and z.HasFilledPolysForLayer(lay):
                for poly in _polys(z.GetFilledPolysList(lay)):
                    items.append({"net": z.GetNetname(), "layer": LAYERS.index(lay), "kind": "zone", "poly": poly})
    json.dump({"W": L.W, "H": L.H, "items": items, "holes": holes, "planes": planes, "vias": vias,
               "hints": ROUTE_HINTS, "fences": ROUTE_FENCES,
               "nets": sorted(n for n in bd.net)}, open(path, "w"))
    print("exported %d items, %d holes -> %s" % (len(items), len(holes), path))


def import_routes(bd, path):
    import json
    r = json.load(open(path))
    for net, li, pts, w in r["tracks"]:
        bd.track(net, [tuple(p) for p in pts], w, layer=LAYERS[li], lock=False)
    for net, x, y in r["vias"]:
        bd.via(net, x, y, lock=False)
    for net, x, y in r.get("drop_vias", []):
        for t in list(bd.b.GetTracks()):
            if t.GetClass() == "PCB_VIA" and t.GetNetname() == net:
                tx, ty = L.to_board(t.GetPosition())
                if abs(tx - x) < 0.01 and abs(ty - y) < 0.01:
                    bd.b.Remove(t)
    print("imported %d tracks, %d vias" % (len(r["tracks"]), len(r["vias"])))


def finish(bd):
    """GND pours on F, In2 (outside the VBAT plane) and B; refill."""
    outline = [(0.3, 0.3), (L.W - 0.3, 0.3), (L.W - 0.3, L.H - 0.3), (0.3, L.H - 0.3)]
    for lay, name in ((F, "GND top"), (IN2, "GND In2"), (B, "GND bottom")):
        bd.zone("GND", lay, outline, 0, name=name)
    bd.fill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("place", "power", "all"), default="all")
    ap.add_argument("--out", default=L.BOARD)
    ap.add_argument("--export", help="write router input JSON")
    ap.add_argument("--routes", help="router output JSON to import (stage all)")
    a = ap.parse_args()
    L.build_placement()
    bd = L.Board()
    if bd.missing:
        print("NOT PLACED: " + " ".join(bd.missing))
    tracks = []
    if a.stage in ("power", "all"):
        for ph in "ABC":
            cell_copper(bd, ph)
        route_fan(bd, "A", tracks)
        route_fan(bd, "C", tracks)
        route_b(bd, tracks)
        driver_local(bd, tracks)
        for ph in "ABC":
            cell_gnd_vias(bd, ph, tracks)
        planes(bd)
        bd.fill()
    for o in report_overlaps(bd):
        print("overlap: " + o)
    if a.export:
        export_geometry(bd, a.export)
    if a.stage == "all":
        import_routes(bd, a.routes)
        finish(bd)
    pcbnew.SaveBoard(a.out, bd.b)
    print("saved %s" % a.out)


if __name__ == "__main__":
    main()
