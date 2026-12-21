#!/usr/bin/env python3
"""Placement and power-stage copper of the single-driver board.

Runs under KiCad's Python (pcbnew), see tools/build_board.py.

Coordinates in this file are board coordinates in mm: origin at the board's
front-left corner, x to the right, y to the rear (KiCad's y down), rotations
in degrees counter-clockwise (KiCad convention).  "Front" is the connector
edge (y = 0), "rear" the phase-wire edge.

Board plan (60 x 45 mm, 4 layers, all parts on the top side):
  front left   connectors facing out of the front edge: ENC (J7), 5 V in (J6),
               CAN A/B (J4, J5), with the CAN transceiver behind them
  front right  RP2350-Zero (U1), USB-C on the front edge
  middle       DRV8323S (U2) at 0 degrees: its gate/sense pins (6-20) face left
               and rear, toward the half bridges; its logic pins (21-39) face
               right and front, toward the MCU
  left         half bridge A (cell turned 270 degrees, wire pad on the left edge)
  rear         half bridges B (rear left) and C (behind the driver), wire pads
               on the rear edge; XT30 on the right edge, bus capacitor, LM75B

Half-bridge cell (local coordinates u, v; the cell's lines leave toward -v):
  VBAT | HS FET | phase | LS FET | SP | shunt
  Both FETs at 180 degrees, so each gate pin is at the FET's front-right
  corner.  In front of the cell: the 10 uF + 100 nF bridge capacitors (left),
  the two gate resistors (inline in GH / GL) and the shunt's GND pad with the
  Kelvin net tie (right).  The phase copper runs rearward to the wire pad.
  Lines leaving the cell, left to right: GH, SH, GL, SP, SN, which is the
  driver's pin order for phases A (left side, top to bottom) and C (bottom
  side, left to right).  Phase B's pins (11-15) run the other way round:
  no FET orientation gives that order with this package, so phase B's GH/SH
  pair goes over on B.Cu and its SP/SN pair on In2 (two vias each), and only
  GLB stays on the top layer.
"""

import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DUAL_TOOLS = os.path.join(os.path.dirname(ROOT), "bldc-dual-driver", "tools")
sys.path.insert(0, DUAL_TOOLS)
from sexp import find, find_all, parse  # noqa: E402

LIB = "single_driver"
NETLIST = os.path.join(ROOT, "build", "single_driver.net")
BOARD = os.path.join(ROOT, "single_driver.kicad_pcb")
ORIGIN = (100.0, 100.0)
W, H = 60.0, 45.0
CORNER_R = 1.0

F, IN1, IN2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu

# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
CX, CY = 25.0, 20.0                     # DRV8323S centre
PAD_TIP = 2.938 + 0.44                  # pin centre row to pad tip (from the IC centre)


def drv_pin(n):
    """Centre of DRV8323S pin n (1..40), rotation 0."""
    if n <= 10:
        return CX - 2.938, CY - 2.25 + 0.5 * (n - 1)
    if n <= 20:
        return CX - 2.25 + 0.5 * (n - 11), CY + 2.938
    if n <= 30:
        return CX + 2.938, CY + 2.25 - 0.5 * (n - 21)
    return CX + 2.25 - 0.5 * (n - 31), CY - 2.938


# ---------------------------------------------------------------------------
# Half-bridge cells
# ---------------------------------------------------------------------------
# local footprint positions: key -> (u, v, rot)
CELL_FP = {
    "HS": (0.0, 0.0, 180), "LS": (4.35, 0.0, 180),
    "RS": (9.15, -2.36, 90), "NT": (7.85, -6.25, 270),
    "RH": (1.45, -2.8, 270), "RL": (5.8, -2.8, 270),
    "CB": (-2.4, -4.2, 90), "CS": (-4.6, -3.9, 90),
    "J": (1.6, 4.9, 0),
}
# phase -> cell rotation, origin (HS centre) and references
CELLS = {
    "A": dict(R=270, X=CX - 16.2, Y=CY - 1.2,
              refs=dict(HS="Q1", LS="Q2", RS="RS1", NT="NT1", RH="R1", RL="R2", CB="C21", CS="C20", J="J1"),
              filt="C10"),
    "B": dict(R=0, X=7.0, Y=37.3,
              refs=dict(HS="Q3", LS="Q4", RS="RS2", NT="NT2", RH="R3", RL="R4", CB="C23", CS="C22", J="J2"),
              filt="C11"),
    "C": dict(R=0, X=CX - 1.2, Y=CY + 16.2,
              refs=dict(HS="Q5", LS="Q6", RS="RS3", NT="NT3", RH="R5", RL="R6", CB="C25", CS="C24", J="J3"),
              filt="C12"),
}
# driver pins of each phase, in the cell's line order GH, SH, GL, SP, SN
PHASE_PINS = {"A": (6, 7, 8, 9, 10), "B": (15, 14, 13, 12, 11), "C": (16, 17, 18, 19, 20)}

# zone outlines in cell coordinates: key -> (net key, priority, polygon)
CELL_ZONES = [
    ("VBAT", "VBAT", 6, [(-5.4, -3.2), (-0.9, -3.2), (-0.9, -0.8), (0.6, -0.8), (0.6, 1.35), (-5.4, 1.35)]),
    ("GNDL", "GND", 7, [(-5.4, -7.6), (0.6, -7.6), (0.6, -3.9), (-5.4, -3.9)]),
    ("GNDR", "GND", 7, [(7.25, -7.4), (8.55, -7.4), (8.55, -9.0), (11.85, -9.0), (11.85, -5.0), (11.0, -5.0),
                        (11.0, -4.5), (7.25, -4.5)]),
    ("PH", "SH", 5, [(1.0, -0.6), (2.1, -0.6), (2.1, -1.35), (3.55, -1.35), (3.55, -0.6), (5.15, -0.6),
                     (5.15, 7.2), (-1.2, 7.2), (-1.2, 1.45), (1.0, 1.45)]),
    ("SP", "SP", 8, [(5.35, -0.45), (11.0, -0.45), (11.0, 1.4), (5.35, 1.4)]),
]
CELL_VBAT_VIAS = [(-2.8, -0.4), (-2.8, 0.6), (-3.8, -0.4), (-3.8, 0.6), (-4.8, -0.4), (-4.8, 0.6)]
CELL_GND_VIAS = [(-4.8, -6.9), (-3.6, -6.9), (-2.4, -6.9), (-1.2, -6.9), (0.0, -6.9),
                 (9.15, -8.3), (10.1, -8.3), (11.05, -8.3), (9.25, -6.9), (10.2, -6.9), (11.15, -6.9), (11.35, -5.6)]
# B.Cu phase copper under the cell (the LS exposed-pad vias and the wire pad
# reach it): a second layer for the phase current
CELL_PH_BOTTOM = [(1.0, -1.3), (5.15, -1.3), (5.15, 7.2), (-1.2, 7.2), (-1.2, 1.45), (1.0, 1.45)]
# start of each line in cell coordinates (after the local stubs)
LINE_START = {"GH": (1.45, -3.31), "SH": (2.65, -0.975), "GL": (5.8, -3.31),
              "SP": (6.77, -0.98), "SN": (7.73, -6.87)}
LINES = ("GH", "SH", "GL", "SP", "SN")


def cell_xy(c, u, v):
    if c["R"] == 0:
        return c["X"] + u, c["Y"] + v
    if c["R"] == 270:
        return c["X"] - v, c["Y"] + u
    raise ValueError(c["R"])


def cell_uv(c, x, y):
    if c["R"] == 0:
        return x - c["X"], y - c["Y"]
    return y - c["Y"], c["X"] - x


PLACE = {}           # ref -> (x, y, rot)


def put(ref, x, y, rot=0):
    PLACE[ref] = (x, y, rot % 360)


def place_cells():
    for ph, c in CELLS.items():
        for key, (u, v, r) in CELL_FP.items():
            x, y = cell_xy(c, u, v)
            put(c["refs"][key], x, y, r + c["R"])


ZERO_X, ZERO_Y = 50.0, 11.75            # RP2350-Zero centre (module 18 x 23.5, USB at the front edge)
XT30_PIN1 = (W - 13.64, 39.8)           # XT30 pin 1 ('-'), body toward the right edge (rot 270)


def place_rest():
    put("U2", CX, CY, 0)
    # charge pump and VM parts, left of the driver's upper left side
    put("C1", 20.425, 15.6, 0)          # CPH (pad 1, left) - CPL (pad 2, right)
    put("C2", 18.0, 18.75, 0)           # VBAT (pad 1) - VCP (pad 2)
    put("C4", 18.6, 13.2, 0)            # VM 10 uF
    put("C3", 18.9, 11.15, 0)            # VM 100 nF
    # driver front: DVDD cap; right: VREF cap
    put("C6", 27.2, 14.4, 90)           # DVDD (pad 1, rear) - GND
    put("C5", 31.1, 20.75, 0)           # VREF/3V3 (pad 1) - GND
    put("U1", ZERO_X, ZERO_Y, 0)
    # front connectors (opening out of the front edge)
    put("J7", 6.45, 3.4, 180)           # ENC
    put("J6", 17.6, 5.2, 180)           # 5 V in
    put("J4", 26.75, 3.4, 180)          # CAN A
    put("J5", 35.45, 3.4, 180)          # CAN B
    put("U4", 30.6, 10.1, 0)            # CAN transceiver
    put("C31", 26.0, 8.6, 90)
    put("R20", 37.1, 8.0, 90)           # CAN termination
    put("JP1", 38.95, 10.0, 90)
    put("D1", 36.9, 13.6, 180)          # 5 V in -> module 5 V (cathode pad 1 toward the module)
    put("C34", 39.3, 17.6, 90)
    put("C33", 36.6, 18.75, 90)          # 3V3 bulk
    # pull-ups next to the module's left pads
    for i, r in enumerate(("R10", "R11", "R12", "R13", "R14")):
        put(r, 33.2 + 1.1 * i, 23.4, 90)
    # VBAT sense divider near GP29
    put("R15", 34.0, 16.0, 90)
    put("R16", 35.2, 16.0, 90)
    put("C32", 32.8, 16.0, 90)
    # rear right: battery, bus capacitor, temperature sensor
    put("J8", XT30_PIN1[0], XT30_PIN1[1], 270)
    put("C7", 40.0, 31.0, 90)           # + pad toward the rear (XT30 '+' side)
    put("U3", 39.6, 40.4, 90)
    put("C30", 36.3, 37.6, 90)
    put("H1", 2.8, 10.0)
    put("H2", 2.8, 42.2)
    put("H3", W - 2.8, 27.1)


def build_placement():
    place_cells()
    place_rest()


# ---------------------------------------------------------------------------
# Board helpers
# ---------------------------------------------------------------------------

def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def to_board(p):
    return pcbnew.ToMM(p.x) - ORIGIN[0], pcbnew.ToMM(p.y) - ORIGIN[1]


def add_outline(board):
    """W x H rectangle with rounded corners on Edge.Cuts."""
    r = CORNER_R

    def item(shape):
        it = pcbnew.PCB_SHAPE(board)
        it.SetShape(shape)
        it.SetLayer(pcbnew.Edge_Cuts)
        it.SetWidth(pcbnew.FromMM(0.1))
        board.Add(it)
        return it
    for a, b in (((r, 0), (W - r, 0)), ((W, r), (W, H - r)), ((W - r, H), (r, H)), ((0, H - r), (0, r))):
        s = item(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(mm(*a))
        s.SetEnd(mm(*b))
    k = r * (1 - math.sqrt(0.5))
    for (ax, ay), (mx, my), (bx, by) in (
            ((0, r), (k, k), (r, 0)), ((W - r, 0), (W - k, k), (W, r)),
            ((W, H - r), (W - k, H - k), (W - r, H)), ((r, H), (k, H - k), (0, H - r))):
        a = item(pcbnew.SHAPE_T_ARC)
        a.SetArcGeometry(mm(ax, ay), mm(mx, my), mm(bx, by))


def read_netlist(path):
    t = parse(open(path).read())
    comps = []
    for c in find_all(find(t, "components"), "comp"):
        sp = find(c, "sheetpath")
        props = {find(p, "name")[1]: (find(p, "value") or [None, ""])[1] for p in find_all(c, "property")}
        comps.append({"ref": find(c, "ref")[1], "value": find(c, "value")[1],
                      "fp": find(c, "footprint")[1].split(":", 1)[1],
                      "path": find(sp, "tstamps")[1] + find(c, "tstamps")[1], "props": props,
                      "desc": (find(c, "description") or [None, ""])[1],
                      "ds": (find(c, "datasheet") or [None, ""])[1]})
    nets = {}
    for n in find_all(find(t, "nets"), "net"):
        nets[find(n, "name")[1]] = [(find(nd, "ref")[1], find(nd, "pin")[1]) for nd in find_all(n, "node")]
    return comps, nets


class Board:
    """The pcbnew board plus helpers to add copper in board coordinates."""

    def __init__(self, netlist=NETLIST):
        self.b = pcbnew.BOARD()
        self.b.SetCopperLayerCount(4)
        comps, nets = read_netlist(netlist)
        self.net = {}
        for name in sorted(nets):
            ni = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(ni)
            self.net[name] = ni
        pin_net = {(r, p): n for n, nodes in nets.items() for r, p in nodes}
        pretty = os.path.join(ROOT, "lib", LIB + ".pretty")
        self.fp = {}
        missing = []
        for c in sorted(comps, key=lambda c: c["ref"]):
            fp = pcbnew.FootprintLoad(pretty, c["fp"])
            fp.SetFPID(pcbnew.LIB_ID(LIB, c["fp"]))
            fp.SetReference(c["ref"])
            fp.SetValue(c["value"])
            fp.SetPath(pcbnew.KIID_PATH(c["path"]))
            for k in ("LCSC", "MPN"):
                if k in c["props"]:
                    fp.SetField(k, c["props"][k] or "")
            if c["desc"]:
                fp.SetField("Description", c["desc"])
            if c["ds"] and c["ds"] != "~":
                fp.SetField("Datasheet", c["ds"])
            # dense board: reference designators on the fab layer, not silk
            fp.Reference().SetLayer(pcbnew.F_Fab)
            if c["fp"].startswith("SolderWire"):
                fp.SetExcludedFromBOM(True)
                fp.SetExcludedFromPosFiles(True)
            self.b.Add(fp)
            if c["ref"] in PLACE:
                x, y, rot = PLACE[c["ref"]]
            else:
                missing.append(c["ref"])
                x, y, rot = W + 10, 5.0 * len(missing), 0
            fp.SetPosition(mm(x, y))
            fp.SetOrientationDegrees(rot)
            for pad in fp.Pads():
                n = pin_net.get((c["ref"], pad.GetNumber()))
                if n:
                    pad.SetNet(self.net[n])
            self.fp[c["ref"]] = fp
        self.missing = missing
        add_outline(self.b)

    def N(self, name):
        if name in self.net:
            return self.net[name]
        if "/" + name in self.net:
            return self.net["/" + name]
        raise KeyError(name)

    def pad(self, ref, num):
        """Centre of pad `num` of `ref`: the largest copper pad of that number."""
        best = None
        for p in self.fp[ref].Pads():
            if p.GetNumber() == str(num):
                a = p.GetSizeX() * p.GetSizeY()
                if best is None or a > best[0]:
                    best = (a, p)
        return to_board(best[1].GetPosition())

    def pad_net(self, ref, num):
        for p in self.fp[ref].Pads():
            if p.GetNumber() == str(num):
                return p.GetNet()

    def track(self, net, pts, w, layer=F, lock=True):
        if isinstance(net, str):
            net = self.N(net)
        for a, b in zip(pts, pts[1:]):
            if abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetLayer(layer)
            t.SetStart(mm(*a))
            t.SetEnd(mm(*b))
            t.SetWidth(pcbnew.FromMM(w))
            t.SetNet(net)
            t.SetLocked(lock)
            self.b.Add(t)

    def via(self, net, x, y, d=0.45, drill=0.25, lock=True):
        if isinstance(net, str):
            net = self.N(net)
        v = pcbnew.PCB_VIA(self.b)
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetPosition(mm(x, y))
        v.SetWidth(pcbnew.FromMM(d))
        v.SetDrill(pcbnew.FromMM(drill))
        v.SetNet(net)
        v.SetLocked(lock)
        self.b.Add(v)
        return v

    def zone(self, net, layer, pts, prio, solid=True, name="", keepout=False, min_w=0.2):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        if keepout:
            z.SetIsRuleArea(True)
            z.SetDoNotAllowTracks(True)
            z.SetDoNotAllowVias(False)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowZoneFills(True)
            z.SetDoNotAllowFootprints(False)
        else:
            if isinstance(net, str):
                net = self.N(net)
            z.SetNet(net)
            z.SetAssignedPriority(prio)
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
            z.SetMinThickness(pcbnew.FromMM(min_w))
            z.SetThermalReliefGap(pcbnew.FromMM(0.25))
            z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.4))
            z.SetLocalClearance(pcbnew.FromMM(0.2))
        z.SetZoneName(name)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in pts:
            ol.Append(mm(x, y))
        self.b.Add(z)
        return z

    def fill(self):
        self.b.BuildConnectivity()
        pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())
        self.b.BuildConnectivity()


# ---------------------------------------------------------------------------
# Fan-in of a bundle of lines to a row of driver pins
# ---------------------------------------------------------------------------

def fan(starts, pins, toward, c0=0.6, step=0.3):
    """Paths from line starts to pin tips, in a frame where the lines travel
    along -t toward the pins.

    starts: [(s, t)] lateral / distance-from-pin-tip of each line start
    pins:   [s] lateral position of each pin (same order)
    Each line goes straight, then 45 degrees, then straight into its pin.  The
    pin-side straight run e_i grows by `step` per line on the side the
    diagonals lean away from, so neighbouring diagonals keep
    (0.5 + step) / sqrt(2) between centres.  toward = +1 if lines lie at
    larger s than their pins (diagonals lean to +s), -1 otherwise.
    Returns [[(s, t), ...]] (t = 0 is the pin tip)."""
    n = len(pins)
    order = sorted(range(n), key=lambda i: pins[i])
    paths = [None] * n
    for k, i in enumerate(order):
        s0, t0 = starts[i]
        b = pins[i]
        d = (s0 - b) * toward
        assert d >= -1e-6, ("line leans the wrong way", i, s0, b)
        rank = (n - 1 - k) if toward > 0 else k
        e = c0 + step * rank
        pts = [(s0, t0)]
        if d > 1e-6:
            assert t0 >= e + d - 1e-6, ("not enough room for the diagonal", i, t0, e + d)
            pts += [(s0, e + d), (b, e)]
        pts.append((b, 0.0))
        paths[i] = pts
    return paths
