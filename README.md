# ESP32 smart bulb

A 230V colour smart bulb with its own cloud, designed to launch in India and
then expand to other countries. This is work in progress, not a finished or
certified product: see [what is done, and what is not](#what-is-done-and-what-is-not).

> **Danger: 230V can kill.** This project has no mains circuit to build at home.
> The power electronics must be designed, built and tested by a qualified
> manufacturer, using the [hardware specification](docs/HARDWARE.md). Never open
> a mains bulb, and never connect USB or a programmer to a bulb on mains power.
> Many bulb drivers are not isolated, so every part inside can be live.

```mermaid
flowchart LR
    phone["Phone browser"] -->|HTTPS| proxy
    subgraph cloud["Cloud, one per region"]
        proxy["Caddy HTTPS proxy"] --> api["FastAPI API and web app"]
        api <--> db[("PostgreSQL")]
        api <-->|"MQTT over TLS"| broker["Mosquitto broker"]
    end
    broker <-->|"MQTT over TLS, one certificate per bulb"| bulb["Bulb: ESP32-C3"]
    factory["Factory tool"] -.->|"identity and claim code"| bulb
    factory -.->|"bulb list"| db
```

| Folder | What it is |
|---|---|
| [`firmware/`](firmware) | ESP32-C3 firmware in C (ESP-IDF) |
| [`cloud/`](cloud) | Broker, FastAPI API, database and web app, run with Docker Compose |
| [`factory/`](factory) | Creates each bulb's identity, plus a virtual bulb for testing |

| Guide | Read it to |
|---|---|
| [Cloud](docs/CLOUD.md) | Run, deploy and operate the cloud |
| [Firmware](docs/FIRMWARE.md) | Build, flash, secure and update the bulb |
| [Hardware](docs/HARDWARE.md) | Brief a manufacturer |
| [Launch](docs/LAUNCH.md) | Plan certification and the move from India to other markets |

## Try it without hardware

Needs Linux with Docker.

```sh
git clone https://github.com/JK-0/esp32-smart-bulb.git
cd esp32-smart-bulb/cloud
./setup.sh
docker compose up -d
./tool.sh ../factory/factory.py make --host localhost
docker compose exec -T api python manage.py import < ../factory/out/devices.csv
```

`make` prints the new bulb's ID. Use it to switch on a virtual bulb, and to see its claim code:

```sh
cat ../factory/out/b-YOUR-ID/label.txt
./tool.sh ../factory/virtual_bulb.py b-YOUR-ID
```

Open <http://localhost:8081/> and create an account. On your own machine the
confirmation email goes to the log, so open the link shown by:

```sh
docker compose logs api | grep verify=
```

Then sign in, and add the bulb with its ID and claim code.

<img src="docs/web-app.png" alt="Web app with one bulb: power button, brightness, white temperature and colour" width="320">

## What is done, and what is not

| Area | Status |
|---|---|
| Cloud: accounts, email confirmation, password reset, control, HTTPS | Works; tested end to end with virtual bulbs. Not yet run on a public server |
| Firmware | Compiles; light logic tested on a PC. **Not yet run on a real chip** |
| Mains hardware | Specification only. No design, prototype or safety test |
| Certification | Not started |
| Alexa, Google Home, Apple Home, Matter | Not built |
| Phone app | Web app only. Wi-Fi setup uses Espressif's app for now |

## License

[MIT](LICENSE)
