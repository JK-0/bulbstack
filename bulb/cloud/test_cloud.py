"""End-to-end test against a running stack. See docs/CLOUD.md for how to run it.

Uses two fresh bulbs made by factory.py and already imported:
python test_cloud.py BULB_A BULB_B
"""
import json
import secrets
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import paho.mqtt.client as paho

API = "http://localhost:8081"
FACTORY = Path(__file__).resolve().parent.parent / "factory"
A, B = sys.argv[1:3]


def call(method, path, body=None, token=None):
    request = urllib.request.Request(API + path, method=method)
    if token:
        request.add_header("Authorization", "Bearer " + token)
    data = None
    if body is not None:
        request.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(request, data, timeout=10) as r:
            text = r.read()
            return r.status, json.loads(text) if text and path != "/" else text
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def wait_for(check, what):
    for _ in range(50):
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("timed out: " + what)


def claim_code(device):
    return (FACTORY / "out" / device / "label.txt").read_text().split("Claim code: ")[1].split("\n")[0]


def bulb_client(device, client_id=None, cert=True):
    c = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id=client_id or device)
    folder = FACTORY / "out" / device
    c.tls_set(str(folder / "ca.pem"), *([str(folder / "device.pem"), str(folder / "device.key")] if cert else []))
    return c


def signup():
    email = f"test-{secrets.token_hex(6)}@example.com"
    status, body = call("POST", "/v1/signup", {"email": email, "password": "correct horse"})
    assert status == 201, body
    return email, body["token"]


def device(token, name):
    return next(d for d in call("GET", "/v1/devices", token=token)[1] if d["id"] == name)


wait_for(lambda: call("GET", "/healthz")[0] == 200, "API healthy")
email, alice = signup()
_, mallory = signup()

# Accounts
assert call("POST", "/v1/login", {"email": email.upper(), "password": "correct horse"})[0] == 200
assert call("POST", "/v1/login", {"email": email, "password": "wrong password"})[0] == 401
assert call("POST", "/v1/signup", {"email": email, "password": "correct horse"})[0] == 409
assert call("GET", "/v1/devices")[0] in (401, 403)
assert call("GET", "/v1/devices", token="nonsense")[0] == 401

# Claiming
assert call("POST", "/v1/devices", {"id": A, "code": "WRONG"}, alice)[0] == 404
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A)}, alice)[0] == 201
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A)}, mallory)[0] == 404
assert call("POST", f"/v1/devices/{A}/state", {"on": False}, alice)[0] == 409  # offline

# Control
bulb = subprocess.Popen([sys.executable, str(FACTORY / "virtual_bulb.py"), A], stdout=subprocess.DEVNULL)
try:
    wait_for(lambda: device(alice, A)["online"] and device(alice, A)["state"], "bulb online")
    change = {"on": False, "brightness": 20, "mode": "color", "color": [1, 2, 3]}
    assert call("POST", f"/v1/devices/{A}/state", change, alice)[0] == 202
    wait_for(lambda: change.items() <= device(alice, A)["state"].items(), "state reported")
    for bad in ({}, {"brightness": 0}, {"brightness": "5"}, {"on": None}, {"kelvin": 9000}, {"color": [1, 2]}, {"x": 1}):
        assert call("POST", f"/v1/devices/{A}/state", bad, alice)[0] == 422, bad

    # Another user can't see or touch it
    assert call("GET", "/v1/devices", token=mallory)[1] == []
    for method, path, body in (("POST", f"/v1/devices/{A}/state", {"on": True}),
                               ("PATCH", f"/v1/devices/{A}", {"name": "x"}), ("DELETE", f"/v1/devices/{A}", None)):
        assert call(method, path, body, mallory)[0] == 404

    # Bulb B, even when it claims to be A, can't read or write A's topics
    seen = []
    evil = bulb_client(B, client_id=A)
    evil.on_message = lambda c, u, m: seen.append(m.topic)
    evil.connect("localhost", 8883)
    evil.loop_start()
    wait_for(evil.is_connected, "bulb B connected")
    evil.subscribe([(f"bulbs/{A}/#", 1), ("bulbs/#", 1), (f"bulbs/{A}/cmd", 1)])
    evil.publish(f"bulbs/{A}/state", '{"hacked": true}', qos=1)
    evil.publish(f"bulbs/{A}/cmd", '{"on": true}', qos=1)
    evil.publish(f"bulbs/{B}/state", "not json", qos=1)
    time.sleep(0.5)
    assert call("POST", f"/v1/devices/{A}/state", {"brightness": 33}, alice)[0] == 202
    wait_for(lambda: device(alice, A)["state"]["brightness"] == 33, "still works")
    assert "hacked" not in device(alice, A)["state"] and device(alice, A)["state"]["on"] is False
    assert seen == [], seen
    evil.disconnect()
    evil.loop_stop()

    # No certificate, no connection
    anonymous = bulb_client(A, cert=False)
    refused = []
    anonymous.on_connect = lambda c, u, f, reason, p: refused.append(reason.is_failure)
    try:
        anonymous.connect("localhost", 8883)
        for _ in range(10):
            anonymous.loop(0.1)
    except (ssl.SSLError, OSError):
        pass
    assert False not in refused
finally:
    bulb.kill()  # no goodbye: the broker must notice by itself
    bulb.wait()
wait_for(lambda: not device(alice, A)["online"], "bulb shown offline")

# Release, logout, account deletion
assert call("DELETE", f"/v1/devices/{A}", token=alice)[0] == 204
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A).lower()}, mallory)[0] == 201
assert call("POST", "/v1/logout", token=alice)[0] == 204
assert call("GET", "/v1/devices", token=alice)[0] == 401
assert call("DELETE", "/v1/account", token=mallory)[0] == 204
assert call("GET", "/v1/devices", token=mallory)[0] == 401

# Password guessing is slowed down
codes = [call("POST", "/v1/login", {"email": email, "password": "guess guess"})[0] for _ in range(11)]
assert codes[0] == 401 and codes[-1] == 429, codes
print("All cloud tests passed")
