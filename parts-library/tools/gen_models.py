#!/usr/bin/env python3
"""Generate the STEP models in lib/parts_library.3dshapes.

For each board:  <name>.step          board alone, PCB underside at z = 0
                 <name>_Socket.step   board on one SIP socket pin per pin hole,
                                      host PCB surface at z = 0
and SIP-Socket-1_P2.54mm.step, the socket pin on its own.

The Waveshare and SimpleFOC boards are the vendor STEP files from ../board-files,
moved to the footprint origin.  The others are modelled here from photos and
drawings.  A "stacked" board gets two socket pins per hole.

Needs OpenCASCADE's Python bindings:  pip install 'cadquery-ocp<7.9' numpy
"""
import math
import sys
from pathlib import Path

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Common
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
from OCP.GC import GC_MakeArcOfCircle
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_ListOfShape
from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_DocumentTool
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

sys.path.insert(0, str(Path(__file__).parent))
from boards import BOARDS, SOCKET_H  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent / "board-files"
DST = ROOT / "lib" / "parts_library.3dshapes"

GOLD, TIN, STEEL = (.86, .68, .28), (.80, .80, .78), (.78, .79, .81)
BLACK, DARK, WHITE = (.08, .08, .09), (.16, .16, .17), (.93, .93, .90)
PURPLE, BLUE = (.32, .10, .38), (.03, .22, .48)
CAPCOL, GREY = (.47, .33, .25), (.48, .48, .48)


# --- solids -----------------------------------------------------------------
def box(cx, cy, z0, w, h, t):
    return BRepPrimAPI_MakeBox(gp_Pnt(cx - w / 2, cy - h / 2, z0), w, h, t).Shape()


def cyl(cx, cy, r, z0, z1):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(cx, cy, z0), gp_Dir(0, 0, 1)), r, z1 - z0).Shape()


def cut(a, tools):
    A, T = TopTools_ListOfShape(), TopTools_ListOfShape()
    A.Append(a)
    for t in tools:
        T.Append(t)
    op = BRepAlgoAPI_Cut()
    op.SetArguments(A)
    op.SetTools(T)
    op.Build()
    assert op.IsDone()
    return op.Shape()


def fillet(s, r, axis):
    """Round the edges parallel to axis (0=x, 1=y, 2=z)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    f, ex, seen = BRepFilletAPI_MakeFillet(s), TopExp_Explorer(s, TopAbs_EDGE), []
    while ex.More():
        e = TopoDS.Edge_s(ex.Current())
        c = BRepAdaptor_Curve(e)
        a, b = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        d = [abs(b.X() - a.X()), abs(b.Y() - a.Y()), abs(b.Z() - a.Z())]
        if d[axis] > 1e-6 and sum(d) - d[axis] < 1e-6 and not any(e.IsSame(x) for x in seen):
            seen.append(e)
            f.Add(r, e)
        ex.Next()
    return f.Shape()


def revolve(profile, arc_first=None):
    """Closed (r, z) profile around Z.  arc_first: middle point of an arc for the first segment."""
    w, n = BRepBuilderAPI_MakeWire(), len(profile)
    pt = lambda p: gp_Pnt(p[0], 0, p[1])
    for i in range(n):
        a, b = profile[i], profile[(i + 1) % n]
        if i == 0 and arc_first:
            w.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(pt(a), pt(arc_first), pt(b)).Value()).Edge())
        else:
            w.Add(BRepBuilderAPI_MakeEdge(pt(a), pt(b)).Edge())
    return BRepPrimAPI_MakeRevol(BRepBuilderAPI_MakeFace(w.Wire()).Face(),
                                 gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))).Shape()


def prism(poly, z0, z1):
    m = BRepBuilderAPI_MakePolygon()
    for x, y in poly:
        m.Add(gp_Pnt(x, y, z0))
    m.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(m.Wire()).Face(), gp_Vec(0, 0, z1 - z0)).Shape()


def socket_parts():
    """Same geometry as board-files/SIP-SOCKET-1.stl, with true round faces."""
    k = .25 * math.sqrt(.5)
    sleeve = revolve([(0, -2.75), (.25, -2.5), (.25, 0), (.65, .4), (.65, 3.85), (.9, 3.85), (.9, 4.65),
                      (.8, 4.65), (.5, 4.35), (.5, .5), (0, 0)], arc_first=(k, -2.5 - k))
    clip = revolve([(.2, 2.31), (.3, 2.31), (.5, 3.85), (.5, 4.35), (.4, 4.35), (.4, 3.85)])
    q = [(1.27, .75), (1.12, .75), (.82, 1.27)]
    poly = q + [(-x, y) for x, y in reversed(q)] + [(-x, -y) for x, y in q] + [(x, -y) for x, y in reversed(q)]
    body = cut(prism(poly, 1.65, 4.65), [cyl(0, 0, .65, 1, 5), cyl(0, 0, .9, 3.85, 5)])
    return [("body", body, BLACK), ("sleeve", sleeve, GOLD), ("contact", clip, STEEL)]


# --- component helpers; vert=True puts the terminals along Y ----------------
class Board:
    """Parts in model coordinates (Y up), PCB underside at z = 0."""

    def __init__(self, d, thick, color, corner=0.0, hole_d=1.0, ring_d=1.7, cuts=()):
        x0, y0, x1, y1 = d["outline"]
        self.t, self.parts = thick, []
        pcb = box((x0 + x1) / 2, -(y0 + y1) / 2, 0, x1 - x0, y1 - y0, thick)
        if corner:
            pcb = fillet(pcb, corner, 2)
        self.outline = pcb
        self.cuts = [cyl(x, -y, hole_d / 2, -1, 9) for _, x, y in d["pads"]]
        self.cuts += [cyl(x, -y, dia / 2, -1, 9) for x, y, dia in d.get("holes", [])] + list(cuts)
        self.add("PCB", cut(pcb, self.cuts), color)
        for i, (_, x, y) in enumerate(d["pads"]):
            self.copper("pad%d" % (i + 1), lambda z0, z1, x=x, y=y: cyl(x, -y, ring_d / 2, z0, z1))
        for i, (x, y, dia) in enumerate(d.get("holes", [])):
            self.copper("hole%d" % (i + 1), lambda z0, z1, x=x, y=y, dia=dia: cyl(x, -y, dia / 2 + .4, z0, z1))

    def copper(self, name, make, color=GOLD):
        for side, z0, z1 in (("T", self.t, self.t + .035), ("B", -.035, 0)):
            c = BRepAlgoAPI_Common(make(z0, z1), BRepPrimAPI_MakePrism(self._flat(z0), gp_Vec(0, 0, z1 - z0)).Shape())
            self.add(name + side, cut(c.Shape(), self.cuts), color)

    def _flat(self, z):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Section  # noqa: F401  (keeps OCP's lazy types loaded)
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.TopAbs import TopAbs_FACE
        ex = TopExp_Explorer(self.outline, TopAbs_FACE)
        while ex.More():
            f = TopoDS.Face_s(ex.Current())
            p = BRepAdaptor_Surface(f)
            if p.GetType().name == "GeomAbs_Plane" and abs(p.Plane().Axis().Direction().Z()) > .9 \
                    and abs(p.Plane().Location().Z()) < 1e-6:
                t = gp_Trsf()
                t.SetTranslation(gp_Vec(0, 0, z))
                return f.Moved(TopLoc_Location(t))
            ex.Next()
        raise RuntimeError("no bottom face")

    def add(self, name, shape, color):
        self.parts.append((name, shape, color))

    def block(self, name, x, y, w, h, z0, z1, color):
        self.add(name, box(x, y, self.t + z0, w, h, z1 - z0), color)

    def chip(self, name, x, y, L, W, H, color, vert=False):
        """Two-terminal SMD part: body plus end caps."""
        e = L * .2
        for s, n in ((-1, "a"), (1, "b")):
            o = s * (L - e) / 2
            self.block(name + n, *((x, y + o, W, e) if vert else (x + o, y, e, W)), 0, H, TIN)
        self.block(name, *((x, y, W - .02, L - 2 * e) if vert else (x, y, L - 2 * e, W - .02)), .01, H - .01, color)

    def button(self, name, x, y):
        self.block(name + "_base", x, y, 3.9, 3.0, 0, 1.5, STEEL)
        self.block(name + "_leads", x, y, 5.2, .7, 0, .3, TIN)
        self.add(name + "_cap", cyl(x, y, .95, self.t + 1.5, self.t + 2.0), BLACK)

    def usb_c(self, y_in, y_out):
        """USB-C receptacle centred on x = 0, opening towards +Y."""
        L, yc, z = y_out - y_in, (y_in + y_out) / 2, self.t
        shell = fillet(box(0, yc, z, 8.94, L, 3.26), 1.2, 1)
        bore = fillet(box(0, yc + .8, z + .3, 8.34, L, 2.66), 1.0, 1)
        self.add("USB_shell", cut(shell, [bore]), STEEL)
        self.block("USB_tongue", 0, yc + .3, 6.7, L - 1.6, 1.28, 1.98, BLACK)


R603, C603, C805, C1206 = (1.6, .8, .5), (1.6, .8, .8), (2.0, 1.25, .6), (3.2, 1.6, 1.6)


def c3(d):
    b = Board(d, 1.6, PURPLE, corner=1.5)
    b.usb_c(5.63, 12.98)
    b.block("OLED_glass", 0, -4.0, 12.0, 7.6, 1.0, 2.4, BLACK)
    b.block("OLED_active", 0, -4.1, 9.2, 5.2, 2.4, 2.42, (.02, .03, .12))
    b.block("OLED_ledge", 0, 1.6, 12.0, 3.6, 1.0, 1.7, DARK)
    b.block("OLED_foam", 0, -2.6, 9.0, 6.0, 0, 1.0, DARK)
    b.block("OLED_flex", 0, 4.3, 6.4, 1.8, .2, .4, (.75, .42, .10))
    b.button("RST", 6.45, -12.1)
    b.button("BOOT", -6.45, -12.1)
    b.chip("antenna", 0, -12.1, 5.0, 2.0, 1.1, (.75, .07, .10))
    for i in range(10):
        b.chip("R%d" % (i + 1), -5.4 + i * 1.2, -8.75, 1.0, .5, .4, DARK if i % 3 else CAPCOL, vert=True)
    b.chip("LED_PWR", 6.2, 8.15, *R603, WHITE, vert=True)
    b.chip("LED_IO8", -6.2, 8.15, *R603, WHITE, vert=True)
    return b


def bno(d):
    b = Board(d, 1.6, PURPLE)
    b.block("BNO080", 0, 10.45, 5.2, 3.8, 0, 1.18, BLACK)
    b.chip("crystal", 0, 5.9, 3.2, 1.5, .9, (.35, .28, .15))
    for i, (x, c) in enumerate(((-10.75, 1), (-9.0, 0), (-7.25, 0), (-5.5, 0), (-3.7, 1),
                                (3.65, 1), (5.4, 1), (7.25, 0), (9.05, 0), (10.85, 0))):
        b.chip("RC%d" % (i + 1), x, 6.2, *(C603 if c else R603), CAPCOL if c else DARK, vert=True)
    b.chip("R11", -5.1, 10.9, *R603, DARK, vert=True)
    b.chip("C12", 5.0, 10.9, *C603, CAPCOL, vert=True)
    b.copper("BOOT", lambda z0, z1: cut(cyl(7.27, 8.83, .58, z0, z1), [cyl(7.27, 8.83, .35, -1, 9)]))
    return b


def can(d):
    b = Board(d, 1.6, BLUE)
    b.block("SN65HVD230", .1, 8.8, 4.9, 3.9, .15, 1.75, BLACK)
    for i in range(4):
        for s in (-1, 1):
            x, y = .1 + (i - 1.5) * 1.27, 8.8
            b.block("lead%d%d" % (i, s), x, y + s * 2.7, .42, .8, 0, .2, TIN)
            b.block("knee%d%d" % (i, s), x, y + s * 2.2, .42, .5, .2, .95, TIN)
    b.chip("R1", -4.9, 5.87, *C805, DARK)
    b.chip("R2", 5.0, 5.87, *C805, DARK)
    return b


def mini560(d):
    x1 = d["outline"][2]
    half = [cyl(s * x1, y, .7, -1, 9) for s in (-1, 1) for y in (-7.0, -4.46, 4.46, 7.0)]
    b = Board(d, 1.0, BLUE, hole_d=1.4, ring_d=2.4, cuts=half)
    b.parts = [p for p in b.parts if not p[0].startswith("pad")]
    b.copper("EN", lambda z0, z1: cyl(-5.95, -7.98, .85, z0, z1), TIN)
    for s, n in ((-1, "IN"), (1, "OUT")):
        b.copper(n + "+", lambda z0, z1, s=s: box(s * 12.95, 5.73, z0, 3.1, 5.2, z1 - z0), TIN)
        for y in (-7.0, -4.46):
            b.copper("%s-%s" % (n, y), lambda z0, z1, s=s, y=y: cyl(s * 13, y, 1.25, z0, z1), TIN)
    b.add("inductor", fillet(box(-1.9, 3.8, b.t + .1, 10.3, 10.2, 4.3), 1.0, 2), GREY)
    for s in (-1, 1):
        b.block("inductor_pad%d" % s, -1.9 + s * 5.5, 3.8, 1.2, 3.4, 0, .5, TIN)
    b.block("buck_IC", -2.3, -5.8, 3, 3, 0, .8, BLACK)
    for i, (x, y) in enumerate(((7.05, 6.4), (9.7, 6.4), (7.05, .6), (9.7, .6))):
        b.chip("Cout%d" % (i + 1), x, y, *C1206, CAPCOL, vert=True)
    b.chip("Cin1", -11.6, 1.5, *C1206, CAPCOL)
    b.chip("Cin2", -11.6, -1.2, *C1206, CAPCOL)
    for i, (x, y, v, c) in enumerate(((-8.1, -4, 0, 1), (-8.9, -6.4, 1, 0), (-7.5, -6.4, 1, 0), (-4.1, -2.6, 0, 1),
                                      (-.6, -2.6, 0, 1), (2.9, -3.3, 0, 1), (2.9, -4.8, 0, 0), (2.9, -6.3, 0, 0),
                                      (2.9, -7.9, 0, 0), (7.4, -4, 0, 0))):
        b.chip("RC%d" % (i + 1), x, y, *(C603 if c else R603), CAPCOL if c else DARK, vert=bool(v))
    b.chip("LED", 6.8, -6.5, *R603, WHITE, vert=True)
    return b


BUILDERS = {"ESP32-C3_OLED-0.42_Module": c3, "BNO080_GY-BNO08X_Module": bno,
            "SN65HVD230_CAN_Module": can, "Mini560_Buck_Module": mini560}


# --- XCAF documents ---------------------------------------------------------
def loc(x=0, y=0, z=0):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, z))
    return TopLoc_Location(t)


def set_name(label, name):
    TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))


class Doc:
    def __init__(self):
        self.doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
        self.st = XCAFDoc_DocumentTool.ShapeTool_s(self.doc.Main())
        self.ct = XCAFDoc_DocumentTool.ColorTool_s(self.doc.Main())

    def assembly(self, name, parts):
        a = self.st.NewShape()
        set_name(a, name)
        for n, shape, rgb in parts:
            p = self.st.AddShape(shape, False)
            set_name(p, n)
            self.ct.SetColor(p, Quantity_Color(*rgb, Quantity_TOC_sRGB), XCAFDoc_ColorSurf)
            set_name(self.st.AddComponent(a, p, TopLoc_Location()), n)
        return a

    def vendor(self, path):
        r = STEPCAFControl_Reader()
        r.SetColorMode(True)
        r.SetNameMode(True)
        assert r.ReadFile(str(path)) == IFSelect_RetDone, path
        assert r.Transfer(self.doc)
        q = TDF_LabelSequence()
        self.st.GetFreeShapes(q)
        assert q.Length() == 1
        return q.Value(1)

    def write(self, path):
        self.st.UpdateAssemblies()
        Interface_Static.SetIVal_s("write.surfacecurve.mode", 0)     # no redundant 2D curves: half the size
        w = STEPCAFControl_Writer()
        w.SetColorMode(True)
        w.SetNameMode(True)
        assert w.Transfer(self.doc, STEPControl_AsIs)
        assert w.Write(str(path)) == IFSelect_RetDone
        print("%-46s %6.2f MB" % (path.name, path.stat().st_size / 1e6))


def build(name, d, with_pins):
    doc = Doc()
    if "source" in d:
        s = d["source"]
        board = doc.vendor(SRC / s["file"])
        if "rotate" in s:       # half turn about X (flips the board) or Z
            x, y = s["origin"]
            z = s["z"]
        else:
            x, y, z = -s["origin"][0], -s["origin"][1], -s["underside"]
    else:
        b = BUILDERS[name](d)
        board = doc.assembly(name, b.parts)
        x = y = z = 0
    top = doc.st.NewShape()
    set_name(top, name + ("_Socket" if with_pins else ""))
    h = d.get("standoff", SOCKET_H)
    t = gp_Trsf()
    axis = d.get("source", {}).get("rotate")
    if axis:
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*{"x": (1, 0, 0), "z": (0, 0, 1)}[axis])), math.pi)
    t.SetTranslationPart(gp_Vec(x, y, z + (h if with_pins else 0)))
    doc.st.AddComponent(top, board, TopLoc_Location(t))
    if with_pins:
        pin = doc.assembly("SIP-Socket-1", socket_parts())
        for i, (num, px, py) in enumerate(d["pads"]):
            set_name(doc.st.AddComponent(top, pin, loc(px, -py, 0)), "pin%d_%s" % (i + 1, num))
            if d.get("stacked"):    # second socket, its top at the board
                set_name(doc.st.AddComponent(top, pin, loc(px, -py, h - SOCKET_H)), "pin%d_%s_upper" % (i + 1, num))
    doc.write(DST / (top_name(name, with_pins) + ".step"))


def top_name(name, with_pins):
    return name + ("_Socket" if with_pins else "")


if __name__ == "__main__":
    DST.mkdir(parents=True, exist_ok=True)
    doc = Doc()
    doc.assembly("SIP-Socket-1", socket_parts())
    doc.write(DST / "SIP-Socket-1_P2.54mm.step")
    for name, d in BOARDS.items():
        if len(sys.argv) > 1 and not any(a in name for a in sys.argv[1:]):
            continue
        for pins in (False, True):
            build(name, d, pins)
