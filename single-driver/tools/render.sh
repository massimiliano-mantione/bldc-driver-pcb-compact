#!/bin/bash
# Plot each copper layer (+ outline, fab refs) to build/<layer>.png: render.sh [board] [px-width]
cd "$(dirname "$0")/.."
BRD=${1:-single_driver.kicad_pcb}; PX=${2:-3600}
T=tools/kicad-cli-bwrap.sh
mkdir -p build/svg
for L in F.Cu In1.Cu In2.Cu B.Cu; do
  n=$(echo $L | tr 'A-Z.' 'a-z_')
  rm -f build/svg/$n.svg
  $T pcb export svg --mode-single --page-size-mode 2 --exclude-drawing-sheet \
     -l "$L,Edge.Cuts" -o build/svg/$n.svg "$BRD" 2>&1 | grep -v -i -E "fontconfig|^$|Plotted|Done" 
  f=build/svg/$n.svg
  inkscape "$f" --export-type=png --export-background=white --export-width=$PX -o build/$n.png >/dev/null 2>&1
done
ls -la build/*_cu.png | awk '{print $5, $9}'
