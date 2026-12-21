#!/bin/bash
# Export JLCPCB order files for the single-driver board into production/:
#   bom_full.csv          full BOM (Designator, Value, Footprint, LCSC, MPN, Qty)
#   bom_jlcpcb.csv        the same parts in JLCPCB columns, hand-soldered included
#   jlcpcb/gerbers.zip    Gerbers (4 copper layers, mask, paste, silk, outline)
#                         and Excellon drill files: upload for the PCB quote
#   jlcpcb/gerbers/       the files inside gerbers.zip
#   jlcpcb/bom.csv        assembly BOM (Comment, Designator, Footprint, LCSC Part #)
#   jlcpcb/cpl.csv        placement (Designator, Mid X, Mid Y, Layer, Rotation)
#
#   tools/export_jlc.sh
#
# Parts left out of the assembly BOM and CPL, to solder by hand: the
# RP2350-Zero module on its header pins (U1, not stocked by JLCPCB) and the
# through-hole connectors J4-J7 and J9 (from stock). The phase and battery
# pads, net ties, solder jumper and mounting holes have no part to place and
# are already out of the BOM and position files.
# Leaves production/jlcpcb/README.md alone (written by hand).
set -euo pipefail
cd "$(dirname "$0")/.."
CLI=${KICAD_CLI:-tools/kicad-cli-bwrap.sh}
case $CLI in /*) ;; */*) CLI=$PWD/$CLI ;; esac
HAND='^(U1|J4|J5|J6|J7|J9)$'
q() { grep -vi fontconfig || true; }

SCH=single_driver.kicad_sch
PCB=single_driver.kicad_pcb
OUT=production/jlcpcb
mkdir -p "$OUT"
find "$OUT" -mindepth 1 ! -name README.md -delete
mkdir -p "$OUT/gerbers"

"$CLI" sch export bom --exclude-dnp --fields 'Reference,Value,Footprint,LCSC,MPN,${QUANTITY}' \
  --labels 'Designator,Value,Footprint,LCSC,MPN,Qty' --group-by 'Value,Footprint,LCSC' \
  --ref-range-delimiter '' -o production/bom_full.csv "$SCH" 2>&1 | q
"$CLI" sch export bom --exclude-dnp --fields 'Value,Reference,Footprint,LCSC' \
  --labels 'Comment,Designator,Footprint,LCSC Part #' --group-by 'Value,Footprint,LCSC' \
  --ref-range-delimiter '' -o production/bom_jlcpcb.csv "$SCH" 2>&1 | q

"$CLI" pcb export gerbers --check-zones --subtract-soldermask \
  --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
  -o "$OUT/gerbers/" "$PCB" 2>&1 | q
"$CLI" pcb export drill --format excellon --excellon-units mm --excellon-oval-format alternate \
  -o "$OUT/gerbers/" "$PCB" 2>&1 | q
"$CLI" pcb export pos --format csv --units mm --side both --exclude-dnp \
  -o "$OUT/pos_kicad.csv" "$PCB" 2>&1 | q
(cd "$OUT/gerbers" && zip -q ../gerbers.zip ./*)

python3 - "$OUT" "$HAND" <<'EOF'
import csv, re, sys
out, hand = sys.argv[1], re.compile(sys.argv[2])
placed = set()
with open(out + "/pos_kicad.csv") as f, open(out + "/cpl.csv", "w", newline="") as g:
    w = csv.writer(g)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in csv.DictReader(f):
        if hand.match(r["Ref"]):
            continue
        w.writerow([r["Ref"], r["PosX"] + "mm", r["PosY"] + "mm",
                    "Top" if r["Side"] == "top" else "Bottom", r["Rot"]])
        placed.add(r["Ref"])
bommed = set()
with open("production/bom_jlcpcb.csv") as f, open(out + "/bom.csv", "w", newline="") as g:
    w = csv.writer(g, quoting=csv.QUOTE_ALL)
    rows = list(csv.reader(f))
    w.writerow(rows[0])
    lines = missing = 0
    for r in rows[1:]:
        refs = [x for x in r[1].split(",") if not hand.match(x)]
        if refs:
            w.writerow([r[0], ",".join(refs), r[2].split(":")[-1], r[3]])
            bommed.update(refs)
            lines += 1
            missing += not r[3]
print("cpl.csv: %d placements; bom.csv: %d lines, %d parts, %d without an LCSC number"
      % (len(placed), lines, len(bommed), missing))
if placed != bommed:
    print("MISMATCH: only in CPL %s; only in BOM %s"
          % (sorted(placed - bommed), sorted(bommed - placed)))
    sys.exit(1)
EOF
rm "$OUT/pos_kicad.csv"
ls -la "$OUT" "$OUT/gerbers"
