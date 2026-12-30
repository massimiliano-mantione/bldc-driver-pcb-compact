#!/usr/bin/env python3
"""Grid maze router for the line-follower board (host Python: numpy, scipy,
PIL; the A* core is tools/astar.c, built on first use).

    python3 tools/router.py build/route_in.json build/route_out.json [net,net,...]

Input: the copper geometry tools/route_board.py --export writes from the
placed board (pads, holes, edge slots, rule-area fences).  Every net whose
copper is in more than one connected piece gets routed: the smallest piece is
joined to the rest by an A* search over a 0.05 mm grid on the two copper
layers, through vias where allowed, until the net is one piece.  GND is not
routed (the pours on F.Cu and B.Cu join it).  Output: tracks and vias as
JSON, read back by route_board.py.

Rules (mirroring the project's net classes, Default 0.2 / PSU 0.25 /
Power 0.3 clearance, 0.25 / 1.5 / 3.0 track, 0.6 / 0.8 vias):
  a track keeps max(own class, foreign class) clearance to foreign copper
  and 0.55 to the board edge (vias 0.3); no via on a pad, 0.25 hole to
  hole.  Wide nets step down the width ladder (3.0 -> 2.0 -> 1.0 for Power,
  1.5 -> 1.0 -> 0.5 for PSU) when a piece cannot take the full width.
  The C3 antenna rule area is fenced off for every net.  The heat-shrink
  slots notched into the back edge count as board edge.
  The modules sit on through-hole pins: routing under them is allowed.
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
NL = 2                       # F.Cu, B.Cu
INF = np.float32(np.inf)
EDGE_CLR = 0.3               # vias to the board edge
TRACK_EDGE = 0.55            # tracks to the board edge
ROUNDS = 8
VIA_COST = 100.0             # in grid steps (5 mm of track)
HOLE_CLR = 0.25

# net class -> (clearance, width ladder, via diameter, via drill)
CLASSES = {"Default": (0.20, (0.25,), 0.6, 0.3),
           "PSU": (0.25, (1.5, 1.0, 0.5), 0.8, 0.4),
           "Power": (0.30, (3.0, 2.0, 1.0), 0.8, 0.4)}
# KiCad takes the larger of the two net classes' clearances for a pair
CLR_ORDER = {"Default": 0, "PSU": 1, "Power": 2}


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
        self.cls = data["net_class"]
        self.label = np.zeros((NL, self.H, self.W), np.int32)
        self.pads = np.zeros((NL, self.H, self.W), bool)
        self.holes = []            # (x, y, drill, npth)
        for it in data["items"]:
            n = self.ensure(it["net"])
            m, box = self.poly_mask(it["poly"])
            self.paint(it["layer"], box, m, n)
            if it["kind"].startswith("pad"):
                y0, y1, x0, x1 = box
                self.pads[it["layer"], y0:y1, x0:x1] |= m
        for x, y, d, npth in data["holes"]:
            self.holes.append((x, y, d, npth))
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        self.xc = xx * G
        self.yc = yy * G
        self.edge = np.minimum(np.minimum(self.xc, data["W"] - self.xc), np.minimum(self.yc, data["H"] - self.yc))
        # heat-shrink slots notched into the back edge count as board edge
        slot = np.zeros((self.H, self.W), bool)
        for a0, a1, d in data.get("slots", []):
            slot |= (self.yc >= data["H"] - d) & (self.xc >= a0) & (self.xc <= a1)
        if slot.any():
            self.edge = np.minimum(self.edge, ndimage.distance_transform_edt(~slot) * G)
        self.hole_mask = np.zeros((self.H, self.W), bool)
        self.npth_mask = np.zeros((self.H, self.W), bool)
        for x, y, d, npth in self.holes:
            self.add_hole(x, y, d, npth)
        self.pad_dist = ndimage.distance_transform_edt(~self.pads.any(axis=0)) * G
        self.tracks, self.vias = [], []
        self.fences = data.get("fences", [])
        self.fence_masks = []
        for f in self.fences:
            m, (y0, y1, x0, x1) = self.poly_mask([f["poly"]])
            full = np.zeros((self.H, self.W), bool)
            full[y0:y1, x0:x1] = m
            self.fence_masks.append(full)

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
        return self.label == self.nid[net]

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
                # the hole may be a gap in a filled zone: look around it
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
        # pieces without any real copper of the net are dropped
        real = np.unique(comp[(self.label == n) & (comp > 0)])
        comp[~np.isin(comp, real)] = 0
        return comp, own

    def fields(self, net, w):
        """Cost array (NL, H, W) and via mask for routing `net` at width w."""
        clr, ladder, vd, vdr = CLASSES[self.cls[net]]
        my_rank = CLR_ORDER[self.cls[net]]
        n = self.nid[net]
        hw = w / 2
        cost = np.full((NL, self.H, self.W), INF, np.float32)
        grp_ids = [[], [], []]
        for m, c in self.cls.items():
            grp_ids[CLR_ORDER[c]].append(self.nid[m])
        # required clearance to each class group: the larger of the two
        req = [max(clr, CLASSES[c][0]) for c in ("Default", "PSU", "Power")]
        via_ok = np.ones((self.H, self.W), bool) if vd else np.zeros((self.H, self.W), bool)
        for l in range(NL):
            lab = self.label[l]
            foreign = (lab != 0) & (lab != n)
            d = []
            for g in range(3):
                gm = foreign & np.isin(lab, grp_ids[g])
                d.append(ndimage.distance_transform_edt(~gm) * G if gm.any() else np.full(lab.shape, 99.0))
            ok = np.ones(lab.shape, bool)
            for g in range(3):
                ok &= d[g] >= req[g] + hw + MARGIN
            ok &= self.edge >= TRACK_EDGE + hw
            cost[l] = np.where(ok, np.float32(1.0), INF).astype(np.float32)
            if vd:
                rv = vd / 2
                for g in range(3):
                    via_ok &= d[g] >= req[g] + rv + MARGIN
        if vd:
            rv = vd / 2
            hole_d = ndimage.distance_transform_edt(~self.hole_mask) * G
            via_ok &= hole_d >= vdr / 2 + HOLE_CLR + MARGIN
            via_ok &= self.pad_dist >= rv + 0.02
            via_ok &= self.edge >= EDGE_CLR + rv
        npth_d = ndimage.distance_transform_edt(~self.npth_mask) * G
        cost[:, npth_d < HOLE_CLR + hw + MARGIN] = INF
        # rule areas: keep the track width, not just the cell centre, outside
        for f, m in zip(self.fences, self.fence_masks):
            if net not in f["nets"]:
                continue
            d = ndimage.distance_transform_edt(~m) * G
            for l in f["layers"]:
                cost[l][d < hw + 0.1] = INF
            if vd:
                via_ok &= d >= vd / 2 + 0.1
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
        self.vias.append([net, float(x), float(y), float(d), float(drill)])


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
    clr, ladder, vd, vdr = CLASSES[grid.cls[net]]
    ok_all = True
    bad = set()                    # pieces that could not be joined (by a cell in them)
    cache = {}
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
        # widest width both pieces can take; if A* finds no path at it, step
        # down the ladder (the corridor to a piece can be too tight for the
        # full width even where its pads have legal cells)
        w0 = 0
        for wi, w in enumerate(ladder):
            if w not in cache:
                cache[w] = grid.fields(net, w)
            lg = np.isfinite(cache[w][0])
            if (src & lg).any() and (tgt & lg).any():
                w0 = wi
                break
        joined, t0 = False, time.time()
        for wi in range(w0, len(ladder)):
            w_p = ladder[wi]
            if w_p not in cache:
                cache[w_p] = grid.fields(net, w_p)
            cost, via_ok = cache[w_p]
            legal = np.isfinite(cost)
            via_ok_u8 = np.ascontiguousarray(via_ok.astype(np.uint8))
            start = np.zeros_like(src)
            target = np.zeros_like(tgt)
            for l in range(NL):
                if src[l].any():
                    e = erode(src[l])
                    start[l] = e & legal[l] if (e & legal[l]).any() else e
                if tgt[l].any():
                    e = erode(tgt[l])
                    target[l] = e & legal[l] if (e & legal[l]).any() else e
            if not start.any():
                start = src.copy()
            ys, xs = np.nonzero(target.any(axis=0))
            if len(ys) == 0:
                log("  %s: no reachable target" % net)
                return False
            maxlen = 200000
            buf = np.zeros(maxlen, np.int32)
            n = lib.astar(NL, grid.H, grid.W, np.ascontiguousarray(cost), via_ok_u8, VIA_COST,
                          np.ascontiguousarray(start.astype(np.uint8)), np.ascontiguousarray(target.astype(np.uint8)),
                          int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()), 1.0, buf, maxlen, max_expand)
            if n < 0:
                continue                # try the next narrower width
            runs, vias = path_geometry(grid, buf[:n], src, cost)
            for layer, pts in runs:
                grid.add_track(net, layer, pts, w_p)
            for x, y in vias:
                grid.add_via(net, x, y, vd, vdr)
            log("  %s: piece %d joined at %.2f mm: %d segments, %d vias (%.1fs)"
                % (net, it + 1, w_p, sum(len(p) - 1 for _, p in runs), len(vias), time.time() - t0))
            joined = True
            break
        if not joined:
            l, y, x = [int(v[0]) for v in np.nonzero(src)]
            ls, ys, xs = np.nonzero(src)
            log("  %s: FAILED piece at x %.2f-%.2f y %.2f-%.2f layers %s (%.1fs)"
                % (net, xs.min() * G, xs.max() * G, ys.min() * G, ys.max() * G, sorted(set(ls.tolist())),
                   time.time() - t0))
            bad.add((l, y, x))
            fail_boxes.append((xs.min() * G, ys.min() * G, xs.max() * G, ys.max() * G))
            ok_all = False
    return False


def final_grid(data, routed):
    grid = Grid(data)
    for net, (tr, vi) in routed.items():
        for t in tr:
            grid.add_track(*t)
        for v in vi:
            grid.add_via(v[0], v[1], v[2], v[3], v[4])
    return grid


def stitch(data, routed, pitch=2.0, min_gap=1.6):
    """GND stitching vias for the F.Cu / B.Cu GND pours: on a grid, where a
    GND via is legal, the layers are free copper around it."""
    grid = final_grid(data, routed)
    w, clr, vd, vdr, _ = 0.3, 0.3, 0.6, 0.3, None
    _, via_ok = grid.fields("GND", w)
    free = np.ones((grid.H, grid.W), bool)
    for l in (0, 1):
        free &= ndimage.distance_transform_edt(grid.label[l] == 0) * G >= vd / 2 + 0.45
    hole_d = ndimage.distance_transform_edt(~grid.hole_mask) * G
    ok = via_ok & free & (hole_d >= min_gap - 0.3)
    for m in grid.fence_masks:
        ok &= ~m
    out = []
    for y in np.arange(1.0, data["H"] - 0.9, pitch):
        for x in np.arange(1.0, data["W"] - 0.9, pitch):
            i, j = int(round(y / G)), int(round(x / G))
            if ok[i, j] and all(math.hypot(x - v[1], y - v[2]) >= min_gap for v in out):
                out.append(["GND", float(x), float(y), vd, vdr])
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
        if net.startswith("unconnected-") or net == "GND":
            continue
        comp, _ = grid.components(net)
        k = len(np.unique(comp[comp > 0]))
        if k > 1:
            ys, xs = np.nonzero(comp.any(axis=0))
            span = (xs.max() - xs.min() + ys.max() - ys.min()) * G
            first = {"Power": 0, "PSU": 1, "Default": 2}[data["net_class"][net]]
            todo.append((first, -span, net, k))
    todo.sort()
    order = [n for _, _, n, _ in todo if not only or n in only]
    print("to route: " + ", ".join("%s(%d)" % (n, k) for _, _, n, k in todo))
    routed = {}                                   # net -> (tracks, vias)
    queue = list(order)
    for rnd in range(ROUNDS):
        grid = Grid(data)
        for net, (tr, vi) in routed.items():
            for t in tr:
                grid.add_track(*t)
            for v in vi:
                grid.add_via(v[0], v[1], v[2], v[3], v[4])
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
                    if other in failed or other == "GND":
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
    json.dump({"tracks": tracks, "vias": vias, "failed": failed}, open(dst, "w"))
    print("done in %.0fs; failed: %s" % (time.time() - t0, ", ".join(failed) or "none"))


if __name__ == "__main__":
    main()