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
    bd.zone("SP" + ph, B, [xy(u, v) for u, v in L.CELL_SP_BOTTOM], 8, name="%s SP bottom" % ph)
    for net, spots in (("VBAT", L.CELL_VBAT_VIAS), ("SH" + ph, L.CELL_PH_VIAS), ("SP" + ph, L.CELL_SP_VIAS)):
        for u, v in spots:
            bd.via(net, *xy(u, v), d=0.6, drill=0.3)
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


ROUTE_HINTS = {}                     # net -> [x, y]: where the router must land
ROUTE_FENCES = []                    # {nets, layer, poly}: no routing there for those nets

# pin-side straight run of each line: decreasing from GH to SN, so the 45
# degree runs of neighbouring lines stay 0.8 / sqrt(2) apart
PIN_RUN = {"GH": 1.8, "SH": 1.5, "GL": 1.2, "SP": 0.9, "SN": 0.6}
LINE_W = {"GH": GATE_W, "SH": GATE_W, "GL": GATE_W, "SP": KELVIN_W, "SN": KELVIN_W}

# phase A: the lines run right out of the cell, down a channel between the
# cells and the module (legs), right again behind the module (runs), then
# 45 degrees into the driver's front pins 10..6
A_LEG = {"SN": 18.8, "SP": 19.8, "GL": 20.5, "SH": 21.2, "GH": 21.9}
A_RUN = {"GH": 29.6, "SH": 30.3, "GL": 31.0, "SP": 31.7, "SN": 32.7}
# phase C: right out of the cell, up the same channel (behind phase B), then
# 45 degrees into the driver's left pins 16..20
C_LEG = {"GH": 18.8, "SH": 19.5, "GL": 20.2, "SP": 20.9, "SN": 21.9}


def draw_line(bd, net, pts, w, pin_from, tracks_out):
    """Track along pts at width w, the part from point index pin_from on at
    the pin width (the driver's 0.5 mm pitch)."""
    bd.track(net, pts[:pin_from + 1], w)
    bd.track(net, pts[pin_from:], GATE_W_PIN)
    tracks_out.append((net, pts, w))


def route_a(bd, tracks_out):
    c = L.CELLS["A"]
    yt = L.TIP_FRONT
    for line, (xs, ys), n in zip(L.LINES, cell_lines("A"), L.PHASE_PINS["A"]):
        px = L.drv_pin(n)[0]
        yh = A_RUN[line]
        e = PIN_RUN[line]
        d = (yt - e) - yh
        assert d > -1e-6, (line, d)
        pts = [(xs, ys), (A_LEG[line], ys), (A_LEG[line], yh), (px - d, yh), (px, yt - e), (px, yt),
               (px, L.CY - 2.938)]
        draw_line(bd, line + "A", pts, LINE_W[line], 4, tracks_out)
    # Kelvin filter cap across the SP / SN runs, just before they turn into the pins
    x = 22.6
    orient_2pad(bd, c["filt"], x, (A_RUN["SP"] + A_RUN["SN"]) / 2, 90, "SPA", (x, A_RUN["SP"]))


def route_c(bd, tracks_out):
    c = L.CELLS["C"]
    xt = L.TIP_LEFT
    for line, (xs, ys), n in zip(L.LINES, cell_lines("C"), L.PHASE_PINS["C"]):
        py = L.drv_pin(n)[1]
        e = PIN_RUN[line]
        d = (xt - e) - C_LEG[line]
        assert d > 0, (line, d)
        pts = [(xs, ys), (C_LEG[line], ys), (C_LEG[line], py + d), (xt - e, py), (xt, py),
               (L.CX - 2.938, py)]
        draw_line(bd, line + "C", pts, LINE_W[line], 3, tracks_out)
    y = 41.9
    orient_2pad(bd, c["filt"], (C_LEG["SP"] + C_LEG["SN"]) / 2, y, 0, "SPC", (C_LEG["SP"], y))


def route_b(bd, tracks_out):
    """Phase B, whose pins 11..15 (SN, SP, GL, SH, GH from the front) run the
    other way round from the cell's lines (GH, SH, GL, SP, SN):
      GLB  straight on F.Cu, cell to pin 13;
      GHB  hops once under SHB on B.Cu next to the cell (GH now behind SH);
           GHB / SHB then run as a pair on F.Cu, drop through vias in front
           of GLB, pass under it on B.Cu, and come up behind it into pins
           14 / 15;
      SPB / SNB  go down through vias at the cell and run as a pair on In2,
           in front of the GHB / SHB vias, up through vias in front of GLB
           into pins 12 / 11, with the filter cap C11 across them there.
    F.Cu and In2 are shielded from each other by the In1 plane; In2 meets
    only GLB on B.Cu (no switch node), and SPB / SNB stay 1 mm from the
    GHB / SHB copper on In2 and B.Cu."""
    c = L.CELLS["B"]
    xy = lambda u, v: L.cell_xy(c, u, v)  # noqa: E731
    xt, xc = L.TIP_LEFT, L.CX - 2.938
    y11, y12, y13, y14, y15 = (L.drv_pin(n)[1] for n in (11, 12, 13, 14, 15))
    yf = y13 - 0.6                      # GH / SH vias in front of GLB
    xs_v, xg_v = 19.6, 18.6             # SH / GH via columns
    # GLB
    gx, gy = xy(*L.LINE_START["GL"])
    assert abs(gy - y13) < 1e-6, (gy, y13)
    draw_line(bd, "GLB", [(gx, gy), (21.6, gy), (xt, gy), (xc, gy)], GATE_W, 1, tracks_out)
    # GHB: resistor pad -> via -> B.Cu under SHB -> via behind SHB
    g0 = xy(*L.LINE_START["GH"])
    v1 = (g0[0] + 0.74, g0[1])
    v2 = (v1[0] + 0.8, g0[1] + 1.8)
    bd.track("GHB", [g0, v1], GATE_W)
    bd.via("GHB", *v1)
    bd.track("GHB", [v1, v2], GATE_W, layer=B)
    bd.via("GHB", *v2)
    gh = [v2, (xg_v - (yf - v2[1]), v2[1]), (xg_v, yf)]
    bd.track("GHB", gh, GATE_W)
    bd.via("GHB", xg_v, yf)
    bd.track("GHB", [(xg_v, yf), (xg_v, y13 + 1.2)], GATE_W, layer=B)
    bd.via("GHB", xg_v, y13 + 1.2)
    draw_line(bd, "GHB", [(xg_v, y13 + 1.2), (20.2, y13 + 1.2), (20.4, y15), (21.6, y15), (xt, y15),
                          (xc, y15)], 0.25, 3, tracks_out)
    tracks_out.append(("GHB", [g0, v1, v2] + gh, GATE_W))
    # SHB
    s0 = xy(*L.LINE_START["SH"])
    sh = [s0, (xs_v - (yf - s0[1]), s0[1]), (xs_v, yf)]
    bd.track("SHB", sh, GATE_W)
    bd.via("SHB", xs_v, yf)
    bd.track("SHB", [(xs_v, yf), (xs_v, y13 + 0.6)], GATE_W, layer=B)
    bd.via("SHB", xs_v, y13 + 0.6)
    draw_line(bd, "SHB", [(xs_v, y13 + 0.6), (xs_v + 0.1, y14), (21.6, y14), (xt, y14), (xc, y14)],
              0.25, 2, tracks_out)
    tracks_out.append(("SHB", sh, GATE_W))
    # SPB / SNB: cell-side vias (as in the first revision) ...
    for line, path in (("SP", [(6.77, -0.98), (6.77, -2.25)]), ("SN", [(7.85, -6.75), (6.6, -6.75)])):
        pts = [xy(*q) for q in path]
        bd.track(line + "B", pts, KELVIN_W)
        bd.via(line + "B", *pts[-1])
        tracks_out.append((line + "B", pts, KELVIN_W))
    # ... and driver-side vias, stubs into pins 11 / 12, filter cap
    sn_v, sp_v = (22.1, y13 - 1.65), (21.5, y13 - 0.8)
    bd.via("SNB", *sn_v)
    bd.via("SPB", *sp_v)
    draw_line(bd, "SNB", [sn_v, (sn_v[0] + (y11 - sn_v[1]), y11), (xt, y11), (xc, y11)], KELVIN_W, 2, tracks_out)
    draw_line(bd, "SPB", [sp_v, (sp_v[0] + (y12 - sp_v[1]), y12), (xt, y12), (xc, y12)], KELVIN_W, 2, tracks_out)
    # the In2 run, 0.4 mm apart, both on the front side of the GHB / SHB vias (a
    # loop around them would pick up the switch node) and 1 mm clear of them
    sp0, sn0 = xy(6.77, -2.25), xy(6.6, -6.75)
    xo, yo = sn0[0] + 1.15, sp_v[1] - 1.3                # SPB: inner line
    k = 0.4 * (math.sqrt(2) - 1)
    bd.track("SPB", [sp0, (sn0[0] - 0.85, sp0[1]), (sn0[0] - 0.3, sp0[1] + 0.55), (sn0[0] + 0.45, sp0[1] + 0.55),
                     (xo, sp0[1] - 0.15), (xo, yo + 0.95), (xo + 0.95, yo), (sp_v[0] - 1.3, yo), sp_v],
             KELVIN_W, layer=IN2)
    d = sn_v[1] - (yo - 0.4)
    bd.track("SNB", [sn0, (xo - 0.4, sn0[1] - 0.75), (xo - 0.4, yo + 0.95 - k), (xo + 0.95 - k, yo - 0.4),
                     (sn_v[0] - d, yo - 0.4), sn_v], KELVIN_W, layer=IN2)
    cy = y13 - 2.35
    orient_2pad(bd, c["filt"], (sp_v[0] + sn_v[0]) / 2 - 0.2, cy, 0, "SPB", (sp_v[0], cy))
    p_sp, p_sn = bd.pad(c["filt"], 1), bd.pad(c["filt"], 2)
    if bd.pad_net(c["filt"], 1).GetNetname().lstrip("/") != "SPB":
        p_sp, p_sn = p_sn, p_sp
    bd.track("SNB", [p_sn, sn_v], KELVIN_W)
    bd.track("SPB", [p_sp, (sp_v[0], p_sp[1] + (sp_v[0] - p_sp[0])), sp_v], KELVIN_W)


# ---------------------------------------------------------------------------
# Driver: charge pump, supplies, logic escapes
# ---------------------------------------------------------------------------

def driver_local(bd, tracks_out):
    """The first revision's driver-local copper, written in the rotation-0
    frame (driver at (25, 20)) and turned onto the board by L.T."""
    P = L.drv_pin0
    t = lambda pts: [L.T(*p) for p in pts]  # noqa: E731
    pad = lambda ref, n: L.Tinv(*bd.pad(ref, n))  # noqa: E731

    def track(net, pts, w, layer=F):
        bd.track(net, t(pts), w, layer=layer)

    def via(net, x, y, **kw):
        bd.via(net, *L.T(x, y), **kw)
    tipL = L.L0X - L.PAD_TIP
    # charge pump and VM (board coordinates).  Pins 1-3 lean right, which leaves a
    # VBAT strip beside C3, from pins 4 / 5 to C2 and C4
    Q = L.drv_pin
    yb = L.TIP_FRONT - 0.1
    (x1, yp), x2, x3, x4, x5 = Q(1), Q(2)[0], Q(3)[0], Q(4)[0], Q(5)[0]
    c1h, c1l = bd.pad("C1", 1), bd.pad("C1", 2)
    k = yb - c1l[1]
    bd.track("CPL", [(x1, yp), (x1, yb), (x1 + k, yb - k), c1l], 0.2)
    bd.track("CPH", [(x2, yp), (x2, yb), (x2 + 0.55, yb - 0.55), (x2 + 0.55, c1h[1]), c1h], 0.2)
    vcp = bd.pad("C2", 2)
    bd.track("VCP", [(x3, yp), (x3, yb), (x3 + 0.55, yb - 0.55), (x3 + 0.55, vcp[1])], 0.2)
    c3v, c3g = bd.pad("C3", 1), bd.pad("C3", 2)
    for x in (x4, x5):
        bd.track("VBAT", [(x, yp), (x, c3v[1] + 0.15)], 0.2)
    c2v, c4v, c4g = bd.pad("C2", 1), bd.pad("C4", 1), bd.pad("C4", 2)
    bd.track("VBAT", [c3v, (x4 + 0.17, c3v[1]), (x3, c3v[1] - 0.33), (x3, c2v[1]), c2v], 0.45)
    bd.track("VBAT", [c2v, (c4v[0], c2v[1])], 0.8)
    bd.track("VBAT", [c4v, (30.2, c4v[1] + 0.6), (30.2, 31.95)], 0.4)
    bd.via("VBAT", 30.2, 31.95, d=0.6, drill=0.3)
    r15 = bd.pad("R15", 1)
    bd.track("VBAT", [r15, (r15[0], 33.35)], 0.3)
    bd.via("VBAT", r15[0], 33.35, d=0.6, drill=0.3)
    # GND vias right at C3 and C4
    for start, spots in ((c3g, [(27.2, 32.1), (26.75, 31.5)]), (c4g, [(33.2, 32.0), (34.05, 32.0)])):
        for q in spots:
            bd.track("GND", [start, q], 0.4)
            bd.via("GND", *q, d=0.6, drill=0.3)
    # PGND (40), AGND (32), CAL (31) into the exposed pad
    x40, y40 = P(40)
    track("GND", [(x40, y40), (x40, y40 + 0.44), (x40 + 0.55, y40 + 1.24)], 0.15)
    x32, y32 = P(32)
    x31, y31 = P(31)
    track("GND", [(x32, y32), (x32, y32 + 1.3)], 0.2)
    track("GND", [(x31, y31), (x31, y31 + 0.25), (x32 + 0.05, y31 + 0.75)], 0.2)
    # DVDD (33) to C6 pad 1
    x33, y33 = P(33)
    c6p1 = pad("C6", 1)
    track("DVDD", [(x33, y33), (x33, c6p1[1] + 0.7), (c6p1[0], c6p1[1])], 0.25)
    # INHx to vias (row 1), INLx to +3V3 vias (row 2)
    row1, row2 = L.L0Y - L.PAD_TIP - 0.9, L.L0Y - L.PAD_TIP - 1.75
    for n in (34, 36, 38):
        x, y = P(n)
        net = {34: "INHA", 36: "INHB", 38: "INHC"}[n]
        track(net, [(x, y), (x, row1)], 0.15)
        via(net, x, row1)
    for n in (35, 37, 39):
        x, y = P(n)
        track("+3V3", [(x, y), (x, row2)], 0.15)
        via("+3V3", x, row2)
    xs = [P(n)[0] for n in (35, 37, 39)]
    track("+3V3", [(min(xs), row2), (max(xs), row2)], 0.2, layer=IN2)
    # pins 21-30: stubs to two staggered via rows
    col = (L.L0X + L.PAD_TIP + 0.6, L.L0X + L.PAD_TIP + 1.35)
    names = {21: "SOC", 22: "SOB", 23: "SOA", 24: "+3V3", 25: "DRV_nFAULT", 26: "SPI_MISO",
             27: "SPI_MOSI", 28: "SPI_SCK", 29: "DRV_nSCS", 30: "DRV_ENABLE"}
    for n in range(21, 31):
        x, y = P(n)
        vx = col[(n + 1) % 2]
        track(names[n], [(x, y), (vx, y)], 0.15)
        via(names[n], vx, y)
    # VREF cap (C5) between the row-2 vias
    x24, y24 = P(24)
    c5p1 = pad("C5", 1)
    track("+3V3", [(col[1], y24), c5p1], 0.2)


def can_bus(bd):
    """CANH / CANL as a 0.2 mm pair, 0.2 mm apart: on F.Cu over In1 from U4 to
    CAN B (J5) and on to the terminator, no vias; on B.Cu between J5 and J4."""
    h, l = bd.pad("U4", 7), bd.pad("U4", 6)
    h5, l5, h4, l4 = bd.pad("J5", 1), bd.pad("J5", 2), bd.pad("J4", 1), bd.pad("J4", 2)
    w = 0.2
    bd.track("CANH", [h, (h[0], 6.2), (h[0] + 0.7, 5.5), (27.5, 5.5), (27.5 + h5[1] - 5.5, h5[1]), h5], w)
    x0, yl = 27.5 - 0.166, h5[1] + 1.25                  # yl: round the rear of J5 pin 1
    bd.track("CANL", [l, (l[0], 6.5), (l[0] + 0.6, 5.9), (x0, 5.9), (x0 + yl - 5.9, yl),
                      (l5[0] - 0.65, yl), (l5[0], yl - 0.65), l5], w)
    for a, b, x in ((h5, h4, 32.7), (l5, l4, 33.1)):
        bd.track("CANH" if a is h5 else "CANL",
                 [a, (a[0], 7.6), (x, 6.8), (x, 3.9), (a[0], 3.1), b], w, layer=B)
    r1, r2, j1, j2 = bd.pad("R20", 1), bd.pad("R20", 2), bd.pad("JP1", 1), bd.pad("JP1", 2)
    bd.track("CANH", [h5, (h5[0], 6.2), (h5[0] + 0.5, 5.7), (r1[0] - 0.8, 5.7), r1], w)
    bd.track("CANL", [l5, (l5[0], 6.6), (l5[0] + 0.5, 6.1), (j2[0] - 2.1, 6.1), (j2[0] - 0.1, 8.1), j2], w)
    bd.track("CAN_TERM", [r2, (r2[0], j1[1])], w)


# B.Cu +5 V feed from J6 to the servo pin of J9: 1.5 mm wide, down between the
# gate lines and the module's pin column, then behind the module; 1.1 mm for
# 2.4 mm past J9 pin 1
SERVO_5V = [(25.1, 2.1), (27.3, 2.1), (27.3, 7.4), (22.75, 7.4), (22.75, 29.45), (42.6, 29.45), (42.6, 32.4),
            (40.6, 32.4), (40.6, 30.9), (40.25, 30.55), (37.95, 30.55), (37.55, 30.95), (21.2, 30.95), (21.2, 5.8),
            (25.1, 5.8)]


def supply_5v(bd):
    bd.zone("+5V", B, SERVO_5V, 10, name="+5V servo feed")
    a = bd.pad("D1", 2)
    for x in (26.9, 26.1):
        bd.via("+5V", x, 6.9, d=0.6, drill=0.3)
    bd.track("+5V", [(26.1, 6.9), (26.9, 6.9), (a[0], 7.6), a], 0.6)


def battery_input(bd):
    """C7 and J10: a VBAT pour on F.Cu with vias to In2 / B.Cu, GND vias at C7's
    '-' pad, and vias joining the In2 and B.Cu VBAT bands."""
    bd.zone("VBAT", F, [(30.8, 46.9), (38.2, 46.9), (38.2, 51.9), (36.8, 51.9), (36.8, 52.5), (30.8, 52.5)], 6,
            name="VBAT top")
    for x in (31.5, 34.8, 36.1):            # 1.3 mm pitch: keeps In1 whole between them
        for i in range(4):
            bd.via("VBAT", x, 47.5 + 1.3 * i, d=0.6, drill=0.3)
    gx, gy = bd.pad("C7", 2)
    for x in (gx - 1.4, gx + 1.4):
        for dy in (-1.4, -0.45, 0.5, 1.45):
            bd.via("GND", x, gy + dy, d=0.6, drill=0.3)
            bd.track("GND", [(gx, gy + dy), (x, gy + dy)], 0.8)
    for x, y in ((29.3, 46.0), (29.3, 49.0), (29.3, 52.0), (29.3, 55.5), (26.0, 56.5), (16.5, 52.1), (14.0, 52.1)):
        bd.via("VBAT", x, y, d=0.6, drill=0.3)


def planes(bd):
    """In1 GND plane; VBAT planes on In2 and B.Cu."""
    bd.zone("GND", IN1, [(0, 0), (L.W, 0), (L.W, L.H), (0, L.H)], 0, name="GND plane")
    bd.zone("VBAT", IN2, VBAT_PLANE, 2, name="VBAT plane")
    bd.zone("VBAT", B, VBAT_BOTTOM, 2, name="VBAT bottom")


# In2 VBAT plane: a strip under the three cells along the left edge, a band
# behind the driver across to the battery '+' tongue (J10) on the right edge,
# and a narrow riser to the VM parts in front of the driver.  Edge.Cuts slots
# are cleared by the fill.
VBAT_PLANE = [(0.5, 8.6), (15.7, 8.6), (15.7, 44.4), (34.6, 44.4), (34.6, 34.1), (29.6, 34.1), (29.6, 31.4),
              (30.8, 31.4), (30.8, 32.7), (35.9, 32.7), (35.9, 44.4), (36.9, 44.4), (36.9, 46.0), (45.7, 46.0),
              (45.7, 52.9), (36.9, 52.9), (36.9, 53.6), (30.9, 53.6), (30.9, 57.3), (0.5, 57.3)]
# B.Cu VBAT plane: the same strip and band in parallel (no riser); it also
# spreads the high-side FETs' heat.  The phase copper cuts into it.
VBAT_BOTTOM = [(7.9, 8.85), (15.7, 8.85), (15.7, 44.4), (36.9, 44.4), (36.9, 46.9), (38.2, 46.9), (38.2, 51.9),
               (36.9, 51.9), (36.9, 53.6), (30.9, 53.6), (30.9, 57.3), (7.9, 57.3)]

# Bottom-side area for an (electrically insulated) heatsink, drawn on B.Fab:
# clear of the wire pads, their heat-shrink slots and all through-hole pins
HEATSINK = [(7.6, 8.5), (21.5, 8.5), (21.5, 32.5), (36.5, 32.5), (36.5, 57.5), (7.6, 57.5)]


def heatsink_outline(bd):
    for a, b in zip(HEATSINK, HEATSINK[1:] + HEATSINK[:1]):
        s = pcbnew.PCB_SHAPE(bd.b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.B_Fab)
        s.SetWidth(pcbnew.FromMM(0.15))
        s.SetStart(L.mm(*a))
        s.SetEnd(L.mm(*b))
        bd.b.Add(s)


# ---------------------------------------------------------------------------
# Router interface: copper geometry out (JSON), tracks / vias back in
# ---------------------------------------------------------------------------

LAYERS = (F, IN1, IN2, B)
PLANE_ZONES = ("GND plane", "VBAT plane", "VBAT bottom")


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
               "hints": ROUTE_HINTS, "fences": ROUTE_FENCES, "slots": L.slots(),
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
        route_a(bd, tracks)
        route_c(bd, tracks)
        route_b(bd, tracks)
        driver_local(bd, tracks)
        for ph in "ABC":
            cell_gnd_vias(bd, ph, tracks)
        can_bus(bd)
        supply_5v(bd)
        battery_input(bd)
        planes(bd)
        heatsink_outline(bd)
        bd.fill()
    for o in report_overlaps(bd):
        print("overlap: " + o)
    if a.export:
        export_geometry(bd, a.export)
    if a.stage == "all":
        import_routes(bd, a.routes)
        finish(bd)
    tb = bd.b.GetTitleBlock()       # shown on the PDF plots (tools/export_review.sh)
    tb.SetTitle("Single BLDC driver - DRV8323S + RP2350-Zero")
    tb.SetRevision("2.1")
    tb.SetDate("2026-12-28")
    tb.SetCompany("single-driver")
    tb.SetComment(0, "Plotted layers: ${LAYER}")
    tb.SetComment(1, "Generated by tools/build_board.py - edit the generator, not this file")
    pcbnew.SaveBoard(a.out, bd.b)
    print("saved %s" % a.out)


if __name__ == "__main__":
    main()
