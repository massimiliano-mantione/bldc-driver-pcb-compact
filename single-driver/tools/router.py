#!/usr/bin/env python3
"""Grid maze router for the single-driver board (host Python: numpy, scipy,
PIL; the A* core is tools/astar.c, built on first use).

    python3 tools/router.py build/route_in.json build/route_out.json

Input: the copper geometry tools/build_board.py --export writes after the
power stage (pads, tracks, vias, filled zones, plane outlines, holes).
Every net whose copper is in more than one connected piece gets routed:
the smallest piece is joined to the rest by an A* search over a 0.05 mm grid
on the layers the net may use, through vias where allowed, until the net is
one piece.  Output: tracks and vias as JSON, read back by build_board.py.

Rules (mirroring the project's net classes):
  clearance 0.2 to Power-class copper (VBAT, GND, SHx, SPx), else 0.15;
  0.55 to the board edge (vias 0.3); vias 0.45 / 0.25 (0.6 / 0.3 on VBAT and GND),
  no via on a pad, 0.25 hole to hole.
  The inner layer In1 is the GND plane: never routed on.  The In2 VBAT plane
  VBAT planes are refilled afterwards: other nets may drop vias through them,
  but not run in them (SPB / SNB excepted).  SOx and VBAT_SENSE don't run on
  B.Cu over the In2 one either.
  The RP2350-Zero sits on header pins: routing under it is allowed.
"""

import ctypes
import json
import math
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
G = 0.05                     # grid pitch, mm
MARGIN = 0.03                # rasterisation allowance
NL = 4                       # F, In1, In2, B
INF = np.float32(np.inf)
EDGE_CLR = 0.3               # vias to the board edge
TRACK_EDGE = 0.55            # tracks to the board edge: the In1 plane stops about 0.5 mm short of it
ROUNDS = 8
SH_KEEP = 1.0               # switch node <-> quiet net copper, edge to edge (same / adjacent layer)
VIA_COST = 100.0            # in grid steps (5 mm of track)
HOLE_CLR = 0.25

POWER = ("VBAT", "GND", "/SHA", "/SHB", "/SHC", "/SPA", "/SPB", "/SPC")
QUIET = ("/SOA", "/SOB", "/SOC", "/SPB", "/SNB", "/VBAT_SENSE")
SH = ("/SHA", "/SHB", "/SHC", "/GHA", "/GHB", "/GHC")   # nets that swing with the switch nodes


def net_rules(net):
    """(width, clearance, via diameter, via drill, layer cost multipliers or None)."""
    logic = [4.0, None, 1.3, 1.0]
    if net in ("/GHB", "/SHB"):
        return 0.3, 0.2 if net == "/SHB" else 0.15, None, None, [None, None, None, 1.0]
    if net in ("/SPB", "/SNB"):
        return 0.2, 0.2 if net == "/SPB" else 0.13, None, None, [None, None, 1.0, None]
    if net == "GND":
        return 0.3, 0.2, 0.6, 0.3, [1.0, None, None, 1.0]
    if net == "VBAT":
        return 0.5, 0.2, 0.6, 0.3, [1.0, None, 1.0, 1.0]
    if net in ("+5V", "/5V_MCU"):
        return 0.5, 0.15, 0.6, 0.3, [2.0, None, 1.3, 1.0]
    if net == "+3V3":
        return 0.3, 0.15, 0.45, 0.25, [2.0, None, 1.3, 1.0]
    if net in ("/CANH", "/CANL"):
        return 0.2, 0.15, 0.45, 0.25, logic
    return 0.15, 0.15, 0.45, 0.25, logic


def order_key(net, span):
    first = {"/SPB": 0, "/SNB": 0.1, "/SHB": 0.5, "/GHB": 0.6, "/5V_MCU": 1, "+5V": 1, "+3V3": 2,
             "/INHA": 2.1, "/INHB": 2.1, "/INHC": 2.1, "/SOA": 2.3, "/SOB": 2.3, "/SOC": 2.3,
             "/SPI_SCK": 2.5, "/SPI_MISO": 2.6, "/SPI_MOSI": 2.7,
             "VBAT": 8, "GND": 9}
    return (first.get(net, 5), span)


# ---------------------------------------------------------------------------

def load_core():
    so = os.path.join(HERE, "..", "build", "astar.so")
    src = os.path.join(HERE, "astar.c")
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.check_call(["gcc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"])
    lib = ctypes.CDLL(so)
    P = np.ctypeslib.ndpointer
    lib.astar.restype = ctypes.c_int
    lib.astar.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int,
                          P(np.float32, flags="C"), P(np.uint8, flags="C"), ctypes.c_float,
                          P(np.uint8, flags="C"), P(np.uint8, flags="C"),
                          ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_float,
                          P(np.int32, flags="C"), ctypes.c_int, ctypes.c_int64]
    return lib


class Grid:
    def __init__(self, data):
        self.W = int(round(data["W"] / G)) + 1
        self.H = int(round(data["H"] / G)) + 1
        self.nets = ["<free>"] + list(data["nets"])
        self.nid = {n: i for i, n in enumerate(self.nets)}
        self.label = np.zeros((NL, self.H, self.W), np.int32)
        self.pads = np.zeros((NL, self.H, self.W), bool)
        self.holes = []            # (x, y, drill, npth)
        self.planes = {}           # net -> [(layer, mask), ...]
        for it in data["items"]:
            n = self.ensure(it["net"])
            m, box = self.poly_mask(it["poly"])
            self.paint(it["layer"], box, m, n)
            if it["kind"].startswith("pad"):
                y0, y1, x0, x1 = box
                self.pads[it["layer"], y0:y1, x0:x1] |= m
        for x, y, d, npth in data["holes"]:
            self.holes.append((x, y, d, npth))
        for p in data["planes"]:
            m, (y0, y1, x0, x1) = self.poly_mask([p["outline"]])
            full = np.zeros((self.H, self.W), bool)
            full[y0:y1, x0:x1] = m
            self.planes.setdefault(p["net"], []).append((p["layer"], full))
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        self.xc = xx * G
        self.yc = yy * G
        self.edge = np.minimum(np.minimum(self.xc, data["W"] - self.xc), np.minimum(self.yc, data["H"] - self.yc))
        # heat-shrink slots notched into the edges count as board edge
        slot = np.zeros((self.H, self.W), bool)
        for side, y0, y1, d in data.get("slots", []):
            xs = (self.xc <= d) if side == "L" else (self.xc >= data["W"] - d)
            slot |= xs & (self.yc >= y0) & (self.yc <= y1)
        if slot.any():
            self.edge = np.minimum(self.edge, ndimage.distance_transform_edt(~slot) * G)
        self.hole_mask = np.zeros((self.H, self.W), bool)
        self.npth_mask = np.zeros((self.H, self.W), bool)
        for x, y, d, npth in self.holes:
            self.add_hole(x, y, d, npth)
        self.pad_dist = ndimage.distance_transform_edt(~self.pads.any(axis=0)) * G
        self.tracks, self.vias = [], []
        self.hints = data.get("hints", {})
        self.fences = data.get("fences", [])

    def ensure(self, net):
        if net not in self.nid:
            self.nid[net] = len(self.nets)
            self.nets.append(net)
        return self.nid[net]

    def poly_mask(self, rings):
        """Rasterise one polygon with holes; returns (mask, (y0, y1, x0, x1))."""
        pts = np.array(rings[0])
        x0 = max(int(math.floor(pts[:, 0].min() / G)) - 1, 0)
        y0 = max(int(math.floor(pts[:, 1].min() / G)) - 1, 0)
        x1 = min(int(math.ceil(pts[:, 0].max() / G)) + 2, self.W)
        y1 = min(int(math.ceil(pts[:, 1].max() / G)) + 2, self.H)
        if x1 <= x0 or y1 <= y0:
            return np.zeros((0, 0), bool), (0, 0, 0, 0)
        im = Image.new("L", (x1 - x0, y1 - y0), 0)
        d = ImageDraw.Draw(im)
        for k, ring in enumerate(rings):
            if len(ring) < 3:
                continue
            # PIL pixel i spans [i, i + 1): cell j (centre j * G) is pixel j
            d.polygon([(x / G + 0.5 - x0, y / G + 0.5 - y0) for x, y in ring], fill=0 if k else 255,
                      outline=255 if k == 0 else None)
        return np.array(im) > 0, (y0, y1, x0, x1)

    def paint(self, layer, box, m, n):
        y0, y1, x0, x1 = box
        if m.size == 0:
            return
        sub = self.label[layer, y0:y1, x0:x1]
        clash = m & (sub != 0) & (sub != n)
        if clash.any():
            # overlapping copper of two nets: keep the first (a DRC issue anyway)
            m = m & ~clash
        sub[m] = n

    def disc(self, x, y, r):
        x0, x1 = max(int((x - r) / G) - 1, 0), min(int((x + r) / G) + 2, self.W)
        y0, y1 = max(int((y - r) / G) - 1, 0), min(int((y + r) / G) + 2, self.H)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        m = (xx * G - x) ** 2 + (yy * G - y) ** 2 <= r * r
        return m, (y0, y1, x0, x1)

    def add_hole(self, x, y, d, npth):
        m, (y0, y1, x0, x1) = self.disc(x, y, d / 2)
        self.hole_mask[y0:y1, x0:x1] |= m
        if npth:
            self.npth_mask[y0:y1, x0:x1] |= m

    def seg_mask(self, a, b, w):
        x0 = max(int((min(a[0], b[0]) - w) / G) - 1, 0)
        x1 = min(int((max(a[0], b[0]) + w) / G) + 2, self.W)
        y0 = max(int((min(a[1], b[1]) - w) / G) - 1, 0)
        y1 = min(int((max(a[1], b[1]) + w) / G) + 2, self.H)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        px, py = xx * G, yy * G
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = np.zeros_like(px) if L2 == 0 else np.clip(((px - a[0]) * dx + (py - a[1]) * dy) / L2, 0, 1)
        dist = np.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))
        return dist <= w / 2, (y0, y1, x0, x1)

    # -- per-net fields ------------------------------------------------------

    def own_mask(self, net):
        n = self.nid[net]
        own = self.label == n
        for l, m in self.planes.get(net, []):
            own[l] |= m & (self.label[l] == 0)
        return own

    def components(self, net):
        own = self.own_mask(net)
        n = self.nid[net]
        lab = np.zeros(own.shape, np.int32)
        base = 0
        for l in range(NL):
            lab_l, k = ndimage.label(own[l], structure=np.ones((3, 3)))
            lab[l] = np.where(lab_l > 0, lab_l + base, 0)
            base += k
        parent = list(range(base + 1))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        for x, y, d, npth in self.holes:
            if npth:
                continue
            px, py = int(round(x / G)), int(round(y / G))
            ids = []
            for l in range(NL):
                # the hole itself may be a gap in a filled zone: look around it
                r = int(d / 2 / G) + 2
                win = lab[l, max(py - r, 0):py + r + 1, max(px - r, 0):px + r + 1]
                hit = win[(win > 0) & (self.label[l, max(py - r, 0):py + r + 1, max(px - r, 0):px + r + 1] == n)]
                if hit.size:
                    ids.append(int(np.bincount(hit).argmax()))
            for i in ids[1:]:
                parent[find(i)] = find(ids[0])
        roots = np.array([find(i) for i in range(base + 1)], np.int32)
        comp = roots[lab]
        comp[lab == 0] = 0
        # plane pieces without any real copper of the net are dropped (the
        # zone fill removes such islands)
        real = np.unique(comp[(self.label == n) & (comp > 0)])
        comp[~np.isin(comp, real)] = 0
        return comp, own

    def fields(self, net, w, clr, vd, vdr):
        """Cost array (NL, H, W) and via mask for routing `net`."""
        rules = net_rules(net)
        mult = rules[4]
        n = self.nid[net]
        hw = w / 2
        cost = np.full((NL, self.H, self.W), INF, np.float32)
        power_ids = [self.nid[p] for p in POWER if p in self.nid and p != net]
        via_ok = np.ones((self.H, self.W), bool) if vd else np.zeros((self.H, self.W), bool)
        sh_ids = [self.nid[s] for s in SH if s in self.nid]
        quiet_ids = [self.nid[s] for s in QUIET if s in self.nid]
        # quiet nets keep off the switch nodes and the switch nodes keep off
        # the quiet nets
        avoid_ids = sh_ids if net in QUIET else (quiet_ids if net in SH else [])
        sh_d = []
        for l in range(NL):
            lab = self.label[l]
            foreign = (lab != 0) & (lab != n)
            hi = foreign & np.isin(lab, power_ids)
            lo = foreign & ~hi
            d_hi = ndimage.distance_transform_edt(~hi) * G if hi.any() else np.full(lab.shape, 99.0)
            d_lo = ndimage.distance_transform_edt(~lo) * G if lo.any() else np.full(lab.shape, 99.0)
            ok = (d_hi >= 0.2 + hw + MARGIN) & (d_lo >= clr + hw + MARGIN) & (self.edge >= TRACK_EDGE + hw)
            av = np.isin(lab, avoid_ids)
            sh_d.append(ndimage.distance_transform_edt(~av) * G if av.any() else np.full(lab.shape, 99.0))
            if vd:
                rv = vd / 2
                via_ok &= (d_hi >= 0.2 + rv + MARGIN) & (d_lo >= clr + rv + MARGIN)
            if mult[l] is not None:
                c = np.where(ok, np.float32(mult[l]), INF).astype(np.float32)
                cost[l] = c
        if vd:
            rv = vd / 2
            hole_d = ndimage.distance_transform_edt(~self.hole_mask) * G
            via_ok &= hole_d >= vdr / 2 + HOLE_CLR + MARGIN
            via_ok &= self.pad_dist >= rv + 0.02
            via_ok &= self.edge >= EDGE_CLR + rv
        for f in self.fences:
            if net in f["nets"]:
                m, (y0, y1, x0, x1) = self.poly_mask([f["poly"]])
                cost[f["layer"], y0:y1, x0:x1][m] = INF
        npth_d = ndimage.distance_transform_edt(~self.npth_mask) * G
        cost[:, npth_d < HOLE_CLR + hw + MARGIN] = INF
        # the VBAT planes stay whole: closed to other nets, except for SPB / SNB,
        # which start inside the In2 one.  B.Cu over In2 VBAT (no GND reference
        # there) costs extra, and is closed to the analog nets.
        if net != "VBAT":
            kelvin = net in ("/SPB", "/SNB")
            shut = net in QUIET and not kelvin
            for l, m in self.planes.get("VBAT", []):
                if l == 3:
                    cost[3][m] = INF
                else:
                    cost[l][m] *= 3 if kelvin else INF
                    cost[3][m] *= INF if shut else 4
        # quiet nets: keep off the switch nodes (same layer, and In2 <-> B)
        if avoid_ids:
            for l in range(NL):
                d = np.minimum(sh_d[l], sh_d[3] if l == 2 else (sh_d[2] if l == 3 else sh_d[l]))
                # hard keep-out close in, mild cost further out
                cost[l][d < SH_KEEP + hw] = INF
                cost[l] += np.where(d < 1.5, np.float32(1.0), np.float32(0.0))
        # pairs: SNB runs alongside SPB (In2), GHB alongside its return SHB
        # (B.Cu): cheap next to the partner, dear elsewhere
        for me, mate, l in (("/SNB", "/SPB", 2), ("/GHB", "/SHB", 3)):
            if net == me and mate in self.nid:
                d = ndimage.distance_transform_edt(self.label[l] != self.nid[mate]) * G
                cost[l] *= np.where(d <= 0.7, np.float32(1.0), np.float32(2.5))
        return cost, via_ok

    # -- adding copper -------------------------------------------------------

    def add_track(self, net, layer, pts, w):
        n = self.nid[net]
        for a, b in zip(pts, pts[1:]):
            m, box = self.seg_mask(a, b, w)
            self.paint(layer, box, m, n)
        self.tracks.append([net, int(layer), [[float(c) for c in p] for p in pts], float(w)])

    def add_via(self, net, x, y, d, drill):
        n = self.nid[net]
        m, box = self.disc(x, y, d / 2)
        for l in range(NL):
            self.paint(l, box, m, n)
        self.holes.append((x, y, drill, False))
        self.add_hole(x, y, drill, False)
        self.vias.append([net, float(x), float(y)])


def erode(m):
    e = ndimage.binary_erosion(m, structure=np.ones((3, 3)))
    return e if e.any() else m


def octo(a, b, variant):
    """Cells (after a, up to b) of the two-segment octilinear path a -> b
    (variant 0: diagonal first, 1: straight first) and its corner."""
    dy, dx = b[0] - a[0], b[1] - a[1]
    n_d = min(abs(dy), abs(dx))
    sy, sx = (dy > 0) - (dy < 0), (dx > 0) - (dx < 0)
    ddy, ddx = sy * n_d, sx * n_d                        # diagonal part
    rdy, rdx = dy - ddy, dx - ddx                        # straight part
    n_s = max(abs(rdy), abs(rdx))
    ry, rx = (rdy > 0) - (rdy < 0), (rdx > 0) - (rdx < 0)
    if variant == 0:
        steps = [(sy, sx)] * n_d + [(ry, rx)] * n_s
        corner = (a[0] + ddy, a[1] + ddx)
    else:
        steps = [(ry, rx)] * n_s + [(sy, sx)] * n_d
        corner = (a[0] + rdy, a[1] + rdx)
    st = np.array(steps, int).reshape(-1, 2)
    cells = np.cumsum(st, axis=0) + np.array(a)
    return cells, corner


def _walk_cost(cells, c):
    """A*-consistent cost of a cell walk (cells: (n, 2) array of y, x)."""
    if len(cells) < 2:
        return 0.0
    v = c[cells[:, 0], cells[:, 1]].astype(np.float64)
    step = np.where(np.abs(np.diff(cells, axis=0)).sum(axis=1) == 2, math.sqrt(2), 1.0)
    return float((step * 0.5 * (v[1:] + v[:-1])).sum())


def smooth(run, ok, c):
    """Greedy octilinear string pulling over cells [(y, x)]: a shortcut is
    taken where all its cells are legal (ok) and it costs no more (cost
    field c) than the stretch of path it replaces."""
    arr = np.array(run)
    v = c[arr[:, 0], arr[:, 1]].astype(np.float64)
    step = np.where(np.abs(np.diff(arr, axis=0)).sum(axis=1) == 2, math.sqrt(2), 1.0)
    pre = np.concatenate([[0.0], np.cumsum(step * 0.5 * (v[1:] + v[:-1]))])
    out = [run[0]]
    i, n = 0, len(run)
    while i < n - 1:
        done = False
        for j in range(n - 1, i, -1):
            for vv in (0, 1):
                cells, corner = octo(run[i], run[j], vv)
                if not ok[cells[:, 0], cells[:, 1]].all():
                    continue
                walk = np.vstack([np.array([run[i]]), cells])
                if _walk_cost(walk, c) > pre[j] - pre[i] + 0.5:
                    continue
                if corner != run[i] and corner != run[j]:
                    out.append(corner)
                out.append(run[j])
                i = j
                done = True
                break
            if done:
                break
    # drop collinear points
    pts = [out[0]]
    for k in range(1, len(out) - 1):
        a, b, c = pts[-1], out[k], out[k + 1]
        if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
            pts.append(b)
    pts.append(out[-1])
    return pts


def path_geometry(grid, path, src, cost):
    """States -> [(layer, [(x, y), ...])] runs and via points."""
    HW = grid.H * grid.W
    st = [(int(s // HW), int((s % HW) // grid.W), int((s % HW) % grid.W)) for s in path]
    # trim the start: stay in the source piece as long as possible
    i0 = 0
    while i0 + 1 < len(st) and src[st[i0 + 1]] and st[i0 + 1][0] == st[0][0]:
        i0 += 1
    st = st[i0:]
    runs, vias = [], []
    cur = [st[0]]
    for a, b in zip(st, st[1:]):
        if a[0] != b[0]:
            runs.append(cur)
            vias.append((a[2] * G, a[1] * G))
            cur = [b]
        else:
            cur.append(b)
    runs.append(cur)
    out = []
    for run in runs:
        if len(run) < 2:
            continue
        l = run[0][0]
        cells = [(y, x) for _, y, x in run]
        ok = np.isfinite(cost[l])
        ys, xs = zip(*cells)
        ok[list(ys), list(xs)] = True
        c = np.where(np.isfinite(cost[l]), cost[l], np.float32(1.0))
        pts = smooth(cells, ok, c)
        out.append((l, [(x * G, y * G) for y, x in pts]))
    return out, vias


def route_net(grid, lib, net, log, fail_boxes, max_expand=40_000_000, max_iter=40):
    w, clr, vd, vdr, mult = net_rules(net)
    cost, via_ok = grid.fields(net, w, clr, vd, vdr)
    via_ok_u8 = np.ascontiguousarray(via_ok.astype(np.uint8))
    hmin = min(m for m in mult if m is not None)
    neck = None
    bad = set()                    # pieces that could not be joined (by a cell in them)
    ok_all = True
    for it in range(max_iter):
        comp, own = grid.components(net)
        ids, counts = np.unique(comp[comp > 0], return_counts=True)
        if len(ids) <= 1:
            return ok_all
        cand = [(c, i) for i, c in zip(ids, counts)
                if not any(comp[p] == i for p in bad)]
        if not cand:
            return False
        src_id = min(cand)[1]
        src = comp == src_id
        tgt = (comp > 0) & ~src
        hint = grid.hints.get(net)
        if hint:
            # land at the given point only (e.g. a via, not a big pour)
            near = np.hypot(grid.xc - hint[0], grid.yc - hint[1]) <= 0.35
            if (tgt & near).any():
                tgt &= near
            elif (src & near).any():
                src, tgt = tgt, src & near
        legal = np.isfinite(cost)
        cost_p, via_p, w_p = cost, via_ok_u8, w
        if w > 0.2 and not ((src & legal).any() and (tgt & legal).any()):
            # a pad too small for the full width: this piece at 0.2 mm
            if neck is None:
                c2, v2 = grid.fields(net, 0.2, clr, vd, vdr)
                neck = (c2, np.ascontiguousarray(v2.astype(np.uint8)))
            cost_p, via_p, w_p = neck[0], neck[1], 0.2
            legal = np.isfinite(cost_p)
        start = np.zeros_like(src)
        target = np.zeros_like(tgt)
        for l in range(NL):
            if src[l].any():
                e = erode(src[l])
                start[l] = e & legal[l] if (e & legal[l]).any() else e
            if tgt[l].any():
                # on a layer the net is not routed on, only a via lands there
                e = erode(tgt[l])
                target[l] = e if mult[l] is None or not (e & legal[l]).any() else e & legal[l]
        if not start.any():
            start = src.copy()
        ys, xs = np.nonzero(target.any(axis=0))
        if len(ys) == 0:
            log("  %s: no reachable target" % net)
            return False
        maxlen = 200000
        buf = np.zeros(maxlen, np.int32)
        t0 = time.time()
        n = lib.astar(NL, grid.H, grid.W, np.ascontiguousarray(cost_p), via_p, VIA_COST,
                      np.ascontiguousarray(start.astype(np.uint8)), np.ascontiguousarray(target.astype(np.uint8)),
                      int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), hmin, buf, maxlen, max_expand)
        if n < 0:
            l, y, x = [int(v[0]) for v in np.nonzero(src)]
            ls, ys, xs = np.nonzero(src)
            log("  %s: FAILED piece at x %.2f-%.2f y %.2f-%.2f layers %s, legal start cells %d (%.1fs)"
                % (net, xs.min() * G, xs.max() * G, ys.min() * G, ys.max() * G, sorted(set(ls.tolist())),
                   int((start & legal).sum()), time.time() - t0))
            bad.add((l, y, x))
            fail_boxes.append((xs.min() * G, ys.min() * G, xs.max() * G, ys.max() * G))
            ok_all = False
            continue
        runs, vias = path_geometry(grid, buf[:n], src, cost_p)
        for layer, pts in runs:
            grid.add_track(net, layer, pts, w_p)
        for x, y in vias:
            grid.add_via(net, x, y, vd, vdr)
        log("  %s: piece %d joined: %d segments, %d vias (%.1fs)"
            % (net, it + 1, sum(len(p) - 1 for _, p in runs), len(vias), time.time() - t0))
    return False


def final_grid(data, routed):
    grid = Grid(data)
    for net, (tr, vi) in routed.items():
        for t in tr:
            grid.add_track(*t)
        for v in vi:
            w, clr, vd, vdr, _ = net_rules(v[0])
            grid.add_via(v[0], v[1], v[2], vd, vdr)
    return grid


def prune_vias(data, routed):
    """Escape vias (placed before routing) that the router left unused below
    the top layer: dropped, the routed top-layer track end inside the via
    joined to the via centre (where the escape stub ends)."""
    grid = final_grid(data, routed)
    drop, extra = [], []
    for net, x, y, d in data.get("vias", []):
        if net not in routed or net in ("GND", "VBAT"):
            continue
        n = grid.nid[net]
        r = d / 2
        m_in, box = grid.disc(x, y, r + 0.12)
        y0, y1, x0, x1 = box
        yy, xx = np.mgrid[y0:y1, x0:x1]
        ring = m_in & (np.hypot(xx * G - x, yy * G - y) > r + 0.03)
        used = any((grid.label[l, y0:y1, x0:x1][ring] == n).any() for l in (2, 3))
        if used:
            continue
        ends = [p for t in routed[net][0] if t[1] == 0 for p in (t[2][0], t[2][-1])
                if math.hypot(p[0] - x, p[1] - y) <= r]
        if not ends:
            continue
        drop.append([net, x, y])
        e = min(ends, key=lambda p: math.hypot(p[0] - x, p[1] - y))
        if math.hypot(e[0] - x, e[1] - y) > 1e-3:
            extra.append([net, 0, [list(e), [x, y]], net_rules(net)[0]])
    print("unused escape vias dropped: %d" % len(drop))
    return drop, extra


def stitch(data, routed, pitch=2.0, min_gap=1.6):
    """GND stitching vias for the F / In2 / B GND pours: on a grid, where a
    GND via is legal, the outer layers are free copper around it, away from
    the In2 VBAT plane and other vias."""
    grid = final_grid(data, routed)
    w, clr, vd, vdr, _ = net_rules("GND")
    _, via_ok = grid.fields("GND", w, clr, vd, vdr)
    free = np.ones((grid.H, grid.W), bool)
    for l in (0, 2, 3):
        free &= ndimage.distance_transform_edt(grid.label[l] == 0) * G >= vd / 2 + 0.45
    for _, m in grid.planes.get("VBAT", []):
        free &= ndimage.distance_transform_edt(~m) * G >= vd / 2 + 0.3
    hole_d = ndimage.distance_transform_edt(~grid.hole_mask) * G
    ok = via_ok & free & (hole_d >= min_gap - 0.3)
    out = []
    for y in np.arange(1.0, data["H"] - 0.9, pitch):
        for x in np.arange(1.0, data["W"] - 0.9, pitch):
            i, j = int(round(y / G)), int(round(x / G))
            if ok[i, j] and all(math.hypot(x - a, y - b) >= min_gap for _, a, b in out):
                out.append(["GND", float(x), float(y)])
    print("stitching vias: %d" % len(out))
    return out


def main():
    src, dst = sys.argv[1], sys.argv[2]
    only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
    data = json.load(open(src))
    lib = load_core()
    t0 = time.time()
    grid = Grid(data)
    print("grid %dx%d, %d nets (%.1fs)" % (grid.W, grid.H, len(grid.nets), time.time() - t0))
    todo = []
    for net in data["nets"]:
        if net.startswith("unconnected-"):
            continue
        comp, _ = grid.components(net)
        k = len(np.unique(comp[comp > 0]))
        if k > 1:
            ys, xs = np.nonzero(comp.any(axis=0))
            todo.append((order_key(net, (xs.max() - xs.min() + ys.max() - ys.min()) * G), net, k))
    todo.sort()
    order = [n for _, n, _ in todo if not only or n in only]
    print("to route: " + ", ".join("%s(%d)" % (n, k) for _, n, k in todo))
    routed = {}                                   # net -> (tracks, vias)
    queue = list(order)
    for rnd in range(ROUNDS):
        grid = Grid(data)
        for net, (tr, vi) in routed.items():
            for t in tr:
                grid.add_track(*t)
            for v in vi:
                w, clr, vd, vdr, _ = net_rules(v[0])
                grid.add_via(v[0], v[1], v[2], vd, vdr)
        failed, boxes = [], {}
        for net in queue:
            nt, nv = len(grid.tracks), len(grid.vias)
            fb = []
            ok = route_net(grid, lib, net, print, fb)
            routed[net] = (grid.tracks[nt:], grid.vias[nv:])
            if not ok:
                failed.append(net)
                boxes[net] = fb
        if not failed or rnd == ROUNDS - 1:
            break
        # rip up the nets routed near the stuck pieces (the small ones: a
        # whole-net box would rip up everything), route the failures first
        rip = set()
        for net, fbs in boxes.items():
            for x0, y0, x1, y1 in fbs:
                if x1 - x0 > 6 or y1 - y0 > 6:
                    continue
                x0, y0, x1, y1 = x0 - 1.5, y0 - 1.5, x1 + 1.5, y1 + 1.5
                for other, (tr, vi) in routed.items():
                    if other in failed or other in ("GND", "VBAT"):
                        continue
                    pts = [p for t in tr for p in t[2]] + [(v[1], v[2]) for v in vi]
                    segs = [(a, b) for t in tr for a, b in zip(t[2], t[2][1:])]
                    near = any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in pts) or any(
                        x0 <= a[0] + (b[0] - a[0]) * f <= x1 and y0 <= a[1] + (b[1] - a[1]) * f <= y1
                        for a, b in segs for f in (0.25, 0.5, 0.75))
                    if near:
                        rip.add(other)
        print("round %d: failed %s; ripping up %s" % (rnd + 1, ", ".join(failed), ", ".join(sorted(rip)) or "-"))
        if not rip:
            break
        for net in failed + sorted(rip):
            routed.pop(net, None)
        queue = failed + [n for n in order if n in rip]
    tracks = [t for tr, _ in routed.values() for t in tr]
    vias = [v for _, vi in routed.values() for v in vi]
    vias += stitch(data, routed)
    drop, extra = prune_vias(data, routed)
    tracks += extra
    json.dump({"tracks": tracks, "vias": vias, "failed": failed, "drop_vias": drop}, open(dst, "w"))
    print("done in %.0fs; failed: %s" % (time.time() - t0, ", ".join(failed) or "none"))


if __name__ == "__main__":
    main()
