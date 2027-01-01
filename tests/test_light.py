"""Runs on desktop Python and MicroPython, from the repository root:
python3 tests/test_light.py
"""
import asyncio
import json
import sys

sys.path.insert(0, "device")

from light import Light  # noqa: E402
from server import Server  # noqa: E402

PORT = 18080


def test_rejects_bad_values():
    light = Light(8, 400)
    before = dict(light.state)
    for bad in (
        [], {"on": 1}, {"brightness": 101}, {"brightness": True},
        {"color": [1, 2]}, {"color": [0, 0, 256]}, {"effect": "x"}, {"nope": 1},
        {"brightness": 10, "effect": "x"},
    ):
        try:
            light.update(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted %r" % (bad,))
    assert light.state == before


def test_frames():
    light = Light(8, 10000)
    light.update({"color": [255, 0, 100], "brightness": 100})
    assert light.frame(0) == [(255, 0, 100)] * 8
    light.update({"on": False})
    assert light.frame(0) == [(0, 0, 0)] * 8


def test_current_limit():
    light = Light(8, 400)
    light.update({"color": [255, 255, 255], "brightness": 100})
    for effect in ("solid", "breathe", "rainbow"):
        light.update({"effect": effect})
        for ms in range(0, 6000, 50):
            frame = light.frame(ms)
            assert all(0 <= c <= 255 for p in frame for c in p)
            assert sum(sum(p) for p in frame) * 20 / 255 <= 400


async def call(method, path, body=b"", ctype="application/json"):
    reader, writer = await asyncio.open_connection("127.0.0.1", PORT)
    head = "%s %s HTTP/1.1\r\nContent-Type: %s\r\nContent-Length: %d\r\n\r\n"
    writer.write((head % (method, path, ctype, len(body))).encode() + body)
    await writer.drain()
    data = b""
    while True:
        chunk = await reader.read(1024)
        if not chunk:
            break
        data += chunk
    writer.close()
    await writer.wait_closed()
    header, content = data.split(b"\r\n\r\n", 1)
    return int(header.split()[1]), content


async def test_http():
    light = Light(8, 400)
    changes = []
    server = Server(light, "device/index.html", lambda: changes.append(1))
    await asyncio.start_server(server.handle, "127.0.0.1", PORT)
    await asyncio.sleep(0.1)

    status, page = await call("GET", "/")
    with open("device/index.html", "rb") as f:
        assert status == 200 and page == f.read()
    status, body = await call("POST", "/api/state", b'{"brightness": 20}')
    assert status == 200 and json.loads(body)["brightness"] == 20
    status, body = await call("GET", "/api/state")
    assert status == 200 and json.loads(body)["brightness"] == 20
    assert (await call("POST", "/api/state", b"{oops"))[0] == 400
    assert (await call("POST", "/api/state", b'{"brightness": 999}'))[0] == 400
    assert (await call("POST", "/api/state", b"{}", "text/plain"))[0] == 415
    assert (await call("POST", "/api/state", b" " * 600))[0] == 413
    assert (await call("GET", "/config.py"))[0] == 404
    assert len(changes) == 1


test_rejects_bad_values()
test_frames()
test_current_limit()
asyncio.run(test_http())
print("All tests passed")
