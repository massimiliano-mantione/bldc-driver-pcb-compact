#!/usr/bin/env python3
"""Placement and power-stage copper of the single-driver board.

Runs under KiCad's Python (pcbnew), see tools/build_board.py.

Coordinates in this file are board coordinates in mm: origin at the board's
front-left corner, x to the right, y to the rear (KiCad's y down), rotations
in degrees counter-clockwise (KiCad convention).  "Front" is the connector
edge (y = 0).

Board plan (46 x 60.2 mm, 4 layers, all parts on the top side):
  front        through-hole vertical connectors: ENC (J7, PH 6p), 5 V in (J6,
               XH 2p), CAN A (J4, PH 3p) with CAN B (J5) right behind it;
               M2 holes in all four corners
  left edge    the three half bridges A, B, C (front to rear), each cell turned
               270 degrees so its phase pad sits on a tongue of the left edge,
               between two Edge.Cuts slots (for a heat-shrink sleeve)
  right        RP2350-Zero (U1) on header pins behind the CAN connectors, its
               USB-C on the right edge; behind it the EDF ESC header (J9), then
               the battery pads (J11 '-', J10 '+') on tongues of the right edge
  middle       DRV8323S (U2) turned 270 degrees, level with cell B: pins 6-10
               (phase A) face the front, pins 11-20 (phases B and C) face the
               half bridges; its logic pins face right (INHx, INLx) and rear
               (SOx, SPI, nFAULT, ENABLE)

Half-bridge cell (local coordinates u, v; the cell's lines leave toward -v):
  VBAT | HS FET | phase | LS FET | SP | shunt
  Both FETs at 180 degrees, so each gate pin is at the FET's front-right
  corner.  In front of the cell: the 10 uF + 100 nF bridge capacitors (left),
  the two gate resistors (inline in GH / GL) and the shunt's GND pad with the
  Kelvin net tie (right).  The phase copper runs out (+v) to the wire pad.
  Lines leaving the cell, in u order: GH, SH, GL, SP, SN.  That is the
  driver's pin order for phases A (pins 6-10) and C (16-20).  Phase B's pins
  (11-15) run the other way round: GLB runs straight on the top layer except
  for a short dip to B.Cu, GHB / SHB cross it on the top layer, and SPB / SNB
  go under everything on In2.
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
W, H = 46.0, 60.2
CORNER_R = 1.0
HOLE_IN = 2.8                           # mounting hole centres from the board edges

F, IN1, IN2, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu

# ---------------------------------------------------------------------------
# Driver (rotation 270)
# ---------------------------------------------------------------------------
CX, CY = 26.78, 38.1                    # DRV8323S centre
DRV_ROT = 270
PAD_TIP = 2.938 + 0.44                  # pin centre row to pad tip (from the IC centre)
# the driver-local layout (charge pump, supplies, escapes) is written in the
# frame of a driver at rotation 0 centred on (25, 20), as in the first
# revision; T() maps that frame onto the board
L0X, L0Y = 25.0, 20.0


def T(x, y):
    """Rotation-0 driver frame -> board."""
    return CX - (y - L0Y), CY + (x - L0X)


def Tinv(x, y):
    """Board -> rotation-0 driver frame."""
    return L0X + (y - CY), L0Y - (x - CX)


def drv_pin0(n):
    """Centre of DRV8323S pin n (1..40) in the rotation-0 frame."""
    if n <= 10:
        return L0X - 2.938, L0Y - 2.25 + 0.5 * (n - 1)
    if n <= 20:
        return L0X - 2.25 + 0.5 * (n - 11), L0Y + 2.938
    if n <= 30:
        return L0X + 2.938, L0Y + 2.25 - 0.5 * (n - 21)
    return L0X + 2.25 - 0.5 * (n - 31), L0Y - 2.938


def drv_pin(n):
    """Centre of DRV8323S pin n on the board: 1-10 front side (pin 1 at the
    right), 11-20 left side (pin 11 at the front), 21-30 rear side (21 at the
    left), 31-40 right side (40 at the front)."""
    return T(*drv_pin0(n))


TIP_LEFT = CX - PAD_TIP                 # x of the left pins' tips
TIP_FRONT = CY - PAD_TIP                # y of the front pins' tips

# ---------------------------------------------------------------------------
# Half-bridge cells
# ---------------------------------------------------------------------------
# centre line of the phase tongue: the wire pad, the phase copper (CELL_ZONES
# "PH", CELL_PH_BOTTOM), the thermal via row and CELL_SLOTS are symmetric about it
TONGUE_U = 1.975
# local footprint positions: key -> (u, v, rot)
CELL_FP = {
    "HS": (0.0, 0.0, 180), "LS": (4.35, 0.0, 180),
    "RS": (9.15, -2.36, 90), "NT": (7.85, -6.25, 270),
    "RH": (1.45, -2.8, 270), "RL": (5.8, -2.8, 270),
    "CB": (-2.4, -4.2, 90), "CS": (-4.6, -3.9, 90),
    "J": (TONGUE_U, 5.6, 0),            # flat wire pad, centre (the wire leaves toward +v)
}
CELL_X = 9.3                            # board x of the cells' HS centre: the left edge is at v = 9.3
CELL_PITCH = 16.8
# phase -> cell origin (HS centre) and references; all cells at 270 degrees
CELLS = {
    "A": dict(R=270, X=CELL_X, Y=CY - 7.05 - CELL_PITCH,
              refs=dict(HS="Q1", LS="Q2", RS="RS1", NT="NT1", RH="R1", RL="R2", CB="C21", CS="C20", J="J1"),
              filt="C10"),
    "B": dict(R=270, X=CELL_X, Y=CY - 7.05,
              refs=dict(HS="Q3", LS="Q4", RS="RS2", NT="NT2", RH="R3", RL="R4", CB="C23", CS="C22", J="J2"),
              filt="C11"),
    "C": dict(R=270, X=CELL_X, Y=CY - 7.05 + CELL_PITCH,
              refs=dict(HS="Q5", LS="Q6", RS="RS3", NT="NT3", RH="R5", RL="R6", CB="C25", CS="C24", J="J3"),
              filt="C12"),
}
# driver pins of each phase, in the cell's line order GH, SH, GL, SP, SN
PHASE_PINS = {"A": (6, 7, 8, 9, 10), "B": (15, 14, 13, 12, 11), "C": (16, 17, 18, 19, 20)}

PAD_OUT = 9.0                           # v of the phase copper's outer end (0.3 from the edge)
# zone outlines in cell coordinates: key -> (net key, priority, polygon)
CELL_ZONES = [
    ("VBAT", "VBAT", 6, [(-5.4, -3.2), (-0.9, -3.2), (-0.9, -2.35), (0.6, -2.35), (0.6, 1.35), (-5.4, 1.35)]),
    ("GNDL", "GND", 7, [(-5.4, -7.6), (0.6, -7.6), (0.6, -3.9), (-5.4, -3.9)]),
    ("GNDR", "GND", 7, [(7.25, -7.4), (8.55, -7.4), (8.55, -9.0), (11.85, -9.0), (11.85, -5.0), (11.0, -5.0),
                        (11.0, -4.5), (7.25, -4.5)]),
    ("PH", "SH", 5, [(1.0, -0.6), (2.1, -0.6), (2.1, -2.35), (4.9, -2.35), (4.9, -0.6), (5.15, -0.6),
                     (5.15, PAD_OUT), (-1.2, PAD_OUT), (-1.2, 1.45), (1.0, 1.45)]),
    ("SP", "SP", 8, [(5.35, -0.45), (11.0, -0.45), (11.0, 1.4), (5.35, 1.4)]),
]
# VBAT vias beside the HS drain: current to In2 / B.Cu, and heat to the bottom
CELL_VBAT_VIAS = [(u, v) for u in (-2.8, -3.8, -4.8) for v in (-1.4, -0.4, 0.6)] + \
    [(-0.9, -1.95), (0.1, -1.95)]
# thermal vias (0.6 / 0.3): a row along the LS drain, in the phase copper
# between the FETs and the wire pad.  1.3 mm pitch leaves 1.0 mm of copper
# between holes, and keeps webs between the clearance holes on In1 / In2.  Two
# more at the inner edge of the LS exposed pad, as for the HS above
CELL_PH_VIAS = [(TONGUE_U + 1.3 * (i - 2), 2.1) for i in range(5)] + [(3.2, -1.95), (4.4, -1.95)]
# ... and in the gap between the LS source pins and the shunt
CELL_SP_VIAS = [(6.855, 0.0), (6.855, 0.9)]
CELL_GND_VIAS = [(-4.8, -6.9), (-3.6, -6.9), (-2.4, -6.9), (-1.2, -6.9), (0.0, -6.9),
                 (9.15, -8.3), (10.1, -8.3), (11.05, -8.3), (9.25, -6.9), (10.2, -6.9), (11.15, -6.9), (11.35, -5.6)]
# B.Cu phase copper under the cell (the LS exposed-pad vias and the wire pad
# reach it): a second layer for the phase current
CELL_PH_BOTTOM = [(1.0, -1.3), (2.1, -1.3), (2.1, -2.45), (5.0, -2.45), (5.0, -1.3), (5.15, -1.3), (5.15, PAD_OUT), (-1.2, PAD_OUT), (-1.2, 1.45), (1.0, 1.45)]
# B.Cu copper of the LS source / shunt node: a heat spreader, reached by
# CELL_SP_VIAS only, so no current runs through it
CELL_SP_BOTTOM = [(5.75, -0.6), (11.0, -0.6), (11.0, 1.75), (5.75, 1.75)]
# start of each line in cell coordinates (after the local stubs)
LINE_START = {"GH": (1.45, -3.31), "SH": (2.65, -0.975), "GL": (5.8, -3.31),
              "SP": (6.77, -0.98), "SN": (7.73, -6.87)}
LINES = ("GH", "SH", "GL", "SP", "SN")
# heat-shrink slots beside each phase tongue: u ranges (0.5 mm from the phase
# copper, 1.0 mm wide), from the edge in to v = SLOT_V
CELL_SLOTS = [(-2.7, -1.7), (5.65, 6.65)]
SLOT_V = 2.1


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


# RP2350-Zero: 18 x 23.5 mm, turned 270 degrees (USB-C toward +x), its right
# edge 0.25 mm in from the board edge, its front edge behind CAN B
ZERO_X, ZERO_Y = W - 0.25 - 11.75, 11.75 + 9.0
ZERO_ROT = 270


def zero_pin(n):
    """Board position of module pin n (footprint pin xy turned 270 degrees)."""
    if n <= 9:
        fx, fy = -7.62, -10.16 + (n - 1) * 2.54
    elif n <= 14:
        fx, fy = -5.08 + (n - 10) * 2.54, 10.16
    else:
        fx, fy = 7.62, -10.16 + (23 - n) * 2.54
    return ZERO_X - fy, ZERO_Y + fx


# battery tongues on the right edge: (ref, pad centre y); pads 5 x 8 mm
BATT_PADS = (("J11", 38.5), ("J10", 49.4))   # 2.9 mm of board between the slots
BATT_W, BATT_L = 5.0, 8.0
BATT_X = W - 0.4 - BATT_L / 2


def slots():
    """Heat-shrink slots: (edge 'L' | 'R', y0, y1, depth from the edge)."""
    out = []
    for c in CELLS.values():
        for u0, u1 in CELL_SLOTS:
            out.append(("L", c["Y"] + u0, c["Y"] + u1, c["X"] - SLOT_V))
    for _, y in BATT_PADS:
        for y0 in (y - BATT_W / 2 - 1.5, y + BATT_W / 2 + 0.5):
            out.append(("R", y0, y0 + 1.0, BATT_L + 0.4 + 0.5))
    return out


def place_rest():
    put("U2", CX, CY, DRV_ROT)
    # charge pump and VM parts: the first revision's arrangement, turned with
    # the driver (in front of its right half, pins 1-5)
    put("C1", 31.18, 33.525, 270)
    put("C2", 29.0, 31.03, 270)
    put("C3", 27.28, 33.42, 90)         # 100 nF right at VM / VDRAIN (pins 4, 5)
    put("C4", 32.15, 30.65, 0)
    for ref, x, y, r in (("C6", 27.2, 14.4, 90), ("C5", 31.1, 20.75, 0)):
        put(ref, *T(x, y), r + DRV_ROT)
    put("U1", ZERO_X, ZERO_Y, ZERO_ROT)
    # front connectors, vertical, pin rows parallel to the front edge
    put("J7", 7.8, 2.55, 0)             # ENC, PH 6p
    put("J6", 23.6, 3.1, 0)             # 5 V in, XH 2p
    put("J4", 31.9, 2.55, 0)            # CAN A, PH 3p
    put("J5", 31.9, 8.15, 0)            # CAN B, right behind CAN A
    put("U4", 19.85, 10.79, 90)         # CAN transceiver: CANH/CANL to the front, TXD/RXD to the module
    put("C31", 19.95, 15.01, 180)
    put("JP1", 40.2, 8.1, 180)          # CAN termination
    put("R20", 40.15, 5.85, 0)
    put("D1", 25.95, 8.6, 0)            # 5 V in -> module 5 V
    put("C34", 43.75, 10.9, 180)         # 5 V bulk, by the module's 5V / GND pins
    put("C33", 40.2, 10.9, 0)           # 3V3 bulk, by the module's 3V3 / GND pins
    # under the module (on the header spacer): 0402 pull-ups next to their pins
    put("R10", 26.6, 18.2, 90)          # MISO pull-up (GP12)
    put("R11", zero_pin(18)[0], 25.9, 90)    # nFAULT (GP5)
    put("R12", zero_pin(19)[0], 25.9, 90)    # ENABLE (GP4)
    put("R13", zero_pin(23)[0], 25.9, 90)    # SDA (GP0)
    put("R14", zero_pin(22)[0], 25.9, 90)    # SCL (GP1)
    # VBAT sense divider: R15 by the VM copper behind the module, R16 / C32
    # under the module next to GP29
    put("R15", 35.25, 31.9, 90)
    gp29 = zero_pin(4)
    put("R16", gp29[0], gp29[1] + 2.5, 90)
    put("C32", gp29[0] - 1.25, gp29[1] + 2.5, 90)
    # EDF ESC header behind the module, signal pin under GP2
    gx = zero_pin(21)[0]
    put("J9", gx, 31.6, 90)             # pins along +x: 1 signal, 2 NC, 3 GND
    put("R21", 39.4, 25.9, 90)          # under the module, next to GP2
    put("R22", 40.6, 25.9, 90)
    # battery pads, bus capacitor, temperature sensor
    for ref, y in BATT_PADS:
        put(ref, BATT_X, y, 0)
    put("C7", 33.2, 53.0, 270)           # VBAT pad level with J10
    put("U3", 25.4, 51.5, 90)
    put("C30", 23.98, 47.25, 0)         # at U3 pin 8
    put("H1", HOLE_IN, HOLE_IN)
    put("H2", W - HOLE_IN, HOLE_IN)
    put("H3", HOLE_IN, H - HOLE_IN)
    put("H4", W - HOLE_IN, H - HOLE_IN)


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
    """W x H rectangle with rounded corners on Edge.Cuts, with the
    heat-shrink slots notched into the left and right edges (round ends)."""
    r = CORNER_R

    def item(shape):
        it = pcbnew.PCB_SHAPE(board)
        it.SetShape(shape)
        it.SetLayer(pcbnew.Edge_Cuts)
        it.SetWidth(pcbnew.FromMM(0.1))
        board.Add(it)
        return it

    def seg(a, b):
        s = item(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(mm(*a))
        s.SetEnd(mm(*b))

    def arc(a, m, b):
        s = item(pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(mm(*a), mm(*m), mm(*b))

    sl = slots()
    seg((r, 0), (W - r, 0))
    seg((W - r, H), (r, H))
    for side, x_edge in (("L", 0.0), ("R", W)):
        sgn = 1 if side == "L" else -1
        y = r
        for _, y0, y1, d in sorted(t for t in sl if t[0] == side):
            seg((x_edge, y), (x_edge, y0))
            xi = x_edge + sgn * (d - 0.5)           # centre of the round end
            seg((x_edge, y0), (xi, y0))
            arc((xi, y0), (xi + sgn * 0.5, (y0 + y1) / 2), (xi, y1))
            seg((xi, y1), (x_edge, y1))
            y = y1
        seg((x_edge, y), (x_edge, H - r))
    k = r * (1 - math.sqrt(0.5))
    for a, m, b in (((0, r), (k, k), (r, 0)), ((W - r, 0), (W - k, k), (W, r)),
                    ((W, H - r), (W - k, H - k), (W - r, H)), ((r, H), (k, H - k), (0, H - r))):
        arc(a, m, b)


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
            # SetField() makes visible text on the silkscreen: hide every field
            # but the reference and value (the first revision printed them)
            for fld in fp.GetFields():
                if not (fld.IsReference() or fld.IsValue()):
                    fld.SetVisible(False)
            # dense board: reference designators on the fab layer, not silk
            fp.Reference().SetLayer(pcbnew.F_Fab)
            if c["fp"].startswith("SolderPad"):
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
