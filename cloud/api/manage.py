"""Operator commands. Run inside the API container:

docker compose exec -T api python manage.py import < ../factory/out/devices.csv
docker compose exec api python manage.py ota 1.1.0 https://example.com/bulb.bin --percent 5
"""
import argparse
import csv
import hashlib
import json
import re
import sys

from app import db, mqtt


def import_devices():
    rows = [(r["id"], bytes.fromhex(r["claim_hash"])) for r in csv.DictReader(sys.stdin)]
    with db.pool.connection() as c:
        before = c.execute("SELECT count(*) AS n FROM devices").fetchone()["n"]
        c.cursor().executemany("INSERT INTO devices (id, claim_hash) VALUES (%s, %s) ON CONFLICT DO NOTHING", rows)
        after = c.execute("SELECT count(*) AS n FROM devices").fetchone()["n"]
    print(f"{after - before} added, {len(rows) - (after - before)} already known")


def in_rollout(device, version, percent):
    """A stable choice, so raising the percentage only adds bulbs."""
    return int(hashlib.sha256(f"{version}:{device}".encode()).hexdigest(), 16) % 100 < percent


def ota(version, url, percent, device):
    with db.pool.connection() as c:
        ids = [r["id"] for r in c.execute("SELECT id FROM devices").fetchall()]
    chosen = [i for i in ids if (i == device if device else in_rollout(i, version, percent))]
    client = mqtt.make_client()
    mqtt.connect(client)
    client.loop_start()
    sent = [client.publish(f"bulbs/{i}/ota", json.dumps({"version": version, "url": url}), qos=1, retain=True)
            for i in chosen]
    for message in sent:
        message.wait_for_publish(30)
    done = sum(m.is_published() for m in sent)
    client.disconnect()
    client.loop_stop()
    print(f"Offered {version} to {done} of {len(ids)} bulbs")
    return done == len(chosen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("import", help="register bulbs made by factory.py")
    p = commands.add_parser("ota", help="offer a firmware update")
    p.add_argument("version")
    p.add_argument("url")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--percent", type=int, choices=range(1, 101), metavar="1-100")
    target.add_argument("--device")
    args = parser.parse_args()
    if args.command == "ota" and not (
            args.url.startswith("https://") and re.fullmatch(r"\d+\.\d+\.\d+", args.version)):
        parser.error("the URL must use https and the version must look like 1.2.3")
    db.start()
    try:
        if args.command == "import":
            import_devices()
        elif not ota(args.version, args.url, args.percent, args.device):
            sys.exit("Some offers were not sent. Run the command again.")
    finally:
        db.pool.close()
