"""A pretend bulb, to try the cloud without hardware.

python virtual_bulb.py b-0123456789ab --host localhost
"""
import argparse
import json
from pathlib import Path

import paho.mqtt.client as paho

parser = argparse.ArgumentParser()
parser.add_argument("device")
parser.add_argument("--host", default="localhost")
parser.add_argument("--port", type=int, default=8883)
args = parser.parse_args()

folder = Path(__file__).resolve().parent / "out" / args.device
topic = f"bulbs/{args.device}/"
state = {"on": True, "brightness": 60, "mode": "white", "kelvin": 3000, "color": [255, 120, 40], "firmware": "virtual"}


def report(client):
    print("State:", json.dumps(state), flush=True)
    client.publish(topic + "state", json.dumps(state), qos=1, retain=True)


def on_connect(client, userdata, flags, reason, properties):
    print("Connected:", reason, flush=True)
    client.subscribe(topic + "cmd", 1)
    client.publish(topic + "online", "1", qos=1, retain=True)
    report(client)


def on_message(client, userdata, message):
    state.update(json.loads(message.payload))
    report(client)


client = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id=args.device)
client.tls_set(str(folder / "ca.pem"), str(folder / "device.pem"), str(folder / "device.key"))
client.will_set(topic + "online", "0", qos=1, retain=True)
client.on_connect = on_connect
client.on_message = on_message
client.connect_async(args.host, args.port, keepalive=30)
# AWS drops the very first connection while it registers the bulb, so keep trying.
client.loop_forever(retry_first_connection=True)
