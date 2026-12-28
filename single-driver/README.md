# single-driver

A single-motor BLDC driver on a 46 × 60.2 mm, 4-layer board. It has one DRV8323S (RTA, VQFN-40) and six AON7544 FETs with 2 mΩ shunts, controlled by a Waveshare RP2350-Zero on header pins. It also has an output for one EDF ESC. All parts are on the top side.

This is revision 2.1: the second revision with the fixes from `review-findings-agy.md`. The first (60 × 45 mm, XT30, castellated module, GH connectors) is in git history.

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
- The 100 µF bus capacitor (C7, hybrid polymer, 35 mΩ, 2 A ripple), level with J10, and the LM75B at the rear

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
  - One broadcast frame can carry both setpoints (two 16-bit values in 4 bytes). The wheels then update together, and the bus load stays low.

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
| L3 In2 | VBAT plane: a strip under the half bridges, a band behind the driver to the battery `+` tongue, a narrow riser to the VM parts; phase B's Kelvin pair; logic; GND pour elsewhere |
| L4 B.Cu | The same VBAT strip and band in parallel; phase copper; the 1.5 mm +5 V feed to J9; logic routing; phase B gate pair; GND pour |

The dielectrics are 0.2 mm L1–L2, a 1.065 mm core, and 0.2 mm L3–L4.

## Current requirements

The board is sized for a competition line follower with two wheels, two motors and two of these drivers. These are calculated values, not measurements.

**Inputs:**
- robot mass 400 g, two 32 mm wheels in direct drive, one motor and one driver each
- motors: 1700 KV, 72 mΩ phase to phase
- acceleration and braking 2 g (ducted fans add the downforce), top speed 18 m/s
- 4S LiPo, 14.8 V nominal
- PWM, encoder sampling and FOC loop all at 25 kHz

**Results.** Phase currents are sine peak values (the FOC Iq); RMS is peak / √2. Battery currents are the worst instant: full acceleration at top speed.

| | At 2 g | At the 18 A peak limit |
|---|---|---|
| Acceleration | 2 g | 2.8 g |
| Torque per motor | 63 mNm | 88 mNm |
| Phase current, peak | 12.9 A | 18 A |
| Phase current, RMS | 9.1 A | 12.7 A |
| Battery current per driver | 5.6 A | 8.2 A |
| Battery current, both drivers | 11.2 A | 16.4 A |
| Same, plus 10 A for the fans | 21 A | 26 A |
| Estimated loss per driver | 3 W | 6 W |

**Driver rating:**
- **18 A peak (12.7 A RMS) for short bursts.** This is 2.8 g, a 39% margin over the ideal 2 g. The margin covers what the table leaves out: rolling resistance, air drag, rotor and wheel inertia, and uneven load between the two wheels.
- **About 9 A RMS sustained.** This is the robot accelerating or braking at 2 g all the time, so real laps need less. It is close to the estimated limit of the bare board in still air (8–10 A RMS): check it with a thermal test.

## Heatsink

All the heat sources are on the top side, so the heatsink goes on the bottom. The thermal vias bring the heat there.

- **Where:** the L-shaped outline on the B.Fab layer. It spans x 7.6–21.5 mm, y 8.5–57.5 mm (FETs, shunts), plus x 21.5–36.5 mm, y 32.5–57.5 mm (driver, VBAT band). It clears the wire pads, the heat-shrink slots and all through-hole pins.
- **Insulate it.** Under the heatsink, B.Cu carries VBAT, the three phases and GND, with only solder mask on top. Use an electrically insulating thermal pad (0.5 mm silicone, for example), never bare metal, metal-filled paste or thin grease alone. Don't let screws or clips touch the copper.
- **Vias per half bridge,** all 0.3 mm drill:
  - high-side FET: 6 in the exposed pad, 11 beside it (VBAT, onto the B.Cu VBAT plane);
  - low-side FET: 6 in the exposed pad, 7 beside it (phase, onto the B.Cu phase copper);
  - shunt / low-side source: 2, onto a B.Cu patch that carries heat only.
- **Current path.** The five vias across the phase current are at 1.3 mm pitch, so 1.0 mm of copper stays between holes, and B.Cu carries the current in parallel.
- **Estimated effect** (finite-difference model, 1 W in every FET, 0.5 mm pad at 3 W/mK, relative to the heatsink): the FET pads run 26–31 K hotter than the heatsink, against 36–41 K with the previous vias. Without a heatsink the vias change little (about 3%), because the air is then the limit.

**Battery and wiring:**
- Battery: at least 25 A continuous and 30 A burst, fans included.
- Size each driver's battery pair for 10 A. The battery current is lower than the phase current because the bridge steps the voltage down.
- Braking at 2 g from 18 m/s returns up to about 8 A in total (10 A at the 18 A limit). The fans absorb it while they run at full power; otherwise it goes into the battery. Don't brake hard on a bench supply that can't sink current, or with a battery protection circuit that can disconnect: the bus voltage would rise towards the FETs' 30 V limit.

**How it is computed:**
- Force: 0.4 kg × 2 × 9.81 m/s² = 7.85 N. Wheel torque: 7.85 N × 16 mm = 126 mNm in total, 63 mNm per motor.
- Torque constant: 1.5 × 60 / (2π × 1700 × √3) = 4.86 mNm per A peak (6.88 mNm per A RMS). This takes KV as rpm per volt of peak line-to-line back-EMF.
- Speed: 18 m/s is 10,740 rpm, within the encoder's 25,000 rpm. The no-load speed at 14.8 V is 25,160 rpm.
- Battery current: (torque × speed + motor copper loss + driver loss) / 14.8 V. At 2 g that is (70.6 + 9.0 + 3.0) W per driver. Motor iron loss is not included.
- Driver loss assumes 7.5 mΩ hot FETs, 2 mΩ shunts, 60 ns total switching time, 100 ns dead time and 6 mΩ of board copper (referred to the RMS phase current).

**Low-side sensing at top speed.** The highest phase duty is about 75–80% (space-vector modulation, motor inductance neglected), so each low-side FET conducts for at least 8 µs of the 40 µs period. That is enough to sample all three shunts.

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
- **SPB and SNB** go down through vias at the cell, run on In2 as a pair 0.4 mm apart in front of the GHB/SHB vias, and come up in front of GLB into pins 12/11. C11 sits across them there.
- F.Cu and In2 are shielded from each other by the In1 plane. On B.Cu, the Kelvin pair has only GLB above it. SPB/SNB stay at least 1 mm from GHB/SHB copper on In2 and B.Cu.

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
- SOA/SOB/SOC go forward on In2 and B.Cu to GP26–28 on the module's front row. The router keeps them at least 1 mm from SH/GH copper and never over VBAT.
- Other logic doesn't run in the VBAT planes either. A few B.Cu tracks cross the narrow In2 riser, 1.4 mm each at most.
- CANH/CANL run as a pair (0.2 mm tracks, 0.2 mm gap) on F.Cu from the transceiver to CAN B, with no vias, and on B.Cu between the two connectors. Lengths: 32.0 and 32.3 mm, terminator branch included.
- In1 sits under every logic track and is never split. `check_board.py` tests every 0.05 mm of every logic track against the In1 fill. The only voids are single via clearance holes, the longest 1.1 mm (the antipad of a CAN connector pin).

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

1. **RP2350-Zero footprint.** It follows Waveshare's dimensioned drawing (`docs/rp2350-zero-dimensions.png`):
   - every pin on a 2.54 mm grid;
   - side columns 15.24 mm apart;
   - first pins 1.59 mm below the USB edge;
   - the bottom row on the same line as GP14/GP8.

   The module sits on a header with its 2.5 mm plastic spacer. 0402/0603 parts are placed under it: pull-ups, R16/C32, R21/R22. The module's own bottom-side parts must clear them, so check that before soldering the module down flat.
2. **Battery polarity.** J10 is `+` (rear) and J11 is `−` (front), on the right edge.
3. **No fuse and no power switch on the board.** Battery protection has to be on the cable side.
4. **5 V path and USB.** On Waveshare's schematic the module's 5 V pin is its USB VBUS, with no diode. The external 5 V gets there through D1, a silicon diode (1N4007W) instead of the earlier Schottky:
   - D1 blocks USB from J6 and J9.
   - Its drop of about 0.7 V holds the module side near 4.3 V. A live USB port (4.75 V or more) is higher, so J6 doesn't feed it. This holds for J6 up to about 5.4 V.
   - It can't protect a port that is plugged in but **unpowered** (a computer that is off, an unpowered hub): J6 would feed it. No part on this board can prevent that, because the USB connector and the 5 V pin are the same net on the module. In that case unplug J6, or use a USB cable with its VBUS wire cut.
5. **Battery current path.** The DC bus runs on In2 and B.Cu in parallel, plus F.Cu around C7 and J10, with the return on In1 and the GND pours. Calculated copper resistance from J10 to the high-side FETs, with 1 oz inner copper: 2.3 / 2.0 / 1.2 mΩ for A / B / C (5.6 / 4.6 / 2.6 mΩ before). With 0.5 oz inner copper it is 3.0 / 2.6 / 1.5 mΩ. Still order 1 oz inner copper.
6. **Hand-soldered parts.** U1 (on its header) and the through-hole connectors J4–J7 and J9 are left out of the assembly BOM and CPL (`tools/export_jlc.sh`).
