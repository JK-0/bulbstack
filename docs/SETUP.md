# Setup guide

Wire the hardware first, using the [Hardware guide](HARDWARE.md).

```mermaid
flowchart LR
    a["1. Install tools"] --> b["2. Flash MicroPython"] --> c["3. Test the LEDs"] --> d["4. Add Wi-Fi settings"] --> e["5. Copy the code"] --> f["6. Open the page"]
```

## 1. Install the tools

You need Python 3.10 or newer and this repository:

```sh
git clone https://github.com/JK-0/esp32-smart-light.git
cd esp32-smart-light
python3 -m venv .venv
source .venv/bin/activate
pip install esptool mpremote
```

On Windows, use `python` instead of `python3`, and `.venv\Scripts\activate`
instead of the `source` line.

## 2. Flash MicroPython

This erases everything on the ESP32.

1. Download the latest `.bin` from the
   [MicroPython ESP32 page](https://micropython.org/download/ESP32_GENERIC/).
   This project needs version 1.22 or newer.
2. Plug in the ESP32 by USB.
3. Erase the board, then write the firmware, using your file's name:

   ```sh
   esptool erase-flash
   esptool --baud 460800 write-flash 0x1000 ESP32_GENERIC-DATE-VERSION.bin
   ```

If it waits at `Connecting...`, hold the board's **BOOT** button until it starts.

These commands are for the classic ESP32. For another type, follow the
instructions on its own MicroPython download page.

## 3. Test the LEDs

This checks the wiring before you add Wi-Fi:

```sh
mpremote exec "from machine import Pin; from neopixel import NeoPixel; n = NeoPixel(Pin(13), 8); n.fill((20, 0, 0)); n.write()"
```

All 8 LEDs should glow dim red. If not, see [Troubleshooting](#troubleshooting).

## 4. Add your Wi-Fi settings

```sh
cp device/config.example.py device/config.py
```

On Windows Command Prompt, use `copy device\config.example.py device\config.py`.

Edit `device/config.py`:

| Setting | Default | Meaning |
|---|---|---|
| `WIFI_SSID` | | Your Wi-Fi name. Must be a 2.4 GHz network |
| `WIFI_PASSWORD` | | Your Wi-Fi password |
| `LED_PIN` | 13 | GPIO number of the data wire |
| `LED_COUNT` | 8 | Number of LEDs on the strip |
| `MAX_MILLIAMPS` | 400 | LED current limit. Use 250 on a laptop USB port |
| `HOSTNAME` | smart-light | Name the board gives your router |

Git ignores `config.py`, so your password will not be committed.

## 5. Copy the code to the board

```sh
cd device
mpremote cp config.py light.py server.py index.html main.py :
mpremote repl
```

Press the board's **EN** (or **RST**) button. You should see something like:

```
Connecting to Wi-Fi...
Ready: http://192.168.1.50/
```

Press `Ctrl+]` to leave this view.

## 6. Open the page

On a phone using the same Wi-Fi, open the address shown after `Ready:`.

You can now move the board to a USB charger. It starts by itself whenever it has
power. Your router may give it a new address later; to prevent that, reserve its
address in the router's settings.

## Changing the code or settings later

Edit the file, copy it from the `device` folder, and restart:

```sh
mpremote cp config.py :
mpremote reset
```

## Troubleshooting

| Problem | What to try |
|---|---|
| No board found | Use a USB cable that carries data. Some boards need a CP210x or CH340 driver |
| `Permission denied` on Linux | Run `sudo usermod -aG dialout $USER`, then log out and back in |
| Wrong board or port chosen | Run `mpremote connect list`, then add the port: `esptool --port PORT ...` or `mpremote connect PORT ...` |
| Flashing fails partway | Remove `--baud 460800` to use the slower default speed |
| LEDs stay off | Check 5V and GND, that data goes to **DIN**, and that `LED_PIN` matches your wire |
| Only some LEDs work | Check `LED_COUNT`, then the joints next to the first dark LED |
| LEDs flicker or show odd colours | See [Flickering LEDs](HARDWARE.md#flickering-leds) |
| Board keeps restarting | Use a 1A or larger charger, or lower `MAX_MILLIAMPS` |
| `Still not connected` | Check the name and password. 5 GHz-only networks will not work |
| `no module named 'config'` | Copy `config.py` to the board (step 5) |
| Page will not open | Use the same Wi-Fi as the board, not a guest network. Type `http://`, not `https://` |
