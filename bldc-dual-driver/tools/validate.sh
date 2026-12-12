#!/bin/bash
# Regenerate the project, run ERC, check the netlist and export BOMs.
#   KICAD_CLI=/path/to/kicad-cli tools/validate.sh
# With the KiCad flatpak:  KICAD_CLI="flatpak run --command=kicad-cli org.kicad.KiCad"
set -euo pipefail
cd "$(dirname "$0")/.."
CLI=${KICAD_CLI:-kicad-cli}
OUT=${OUT:-build}
mkdir -p "$OUT" production

python3 tools/gen_project.py
$CLI sch erc --severity-all --exit-code-violations -o "$OUT/erc.rpt" bldc_dual_driver.kicad_sch
$CLI sch export netlist --format kicadsexpr -o "$OUT/bldc_dual_driver.net" bldc_dual_driver.kicad_sch
python3 tools/check_netlist.py "$OUT/bldc_dual_driver.net"
$CLI sch export pdf -o "$OUT/bldc_dual_driver_schematic.pdf" bldc_dual_driver.kicad_sch
# full BOM
$CLI sch export bom --fields 'Reference,Value,Footprint,LCSC,MPN,${QUANTITY}' \
  --labels 'Designator,Value,Footprint,LCSC,MPN,Qty' --group-by 'Value,Footprint,LCSC' \
  --ref-range-delimiter '' -o production/bom_full.csv bldc_dual_driver.kicad_sch
# JLCPCB assembly BOM format
$CLI sch export bom --fields 'Value,Reference,Footprint,LCSC' \
  --labels 'Comment,Designator,Footprint,LCSC Part #' --group-by 'Value,Footprint,LCSC' \
  --ref-range-delimiter '' -o production/bom_jlcpcb.csv bldc_dual_driver.kicad_sch
echo "OK: ERC clean, netlist matches, outputs in $OUT/ and production/"
