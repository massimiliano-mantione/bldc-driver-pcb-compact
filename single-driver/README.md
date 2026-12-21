# single-driver

A single-motor BLDC driver on a 46 × 60.2 mm, 4-layer board. It has one DRV8323S (RTA, VQFN-40) and six AON7544 FETs with 2 mΩ shunts, controlled by a Waveshare RP2350-Zero on header pins. It also has an output for one EDF ESC. All parts are on the top side.

This is the second revision. The first (60 × 45 mm, XT30, castellated module, GH connectors) is in git history.

## Board plan

Power comes in on the right, the phases leave on the left, and every other connection is at the front.

**Front edge (y = 0)**, left to right; all connectors are vertical and through hole:
- ENC (J7, JST PH 6-pin: 3V3, CS, SCK, MOSI, MISO, GND)
- 5 V in (J6, JST XH 2-pin: 1 = GND, 2 = 5 V). XH is used so it can't be mistaken for the PH signal connectors.
- CAN A (J4, JST PH 3-pin: CANH, CANL, GND), with CAN B (J5) right behind it

**Left edge:** half bridges A, B and C, front to rear. Each phase pad is on a tongue of the edge (see below).

**Right side:**
- The RP2350-Zero (U1), behind the CAN connectors, with its USB-C on the right edge
- Behind it, the EDF ESC header (J9)
- The battery pads on tongues of the right edge: J11 (`−`), then J10 (`+`)
- The 100 µF bus capacitor and the LM75B at the rear

**Middle:**
- The DRV8323S, turned 270°, level with half bridge B:
  - pins 6–10 (phase A) face the front;
  - pins 11–20 (phases B and C) face the half bridges;
  - its logic pins face right (INHx, INLx) and rear (SOx, SPI, nFAULT, ENABLE).
- The SN65HVD230 sits between the ENC connector and the module.

**Mounting holes:** four M2 holes, one in each corner.

**Heat-shrink slots.** Each of the five large pads (three phases and the two battery pads) sits on a tongue between two 1.0 mm Edge.Cuts slots. The slots are 0.5 mm from the pad and phase copper and reach 0.5 mm past the pad's inner end, so a heat-shrink sleeve slides over the soldered joint.
- They run alongside the copper: the phase current enters the tongue across the full 6.35 mm width of the phase pour, on F.Cu and B.Cu.
- The pads are flat, on both sides, and stitched together with vias. The wire lies along the pad, pointing out of the edge:
  - phase pads: 4.5 × 6 mm, for 1.5 mm² wire;
  - battery pads: 5 × 8 mm, for the battery wire with the EDF ESC lead twisted in.
- Between the two battery tongues, 2.9 mm of board separates the inner slots.

**CAN bus.** J4 and J5 are wired in parallel, to chain the bus through the board. JP1 closes the board's 120 Ω terminator (R20).
- Wire the bus as one line, never a star. Terminate it at its two physical ends only, so the bus sees 60 Ω in total.
- Line follower (ESP32-P4 in the middle, one driver 5–8 cm to each side):

  ```
  left driver ──── ESP32-P4 ──── right driver
  JP1 closed       no 120 Ω      JP1 closed
  ```

  - On the ESP32 side, use a 3.3 V transceiver (SN65HVD230, as here) with two connectors in parallel, one cable per side. A Y-split right at the transceiver also works, if the branch is a few cm at most.
  - Remove or disable the 120 Ω that most transceiver breakout boards have fitted. Three terminators make 40 Ω, which overloads the transceivers.
- Four-wheel layout: chain the boards in one line, for example front-left → front-right → ESP32 → rear-right → rear-left. Close JP1 only on the two boards at the ends.
- Cables:
  - Twist CANH and CANL, about one turn per cm or tighter.
  - Run GND in the same cable: the transceivers need a common reference (common-mode range −2 to +7 V).
  - Use the same pin order on every connector.
- Grounding: keep motor current out of the CAN ground wire.
  - Wire each driver's battery pads straight to the battery, or to a common battery junction, with its own thick pair.
  - Feed the ESP32 from the same junction, not through a driver.
- On this bus length (well under 1 m), 1 Mbit/s has a wide margin. The terminators are still needed: they bring the bus back to recessive quickly.
- Firmware notes:
  - CAN runs on the RP2350's PIO (can2040, classic CAN only). Keep it on the other core from the motor loop, or below it in interrupt priority.
  - The board has no address straps. Store each board's node ID in flash, or map it from the RP2350 unique ID.
  - Stop the motor when no command has arrived for a few control periods.
  - With several motors, one broadcast frame can carry all the setpoints (four 16-bit values in 8 bytes). The wheels then update together, and the bus load stays low.

**EDF ESC (J9).** A 2.54 mm 3-pin header:
- pin 1 is the signal, from GP2 through 100 Ω, with a 10 kΩ pull-down so the line stays low while the MCU boots;
- pin 2 is +5 V, taken from the J6 input before D1, so the header also works as a standard servo plug (signal, +5 V, GND) and servo current doesn't flow through D1. With an ESC that has a BEC, leave the ESC lead's middle pin unsoldered (or cut its red wire), so the BEC doesn't fight the 5 V supply. A servo only gets power when J6 is fed, not from USB;
- pin 3 is GND.

GP2 is PWM slice 1A (the INHx pins use slices 3 and 4) and can also be driven by PIO, for DShot. The ESC takes its power from the battery pads.

**Stackup:**

| Layer | Use |
|---|---|
| L1 F.Cu | Power stage and critical loops, local pours, GND pour |
| L2 In1 | Solid GND plane: no tracks, only via clearance holes |
| L3 In2 | VBAT plane: a strip under the half bridges, a band behind the driver to the battery `+` tongue, a riser to the VM parts; phase B's Kelvin pair; logic; GND pour elsewhere |
| L4 B.Cu | Logic routing, phase B gate pair, GND pour |

The dielectrics are 0.2 mm L1–L2, a 1.065 mm core, and 0.2 mm L3–L4.

## Regenerating

```
tools/build.sh       # schematic, ERC, netlist, board, routing, pours, DRC
tools/kicad-cli-bwrap.sh --python tools/check_board.py   # layout checks below
tools/render.sh      # build/<layer>.png
tools/export_jlc.sh  # JLCPCB order files in production/ (see production/jlcpcb/README.md)
tools/export_review.sh  # review/schematic.pdf and review/pcb.pdf, for manual review
```

`review/pcb.pdf` has five A4 pages, all seen from the top (the B.Cu page is not mirrored):
1. top assembly (silkscreen and fab references);
2. F.Cu;
3. In1.Cu (GND);
4. In2.Cu (VBAT plane, phase B's Kelvin pair and logic, GND pour);
5. B.Cu.

Each copper page also shows the board outline and the fab references, and the title block names the layer. The scale is 2.2:1.

- `tools/gen_single.py` writes the schematic and the libraries. It reuses `../bldc-dual-driver/tools/gen_project.py`.
- `tools/layout.py` and `tools/build_board.py` handle placement and draw the power stage by explicit geometry: cells, fans, escapes and the driver-local wiring.
- `tools/router.py` routes everything else: an A* grid router on a 0.05 mm grid, with its core in `tools/astar.c`. It also places the GND stitching vias.
- `build.sh` overwrites both `.kicad_sch` and `.kicad_pcb`. Once either is edited by hand in KiCad, stop using it.

## Routing rules, and how the board meets them

**Critical loops (top layer only).**
- CPL/CPH, VCP and DVDD are short top-layer tracks to C1, C2 and C6. The first revision's driver-local layout is reused, turned with the driver.
- Phases A and C: GH/SH/GL/SP/SN run on F.Cu only, with no vias. Gate tracks are 0.3 mm, narrowing to 0.2 mm at the pins.
  - Phase A runs right out of its cell, down a channel between the half bridges and the module, behind the module, and into pins 6–10.
  - Phase C runs right out of its cell and up the same channel, behind phase B, into pins 16–20.
- Gate track lengths: GHA 31 mm, GLA 27 mm, GHC 21 mm, GLC 24 mm. They are longer than in the first revision (10–11 mm), because the three half bridges now stand in a row along one edge. Each gate line still runs next to its return, over the solid In1 plane.
- The SP/SN Kelvin pairs run as a pair from the shunt (the SN side through the net tie), with the 1 nF filter cap across them.

**Phase B is the exception.**
- The AON7544 package fixes the order of a cell's exit lines: GH, SH, GL, SP, SN. That matches pins 6–10 and 16–20, but pins 11–15 run the other way round.
- **GLB** goes straight from the cell to pin 13 on the top layer, with no vias (11 mm).
- **GHB** hops once under SHB on B.Cu next to the cell. GHB and SHB then run as a pair on F.Cu, drop through vias in front of GLB, pass under it on B.Cu, and come up behind it into pins 14/15 (GHB 15 mm, 4 vias).
- **SPB and SNB** go down through vias at the cell, run on In2 in front of the GHB/SHB vias, and come up in front of GLB into pins 12/11. C11 sits across them there.
- F.Cu and In2 are shielded from each other by the In1 plane. On B.Cu, the Kelvin pair has only GLB above it. The router keeps SPB/SNB at least 1 mm from GHB/SHB copper on In2 and B.Cu.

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
- SOA/SOB/SOC go forward on the inner layers to GP26–28 on the module's front row; the router keeps them at least 1 mm from SH/GH copper.
- In1 sits under every logic track and is never split. `check_board.py` tests every 0.05 mm of every logic track against the In1 fill. The only voids are single via clearance holes, the longest 0.85 mm.

**Ground.**
- The exposed pad has 16 thermal vias, 0.3 mm drill in 0.6 mm pads, on a 4 × 4 grid at 1 mm, into In1 and the B.Cu pour.
- AGND (pin 32), PGND (pin 40) and CAL (pin 31) are tied straight into the exposed pad. That is the single point where the quiet and power grounds meet.
- The shunt GND returns go to the cell GND pours, which are stitched to In1.
- The GND pours on F, In2 and B.Cu are stitched to In1 at about 2 mm pitch. Island removal is on, so DRC finds no isolated copper.

**DRC** (`build/drc.rpt`):
- 0 errors, 0 unconnected items, 0 schematic-parity issues. Clearances include 0.2 mm between VBAT/SHx and GND.
- Three silkscreen-over-copper warnings remain.
- Reference designators are on F.Fab. The LCSC, MPN and description fields are hidden. In the first revision they were printed on the silkscreen.

**ERC:** 0 violations.

## Corrections to the brief

- **DRV8323S pin numbers.** This design follows TI's datasheet (SLVSDJ3D, RTA package). AGND is pin 32, not 28 (pin 28 is SCLK). The logic pins are 21–39, not 22–35.

## Check before ordering

1. **RP2350-Zero footprint.** It now follows Waveshare's dimensioned drawing (`docs/rp2350-zero-dimensions.png`):
   - every pin on a 2.54 mm grid;
   - side columns 15.24 mm apart;
   - first pins 1.59 mm below the USB edge;
   - the bottom row on the same line as GP14/GP8.

   The module sits on a header with its 2.5 mm plastic spacer. 0402/0603 parts are placed under it: pull-ups, R16/C32, R21/R22. The module's own bottom-side parts must clear them, so check that before soldering the module down flat.
2. **Battery polarity.** J10 is `+` (rear) and J11 is `−` (front), on the right edge.
3. **No fuse and no power switch on the board.** Battery protection has to be on the cable side.
4. **5 V path.** The external 5 V reaches the module's 5 V pin through D1 (B5819W). This assumes the module's own VBUS diode keeps USB and external 5 V from fighting. Check this on the Waveshare schematic.
5. **Battery current path.** From the right edge to the half bridges, the DC bus runs about 30 mm on the In2 plane (band 10 mm wide), with the return on In1 and the GND pours. Order 1 oz inner copper if the motor current is high.
6. **Hand-soldered parts.** U1 (on its header) and the through-hole connectors J4–J7 and J9 are left out of the assembly BOM and CPL (`tools/export_jlc.sh`).
