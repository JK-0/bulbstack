"""Builds and signs the firmware for bulbs you sell. Run it in the ESP-IDF terminal:

python release.py new-key PATH/signing-key.pem    once, ever
python release.py build PATH/signing-key.pem      for every version
"""
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "build-production"


def run(*command):
    done = subprocess.run([sys.executable, *map(str, command)], cwd=HERE)
    if done.returncode:
        sys.exit("Stopped because of the error above")


def new_key(key):
    if key.exists():
        sys.exit(f"{key} already exists, and is never overwritten")
    os.umask(0o077)
    run("-m", "espsecure", "generate_signing_key", "--version", "2", "--scheme", "rsa3072", key)
    print("\nMake two backups of this file, offline and in different places. Anyone who has it can make\n"
          "firmware your bulbs accept. Without it, you can never update the bulbs you sold.")


def build(key):
    if not key.is_file():
        sys.exit(f"{key} does not exist. Create it once with: python release.py new-key {key}")
    (OUT / "sdkconfig").unlink(missing_ok=True)  # always start from the settings in the two files
    run(Path(os.environ["IDF_PATH"]) / "tools" / "idf.py", "-B", OUT, "-D", f"SDKCONFIG={OUT / 'sdkconfig'}",
        "-D", "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.production", "build")
    version = re.search(r'PROJECT_VER "([^"]+)"', (HERE / "CMakeLists.txt").read_text())[1]
    bootloader, app = OUT / "bootloader-signed.bin", OUT / f"bulb-{version}.bin"
    for source, signed in ((OUT / "bootloader" / "bootloader.bin", bootloader), (OUT / "smart_bulb.bin", app)):
        run("-m", "espsecure", "sign_data", "--version", "2", "--keyfile", key, "--output", signed, source)
    run("-m", "esptool", "--chip", "esp32c3", "merge_bin", "--output", OUT / "secure-firmware.bin",
        "0x0", bootloader, "0xc000", OUT / "partition_table" / "partition-table.bin",
        "0x13000", OUT / "ota_data_initial.bin", "0x20000", app)
    print(f"\nFor the factory upload tool: {OUT / 'secure-firmware.bin'}\nFor updates of sold bulbs:   {app}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("new-key", "build"):
        sys.exit(__doc__)
    if "IDF_PATH" not in os.environ:
        sys.exit("Open the ESP-IDF terminal first")
    {"new-key": new_key, "build": build}[sys.argv[1]](Path(sys.argv[2]).resolve())
