I am designing the PCB of a driver for BLDC motors.
The idea is to design it with KiCad and then to have it produced and assembled by JLCPCB.

The main points are:
- support for two BLDC motors
- use a "WaveShare RB2350B Core" board as CPU for the driver, with these functions:
    + read angle sensors using SPI
    + perform current sensing on all phases
    + drive the PWM lines (and initially configure the drivers using SPI)
    + monitor battery voltage
    + monitor temperature in two board points (with I2C sensors)
    + receive commands from a CAN transceiver (the driver will eb controlled using CAN)
- use a Mini560 Buck Step-Down regulator as a stable 5V power supply
- support about 15V of input voltage (a 4S LiPo battery)
- support a peak of 18A per motor

The idea is to also put a physical switch on the board, where the switch cuts off power from the buck converter, so that the 5V power rail can be switched off.
Moreover, we want to protect the PSU with a Schottky Diode and stabilize its input with a capacitor.

In the "docs" directory there are several files that define the design in detail:
- psu-connections.txt: how to connect the PSU, Schottky Diode, switch and capacitor
- rp2350b-core-pins.csv: which pins are used of the "WaveShare RB2350B Core" board, and with which functions
- bom.csv: an almost complete bill of materials
- connections.csv: an almost complete connections definition (a base for the schematic)
- PSU.avif: a picture of the PSU board
- notes.txt: a few additional notes
- core-2350B-pinout.jpg: a picture of the pinout definition of the "WaveShare RB2350B Core" board

I need help with the following tasks:
- defining the KiCad project
- creating a KiCad library of all the components
- implementing the KiCad schematic
