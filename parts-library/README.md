# Parts library: plug-in module boards

KiCad 10 symbols, footprints and 3D models for seven module boards on 2.54 mm pins.

| Symbol | Footprint | Size (mm) | Pins | Source of the dimensions |
|---|---|---|---|---|
| `ESP32-P4-Pico` | `Waveshare_ESP32-P4-Pico` | 21 × 57.3 | 2 × 20, rows 17.78 apart | Waveshare drawing and STEP |
| `ESP32-C3-OLED-0.42` | `ESP32-C3_OLED-0.42_Module` | 20.5 × 25 | 2 × 8, rows 17.78 apart | [ABrobot drawing](https://github.com/zhuhai-esp/ESP32-C3-ABrobot-OLED), photos |
| `GY-BNO08X` | `BNO080_GY-BNO08X_Module` | 25.6 × 16 | 1 × 10 | given size, photo |
| `SN65HVD230-Module` | `SN65HVD230_CAN_Module` | 16.1 × 14.5 | 1 × 6 | dimensioned photo |
| `RP2350_Zero` | `Waveshare_RP2350-Zero` | 18 × 23.5 | 9 + 5 + 9, rows 15.24 apart | Waveshare drawing and STEP |
| `Mini560` | `Mini560_Buck_Module` | 29 × 18 × 5.4 | 2 holes per terminal + EN | `MINI560-size.png`; holes from a [vendor drawing](https://kunkune.co.uk/wp-content/uploads/2022/04/mini560-Step-Down-scaled.jpg) |
| `SimpleFOC-Mini`, `SimpleFOC-Mini-Flipped` | `SimpleFOC_Mini_v1.1`, `..._Flipped` | 26 × 21 | 2 × 5 + 3 + 2 | STEP (holes), `SimpleFoc-Mini-pins.png` (pin names) |

`parts-library.kicad_sch` and `.kicad_pcb` hold one of each, for viewing.

## 3D models

In `lib/parts_library.3dshapes/`:

- `<name>_Socket.step`: the board on one SIP socket pin (`SIP-Socket-1`) under every pin hole. The footprints show this one. The board's underside is 4.65 mm above the host PCB (7.0 mm for the flipped SimpleFOC Mini, on two stacked sockets).
- `<name>.step`: the board alone, underside at z = 0. It is also in each footprint, hidden: swap the two in the footprint's 3D Models tab.
- `SIP-Socket-1_P2.54mm.step`: the pin alone.

The Waveshare and SimpleFOC boards are the vendor's models. The other four are modelled from photos: outline and pin holes are dimensioned, but component positions and heights, and PCB thickness (1.6 mm; 1.0 mm for the Mini560), are estimates.

## Footprints

- Origin at the centre of the pin array, USB-C at the top. `Waveshare_RP2350-Zero` has the same pads as the one in `single-driver`.
- 1.0 mm drill, 1.7 mm pad: takes the socket's 0.5 mm tail and normal 0.64 mm square header pins.
- The courtyard covers only the pins, so low parts can go under a board. Free height under it: 4.65 mm, but 3.65 mm under the RP2350-Zero's parts and 1.25 mm under the ESP32-P4-Pico's lowest one. DRC won't flag two boards that overlap each other.
- Mounting holes are drawn on F.Fab only, not drilled.

## SimpleFOC Mini, normal and flipped

- `SimpleFOC_Mini_v1.1`: components up, on one socket per pin.
- `SimpleFOC_Mini_v1.1_Flipped`: turned over left to right, components down, on two stacked sockets. The header stays at the bottom and the motor pins at the top; the supply pins move to the right. The capacitor ends 1.0 mm above the host PCB; elsewhere there is about 5.7 mm or more.

Pin names follow `SimpleFoc-Mini-pins.png`, a photo of the real board: edge row GND, IN1, IN2, IN3, EN from the square pad. The vendor STEP is from a public file and differs: ignore its silkscreen labels and its sixth header hole, which the board does not have.

## Check against the real boards

- **Stacked sockets**: 7.0 mm is the intended height. The `SIP-SOCKET-1.stl` shape only lets one socket sink into another to about 8.75 mm. Measure a real stack; the value is `STACK_H` in `tools/boards.py`.
- **Mini560**: the hole columns are 26 mm apart in the vendor drawing, which gives the board as 30 mm long, not 29. Measure that before ordering a PCB.
- **BNO080, SN65HVD230**: the pin row is taken as 1.27 mm from the board edge and centred, measured on the photos.
- **ESP32-C3**: on the ABrobot board the OLED is on GPIO5/6 (I2C), the blue LED on GPIO8 and BOOT on GPIO9.
- The BNO080's small BOOT hole has no pad and no socket.

## Using it from another project

Add `lib/parts_library.kicad_sym` and `lib/parts_library.pretty` with the nickname `parts_library`. The 3D paths are `${KIPRJMOD}/../parts-library/lib/...`, so they work from any project folder next to this one.

## Regenerating

`tools/boards.py` holds all pins and dimensions.

```
python3 tools/gen_library.py                                  # symbols, footprints, tables, demo sheet
tools/kicad-cli-bwrap.sh --python tools/gen_demo_pcb.py       # demo PCB
python3 tools/gen_models.py [name...]                         # STEP models, reads ../board-files
python3 tools/check_library.py [name...]                      # models against footprints and the socket STL
```

The last two need `pip install 'cadquery-ocp<7.9' numpy`.
