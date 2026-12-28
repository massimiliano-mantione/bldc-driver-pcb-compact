# Review Findings — `single-driver` (Rev 2)

Independent review of the final KiCad project outputs:
- [single_driver.kicad_pcb](single_driver.kicad_pcb) (`46.0 × 60.2 mm`, 4 layers, `1.6 mm` thickness)
- [single_driver.kicad_sch](single_driver.kicad_sch)
- [lib/](lib/) (`single_driver.kicad_sym` and `single_driver.pretty/`)
- [review/pcb.pdf](review/pcb.pdf) and [review/schematic.pdf](review/schematic.pdf)
- [production/](production/) (`bom_full.csv`, `jlcpcb/bom.csv`, `jlcpcb/cpl.csv`, `jlcpcb/gerbers/`, `jlcpcb/README.md`)
- [build/drc.rpt](build/drc.rpt) and [build/erc.rpt](build/erc.rpt)

No generator scripts were inspected and no existing project files were modified.

> **Note:** The PNG renders in `build/` (`f_cu.png`, `in2_cu.png`, etc.) are older (`11:07`) than the final PCB, PDFs, and Gerbers (`16:51`), so all visual checks used [review/pcb.pdf](review/pcb.pdf) and [review/schematic.pdf](review/schematic.pdf).

---

## High Severity — Fix Before Ordering / First Power-Up

### 1. Waveshare RP2350-Zero has no onboard USB VBUS diode (USB backfeeding risk)
- [README.md](README.md) flags this as an assumption to verify: *"`D1` assumes the module's own VBUS diode keeps USB and external 5 V from fighting."*
- On the official Waveshare RP2350-Zero schematic, the `5V` pin (`U1.1`) connects directly to USB Type-C `VBUS` (and into the `ME6217C33M5G` 3.3 V LDO) **with no blocking diode**.
- With `D1` (`B5819W`) in place:
  - USB `VBUS` **cannot** backfeed `J6` (`+5V`) or `J9` (`EDF ESC` middle pin) — blocked by `D1`.
  - External 5 V **can** backfeed the USB host port if `V_ext - Vf(D1) > V_USB` (e.g., `5.2–5.4 V` on `J6` while plugged into a `4.8–5.0 V` laptop or hub port).
- **Recommendation:** Either document strictly *do not connect a standard USB cable while external 5 V > ~5.1 V is applied* (use a power-cut USB adapter for debugging), or add a proper power-mux / ideal diode if simultaneous USB + external 5 V is required.

### 2. Completely blank silkscreen (no polarity, pin labels, or references)
- [single_driver.kicad_pcb](single_driver.kicad_pcb) contains **0 `gr_text` objects** and **0 visible footprint `Reference` properties** on `F.SilkS` (only component outlines and pin-1 triangles are present).
- Missing critical markings:
  - **`J10` / `J11` (battery pads):** no `+` / `−` label. Swapping battery polarity will immediately destroy the board (no fuse or reverse-polarity protection).
  - **`J6` (`5V IN`):** no `GND` / `5V` label.
  - **`J4` / `J5` (`CAN A` / `CAN B`):** no `H` / `L` / `G` label.
  - **`J7` (`ENC` SPI):** no pin labels (`3V3`, `CS`, `SCK`, `MOSI`, `MISO`, `GND`).
  - **`J9` (`EDF ESC` / servo):** no `S` / `+` / `−` label.
  - **`J1`–`J3`:** no phase `A` / `B` / `C` labels.
  - **`JP1`:** no `TERM` / `120R` label.
- **Recommendation:** Add polarity and pin markings for all connectors and solder pads on `F.Silkscreen` (and optionally `+` / `−` on `B.Silkscreen` for `J10`/`J11`).

### 3. `C7` (only bulk electrolytic) is fed through a thin `0.5 mm` trace and has a low ripple rating
- On `F.Cu` ([review/pcb.pdf](review/pcb.pdf), page 2), `C7.1` (`VBAT`, `+` pad at `(133.20, 155.70)`) has **no vias to the `In2.Cu` `VBAT` plane** — it reaches `J10` (`BATT+`) solely via a ~`5.5 mm` long, **`0.50 mm` wide** `F.Cu` trace running right beside the `J10` slot.
- `C7.2` (`GND`, `(133.20, 150.30)`) has **no GND via within `3.2 mm`**.
- In [production/bom_full.csv](production/bom_full.csv), `C7` (`RVT1V101M0607`, LCSC `C72478`) is a general-purpose SMD electrolytic rated for only **69 mA RMS @ 120 Hz** (`105 °C`). While the three `10 µF/50 V` MLCCs (`C21`, `C23`, `C25`) handle most high-frequency switching ripple, `C7` is meant to damp battery-lead inductance and ringing.
- **Recommendation:** Replace `C7` with a low-ESR, higher-ripple electrolytic (or hybrid/polymer capacitor), connect `C7.1` to `VBAT` with a wide pour and multiple vias to `In2.Cu`, and place dedicated GND vias right beside `C7.2`.

### 4. `In2.Cu` `VBAT` plane neck-downs and copper-weight risk at 18 A
- Vertical-slice measurement of the filled `In2.Cu` `VBAT` polygon shows neck-downs to:
  - **`4.9–5.3 mm`** entering `J10` (`X = 137.0–138.5 mm`)
  - **`5.1 mm` max contiguous width** (`6.1 mm` total) near `X = 116.0–116.5 mm` (pinched by the `SPB`/`SNB` cutout and the column of GND vias beside `RS2.2`)
  - **`5.8 mm` max contiguous width** near `X = 130.0 mm`
- `J10` (`BATT+`) connects to the half-bridges **solely on `In2.Cu`** (`F.Cu` and `B.Cu` only carry the `0.5 mm` stub to `C7.1`).
- IPC-2221 conservative baseline estimates (actual ΔT with adjacent GND planes is typically ~50–65% of IPC):
  - **0.5 oz inner copper** (JLCPCB default 4-layer stackup unless upgraded): `5.0 mm` width is ~**6.9 mΩ / 30 mm** (`3.1 A` @ ΔT = `20 °C`, `4.3 A` @ ΔT = `40 °C`). **Not adequate for 18 A peaks.**
  - **1.0 oz inner copper** (as requested in [production/jlcpcb/README.md](production/jlcpcb/README.md) and `single_driver-job.gbrjob`): ~**3.4 mΩ / 30 mm** (`5.2 A` @ ΔT = `20 °C`, `7.0 A` @ ΔT = `40 °C`). Workable for *short* 18 A peaks, tight for sustained or repeated high-duty operation.
- **Recommendation:** Explicitly select **1 oz inner copper** (and ideally 2 oz outer) when ordering, and widen the `VBAT` entry/corridor or add parallel `VBAT` copper on `F.Cu`/`B.Cu` where space allows.

---

## Medium Severity — Signal Integrity, Layout & Component Robustness

### 5. `B.Cu` analog and logic tracks run directly over the `In2.Cu` `VBAT` plane
- Under the `0.2 / 1.065 / 0.2 mm` stackup stated in [README.md](README.md), the closest reference plane to `B.Cu` tracks is **`In2.Cu` (`0.2 mm` prepreg)**, not `In1.Cu` GND (`1.065 mm` core away).
- Measured lengths of `B.Cu` tracks directly overlapping the `In2.Cu` `VBAT` plane:
  - `/SOB`: **16.7 / 21.4 mm (78%)** *(analog current-sense output)*
  - `/SOC`: **10.9 / 24.0 mm (45%)** *(analog current-sense output)*
  - `/I2C_SDA`: **17.8 / 30.2 mm (59%)**
  - `/I2C_SCL`: **16.0 / 21.6 mm (74%)**
  - `/DRV_ENABLE`: **10.9 / 14.2 mm (77%)**
  - `/INHC`: **3.5 / 6.4 mm (55%)**
  - `/INHA`: **3.6 / 9.1 mm (40%)**
  - `/SPI_SCK`: **4.2 / 47.5 mm (9%)**
  - `+3V3`: **5.1 / 48.8 mm (10%)**
- This couples switching noise from `VBAT` into `SOB`/`SOC` and creates impedance/return-path discontinuities wherever tracks cross the `In2.Cu` `VBAT`/`GND` boundary.
- **Recommendation:** Route at least `SOA`/`SOB`/`SOC` over GND (e.g., on `In2.Cu` inside the GND pour, shielded from `F.Cu` by `In1.Cu` and from below by `B.Cu` GND).

### 6. `+5V` trace to `J9` (servo/ESC middle pin) is undersized for servo loads
- `+5V` runs **45.5 mm on `B.Cu` at `0.50 mm` width** from `J6.2` to `J9.2` (~`52 mΩ` @ `65 °C` on 1 oz copper; IPC-2221: `~1.4 A` @ ΔT = `10 °C`, `~2.0 A` @ ΔT = `20 °C`).
- Acceptable for an EDF ESC (middle pin disconnected) or a tiny micro servo, marginal for digital/high-torque servos pulling 1.5–3 A stall bursts (~`100–150 mV` drop plus local heating).
- **Recommendation:** Widen the `+5V` path to `≥1.0–1.5 mm` if servo use is expected.

### 7. Decoupling capacitors placed farther than ideal from their IC pins
Exact pad-to-pad center distances from [single_driver.kicad_pcb](single_driver.kicad_pcb):

| Pair | Distance | Notes |
|---|---:|---|
| `U1.1 (5V)` → `C34.1 (10 µF)` | **19.25 mm** | `C34` sits near `D1`, on the opposite side of `U1` from pin 1 |
| `U2.9 (SPA)` → `C10.1 (1 nF)` | **9.71 mm** | Phase A CSA filter cap far from amplifier pins |
| `U2.4 (VM)` → `C3.1 (100 nF)` | **9.01 mm** | Routed via `In2.Cu` through single vias instead of directly on `F.Cu` |
| `U3.8 (+Vs)` → `C30.1 (100 nF)` | **7.12 mm** | `LM75B` bypass cap on the opposite side of `U3` |
| `U2.4 (VM)` → `C4.1 (10 µF)` | **6.28 mm** | Bulk `VM` cap; no local GND via beside `C3.2`/`C4.2` |
| `U2.19 (SPC)` → `C12.1 (1 nF)` | **5.92 mm** | Phase C CSA filter cap |

*(For comparison, `U4.3 → C31.1 = 1.84 mm`, `U2.33 → C6.1 = 2.11 mm`, `U2.1 → C1.2 = 2.32 mm`, `U1.3 → C33.1 = 2.43 mm`, `U2.24 → C5.1 = 2.68 mm` are all good.)*
- **Recommendation:** Move `C3` (`100 nF` `VM`), `C4` (`10 µF` `VM`), `C10`, and `C12` closer to `U2` on `F.Cu`, and add GND stitching vias directly at `C3.2` and `C4.2`.

### 8. Shared `SPI_MISO` open-drain pull-up (`R10 = 4.7 kΩ`) and long routed SPI bus
- `DRV8323S` `SDO` is open-drain and shares `SPI1` with the off-board magnetic encoder cable (`J7`).
- Total routed lengths: `/SPI_SCK` **67.6 mm**, `/SPI_MOSI` **57.1 mm**, `/SPI_MISO` **54.6 mm** (switching between `F.Cu`, `In2.Cu`, and `B.Cu`).
- With typical encoder cable capacitance (`50–100 pF`) plus trace capacitance, `4.7 kΩ × 100 pF ≈ 470 ns` RC rise time — marginal above ~1 MHz when reading DRV8323S registers (TI's `BOOSTXL-DRV8323RS` uses **`1.5 kΩ`**).
- **Recommendation:** Lower `R10` to **`1.5–2.2 kΩ`**, or cap DRV8323S SPI clock at `≤1 MHz` in firmware.

### 9. CAN pair (`CANH` / `CANL`) routed uncoupled across different layers
- `/CANH` is **34.0 mm** (almost all on `B.Cu`, routing right past `J6.2` `+5V`).
- `/CANL` is **27.5 mm** (`16.4 mm` on `In2.Cu`, `10.6 mm` on `B.Cu`).
- Likely functional at 1 Mbit/s on a `<1 m` bus, but has **6.5 mm length skew**, a large differential loop area, and avoidable proximity to `J6` `+5V`.
- **Recommendation:** Route `CANH` and `CANL` together as a tight pair on the same layer.

### 10. `R20` (`120 Ω` CAN terminator) is `0402` (`62.5 mW`)
- `0402WGF1200TCE` is rated `1/16 W` (`62.5 mW`). Normal CAN dominant duty cycle stays below this, but a stuck-dominant bus or miswiring can dissipate `~75 mW` (`~3 V² / 120 Ω`).
- **Recommendation:** Upgrade `R20` to `0603` or `0805` for fault margin.

---

## Low Severity — Mechanical, Library & Order Checks

### 11. Three DRC `silk_over_copper` warnings (DFN-8 pin-1 triangles)
- Confirmed in [build/drc.rpt](build/drc.rpt): pin-1 silkscreen polygons of `Q1`, `Q3`, and `Q5` overlap pad 8 (`SHx`) of `Q2`, `Q4`, and `Q6`.
- Clipped by solder mask during fabrication (harmless electrically, easy cleanup).

### 12. `U2` footprint EP slightly smaller than TI `RTA0040B` package EP
- Footprint: [Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias.kicad_mod](lib/single_driver.pretty/Texas_RHA0040B_VQFN-40-1EP_6x6mm_P0.5mm_EP4.15x4.15mm_ThermalVias.kicad_mod) (`4.15 × 4.15 mm` exposed pad land).
- TI's `RTA0040B` package specifies a `4.5 × 4.5 mm` EP. The smaller PCB land reduces solder-bridge risk (safe), with slightly smaller thermal contact area (`17.2` vs `20.25 mm²`).

### 13. MOSFET voltage margin and thermal headroom (`AON7544`, `30 V`)
- On 4S LiPo (`16.8 V` full charge), `30 V` `VDS` gives `13.2 V` (`1.79×`) margin — adequate with clean wiring and solid local decoupling (`C20–C25`), tight under hard regenerative braking or inductive spikes from long battery leads.
- At `18 A` *peak* sine (`12.7 A RMS`), conduction loss is ~`0.61 W`/FET (~`3.6 W` total, assuming `Rds(on) ≈ 7.5 mΩ` @ `100 °C`) — fine for brief peaks. Sustained `18 A RMS` (~`7.3 W+` conduction plus switching) will overheat on a `46 × 60 mm` PCB without a heatsink.

### 14. `J9` housing clearance to `U1` and components under `U1`
- `U1` bottom edge is at `Y = 129.75 mm`; `J9` pins are at `Y = 131.60 mm` (`0.58 mm` clearance to a standard `2.54 mm` Dupont connector housing). Works if `J9` is soldered straight.
- Components overlapping `U1`'s courtyard (`C32`, `R10–R14`, `R16`, `R21`, `R22`) are all `0402` (~`0.35–0.5 mm` tall). **Do not solder the RP2350-Zero flat as a castellated module** — its underside contains the RP2350A, flash, crystal, and inductor (~`1.0–1.2 mm` tall), which will collide. Use standard `2.54 mm` headers with the `2.5 mm` plastic spacer as planned.

### 15. Minor documentation, stackup, and BOM discrepancies
- [production/jlcpcb/gerbers/single_driver-job.gbrjob](production/jlcpcb/gerbers/single_driver-job.gbrjob) exports KiCad's default symmetric `0.48 / 0.48 / 0.48 mm` dielectrics instead of the `0.2 / 1.065 / 0.2 mm` stackup described in [README.md](README.md).
- `RS1–RS3`: Value says `2mR/2W 1%`, while MPN says `HoLLR2512-3W-2mR-1%` (`C2994640`) — either rating has ample headroom at 18 A.
- `C2`, `C6`: Value says `1uF/25V`, while LCSC `C15849` (`CL10A105KB8NNNC`) is actually **50 V X5R** (higher rating than labeled).
- Solid zone connections (`pad_conn=yes`, no thermal reliefs) are used on all pours, so hand-soldering GND pins on `J4–J7`, `J9`, and `U1` will require a hot iron with good thermal mass.
- Double-check rotations of `U2`, `U3`, `U4`, `Q1–Q6`, `D1`, and `C7` in JLCPCB's placement preview, as KiCad CPL rotations often differ by 90°/180°.

---

## Verified Correct

- **`U1` (Waveshare RP2350-Zero) footprint and orientation:** Dimensions match [docs/rp2350-zero-dimensions.png](docs/rp2350-zero-dimensions.png) (`15.24 mm` side column spacing, `2.54 mm` grid, `1.59 mm` USB-edge offset). Rotated `-90°` (USB facing right, pin 1 `5V` at top-right), all 23 pin assignments match [docs/rp2350-zero-pins.png](docs/rp2350-zero-pins.png) (ADC0–3, SPI1, I2C0, PWM3A/3B/4A, PWM1A).
- **`U2` (`DRV8323SRTAR`) pinout:** Pins 1–40 match TI SLVSDJ3D (including `AGND=32`, `CAL=31`, `PGND=40`, `CPL=1`, `CPH=2`, `VCP=3`, `VM=4`, `VDRAIN=5`, phases A/B/C, `SOA/B/C=23/22/21`, `SCLK=28`). `C2` (`VCP` cap) is properly wired between `VCP` and `VBAT` (`VM`), not GND.
- **Component polarities and footprints:**
  - `D1` (`B5819W`, SOD-123): pad 1 cathode = `/5V_MCU`, pad 2 anode = `+5V`.
  - `C7`: pad 1 (`+`) = `VBAT`, pad 2 (`−`) = `GND`.
  - `Q1–Q6` (`AON7544`): `S = 1–3`, `G = 4`, `D = 5–8 + EP`; bottom-side `pad 9` has no `B.Mask` opening (properly covered by solder mask).
  - `J9`: `S / +5V / GND` standard servo pin order.
  - `NT1–NT3`: net-tie copper bridges present in `.kicad_pcb` (`fp_poly` + `net_tie_pad_groups`).
- **Critical clearances and sense routing:**
  - `SPx` vs `SHx` same-layer edge gap: `≥0.79–0.80 mm` (at `U2` pin pitch, diverging outward); `SNx` vs `SHx`: `≥1.30 mm`.
  - `SPB`/`SNB` (`In2.Cu`) vs `SHB`/`GHB` (`B.Cu`) XY gap: `≥1.45 mm` / `≥1.85 mm`.
  - `SOA`/`SOB`/`SOC` vs `SHx` same-layer gap: `≥2.12 mm`.
  - Gate resistors `R1–R6` sit `1.31 mm` from MOSFET gate pins.
  - `VBAT_SENSE` divider (`100 kΩ / 12 kΩ`, `100 nF`): `16.8 V → 1.80 V`, `30.8 V` full scale, ~`149 Hz` filter.
  - `RS1–RS3` (`2 mΩ`) with `CSA_GAIN = 20`: `±41.25 A` full scale (`±0.72 V` at `18 A` peak).
- **Checks status:** [build/erc.rpt](build/erc.rpt) reports 0 errors / 0 warnings; [build/drc.rpt](build/drc.rpt) reports 0 errors, 0 unconnected items, and only the 3 `silk_over_copper` warnings noted above.
