"""Tiny STEP (AP214) writer for simple 3D models made of colored prisms.

A prism is a planar polygon extruded along a vector.  Every face is planar,
so the B-rep only needs PLANE / LINE geometry; round parts are polygons with
enough segments.  KiCad (OpenCASCADE) reads the colors from STYLED_ITEMs.

Model coordinates follow KiCad's 3D convention: millimetres, origin at the
footprint origin, X right, Y up (i.e. footprint Y negated), Z up from the
board's top surface.
"""

import math


def circle(cx, cy, r, n=24):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def stadium(w, h, n=10):
    """Rounded slot w x h (h <= w), centred, as a CCW polygon."""
    r = h / 2
    pts = []
    for cx, a0 in ((w / 2 - r, -90), (-(w / 2 - r), 90)):
        for i in range(n + 1):
            a = math.radians(a0 + 180 * i / n)
            pts.append((cx + r * math.cos(a), r * math.sin(a)))
    return pts


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _norm(a):
    l = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    return (a[0] / l, a[1] / l, a[2] / l)


def _area2(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly)))


class Model:
    def __init__(self, name):
        self.name = name
        self.solids = []     # (faces as vertex lists with outward CCW order, rgb)

    def prism(self, poly, z0, z1, rgb, plane="xy", at=0.0):
        """Extrude 2D polygon `poly`.

        plane "xy": poly is (x, y), extruded along Z from z0 to z1.
        plane "xz": poly is (x, z), extruded along Y from y=z0 to y=z1.
        plane "yz": poly is (y, z), extruded along X from x=z0 to x=z1."""
        if _area2(poly) < 0:
            poly = list(reversed(poly))

        def P(u, v, w):
            if plane == "xy":
                return (u, v, w)
            if plane == "xz":
                return (u, w, v)
            return (w, u, v)

        lo, hi = min(z0, z1), max(z0, z1)
        bot = [P(u, v, lo) for u, v in poly]
        top = [P(u, v, hi) for u, v in poly]
        # outward orientation: compute the polygon normal in 3D and compare to the extrusion axis
        n = len(poly)
        axis = _sub(top[0], bot[0])
        pn = [0.0, 0.0, 0.0]      # Newell normal of the top loop
        for i in range(n):
            a, b = top[i], top[(i + 1) % n]
            pn[0] += (a[1] - b[1]) * (a[2] + b[2])
            pn[1] += (a[2] - b[2]) * (a[0] + b[0])
            pn[2] += (a[0] - b[0]) * (a[1] + b[1])
        if sum(pn[k] * axis[k] for k in range(3)) < 0:   # top loop must face +axis
            bot, top = bot[::-1], top[::-1]
        faces = [list(reversed(bot)), list(top)]
        for i in range(n):
            j = (i + 1) % n
            faces.append([bot[i], bot[j], top[j], top[i]])
        self.solids.append((faces, rgb))
        return self

    def box(self, x0, y0, z0, x1, y1, z1, rgb):
        return self.prism(rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), z0, z1, rgb)

    def cyl(self, cx, cy, r, z0, z1, rgb, n=24):
        return self.prism(circle(cx, cy, r, n), z0, z1, rgb)

    # -- STEP output ---------------------------------------------------------
    def step(self):
        ents = []

        def e(s):
            ents.append(s)
            return "#%d" % len(ents)

        def f(v):
            # STEP reals need a decimal point: 1. / 1.5 / -0.25
            if abs(v) < 5e-7:
                return "0."
            return ("%.6f" % v).rstrip("0")

        def pt(p):
            return e("CARTESIAN_POINT('',(%s,%s,%s))" % (f(p[0]), f(p[1]), f(p[2])))

        def dr(d):
            return e("DIRECTION('',(%s,%s,%s))" % (f(d[0]), f(d[1]), f(d[2])))

        app = e("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
        e("APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,%s)" % app)
        pctx = e("PRODUCT_CONTEXT('',%s,'mechanical')" % app)
        prod = e("PRODUCT('%s','%s','',(%s))" % (self.name, self.name, pctx))
        e("PRODUCT_RELATED_PRODUCT_CATEGORY('part',$,(%s))" % prod)
        pdc = e("PRODUCT_DEFINITION_CONTEXT('part definition',%s,'design')" % app)
        pdf = e("PRODUCT_DEFINITION_FORMATION('','',%s)" % prod)
        pd = e("PRODUCT_DEFINITION('design','',%s,%s)" % (pdf, pdc))
        pds = e("PRODUCT_DEFINITION_SHAPE('','',%s)" % pd)
        lu = e("( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) )")
        au = e("( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) )")
        su = e("( NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT() )")
        unc = e("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),%s,'distance_accuracy_value','')" % lu)
        ctx = e("( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((%s)) "
                "GLOBAL_UNIT_ASSIGNED_CONTEXT((%s,%s,%s)) REPRESENTATION_CONTEXT('Context #1','3D Context') )"
                % (unc, lu, au, su))
        origin = e("AXIS2_PLACEMENT_3D('',%s,%s,%s)" % (pt((0, 0, 0)), dr((0, 0, 1)), dr((1, 0, 0))))

        breps, styled = [], []
        colors = {}
        for faces, rgb in self.solids:
            vcache, ecache = {}, {}

            def vert(p):
                k = tuple(round(c, 6) for c in p)
                if k not in vcache:
                    vcache[k] = e("VERTEX_POINT('',%s)" % pt(p))
                return vcache[k]

            def edge(a, b):
                ka, kb = tuple(round(c, 6) for c in a), tuple(round(c, 6) for c in b)
                if (kb, ka) in ecache:
                    return ecache[(kb, ka)], ".F."
                if (ka, kb) not in ecache:
                    d = _sub(b, a)
                    ln = math.sqrt(sum(c * c for c in d))
                    line = e("LINE('',%s,%s)" % (pt(a), e("VECTOR('',%s,%s)" % (dr(_norm(d)), f(ln)))))
                    ecache[(ka, kb)] = e("EDGE_CURVE('',%s,%s,%s,.T.)" % (vert(a), vert(b), line))
                return ecache[(ka, kb)], ".T."

            fids = []
            for loop in faces:
                # Newell normal (outward, loop is CCW seen from outside)
                nrm = [0.0, 0.0, 0.0]
                m = len(loop)
                for i in range(m):
                    a, b = loop[i], loop[(i + 1) % m]
                    nrm[0] += (a[1] - b[1]) * (a[2] + b[2])
                    nrm[1] += (a[2] - b[2]) * (a[0] + b[0])
                    nrm[2] += (a[0] - b[0]) * (a[1] + b[1])
                nrm = _norm(nrm)
                ref = _norm(_sub(loop[1], loop[0]))
                plane = e("PLANE('',%s)" % e("AXIS2_PLACEMENT_3D('',%s,%s,%s)" % (pt(loop[0]), dr(nrm), dr(ref))))
                oes = []
                for i in range(m):
                    ec, sense = edge(loop[i], loop[(i + 1) % m])
                    oes.append(e("ORIENTED_EDGE('',*,*,%s,%s)" % (ec, sense)))
                el = e("EDGE_LOOP('',(%s))" % ",".join(oes))
                fob = e("FACE_OUTER_BOUND('',%s,.T.)" % el)
                fids.append(e("ADVANCED_FACE('',(%s),%s,.T.)" % (fob, plane)))
            shell = e("CLOSED_SHELL('',(%s))" % ",".join(fids))
            brep = e("MANIFOLD_SOLID_BREP('',%s)" % shell)
            breps.append(brep)
            if rgb not in colors:
                col = e("COLOUR_RGB('',%s,%s,%s)" % tuple(f(c) for c in rgb))
                fill = e("FILL_AREA_STYLE('',(%s))" % e("FILL_AREA_STYLE_COLOUR('',%s)" % col))
                sss = e("SURFACE_SIDE_STYLE('',(%s))" % e("SURFACE_STYLE_FILL_AREA(%s)" % fill))
                colors[rgb] = e("PRESENTATION_STYLE_ASSIGNMENT((%s))" % e("SURFACE_STYLE_USAGE(.BOTH.,%s)" % sss))
            styled.append(e("STYLED_ITEM('color',(%s),%s)" % (colors[rgb], brep)))

        rep = e("ADVANCED_BREP_SHAPE_REPRESENTATION('%s',(%s),%s)" % (self.name, ",".join([origin] + breps), ctx))
        e("SHAPE_DEFINITION_REPRESENTATION(%s,%s)" % (pds, rep))
        e("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(%s),%s)" % (",".join(styled), ctx))

        head = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('%s'),'2;1');\n"
                "FILE_NAME('%s.step','2026-12-13T00:00:00',(''),(''),'bldc_gen step3d','bldc_gen','');\n"
                "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n"
                % (self.name, self.name))
        body = "".join("#%d=%s;\n" % (i + 1, s) for i, s in enumerate(ents))
        return head + body + "ENDSEC;\nEND-ISO-10303-21;\n"

    def write(self, path):
        with open(path, "w") as fh:
            fh.write(self.step())
