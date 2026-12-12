# bldc-dual-driver

Dual BLDC motor driver for a 4S LiPo: 2x DRV8323S plus 6 AON7544 MOSFETs per
motor, 2 mOhm low-side shunts, a Waveshare Core2350B (RP2350B) MCU, a CAN
interface, a Mini560 5 V PSU, and SPI ports for off-board angle sensors.
KiCad 10, intended for JLCPCB fabrication and assembly.

```
bldc_dual_driver.kicad_pro   project (net classes: Power / Gate / Kelvin)
bldc_dual_driver.kicad_sch   root sheet: MCU, CAN, encoder ports
power.kicad_sch              battery input, PSU switch + diode + Mini560, VBAT sense
motor_driver.kicad_sch       one motor channel, instantiated twice (Motor 1 / Motor 2)
lib/bldc_dual_driver.kicad_sym   project symbol library (every part used)
lib/bldc_dual_driver.pretty/     project footprint library (every footprint used)
production/                  BOMs exported from the schematic
docs/design-notes.md         design decisions, corrections, items to verify
docs/pin-assignment.csv      final RP2350B GPIO map
tools/                       generator, netlist checker, validation script
```

The schematic is **generated** by `tools/gen_project.py`, which holds the part
placements and pin-to-net maps. While the design is still changing, edit the
generator and re-run it. Once you start hand-editing in KiCad, stop
regenerating, because a regeneration overwrites the `.kicad_sch` files.

```
KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad" tools/validate.sh
```

`validate.sh` regenerates the project, runs ERC (fails on any violation), checks
the netlist against the datasheet pinouts (`tools/check_netlist.py`), plots a
PDF into `build/` and writes `production/bom_full.csv` and `bom_jlcpcb.csv`.

Before ordering, see the *Verify before ordering* list in `docs/design-notes.md`.
In particular, the Mini560 footprint is a placeholder that needs real measurements.
