"""End-to-end test. Run it with ./test.sh, which starts a throwaway stack."""
import base64
import csv
import hashlib
import hmac
import io
import json
import re
import secrets
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import paho.mqtt.client as paho
from cryptography import x509

API = "http://localhost:18081"
HTTPS = "https://localhost:18443"
MQTT_PORT = 18883
LOG = Path("apps.log")
FACTORY = "http://localhost:18082"
BULBS = Path("batch")


def random_ip():
    return "203.0.113.%d" % secrets.randbelow(250) if secrets.randbelow(2) else "198.51.100.%d" % secrets.randbelow(250)


def call(method, path, body=None, token=None, base=API, ip=None):
    request = urllib.request.Request(base + path, method=method)
    # The API believes this header from its own network, as it would from a proxy.
    request.add_header("X-Forwarded-For", ip or random_ip())
    if token:
        request.add_header("Authorization", "Bearer " + token)
    data = None
    if body is not None:
        request.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(request, data, timeout=10, context=ssl._create_unverified_context()) as r:
            text = r.read()
            return r.status, json.loads(text) if text and r.headers["Content-Type"] == "application/json" else text
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def wait_for(check, what):
    for _ in range(50):
        if check():
            return
        time.sleep(0.1)
    raise AssertionError("timed out: " + what)


def claim_code(device):
    return labels[device]["claim_code"]


def bulb_client(device, client_id=None, cert=True):
    c = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id=client_id or device)
    folder = BULBS / device
    c.tls_set(str(folder / "ca.pem"), *([str(folder / "device.pem"), str(folder / "device.key")] if cert else []))
    return c


def mailed(kind, email, subject):
    """Returns the newest link token sent to an address, once it shows up in the log."""
    pattern = rf"Email to {re.escape(email)}: {subject}\n.*?#{kind}=([\w-]+)"
    found = []

    def check():
        found[:] = [t for t in re.findall(pattern, LOG.read_text(), re.S) if t not in used]
        return found
    wait_for(check, f"{kind} email")
    used.add(found[-1])
    return found[-1]


def verify_token(email):
    return mailed("verify", email, "Confirm your email")


def signup(password="correct horse"):
    email = f"test-{secrets.token_hex(6)}@example.com"
    assert call("POST", "/v1/signup", {"email": email, "password": password})[0] == 202
    assert call("POST", "/v1/email/verify", {"token": verify_token(email)})[0] == 204
    return email, login(email, password)[1]["token"]


def login(email, password, **options):
    return call("POST", "/v1/login", {"email": email, "password": password}, **options)


used = set()


def device(token, name):
    return next(d for d in call("GET", "/v1/devices", token=token)[1] if d["id"] == name)


def totp(secret, shift=0):
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", int(time.time()) // 30 + shift), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return "%06d" % ((struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1000000)


def factory(method, path, body=None, token=None, **options):
    return call(method, path, body, token, base=FACTORY, **options)


def bulb_status(device):
    return factory("GET", "/v1/bulbs/" + device, token=admin)[1]


def visit(device):
    """The bulb connects once, as it does on the production line."""
    process = subprocess.Popen([sys.executable, "virtual_bulb.py", str(BULBS / device), "--port", str(MQTT_PORT)],
                               stdout=subprocess.DEVNULL)
    wait_for(lambda: bulb_status(device)["firmware"] == "virtual", "bulb tested")
    process.kill()
    process.wait()


wait_for(lambda: call("GET", "/healthz")[0] == 200 and factory("GET", "/healthz")[0] == 200, "both apps healthy")

# Factory: the first admin joins by invitation, with an authenticator
if time.time() % 30 > 20:  # the codes used below must not change halfway
    time.sleep(30 - time.time() % 30)
invite = Path("invite.txt").read_text().split("#invite=")[1].strip()
status, info = factory("POST", "/v1/invite/open", {"token": invite})
assert status == 200 and info["email"] == "boss@example.com" and "<svg" in info["qr_svg"]
strong = "a long factory password"
assert factory("POST", "/v1/invite/accept", {"token": invite, "password": strong, "code": "000000"})[0] == 400
code = totp(info["secret"], -1)
status, body = factory("POST", "/v1/invite/accept", {"token": invite, "password": strong, "code": code})
assert status == 200, body
admin = body["token"]
assert factory("POST", "/v1/invite/open", {"token": invite})[0] == 400  # works once


def staff_login(password, code, **options):
    return factory("POST", "/v1/login", {"email": "boss@example.com", "password": password, "code": code}, **options)


assert staff_login(strong, code)[0] == 401  # a used code
assert staff_login("wrong password!", totp(info["secret"]))[0] == 401
assert staff_login(strong, totp(info["secret"]))[0] == 200
assert staff_login(strong, totp(info["secret"]))[0] == 401  # the same code again

# Nobody else gets in, and customers are not staff
email, alice = signup()
_, mallory = signup()
NEW = {"model": "B22 9W", "count": 4}
for path, method, body in (("/v1/batches", "POST", NEW), ("/v1/batches", "GET", None), ("/v1/staff", "GET", None),
                           ("/v1/staff", "POST", {"email": "evil@example.com"}), ("/v1/audit", "GET", None),
                           ("/v1/batches/1/ready", "POST", None), ("/v1/bulbs/x/block", "POST", None)):
    for token in (None, "nonsense", alice):
        assert factory(method, path, body, token)[0] in (401, 403), path
assert call("GET", "/v1/devices", token=admin)[0] == 401

# Register a batch. The ZIP has what the production line needs.
for bad in ({"model": "B22", "count": 0}, {"model": "B22", "count": 201}, {"model": "<b>", "count": 1}):
    assert factory("POST", "/v1/batches", bad, admin)[0] == 422
status, archive = factory("POST", "/v1/batches", NEW, admin)
assert status == 201
with zipfile.ZipFile(io.BytesIO(archive)) as z:
    z.extractall(BULBS)
labels = {r["id"]: r for r in csv.DictReader((BULBS / "labels.csv").open())}
A, B, UNTESTED, STOLEN = labels
assert all((BULBS / d / "nvs.bin").stat().st_size == 0x6000 for d in labels)
assert A.encode() in (BULBS / A / "nvs.bin").read_bytes()
page = (BULBS / "labels.html").read_text()
assert page.count("<svg") == 4 and labels[A]["claim_code"] in page
assert labels[A]["link"] == f"http://test.invalid/#claim={A}.{labels[A]['claim_code']}"

# Only tested bulbs become ready, and customers can only add ready ones
assert factory("POST", "/v1/batches/1/ready", token=admin)[1] == {"marked": 0}
for device_id in (A, B, STOLEN):
    visit(device_id)
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A)}, alice)[0] == 404
assert factory("POST", "/v1/batches/1/ready", token=admin)[1] == {"marked": 3}
assert bulb_status(A)["status"] == "ready" and bulb_status(UNTESTED)["status"] == "made"
assert call("POST", "/v1/devices", {"id": UNTESTED, "code": claim_code(UNTESTED)}, alice)[0] == 404

# Accounts
assert login(email.upper(), "correct horse")[0] == 200
assert login(email, "wrong password")[0] == 401
assert login("nobody@example.com", "wrong password")[0] == 401
assert call("GET", "/v1/devices")[0] in (401, 403)
assert call("GET", "/v1/devices", token="nonsense")[0] == 401

# Signing up with a used email looks the same, and does not change that account
first = call("POST", "/v1/signup", {"email": "new-person@example.com", "password": "correct horse"})
again = call("POST", "/v1/signup", {"email": email, "password": "attacker password"})
assert first == again and first[0] == 202
wait_for(lambda: f"Email to {email}: You already have an account" in LOG.read_text(), "already registered email")
assert login(email, "attacker password")[0] == 401

# Login needs a confirmed email. An attacker who signs up first gains nothing.
victim = f"victim-{secrets.token_hex(4)}@example.com"
call("POST", "/v1/signup", {"email": victim, "password": "attacker password"})
old_link = verify_token(victim)
status, body = login(victim, "attacker password")
assert status == 403, body
newer_link = verify_token(victim)
call("POST", "/v1/signup", {"email": victim, "password": "victim password"})
link = verify_token(victim)
for stale in (old_link, newer_link, "made-up"):
    assert call("POST", "/v1/email/verify", {"token": stale})[0] == 400
assert call("POST", "/v1/password/reset", {"token": link, "password": "wrong kind of link"})[0] == 400
assert call("POST", "/v1/email/verify", {"token": link})[0] == 204
assert call("POST", "/v1/email/verify", {"token": link})[0] == 400  # works once
assert login(victim, "attacker password")[0] == 401
assert login(victim, "victim password")[0] == 200

# Password reset: signs out everywhere, works once, does not reveal accounts
_, session = login(victim, "victim password")
known = call("POST", "/v1/password/forgot", {"email": victim})
assert known == call("POST", "/v1/password/forgot", {"email": "unknown@example.com"}) and known[0] == 202
link = mailed("reset", victim, "Reset your password")
assert call("POST", "/v1/password/reset", {"token": link, "password": "short"})[0] == 422
assert call("POST", "/v1/password/reset", {"token": link, "password": "second password"})[0] == 204
assert call("POST", "/v1/password/reset", {"token": link, "password": "third password"})[0] == 400
assert call("GET", "/v1/devices", token=session["token"])[0] == 401
assert login(victim, "victim password")[0] == 401

# Changing the password keeps this session and ends the others
one, two = (login(victim, "second password")[1]["token"] for _ in range(2))
assert call("POST", "/v1/password/change", {"current": "wrong", "password": "third password"}, one)[0] == 403
assert call("POST", "/v1/password/change", {"current": "second password", "password": "third password"}, one)[0] == 204
assert call("GET", "/v1/account", token=one)[1]["email"] == victim
assert call("GET", "/v1/account", token=two)[0] == 401

# Claiming
assert call("POST", "/v1/devices", {"id": A, "code": "WRONG"}, alice)[0] == 404
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A)}, alice)[0] == 201
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A)}, mallory)[0] == 404
wait_for(lambda: not device(alice, A)["online"], "bulb A offline")
assert call("POST", f"/v1/devices/{A}/state", {"on": False}, alice)[0] == 409

# Control
bulb = subprocess.Popen([sys.executable, "virtual_bulb.py", str(BULBS / A), "--port", str(MQTT_PORT)], stdout=subprocess.DEVNULL)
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
    evil.connect("localhost", MQTT_PORT)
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
        anonymous.connect("localhost", MQTT_PORT)
        for _ in range(10):
            anonymous.loop(0.1)
    except (ssl.SSLError, OSError):
        pass
    assert False not in refused
finally:
    bulb.kill()  # no goodbye: the broker must notice by itself
    bulb.wait()
wait_for(lambda: not device(alice, A)["online"], "bulb shown offline")

# Data export has the person's own data and no secrets
exported = call("GET", "/v1/account/export", token=alice)[1]
assert exported["email"] == email and [b["id"] for b in exported["bulbs"]] == [A]
assert "hash" not in json.dumps(exported)

# Release, logout, account deletion
assert call("DELETE", f"/v1/devices/{A}", token=alice)[0] == 204
assert call("POST", "/v1/devices", {"id": A, "code": claim_code(A).lower()}, mallory)[0] == 201
assert call("POST", "/v1/logout", token=alice)[0] == 204
assert call("GET", "/v1/devices", token=alice)[0] == 401
assert call("DELETE", "/v1/account", token=mallory)[0] == 204
assert call("GET", "/v1/devices", token=mallory)[0] == 401

# A blocked bulb leaves its owner, can't be added again and is on the broker's list
assert call("POST", "/v1/devices", {"id": STOLEN, "code": claim_code(STOLEN)}, alice_again := signup()[1])[0] == 201
assert factory("POST", f"/v1/bulbs/{STOLEN}/block", token=admin)[0] == 204
assert call("GET", "/v1/devices", token=alice_again)[1] == []
assert call("POST", "/v1/devices", {"id": STOLEN, "code": claim_code(STOLEN)}, alice_again)[0] == 404
serial = x509.load_pem_x509_certificate((BULBS / STOLEN / "device.pem").read_bytes()).serial_number
blocked = x509.load_pem_x509_crl(Path("certs/broker/crl.pem").read_bytes())
assert [r.serial_number for r in blocked] == [serial]
batch = factory("GET", "/v1/batches", token=admin)[1][0]
assert (batch["total"], batch["tested"], batch["ready"], batch["blocked"]) == (4, 3, 2, 1), batch

# Staff: invite, remove, history
assert factory("POST", "/v1/staff", {"email": "worker@example.com"}, admin)[0] == 202
token = mailed("invite", "worker@example.com", "Join the bulb factory")
secret = factory("POST", "/v1/invite/open", {"token": token})[1]["secret"]
worker = factory("POST", "/v1/invite/accept", {"token": token, "password": strong, "code": totp(secret)})[1]["token"]
people = {p["email"]: p["id"] for p in factory("GET", "/v1/staff", token=worker)[1]}
assert factory("DELETE", "/v1/staff/" + people["worker@example.com"], token=worker)[0] == 409
assert factory("DELETE", "/v1/staff/" + people["worker@example.com"], token=admin)[0] == 204
assert factory("GET", "/v1/batches", token=worker)[0] == 401
actions = [a["action"] for a in factory("GET", "/v1/audit", token=admin)[1]]
assert actions == ["removed", "joined", "invited", "blocked", "marked ready", "registered", "signed in", "joined", "invited"], actions
codes = [staff_login("guess guess", "123456", ip="192.0.2.9")[0] for _ in range(11)]
assert codes[0] == 401 and codes[-1] == 429, codes

# Password guessing is slowed down for the guesser, not for everyone
codes = [login(email, "guess guess", ip="192.0.2.1")[0] for _ in range(11)]
assert codes[0] == 401 and codes[-1] == 429, codes
assert login(email, "correct horse", ip="192.0.2.2")[0] == 200

# Over HTTPS, a visitor can't dodge that by faking their address
codes = [login(victim, "guess guess", base=HTTPS, ip=f"192.0.2.{i}")[0] for i in range(11)]
assert codes[0] == 401 and codes[-1] == 429, codes
assert call("GET", "/", base=HTTPS)[1].startswith(b"<!DOCTYPE html>")

# Unknown paths, and logs without personal data
assert call("GET", "/v1/nope")[0] == 404 and call("GET", "/../manage.py")[0] == 404 and factory("GET", "/ca.py")[0] == 404
requests = [line for line in LOG.read_text().splitlines() if '"ms":' in line]
assert len(requests) > 50 and not any("@" in line or "192.0.2" in line for line in requests)
print("All tests passed")
