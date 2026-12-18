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
lib/bldc_dual_driver.3dshapes/   3D models KiCad's library lacks (from tools/gen_3d.py)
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
  bldc_dual_driver_discrete.kicad_pcb   placement, second version (90x35 bar + short stem, 4 layers)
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
Finally it checks that every footprint of the discrete board has a 3D model
(`tools/check_models.py`).

## PCB (discrete board)

`discrete/bldc_dual_driver_discrete.kicad_pcb` holds the placement
from `tools/gen_layout.py` (see *Discrete board placement* in
`docs/design-notes.md`). The script runs under KiCad's Python and reads the
netlist that `validate.sh` writes:

```
tools/kicad-cli-bwrap.sh --python tools/gen_layout.py --force   # flatpak KiCad in a sandbox
python3 tools/gen_layout.py --force                             # native KiCad with pcbnew
```

It overwrites the board only with `--force`. Once you edit the board in KiCad,
stop running it, and bring later schematic changes in with *Update PCB from
Schematic* (F8). The footprints carry their schematic links. Do that once
before routing anyway, to fill in the fields the script does not set.
Board design rules live in the `.kicad_pro`, which `gen_project.py`
rewrites. If you change rules in KiCad, port them to `BOARD_RULES` in the
generator, or stop regenerating.

The board holds the second placement: zones, the reasons for them and the
known compromises are under *Discrete board placement* in
`docs/design-notes.md`. It is autorouted, with 25 connections still open
(see *Routing, second placement* there).

### Routing

`route_board.py` lays down the power copper (zones, stitching vias, gate
stubs) and exports the rest to Freerouting; the result is imported back:

```
tools/kicad-cli-bwrap.sh --python tools/gen_layout.py --force   # placement only
tools/kicad-cli-bwrap.sh --python tools/route_board.py prep     # zones, stitching, route.dsn
build/fr-sandbox.sh -de route.dsn -do route.ses --router.autorouter.max_passes=30 \
    --router.optimizer.enabled=false --gui.enabled=false \
    --router.autorouter.via_in_pad=false --router.autorouter.via_touching_pad=false
tools/kicad-cli-bwrap.sh --python tools/route_board.py import   # route.ses, refill
```

`build/fr-sandbox.sh` runs Freerouting (the Linux build with its bundled
Java runtime, unpacked under `$FREEROUTING_DIR/linux/`) in a bubblewrap
sandbox with no network. The `via_in_pad` / `via_touching_pad` settings stop
it from dropping vias into SMD pads (it does so by default, and ignores the
DSN's `via_at_smd off`). A run takes about 10 minutes. Images of each
copper layer after the last run: `discrete/build/routed_{f,in1,in2,b}.png`.

### Order files (JLCPCB)

```
KICAD_CLI=tools/kicad-cli-bwrap.sh tools/validate.sh     # refreshes the BOMs
KICAD_CLI=tools/kicad-cli-bwrap.sh tools/export_jlc.sh   # -> discrete/production/jlcpcb/
```

`gerbers.zip` (4 copper layers, mask, paste, silk, outline, Excellon drill)
is what the PCB quote takes; `bom.csv` and `cpl.csv` are for assembly. The
phase wire pads, J301 (battery connector or wires) and F302 (fuse holder,
bottom side) are left out of both, to solder by hand. BOM lines without an
LCSC number have to be matched by hand in JLCPCB's BOM tool. Check part
rotations in their placement preview: KiCad and JLCPCB disagree on some.

## 3D models

Every part of the `discrete/` board has a 3D model; the Core2350B and Mini560
modules of the other variants have none. Most models are KiCad's own
(`${KICAD10_3DMODEL_DIR}`), so install the KiCad 3D library (with the flatpak:
the `org.kicad.KiCad.Library.Packages3D` extension). Where KiCad has none:

| Footprint | Model |
|---|---|
| DFN-8 3x3 (EP 1.6x2.56) | KiCad DFN-8 3x3 with EP 1.55x2.4 (same body) |
| DRV8323 RHA0040B VQFN-40 | KiCad QFN-40 6x6 P0.5 (same body) |
| RP2350B QFN-80, XT60PW-M (also in the combined battery footprint, with a hidden XT30PW-M), HRO TYPE-C-31-M-12, TS-1187A, phase wire pad | simplified models from `tools/gen_3d.py` in `lib/bldc_dual_driver.3dshapes/` |

The generated models show body outline, height, pins and connector openings,
not mechanical detail. The footprints reference them as
`../bldc_dual_driver.3dshapes/...`, a path KiCad resolves against the footprint
library folder, so they load in every variant project.

Before ordering, see the *Verify before ordering* list in `docs/design-notes.md`.
In particular, the Mini560 footprint is a placeholder that needs real measurements.
