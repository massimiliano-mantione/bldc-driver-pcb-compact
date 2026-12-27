#!/usr/bin/env python3
"""Check the STEP models against the footprints and against the socket STL.
Needs the same Python packages as gen_models.py."""
import re
import sys
from pathlib import Path

import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.Bnd import Bnd_Box
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.gp import gp_Pnt
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Compound

sys.path.insert(0, str(Path(__file__).parent))
from boards import BOARDS, SOCKET_H  # noqa: E402
from gen_models import DST, ROOT, SRC, socket_parts  # noqa: E402

bad = 0


def report(ok, msg):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", msg)


def sub(s, kind):
    ex = TopExp_Explorer(s, kind)
    while ex.More():
        yield ex.Current()
        ex.Next()


def bbox(s):
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(s, b, False, False)
    return b.Get()


def socket_vs_stl():
    raw = (SRC / "SIP-SOCKET-1.stl").read_bytes()
    k = int.from_bytes(raw[80:84], "little")
    v = np.frombuffer(raw[84:], np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]), count=k)["v"].reshape(-1, 3)
    v = np.unique(v.round(4), axis=0)
    c, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(c)
    for _, s, _ in socket_parts():
        b.Add(c, s)
        report(BRepCheck_Analyzer(s).IsValid(), "socket solid valid")
    faces = TopoDS_Compound()
    b.MakeCompound(faces)
    for f in sub(c, TopAbs_FACE):
        b.Add(faces, f)
    d = [BRepExtrema_DistShapeShape(BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex(), faces).Value() for p in v]
    report(max(d) < .02, "socket: %d STL vertices, max distance to the model %.4f mm" % (len(d), max(d)))


def check(name):
    pads = [(p[0], float(p[1]), float(p[2])) for p in
            re.findall(r'\(pad "(\w+)" thru_hole \w+ \(at (\S+) (\S+)\)', (ROOT / "lib/parts_library.pretty" / (name + ".kicad_mod")).read_text())]
    r = STEPControl_Reader()
    r.ReadFile(str(DST / (name + "_Socket.step")))
    r.TransferRoots()
    solids = list(sub(r.OneShape(), TopAbs_SOLID))
    broken = sum(not BRepCheck_Analyzer(x).IsValid() for x in solids)
    vendor = "source" in BOARDS[name]
    report(vendor or not broken, "%s: %d solids, %d invalid%s" % (name, len(solids), broken, " (vendor model, not a failure)" if vendor and broken else ""))
    tails, holes, rest = [], [], []
    for s in solids:
        b = bbox(s)
        w, h = b[3] - b[0], b[4] - b[1]
        c = ((b[0] + b[3]) / 2, -(b[1] + b[4]) / 2)
        if abs(b[2] + 2.75) < .01 and abs(b[5] - SOCKET_H) < .01:
            tails.append(c)
        elif not (b[5] <= SOCKET_H + .001 and b[2] > 1.6 and w < 2.6 and h < 2.6 and any(abs(c[0] - x) + abs(c[1] - y) < .01 for _, x, y in pads)):
            rest.append((s, b))
        for f in sub(s, TopAbs_FACE):
            a = BRepAdaptor_Surface(TopoDS.Face_s(f))
            if a.GetType() == GeomAbs_Cylinder and abs(a.Cylinder().Axis().Direction().Z()) > .999 and .4 < a.Cylinder().Radius() < .75:
                g = bbox(f)
                if abs(g[2] - SOCKET_H) < .05 and g[5] > SOCKET_H + .7:      # goes through the PCB
                    q = a.Cylinder().Axis().Location()
                    holes.append((q.X(), -q.Y()))
    near = lambda pts, x, y: min((np.hypot(a - x, b - y) for a, b in pts), default=99)
    report(len(tails) == len(pads) and max(near(tails, x, y) for _, x, y in pads) < .01, "  one socket on each of %d pads" % len(pads))
    e = max(near(holes, x, y) for _, x, y in pads)
    report(e < .03, "  board holes over pads, worst offset %.3f mm" % e)
    pcb = max(rest, key=lambda t: (t[1][3] - t[1][0]) * (t[1][4] - t[1][1]))[1]
    report(abs(pcb[2] - SOCKET_H) < .01, "  PCB underside at %.3f mm; %.2f x %.2f mm; top of parts %.2f mm" % (
        pcb[2], pcb[3] - pcb[0], pcb[4] - pcb[1], max(b[5] for _, b in rest)))
    low = [b for _, b in rest if b[2] < SOCKET_H - .05]
    hit = [b for b in low for _, x, y in pads if b[0] < x + 1.26 and b[3] > x - 1.26 and b[1] < -y + 1.26 and b[4] > -y - 1.26]
    report(not hit, "  underside parts clear of the sockets; lowest point %.2f mm above the host PCB" % min([SOCKET_H] + [b[2] for b in low]))


if __name__ == "__main__":
    names = sys.argv[1:] or ["socket", *BOARDS]
    for a in names:
        socket_vs_stl() if a == "socket" else check(a)
    sys.exit(bad > 0)
