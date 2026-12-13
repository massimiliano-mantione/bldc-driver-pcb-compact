# Running kicad-cli

`tools/validate.sh` needs KiCad 10's `kicad-cli`. Pass the command in `KICAD_CLI`.

| Setup | Command |
|---|---|
| KiCad installed natively | `tools/validate.sh` (uses `kicad-cli` from `PATH`) |
| KiCad flatpak, normal desktop session | `KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad" tools/validate.sh` |
| KiCad flatpak, sandbox or no session (for example Claude Code) | `KICAD_CLI=tools/kicad-cli-bwrap.sh tools/validate.sh` |

## Why the wrapper

In a sandbox `flatpak run` fails with
`bwrap: Can't find source path /run/user/1000/.flatpak-helper/monitor`.
`tools/kicad-cli-bwrap.sh` does what flatpak would do, by hand:

- It mounts the KiCad app at `/app` and its runtime (from the app's `metadata`,
  currently `org.gnome.Sdk/x86_64/51`) at `/usr`.
- It runs `/app/bin/kicad-cli` with `LD_LIBRARY_PATH=/app/lib`.

Details:

- `HOME` points to a writable folder, `build/kicad-home/`, which is git-ignored.
  KiCad creates `~/.local/share/kicad/10.0` at startup, and the real home is
  read-only in the sandbox.
- Only the project folder and the current folder are visible inside. To
  read or write elsewhere, add the folders to `KICAD_CLI_BINDS`.
- The stock symbol and footprint libraries are not mounted. The projects use only
  `lib/`, and the generator reads the stock libraries on the host side.
- The KiCad 3D model library (flatpak `Packages3D` extension, or `KICAD_3D_DIR`)
  is mounted at `/kicad3d` as `KICAD10_3DMODEL_DIR`, so `pcb render` shows models.
- The `Fontconfig error: Cannot load default config file` lines are harmless.

- `tools/kicad-cli-bwrap.sh --python script.py` runs KiCad's own Python, which has
  the `pcbnew` module (used by `tools/gen_layout.py`).

## Quick checks

```
tools/kicad-cli-bwrap.sh version                       # prints 10.0.x
tools/kicad-cli-bwrap.sh sch erc --exit-code-violations -o build/erc.rpt bldc_dual_driver.kicad_sch
pdftoppm -r 110 -png build/bldc_dual_driver_schematic.pdf build/page   # look at the plotted sheets
tools/kicad-cli-bwrap.sh pcb render --side top --rotate -35,0,25 --perspective \
    --quality high -w 1600 -h 900 -o build/board.png discrete/bldc_dual_driver_discrete.kicad_pcb
```
