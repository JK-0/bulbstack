"""Builds the ZIP file the production line needs for a batch."""
import base64
import contextlib
import csv
import html
import io
import secrets
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import segno
from esp_idf_nvs_partition_gen import nvs_partition_gen

from common.security import sha256

from . import ca
from .settings import settings

FACTORY_PARTITION = 0x6000  # size of "factory" in firmware/partitions.csv

README = """Batch {batch}: {count} x {model}

KEEP THIS FILE SECRET. It holds the private keys of these bulbs, and it can't
be downloaded again. Delete every copy once the bulbs are flashed.

1. Flash the firmware (see firmware/README.md).
2. Flash each bulb with its own identity:
       esptool.py --chip esp32c3 write_flash 0x16000 BULB-ID/nvs.bin
3. Print labels.html and stick each label on the right bulb.
4. Connect each bulb to the test Wi-Fi with the setup code on its label.
   The factory page then shows it as tested.
5. Switch the bulb off and on five times quickly, so it forgets the test Wi-Fi.
6. Mark the bulbs as ready to sell on the factory page.
"""

LABELS = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Labels</title>
<style>body{{font:11px Arial,sans-serif;margin:8mm}}
div{{display:inline-flex;gap:3mm;align-items:center;width:62mm;height:27mm;border:1px dashed #999;padding:2mm;margin:1mm;break-inside:avoid;box-sizing:border-box}}
svg{{width:22mm;height:22mm;flex:none}}b{{font-size:12px}}</style>
{labels}</html>"""


def _nvs_image(folder, files):
    """Packs the identity into the image that gets flashed."""
    for name, data in files.items():
        (folder / name).write_bytes(data)
    with contextlib.redirect_stdout(None):  # it prints a message for every bulb
        nvs_partition_gen.generate(SimpleNamespace(
            input=str(folder / "nvs.csv"), output="nvs.bin", outdir=str(folder),
            size=hex(FACTORY_PARTITION), version=2))
    return (folder / "nvs.bin").read_bytes()


def make_bulb(authority, broker_ca):
    """Returns the bulb's database values, its files and its label."""
    device = "b-" + secrets.token_hex(6)
    claim = base64.b32encode(secrets.token_bytes(10)).decode()
    setup = secrets.token_hex(4)
    key, cert = ca.issue(authority, device, 20)
    files = {"device.key": ca.pem(key), "device.pem": ca.pem(cert), "ca.pem": broker_ca}
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        rows = [("key", "type", "encoding", "value"), ("factory", "namespace", "", ""),
                ("id", "data", "string", device),
                ("uri", "data", "string", f"mqtts://{settings.mqtt_public_host}:8883"),
                ("pop", "data", "string", setup)]
        rows += [(k, "file", "string", str(folder / f))
                 for k, f in (("ca", "ca.pem"), ("cert", "device.pem"), ("key", "device.key"))]
        table = "\n".join(",".join(r) for r in rows) + "\n"
        files["nvs.bin"] = _nvs_image(folder, {**files, "nvs.csv": table.encode()})
    label = {"id": device, "claim_code": claim, "wifi_setup_code": setup,
             "link": f"{settings.customer_url.rstrip('/')}/#claim={device}.{claim}"}
    return (device, sha256(claim), ca.pem(cert).decode()), files, label


def make_batch(batch, model, count):
    """Returns the database values of every bulb, and the ZIP file."""
    authority = ca.load()
    broker_ca = Path(settings.broker_ca_file).read_bytes() if settings.broker_ca_file else ca.pem(authority[1])
    values, labels, out = [], [], io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for _ in range(count):
            row, files, label = make_bulb(authority, broker_ca)
            values.append(row)
            labels.append(label)
            for name, data in files.items():
                z.writestr(f"{label['id']}/{name}", data)
        table = io.StringIO()
        writer = csv.DictWriter(table, labels[0].keys())
        writer.writeheader()
        writer.writerows(labels)
        z.writestr("labels.csv", table.getvalue())
        z.writestr("labels.html", LABELS.format(labels="\n".join(
            f"<div>{segno.make(l['link'], error='m').svg_inline(border=2, omitsize=True)}<span><b>{html.escape(model)}</b><br>"
            f"ID: {l['id']}<br>Claim code:<br>{l['claim_code']}<br>Wi-Fi setup code: {l['wifi_setup_code']}</span></div>"
            for l in labels)))
        z.writestr("README.txt", README.format(batch=batch, model=model, count=count))
    return values, out.getvalue()
