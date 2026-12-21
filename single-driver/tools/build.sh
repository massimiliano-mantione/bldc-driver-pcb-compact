#!/bin/bash
# Full regeneration of the single-driver project, then checks:
#   schematic + libraries (gen_single.py), ERC, netlist,
#   board: placement + power stage (build_board.py --stage power),
#   maze routing of the rest (router.py, host Python), pours, DRC.
# Overwrites single_driver.kicad_sch / .kicad_pcb: stop using it once the
# board is edited by hand.
set -eo pipefail
cd "$(dirname "$0")/.."
T=tools/kicad-cli-bwrap.sh
q() { grep -v -i fontconfig || true; }
mkdir -p build
python3 tools/gen_single.py | q
$T sch erc --severity-all --exit-code-violations -o build/erc.rpt single_driver.kicad_sch 2>&1 | q
$T sch export netlist -o build/single_driver.net single_driver.kicad_sch 2>&1 | q
$T --python tools/build_board.py --stage power --export build/route_in.json 2>&1 | q
python3 tools/router.py build/route_in.json build/route_out.json | grep -E "FAIL|round|stitch|unused|done"
$T --python tools/build_board.py --stage all --routes build/route_out.json 2>&1 | q
$T pcb drc --severity-all --schematic-parity -o build/drc.rpt single_driver.kicad_pcb 2>&1 | q | grep -E "Found"
grep -E "^\[" build/drc.rpt | sed 's/\].*/]/' | sort | uniq -c | sort -rn
