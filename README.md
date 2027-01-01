# BulbStack

[![Tests](https://github.com/JK-0/bulbstack/actions/workflows/tests.yml/badge.svg)](https://github.com/JK-0/bulbstack/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Status: prototype](https://img.shields.io/badge/status-prototype%2C%20not%20certified-orange)](#what-is-done-and-what-is-not)
[![ESP32-C3](https://img.shields.io/badge/ESP32--C3-ESP--IDF%205.5-e7352c?logo=espressif&logoColor=white)](firmware/README.md)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white)](customer-app/README.md)
[![Terraform](https://img.shields.io/badge/Terraform-AWS-844fba?logo=terraform&logoColor=white)](aws-cloud/README.md)
[![KiCad](https://img.shields.io/badge/KiCad-PCB-314cb0?logo=kicad&logoColor=white)](hardware/control-board/README.md)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-2a9d4b)](CONTRIBUTING.md)
[![Sponsor](https://img.shields.io/badge/%E2%99%A5-Sponsor-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/JK-0)

**An open-source starter kit for launching your own smart light brand.** ESP32-C3 firmware, control board PCB,
customer and factory apps, secure device setup and AWS cloud, planned for India first and then other countries.
It is a prototype, not a certified product.

**[Project manual](docs/MANUAL.md)**: setup, workflows, diagrams and every setting ·
**[Try it without hardware](#try-it-without-hardware)** · **[Status](#what-is-done-and-what-is-not)**

> **Danger: 230V can kill.** This project has no mains circuit to build at home.
> The power electronics must be designed, built and tested by a qualified
> manufacturer, using the [hardware specification](hardware/README.md). Never open
> a mains bulb, and never connect USB or a programmer to a bulb on mains power.
> Many bulb drivers are not isolated, so every part inside can be live.

## What you get

- **Your own cloud.** Runs on one machine with Docker, or on AWS. No other company holds the data.
- **A bulb that always lights up.** The wall switch works without internet, and the last colour comes back.
- **One certificate per bulb.** A hacked bulb can't read or control another.
- **A real production path.** Batches, labels, testing, release and blocking, with a tool that uploads to each board and locks its chip.
- **Safe updates.** Signed, offered to a few bulbs first, and undone if they fail.
- **Files for the manufacturer.** Specification, control board PCB, tests and a launch plan.

## How it works

There are two web apps. **Customers** use one to control their bulbs. The
**manufacturer's staff** use the other to register bulbs, test them and release
them for sale.

```mermaid
flowchart LR
    buyer["Customer"] -->|HTTPS| customer["Customer app"]
    staff["Factory staff"] -->|HTTPS| factory["Factory app"]
    customer <--> db[("PostgreSQL")]
    factory <--> db
    customer <-->|"MQTT over TLS"| broker["MQTT broker"]
    broker <-->|"MQTT over TLS, one certificate per bulb"| bulb["Bulb: ESP32-C3"]
    factory -.->|"identity and label, in a ZIP file"| bulb
```

The same system [on AWS](aws-cloud/README.md#design):

[![Architecture on AWS](aws-cloud/architecture.svg)](aws-cloud/README.md#design)

## The life of a bulb

```mermaid
stateDiagram-v2
    made: Not tested
    tested: Tested
    ready: Ready to sell
    added: With a customer
    [*] --> made: Staff register a batch
    made --> tested: Bulb connects at the factory
    tested --> ready: Staff mark it ready
    ready --> added: Customer scans the label
    added --> ready: Customer removes it
    ready --> Blocked: Stolen or hacked
    added --> Blocked: Stolen or hacked
    Blocked --> [*]
```

A customer can only add a bulb that is ready to sell. Staff can block a bulb at any stage.

## Folders

| Folder | What it is |
|---|---|
| [`customer-app/`](customer-app) | Web app and API for the people who buy the bulbs |
| [`factory-app/`](factory-app) | Web app and API for the manufacturer's staff |
| [`common/`](common) | What both apps share: database, email, security |
| [`local/`](local) | Runs everything on one machine, with a virtual bulb and the tests |
| [`aws-cloud/`](aws-cloud) | Terraform to run both apps on AWS |
| [`factory-upload/`](factory-upload) | Tool that puts the firmware and an identity on each bulb in production |
| [`firmware/`](firmware) | ESP32-C3 firmware in C (ESP-IDF) |
| [`docs/`](docs) | Project manual and launch plan |
| [`hardware/`](hardware) | Specification for the manufacturer, the control board PCB, and a small LED board for development |

| Guide | Read it to |
|---|---|
| [**Project manual**](docs/MANUAL.md) | Get the whole picture: setup, workflows, settings, commands |
| [Customer app](customer-app/README.md) | Understand and change accounts and bulb control |
| [Factory app](factory-app/README.md) | Register, test, release and block bulbs |
| [Factory upload tool](factory-upload/README.md) | Upload to a whole batch of boards, and print their labels |
| [One machine](local/README.md) | Run it on your computer or a single server |
| [AWS](aws-cloud/README.md) | Deploy and operate it on AWS, and add regions |
| [Firmware](firmware/README.md) | Choose a board, upload the code, register the board and connect it |
| [Hardware](hardware/README.md) | Brief a manufacturer: control board, power, tests, quotation |
| [Control board](hardware/control-board/README.md) | Order the bulb's 3.3V ESP32-C3 board, and see what is left before selling |
| [LED board](hardware/led-board/README.md) | Wire LEDs to a development board, or order the PCB |
| [Launch](docs/LAUNCH.md) | Plan certification and the move from India to other markets |

## Try it without hardware

Needs Linux with Docker, and an authenticator app on your phone.

1. Start everything, and invite yourself as the first factory admin:

   ```sh
   git clone https://github.com/JK-0/bulbstack.git
   cd bulbstack/local
   ./setup.sh
   docker compose up -d --wait
   docker compose exec factory python manage.py invite you@example.com
   ```

2. Open the link it prints. Scan the code with your authenticator app and choose a password.
3. Register one bulb. Your browser downloads `batch-1.zip`. Unpack it into
   `local/batch-1`, then switch on a virtual bulb, using the name of the folder inside:

   ```sh
   ./tool.sh virtual_bulb.py batch-1/b-YOUR-ID
   ```

4. On the factory page, choose **Mark ready**.
5. Now be the customer. Open <http://localhost:8081/> and create an account. On
   your own machine the confirmation email goes to the log, so open the link shown by:

   ```sh
   docker compose logs customer | grep verify=
   ```

6. Sign in, and add the bulb with the ID and claim code from `batch-1/labels.html`.

| Factory app | Customer app |
|---|---|
| <img src="docs/factory-app.png" alt="Factory page: register bulbs, batches with their progress, and the bulbs of one batch" width="560"> | <img src="docs/web-app.png" alt="Customer page with one bulb: power button, brightness, white temperature and colour" width="260"> |

## Try it on a real board

An ESP32-C3 board and a USB cable are enough. The
[firmware guide](firmware/README.md) goes from buying the board to controlling it from the app.

## What is done, and what is not

| Area | Status |
|---|---|
| Customer app: accounts, email confirmation, control, HTTPS | Works; tested end to end with virtual bulbs. Not yet run on a public server |
| Factory app: staff sign-in, batches, labels, release, blocking | Works; tested end to end with virtual bulbs. Not yet used on a production line |
| Factory upload tool | Works with emulated boards. **Not yet tried with a real board** |
| Chip locking: signed firmware, encrypted memory and identity | Works on an emulated chip, where it can't be read back. **Not yet tried on a real chip** |
| AWS infrastructure | Passes its tests. **Not yet deployed to a real AWS account** |
| Firmware | Registers, connects by wire and obeys commands in a chip emulator. **Wi-Fi, Bluetooth and LEDs have never run yet** |
| Control board, 3.3V | PCB design ready for prototypes; passes KiCad's checks. **Not yet reviewed or built** |
| Mains hardware | Specification only. No design, prototype or safety test |
| Certification | Not started |
| Alexa, Google Home, Apple Home, Matter | Not built |
| Phone app | Web app only. Wi-Fi setup uses Espressif's app for now |

## Contribute

Results from real boards are the most useful help right now. See [how to contribute](CONTRIBUTING.md), or
[open an issue](https://github.com/JK-0/bulbstack/issues). Please report security problems [privately](SECURITY.md).

## Sponsor

This project is free and open source. The next steps cost money: test boards, PCB prototypes,
a hardware review and certification. If it is useful to you, you can
[sponsor it on GitHub](https://github.com/sponsors/JK-0).

## License

[MIT](LICENSE), for the code, the boards and the documentation. You may use and sell what you make from it,
without any warranty. Espressif's module footprint inside the control board has
[its own licence](hardware/control-board/README.md#what-was-checked).
