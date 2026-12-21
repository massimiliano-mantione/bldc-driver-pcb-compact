#!/bin/bash
# PDFs for a manual review, into review/:
#   schematic.pdf   the schematic (A3, one sheet)
#   pcb.pdf         the board, one A4 page per view, all seen from the top
#                   (bottom-side pages are not mirrored, so coordinates line up):
#                   top assembly (silk + fab references), F.Cu, In1.Cu (GND),
#                   In2.Cu (VBAT plane, signals, GND), B.Cu (no bottom silk page: nothing on it).
#                   Every copper page carries the outline and the fab references.
#
#   tools/export_review.sh
set -euo pipefail
cd "$(dirname "$0")/.."
CLI=${KICAD_CLI:-tools/kicad-cli-bwrap.sh}
case $CLI in /*) ;; */*) CLI=$PWD/$CLI ;; esac
q() { grep -vi -E "fontconfig|^Plotted|^Done" || true; }

SCH=single_driver.kicad_sch
PCB=single_driver.kicad_pcb
OUT=review
TMP=build/review
mkdir -p "$OUT" "$TMP"
rm -f "$TMP"/*.pdf

"$CLI" sch export pdf -o "$OUT/schematic.pdf" "$SCH" 2>&1 | q

# 46 x 60 mm board on A4 landscape: x2.2 fills the page and clears the title block
P=(--scale 2.2 --include-border-title --exclude-value --check-zones)
"$CLI" pcb export pdf "${P[@]}" --mode-single -l F.Silkscreen,F.Fab,Edge.Cuts \
  -o "$TMP/1_assembly.pdf" "$PCB" 2>&1 | q
"$CLI" pcb export pdf "${P[@]}" --mode-multipage -l F.Cu,In1.Cu,In2.Cu,B.Cu \
  --cl Edge.Cuts,F.Fab -o "$TMP/2_layers.pdf" "$PCB" 2>&1 | q
pdfunite "$TMP/1_assembly.pdf" "$TMP/2_layers.pdf" "$OUT/pcb.pdf"
ls -la "$OUT"
