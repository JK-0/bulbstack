# Factory upload tool

For the production line. It uploads the firmware and one identity to each bulb
board, checks that the board starts correctly, and shows the matching label to print.

Making your first single board? Follow the [firmware guide](../firmware/README.md) instead.

> **Only before assembly, and never on mains.** Power the board from USB or an isolated
> 3.3V supply. A computer connected to a mains bulb can kill.

```mermaid
flowchart TB
    plug["Worker plugs in a board"] --> check{"ESP32-C3 with 4 MB?"}
    check -->|no| fail["FAILED: set aside or retry"]
    check -->|yes| seen{"Board seen before?"}
    seen -->|yes| same["Use its identity again"]
    seen -->|no| next["Take the next unused identity"]
    same --> save["Write it down in the results file"]
    next --> save
    save --> upload["Upload firmware and identity, and verify"]
    upload --> start{"Board keeps running, with the right ID?"}
    start -->|no| fail
    start -->|yes| label["OK: print the label and attach it"]
    label --> plug
```

## Set up the computer

You need Python 3.9 or newer, on Windows, Linux or macOS. Nothing else from
Espressif is needed on this computer.

```sh
cd esp32-smart-bulb/factory-upload
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

Then copy two files into this folder:

| File | Where it comes from |
|---|---|
| `batch-1.zip` | The [factory app](../factory-app/README.md#make-a-batch-of-bulbs). **Secret**: it holds the bulbs' private keys |
| `merged-binary.bin`, for samples and development | A developer makes it with `idf.py build merge-bin`, in `firmware/build/` |
| `secure-firmware.bin`, for bulbs you sell | A developer [builds and signs](../firmware/README.md#production-security) it |

**Connecting the boards.** A development board needs only its USB cable. For a bare control
board, use a 3.3V USB-serial adapter and a jig with spring pins on the
[test pads](../hardware/README.md#programming-and-identity). Its RTS line must pull RESET low, and its DTR
line must pull BOOT low, with the usual two-transistor circuit from Espressif's boards.

## Upload a batch

```sh
python upload.py batch-1.zip merged-binary.bin
```

```
Firmware 1.0.0. 100 identities, 0 already uploaded.
Press Ctrl+C to stop.

Plug in a board.
  Board 7c:3b:0c:11:22:01 becomes b-0123456789ab. Uploading...
  OK    b-0123456789ab   (1 of 100)
  Print its label and attach it to this board now.

Unplug this board, then plug in the next one.
```

1. Plug in a board and wait for **OK**.
2. Print the label that opens in the browser, and attach it **before** you unplug the board.
   Until the bulb is assembled, attach it to the board's tray or bag.
3. Unplug the board and plug in the next one.

You can stop with `Ctrl+C` and run the same command later. It continues where it stopped.

| Option | Use |
|---|---|
| `--secure` | Lock each chip; see the next part |
| `--port COM3` | Always use this port, and press Enter for each board. Needed with a fixed jig or several USB adapters |
| `--baud 115200` | Slower and more reliable, for long cables |
| `--no-label` | Don't open labels, if you print them another way |

## Lock the chips of bulbs you sell

> **This is permanent.** A locked board can't be unlocked, get another identity, or be uploaded to by
> cable again. Practise on 3 to 5 spare boards first. It has not been tried on a real chip yet.

```sh
python upload.py batch-1.zip secure-firmware.bin --secure
```

The tool asks you to type `LOCK` once. Then, for each board, it:

1. Encrypts the identity with a new random key, and uploads it with the signed firmware.
2. Restarts the board. The chip makes its own secret key, encrypts its memory and locks itself.
3. Checks that the board starts with the right ID.
4. Asks the chip whether every protection is on. Only then does it say **OK**.

**Don't unplug the board while it is locking**, which can take a few minutes. Use a stable power supply.

| What happened | What to do |
|---|---|
| The power failed while a board was locking | Connect it again. The tool continues, or uploads again with a **new ID**. It then lists the old ID at the end: block that one |
| You connect a finished board again | The tool only checks it, and shows its label again |
| `NOT fully protected` | Don't sell this board. Connect it again once, then set it aside and tell the developer |
| A locked board doesn't start | It can't be repaired. Block its ID and throw it away |
| `not signed`, or `add --secure` | The wrong firmware file for this command |

## Files it writes

| File | Content |
|---|---|
| `batch-1-results.csv` | Time, bulb ID, board address, firmware and result of every upload. **Keep it**; it has no keys |
| `batch-1-label.html` | The latest label. Contains its claim code, so delete it at the end |

The results file is what stops one identity from going onto two boards. So:

- Keep it next to the ZIP, and never delete or edit it during a batch.
- Use each ZIP on **one computer only**. For two stations, register two batches.

## When a board fails

| Message | What to do |
|---|---|
| `Failed to connect` or `No serial data received` | Check the cable and jig. Hold BOOT, press RESET, and try again |
| `This chip is ..., not ESP32-C3` | Wrong board |
| `The chip has 2 MB of flash` | Wrong module; see the [hardware specification](../hardware/README.md#control-board) |
| `did not start correctly` | Try again once, then set the board aside |
| `keeps restarting` | Usually a weak 3.3V supply or a bad solder joint |
| `The identity does not fit this firmware` | Firmware and factory app are from different versions |
| `already open in another window` | Close the other window. After a crash, delete the `.lock` file it names |
| `Every identity of this batch is used` | Register a new batch |

Connect a failed board again and it keeps its identity. If you throw it away, block its ID
in the [factory app](../factory-app/README.md#block-a-stolen-or-hacked-bulb). The tool lists these IDs when it stops.

## After uploading

Continue with step 4 of [Make a batch of bulbs](../factory-app/README.md#make-a-batch-of-bulbs):
connect each bulb to the test Wi-Fi, then mark the batch ready. When it is finished, delete
every copy of the ZIP.

## Limits

- **Without `--secure`, someone who opens a bulb can copy its private key.** Don't sell such bulbs.
- This computer still sees every identity before it is locked. Protect it, and delete the ZIP after the batch.
- Connecting each bulb to the test Wi-Fi is still done by hand, with a phone.
- It was tested with Espressif's chip emulator, including locking and power cuts. It has not been
  tried with a real board, jig or label printer.

## Tests

```sh
python -m unittest
```
