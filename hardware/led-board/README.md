# LED board for development

Connects five small LEDs to an ESP32-C3 development board, so you can see the
firmware work before a real bulb exists. Build it on a breadboard, or order the PCB.

> **3.3V only.** This is not a bulb. Never connect it to mains, a real lamp or an LED strip.

## Parts

| Part | Quantity | Notes |
|---|---|---|
| ESP32-C3-DevKitM-1 | 1 | See [Get the hardware](../../firmware/README.md#1-get-the-hardware) |
| 5 mm LED: red, green, blue, cool white, warm white | 1 of each | Two-legged type |
| Resistor, 220 ohm, 1/4 W | 5 | Colour bands: red, red, brown, gold |
| Breadboard, or the PCB below | 1 | |
| Jumper wires | 6 to the board, more on a breadboard | |
| Pin header, 1 x 6, 2.54 mm | 1 | PCB only |

**Why a resistor?** An LED doesn't limit its own current. Connected directly, it
can take too much and damage the chip's pin. 220 ohms keeps the red LED at about 6 mA.

## Option 1: breadboard

![Wiring: GPIO 7, 6, 5, 4 and 10 each go through a 220 ohm resistor to the long leg of one LED; all short legs go to GND](wiring.svg)

| Wire | From the board | Through | To |
|---|---|---|---|
| 1 | GPIO 4 | 220 ohm | Red LED, long leg |
| 2 | GPIO 5 | 220 ohm | Green LED, long leg |
| 3 | GPIO 6 | 220 ohm | Blue LED, long leg |
| 4 | GPIO 7 | 220 ohm | Cool white LED, long leg |
| 5 | GPIO 10 | 220 ohm | Warm white LED, long leg |
| 6 | GND | Nothing | All five short legs |

1. Unplug the USB cable.
2. Push in the LEDs and resistors. Resistors work either way round; LEDs don't.
3. Add the wires from the table. **Follow the numbers printed on your board**, because
   the pins may be in another order than in the picture.
4. Check that no bare legs touch each other.
5. Plug in the USB cable. After the [firmware is uploaded](../../firmware/README.md#4-upload-the-firmware),
   the warm white LED lights up.

If an LED stays dark, turn it round. To test an LED without the firmware, move its
wire from the GPIO pin to `3V3`, keeping the resistor.

## Option 2: PCB

The same circuit on a 52 x 46 mm board, with names printed next to every part:

<img src="led-board.svg" alt="PCB seen from above: six-pin header on the left, five resistors, five LEDs on the right" width="560">

![Circuit diagram: five GPIO pins, each with a 220 ohm resistor and an LED to GND](circuit.svg)

1. Send [`led-board-gerbers.zip`](led-board-gerbers.zip) to a PCB maker. Choose 2
   layers, 1.6 mm, and leave the other settings at their defaults.
2. Solder the resistors, then the LEDs, then the pin header. The LED's **short leg**
   and flat side go to the **square pad**.
3. Connect the header to the same numbers on the development board.

Open [`led-board.kicad_pcb`](led-board.kicad_pcb) in KiCad 6 or newer to change it.
The back of the board is one large GND area. The design passes KiCad's rule check, but
**it has not been made yet**, so order a small number first.
