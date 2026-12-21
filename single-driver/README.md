# single-driver

A single-motor BLDC driver on a 60 × 45 mm, 4-layer board. It has one DRV8323S (RTA, VQFN-40) and six AON7544 FETs with 2 mΩ shunts, controlled by a Waveshare RP2350-Zero. All parts are on the top side.

## Board plan

**Front edge (y = 0)**, left to right:
- ENC (J7, GH 6-pin: 3V3, CS, SCK, MOSI, MISO, GND)
- 5 V in (J6, PH 2-pin: 1 = GND, 2 = 5 V)
- CAN A and CAN B (J4, J5, GH 3-pin), with the SN65HVD230 behind them and a termination jumper (JP1)
- The RP2350-Zero at the front right, its USB-C on the front edge

**Middle:**
- The DRV8323S. Its gate and sense pins (6–20) face left and rear, toward the half bridges. Its logic pins (21–39) face right and front, toward the MCU.

**Left and rear:**
- Half bridge A on the left, with its phase pad on the left edge.
- Half bridges B and C at the rear, with their phase pads on the rear edge.
- The XT30 (J8) on the right edge, the 100 µF bus capacitor, and the LM75B.

**Stackup:**

| Layer | Use |
|---|---|
| L1 F.Cu | Power stage and critical loops, local pours, GND pour |
| L2 In1 | Solid GND plane: no tracks, only via clearance holes |
| L3 In2 | VBAT plane under the power stage; logic escapes; GND pour elsewhere |
| L4 B.Cu | Logic routing, phase B gate pair, GND pour |

The dielectrics are 0.2 mm L1–L2, a 1.065 mm core, and 0.2 mm L3–L4.

## Regenerating

```
tools/build.sh       # schematic, ERC, netlist, board, routing, pours, DRC
tools/kicad-cli-bwrap.sh --python tools/check_board.py   # layout checks below
tools/render.sh      # build/<layer>.png
tools/export_jlc.sh  # JLCPCB order files in production/ (see production/jlcpcb/README.md)
```

- `tools/gen_single.py` writes the schematic and the libraries. It reuses `../bldc-dual-driver/tools/gen_project.py`.
- `tools/layout.py` and `tools/build_board.py` handle placement and draw the power stage by explicit geometry: cells, fans, escapes and the driver-local wiring.
- `tools/router.py` routes everything else: an A* grid router on a 0.05 mm grid, with its core in `tools/astar.c`. It also places the GND stitching vias.
- `build.sh` overwrites both `.kicad_sch` and `.kicad_pcb`. Once either is edited by hand in KiCad, stop using it.

## Routing rules, and how the board meets them

**Critical loops (top layer only).**
- CPL/CPH, VCP and DVDD are short top-layer tracks to C1, C2 and C6.
- Phases A and C: GH/SH/GL/SP/SN fan straight into pins 6–10 and 16–20 on F.Cu. Gate tracks are 0.3 mm, narrowing to 0.2 mm at the pins, and have no vias. Each GHx and GLx is 10–11 mm long.
- The SP/SN Kelvin pairs leave the shunt pads (the SN side through the net tie) and reach the pins as a pair, with the 1 nF filter cap across them.

**Phase B is the exception.**
- The AON7544 package fixes the order of a cell's exit lines: GH, SH, GL, SP, SN. That matches pins 6–10 and 16–20, but pins 11–15 run the other way round.
- No FET orientation or mirroring fixes this with this package, so phase B can't be routed on one layer without crossings.
- **GLB** stays on the top layer with no vias (18.8 mm).
- **GHB and SHB** each go through two vias and run as a tight pair on B.Cu (about 0.55 mm apart).
- **SPB and SNB** each go through two vias and run on In2. C11 sits at 45° across the SN/SP lines next to the driver.
- The gate pair and the Kelvin pair don't cross. The router keeps switching copper (SHx, GHx) at least 1 mm from Kelvin copper on the same or adjacent layer. A B.Cu fence under cell B keeps GH and SH on the same side of the Kelvin pair, so the gate loop doesn't enclose it.

**SP/SN versus the switch nodes.**
- SPx never runs next to SHx: GLx is always between them.
- The closest approach is 0.8 mm, edge to edge. That is the driver's own pin pitch at pins 7 and 9 (and 14 and 12), and the lines diverge within 2.5 mm of the pins.
- SNx keeps at least 1.3 mm from SHx.
- On the adjacent layers (In2/B.Cu), SPB/SNB keep at least 1.3 mm from SHB/GHB.

**Logic escapes.**
- The DRV's logic pins drop through vias right at the package edge:
  - INHx in one row, and INLx in a second row tied to +3V3 on In2;
  - the right-side pins in two staggered via columns.
- Logic runs on In2 and B.Cu, using F.Cu only for short stubs.
- I2C pull-ups sit beside the module.
- SOA/SOB/SOC go straight right to GP26–28, away from the switch nodes; the router keeps them at least 1 mm from SH/GH copper.
- In1 sits under every logic track and is never split. `check_board.py` tests every 0.05 mm of every logic track against the In1 fill. The only voids are single via clearance holes, the longest 0.82 mm.

**Ground.**
- The exposed pad has 16 thermal vias, 0.3 mm drill in 0.6 mm pads, on a 4 × 4 grid at 1 mm, into In1 and the B.Cu pour.
- AGND (pin 32), PGND (pin 40) and CAL (pin 31) are tied straight into the exposed pad. That is the single point where the quiet and power grounds meet.
- The shunt GND returns go to the cell GND pours, which are stitched to In1.
- The GND pours on F, In2 and B.Cu are stitched to In1 at about 2 mm pitch. Island removal is on, so DRC finds no isolated copper.

**DRC** (`build/drc.rpt`):
- 0 errors, 0 unconnected items, 0 schematic-parity issues. Clearances include 0.2 mm between VBAT/SHx and GND.
- What remains is only silkscreen warnings: footprint outlines touching their neighbours', and silk clipped by the solder mask, which the Gerber plot trims anyway.
- Reference designators are on F.Fab, because the board is too dense for readable silk.

**ERC:** 0 violations.

## Corrections to the brief

- **DRV8323S pin numbers.** This design follows TI's datasheet (SLVSDJ3D, RTA package). AGND is pin 32, not 28 (pin 28 is SCLK). The logic pins are 21–39, not 22–35.

## Check before ordering

1. **RP2350-Zero footprint.** The footprint was measured from `docs/rp2350-zero-pins.png`, not from a drawing. Check against a real module before ordering:
   - side castellations 15.24 mm apart, 2.54 mm pitch, first pin 1.27 mm below the USB edge;
   - the bottom row on the 2.54 mm grid;
   - module outline 18 × 23.5 mm.

   F.Cu tracks and vias stay out from under the module except in a band along the castellated pads. The F.Cu GND pour, under solder mask, does extend under it.
2. **XT30 polarity.** Pin 1 is GND (`−`) and pin 2 is VBAT (`+`), for the AMASS XT30PW-M as placed (C431092). Check it against the cable.
3. **No fuse and no power switch on the board.** Battery protection has to be on the cable side.
4. **5 V path.** The external 5 V reaches the module's 5 V pin through D1 (B5819W). This assumes the module's own VBUS diode keeps USB and external 5 V from fighting. Check this on the Waveshare schematic.
5. **Connector mounting pads.** J4–J7's mounting pads are tied to GND.
