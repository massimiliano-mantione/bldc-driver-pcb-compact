#!/usr/bin/env python3
"""Routing pass for the discrete board: copper zones, power stitching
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

Copper plan (4 layers), for the second placement (bar + short stem):
  F.Cu   per half bridge: VBAT (bridge 10 uF + HS drain), phase node (HS
         source + LS drain + phase pad), SP (LS source + shunt), shunt GND
         end with vias to In1; BATT+ -> fuse (VBAT_IN), fuse out and the
         bulk caps' pads; GND fill elsewhere (added after the DSN export).
  In1.Cu GND plane.
  In2.Cu VBAT plane under the power stage (rear band, stem, tongue up to
         the bulk caps); signal routing elsewhere.
  B.Cu   VBAT_IN run again; VBAT pour over the rear band and GND fill
         elsewhere, both around the routed tracks (added after the export).
The zones are rough shapes: the fill keeps clearance to other nets' pads.

For the export, the Power net class track width is cut to 0.2 mm (in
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

# Per-column zone outlines in column coordinates: x = COLS[i] + u,
# y = v + col_dy(i).  Motor 2 is a translated copy of motor 1, so one set of
# shapes fits all six columns.  Zones of different nets get different
# priorities, so where two outlines come close the higher one wins and the
# other keeps clearance.
COL_ZONES = (
    # key, net (format: m, phase), priority, outline
    ("SP", "/Motor %d/SP%s", 8, [(3.15, 26.45), (8.1, 26.45), (8.1, 29.6), (5.1, 29.6), (5.1, 28.5),
                                 (3.15, 28.5)]),
    ("GND", "GND", 7, [(4.6, 20.95), (8.0, 20.95), (8.0, 23.7), (4.6, 23.7)]),
    ("VBAT", "VBAT", 6, [(-0.15, 18.1), (1.65, 18.1), (1.65, 20.3), (3.5, 20.3), (3.5, 23.55),
                         (-0.15, 23.55)]),
    ("SH", "/Motor %d/SH%s", 5, [(-0.15, 23.75), (2.8, 23.75), (2.8, 24.75), (3.05, 24.75),
                                 (3.05, 28.6), (4.9, 28.6), (4.9, 34.6), (-0.15, 34.6)]),
)
COL_VBAT_VIAS = [(0.35, 21.4), (0.35, 22.3), (0.35, 23.2), (2.4, 20.4)]   # HS drain -> In2
COL_GND_VIAS = [(5.2, 23.1), (6.25, 23.1), (7.3, 23.1)]                  # shunt GND end -> In1
# small vias in the SP and SH zones: landing spots for the DRV8323 sense
# lines (SPx Kelvin to the shunt, SHx to the phase node), which come over on
# B.Cu because the VBAT zone sits between the driver and the bridge on F.Cu
COL_SENSE_VIAS = (("/Motor %d/SP%s", 6.6, 29.05), ("/Motor %d/SH%s", 3.95, 29.55))

# BATT+ (J301 pin 2, XT60 and XT30 holes) -> fuse pin 1, on F.Cu and B.Cu
VBAT_IN_RUN = [(11.3, 18.8), (18.6, 18.8), (18.6, 34.6), (13.6, 34.6), (13.6, 22.6), (11.3, 22.6)]
# fuse pin 2 (F302, VBAT) on F.Cu; its holes reach the In2 plane
FUSE_OUT = [(4.0, 28.2), (10.9, 28.2), (10.9, 34.6), (4.0, 34.6)]
# bulk caps C107 / C207: + pads on a VBAT zone, - pads on a GND zone, vias down
BULK_VBAT = [(41.6, 12.9), (45.8, 12.9), (45.8, 22.4), (41.6, 22.4)]
BULK_GND = [(47.1, 12.9), (51.2, 12.9), (51.2, 22.4), (47.1, 22.4)]
BULK_VBAT_VIAS = [(x, y) for y in (16.2, 17.6, 19.0) for x in (42.6, 44.8)]
BULK_GND_VIAS = [(x, y) for y in (16.2, 17.6, 19.0) for x in (48.0, 50.2)]
# In2 VBAT plane: the rear band (power zone), stepped into the stem, plus a
# tongue up to the bulk caps.  The rest of In2 routes signals.
_SY = L.H + L.STEM_L - 0.4
VBAT_BAND = [(4.5, 20.4), (35.6, 20.4), (35.6, 26.0), (41.6, 26.0), (41.6, 12.8), (45.8, 12.8),
             (45.8, 26.0), (52.6, 26.0), (52.6, 20.4), (69.3, 20.4), (69.3, 34.6), (52.6, 34.6),
             (52.6, _SY), (35.6, _SY), (35.6, 34.6), (4.5, 34.6)]
# B.Cu VBAT pour over the same band (added after routing space is taken)
VBAT_BAND_B = [(4.5, 24.0), (69.3, 24.0), (69.3, 34.6), (52.6, 34.6), (52.6, _SY), (35.6, _SY),
               (35.6, 34.6), (4.5, 34.6)]


def nets(board):
    return {str(n): ni for n, ni in board.GetNetsByName().items()}


def add_zone(board, net, layer, pts, prio, solid=False, name=""):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetAssignedPriority(prio)
    z.SetZoneName(name)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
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


def add_track(board, net, pts, width, layer=pcbnew.F_Cu):
    for a, b in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetLayer(layer)
        t.SetStart(L.mm(*a))
        t.SetEnd(L.mm(*b))
        t.SetWidth(pcbnew.FromMM(width))
        t.SetNet(net)
        t.SetLocked(True)
        board.Add(t)


def gate_stubs(board, i):
    """Pre-route both FETs' gate pins of column i out to a via on the
    shunt side, away from the phase zone: left to the router, the gate track
    could leave the HS FET downwards and cut its source pins off the zone.
    Column coordinates (u, v) as in COL_ZONES."""
    m, k = 1 + i // 3, i % 3
    hs, ls = ("Q%d%02d" % (m, 2 * k + 1)), ("Q%d%02d" % (m, 2 * k + 2))
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    for ref, path in ((hs, [(3.12, 24.15), (4.1, 24.15)]),
                      (ls, [(3.6, 26.12), (4.25, 26.12), (4.55, 25.82), (4.55, 25.55)])):
        pad = [p for p in fps[ref].Pads() if p.GetNumber() == "4"][0]
        pts = [col_xy(i, u, v) for u, v in path]
        got = (pcbnew.ToMM(pad.GetPosition().x) - L.ORIGIN[0], pcbnew.ToMM(pad.GetPosition().y) - L.ORIGIN[1])
        if abs(got[0] - pts[0][0]) > 0.02 or abs(got[1] - pts[0][1]) > 0.02:
            sys.exit("gate pin of %s at %.2f,%.2f, expected %.2f,%.2f: placement changed" % ((ref,) + got + pts[0]))
        add_track(board, pad.GetNet(), pts, 0.25)
        add_via(board, pad.GetNet(), *pts[-1], d=0.5, drill=0.3)


def col_xy(i, u, v):
    return L.COLS[i] + u, v + L.col_dy(i)


def prep(board):
    if list(board.Zones()) and any(not z.GetIsRuleArea() for z in board.Zones()) or len(board.GetTracks()):
        sys.exit("board already has zones or tracks: run gen_layout.py --force first")
    n = nets(board)
    F, B, IN1, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu
    outline = L.outline()

    for i in range(6):
        m, ph = 1 + i // 3, "ABC"[i % 3]
        for key, fmt, prio, shape in COL_ZONES:
            netname = fmt % (m, ph) if "%" in fmt else fmt
            add_zone(board, n[netname], F, [col_xy(i, u, v) for u, v in shape], prio,
                     solid=True, name="M%d %s %s" % (m, ph, key))
        for u, v in COL_VBAT_VIAS:
            add_via(board, n["VBAT"], *col_xy(i, u, v), d=0.8, drill=0.4)
        for u, v in COL_GND_VIAS:
            add_via(board, n["GND"], *col_xy(i, u, v), d=0.8, drill=0.4)
        gate_stubs(board, i)
        for fmt, u, v in COL_SENSE_VIAS:
            add_via(board, n[fmt % (m, ph)], *col_xy(i, u, v))

    for layer in (F, B):
        add_zone(board, n["/Power/VBAT_IN"], layer, VBAT_IN_RUN, 9, solid=True, name="BATT+ to fuse")
    add_zone(board, n["VBAT"], F, FUSE_OUT, 6, solid=True, name="fuse out")
    add_zone(board, n["VBAT"], F, BULK_VBAT, 6, solid=True, name="bulk +")
    add_zone(board, n["GND"], F, BULK_GND, 7, solid=True, name="bulk -")
    for x, y in BULK_VBAT_VIAS:
        add_via(board, n["VBAT"], x, y, d=0.8, drill=0.4)
    for x, y in BULK_GND_VIAS:
        add_via(board, n["GND"], x, y, d=0.8, drill=0.4)

    add_zone(board, n["GND"], IN1, outline, 0, name="GND plane")
    add_zone(board, n["VBAT"], IN2, VBAT_BAND, 2, solid=True, name="VBAT plane")

    # Export before the GND fills on the outer layers: Freerouting takes every
    # zone as solid copper, and those would leave it no room.
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    nc = board.GetDesignSettings().m_NetSettings.GetNetClassByName("Power")
    width = nc.GetTrackWidth()
    nc.SetTrackWidth(pcbnew.FromMM(0.2))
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
    # Freerouting takes a plane on a signal layer as copper other nets may
    # cross: forbid wires (not vias) of every net over the In2 VBAT plane, so
    # it stays whole.  VBAT needs no wires there: the plane connects it.
    pts = " ".join("%d %d" % (round((L.ORIGIN[0] + x) * 1000), round(-(L.ORIGIN[1] + y) * 1000))
                   for x, y in VBAT_BAND)
    dsn = dsn.replace("    (plane ", "    (wire_keepout (polygon In2.Cu 0  %s))\n    (plane " % pts, 1)
    open(DSN, "w").write(dsn)

    add_zone(board, n["VBAT"], B, VBAT_BAND_B, 1, name="VBAT bottom")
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
    # Freerouting gives some vias the default 0.5 mm pad with the Power
    # class's 0.4 mm drill: keep a 0.1 mm annular ring
    for t in board.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T and t.GetWidth(pcbnew.F_Cu) - t.GetDrillValue() < pcbnew.FromMM(0.2):
            t.SetDrill(t.GetWidth(pcbnew.F_Cu) - pcbnew.FromMM(0.2))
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
