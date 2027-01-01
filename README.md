# ESP32 Smart Light

A 5V smart light you control from your phone's browser. It runs MicroPython on
an ESP32 and drives a WS2812B (NeoPixel) LED strip. It needs no app or cloud account.

<img src="docs/images/web-page.png" alt="Phone web page with a power button, brightness slider, colour picker and effect buttons" width="300">

- On/off, brightness, any colour, and warm/neutral/cool presets
- Solid, breathe and rainbow effects
- Remembers its last setting after a power cut
- Limits LED current to protect the power supply
- Includes a PC simulator, so you can try it without hardware

## How it works

```mermaid
flowchart LR
    phone["Phone or PC browser"] <-->|"Wi-Fi (HTTP)"| esp["ESP32 running MicroPython"]
    esp -->|"data, GPIO 13"| leds["WS2812B LED strip"]
    usb["5V USB charger"] -->|power| esp
    esp -->|"5V and GND"| leds
```

The ESP32 joins your Wi-Fi and serves the control page itself. Each change you
make is sent straight to the ESP32, which updates the LEDs.

## Try it without hardware

Needs Python 3.9 or newer, and nothing to install:

```sh
git clone https://github.com/JK-0/esp32-smart-light.git
cd esp32-smart-light
python3 simulator.py
```

Open <http://localhost:8080/>. The terminal shows the eight LEDs, if it
supports 24-bit colour.

## Build the real one

1. **Get the parts and wire them:** [Hardware guide](docs/HARDWARE.md)
2. **Flash the board and install the code:** [Setup guide](docs/SETUP.md)

![Wiring diagram: VIN to 5V, GND to GND, GPIO 13 through a 330 ohm resistor to DIN, and a capacitor between 5V and GND](docs/images/wiring.svg)

> **Safety:** this is a 5V project. Do not connect it to mains power or put it
> inside a mains bulb.

## Documentation

| Guide | What is in it |
|---|---|
| [Hardware](docs/HARDWARE.md) | Parts list, wiring steps, power, using more LEDs |
| [Setup](docs/SETUP.md) | Flashing, Wi-Fi settings, installing, troubleshooting |
| [Design](docs/DESIGN.md) | Code structure, diagrams, HTTP API, design choices |

## Product version: 230V smart bulb with a cloud

The [`bulb/`](bulb/README.md) folder takes this further: ESP32-C3 firmware in C,
a cloud with accounts, a factory tool, a hardware specification and a launch
plan for India and beyond. You can try it with a virtual bulb. It is not a
finished or certified product.

## Security

There is no login, so anyone on your Wi-Fi can control the light. Do not
forward its port to the internet. `config.py` stores your Wi-Fi password as
plain text on the board, and git ignores it.

## License

[MIT](LICENSE)
