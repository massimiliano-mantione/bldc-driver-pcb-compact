#!/usr/bin/env python3
"""Layout checks beyond DRC, for the single-driver board.

    tools/kicad-cli-bwrap.sh --python tools/check_board.py [board]

1. Gate drive: per gate net, track length, layers, vias, narrowest track.
2. Kelvin sense lines (SPx / SNx): closest approach to switching copper
   (SHx and GHx tracks, vias and zones) on the same layer and on the
   adjacent layer (In2 <-> B.Cu; F.Cu and In2 are shielded by the In1
   plane), and the length run parallel within 1 mm.
3. Logic tracks over the In1 GND plane: every 0.05 mm of every logic track
   is tested against the plane's fill; reports the longest stretch over a
   void (a via clearance hole is < 1 mm; a split would be longer).
4. Exposed pad: thermal via count and drill; AGND / PGND joined at the EP.
"""

import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout as L  # noqa: E402

LNAME = {pcbnew.F_Cu: "F", pcbnew.In1_Cu: "In1", pcbnew.In2_Cu: "In2", pcbnew.B_Cu: "B"}
ADJ = {pcbnew.F_Cu: [pcbnew.F_Cu], pcbnew.In2_Cu: [pcbnew.In2_Cu, pcbnew.B_Cu],
       pcbnew.B_Cu: [pcbnew.B_Cu, pcbnew.In2_Cu]}
GATE = ["/G%s%s" % (s, p) for p in "ABC" for s in "HL"] + ["Net-(Q%d-G)" % i for i in range(1, 7)]
POWERISH = ("GND", "VBAT", "+5V", "/5V_MCU", "+3V3")


def mm(v):
    return pcbnew.ToMM(v)


def seg_seg_dist(a, b, c, d):
    def pd(p, s0, s1):
        dx, dy = s1[0] - s0[0], s1[1] - s0[1]
        L2 = dx * dx + dy * dy
        t = 0 if L2 == 0 else max(0, min(1, ((p[0] - s0[0]) * dx + (p[1] - s0[1]) * dy) / L2))
        return math.hypot(p[0] - s0[0] - t * dx, p[1] - s0[1] - t * dy)
    return min(pd(a, c, d), pd(b, c, d), pd(c, a, b), pd(d, a, b))


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else L.BOARD
    b = pcbnew.LoadBoard(path)
    tracks = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"]
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    P = lambda v: (mm(v.x) - 100, mm(v.y) - 100)  # noqa: E731

    print("1. Gate drive (A, C: top layer only; B: GLB on top, GHB on B.Cu by design)")
    for net in GATE:
        ts = [t for t in tracks if t.GetNetname() == net]
        if not ts:
            continue
        ln = sum(mm(t.GetLength()) for t in ts)
        lay = sorted({LNAME[t.GetLayer()] for t in ts})
        nv = sum(1 for v in vias if v.GetNetname() == net)
        wmin = min(mm(t.GetWidth()) for t in ts)
        print("   %-12s %5.1f mm  layers %-8s vias %d  narrowest %.2f mm" % (net, ln, ",".join(lay), nv, wmin))

    print("2. Kelvin lines vs switching copper (SHx, GHx), same / adjacent layer")
    sw_nets = {"/SH%s" % p for p in "ABC"} | {"/GH%s" % p for p in "ABC"}
    sw_segs = [(t.GetLayer(), P(t.GetStart()), P(t.GetEnd()), mm(t.GetWidth()) / 2, t.GetNetname())
               for t in tracks if t.GetNetname() in sw_nets]
    sw_segs += [(lay, P(v.GetPosition()), P(v.GetPosition()), mm(v.GetWidth(lay)) / 2, v.GetNetname())
                for v in vias if v.GetNetname() in sw_nets for lay in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)]
    for ph in "ABC":
        for k in ("SP", "SN"):
            net = "/%s%s" % (k, ph)
            ts = [t for t in tracks if t.GetNetname() == net]
            best, par = (99, None), 0.0
            for t in ts:
                a, c = P(t.GetStart()), P(t.GetEnd())
                seglen = math.hypot(c[0] - a[0], c[1] - a[1])
                n = max(1, int(seglen / 0.1))
                for lay, s0, s1, r, swn in sw_segs:
                    if lay not in ADJ.get(t.GetLayer(), []):
                        continue
                    d = seg_seg_dist(a, c, s0, s1) - r - mm(t.GetWidth()) / 2
                    if d < best[0]:
                        best = (d, "%s on %s" % (swn, LNAME[lay]))
                # parallel length within 1 mm (edge to edge) of any switching copper
                for i in range(n):
                    p = (a[0] + (c[0] - a[0]) * (i + 0.5) / n, a[1] + (c[1] - a[1]) * (i + 0.5) / n)
                    for lay, s0, s1, r, swn in sw_segs:
                        if lay in ADJ.get(t.GetLayer(), []) and \
                                seg_seg_dist(p, p, s0, s1) - r - mm(t.GetWidth()) / 2 < 1.0:
                            par += seglen / n
                            break
            print("   %-5s closest %.2f mm (%s); run within 1 mm: %.1f mm" % (net, best[0], best[1], par))

    print("3. Logic tracks over the In1 GND plane")
    plane = [z for z in b.Zones() if z.GetLayer() == pcbnew.In1_Cu and z.GetNetname() == "GND"][0]
    fill = plane.GetFilledPolysList(pcbnew.In1_Cu)
    total = over = 0.0
    worst = (0.0, "")
    for t in tracks:
        net = t.GetNetname()
        if net in POWERISH or net in GATE or net.startswith("/S") and net[1:3] in ("SP", "SN", "SH"):
            continue
        if net[:3] in ("/SP", "/SN", "/SH") or t.GetLayer() == pcbnew.In1_Cu:
            continue
        a, c = t.GetStart(), t.GetEnd()
        ln = mm(t.GetLength())
        n = max(1, int(ln / 0.05))
        run = 0.0
        for i in range(n + 1):
            p = pcbnew.VECTOR2I(int(a.x + (c.x - a.x) * i / n), int(a.y + (c.y - a.y) * i / n))
            if fill.Contains(p):
                run = 0.0
            else:
                run += ln / n
                over += ln / n
                if run > worst[0]:
                    worst = (run, "%s on %s near (%.2f, %.2f)" % (net, LNAME[t.GetLayer()], *P(p)))
        total += ln
    print("   logic track length %.0f mm; over plane voids %.1f mm; longest void stretch %.2f mm (%s)"
          % (total, over, worst[0], worst[1]))

    print("4. Exposed pad")
    u2 = [f for f in b.GetFootprints() if f.GetReference() == "U2"][0]
    ep = [p for p in u2.Pads() if p.GetNumber() == "41"]
    drills = sorted({round(mm(p.GetDrillSizeX()), 2) for p in ep if p.HasHole()})
    print("   EP pads/vias: %d plated holes, drill %s mm, net %s"
          % (sum(1 for p in ep if p.HasHole()), drills, ep[0].GetNetname()))
    for n in (32, 40, 31):
        pad = [p for p in u2.Pads() if p.GetNumber() == str(n)][0]
        print("   pin %d (%s) net %s" % (n, pad.GetPinFunction(), pad.GetNetname()))


if __name__ == "__main__":
    main()
