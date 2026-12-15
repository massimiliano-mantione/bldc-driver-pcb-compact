#!/usr/bin/env python3
"""First routing pass for the discrete board: copper zones, power stitching
and a Freerouting round trip.

Runs under KiCad's Python (needs pcbnew):

    tools/kicad-cli-bwrap.sh --python tools/route_board.py prep
        adds the zones and stitching vias to the placed board (from
        gen_layout.py), fills the zones, saves the board and exports
        discrete/build/route.dsn for Freerouting;
    build/fr-sandbox.sh -de route.dsn -do route.ses -mp 40
        (or Freerouting's GUI) routes the rest;
    tools/kicad-cli-bwrap.sh --python tools/route_board.py import
        reads discrete/build/route.ses, refills the zones and saves.

`prep` expects a board with no zones or tracks yet (run gen_layout.py --force
first); it refuses otherwise.

Copper plan (4 layers):
  F.Cu   per half bridge: VBAT (bridge 10 uF + HS drain), phase node (HS
         source + LS drain + phase pad), SP (LS source + shunt); the BATT+ ->
         fuse run (VBAT_IN) and fuse pin 2 -> C301 (VBAT); GND fill elsewhere
         (added after the DSN export, see prep()).
  In1.Cu GND plane.
  In2.Cu VBAT plane under the power stage (bottom band of the bar); signal
         routing (and +3V3, as tracks) elsewhere.
  B.Cu   VBAT_IN run again (it carries the battery current); GND fill.
The zones are rough shapes: the fill keeps clearance to other nets' pads.

For the export, the Power net class track width is cut to 0.25 mm (in
memory only; the project file keeps 2 mm): the zones carry the current, the
router only makes the remaining thin connections (DRV8323 SH/SP pins and
the like).

Coordinates are relative to the bar's top-left corner, as in gen_layout.py.
"""

import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_layout as L  # noqa: E402

BUILD = os.path.join(L.ROOT, "discrete", "build")
DSN = os.path.join(BUILD, "route.dsn")
SES = os.path.join(BUILD, "route.ses")

COLUMNS = (0.2, 10.3, 20.4)          # half-bridge column x0, as in gen_layout

# Per-column zone outlines in column coordinates u (motor 1: u = x - x0 + 0.2;
# motor 2: u = W - x - x0 + 0.2, i.e. mirrored).  Motor 2's FETs are turned,
# not mirrored, so their gate pins sit on the other side: own shapes.
M1 = {
    "VBAT": [(0.45, 17.9), (2.2, 17.9), (2.2, 20.5), (4.3, 20.5), (4.3, 23.5), (0.45, 23.5)],
    "SH": [(0.45, 23.72), (3.35, 23.72), (3.35, 25.6), (3.65, 25.6), (3.65, 30.3),
           (5.35, 30.3), (5.35, 34.6), (0.45, 34.6)],
    "SP": [(3.75, 26.5), (9.45, 26.5), (9.45, 28.7), (3.75, 28.7)],
}
M2 = {
    "VBAT": [(3.5, 17.9), (5.05, 17.9), (5.05, 23.5), (0.45, 23.5), (0.45, 20.5), (3.5, 20.5)],
    "SH": [(2.2, 23.72), (4.2, 23.72), (4.2, 25.55), (3.65, 25.55), (3.65, 30.3),
           (5.35, 30.3), (5.35, 34.6), (0.45, 34.6), (0.45, 25.1), (2.2, 25.1)],
    "SP": [(3.75, 25.8), (5.6, 25.8), (5.6, 26.85), (9.45, 26.85), (9.45, 28.7),
           (5.0, 28.7), (5.0, 27.72), (3.75, 27.72)],
}
VBAT_VIAS = [(0.95, 21.3), (0.95, 22.2), (0.95, 23.1)]       # column VBAT -> In2
GND_VIAS = [(6.3, 20.6), (7.5, 20.6)]                        # shunt GND end -> In1

# BATT+ pad -> fuse pin 1 (F.Cu and B.Cu), avoiding the zip-tie slot and H303
VBAT_IN_RUN = [(30.5, 36.5), (36.4, 36.5), (36.4, 34.6), (38.6, 34.6), (38.6, 27.6),
               (41.5, 27.6), (41.5, 37.9), (34.8, 37.9), (34.8, 40.7), (30.5, 40.7)]
# fuse pin 2 -> C301 + (F.Cu)
VBAT_CENTRE = [(46.3, 21.0), (51.6, 21.0), (51.6, 34.0), (48.3, 34.0), (48.3, 24.0), (46.3, 24.0)]
CENTRE_VBAT_VIAS = [(49.1, 25.0), (50.3, 25.0), (49.1, 26.3), (50.3, 26.3)]
CENTRE_GND_VIAS = [(40.0, 24.6), (41.2, 24.6), (42.4, 24.6)]  # C301 - -> In1
# In2: VBAT plane under the power stage
VBAT_BAND = [(0.45, 16.6), (89.55, 16.6), (89.55, 34.6), (0.45, 34.6)]


def nets(board):
    return {str(n): ni for n, ni in board.GetNetsByName().items()}


def add_zone(board, net, layer, pts, prio, solid=False, name=""):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetAssignedPriority(prio)
    z.SetZoneName(name)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetMinThickness(pcbnew.FromMM(0.2))
    z.SetThermalReliefGap(pcbnew.FromMM(0.3))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.5))
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(L.mm(x, y))
    board.Add(z)
    return z


def add_via(board, net, x, y, d=0.6, drill=0.3):
    v = pcbnew.PCB_VIA(board)
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetPosition(L.mm(x, y))
    v.SetWidth(pcbnew.FromMM(d))
    v.SetDrill(pcbnew.FromMM(drill))
    v.SetNet(net)
    v.SetLocked(True)
    board.Add(v)


def col_xy(m, x0, u, y):
    x = u + x0 - 0.2
    return (x if m == 1 else L.W - x), y


# Zone shapes above are for the first placement (T shape, RP2350B in the
# stem).  The second placement (gen_layout.py: bar + short stem, 8.4 mm
# columns, motor 2 translated) needs new ones.
LAYOUT_VERSION = 1


def prep(board):
    if LAYOUT_VERSION != 2:
        sys.exit("route_board.py: zone shapes are for the first placement; redo them for the "
                 "current gen_layout.py before running prep")
    if list(board.Zones()) and any(not z.GetIsRuleArea() for z in board.Zones()) or len(board.GetTracks()):
        sys.exit("board already has zones or tracks: run gen_layout.py --force first")
    n = nets(board)
    F, B, IN1, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu
    outline = L.outline()

    for m, shapes in ((1, M1), (2, M2)):
        for i, x0 in enumerate(COLUMNS):
            ph = "ABC"[i]
            for key, netname in (("VBAT", "VBAT"), ("SH", "/Motor %d/SH%s" % (m, ph)),
                                 ("SP", "/Motor %d/SP%s" % (m, ph))):
                pts = [col_xy(m, x0, u, y) for u, y in shapes[key]]
                add_zone(board, n[netname], F, pts, 5, solid=True, name="M%d %s %s" % (m, ph, key))
            for u, y in VBAT_VIAS:
                add_via(board, n["VBAT"], *col_xy(m, x0, u, y), d=0.8, drill=0.4)
            for u, y in GND_VIAS:
                add_via(board, n["GND"], *col_xy(m, x0, u, y))

    for layer in (F, B):
        add_zone(board, n["/Power/VBAT_IN"], layer, VBAT_IN_RUN, 5, solid=True, name="BATT+ to fuse")
    add_zone(board, n["VBAT"], F, VBAT_CENTRE, 5, solid=True, name="fuse to C301")
    for x, y in CENTRE_VBAT_VIAS:
        add_via(board, n["VBAT"], x, y, d=0.8, drill=0.4)
    for x, y in CENTRE_GND_VIAS:
        add_via(board, n["GND"], x, y, d=0.8, drill=0.4)

    add_zone(board, n["GND"], IN1, outline, 0, name="GND plane")
    add_zone(board, n["VBAT"], IN2, VBAT_BAND, 2, solid=True, name="VBAT plane")

    # Export before the GND fills on the outer layers: Freerouting takes every
    # zone as solid copper, and those would leave it no room.
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    nc = board.GetDesignSettings().m_NetSettings.GetNetClassByName("Power")
    width = nc.GetTrackWidth()
    nc.SetTrackWidth(pcbnew.FromMM(0.25))
    try:
        ok = pcbnew.ExportSpecctraDSN(board, DSN)
    except TypeError:
        ok = pcbnew.ExportSpecctraDSN(DSN)
    nc.SetTrackWidth(width)
    # In1 is the GND plane: Freerouting must only drop vias to it, not route
    # signals across it.  In2 stays a routing layer around the VBAT plane.
    dsn = open(DSN).read()
    for layer in ("In1.Cu",):
        dsn = dsn.replace("(layer %s\n      (type signal)" % layer, "(layer %s\n      (type power)" % layer)
    open(DSN, "w").write(dsn)

    add_zone(board, n["GND"], F, outline, 0, name="GND top")
    add_zone(board, n["GND"], B, outline, 0, name="GND bottom")
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(L.BOARD)
    print("zones and stitching added, board saved; DSN export to %s: %s" % (os.path.relpath(DSN, L.ROOT), ok))


def do_import(board):
    try:
        ok = pcbnew.ImportSpecctraSES(board, SES)
    except TypeError:
        ok = pcbnew.ImportSpecctraSES(SES)
    if not ok:
        sys.exit("SES import failed: " + SES)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(L.BOARD)
    print("imported %s: %d tracks/vias, zones refilled, board saved"
          % (os.path.relpath(SES, L.ROOT), len(board.GetTracks())))


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("prep", "import"):
        sys.exit(__doc__)
    board = pcbnew.LoadBoard(L.BOARD)
    (prep if sys.argv[1] == "prep" else do_import)(board)


if __name__ == "__main__":
    main()
