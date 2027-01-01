# Hardware guide

## Parts

| Part | Qty | Needed? | Notes |
|---|---|---|---|
| ESP32 development board | 1 | Yes | Classic ESP32 DevKit. Other types, such as the C3, need different firmware and maybe another pin |
| WS2812B LED strip, 5V, 8 LEDs | 1 | Yes | Also sold as "NeoPixel". Must be 5V, not 12V |
| USB cable | 1 | Yes | Must carry data; some cables only charge |
| 5V USB charger, 1A or more | 1 | Yes | For normal use after setup |
| Jumper wires | 3 or more | Yes | Match the ends to your board and strip |
| 330 ohm resistor | 1 | Recommended | Protects the first LED's data input |
| 1000 uF capacitor, 6.3V or higher | 1 | Recommended | Smooths sudden changes in LED current |
| Breadboard | 1 | Recommended | Holds the resistor and capacitor without soldering |
| 74AHCT125 level shifter | 1 | Only if LEDs flicker | See [Flickering LEDs](#flickering-leds) |

If the strip has bare pads, you also need a soldering iron, or clip-on strip connectors.

## Connections

![Wiring diagram](images/wiring.svg)

| From | To | Wire in the diagram |
|---|---|---|
| ESP32 **VIN** (or **5V**) | Strip **5V** | Red |
| ESP32 **GND** | Strip **GND** | Black |
| ESP32 **GPIO 13** (often **D13**) | 330 ohm resistor, then strip **DIN** | Green |
| Capacitor **+** (long leg) | 5V | |
| Capacitor **-** (striped side) | GND | |

## Connect it step by step

1. **Unplug the USB cable.** Never change wiring while it is powered.
2. Find the strip's input end, marked **DIN** or **DI**. The arrows on the strip
   point away from it. The other end (**DOUT** or **DO**) will not work.
3. Connect ESP32 **GND** to strip **GND**.
4. Connect ESP32 **VIN** or **5V** to strip **5V**. Do not use the **3V3** pin.
5. Connect ESP32 **GPIO 13** to one leg of the resistor, and the other leg to
   strip **DIN**. Keep the resistor close to the strip.
6. Connect the capacitor between 5V and GND, close to the strip. **Its striped
   side must go to GND.** A reversed capacitor can burst.
7. Check before powering on:
   - 5V and GND are not swapped, and do not touch each other
   - The data wire goes to DIN, not DOUT
   - The capacitor's stripe is on the GND side

Next: [Setup guide](SETUP.md).

## Power

Each LED can draw about 60 mA at full white, so 8 LEDs could draw 480 mA. The
code dims the strip to keep its estimate under `MAX_MILLIAMPS`. The ESP32 needs
its own share too, with short peaks when it uses Wi-Fi.

| Supply | Suggested `MAX_MILLIAMPS` |
|---|---|
| Laptop USB port (500 mA) | 250 |
| USB charger, 1A or more | 400 (default) |

The limit is a software estimate, not a fuse.

## Using more than 8 LEDs

Power a longer strip from its own 5V supply, not through the ESP32:

```mermaid
flowchart LR
    psu["5V supply"] -->|5V| strip["LED strip"]
    psu ---|GND| strip
    psu ---|"GND (must be shared)"| esp["ESP32"]
    usb["USB charger"] -->|5V| esp
    esp -->|"GPIO 13, 330 ohm"| strip
```

1. Connect the supply's 5V to the strip only. Leave the ESP32's VIN unconnected.
2. Connect all the GNDs together. Without this the data signal will not work.
3. Choose a supply rated above `LED_COUNT` x 60 mA. For 30 LEDs that is 1.8A, so
   use 2.5A or more.
4. Set `LED_COUNT` and `MAX_MILLIAMPS` in `config.py`, keeping the limit below
   the supply's rating.

## Flickering LEDs

The ESP32 sends 3.3V signals, while a 5V WS2812B officially expects at least
3.5V. It usually works with a short wire. If yours flickers, shorten the data
wire first. If that is not enough, add a 74AHCT125:

| 74AHCT125 pin | Connect to |
|---|---|
| VCC | 5V |
| GND | GND |
| 1OE | GND |
| 1A | ESP32 GPIO 13 |
| 1Y | 330 ohm resistor, then strip DIN |
