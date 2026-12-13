#!/bin/bash
# Regenerate all three projects, run ERC, check the netlists and export BOMs.
#   KICAD_CLI=/path/to/kicad-cli tools/validate.sh
# With the KiCad flatpak:  KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad"
#
#   core      Core2350B, Mini560 modules    .             -> build/, production/
#   bare      bare RP2350B, Mini560         rp2350b-bare/ -> rp2350b-bare/build/, rp2350b-bare/production/
#   discrete  bare RP2350B, on-board buck   discrete/     -> discrete/build/, discrete/production/
# See docs/kicad-cli.md for running kicad-cli from a sandbox.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
CLI=${KICAD_CLI:-kicad-cli}
# a relative path to a script (e.g. tools/kicad-cli-bwrap.sh) must survive the cd into variant folders
[[ $CLI != /* && -f ${CLI%% *} ]] && CLI=$ROOT/$CLI

python3 tools/gen_project.py

check() {  # variant dir project
  local variant=$1 dir=$2 sch=$3.kicad_sch
  (
    cd "$dir"
    mkdir -p build production
    $CLI sch erc --severity-all --exit-code-violations -o build/erc.rpt "$sch"
    $CLI sch export netlist --format kicadsexpr -o "build/$3.net" "$sch"
    python3 "$ROOT/tools/check_netlist.py" --variant "$variant" "build/$3.net"
    $CLI sch export pdf -o "build/$3_schematic.pdf" "$sch"
    # full BOM (DNP parts, such as the bare variant's SWD header, are left out)
    $CLI sch export bom --exclude-dnp --fields 'Reference,Value,Footprint,LCSC,MPN,${QUANTITY}' \
      --labels 'Designator,Value,Footprint,LCSC,MPN,Qty' --group-by 'Value,Footprint,LCSC' \
      --ref-range-delimiter '' -o production/bom_full.csv "$sch"
    # JLCPCB assembly BOM format
    $CLI sch export bom --exclude-dnp --fields 'Value,Reference,Footprint,LCSC' \
      --labels 'Comment,Designator,Footprint,LCSC Part #' --group-by 'Value,Footprint,LCSC' \
      --ref-range-delimiter '' -o production/bom_jlcpcb.csv "$sch"
  )
  echo "OK $variant: ERC clean, netlist matches, outputs in $dir/build/ and $dir/production/"
}

check core . bldc_dual_driver
check bare rp2350b-bare bldc_dual_driver_bare
check discrete discrete bldc_dual_driver_discrete
# every part of the discrete board has a 3D model (the other variants carry
# the Core2350B / Mini560 modules, which have none)
python3 tools/check_models.py discrete/build/bldc_dual_driver_discrete.net
