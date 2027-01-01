"""ESP32 entry point. MicroPython runs this file at power-up."""
import asyncio
import json
import os
import time

import network
from machine import Pin
from neopixel import NeoPixel

import config
from light import Light
from server import Server

STATE_FILE = "state.json"
SAVE_DELAY_MS = 3000  # wait for changes to settle, to reduce flash wear

pixels = NeoPixel(Pin(config.LED_PIN, Pin.OUT), config.LED_COUNT)
light = Light(config.LED_COUNT, config.MAX_MILLIAMPS)
changed_at = None


def show(frame):
    for i, color in enumerate(frame):
        pixels[i] = color
    pixels.write()


def load_state():
    try:
        with open(STATE_FILE) as f:
            light.update(json.load(f))
    except (OSError, ValueError):
        pass  # first start, or unreadable file: keep the defaults


def save_state():
    with open(STATE_FILE + ".tmp", "w") as f:
        json.dump(light.state, f)
    os.rename(STATE_FILE + ".tmp", STATE_FILE)


def mark_changed():
    global changed_at
    changed_at = time.ticks_ms()


async def render():
    global changed_at
    last = None
    while True:
        now = time.ticks_ms()
        frame = light.frame(now)
        if frame != last:
            show(frame)
            last = frame
        if changed_at is not None and time.ticks_diff(now, changed_at) > SAVE_DELAY_MS:
            changed_at = None
            try:
                save_state()
            except OSError as e:
                print("Could not save state:", e)
        await asyncio.sleep_ms(30)


async def connect_wifi():
    network.hostname(config.HOSTNAME)
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    print("Connecting to Wi-Fi...")
    wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)
    waited = 0
    while not wlan.isconnected():
        await asyncio.sleep(1)
        waited += 1
        if waited % 15 == 0:
            print("Still not connected. Check config.py and use 2.4 GHz Wi-Fi.")
    print("Ready: http://%s/" % wlan.ifconfig()[0])


async def main():
    load_state()
    task = asyncio.create_task(render())  # the light works even without Wi-Fi
    await connect_wifi()
    server = Server(light, "index.html", mark_changed)
    await asyncio.start_server(server.handle, "0.0.0.0", 80)
    await task


asyncio.run(main())
