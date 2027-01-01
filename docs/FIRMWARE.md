# Firmware guide

For the ESP32-C3, written in C with ESP-IDF 5.5.

> Develop on an **ESP32-C3 development board powered by USB**, with plain LEDs
> and resistors on the five pins. Never connect a computer to a bulb on mains power.

## What it does

- Gives light as soon as the wall switch is on, with or without internet
- Restores the last colour and brightness, and fades between settings
- Sets up Wi-Fi over Bluetooth, protected by a code on the label
- Dims itself when hot, and switches the LEDs off when too hot
- Updates over the internet, and goes back if new firmware can't reach the cloud
- Starts Wi-Fi setup again after five quick off/on switches

| File | Job |
|---|---|
| `main/main.c` | Startup, main loop, saving, heat limit |
| `main/light.c` | Brightness curve, colour mixing, power limit |
| `main/light_json.c` | Reads and writes the JSON messages |
| `main/pwm.c` | Drives the five LED channels |
| `main/wifi.c` | Wi-Fi and Bluetooth setup |
| `main/cloud.c` | Cloud connection and updates |

| Channel | Red | Green | Blue | Cool white | Warm white |
|---|---|---|---|---|---|
| GPIO | 4 | 5 | 6 | 7 | 10 |

Change the pins with `idf.py menuconfig`, under **Smart bulb**.

## Build and flash a development board

Install [ESP-IDF 5.5](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32c3/get-started/index.html), then:

```sh
cd firmware
idf.py build
idf.py flash
```

Give the board an identity. Register a bulb on the
[factory page](../factory-app/README.md#make-a-batch-of-bulbs) and unpack the ZIP
file. The name given to `local/setup.sh` must be one the board can reach your
broker at, not `localhost`, and `MQTT_BIND=0.0.0.0` must be in `local/.env`.

```sh
esptool.py --chip esp32c3 write_flash 0x16000 batch-1/b-YOUR-ID/nvs.bin
idf.py monitor
```

Then use Espressif's **ESP BLE Provisioning** phone app to send your Wi-Fi
details. Choose the device with your bulb's ID, and enter the Wi-Fi setup code
from `labels.html` when it asks for the proof of possession. In the app's
settings, clear the device name prefix, because these bulbs do not use `PROV_`.

## Tests

The light logic runs on a PC:

```sh
cd firmware
gcc -Wall -fsanitize=address,undefined -Imain -I$IDF_PATH/components/json/cJSON \
  test/test_light.c main/light.c main/light_json.c $IDF_PATH/components/json/cJSON/cJSON.c \
  -lm -o /tmp/test_light && /tmp/test_light
```

## Production security

`sdkconfig.production` turns on secure boot, flash encryption and encrypted
storage. Without them, someone with a bulb in hand can copy its identity or load
other firmware.

> **These settings burn permanent fuses in the chip.** A mistake makes the chip
> useless. Practise on spare boards, and read Espressif's
> [security guides](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32c3/security/index.html) first.

```sh
idf.py -B build-production -D SDKCONFIG=build-production/sdkconfig \
  -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.production" build
```

This configuration compiles, but has not been tried on a chip. Still to do with
your manufacturer:

- Create the signing key, keep it offline with a backup, and sign the bootloader
  and app. **If you lose the key you can never update those bulbs again.**
- Encrypt each bulb's identity partition and its `nvs_keys` partition.
- Automate flashing and locking on the production line. The factory app creates
  and tracks the identities, but does not flash bulbs.

## Release an update

1. Raise `PROJECT_VER` in `CMakeLists.txt`, then build and sign.
2. Upload the `.bin` to any HTTPS address with a normal public certificate.
3. Offer it to one test bulb, then a few percent, then everyone:

   ```sh
   cd ../local
   docker compose exec customer python manage.py ota 1.1.0 https://files.example.com/bulb-1.1.0.bin --device b-TEST-ID
   docker compose exec customer python manage.py ota 1.1.0 https://files.example.com/bulb-1.1.0.bin --percent 5
   docker compose exec customer python manage.py ota 1.1.0 https://files.example.com/bulb-1.1.0.bin --percent 100
   ```

   On AWS, [`aws-cloud/manage.sh`](../aws-cloud/README.md#update-firmware) uploads and offers the file in one step.

Each bulb reports its version in its state. Bulbs ignore offers that are not newer.
