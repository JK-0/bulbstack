# ESP32 smart bulb

A 230V colour smart bulb with its own cloud, designed to launch in India and
then expand to other countries. This is work in progress, not a finished or
certified product: see [what is done, and what is not](#what-is-done-and-what-is-not).

> **Danger: 230V can kill.** This project has no mains circuit to build at home.
> The power electronics must be designed, built and tested by a qualified
> manufacturer, using the [hardware specification](hardware/README.md). Never open
> a mains bulb, and never connect USB or a programmer to a bulb on mains power.
> Many bulb drivers are not isolated, so every part inside can be live.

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
| [`hardware/`](hardware) | Specification for the manufacturer, the control board PCB, and a small LED board for development |

| Guide | Read it to |
|---|---|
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
   git clone https://github.com/JK-0/esp32-smart-bulb.git
   cd esp32-smart-bulb/local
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

## License

[MIT](LICENSE)
