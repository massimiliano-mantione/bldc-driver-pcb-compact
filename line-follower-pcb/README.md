# line-follower-pcb

Logic board of the line follower robot. It holds the battery junction and fuse, the 5 V PSU, an ESP32-P4 (main MCU), an ESP32-C3 (Wi-Fi/OTA, IR, display), the IMU and the CAN transceiver, and connects to two `single-driver` boards.

Status: schematic only (rev 0.1), no layout. Open `line-follower-pcb.kicad_pro`; keep `../parts-library` next to this folder, because the module symbols and footprints are read from there.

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
| J11 | 2 pins, 2.54 mm | PSU switch, closed = on. It carries the PSU input current at battery voltage |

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

## Before ordering or assembling

1. Remove R2 (120 Ω, marked `121`) from the SN65HVD230 module, and close JP1 on both drivers.
2. Measure the Mini560's hole columns: 26 mm apart in the library, not confirmed on the real part. It must be the 5 V version.
3. F1 is limited to 30 A by its holder. The driver README estimates 21 A at 2 g and 26 A at the current limit, fans included.
4. The A010's plug is 1.0 mm pitch, so its cable needs a 1.0 mm plug on one end and a PH plug on the other. Check the wire order on the sensor.

## Regenerating

`tools/build.sh` rewrites the schematic and `lib/`, then runs ERC and writes the netlist and a PDF to `build/`. Stop using it once the schematic is edited in KiCad.

Module facts come from the vendor schematics (ESP32-P4-Pico, ABrobot ESP32-C3 OLED) and the BNO08X datasheet v1.17, section 1.2.3.
