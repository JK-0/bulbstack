# Design

## Structure

```mermaid
flowchart TB
    browser["index.html in the browser"] <-->|HTTP| server
    subgraph board["ESP32"]
        main["main.py: startup, Wi-Fi, render loop"]
        server["server.py: HTTP server"]
        light["light.py: state and colours"]
        flash[("state.json")]
        main -->|starts| server
        server -->|"updates"| light
        main -->|"asks for the next frame"| light
        main <-->|"saves and loads"| flash
    end
    main -->|"GPIO 13"| leds["LED strip"]
```

| File | Job |
|---|---|
| [`device/main.py`](../device/main.py) | Runs at power-up. The only file that touches hardware |
| [`device/light.py`](../device/light.py) | Checks settings, calculates each LED's colour, limits current |
| [`device/server.py`](../device/server.py) | Serves the page and the API |
| [`device/index.html`](../device/index.html) | Control page |
| [`device/config.example.py`](../device/config.example.py) | Settings template |
| [`simulator.py`](../simulator.py) | Runs the same light and server code on a PC |
| [`tests/test_light.py`](../tests/test_light.py) | Tests for colours, current limit and API |

## Startup

```mermaid
flowchart TB
    power["Power on"] --> load["Load state.json, or use defaults"]
    load --> render["Start the render loop: LEDs turn on"]
    render --> wifi["Connect to Wi-Fi"]
    wifi --> ok{"Connected?"}
    ok -->|"not yet"| wait["Wait 1 second"] --> ok
    ok -->|yes| serve["Start the HTTP server"]
```

The LEDs start before Wi-Fi, so the light still works when the network is down.

## Changing a setting

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as server.py
    participant L as light.py
    participant M as main.py
    B->>S: POST /api/state
    S->>L: Check and apply the change
    S->>M: State changed
    S-->>B: Full new state
    loop About every 30 ms
        M->>L: Ask for the next frame
        M->>M: Write to the LEDs if the frame changed
    end
    M->>M: Save to flash 3 seconds after the last change
```

## HTTP API

| Method | Path | Result |
|---|---|---|
| GET | `/` | Control page |
| GET | `/api/state` | Current settings |
| POST | `/api/state` | Changes the settings you send, returns all of them |

| Setting | Type | Values |
|---|---|---|
| `on` | boolean | `true`, `false` |
| `color` | list | `[red, green, blue]`, each 0 to 255 |
| `brightness` | integer | 0 to 100 |
| `effect` | string | `solid`, `breathe`, `rainbow` |

Use your light's address, or `localhost:8080` for the simulator:

```sh
curl http://192.168.1.50/api/state
curl -H 'Content-Type: application/json' \
  -d '{"color": [255, 0, 80], "effect": "breathe"}' \
  http://192.168.1.50/api/state
```

Errors return `{"error": "..."}` with one of these codes:

| Code | Meaning |
|---|---|
| 400 | Invalid JSON or setting. Nothing is changed |
| 404 | Unknown path |
| 413 | Body larger than 512 bytes |
| 415 | `Content-Type` is not `application/json` |

## Design choices

- **Hardware kept in one file.** The rest also runs on a PC, which makes the
  simulator and tests possible.
- **Delayed saving.** Dragging a slider sends many changes. Waiting 3 seconds
  reduces flash wear, but a change made just before a power cut can be lost.
- **Current limit.** Assumes 20 mA per colour channel and dims the whole strip
  evenly, so colours stay the same.
- **JSON only.** Requiring the JSON content type stops other websites from
  controlling the light through your browser.

## Limits

- No login or HTTPS: use it only on a network you trust.
- The page reads the state when it loads, so a change made on another phone
  shows after a reload.

## Tests

```sh
python3 tests/test_light.py
```

Run it from the repository root. It also runs on the MicroPython Unix port.
