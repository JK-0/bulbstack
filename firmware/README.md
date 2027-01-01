# Bulb firmware

The program that runs inside the bulb, on an ESP32-C3 chip. It is written in C
with Espressif's ESP-IDF 5.5.

**New here?** Follow steps 1 to 7 in order. At the end you have a small board on
your desk that behaves like the finished bulb, controlled from the customer app.

1. [Get the hardware](#1-get-the-hardware)
2. [Connect the LEDs](#2-connect-the-leds)
3. [Install the tools](#3-install-the-tools)
4. [Upload the firmware](#4-upload-the-firmware)
5. [Register the board and upload its identity](#5-register-the-board-and-upload-its-identity)
6. [Connect it to Wi-Fi](#6-connect-it-to-wi-fi)
7. [Release it and control it](#7-release-it-and-control-it)

Reference: [when something is wrong](#when-something-is-wrong) ·
[how it works](#how-it-works) · [factory production](#factory-production) ·
[security settings](#production-security) · [updates](#release-an-update) · [tests](#tests)

> **Danger: use a USB board, never a mains bulb.** Don't open a bulb, and never
> connect a computer to anything wired to 230V. It can kill you.

> The firmware has run in Espressif's chip emulator, where it loaded an identity
> from the factory app, connected securely over a wired network and obeyed the customer
> app. The emulator has no radio, so **Wi-Fi, Bluetooth and the LEDs have never run yet**.

## 1. Get the hardware

| Item | Quantity | Notes |
|---|---|---|
| ESP32-C3 development board | 1 | Recommended: **ESP32-C3-DevKitM-1** (current order code ends in `-N4X`) |
| USB cable that fits the board | 1 | Must carry data. Many phone cables only charge |
| 5 mm LEDs: red, green, blue, cool white, warm white | 1 of each | Optional. Everything except the light works without them |
| 220 ohm resistors | 5 | One per LED, always |
| Breadboard and jumper wires | 1 set | |
| Android phone or iPhone with Bluetooth | 1 | To send the Wi-Fi password |
| Wi-Fi network, 2.4 GHz | 1 | The chip can't use 5 GHz |

Another board works if it has an **ESP32-C3**, at least **4 MB flash**, and the
pins 4, 5, 6, 7 and 10 on its headers. These do **not** work with this firmware:
ESP32, ESP32-S3, ESP32-C6, ESP8266, Arduino Uno, Raspberry Pi.

For the product itself, a manufacturer puts an ESP32-C3 *module* inside the bulb.
See the [hardware specification](../hardware/README.md).

## 2. Connect the LEDs

Unplug the USB cable first. Each LED gets its own resistor:

![Wiring: GPIO 7, 6, 5, 4 and 10 each go through a 220 ohm resistor to the long leg of one LED; all short legs go to GND](../hardware/led-board/wiring.svg)

The [LED board guide](../hardware/led-board/README.md) has a wire-by-wire table, the
circuit diagram, and a ready-made PCB if you don't want a breadboard.

- The **long leg** of the LED goes to the resistor, the **short leg** to `GND` (`G` on some boards).
- Use the numbers printed next to the pins. They are GPIO numbers, not positions.
- Blue and white LEDs look dimmer than red here. That is normal on 3.3V.
- Never connect a real lamp, an LED strip or anything above 3.3V to these pins.

To use other pins, run `idf.py menuconfig` and open **Smart bulb**.

## 3. Install the tools

Do this on **the computer that the board plugs into**, not on a remote server.
ESP-IDF needs a few GB of disk space.

**Linux (Ubuntu or Debian):**

```sh
sudo apt-get install git wget flex bison gperf python3 python3-pip python3-venv \
  cmake ninja-build ccache libffi-dev libssl-dev dfu-util libusb-1.0-0
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.7 --recursive https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32c3
```

Then, in **every new terminal** where you work on the firmware:

```sh
. ~/esp/esp-idf/export.sh
```

If you later see `Permission denied` for the port, run
`sudo usermod -aG dialout $USER`, then sign out and in again.

**Windows:** use [Espressif's installer](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32c3/get-started/windows-setup.html),
choose version 5.5, and type the commands below in the **ESP-IDF PowerShell** it adds to the Start menu.

**macOS:** follow [Espressif's guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32c3/get-started/linux-macos-setup.html).

Also download this repository to that computer:

```sh
git clone https://github.com/JK-0/esp32-smart-bulb.git
```

## 4. Upload the firmware

Plug in the board, then:

```sh
cd esp32-smart-bulb/firmware
idf.py build            # several minutes the first time
idf.py flash monitor    # upload, then show the board's messages
```

`idf.py` finds the port by itself. If it picks the wrong one, add `-p`, such as
`idf.py -p /dev/ttyUSB0 flash monitor` on Linux or `-p COM3` on Windows.

The warm white LED should light up, the cool white one only faintly, and you should see:

```
E (590) bulb: No factory identity. Working as a plain bulb.
```

**That message is right at this point.** The board has the program, but doesn't
know which bulb it is. Leave the monitor with `Ctrl+]`.

<details>
<summary>Other way: upload from a web browser</summary>

Useful if you build on a server but the board is plugged into your own PC. The PC
needs only Chrome or Edge.

1. Where ESP-IDF is installed, run `idf.py build merge-bin`. Copy
   `build/merged-binary.bin` to your PC.
2. Open Espressif's [esptool-js](https://espressif.github.io/esptool-js/), choose
   **Connect** under Program, and pick the board.
3. Add `merged-binary.bin` at address `0x0` and program it.
4. In step 5 below, program `nvs.bin` at address `0x16000` the same way, **as a
   separate, second upload**. The merged file always erases the identity, so
   repeat this whenever you upload it again.

</details>

## 5. Register the board and upload its identity

Every bulb needs its own identity: a name, a private key and a certificate. The
[factory app](../factory-app/README.md) makes them. You never copy a key by hand;
it is already packed inside one file, `nvs.bin`.

```mermaid
sequenceDiagram
    participant Y as You
    participant F as Factory app
    participant B as Board
    participant M as Broker
    Y->>F: Register 1 bulb
    F->>F: Create ID, private key, certificate and codes
    F-->>Y: batch-1.zip
    Y->>B: Upload nvs.bin to 0x16000
    Y->>B: Send Wi-Fi password (step 6)
    B->>M: Connect, and prove it holds the private key
    M-->>F: The bulb has connected
    F-->>Y: Shown as tested
```

### 5.1 Give the broker an address the board can reach

Skip this on [AWS](../aws-cloud/README.md), where it is already set.

The broker's address is written into the identity, so set it **before**
registering. To the board, `localhost` means the board itself, so use the address
of the computer running the apps, such as `192.168.1.20` (`hostname -I` shows it),
or a server's domain name. Ask your router to always give that computer the same address.

```sh
cd esp32-smart-bulb/local
./setup.sh 192.168.1.20
grep -q '^MQTT_BIND=' .env || echo "MQTT_BIND=0.0.0.0" >> .env    # accept connections from other devices
docker compose up -d --wait
docker compose restart broker customer
```

If that computer has a firewall, allow TCP port 8883. If you have not created a
factory account yet, [invite yourself](../local/README.md#run-it).

### 5.2 Register

1. Open the factory app (<http://localhost:8082/>) and sign in.
2. Under **Register new bulbs**, enter a model such as `Dev board` and `1`, then
   choose **Register and download**.
3. Unpack `batch-1.zip` on the computer that the board is plugged into:

| File | What it is | What you do with it |
|---|---|---|
| `b-.../nvs.bin` | The identity, including the **private key** | Upload to the board |
| `b-.../device.key` | The private key on its own | Nothing. For the virtual bulb |
| `b-.../device.pem`, `ca.pem` | The bulb's certificate; how it recognises your broker | Nothing. Already in `nvs.bin` |
| `labels.html` | The label: ID, claim code, Wi-Fi setup code, QR code | Open it; you need it in steps 6 and 7. In production, print it and stick it on the bulb |

> Keep the ZIP secret, and use each identity on **one** board only. Two boards
> with the same identity keep disconnecting each other.

### 5.3 Upload the identity

Close the monitor first, and use your own folder name:

```sh
python -m esptool --chip esp32c3 write_flash 0x16000 batch-1/b-0123456789ab/nvs.bin
```

`0x16000` is the place in the chip's memory reserved for the identity. To check
that it was stored, run the same command with `verify_flash` instead of `write_flash`.

Now look at the messages again:

```sh
cd esp32-smart-bulb/firmware
idf.py monitor
```

You should see your bulb's ID:

```
W (590) bulb: I am b-0123456789ab, firmware 1.0.0
I (15849) wifi: Waiting for Wi-Fi setup over Bluetooth as b-0123456789ab
```

Later uploads with `idf.py flash` keep the identity. `idf.py erase-flash`
deletes it; if you still have the ZIP, upload `nvs.bin` again.

## 6. Connect it to Wi-Fi

1. Install **ESP BLE Provisioning** by Espressif, for
   [Android](https://play.google.com/store/apps/details?id=com.espressif.provble) or
   [iPhone](https://apps.apple.com/app/esp-ble-provisioning/id1473590141). Turn
   on Bluetooth, and allow the permissions it asks for.
2. Choose **Provision New Device**, then **I don't have a QR code**. The QR code
   on our label is for the customer app, not for this one.
3. If you don't see your bulb, remove the prefix `PROV_` (**Change** on Android,
   the app's settings on iPhone). Our bulbs are called `b-...`.
4. Choose your bulb's ID. For **Proof of Possession**, enter the **Wi-Fi setup
   code** from the label. It is not the claim code.
5. Choose your 2.4 GHz Wi-Fi and enter its password.

The monitor then shows:

```
I (16750) cloud: Connected
```

The factory page now counts the bulb as **Tested** when you reload it.

## 7. Release it and control it

1. On the factory page, choose **Mark ready**. Customers can't add a bulb before this.
2. Open the customer app (<http://localhost:8081/>), create an account and sign in.
3. Add the bulb with the **ID** and **claim code** from the label. When the app
   runs at `localhost`, type them in: the QR code would make your phone look for
   the app on the phone itself.
4. Change the colour. The LEDs should follow within a second or so.

**Done: your board is now a registered smart bulb.** To start Wi-Fi setup again,
unplug it and plug it back in five times, leaving it on for about a second each time.

## When something is wrong

| What you see | Likely cause |
|---|---|
| No port found | The cable only charges, or the [USB driver](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32c3/get-started/establish-serial-connection.html) is missing |
| Port is busy | Another monitor is open. Close it with `Ctrl+]` |
| `Failed to connect` while uploading | Hold **Boot**, press and release **Reset**, release **Boot**, and upload again |
| `This chip is ESP32..., not ESP32-C3` | Wrong board; see [step 1](#1-get-the-hardware) |
| `No factory identity` after step 5 | `nvs.bin` was not uploaded to `0x16000`, or was erased since |
| The phone app finds no bulb | Prefix still `PROV_`, Bluetooth or location off, or the bulb already has a Wi-Fi |
| The phone app rejects the code | Use the Wi-Fi setup code, not the claim code, from this bulb's own label |
| Wi-Fi setup fails | Wrong password, or a 5 GHz network |
| On Wi-Fi, but never `Connected` | The board can't reach the broker: see [5.1](#51-give-the-broker-an-address-the-board-can-reach). Check the address, `MQTT_BIND`, port 8883, and that it isn't a guest network |
| Certificate error | The broker's address changed after you registered the bulb, or the ZIP came from another installation. Register a new bulb |
| Connects and drops again and again | Two boards have the same identity, or the bulb was blocked |
| Customer app says wrong ID or code | The bulb isn't marked ready, already has an owner, or the code is mistyped |
| An LED stays dark | It is the wrong way round, or on another pin |

To see what the broker thinks, run `docker compose logs broker` in `local/`.

## How it works

```mermaid
flowchart TB
    on["Switched on"] --> light["Restore the last colour and light up"]
    light --> id{"Identity found?"}
    id -->|no| plain["Work as a plain bulb"]
    id -->|yes| wifi{"Wi-Fi known?"}
    wifi -->|no| setup["Wait for Wi-Fi setup over Bluetooth"]
    wifi -->|yes| five{"Fifth quick switch-on?"}
    five -->|yes| forget["Forget the Wi-Fi and restart"] --> on
    five -->|no| connect["Connect to the broker"]
    setup --> connect
    connect --> loop["Obey commands, report state, watch the heat"]
```

- **Light first.** The wall switch always gives light, with or without internet.
- **Heat.** It dims itself when the chip passes 90 C, and switches the LEDs off at 115 C.
- **Updates.** If new firmware can't reach the cloud, the bulb goes back to the old
  one the next time it restarts.

### What is in the chip's memory

| Address | Name | Content | Written by |
|---|---|---|---|
| `0x0` | bootloader | Starts the chip | `idf.py flash` |
| `0xc000` | partition table | This list, from [`partitions.csv`](partitions.csv) | `idf.py flash` |
| `0xd000` | `nvs` | Wi-Fi password, last colour | The bulb itself |
| `0x13000` | `otadata` | Which firmware copy to start | `idf.py flash`, updates |
| `0x16000` | `factory` | **Identity from the factory app** | You, with `nvs.bin` |
| `0x1c000` | `nvs_keys` | Keys for `nvs` and `factory`, on locked chips only | Factory upload tool |
| `0x20000` | `ota_0` | Firmware, first copy | `idf.py flash`, updates |
| `0x200000` | `ota_1` | Firmware, second copy | Updates |

### What is in the identity

| Name | Content | Used to |
|---|---|---|
| `id` | `b-0123456789ab` | Name the bulb everywhere |
| `uri` | `mqtts://192.168.1.20:8883` | Find your broker |
| `ca` | Certificate | Check that the broker is really yours |
| `cert`, `key` | Certificate and private key | Prove that the bulb is genuine |
| `pop` | Wi-Fi setup code | Stop a neighbour from setting up the bulb |

The claim code is not in the bulb. It is only on the label, and its hash is in the database.

### Messages

The bulb receives on `bulbs/ID/cmd` and reports on `bulbs/ID/state`, in JSON:

```json
{"on": true, "brightness": 40, "mode": "color", "kelvin": 3000, "color": [0, 0, 255], "firmware": "1.0.0"}
```

A command holds only what should change, without `firmware`. If any value is
invalid, the whole command is ignored.

### Code

| File | Job |
|---|---|
| `main/main.c` | Startup, identity, main loop, saving, heat limit |
| `main/light.c` | Brightness curve, colour mixing, power limit |
| `main/light_json.c` | Reads and writes the JSON messages |
| `main/pwm.c` | Drives the five LED channels |
| `main/wifi.c` | Wi-Fi and Bluetooth setup |
| `main/cloud.c` | Cloud connection and updates |
| `main/Kconfig.projbuild` | Pin settings in `menuconfig` |
| `release.py` | Builds and signs the firmware for bulbs you sell |
| `sdkconfig.defaults`, `sdkconfig.production` | ESP-IDF settings; extra ones for bulbs you sell |

## Factory production

A bare module has no USB socket. The manufacturer uploads through test pads,
**before the bulb is assembled, on an isolated 3.3V supply, never on mains**:

| Pad | Connect to a 3.3V USB-serial adapter |
|---|---|
| GPIO 21 (TX) | RX |
| GPIO 20 (RX) | TX |
| GND | GND |
| EN | Reset |
| GPIO 9 | Low while resetting, to start upload mode. GPIO 8 must be high |

The [factory upload tool](../factory-upload/README.md) uploads the firmware and **its own**
identity to each board, and shows the label that belongs to it. Then follow
[Make a batch of bulbs](../factory-app/README.md#make-a-batch-of-bulbs). Agree the
details with your manufacturer, together with the security settings below.

## Production security

Bulbs you sell need locked chips. Without that, someone with a serial adapter can copy a
bulb's private key or load other firmware.

| Protection | What it does |
|---|---|
| Secure boot | The chip starts only firmware signed with your key |
| Flash encryption | The firmware in the chip's memory is unreadable. Each chip makes its own key, and nobody ever sees it |
| Encrypted identity | The certificate, private key and Wi-Fi password are unreadable too |
| Limited upload mode | The upload pads can no longer read the memory |
| Debug port off | No debugger can look inside the running chip |

> **This is permanent.** A locked chip can't be unlocked, and can't be uploaded to by cable again.
> So far it has been rehearsed only in a chip emulator. Practise on 3 to 5 spare boards
> first, and read Espressif's
> [security guides](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32c3/security/index.html).

### 1. Create the signing key, once

In the ESP-IDF terminal, save it **outside this repository**:

```sh
cd esp32-smart-bulb/firmware
python release.py new-key /safe/place/signing-key.pem
```

- Make two backups, offline and in different places. **If you lose the key, you can never update the bulbs you sold.**
- Never send it to the manufacturer. Anyone who has it can make firmware your bulbs accept.

### 2. Build and sign

```sh
python release.py build /safe/place/signing-key.pem
```

| File in `build-production/` | Use |
|---|---|
| `secure-firmware.bin` | For the factory. It is signed, and holds no secret key |
| `bulb-1.0.0.bin` | For [updates](#release-an-update) of bulbs already sold |

### 3. Upload and lock

Use the [factory upload tool](../factory-upload/README.md#lock-the-chips-of-bulbs-you-sell) with `--secure`.

### What it can't do

- It stops ordinary copying. A well-equipped lab with the bulb in hand may still get in. Each
  bulb has its own key, so that exposes one bulb, which you can block.
- It doesn't hide the source code in this repository, if that is public.

## Release an update

1. Raise `PROJECT_VER` in `CMakeLists.txt`, then [build and sign](#2-build-and-sign).
2. Upload `bulb-VERSION.bin` to any HTTPS address with a normal public certificate.
3. Offer it to one test bulb, then a few percent, then everyone:

   ```sh
   cd ../local
   docker compose exec customer python manage.py ota 1.1.0 https://files.example.com/bulb-1.1.0.bin --device b-TEST-ID
   docker compose exec customer python manage.py ota 1.1.0 https://files.example.com/bulb-1.1.0.bin --percent 5
   docker compose exec customer python manage.py ota 1.1.0 https://files.example.com/bulb-1.1.0.bin --percent 100
   ```

   On AWS, [`aws-cloud/manage.sh`](../aws-cloud/README.md#update-firmware) uploads and offers the file in one step.

Each bulb reports its version in its state. Bulbs ignore offers that are not newer.

## Tests

The light logic runs on a PC:

```sh
cd firmware
gcc -Wall -fsanitize=address,undefined -Imain -I$IDF_PATH/components/json/cJSON \
  test/test_light.c main/light.c main/light_json.c $IDF_PATH/components/json/cJSON/cJSON.c \
  -lm -o /tmp/test_light && /tmp/test_light
```
