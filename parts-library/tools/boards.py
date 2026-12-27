"""Data for the six boards: pins, outlines and 3D placement.

Coordinates are KiCad footprint coordinates in mm: X right, Y DOWN, origin at
the centre of the pin array (board seen from its component side).
"""

P = 2.54


def _col(x, y0, dy, first, n):
    return [(str(first + i), x, round(y0 + i * dy, 4)) for i in range(n)]


def _row(n):
    return [(str(i + 1), round((i - (n - 1) / 2) * P, 4), 0.0) for i in range(n)]


IN, OUT, IO, PWR_IN, PWR_OUT, PAS = "input", "output", "bidirectional", "power_in", "power_out", "passive"

# --- pin names: number -> (name, electrical type) ---------------------------
P4_NAMES = ("GPIO54 GPIO19 GND GPIO18 GPIO17 GPIO16 GPIO15 GND GPIO14 GPIO6 GPIO5 GPIO4 GND GPIO3 GPIO2 "
            "GPIO8/SCL GPIO7/SDA GND GPIO24/DM GPIO25/DP "                       # left, top to bottom
            "GPIO48 GPIO47 GND GPIO46 GPIO33 GPIO32 GPIO27 GND GPIO26 RUN GPIO23 GPIO22 GND GPIO21 GPIO20 "
            "3V3 EN GND VSYS VBUS").split()                                      # right, bottom to top
C3_NAMES = ("5V GND 3V3 GPIO20/RX GPIO21/TX GPIO2/A2 GPIO1/A1 GPIO0/A0 "         # left, top to bottom
            "GPIO3/A3 GPIO4/A4 GPIO5/A5 GPIO6 GPIO7 GPIO8 GPIO9 GPIO10").split()  # right, bottom to top
RP_NAMES = ("5V GND 3V3 GP29 GP28 GP27 GP26 GP15 GP14 GP13 GP12 GP11 GP10 GP9 "
            "GP8 GP7 GP6 GP5 GP4 GP3 GP2 GP1 GP0").split()


def _typed(names, types):
    return {str(i + 1): (n, types.get(n, IO)) for i, n in enumerate(names)}


_ds = "https://www.waveshare.com/wiki/"
BOARDS = {
    "Waveshare_ESP32-P4-Pico": dict(
        symbol="ESP32-P4-Pico", value="ESP32-P4-Pico", ref="U", datasheet=_ds + "ESP32-P4-Pico",
        descr="Waveshare ESP32-P4-Pico, 21 x 57.3 mm, 2 x 20 pins at 2.54 mm, rows 17.78 mm apart (Raspberry Pi Pico pin positions)",
        keys="ESP32-P4 RISC-V MCU module Pico",
        outline=(-10.5, -28.65, 10.5, 28.65), usb=(-4.5, -30.05, 4.5, -22.6),
        pads=_col(-8.89, -24.13, P, 1, 20) + _col(8.89, 24.13, -P, 21, 20),
        pins=_typed(P4_NAMES, {"GND": PWR_IN, "3V3": PWR_OUT, "VBUS": PAS, "VSYS": PAS, "EN": IN, "RUN": IN}),
        groups=([[str(i) for i in range(1, 21)]], [[str(i) for i in range(40, 20, -1)]]), half_w=15.24,
        source=dict(file="ESP32-P4-PICO.stp", origin=(10.5, 28.65), underside=-1.6)),
    "ESP32-C3_OLED-0.42_Module": dict(
        symbol="ESP32-C3-OLED-0.42", value="ESP32-C3 0.42in OLED", ref="U",
        datasheet="https://github.com/zhuhai-esp/ESP32-C3-ABrobot-OLED",
        descr="ESP32-C3 mini board with 0.42 inch 72x40 OLED, 20.5 x 25 mm, 2 x 8 pins at 2.54 mm, rows 17.78 mm apart",
        keys="ESP32-C3 RISC-V MCU module OLED display",
        outline=(-10.25, -11.28, 10.25, 13.72), usb=(-4.47, -12.98, 4.47, -5.63),
        pads=_col(-8.89, -8.89, P, 1, 8) + _col(8.89, 8.89, -P, 9, 8),
        pins=_typed(C3_NAMES, {"GND": PWR_IN, "5V": PAS, "3V3": PWR_OUT}),
        groups=([[str(i) for i in range(1, 9)]], [[str(i) for i in range(16, 8, -1)]]), half_w=15.24),
    "BNO080_GY-BNO08X_Module": dict(
        symbol="GY-BNO08X", value="GY-BNO08X (BNO080)", ref="U",
        datasheet="https://www.ceva-ip.com/wp-content/uploads/BNO080_085-Datasheet.pdf",
        descr="GY-BNO08X breakout with BNO080 9-axis IMU, 25.6 x 16 mm, 1 x 10 pins at 2.54 mm",
        keys="BNO080 BNO085 IMU AHRS I2C SPI UART",
        outline=(-12.8, -14.73, 12.8, 1.27), holes=[(-10.1, -12.0, 3.0), (10.1, -12.0, 3.0)],
        pads=_row(10),
        pins={"1": ("VCC", PWR_IN), "2": ("GND", PWR_IN), "3": ("SCL", IO), "4": ("SDA", IO), "5": ("ADO", IO),
              "6": ("CS", IN), "7": ("INT", OUT), "8": ("RST", IN), "9": ("PS1", IN), "10": ("PS0", IN)},
        groups=([["1", "2"], ["9", "10"]], [["3", "4", "5", "6"], ["7", "8"]]), half_w=10.16),
    "SN65HVD230_CAN_Module": dict(
        symbol="SN65HVD230-Module", value="SN65HVD230 CAN module", ref="U",
        datasheet="https://www.ti.com/lit/ds/symlink/sn65hvd230.pdf",
        descr="SN65HVD230 CAN transceiver breakout, 16.1 x 14.5 mm, 1 x 6 pins at 2.54 mm, 120 ohm termination (R2) fitted",
        keys="CAN transceiver SN65HVD230 VP230",
        outline=(-8.05, -13.23, 8.05, 1.27), holes=[(-5.55, -10.2, 3.1), (5.55, -10.2, 3.1)],
        pads=_row(6),
        pins={"1": ("3V3", PWR_IN), "2": ("GND", PWR_IN), "3": ("CTX", IN), "4": ("CRX", OUT),
              "5": ("CANH", IO), "6": ("CANL", IO)},
        groups=([["1", "2"], ["3", "4"]], [["5", "6"]]), half_w=10.16),
    "Waveshare_RP2350-Zero": dict(
        symbol="RP2350_Zero", value="RP2350-Zero", ref="U", datasheet=_ds + "RP2350-Zero",
        descr="Waveshare RP2350-Zero, 18 x 23.5 mm, 23 pins at 2.54 mm on three edges, rows 15.24 mm apart. GP16 drives the on-board WS2812; GP17-25 are only on bottom pads",
        keys="RP2350 RP2350A MCU module",
        outline=(-9, -11.75, 9, 11.75), usb=(-4.5, -12.8, 4.5, -5.25),
        pads=_col(-7.62, -10.16, P, 1, 9) + [(str(10 + i), -5.08 + i * P, 10.16) for i in range(5)]
        + _col(7.62, 10.16, -P, 15, 9),
        pins=_typed(RP_NAMES, {"GND": PWR_IN, "5V": PAS, "3V3": PWR_OUT}),
        groups=([["1", "2", "3"], [str(i) for i in range(4, 13)]], [[str(i) for i in range(23, 12, -1)]]), half_w=10.16,
        source=dict(file="RP2350-Zero.step", origin=(9.01, 11.75), underside=-0.7984)),
    # Two holes per terminal, sharing one pad number.  IN is on the EN side.
    "Mini560_Buck_Module": dict(
        symbol="Mini560", value="Mini560", ref="PS", datasheet="",
        descr="Mini560 synchronous buck module (5-20 V in, 5 A peak), 29 x 18 x 5.4 mm, two 2.54 mm holes per terminal, hole columns 26 mm apart. EN high or open = on",
        keys="Mini560 buck step-down DC-DC module",
        outline=(-14.5, -9, 14.5, 9),
        pads=[("1", -13, -7.0), ("1", -13, -4.46), ("2", -13, 4.46), ("2", -13, 7.0),
              ("3", 13, -7.0), ("3", 13, -4.46), ("4", 13, 4.46), ("4", 13, 7.0), ("5", -5.95, 7.98)],
        pins={"1": ("IN+", PWR_IN), "2": ("IN-", PWR_IN), "3": ("OUT+", PWR_OUT), "4": ("OUT-", PAS), "5": ("EN", IN)},
        groups=([["1", "2"], ["5"]], [["3", "4"]]), half_w=7.62),
}
SOCKET_H = 4.65      # SIP socket: host PCB surface to underside of the board
