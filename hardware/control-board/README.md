# Control board V1

The bulb's "brain": a small 3.3V board with the ESP32-C3 module. It plugs into the
manufacturer's LED driver board, which has the 230V parts.

> **This is not a complete bulb, and it has never been built.** The layout passes the design
> checks in KiCad, but no board has been made or measured, and no hardware engineer has reviewed it.
> Order a few prototypes first. Inside a bulb, **treat this board as live**.

![Front and back of the board. Front: module with its antenna over the top edge, capacitors, resistors and a seven-pin header. Back: six test pads](control-board.svg)

```mermaid
flowchart LR
    mains["230V mains"] --> driver["Driver board, by the manufacturer"]
    driver -->|"3.3V and GND"| control["Control board, this design"]
    control -->|"5 PWM signals"| driver
    driver -->|"LED current"| leds["LED board, by the manufacturer"]
```

## Files to send

| File | For |
|---|---|
| [`control-board-gerbers.zip`](control-board-gerbers.zip) | Making the PCB: copper, mask, print, solder paste, outline and drills |
| [`control-board-bom.csv`](control-board-bom.csv) | Buying the parts |
| [`control-board-positions.csv`](control-board-positions.csv) | Placing the parts by machine |
| [`circuit.svg`](circuit.svg) | Reviewing the circuit |
| [`control-board.kicad_pcb`](control-board.kicad_pcb) | Changing the layout, in KiCad 6 or newer. There is no KiCad schematic |
| This page and the [hardware specification](../README.md) | Designing the rest of the bulb |

## Circuit

![Circuit of the control board: supply capacitors, reset and boot resistors, five PWM outputs with pull-down resistors, and test pads](circuit.svg)

## Connector J1

Pin 1 is the square pad, on the left when seen from the front.

| Pin | Printed | Signal | Direction |
|---|---|---|---|
| 1 | 3V3 | 3.3V supply, 3.0 to 3.6V, peaks of 500 mA | From driver |
| 2 | GND | Ground | |
| 3 | WW | PWM warm white | To driver |
| 4 | R | PWM red | To driver |
| 5 | G | PWM green | To driver |
| 6 | B | PWM blue | To driver |
| 7 | CW | PWM cool white | To driver |

Each PWM line is 3.3V, 4 kHz, and high means on. A 10k resistor holds it low while the chip starts.
These are **signals, not LED outputs**: never connect LEDs or strips to them directly. What the
driver must do with them is in [LED channels](../README.md#led-channels) and [Power supply](../README.md#power-supply).

## Order the PCB

| Setting | Value |
|---|---|
| Size | 24 x 25 mm, plus 5.3 mm where the module overhangs the top edge |
| Layers | 2, with 35 um (1 oz) copper |
| Material | FR-4, 1.6 mm, flammability UL 94 V-0, Tg 150 C or more |
| Finish | ENIG, lead-free |
| Smallest track, gap and hole | 0.25 mm, 0.2 mm, 0.3 mm |
| Assembly | Machine-placed parts on the front only. J1 is soldered afterwards |

Tell the assembly house:

- **The antenna hangs over the top edge on purpose.** In a panel, leave that space empty, and
  put the rails on the left and right sides.
- Check the direction of U1 against the picture before soldering. Part rotation differs between machines.
- Follow Espressif's soldering profile for the module, and X-ray the pads under it on the first boards.

## First test

Use an **isolated** 3.3V bench supply, set to a limit of 600 mA. Nothing may be connected to mains.

1. Before power: check that 3V3 and GND are not shorted.
2. Connect 3.3V and GND. Many USB-serial adapters can't supply enough current for Wi-Fi, so don't power the board from one.
3. Connect a 3.3V serial adapter to the pads on the back: its RX to `TX`, its TX to `RX`, and GND to `GND`.
4. Hold `BOOT` at GND, touch `RST` to GND for a moment, then release `BOOT`.
5. [Upload the firmware and an identity](../../firmware/README.md#4-upload-the-firmware), then touch `RST` to GND again.
6. Each PWM pin must stay low during the start. Then warm white must show a 4 kHz signal.
7. Connect it to Wi-Fi, switch every colour from the app, and watch that 3.3V never falls below 3.0V.

In production, the [upload tool](../../factory-upload/README.md) and a jig do steps 3 to 5. The six pads are 1.5 mm
wide, 2.54 mm apart, in one row.

## From this board to a bulb you can sell

| Step | Who | Done when |
|---|---|---|
| 1. Review circuit and layout | Hardware engineer | Written approval, or a V2 |
| 2. Build 5 to 10 control boards | PCB assembly house | They pass the first test above |
| 3. Design the driver board, LED board, heat path and housing around it | Bulb manufacturer | Their engineer signs the mains design |
| 4. Build complete sample bulbs | Bulb manufacturer | They pass the [tests before mass production](../README.md#tests-before-mass-production) |
| 5. Certify the exact model | Accredited lab and brand owner | Safety and radio approvals are issued; see the [launch plan](../../docs/LAUNCH.md) |
| 6. Small first production run | Manufacturer | Every bulb is uploaded, safety-tested and marked ready |

**Do not sell bulbs before step 5.** The module's own radio approval does not cover the finished bulb.

If a manufacturer already makes a certified Wi-Fi bulb, ask whether their control board can take our firmware.
That may avoid step 3. Changing the board or the firmware can still need new tests.

## What was checked

| Check | Result |
|---|---|
| KiCad design rules | 0 errors, 0 unconnected pads |
| Module pins against the pin table in the [specification](../README.md#control-board) | All match |
| Ground areas on both sides | All joined |
| A real board: power, Wi-Fi range, heat, noise | **Not done** |
| Fit inside a housing | **Not done.** Size and connector may have to change |

The module footprint comes from [Espressif's KiCad libraries](https://github.com/espressif/kicad-libraries) (CC BY-SA 4.0, with an exception for use in designs).
