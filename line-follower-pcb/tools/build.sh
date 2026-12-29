#!/bin/bash
# Regenerate the schematic and libraries, then ERC, netlist and PDF in build/.
# Overwrites line-follower-pcb.kicad_sch: stop using it once that is edited by hand.
set -eo pipefail
cd "$(dirname "$0")/.."
T=tools/kicad-cli-bwrap.sh
P=line-follower-pcb
q() { grep -v -i fontconfig || true; }
mkdir -p build
python3 tools/gen_line_follower.py
$T sch erc --severity-all --exit-code-violations -o build/erc.rpt $P.kicad_sch 2>&1 | q
$T sch export netlist -o build/$P.net $P.kicad_sch 2>&1 | q
$T sch export pdf -o build/$P.pdf $P.kicad_sch 2>&1 | q
