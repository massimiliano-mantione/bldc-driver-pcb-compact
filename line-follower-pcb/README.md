# line-follower-pcb

Logic board of the line follower robot. It holds the battery junction and fuse, the 5 V PSU, an ESP32-P4 (main MCU), an ESP32-C3 (Wi-Fi/OTA, IR, display), the IMU and the CAN transceiver, and connects to two `single-driver` boards.

Status: schematic, placement and routing on an 88 × 69 mm two-layer board. DRC reports only the silkscreen warnings under "Battery pads". Open `line-follower-pcb.kicad_pro`; keep `../parts-library` next to this folder, because the module symbols and footprints are read from there.

## Connectors

| Ref | Part | Pins |
|---|---|---|
| J1 | solder pad | battery 1 `−`, and the `−` wires of both drivers |
| J2 | solder pad | joins battery 1 `+` to battery 2 `−` |
| J3 | solder pad | battery 2 `+`, before the fuse |
| J4 | solder pad | `+` wires of both drivers, after the fuse |
| J5, J6 | JST XH 2 | 1 GND, 2 +5V (as J6 on the driver) |
| J7, J8 | JST PH 3 | 1 CANH, 2 CANL, 3 GND (as J4/J5 on the driver) |
| J9 | 3 holes, 2.54 mm | IR receiver: 1 OUT, 2 GND, 3 VS (3.3 V) |
| J10 | JST PH 4 | MaixSense A010: 1 TX (sensor output), 2 RX (sensor input), 3 GND, 4 +5V |
| SW1 | slide switch | PSU on/off, ON towards pin 1. It carries the PSU input current at battery voltage |

## Battery pads

J1–J4 are flat solder pads, 9 × 8 mm on both sides, stitched with 34 vias. Each carries a 3.2 mm plated hole in its centre, so an M3 eyelet terminal can be used instead of a bare wire. The wire lies along the pad, pointing out of the back edge.

Each pad sits on a tongue between two 1.5 mm Edge.Cuts slots. The slots are 0.5 mm from the pad copper and reach 0.5 mm past the pad's inner end, so a heat-shrink sleeve slides over the soldered joint, as on the driver board.

DRC notes: the P4's silkscreen outline is clipped by the leftmost slot and the switch's `ON` text by the rightmost one. Both are silkscreen-only warnings with no copper near the slots; the P4 outline already stood 0.03 mm from the board's left edge before the slots existed.

## GPIO map

| Function | ESP32-P4 | ESP32-C3 |
|---|---|---|
| P4–C3 UART | GPIO18 TX, GPIO17 RX | GPIO21 TX, GPIO20 RX (UART0) |
| Distance sensor UART | GPIO16 TX, GPIO15 RX | GPIO3 TX, GPIO4 RX (UART1) |
| IMU | GPIO22 TX, GPIO23 RX, GPIO32 INT, GPIO33 RST | |
| CAN | GPIO20 TX, GPIO21 RX | |
| IR receiver | | GPIO10 |

- The C3 has only two UARTs and both are used: put its console on USB (USB-Serial-JTAG). Its boot ROM prints on GPIO21, so the P4 must ignore that text.
- The OTA link is between the two applications. The P4's ROM bootloader UART (GPIO37/38) isn't on its header, so the C3 can't recover a P4 that doesn't boot.
- Only one MCU may drive the distance sensor's RX. The other keeps its TX pin as an input.

## Parts added to the brief

- **D2 (1N5819), D3 (1N4007):** 5 V feed of the P4 and of the C3. Without them, a USB cable in either module would power the whole robot's logic, drivers included. The C3's 5V pin is its USB VBUS, so D3 is a silicon diode, as on the driver board: its drop keeps the PSU from feeding the computer.
- **R1, R2 (1k):** limit the current through the UART pins when one MCU is on USB and the other is off.
- **R3, R4 (1k):** join the two TX lines to the sensor's RX, so driving both does no damage.

## Switch (SW1)

Any vertical SPDT slide switch with three pins in a row at **4.70 mm** and a body of about 13 × 6.8 mm:
- **SS-12D10** (XKB and others; the last characters give the lever height): 3 A at 125 V AC. Cheap and common. No DC rating is published.
- **E-Switch 500SSP1S1M2QEA**: 5 A at 120 V AC in its datasheet, 28 V DC in distributor listings.

Don't buy the SS-12D00: it is smaller, with a finer pin pitch.

## Before ordering or assembling

1. Remove R2 (120 Ω, marked `121`) from the SN65HVD230 module, and close JP1 on both drivers.
2. Measure the Mini560's hole columns (26 mm apart in the library, not confirmed on the real part) and its length: the switch is right behind it. It must be the 5 V version.
3. F1 is limited to 30 A by its holder. The driver README estimates 21 A at 2 g and 26 A at the current limit, fans included.
4. The A010's plug is 1.0 mm pitch, so its cable needs a 1.0 mm plug on one end and a PH plug on the other. Check the wire order on the sensor.

## Placement

Front is at the top of the KiCad screen, as in `single-driver`. Left: the P4. Right: the C3, with the PSU behind it. Middle, front to back: connectors, IMU (on the centre line), CAN module and D1/C1, fuse, battery pads. The PSU switch is on the back edge behind the PSU, and an M2 hole is in each corner, 2.8 mm from the edges. Both USB-C ports face the front. No copper goes under the C3's antenna (rule area).

`tools/place_board.py` creates the board from `build/line-follower-pcb.net`. It refuses to overwrite an existing board without `--force`.

## Routing

`tools/router.py` routes the placed board. It is a two-layer A* maze router (the C core in `tools/astar.c`) over a 0.05 mm grid, with the clearances, width ladders and via sizes of the three net classes from `.kicad_pro`, the heat-shrink slots and the C3 antenna rule area as obstacles. Wide nets (Power, then PSU) route first and step down their width ladder when a corridor is too tight; the rest follow. It finishes with a grid of GND stitching vias that tie the two ground pours together. It runs on the host Python (numpy, scipy), not under `kicad-cli-bwrap.sh`.

`tools/route_board.py` is the bridge: `--export` writes the copper geometry the router needs, `--routes` reads the router output back, adds the GND pours on F.Cu and B.Cu plus the VBAT pour over the power region, fills and saves. The GND pour has the higher fill priority, so the stitching vias and the PSU's GND pins inside the VBAT region stay connected; both pours keep 0.3 mm off everything (without an explicit local clearance the zone would keep the 0.5 mm default, seal the 0.84 mm gaps between the module pin rows and leave vias dangling).

`build/run.sh` runs the whole chain: place, export, route, import, DRC, renders.

## Regenerating

`tools/build.sh` rewrites the schematic and `lib/`, leaves the `.kicad_pro` to KiCad, runs ERC and writes the netlist and a PDF to `build/`. Stop using it once the schematic is edited in KiCad.

Module facts come from the vendor schematics (ESP32-P4-Pico, ABrobot ESP32-C3 OLED) and the BNO08X datasheet v1.17, section 1.2.3.
