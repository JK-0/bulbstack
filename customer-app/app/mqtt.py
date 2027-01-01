"""Connection to the broker. Bulbs report their state; the customer app sends commands."""
import json
import logging
import tempfile
import uuid
from pathlib import Path

import paho.mqtt.client as paho
from psycopg.types.json import Jsonb

from common.db import pool

from .settings import settings

log = logging.getLogger("uvicorn.error")


def make_client():
    client = paho.Client(paho.CallbackAPIVersion.VERSION2, client_id="api-" + uuid.uuid4().hex)
    if settings.mqtt_key:
        # The TLS library only reads files, so put them where only this process can look.
        with tempfile.TemporaryDirectory() as folder:
            cert, key = Path(folder, "cert"), Path(folder, "key")
            cert.write_text(settings.mqtt_cert)
            key.write_text(settings.mqtt_key)
            client.tls_set(certfile=str(cert), keyfile=str(key))
    else:
        certs = settings.cert_dir
        client.tls_set(certs + "/ca.pem", certs + "/api.pem", certs + "/api.key")
    return client


def connect(client):
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=30)


def _on_connect(client, userdata, flags, reason, properties):
    log.info("MQTT connected: %s", reason)
    client.subscribe([("bulbs/+/state", 1), ("bulbs/+/online", 1)])


def _on_message(client, userdata, message):
    # The broker guarantees the ID in the topic is the sender's own.
    _, device, kind = message.topic.split("/")
    try:
        with pool.connection() as db:
            if kind == "online":
                db.execute("UPDATE devices SET online = %s, first_seen_at = coalesce(first_seen_at, now()) "
                           "WHERE id = %s AND status <> 'blocked'",
                           (message.payload == b"1", device))
            else:
                state = json.loads(message.payload)
                if isinstance(state, dict):
                    db.execute("UPDATE devices SET state = %s WHERE id = %s AND status <> 'blocked'",
                               (Jsonb(state), device))
    except ValueError:
        log.warning("Ignored a bad message from %s", device)
    except Exception:
        log.exception("Could not store a message from %s", device)


client = None


def start():
    global client
    client = make_client()
    client.on_connect = _on_connect
    client.on_message = _on_message
    client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=30)
    client.loop_start()


def stop():
    client.disconnect()
    client.loop_stop()


def send_command(device, changes):
    """Returns False if the broker did not accept the command."""
    if not client.is_connected():
        return False
    info = client.publish("bulbs/%s/cmd" % device, json.dumps(changes), qos=1)
    try:
        info.wait_for_publish(3)
    except (RuntimeError, ValueError):
        return False
    return info.is_published()
