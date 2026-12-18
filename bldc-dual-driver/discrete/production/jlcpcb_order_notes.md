# JLCPCB order notes: BOM review (simulated order)

Written 2026-12-16. New file only; no project file was modified (a routing
session was running in parallel). Candidates below come from a public
third-party index of the JLCPCB parts library (`jlcsearch.tscircuit.com`,
`/components/list.json?search=...`, `/resistors/list.json`,
`/capacitors/list.json`). JLCPCB has no public parts-search API without an
account/key. Only generic part queries were sent (values, packages, MPNs).
"Stock None" in the index means unknown, not zero. **Re-check stock and
extended/basic status in the JLCPCB BOM review before relying on any entry.**
Nothing here has been checked against the board quantity ordered.

Current BOM: `discrete/production/jlcpcb/bom.csv` (columns Comment,
Designator, Footprint, LCSC Part #). Many rows have an empty LCSC column; the
LCSC numbers below must be chosen in the BOM review UI (or written into the
CSV later).

## Order settings (from earlier discussion)
- 4 layers, 1.6 mm (board file says 1.6; no stackup defined).
- Inner copper 1 oz minimum (design-notes.md ~l.424: 0.5 oz inner would drop
  ~0.15 V / ~2 W on VBAT). Outer 2 oz optional; check the 0.1 mm track/space
  rule against JLCPCB's 2 oz limits first.
- Upload: Gerber zip on the PCB page; BOM + CPL on the next page (assembly).
- Hand-soldered, not JLCPCB: Core2350B, Mini560 (design-notes l.219).

## 1. "HASL's uneven surface can cause tombstoning ... select ENIG"
Row: C110,C111,C112,C210,C211,C212 (1nF C0G, 0402).
HASL leaves a domed, uneven solder surface on pads. Very small two-terminal
parts (0402 and below) can then lift one end during reflow (tombstoning).
JLCPCB's assembly check flags it for the chosen part. Options:
1. Select **ENIG** surface finish on the PCB page (flat pads; costs extra and
   is the intended fix). Harmless for this design.
2. Or pick a different 1nF part/package (e.g. a basic 0402 part may not
   trigger it). Unknown which part was selected in the session; the warning
   is attached to that specific choice.
Other 0402 rows (R's) were not flagged.
1nF **C0G** candidates (design wants C0G; do not swap in X7R without
checking the circuit):
- C76947 Murata GRM1555C1H102JA01D, C0G 50 V 5 %, stock ~410k, extended.
- C343059 C1005C0G1E102JT000F (TDK), C0G 25 V 5 %, stock ~28.7k, extended.
- C53547 0402CG102J500NT, C0G 50 V 5 %, stock unknown, extended.
- (X7R only, not equivalent: C1523 basic, stock 3.7M.)

## 2. Shortfall parts: alternatives
Shortfall depends on board quantity; pick parts with large stock.

| Designator(s) | Need | Candidates (LCSC) |
|---|---|---|
| R101-R106,R201-R206 (12x) | 10R 0402 | **C25077** 0402WGF100JTCE 1 % (basic, stock unknown); C48996766 CL0402FN10RP 1 % (stock ~20k, ext); C25139 0402WGJ0100TCE 5 % (ext) |
| R302 | 12k 1 % 0402 | **C25752** 0402WGF1202TCE (basic, stock unknown); C215763 ERA2AEB123X 0.1 % (stock ~9k, ext) |
| RB | check its value in schematic (not looked up) | (not searched) |
| C107, C207 | 100uF/35V electrolytic 6.3x7.7 SMD | C72478 RVT1V101M0607 (stock ~436k); C2836442 RVT100UF35V67RV0034 (~404k); C2836437 RVE100UF35V67RV0072 (~346k); C46550467 MA35V100M6X8 (~273k). Footprint matches D6.3xL7.7 |
| F301 | PTC 1.1 A hold / 2.2 A trip, 1206 | **C126818** 1206L110THYR: 1.1 A / 2.2 A, 8 V, stock ~18k (rail is 5 V; original C523825 was 16 V). Alt (not equal): C19108402 nSMD100-30V 1 A hold. C523825 stock was 2 |
| J302 | JST S2B-PH-SM4-TB | C295747 (original) stock was 2. Clone: **C54582899** XY-S2B-PH-SM4-TB, stock ~4.5k. Verify dimensions/pin pitch against the original (5.5 mm height noted in design-notes l.82) |
| L401 | 3.3 uH, 2016 (0806 imperial) | Design notes (l.239) say it **must** be the polarity-marked Abracon AOTA-B201610S3R3-101-T (C42411119, stock unknown/none in index); this part is a RP2350 core-regulator inductor. Same-size 3.3 uH alternatives: C98336 MPL2016S3R3MHT (1.2 A, 120 mohm, stock ~5k), C2042572 VLS201612HBX-3R3M-1 (1.57 A, 174 mohm, ~3.8k), C2858484 YHNR2016-3R3M, C48945476, C48945475. **Do not substitute without checking the RP2350 hardware design guide (inductance, DCR, Isat, polarity marking).** |
| U102, U202 | LM75B, SOIC-8 | **C34565** LM75BD,118 (NXP, +-2 C, stock ~2.6k); C725792 LM75BD(UMW) (+-3 C, ~5.8k); C913837 LM75BIMX-5/NOPB (TI, 9-bit, **different part: not pin/function-identical assumptions**, check). MSOP-8 variants (e.g. C2837470) do not fit the SOIC-8 footprint |

## 3. Unmatched parts: LCSC numbers to assign
| Designator(s) | Part | LCSC | Notes |
|---|---|---|---|
| J1, J2 | JST SM03B-GHS-TB, 3-pin | **C514175** SM03B-GHS-TB(LF)(SN), stock ~12k | alt clone C54582898 XY-SM03B-GHS-TB |
| J3, J4 | SM06B-GHS-TB, 6-pin | **C133065** SM06B-GHS-TB(LF)(SN), stock ~35k | alt clone C51940119 |
| J401 | SM08B-GHS-TB, 8-pin | **C42376901** SH-SM08B-GHS-TB(LF)(SN), stock ~70k | clone/second-source of JST; original JST not in the index. Check pitch/footprint |
| RS101-103, RS201-203 | 2 mohm 1 % 2512, >= 2 W | **C2994640** HoLLR2512-3W-2mR-1% (stock ~153k); C7420017 FPM253WFR002TML (~135k); C5350674 PEWF2512F2L00Q9 5 W (~100k); C695817 ASR-K-3-2F 5 W (~71k) | design: 20 A -> 0.8 W peak; 2512 3 W is enough. 2512 Kelvin 4-wire pads: confirm the footprint pad layout matches the chosen part (two-terminal vs 4-terminal) |

## Next steps
1. In the BOM review, assign the LCSC numbers above (or choose own).
2. Decide ENIG vs. alternative 1nF part.
3. Confirm quantities, extended-part fees, and re-run the placement preview
   (rotation of ICs and polarised parts).
4. Optionally write chosen LCSC numbers into `bom.csv` (not done here).

## Update 2 (after the second BOM review)
`bom.csv` now has an LCSC number on every row (applied from sections 1-3 above:
R8 was taken as the "RB" in the shortfall list, C101/C201 got C1622). Rows were
CRLF-terminated in the original and still are. `cpl.csv` was never changed
(no designator/footprint changes).

Remaining review items and what was done:
- **L401 shortfall** (C42411119 out of stock): replaced with **C2042572**
  TDK VLS201612HBX-3R3M-1 (3.3 uH, 1.57 A, 174 mohm, shielded, 2016, stock
  ~3.8k). The design notes (l.239) require the polarity-marked Abracon part
  per the RP2350 hardware guide, so this is a **deliberate deviation**:
  before building real boards check the RP2350 datasheet's inductor limits
  (3.3 uH, DCR, Isat) against this part. Fallbacks: C98336 MPL2016S3R3MHT
  (multilayer, 120 mohm, 1.2 A, ~5k), C2858484 YHNR2016-3R3M. The CPL
  rotation for L401 (90 deg) is unchanged; the footprint is still the Abracon
  one, so check pad fit in the placement preview.
- **"Multiple lines matched to the same part" (J1-J4)**: caused by two BOM
  rows with the same LCSC number. Merged: `J1,J2` -> C514175 (one row) and
  `J3,J4` -> C133065 (one row). Rule: one BOM row per LCSC number.
  Row names are now "CAN A / CAN B" and "ENC1 / ENC2 (SPI bus 1 / 2)".
- Backups of earlier BOM versions were only in the session scratchpad
  (not durable); this directory is not in a git repo from the shell's view.

## Update 3: C107/C207 are "Standard Only" (decision for future sessions)
Evidence: screenshot `jlcpcb/C107-C207-issue.png` shows C72478
(RVT1V101M0607, 100uF/35V, SMD D6.3xL7.7) with **PCBA Type: Standard Only**.
That is a property of the part and forces standard assembly (about $25 setup
per assembly side; all 137 placements are Top, so one side) for the whole
order. No explanation is shown beyond the label. Economic-eligibility of
other 100uF/35V parts cannot be read from the jlcsearch index; it can only be
seen in the JLCPCB UI (Search Part tab, "PCBA Type" column).

**Decision (user, 2026-12-16): hand-assemble C107 and C207.**
- Do NOT edit `bom.csv` / `cpl.csv` for this. At order time, untick/exclude
  C107 and C207 in the BOM/placement review (the checkbox on their row), then
  simulate the order to see the cost with and without them. Other rows may
  still be Standard Only; check each row's PCBA Type.
- Keep the **SMD footprint** `CP_Elec_6.3x7.7` and solder the same SMD part
  (e.g. C72478, or any 100uF/35V D6.3xL7.7) by hand from LCSC/other source.
  Through-hole radial caps were considered and rejected for now: they would
  need a footprint change and re-routing (the board was in routing in another
  session), and they are taller. If through-hole is wanted later, it is a PCB
  change (new footprint, drill, keep-outs near the power stage), not a BOM one.
- If the order is placed with them excluded, buy 2 spare parts too.
- If every economic-eligible alternative fails, the fallback is to accept
  standard assembly (one side, $25 once) and put C72478 back in the BOM
  (it is still in `bom.csv`).

## Update 4: JLCPCB warning about the RP2350 crystal / inductor (ignored for cost simulation)
Warning text: "Your current design does not use the recommended crystal and
polarised inductor circuitry for the RP2350. For optimal performance, we
recommend following the Raspberry Pi RP2350 hardware design guide."
Link given: https://datasheets.raspberrypi.com/rp2350/hardware-design-with-rp2350.pdf

Decision (user, 2026-12-16): ignore it for the simulated cost order.
Context for a future session / a real order:
- Most likely trigger: **L401**, which was swapped from the polarised Abracon
  AOTA-B201610S3R3-101-T (C42411119, out of stock) to the non-polarised TDK
  VLS201612HBX-3R3M-1 (C2042572). See Update 2. The warning is probably
  JLCPCB matching the BOM against that guide, not a DRC of the board.
- The crystal: design-notes l.240 says Y401 is Abracon ABM8-272-T3
  (C20625731, 12 MHz) with 15 pF C0G caps and 1k in XOUT, which was chosen to
  follow the guide. The warning text does not say which part triggered it, so
  this is unverified; the PDF has not been read in this session.
- Before ordering real boards: read the guide's sections on the crystal
  (load caps, series resistor) and the core-regulator inductor (inductance,
  DCR, polarity/shielding), and either restore the Abracon inductor when it is
  back in stock or document why the substitute is acceptable.

## Update 5: modal "package (0201), temperature... only available for Standard PCBA"
Modal text: "Due to limits in package (0201), temperature and other certain
conditions, this part is only available for Standard PCBA service. Economic
PCBA has been chosen. If you want to place this part, please switch to the
Standard PCBA." The modal did not name the part (as reported by the user).
- The BOM contains **no 0201 part** (smallest are 0402), so "0201" is generic
  template text; the cause is a part the Economic service rejects (package,
  temperature range, or other conditions). Not determined from files.
- Find it in the BOM review table: rows that are Standard-only carry a blue
  "Standard Only" link in the last column (as on the C107/C207 row), and the
  detail panel shows "PCBA Type". Replace or hand-solder those parts.
- **Possible wrong LCSC number to verify: C2864968 (U101,U201, DRV8323SRTAR).**
  The jlcsearch index lists C2864968 as UCC28704DBVT-1 (SOT-23-6 flyback
  controller), not a VQFN-40 DRV8323S. The number came from the project docs
  (design-notes l.212, docs/bom.csv, motor_driver.kicad_sch). Open the U101
  row in the BOM review and check the MFR part number and package; if it is
  wrong, find the right DRV8323SRTAR number in JLCPCB's Search Part (the
  index has no DRV8323 entry), then fix `bom.csv` and the schematic LCSC field.

## Update 6: DRV8323SRTAR LCSC number corrected (user-provided, verified)
User supplied **C701784**. The jlcsearch index confirms: C701784 =
DRV8323SRTAR, WQFN-40-EP(6x6), 6-60 V, SPI, three-phase gate driver (stock
unknown). The old C2864968 was a different part (UCC28704DBVT-1) and was wrong.
- `discrete/production/jlcpcb/bom.csv` row U101,U201 updated to C701784.
- NOT updated (stale C2864968 remains; fix when the routing session is done):
  `discrete/motor_driver.kicad_sch` (LCSC property), `tools/gen_project.py:550`,
  `docs/bom.csv`, `docs/design-notes.md:212`, and the other generated BOMs
  (`discrete/production/bom_full.csv`, `bom_jlcpcb.csv`, and copies under
  `production/` and `rp2350b-bare/production/`). Regenerating the BOMs from
  the schematic would otherwise reintroduce the wrong number.
