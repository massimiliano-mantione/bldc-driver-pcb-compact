# To do: replace C7 and improve its routing

Status: done in revision 2.1 (2026-12-28), except the polarity check in the JLCPCB preview, which is done when ordering.

- Part: KNSCHA 118EC454 (LCSC C46528106), hybrid polymer, 100 µF / 35 V, 35 mΩ, 2 A ripple at 100 kHz, 6.3 × 7.7 mm: same footprint.
- C7 is turned by 180°. Pad 1 is in a 5 mm wide F.Cu VBAT pour from J10, with 12 vias to the In2 and B.Cu VBAT planes. Pad 2 has 8 GND vias, 1.4 mm from its centre line.

The original note follows. C7 is the board's only bulk capacitor, on VBAT.

## Why

C7 damps the battery-lead inductance against the bridge ceramics (C20–C25). Without damping, that LC circuit can ring above the FETs' 30 V limit on hot plug or hard braking (see `../../bldc-dual-driver/docs/design-notes.md`). The present part and its connection are both weak:

- **Part:** RVT1V101M0607 (LCSC C72478), 100 µF / 35 V, 6.3 × 7.7 mm, a general-purpose electrolytic. The review (`review-findings-agy.md`, item 3) lists its ripple rating as 69 mA RMS at 120 Hz.
- **Load:** a rough estimate puts several hundred mA RMS of 25 kHz ripple in C7 at full load. It depends on C7's ESR, the battery leads and the ceramics' capacitance under bias, so redo it with the new part's data.
- **VBAT side:** pad 1 reaches J10 only through one F.Cu track, 0.5 mm wide and about 5.5 mm long. It has no vias to the In2 VBAT plane.
- **GND side:** pad 2 has no GND via within 3.2 mm (review figure).

## Replacement part

- Low-ESR electrolytic, or hybrid / conductive polymer, SMD.
- 35 V rating preferred; 25 V is the minimum for 4S (16.8 V) and leaves little room for ringing.
- 100 µF or more, and at least 1 A RMS ripple at 100 kHz.
- ESR of a few tens of mΩ. Don't pick the lowest available: the ESR provides the damping.
- In stock at JLCPCB. Check the height and the ripple figure in the manufacturer's datasheet.
- A 6.3 × 7.7 mm part keeps the present footprint. A candidate if 8 × 10.5 mm fits: Rubycon 35TKV220M8X10.5 (C2162971, 220 µF / 35 V, 80 mΩ), used in the dual driver's design notes. Its ripple rating and stock are unchecked.

## Routing

- VBAT: replace the track with a wide F.Cu pour from pad 1 to J10, plus several 0.6 / 0.3 mm vias to the In2 VBAT plane.
- GND: several 0.6 / 0.3 mm vias to In1 right beside pad 2.
- The In2 VBAT plane does not reach pad 1: in layout coordinates it ends at y = 53.5, and the pad is centred at (33.2, 55.7).
- Try first: turn C7 by 180° (rotation 270 in `layout.py`). Pad 1 then sits at about (33.2, 50.3), over the VBAT plane and level with J10, and pad 2 is at the rear, in the GND area. This holds for the present footprint. Otherwise, extend the plane under pad 1.
- Keep the heat-shrink slots beside J10, mounting hole H4 and the LM75B (U3) clear.

## Where to change it

`tools/build.sh` overwrites the schematic and the board, so edit the generator, not the KiCad files:

- `tools/gen_single.py`: the `sh.place("CP", "C7", ...)` call (value, footprint, LCSC, MPN) and the footprint list, if the footprint changes.
- `tools/layout.py`: `put("C7", 33.2, 53.0, 90)` for the position.
- `tools/build_board.py`: `VBAT_PLANE` for the In2 outline. Add the pour and the vias here; the present C7 track comes from `tools/router.py`.

## Done when

1. `tools/build.sh` gives 0 ERC violations, 0 DRC errors and 0 unconnected items, and `tools/check_board.py` passes.
2. The F.Cu and In2 renders show the wide VBAT connection and the vias at both pads.
3. `tools/export_jlc.sh` and `tools/export_review.sh` have been run again, and the new part is in the BOM.
4. C7's polarity is checked in the JLCPCB preview (pad 1 is VBAT).
