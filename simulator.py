"""Run the light on a PC, without an ESP32: python3 simulator.py"""
import asyncio
import sys
import time
from pathlib import Path

DEVICE = Path(__file__).resolve().parent / "device"
sys.path.insert(0, str(DEVICE))

from light import Light  # noqa: E402
from server import Server  # noqa: E402

PORT = 8080


async def main():
    light = Light(count=8, max_ma=400)
    server = Server(light, str(DEVICE / "index.html"), lambda: None)
    await asyncio.start_server(server.handle, "127.0.0.1", PORT)
    print("Open http://localhost:%d/ (Ctrl+C to stop)" % PORT)
    while True:
        frame = light.frame(int(time.monotonic() * 1000))
        blocks = "".join("\x1b[48;2;%d;%d;%dm    " % c for c in frame)
        print("\r" + blocks + "\x1b[0m", end="", flush=True)
        await asyncio.sleep(0.05)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print()
