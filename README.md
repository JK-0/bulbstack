# ESP32 Smart Light

A 5V smart light you control from your phone's browser. It runs MicroPython on
an ESP32 and drives a WS2812B (NeoPixel) LED strip. It needs no app or cloud account.

- On/off, brightness, any colour, and warm/neutral/cool presets
- Solid, breathe and rainbow effects
- Remembers its last setting after a power cut
- Limits LED current to suit USB power
- Includes a PC simulator, so you can try it without hardware

## Try it without hardware

Needs Python 3.9 or newer, and nothing to install:

```sh
python3 simulator.py
```

Open <http://localhost:8080/>. The terminal shows the eight LEDs, if it
supports 24-bit colour.

## Parts

- ESP32 development board (the default pin suits the classic ESP32 DevKit)
- WS2812B LED strip, 8 LEDs, 5V
- 330 ohm resistor and 1000 uF capacitor (6.3V or higher), both recommended
- Jumper wires and a USB data cable

## Wiring

Unplug USB before wiring.

| LED strip | ESP32 |
|---|---|
| 5V | 5V / VIN |
| GND | GND |
| DIN | GPIO 13, through the 330 ohm resistor |

Put the capacitor across the strip's 5V and GND, with its negative leg on GND.
Connect to the strip's **DIN** end, not DOUT. If the LEDs flicker, shorten the
data wire or add a 74AHCT125 level shifter (the ESP32 sends 3.3V signals).

> **Safety:** this is a 5V project. Do not connect it to mains power or put it
> inside a mains bulb.

## Install on the ESP32

1. Flash [MicroPython for ESP32](https://micropython.org/download/ESP32_GENERIC/),
   version 1.22 or newer, following the steps on that page.
2. Create your settings file, then put your Wi-Fi details in `device/config.py`:

   ```sh
   cp device/config.example.py device/config.py
   ```

3. Copy the files to the board and watch it start:

   ```sh
   pip install mpremote
   cd device
   mpremote cp config.py light.py server.py index.html main.py :
   mpremote reset
   mpremote repl
   ```

4. Open the `http://...` address it prints, on a phone using the same Wi-Fi.
   If you miss the message, press the board's EN/RST button.

For more than 8 LEDs, use a separate 5V supply, join its GND to the ESP32's GND,
then raise `LED_COUNT` and `MAX_MILLIAMPS` in `config.py`.

## API

```sh
curl http://<light-ip>/api/state
curl -H 'Content-Type: application/json' \
  -d '{"on": true, "color": [255, 0, 80], "brightness": 40, "effect": "breathe"}' \
  http://<light-ip>/api/state
```

You can send any subset of the settings.

## Security

There is no login, so anyone on your Wi-Fi can control the light. Do not
forward its port to the internet. `config.py` stores your Wi-Fi password as
plain text on the board, and git ignores it.

## Tests

```sh
python3 tests/test_light.py
```

## License

[MIT](LICENSE)
