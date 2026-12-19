#!/bin/bash
# Export JLCPCB order files for the core board (root project)
# into production/jlcpcb/:
#   gerbers.zip   Gerbers (4 copper layers, mask, paste, silk, outline) and
#                 Excellon drill files: upload for the PCB quote
#   bom.csv       assembly BOM (Comment, Designator, Footprint, LCSC Part #)
#   cpl.csv       placement (Designator, Mid X, Mid Y, Layer, Rotation)
#
#   KICAD_CLI=tools/kicad-cli-bwrap.sh tools/export_jlc_core.sh
#
# Parts left out of BOM and CPL, to solder by hand: the phase wire pads,
# the battery connector (J301), the fuse holder (F302), the Core2350B (U1)
# and the Mini560 (PS301) modules, and the mounting holes.
# Run tools/validate.sh first: the BOM comes from its bom_jlcpcb.csv.
set -euo pipefail
cd "$(dirname "$0")/.."
CLI=${KICAD_CLI:-kicad-cli}
case $CLI in /*) ;; */*) CLI=$PWD/$CLI ;; esac
HAND='^(J[12]0[1-3]|J301|F302|U1|PS301|J5|H[0-9]+)$'

OUT=production/jlcpcb
mkdir -p "$OUT"
find "$OUT" -mindepth 1 ! -name README.md -delete
mkdir -p "$OUT/gerbers"
PCB=bldc_dual_driver.kicad_pcb
"$CLI" pcb export gerbers --check-zones --subtract-soldermask \
  --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
  -o "$OUT/gerbers/" "$PCB" 2>&1 | grep -vi fontconfig || true
"$CLI" pcb export drill --format excellon --excellon-units mm --excellon-oval-format alternate \
  -o "$OUT/gerbers/" "$PCB" 2>&1 | grep -vi fontconfig || true
"$CLI" pcb export pos --format csv --units mm --side both --exclude-dnp \
  -o "$OUT/pos_kicad.csv" "$PCB" 2>&1 | grep -vi fontconfig || true
(cd "$OUT/gerbers" && zip -q ../gerbers.zip ./*)

python3 - "$OUT" "$HAND" <<'EOF'
import csv, re, sys
out, hand = sys.argv[1], re.compile(sys.argv[2])
with open(out + "/pos_kicad.csv") as f, open(out + "/cpl.csv", "w", newline="") as g:
    w = csv.writer(g)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    n = 0
    for r in csv.DictReader(f):
        if hand.match(r["Ref"]):
            continue
        w.writerow([r["Ref"], r["PosX"] + "mm", r["PosY"] + "mm",
                    "Top" if r["Side"] == "top" else "Bottom", r["Rot"]])
        n += 1
with open("production/bom_jlcpcb.csv") as f, open(out + "/bom.csv", "w", newline="") as g:
    w = csv.writer(g, quoting=csv.QUOTE_ALL)
    rows = list(csv.reader(f))
    w.writerow(rows[0])
    lines = missing = 0
    for r in rows[1:]:
        refs = [x for x in r[1].split(",") if not hand.match(x)]
        if refs:
            w.writerow([r[0], ",".join(refs), r[2].split(":")[-1], r[3]])
            lines += 1
            missing += not r[3]
print("cpl.csv: %d placements; bom.csv: %d lines, %d without an LCSC number" % (n, lines, missing))
EOF
rm "$OUT/pos_kicad.csv"
ls -la "$OUT"
