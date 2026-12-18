#!/usr/bin/env python3
"""Routing pass for the Core2350B board (bldc_dual_driver.kicad_pcb).

Same flow as route_board.py (which this reuses: column zone shapes, gate
stubs, DSN export tweaks, local-first routing), with the geometry of the core
placement.  Runs under KiCad's Python:

    tools/kicad-cli-bwrap.sh --python tools/gen_layout_core.py --force
    tools/kicad-cli-bwrap.sh --python tools/route_core.py prep
    tools/kicad-cli-bwrap.sh --python tools/route_core.py local
    FR_BUILD=build build/fr-sandbox.sh -de route_local.dsn -do route_local.ses $FR_FLAGS
    tools/kicad-cli-bwrap.sh --python tools/route_core.py import-local
    FR_BUILD=build build/fr-sandbox.sh -de route.dsn -do route.ses $FR_FLAGS
    tools/kicad-cli-bwrap.sh --python tools/route_core.py import

(FR_FLAGS: see route_board.py.)  Files go to build/ (route*.dsn / .ses).

Copper plan, as in the discrete board's second placement:
  F.Cu   per half bridge: VBAT, phase node, SP, shunt GND end; BATT+ -> fuse
         run, fuse out -> C301; GND fill elsewhere (after the DSN export).
  In1    GND plane.
  In2    VBAT plane over the back band, with a tongue up to the fuse's
         output pins; signal routing elsewhere.
  B.Cu   BATT+ run again; VBAT pour in the back band, GND fill elsewhere.
"""

import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_layout as gl  # noqa: E402
import gen_layout_core as C  # noqa: E402
import route_board as R  # noqa: E402


class Geo:
    """Stands in for gen_layout inside route_board."""
    ROOT = C.ROOT
    BOARD = C.BOARD
    ORIGIN = gl.ORIGIN
    H = C.H
    STEM_L = 0.0
    COLS = [C.X1 + i * C.PITCH for i in range(3)] + [C.X2 + i * C.PITCH for i in range(3)]
    mm = staticmethod(gl.mm)

    @staticmethod
    def col_dy(i):
        return C.H - 35.0          # the column shapes are in the 35 mm-deep bar's y

    @staticmethod
    def outline():
        return [(0, 0), (C.W, 0), (C.W, C.H), (0, C.H)]


R.L = Geo
R.BUILD = os.path.join(C.ROOT, "build")
R.DSN = os.path.join(R.BUILD, "route.dsn")
R.SES = os.path.join(R.BUILD, "route.ses")
R.DSN_LOCAL = os.path.join(R.BUILD, "route_local.dsn")
R.SES_LOCAL = os.path.join(R.BUILD, "route_local.ses")

XL, XR = C.X1 - 2.5, C.X2 + 3 * C.PITCH - 0.1       # back band, left / right
YT = C.H - 14.6                                      # band top (In2)
R.VBAT_BAND_B = [(XL, C.H - 11.0), (XR, C.H - 11.0), (XR, C.H - 0.4), (XL, C.H - 0.4)]


def pad_xy(board, ref, num):
    fp = board.FindFootprintByReference(ref)
    return [(pcbnew.ToMM(p.GetPosition().x) - gl.ORIGIN[0], pcbnew.ToMM(p.GetPosition().y) - gl.ORIGIN[1])
            for p in fp.Pads() if p.GetNumber() == num]


def rect(pts, m):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs) - m, max(xs) + m, min(ys) - m, max(ys) + m
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def prep(board):
    if any(not z.GetIsRuleArea() for z in board.Zones()) or len(board.GetTracks()):
        sys.exit("board already has zones or tracks: run gen_layout_core.py --force first")
    n = R.nets(board)
    F, B, IN1, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu
    for i in range(6):
        m, ph = 1 + i // 3, "ABC"[i % 3]
        for key, fmt, prio, shape in R.COL_ZONES:
            name = fmt % (m, ph) if "%" in fmt else fmt
            R.add_zone(board, n[name], F, [R.col_xy(i, u, v) for u, v in shape], prio,
                       solid=True, name="M%d %s %s" % (m, ph, key))
        for u, v in R.COL_VBAT_VIAS:
            R.add_via(board, n["VBAT"], *R.col_xy(i, u, v), d=0.8, drill=0.4)
        for u, v in R.COL_GND_VIAS:
            R.add_via(board, n["GND"], *R.col_xy(i, u, v), d=0.8, drill=0.4)
        R.gate_stubs(board, i)
        for fmt, u, v in R.COL_SENSE_VIAS:
            R.add_via(board, n[fmt % (m, ph)], *R.col_xy(i, u, v))

    # BATT+ (XT60 pin 2) -> both fuse pin 1 holes, on F.Cu and B.Cu
    run = rect(pad_xy(board, "J301", "2") + pad_xy(board, "F302", "1"), 1.5)
    for layer in (F, B):
        R.add_zone(board, n["/Power/VBAT_IN"], layer, run, 9, solid=True, name="BATT+ to fuse")
    # fuse pin 2 -> C301 + (F.Cu); the fuse holes reach the In2 tongue
    out = rect(pad_xy(board, "F302", "2") + pad_xy(board, "C301", "1"), 1.5)
    R.add_zone(board, n["VBAT"], F, out, 6, solid=True, name="fuse out")
    p2 = pad_xy(board, "F302", "2")
    tx0, tx1 = min(x for x, _ in p2) - 1.8, max(x for x, _ in p2) + 1.8
    ty0 = min(y for _, y in p2) - 1.6
    band = [(XL, YT), (tx0, YT), (tx0, ty0), (tx1, ty0), (tx1, YT), (XR, YT),
            (XR, C.H - 0.4), (XL, C.H - 0.4)]
    R.VBAT_BAND[:] = band
    # a few vias from the fuse-out zone to the tongue
    for x, y in p2:
        pass
    for dx in (-0.8, 0.8):
        for y in (ty0 + 0.6, ty0 + 1.8):
            R.add_via(board, n["VBAT"], tx0 + 1.8 + dx + 0.0, y, d=0.8, drill=0.4)

    R.add_zone(board, n["GND"], IN1, Geo.outline(), 0, name="GND plane")
    R.add_zone(board, n["VBAT"], IN2, band, 2, solid=True, name="VBAT plane")
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    ok = R.export_dsn(board)
    R.add_outer_fills(board)
    board.Save(Geo.BOARD)
    print("zones and stitching added, board saved; DSN export: %s" % ok)


def do_import_local(board):
    R.import_ses(board, R.SES_LOCAL)
    for t in board.GetTracks():
        t.SetLocked(True)
    board.Save(Geo.BOARD)
    print("local routes imported and locked: %d tracks/vias" % len(board.GetTracks()))
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), "reexport"])


def do_reexport(board):
    """route.dsn from the board with the local routes, without the outer
    fills (Freerouting takes zones as solid copper).  The board is not saved,
    so the fills stay in the file."""
    nc = R.power_class(board)
    for z in list(board.Zones()):
        if z.GetZoneName() in R.OUTER_FILLS:
            board.Remove(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    print("DSN export: %s" % R.export_dsn(board, nc))


def rebuild_band(board):
    """VBAT_BAND for the DSN export in a fresh process: same polygon as prep."""
    p2 = pad_xy(board, "F302", "2")
    tx0, tx1 = min(x for x, _ in p2) - 1.8, max(x for x, _ in p2) + 1.8
    ty0 = min(y for _, y in p2) - 1.6
    R.VBAT_BAND[:] = [(XL, YT), (tx0, YT), (tx0, ty0), (tx1, ty0), (tx1, YT), (XR, YT),
                      (XR, C.H - 0.4), (XL, C.H - 0.4)]


def main():
    cmds = {"prep": prep, "import-local": do_import_local, "reexport": do_reexport, "import": R.do_import}
    if len(sys.argv) != 2 or (sys.argv[1] not in cmds and sys.argv[1] != "local"):
        sys.exit(__doc__)
    board = pcbnew.LoadBoard(Geo.BOARD)
    if sys.argv[1] != "prep":
        rebuild_band(board)
    if sys.argv[1] == "local":
        return R.make_local_dsn()
    cmds[sys.argv[1]](board)


if __name__ == "__main__":
    main()
