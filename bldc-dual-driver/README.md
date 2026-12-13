# bldc-dual-driver

Dual BLDC motor driver for a 4S LiPo: 2x DRV8323S plus 6 AON7544 MOSFETs per
motor, 2 mOhm low-side shunts, a Waveshare Core2350B (RP2350B) MCU (or, in
`rp2350b-bare/` and `discrete/`, a bare RP2350B), a CAN
interface, a Mini560 5 V PSU (in `discrete/`, an on-board AP63205 buck), and SPI ports for off-board angle sensors.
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
rp2350b-bare/                variant with a bare RP2350B instead of the Core2350B
  bldc_dual_driver_bare.kicad_pro / .kicad_sch   root sheet
  mcu.kicad_sch              RP2350B, 16 MB flash, 12 MHz crystal, core regulator,
                             USB-C, BOOT/RESET buttons, SWD pads (DNP), 3.3 V LDO
  power.kicad_sch, motor_driver.kicad_sch        same as above
  production/                BOMs of this variant
discrete/                    no external boards: bare RP2350B (as rp2350b-bare/)
                             and an on-board AP63205 5 V buck instead of the Mini560
  bldc_dual_driver_discrete.kicad_pro / .kicad_sch, mcu.kicad_sch,
  power.kicad_sch, motor_driver.kicad_sch, production/
```

All three projects share `lib/`. The variants' design notes are in
`docs/design-notes.md` (*Bare RP2350B variant*, *Discrete variant*).

The schematic is **generated** by `tools/gen_project.py`, which holds the part
placements and pin-to-net maps. While the design is still changing, edit the
generator and re-run it. Once you start hand-editing in KiCad, stop
regenerating, because a regeneration overwrites the `.kicad_sch` files.

```
KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad" tools/validate.sh
KICAD_CLI=tools/kicad-cli-bwrap.sh tools/validate.sh    # flatpak KiCad inside a sandbox
```

See `docs/kicad-cli.md` for how to run kicad-cli.

`validate.sh` regenerates all three projects. For each one it runs ERC (and fails on any
violation), checks the netlist against the datasheet pinouts
(`tools/check_netlist.py`), plots a PDF into `build/`, and writes
`production/bom_full.csv` and `bom_jlcpcb.csv`. DNP parts are left out of the BOMs.

Before ordering, see the *Verify before ordering* list in `docs/design-notes.md`.
In particular, the Mini560 footprint is a placeholder that needs real measurements.
