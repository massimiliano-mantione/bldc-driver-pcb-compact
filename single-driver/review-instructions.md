The project is a set of scripts that generates, in turn, the KiCad project for my board.

It does the following:
    - maintain the parts library
    - generate the schematic
    - generate the routing
    - generate production files for JLCPCB
    - generate PDF files for an independent review

I am interested in a review of the final project, non of the generator code.

The project is a BLDC driver with the following requirements:
    - sustain current peaks of 18A
    - support up to 4S LiPo batteries
    - run closed loop FOC with low-side current sensing and a magnetic encoder (connected through SPI)

The board connections are the following:
    - solder pads for the battery
    - solder pads for motor phases
    - an external stable 5V power supply (ground is the same as the battery)
    - two CAN bus plugs, for controlling the driver by an external MCU and for daisy chaining
    - one SPI plug for the magnetic encoder
    - one three-pins plug, that doubles down as a potential servo motor port (5V in the middle) or for
driving an ESC for a ducted fan (middle 5V pin disconnected)
    - a "U shaped" row of pins for a WaveShare RP2350 Zero board: the MCU that will perform the FOC

Specifically, I need attention to the following:
    - component library mistakes, wrong component orientations...
    - routing mistakes: tracks that are not adequate to their functions
    - other design mistakes
