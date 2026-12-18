#!/usr/bin/env python3
"""Placement of the discrete board (discrete/bldc_dual_driver_discrete.kicad_pcb).

Runs under KiCad's Python (needs the pcbnew module):

    tools/kicad-cli-bwrap.sh --python tools/gen_layout.py [--force]
    # or, with a native KiCad:  python3 tools/gen_layout.py [--force]

It reads the netlist written by tools/validate.sh
(discrete/build/bldc_dual_driver_discrete.net), loads every footprint from
lib/bldc_dual_driver.pretty, gives each its nets and its schematic link
(symbol path, so "Update PCB from Schematic" matches them), places it from the
table below (top side, or flipped to the bottom), and draws the board outline.
No tracks or zones.

The board is a starting point for hand layout: once you edit it in KiCad, do
not run this again (it refuses to overwrite an existing board without --force).

Shape: a 90 x 35 mm bar with a short, narrow stem at the middle of the rear
edge.  Names: "forward" is the top edge (y = 0, the connectors), "rear" the
bottom edge, "left" / "right" as seen from the top.  Zones:
  left    power: battery connector (XT60 / XT30 / wires) and fuse holder on
          the bottom side, power switch and 5 V buck on the top;
  rear    the six half bridges along the rear edge (phase wire pads on the
          edge); the stem holds the two middle columns, so the edge (and the
          bridge band) steps back there and the middle gets deeper;
  middle  forward of the bridges: the two DRV8323S, the bus electrolytics,
          the LM75Bs, CAN;
  right   the RP2350B with its flash, crystal, core regulator and 3.3 V LDO;
  forward the connectors: ENC1, CAN A/B, 5 V out, PROG (facing out), ENC2.
Motor 2 is motor 1 moved right by three columns (not mirrored), so both
DRV8323S see their phases A, B, C in the same order, left to right.

Board coordinates in this file are relative to the bar's top-left corner
(ORIGIN), x right, y down (rear), in mm; rotations in degrees,
counter-clockwise.
"""

import argparse
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sexp import find, find_all, parse  # noqa: E402

LIB = "bldc_dual_driver"
NETLIST = os.path.join(ROOT, "discrete", "build", "bldc_dual_driver_discrete.net")
BOARD = os.path.join(ROOT, "discrete", "bldc_dual_driver_discrete.kicad_pcb")

ORIGIN = (100.0, 100.0)
W, H = 90.0, 35.0              # bar
PITCH = 8.4                    # half-bridge column pitch (FET 4.3 + shunt 3.9 courtyards)
COL0 = 19.0                    # left edge of motor 1 phase A (clear of the battery pins)
COLS = [COL0 + i * PITCH for i in range(6)]   # M1 A, B, C, M2 A, B, C
STEM_L = 8.0                   # stem: holds M1 C and M2 A, moved back by STEM_L
SX0, SX1 = COLS[2] - 0.5, COLS[4] - 0.2 + 0.5  # stem side edges
CORNER_R = 1.0                 # outline corner radius

PLACE = {}                     # ref -> (x, y, rot, bottom)


def put(ref, x, y, rot=0, bottom=False):
    PLACE[ref] = (x, y, rot % 360, bottom)


def col_dy(i):
    """Rearward shift of column i (the stem columns sit STEM_L further back)."""
    return STEM_L if i in (2, 3) else 0.0


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------

DRV_DX, DRV_DY = 33.05, 11.8    # DRV8323S of motor 1; motor 2 is 3 columns right


def place_motor(m):
    """Motor m: three half-bridge columns, the DRV8323S and its parts.
    Column, forward to rear: the two gate resistors (next to the driver), the
    10 uF + 100 nF bridge capacitors, the high-side FET (drain forward, to
    VBAT), the low-side FET (drain = phase towards the outer side, source
    into the shunt), the phase wire pad on the rear edge.  The shunt stands
    beside the two FETs: SP at the rear next to the LS source, GND forward
    with the Kelvin net tie."""
    def ref(prefix, n):
        return "%s%d%02d" % (prefix, m, n)

    for i in range(3):                                   # phases A, B, C
        c = 3 * (m - 1) + i
        x0, dy = COLS[c], col_dy(c)
        hs, ls = 1 + 2 * i, 2 + 2 * i
        put(ref("R", hs), x0 + 1.0, 17.4 + dy, 0)        # HS gate resistor
        put(ref("R", ls), x0 + 3.1, 17.4 + dy, 0)        # LS gate resistor
        put(ref("C", 21 + 2 * i), x0 + 2.4, 19.1 + dy, 0)    # 10 uF 1206 VBAT-GND
        put(ref("C", 20 + 2 * i), x0 + 6.4, 19.1 + dy, 0)    # 100 nF VBAT-GND
        put(ref("Q", hs), x0 + 2.15, 22.7 + dy, 90)
        put(ref("Q", ls), x0 + 2.15, 27.1 + dy, 180)
        put(ref("RS", 1 + i), x0 + 6.25, 24.7 + dy, 90)
        put(ref("NT", 1 + i), x0 + 6.25, 20.35 + dy, 0)
        put(ref("J", 1 + i), x0 + 2.6, 32.55 + dy, 0)
    dx, dy = DRV_DX + (3 * PITCH + 1.0) * (m - 1), DRV_DY   # +1.0: room in the middle
    put(ref("U", 1), dx, dy, 0)
    put(ref("C", 1), dx - 4.7, dy - 2.0, 90)     # CPH-CPL
    put(ref("C", 2), dx - 6.3, dy - 2.0, 90)     # VCP
    put(ref("C", 3), dx - 4.7, dy + 1.8, 90)     # VM 100 nF
    put(ref("C", 4), dx - 6.9, dy + 1.9, 90)     # VM 10 uF (1206)
    put(ref("C", 6), dx - 1.6, dy - 4.6, 0)      # DVDD
    put(ref("C", 5), dx + 1.4, dy - 4.6, 0)      # +3V3
    # Kelvin filters, in a row 5.6 mm behind the driver centre: the 2 mm
    # strip between it and the bottom pins is left for their fan-out vias.
    # The row sits between the gate resistors of the column under the driver
    # (left) and the next ones; motor 2 has room for two, its C filter
    # stands at the driver's lower-right corner.
    if m == 1:
        put(ref("C", 10), dx - 0.65, dy + 5.6, 0)
        put(ref("C", 11), dx + 1.2, dy + 5.6, 0)
        put(ref("C", 12), dx + 3.05, dy + 5.6, 0)
    else:
        put(ref("C", 10), dx - 1.65, dy + 5.6, 0)
        put(ref("C", 11), dx + 0.25, dy + 5.6, 0)
        put(ref("C", 12), dx + 3.75, dy + 4.15, 90)
    put("R2" if m == 1 else "R3", dx + 4.4, dy - 2.0, 90)   # nFAULT pull-up
    # LM75B beside the driver, in front of the outer bridge column
    tx = 22.1 if m == 1 else 66.9
    put(ref("U", 2), tx, 12.8, 90)
    put(ref("C", 30), tx, 8.2, 0)
    # bus electrolytic in the middle, between the drivers, in front of the stem
    put(ref("C", 7), 46.4, 14.05 if m == 1 else 21.3, 0)


def place_left():
    """Power zone.  Bottom side: battery connector J301 (mating face on the
    left edge; pad 1 '-' forward, pad 2 '+' rearward) and fuse holder F302
    along the rear edge.  Top side: PSU switch on the left edge, the 5 V buck
    and the PSU input parts."""
    put("J301", BATT_X, BATT_Y, 270, bottom=True)
    put("F302", FUSE_X, FUSE_Y, 0, bottom=True)     # flipped: pin 1 right (near BATT+), pin 2 left
    put("SW301", 5.65, SW_Y, 270)                    # front face on the left edge, lever out
    # 5 V buck between the battery holes (forward of the switch): U301 with
    # its input caps on the left, BST cap and inductor on the right
    put("U301", 6.2, 14.6, 0)                        # 1 FB 2 EN 3 VIN | 4 GND 5 SW 6 BST
    put("C305", 3.15, 15.8, 90)
    put("C306", 1.3, 15.8, 90)
    put("C303", 4.0, 18.8, 0)
    put("C307", 9.0, 14.1, 90)
    put("L301", 9.05, 18.6, 0)
    put("C308", 10.45, 13.6, 90)
    put("C309", 9.0, 21.9, 0)
    # PSU input diode, between the battery '+' and the fuse: switch pin 1 (VSW)
    # -> anode (forward), cathode (VPSU) -> back to C303 and the buck
    put("D301", 12.2, 28.9, 270)


def place_forward():
    """Connectors on the forward edge, left to right: ENC1 (J3), CAN A (J1),
    CAN transceiver, CAN B (J2), 5 V out (J302), PROG (J401), ENC2 (J4).
    The encoder connectors open rearward (into the board), with a no-parts
    area behind them for the plug and its cable; the others open forward."""
    put("J3", ENC1_X, 3.4, 0)
    put("J1", 21.5, 3.4, 180)
    put("U2", 29.8, 3.0, 0)
    put("C3", 28.6, 6.2, 0)
    put("J2", 37.8, 3.4, 180)
    put("J302", 46.8, 5.0, 180)
    # 5 V out protection right behind it, beside the bus electrolytics
    put("D303", 39.75, 14.0, 90)
    put("F301", 39.75, 20.0, 90)
    put("JP1", 53.2, 2.2, 90)                        # CAN termination (any node on the bus)
    put("R8", 55.2, 2.2, 90)
    put("J401", PROG_X, 3.4, 180)                    # opening out of the forward edge
    put("J4", ENC2_X, 3.4, 0)


def place_right():
    """RP2350B zone.  U401 is turned so the QSPI / USB / core regulator side
    faces the right edge, GPIO16-21 face forward, GPIO22-32 face the drivers
    and GPIO33-47 (SPI1, I2C, ADC) face the rear."""
    ux, uy = 78.5, 22.4
    put("U401", ux, uy, 270)
    for i, c in enumerate(["C401", "C402", "C403", "C404", "C405"]):
        put(c, ux - 4.0 + 2.0 * i, uy - 6.5, 0)
    for i, c in enumerate(["C406", "C407", "C408", "C409", "C410", "C411"]):
        put(c, ux - 5.0 + 2.0 * i, uy + 6.5, 0)
    for i, c in enumerate(["C412", "C413", "C414"]):
        put(c, 71.1, 17.4 + 1.2 * i, 0)
    # flash at the right edge, by the QSPI pins (right side, forward half)
    put("U402", 87.0, 18.0, 90)
    put("C420", 86.0, 12.4, 0)
    put("R407", 88.2, 12.4, 0)                       # BOOT 1k on QSPI_SS
    # USB 27R (USB pins: right side, middle), core regulator (right side, rear)
    put("R401", 85.1, 23.4, 0)
    put("R402", 85.1, 24.6, 0)
    put("L401", 88.6, 25.0, 90)
    put("C416", 86.8, 25.0, 90)
    put("C415", 85.7, 27.6, 0)
    put("C417", 89.0, 28.2, 90)
    put("R405", 85.7, 29.0, 0)
    # crystal on the driver side, by XIN / XOUT
    put("Y401", 71.1, 24.4, 90)
    put("C418", 71.1, 21.3, 0)
    put("C419", 71.1, 27.5, 0)
    put("R406", 71.1, 28.7, 0)
    # forward of the RP2350B: VBUS diode (from J401), RUN pull-up and filter,
    # DRV SDO pull-up, enable / CAL pull-downs, I2C pull-ups, 3V3 bulk
    put("D401", 70.8, 13.6, 90)
    put("R409", 72.5, 13.4, 90)
    put("C423", 73.55, 13.4, 90)
    for i, r in enumerate(("R1", "R4", "R5", "R6", "R7")):
        put(r, 74.6 + 1.2 * i, 13.4, 90)
    put("C1", 80.8, 13.4, 90)
    put("C2", 82.7, 13.4, 90)
    # rear: 3.3 V LDO (fed from VBUS: D302 from the buck, D401 from USB) and
    # the VBAT sense divider (VPSU from the PSU, out to GP47 on the rear side)
    put("C421", 70.5, 32.4, 90)
    put("U403", 73.65, 32.4, 0)
    put("C422", 76.8, 32.4, 90)
    put("D302", 79.05, 32.4, 90)
    put("R301", 80.85, 32.4, 90)
    put("R302", 82.05, 32.4, 90)
    put("C304", 83.25, 32.4, 90)


def place_holes():
    put("H301", 2.8, 2.8)
    put("H302", W - 2.8, 2.8)
    put("H303", W - 2.8, H - 2.8)
    # no hole at the rear-left corner: the fuse holder is under it


# Battery connector and fuse (bottom side), PSU switch (top side), see place_left()
BATT_X, BATT_Y = 16.35, 14.5      # XT60 pin 1 ('-'); '+' is 7.2 mm rearward
SW_Y = 25.1                       # switch middle pin (left edge, its legs clear of the battery pegs)
FUSE_X, FUSE_Y = 16.4, 29.9       # fuse pin 1 (bottom side, flipped: pin 2 9.92 mm to the left)
ENC1_X, ENC2_X = 11.4, 78.6       # encoder connectors on the forward edge
PROG_X = 64.6                     # J401 programming connector
PLUG_DEPTH = 4.75                 # room behind an encoder connector for the plug and its cable


def keepouts():
    """Rule areas (x0, y0, x1, y1, name): no footprints behind the encoder
    connectors, where the plug and its cable go."""
    out = []
    for x, name in ((ENC1_X, "J3 plug"), (ENC2_X, "J4 plug")):
        out.append((x - 4.8, 6.65, x + 4.8, 6.65 + PLUG_DEPTH, name))
    return out


def tie_slots():
    """No zip-tie slots on this board: the battery holes are surrounded by the
    PSU.  Use the XT60 / XT30, or glue / adhesive heat-shrink on wire joints."""
    return []


def build_placement():
    place_motor(1)
    place_motor(2)
    place_left()
    place_forward()
    place_right()
    place_holes()


# ---------------------------------------------------------------------------
# Board writer
# ---------------------------------------------------------------------------

def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def outline():
    """Bar with the stem at the rear, clockwise from the top-left corner (relative coords)."""
    s0, s1, sb = SX0, SX1, H + STEM_L
    return [(0, 0), (W, 0), (W, H), (s1, H), (s1, sb), (s0, sb), (s0, H), (0, H)]


def add_outline(board):
    pts = outline()
    n = len(pts)
    r = CORNER_R
    # convex corners get a rounded edge; the two inner corners stay sharp
    convex = [True, True, True, False, True, True, False, True]
    trimmed = []
    for i, (x, y) in enumerate(pts):
        px, py = pts[i - 1]
        nx, ny = pts[(i + 1) % n]
        if convex[i]:
            a = (x + r * sgn(px - x), y + r * sgn(py - y))
            b = (x + r * sgn(nx - x), y + r * sgn(ny - y))
            trimmed.append((a, (x, y), b))
        else:
            trimmed.append(((x, y), (x, y), (x, y)))
    for i in range(n):
        a, c, b = trimmed[i]
        if a != b:
            arc = pcbnew.PCB_SHAPE(board)
            arc.SetShape(pcbnew.SHAPE_T_ARC)
            mid = (c[0] + (a[0] + b[0] - 2 * c[0]) * 0.2929, c[1] + (a[1] + b[1] - 2 * c[1]) * 0.2929)
            arc.SetArcGeometry(mm(*a), mm(*mid), mm(*b))
            arc.SetLayer(pcbnew.Edge_Cuts)
            arc.SetWidth(pcbnew.FromMM(0.1))
            board.Add(arc)
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(mm(*b))
        seg.SetEnd(mm(*trimmed[(i + 1) % n][0]))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(pcbnew.FromMM(0.1))
        board.Add(seg)


def edge_item(board, shape):
    item = pcbnew.PCB_SHAPE(board)
    item.SetShape(shape)
    item.SetLayer(pcbnew.Edge_Cuts)
    item.SetWidth(pcbnew.FromMM(0.1))
    board.Add(item)
    return item


def add_slot(board, cx, cy, sx, sy):
    """Oval cutout on Edge.Cuts, sx x sy mm."""
    if sx > sy:                      # long side along x: draw it turned
        r = sy / 2
        x0, x1 = cx - sx / 2 + r, cx + sx / 2 - r
        for y in (cy - r, cy + r):
            seg = edge_item(board, pcbnew.SHAPE_T_SEGMENT)
            seg.SetStart(mm(x0, y))
            seg.SetEnd(mm(x1, y))
        for xc, sign in ((x0, -1), (x1, 1)):
            arc = edge_item(board, pcbnew.SHAPE_T_ARC)
            arc.SetArcGeometry(mm(xc, cy - r), mm(xc + sign * r, cy), mm(xc, cy + r))
        return
    w, l = sx, sy
    r = w / 2
    y0, y1 = cy - l / 2 + r, cy + l / 2 - r
    for x in (cx - r, cx + r):
        seg = edge_item(board, pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(mm(x, y0))
        seg.SetEnd(mm(x, y1))
    for yc, sign in ((y0, -1), (y1, 1)):
        arc = edge_item(board, pcbnew.SHAPE_T_ARC)
        arc.SetArcGeometry(mm(cx - r, yc), mm(cx, yc + sign * r), mm(cx + r, yc))


def add_keepouts(board):
    for x0, y0, x1, y1, name in keepouts():
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName(name)
        z.SetLayer(pcbnew.F_Cu)
        z.SetDoNotAllowFootprints(True)
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowZoneFills(False)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            ol.Append(mm(x, y))
        board.Add(z)


def sgn(v):
    return (v > 0) - (v < 0)


def read_netlist(path):
    t = parse(open(path).read())
    comps = []
    for c in find_all(find(t, "components"), "comp"):
        sp = find(c, "sheetpath")
        props = {find(p, "name")[1]: (find(p, "value") or [None, ""])[1] for p in find_all(c, "property")}
        comps.append({
            "ref": find(c, "ref")[1],
            "value": find(c, "value")[1],
            "fp": find(c, "footprint")[1].split(":", 1)[1],
            "path": find(sp, "tstamps")[1] + find(c, "tstamps")[1],
            "props": props,
        })
    nets = {}
    for n in find_all(find(t, "nets"), "net"):
        nets[find(n, "name")[1]] = [(find(nd, "ref")[1], find(nd, "pin")[1]) for nd in find_all(n, "node")]
    return comps, nets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite an existing board")
    ap.add_argument("--netlist", default=NETLIST)
    ap.add_argument("--out", default=BOARD)
    a = ap.parse_args()
    if os.path.exists(a.out) and not a.force:
        sys.exit("%s exists (hand edits?): use --force to overwrite" % a.out)

    build_placement()
    comps, nets = read_netlist(a.netlist)
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    pretty = os.path.join(ROOT, "lib", LIB + ".pretty")

    netinfo = {}
    for name in sorted(nets):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {}
    for name, nodes in nets.items():
        for ref, pin in nodes:
            pin_net[(ref, pin)] = name

    unplaced = []
    spare_x = W + 10
    for c in sorted(comps, key=lambda c: c["ref"]):
        fp = pcbnew.FootprintLoad(pretty, c["fp"])
        fp.SetFPID(pcbnew.LIB_ID(LIB, c["fp"]))
        fp.SetReference(c["ref"])
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH(c["path"]))
        for k in ("LCSC", "MPN"):
            if c["props"].get(k):
                fp.SetField(k, c["props"][k])
        if "dnp" in c["props"]:
            fp.SetDNP(True)
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        board.Add(fp)
        if c["ref"] in PLACE:
            x, y, rot, bottom = PLACE[c["ref"]]
        else:
            unplaced.append(c["ref"])
            x, y, rot, bottom = spare_x, 5.0 * len(unplaced), 0, False
        fp.SetPosition(mm(x, y))
        fp.SetOrientationDegrees(rot)
        if bottom:
            # mirrored left-right about its position: footprint x -> -x
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        for pad in fp.Pads():
            name = pin_net.get((c["ref"], pad.GetNumber()))
            if name:
                pad.SetNet(netinfo[name])

    stale = sorted(set(PLACE) - {c["ref"] for c in comps})
    add_outline(board)
    add_keepouts(board)
    for slot in tie_slots():
        add_slot(board, *slot)
    pcbnew.SaveBoard(a.out, board)
    print("wrote %s: %d footprints, %d nets, board %gx%g mm + stem %.1fx%g mm"
          % (os.path.relpath(a.out, ROOT), len(comps), len(nets), W, H, SX1 - SX0, STEM_L))
    if unplaced:
        print("NOT PLACED (parked right of the board): " + " ".join(unplaced))
    if stale:
        print("placement entries without a part: " + " ".join(stale))
    return 1 if unplaced else 0


if __name__ == "__main__":
    sys.exit(main())
