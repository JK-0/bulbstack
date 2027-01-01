"""Uploads the firmware and one identity to each bulb of a batch.

python upload.py batch-1.zip merged-binary.bin              for development
python upload.py batch-1.zip secure-firmware.bin --secure   for bulbs you sell; locks the chip for ever

Each identity goes to one board only. Which board got which is kept in
batch-1-results.csv, so you can stop and continue at any time.
"""
import argparse
import csv
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import webbrowser
import zipfile
from datetime import datetime
from pathlib import Path

import serial
from serial.tools import list_ports

import secure

PARTITION_TABLE = 0xC000  # as in firmware/sdkconfig.defaults
FLASH_SIZE = 4  # MB
START_TIMEOUT = 20  # seconds
LOCK_TIMEOUT = 240  # the first start of a secure board encrypts its whole memory
WATCH_TIME = 5  # seconds the board must then keep running
RESCUED = "unknown"  # written down instead of the address of a rescued board
FIELDS = ["time", "bulb_id", "mac", "firmware", "result", "detail"]
LABEL_STYLE = ("<style>@page{margin:0}body{margin:0!important}div{border:0!important;margin:0!important}</style>"
               "<script>onload=()=>print()</script>")


class UploadError(Exception):
    """A problem with one board. The text is shown to the worker."""


class Firmware:
    """The merged-binary.bin made by "idf.py build merge-bin", or secure-firmware.bin made by firmware/release.py."""

    def __init__(self, path):
        self.image = Path(path).read_bytes()
        if self.image[:1] != b"\xe9" or len(self.image) < 0x20000:  # the app starts at 0x20000
            sys.exit(f"{path} is not a merged firmware file. Create it with: idf.py build merge-bin")
        partitions = dict(self._partitions())
        if "factory" not in partitions or "ota_0" not in partitions:
            sys.exit(f"{path} is not the bulb firmware: it has no place for an identity")
        self.identity_at, self.identity_size = partitions["factory"]
        # The app description follows the image header and the first segment header.
        app = partitions["ota_0"][0] + 32
        magic, self.version, self.name = struct.unpack_from("<I12x32s32s", self.image, app)
        self.version, self.name = (v.split(b"\0")[0].decode("ascii", "replace") for v in (self.version, self.name))
        if magic != 0xABCD5432 or self.name != "smart_bulb":
            sys.exit(f"{path} is not the bulb firmware")
        self.keys_at, _ = partitions.get("nvs_keys", (None, 0))
        bootloader = secure.signed_by(self.image, 0, PARTITION_TABLE)
        program = secure.signed_by(self.image, partitions["ota_0"][0], sum(partitions["ota_0"]))
        # A half-signed file could lock a chip that then never starts.
        if bootloader != program:
            sys.exit(f"{path} is not signed correctly. Create it again with firmware/release.py")
        self.signer = bootloader

    def _partitions(self):
        for at in range(PARTITION_TABLE, PARTITION_TABLE + 0xC00, 32):
            magic, _, _, offset, size, name = struct.unpack_from("<HBBII16s", self.image, at)
            if magic != 0x50AA:
                return
            yield name.split(b"\0")[0].decode(), (offset, size)

    def with_identity(self, identity):
        """One image for the whole board. It also clears any Wi-Fi details saved earlier."""
        if len(identity) != self.identity_size:
            sys.exit("The identity does not fit this firmware. Are the ZIP file and the firmware from the same version?")
        image = bytearray(self.image)
        if self.signer:
            identity, keys = secure.encrypt_identity(identity)
            image[self.keys_at:self.keys_at + len(keys)] = keys
        image[self.identity_at:self.identity_at + self.identity_size] = identity
        return bytes(image)


class Batch:
    """The ZIP file from the factory app, and the record of what was done with it."""

    def __init__(self, path):
        self.path = Path(path)
        self.zip = zipfile.ZipFile(self.path)
        self.ids = [n.split("/")[0] for n in self.zip.namelist() if re.fullmatch(r"b-[0-9a-f]{12}/nvs\.bin", n)]
        if not self.ids:
            sys.exit(f"{path} is not a batch file from the factory app")
        self.record = self.path.with_name(self.path.stem + "-results.csv")
        self.label_file = self.path.with_name(self.path.stem + "-label.html")
        self.board_of, self.result_of = {}, {}
        if self.record.exists():
            with open(self.record, newline="") as f:
                for row in csv.DictReader(f):
                    self._remember(row["bulb_id"], row["mac"], row["result"])
        if set(self.board_of) - set(self.ids):
            sys.exit(f"{self.record} belongs to another batch")

    def _remember(self, bulb, mac, result):
        self.board_of[bulb], self.result_of[bulb] = mac, result

    def identity_for(self, mac):
        """A board seen before keeps its identity. A new board gets one that was never used."""
        for bulb, board in self.board_of.items():
            if board == mac != RESCUED:
                return bulb
        return next((b for b in self.ids if b not in self.board_of), None)

    def save(self, bulb, mac, firmware, result, detail=""):
        new = not self.record.exists()
        with open(self.record, "a", newline="") as f:
            writer = csv.writer(f)
            if new:
                writer.writerow(FIELDS)
            writer.writerow([datetime.now().isoformat(" ", "seconds"), bulb, mac, firmware, result, detail])
            f.flush()
            os.fsync(f.fileno())
        self._remember(bulb, mac, result)

    def identity(self, bulb):
        return self.zip.read(f"{bulb}/nvs.bin")

    def label(self, bulb):
        """Writes the label of one bulb to a page that opens the print window."""
        page = self.zip.read("labels.html").decode()
        mine = [line for line in page.splitlines() if line.startswith("<div>") and f"ID: {bulb}<" in line]
        if len(mine) != 1:
            raise UploadError("The ZIP file has no label for this bulb")
        head = page[:page.index("<div>")]
        self.label_file.write_text(head + LABEL_STYLE + mine[0].removesuffix("</html>") + "</html>", encoding="utf-8")
        return self.label_file

    def count(self, result):
        return sum(r == result for r in self.result_of.values())


class Board:
    """An ESP32-C3 on a serial port."""

    def __init__(self, port, baud):
        self.port, self.baud = port, baud
        self.interrupted = False  # locked, but the power failed before its memory was encrypted

    def _esptool(self, *args):
        command = [sys.executable, "-m", "esptool", "--chip", "esp32c3", "--port", self.port, "--baud", str(self.baud),
                   "--before", "default_reset", "--after", "no_reset_stub", *args]
        try:
            done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            raise UploadError("The board stopped answering")
        if done.returncode:
            lines = [line for line in done.stdout.splitlines() if line.strip()]
            wrong = [line for line in lines if "fatal error" in line.lower()]
            raise UploadError((wrong or lines or ["Upload failed"])[-1].strip())
        return done.stdout

    def inspect(self):
        """Returns the board's unique address, after checking that the chip fits."""
        text = self._esptool("flash_id")
        mac = re.search(r"MAC:\s*([0-9a-f:]{17})", text)
        size = re.search(r"Detected flash size:\s*(\d+)MB", text)
        if not mac or not size:
            raise UploadError("Could not read the chip")
        if int(size[1]) < FLASH_SIZE:
            raise UploadError(f"The chip has {size[1]} MB of flash, but {FLASH_SIZE} MB is needed")
        return mac[1]

    def protection(self):
        """Asks the chip itself which protections are on. This works on a locked chip too."""
        text = self._esptool("--no-stub", "get_security_info")
        flags = re.search(r"^Flags: (0x[0-9a-f]+)", text, re.M)
        count = re.search(r"Crypt Count.*: (0x[0-9a-f]+)", text)
        purposes = re.search(r"^Key Purposes: \((.*)\)", text, re.M)
        if not flags or not count or not purposes:
            raise UploadError("Could not read the chip's security settings")
        flags, count = int(flags[1], 16), int(count[1], 16)
        purposes = [int(p) for p in purposes[1].split(",") if p.strip()]
        self.interrupted = count == 0 and bool(flags & 0b101)
        return {
            "secure boot": bool(flags & 1) and 9 in purposes,  # 9: fingerprint of the signing key
            "flash encryption": count == 7 and 4 in purposes,  # 7: can't be switched off again; 4: encryption key
            "limited upload mode": bool(flags & 1 << 2),
            "debug port off": bool(flags & 1 << 7),
        }

    def write(self, image):
        with tempfile.TemporaryDirectory() as folder:  # private to this user; it holds the bulb's key
            file = Path(folder) / "bulb.bin"
            file.write_bytes(image)
            # esptool checks what it wrote, except on a locked chip. There the chip checks the signature itself.
            mode = ("--no-stub", "write_flash", "--force") if self.interrupted else ("write_flash",)
            self._esptool(*mode, "--flash_size", "keep", "0x0", str(file))

    def open_and_restart(self):
        link = serial.serial_for_url(self.port, 115200, timeout=0.2, do_not_open=True)
        link.dtr = link.rts = False
        link.open()
        link.rts = True  # holds the chip in reset
        time.sleep(0.1)
        link.reset_input_buffer()
        link.rts = False
        return link

    def started_as(self, timeout=None):
        """Restarts the board and returns the ID it announces, if it then keeps running."""
        seen, bulb = b"", None
        with self.open_and_restart() as link:
            until = time.monotonic() + (timeout or START_TIMEOUT)
            while time.monotonic() < until:
                seen += link.read(4096)
                found = re.search(rb"I am (b-[0-9a-f]{12}), firmware \S", seen)
                if found and not bulb:
                    bulb, seen = found[1].decode(), seen[found.end():]
                    until = time.monotonic() + WATCH_TIME
                if bulb and b"rst:0x" in seen:  # printed by the chip at every start
                    raise UploadError("The board keeps restarting. Check its 3.3V supply")
        if not bulb:
            raise UploadError("The firmware was uploaded, but the board did not start correctly")
        return bulb


def process(batch, firmware, board):
    """Handles one board. Returns its bulb ID, or None when every identity is used."""
    if any(board.protection().values()):
        if not firmware.signer:
            raise UploadError("This chip was locked by a secure upload. It can't take development firmware")
        if not board.interrupted:
            return check_again(batch, firmware, board)
        # It hides its address now, so we can't tell which identity it had. It gets a new one.
        print("  The power failed while this chip was being locked. Uploading again, with a new identity.")
        mac = RESCUED
    else:
        mac = board.inspect()
    bulb = batch.identity_for(mac)
    if not bulb:
        return None
    print(f"  Board {mac} becomes {bulb}. Uploading...", flush=True)
    # Saved first, so that a power cut can't give this identity to a second board.
    batch.save(bulb, mac, firmware.version, "started")
    try:
        board.write(firmware.with_identity(batch.identity(bulb)))
        if firmware.signer:
            print("  Locking the chip. Do NOT unplug it; this can take a few minutes...", flush=True)
        running = board.started_as(LOCK_TIMEOUT if firmware.signer else None)
        if running != bulb:
            raise UploadError(f"The board started as {running} instead of {bulb}")
        if firmware.signer:
            check_locked(board)
    except (UploadError, serial.SerialException) as e:
        batch.save(bulb, mac, firmware.version, "failed", str(e))
        raise
    batch.save(bulb, mac, firmware.version, "ok")
    return bulb


def check_locked(board):
    missing = [name for name, on in board.protection().items() if not on]
    if missing:
        raise UploadError("The chip is NOT fully protected. Missing: " + ", ".join(missing))


def check_again(batch, firmware, board):
    """A locked and encrypted chip can't be uploaded to again. Checks that it runs, and is one of ours."""
    print("  This chip is already locked. Checking it. Do NOT unplug it...", flush=True)
    bulb = board.started_as(LOCK_TIMEOUT)
    if bulb not in batch.board_of:
        raise UploadError(f"This chip is locked as {bulb}, which was not uploaded from this batch")
    check_locked(board)
    if batch.result_of[bulb] != "ok":
        batch.save(bulb, batch.board_of[bulb], firmware.version, "ok", "checked again")
    return bulb


def usb_ports():
    return {p.device for p in list_ports.comports() if p.vid is not None}


def wait_for_board(finished):
    """Waits until the finished board is unplugged and exactly one board is plugged in."""
    print("\nPlug in a board." if finished is None else "\nUnplug this board, then plug in the next one.", flush=True)
    warned = False
    while True:
        ports = usb_ports()
        if finished not in ports:
            finished = None
            if len(ports) == 1:
                time.sleep(1)  # let the computer finish connecting
                return ports.pop()
        if len(ports) > 1 and not warned:
            print("  More than one USB serial device. Leave one, or choose it with --port.", flush=True)
            warned = True
        time.sleep(0.3)


def summary(batch):
    unfinished = [b for b in batch.ids if batch.result_of.get(b, "ok") != "ok"]
    unused = len(batch.ids) - len(batch.board_of)
    print(f"\n{batch.count('ok')} of {len(batch.ids)} bulbs uploaded, {len(unfinished)} failed, {unused} not used yet.")
    if unfinished:
        print("Try these boards again. If you throw a board away, or it got another ID, block this ID in the factory app:")
        for bulb in unfinished:
            print(f"  {bulb}  board {batch.board_of[bulb]}")
    if batch.record.exists():
        print(f"Details: {batch.record}")


def main():
    parser = argparse.ArgumentParser(description="Uploads the firmware and one identity to each bulb of a batch.")
    parser.add_argument("batch", help="ZIP file from the factory app")
    parser.add_argument("firmware", help="merged-binary.bin, or secure-firmware.bin with --secure")
    parser.add_argument("--port", help="serial port, such as COM3 or /dev/ttyUSB0. Default: find it")
    parser.add_argument("--baud", type=int, default=460800, help="lower it, for example to 115200, if uploads fail")
    parser.add_argument("--no-label", action="store_true", help="do not open each label for printing")
    parser.add_argument("--secure", action="store_true", help="lock each chip for ever, with signed firmware only")
    args = parser.parse_args()
    for file in (args.batch, args.firmware):
        if not Path(file).is_file():
            parser.error(f"{file} does not exist")

    os.umask(0o077)
    lock = Path(args.batch + ".lock")
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        sys.exit(f"This batch is already open in another window. If it is not, delete {lock}")
    try:
        firmware, batch = Firmware(args.firmware), Batch(args.batch)
        print(f"Firmware {firmware.version}. {len(batch.ids)} identities, {batch.count('ok')} already uploaded.")
        if args.secure and not (firmware.signer and firmware.keys_at):
            sys.exit(f"{args.firmware} is not signed. Create secure-firmware.bin with firmware/release.py")
        if firmware.signer and not args.secure:
            sys.exit(f"{args.firmware} locks chips for ever. If you want that, add --secure")
        if args.secure:
            print(f"Signing key: {firmware.signer[:16]}")
            print("This locks every board you connect, FOR EVER. It can't be undone or uploaded to by cable again.")
            if input("Type LOCK to continue: ").strip() != "LOCK":
                sys.exit("Stopped. Nothing was changed.")
        print("Press Ctrl+C to stop.")
        finished = None
        try:
            while True:
                if args.port:
                    input("\nConnect a board, then press Enter. ")
                port = args.port or wait_for_board(finished)
                try:
                    bulb = process(batch, firmware, Board(port, args.baud))
                    if not bulb:
                        print("  Every identity of this batch is used. Register a new batch for this board.")
                        break
                    print(f"  OK    {bulb}   ({batch.count('ok')} of {len(batch.ids)})")
                    if not args.no_label:
                        webbrowser.open(batch.label(bulb).resolve().as_uri())
                        print("  Print its label and attach it to this board now.")
                except (UploadError, serial.SerialException) as e:
                    print(f"  FAILED   {e}\n  Set this board aside, or connect it again to retry.")
                finished = port
        except (KeyboardInterrupt, EOFError):
            pass
        summary(batch)
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
