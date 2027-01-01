# BulbStack manual

The whole project in one place: what it is, how the parts fit together, how to set it
up, and what happens at every step from an empty board to a bulb in someone's home.
Each part also has its own detailed guide, linked where you need it.

> **Danger: 230V can kill.** Never open a mains bulb, and never connect a computer to one.
> Everything you do yourself in this manual runs on USB or 3.3V. This is a prototype:
> [what works, and what has never been tried](../README.md#what-is-done-and-what-is-not).

**Understand**

1. [What this project is](#1-what-this-project-is)
2. [How the system fits together](#2-how-the-system-fits-together)
3. [Inside the bulb](#3-inside-the-bulb)

**Set up**

4. [Choose your path](#4-choose-your-path)
5. [Path A: on your computer, no hardware](#5-path-a-on-your-computer-no-hardware)
6. [Path B: one real board](#6-path-b-one-real-board)
7. [Path C: a public cloud](#7-path-c-a-public-cloud)
8. [Path D: make bulbs](#8-path-d-make-bulbs)

**Use**

9. [Workflows](#9-workflows)
10. [Run it day to day](#10-run-it-day-to-day)
11. [When something is wrong](#11-when-something-is-wrong)

**Reference**

12. [Security](#12-security)
13. [Data and messages](#13-data-and-messages)
14. [Settings](#14-settings)
15. [Commands](#15-commands)
16. [From prototype to shop](#16-from-prototype-to-shop)
17. [Words used here](#17-words-used-here)

## 1. What this project is

BulbStack is a starter kit for launching your own smart light brand. It is a colour smart bulb with everything around it: the program in the bulb, its control
board, the web app its owner uses, the web app the factory uses, and the cloud behind them.
You run the cloud yourself, so no other company holds the customers' data.

| Person | What they do | With |
|---|---|---|
| Customer | Adds a bulb by scanning its label, then controls it | [Customer app](../customer-app/README.md) |
| Factory staff | Register, test, release and block bulbs | [Factory app](../factory-app/README.md) |
| Production worker | Puts firmware and an identity on each board | [Upload tool](../factory-upload/README.md) |
| You, the operator | Run the cloud, and sign and publish updates | [One server](../local/README.md) or [AWS](../aws-cloud/README.md) |
| Bulb manufacturer | Designs the 230V part, builds and tests the bulb | [Hardware specification](../hardware/README.md) |

What the bulb does:

- White light from 2700 to 6500 K, and colours
- Brightness from 1 to 100%, and short fades
- Always lights up at the wall switch, with or without internet
- Remembers its last colour
- Dims itself when it gets hot
- Updates its firmware, and goes back if the new version can't reach the cloud

What it doesn't have yet: a phone app of its own, Alexa, Google Home, Apple Home or Matter.

## 2. How the system fits together

```mermaid
flowchart LR
    buyer["Customer"] -->|HTTPS| customer["Customer app"]
    staff["Factory staff"] -->|HTTPS| factory["Factory app"]
    customer <--> db[("PostgreSQL")]
    factory <--> db
    customer <-->|"MQTT over TLS"| broker["MQTT broker"]
    broker <-->|"MQTT over TLS, one certificate per bulb"| bulb["Bulb: ESP32-C3"]
    factory -->|"ZIP file: identities and labels"| tool["Upload tool"]
    tool -->|"firmware and identity, by cable"| bulb
```

| Part | Made with | Folder |
|---|---|---|
| Customer app | Python, FastAPI, plain HTML and JavaScript | [`customer-app/`](../customer-app) |
| Factory app | The same | [`factory-app/`](../factory-app) |
| Shared code | Database, email, passwords | [`common/`](../common) |
| Database | PostgreSQL 17 on one machine, RDS on AWS | [`common/migrations/`](../common/migrations) |
| Broker | Mosquitto on one machine, AWS IoT Core on AWS | [`local/broker/`](../local/broker) |
| Firmware | C, Espressif ESP-IDF 5.5 | [`firmware/`](../firmware) |
| Upload tool | Python, esptool | [`factory-upload/`](../factory-upload) |
| Boards | KiCad | [`hardware/`](../hardware) |
| Cloud | Terraform | [`aws-cloud/`](../aws-cloud) |

Four decisions shape everything else:

- **The bulb holds the true state.** The database only keeps its last report. A command to an offline
  bulb fails at once; it is never delivered hours later as a surprise.
- **Every bulb has its own certificate.** The broker lets it use only its own topics, so one hacked bulb can't
  touch another.
- **Two separate apps.** The public customer app has no right to create bulbs.
- **The same code everywhere.** Your laptop, one server and AWS differ only in [settings](#14-settings).

### On AWS

[![Architecture on AWS: two apps on ECS Fargate behind a load balancer, RDS, AWS IoT Core, KMS, S3 and CloudFront](../aws-cloud/architecture.svg)](../aws-cloud/README.md#design)

## 3. Inside the bulb

```mermaid
flowchart LR
    mains["230V mains"] --> driver["Driver board: 230V, LED current and 3.3V. By the manufacturer"]
    driver -->|"3.3V"| control["Control board: ESP32-C3. This project"]
    control -->|"5 PWM signals"| driver
    driver --> leds["LEDs: red, green, blue, cool white, warm white"]
```

### Control board

A 24 x 25 mm board for the ESP32-C3-MINI-1 module. It is designed, but not yet built or
reviewed by a hardware engineer. [Files, parts list and first test](../hardware/control-board/README.md).

![Front and back of the control board](../hardware/control-board/control-board.svg)

![Circuit of the control board](../hardware/control-board/circuit.svg)

| Signal | Chip pin | Connector J1 |
|---|---|---|
| 3.3V, GND | | 1, 2 |
| Warm white | GPIO 10 | 3 |
| Red | GPIO 4 | 4 |
| Green | GPIO 5 | 5 |
| Blue | GPIO 6 | 6 |
| Cool white | GPIO 7 | 7 |

These are 3.3V signals at 4 kHz. They control LED drivers; they can't power an LED strip or lamp.

### What the firmware does

```mermaid
flowchart TB
    on["Switched on"] --> light["Restore the last colour and light up"]
    light --> id{"Identity found?"}
    id -->|no| plain["Work as a plain bulb"]
    id -->|yes| wifi{"Wi-Fi known?"}
    wifi -->|no| setup["Wait for Wi-Fi setup over Bluetooth"]
    wifi -->|yes| five{"Fifth quick switch-on?"}
    five -->|yes| forget["Forget the Wi-Fi and restart"] --> on
    five -->|no| connect["Connect to the broker"]
    setup --> connect
    connect --> loop["Obey commands, report state, watch the heat"]
```

| Chip temperature | Light |
|---|---|
| Up to 90 C | Full power |
| 90 to 110 C | Dims in steps, down to 20% |
| 115 C and above | LEDs off |

The limits are placeholders until a real bulb has been measured. The memory map, the
code files and the identity format are in the [firmware guide](../firmware/README.md#how-it-works).

## 4. Choose your path

```mermaid
flowchart TB
    start{"What do you want?"}
    start -->|"See it work"| a["Path A: your computer, virtual bulb"]
    start -->|"Light a real LED"| b["Path B: one USB board"]
    start -->|"Reach it from anywhere"| c["Path C: one server or AWS"]
    start -->|"Make a product"| d["Path D: batches, locked chips, a manufacturer"]
    a --> b --> c --> d
```

| Path | You need | Guide |
|---|---|---|
| A | Linux, Docker, an authenticator app on your phone | This page |
| B | Path A, an ESP32-C3 board, a USB data cable, a phone with Bluetooth | This page and the [firmware guide](../firmware/README.md) |
| C | A domain name, and a server or an AWS account. Costs money | [One server](../local/README.md#run-it-on-one-server), [AWS](../aws-cloud/README.md#deploy) |
| D | Path C, spare boards to practise on, a hardware engineer and a manufacturer | [Hardware](../hardware/README.md), [Launch plan](LAUNCH.md) |

Take them in this order. Each one proves something that the next one depends on.

## 5. Path A: on your computer, no hardware

1. Start everything:

   ```sh
   git clone https://github.com/JK-0/bulbstack.git
   cd bulbstack/local
   ./setup.sh
   docker compose up -d --wait
   ```

   `setup.sh` creates the database password, a certificate authority and the broker's certificate.

2. Invite yourself as the first factory admin:

   ```sh
   docker compose exec factory python manage.py invite you@example.com
   ```

3. Open the link it prints. Scan the code with your authenticator app and choose a password.
4. Under **Register new bulbs**, enter a model and `1`. Your browser downloads `batch-1.zip`.
   Unpack it into `local/batch-1`.
5. Switch on a virtual bulb, using the name of the folder inside:

   ```sh
   ./tool.sh virtual_bulb.py batch-1/b-YOUR-ID
   ```

6. Reload the factory page. The batch shows one tested bulb. Choose **Mark ready**.
7. Be the customer: open <http://localhost:8081/> and create an account. Emails go to
   the log on your computer, so get the link there:

   ```sh
   docker compose logs customer | grep verify=
   ```

8. Sign in, add the bulb with the ID and claim code from `batch-1/labels.html`, and change its colour.

| Address | What it is |
|---|---|
| <http://localhost:8081/> | Customer app. Its API is at `/docs` |
| <http://localhost:8082/> | Factory app. Its API is at `/docs` |
| `localhost:8883` | Broker, for bulbs |

`docker compose down` stops everything and keeps the data.

## 6. Path B: one real board

Buy an **ESP32-C3-DevKitM-1**. It connects with a USB cable and needs no programmer.

![Wiring: five GPIO pins, each through a 220 ohm resistor to one LED, all short legs to GND](../hardware/led-board/wiring.svg)

1. Wire the LEDs as shown, with the USB cable unplugged. They are optional.
   [Wire-by-wire table and a ready-made PCB](../hardware/led-board/README.md).
2. [Install ESP-IDF 5.5.7](../firmware/README.md#3-install-the-tools) on the computer the board plugs into.
3. Upload the firmware:

   ```sh
   cd bulbstack/firmware
   idf.py build
   idf.py flash monitor
   ```

   `No factory identity. Working as a plain bulb.` is right at this point.

4. A board can't reach `localhost`, so give the broker your computer's own address **before** you register the bulb:

   ```sh
   cd ../local
   ./setup.sh 192.168.1.20
   grep -q '^MQTT_BIND=' .env || echo "MQTT_BIND=0.0.0.0" >> .env
   docker compose up -d --wait
   docker compose restart broker customer
   ```

5. Register one new bulb in the factory app, unpack the ZIP file, and upload its identity:

   ```sh
   python -m esptool --chip esp32c3 write_flash 0x16000 batch-2/b-YOUR-ID/nvs.bin
   ```

6. Send the Wi-Fi password with Espressif's **ESP BLE Provisioning** phone app, using the **Wi-Fi setup code** from the label.
7. Mark the bulb ready in the factory app, then add and control it in the customer app.

The [firmware guide](../firmware/README.md) explains every step, for Windows and macOS too.

## 7. Path C: a public cloud

| | One server | AWS |
|---|---|---|
| Good for | A trial | Selling in numbers |
| You maintain | The server, backups, certificates | Settings; AWS runs the servers |
| Key that signs bulbs | A file on the server | Can be used, but never copied |
| If a data centre fails | Everything stops | The customer app keeps running |
| Guide | [One server](../local/README.md#run-it-on-one-server) | [AWS](../aws-cloud/README.md#deploy) |

Both need three names in your domain:

| Name | Example | Can it change later? |
|---|---|---|
| Customer app | `app.in.example.com` | Yes, but old labels point to it |
| Factory app | `factory.in.example.com` | Yes |
| Broker | `mqtt.in.example.com` | **No.** It is written into every bulb for life |

On AWS, in short:

```mermaid
flowchart LR
    prepare["Domain in Route 53, bucket for Terraform"] --> configure["Edit india.tfvars"]
    configure --> deploy["deploy.sh india"]
    deploy --> invite["manage.sh invite"]
    invite --> check["Check with a virtual bulb"]
    check --> ready["Ready for real bulbs"]
```

AWS charges from the first deployment, even without customers. The AWS setup has not yet run in a real account, so do the
[check with a virtual bulb](../aws-cloud/README.md#5-check-it) before you make any real ones.

**More countries:** deploy one copy per region. Personal data stays there, and a failure affects one region only.
See [Going global](../aws-cloud/README.md#going-global).

## 8. Path D: make bulbs

```mermaid
flowchart TB
    key["1. Create the signing key, once"] --> build["2. Build and sign the firmware"]
    build --> batch["3. Register a batch in the factory app"]
    batch --> upload["4. Upload to each bare board, and lock the chip"]
    upload --> assemble["5. Assemble the bulb and attach its label"]
    assemble --> safety["6. Safety and light tests"]
    safety --> wifi["7. Connect to the test Wi-Fi: shown as tested"]
    wifi --> forget["8. Switch off and on five times to forget the Wi-Fi"]
    forget --> ready["9. Mark ready, pack and ship"]
```

**1 and 2. Sign the firmware**, in the ESP-IDF terminal:

```sh
cd bulbstack/firmware
python release.py new-key /safe/place/signing-key.pem    # once, ever
python release.py build /safe/place/signing-key.pem      # for every version
```

> Make two offline backups of this key. Without it you can never update the bulbs you sold.

**3. Register a batch** of up to 200 bulbs. The ZIP file holds private keys: keep it on one computer, and delete it afterwards.

**4. Upload and lock**, before the board goes anywhere near mains:

```sh
cd ../factory-upload
python upload.py batch-1.zip secure-firmware.bin --secure
```

> Locking is **permanent**, and has only been rehearsed in a chip emulator. Practise on 3 to 5 spare boards.

A bare control board has no USB socket. Use a USB programmer such as ESP-Prog, set to 3.3V:

```mermaid
flowchart LR
    pc["Computer"] -->|USB| prog["USB programmer, 3.3V"]
    prog -->|"6 wires or spring pins"| board["Control board, not connected to mains"]
```

| ESP-Prog | Pad on the board |
|---|---|
| EN | RST |
| IO0 | BOOT |
| TXD | TX |
| RXD | RX |
| GND | GND |
| VDD | 3V3, only without another 3.3V supply |

An ordinary USB-serial adapter names its pins the other way round: its TX goes to RX, and its RX to TX.
Compare the names on your programmer before you power the board; this wiring has not been tried yet.

**5 to 9.** The [factory app guide](../factory-app/README.md#make-a-batch-of-bulbs) and the
[hardware tests](../hardware/README.md#tests-before-mass-production) have the details. "Tested" in the app proves only
the connection. **It is not a safety test.**

## 9. Workflows

### The life of a bulb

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

Staff can block a bulb at any stage. Blocking is final.

### Register a batch

```mermaid
sequenceDiagram
    participant S as Staff
    participant F as Factory app
    participant K as Certificate authority
    participant D as Database
    S->>F: Model and number
    loop For each bulb
        F->>F: Create ID, private key and codes
        F->>K: Sign its certificate
    end
    F->>D: Save IDs, certificates and hash of each claim code
    F-->>S: ZIP file, once
```

The private keys exist only in that ZIP file.

### Upload and lock a board

```mermaid
sequenceDiagram
    participant W as Worker
    participant T as Upload tool
    participant B as Board
    W->>T: Plug in a board
    T->>B: Which chip are you, and are you locked?
    T->>T: Take an unused identity, write it down, encrypt it
    T->>B: Signed firmware and encrypted identity
    B->>B: Check the signature, make a secret key
    B->>B: Encrypt the memory, lock the chip, restart
    B-->>T: I am b-0123456789ab
    T->>B: Are all protections on?
    B-->>T: Yes
    T-->>W: OK, print this label
```

Without `--secure`, the tool uploads ordinary firmware and skips the encrypting and locking.

### Set up Wi-Fi

```mermaid
sequenceDiagram
    participant C as Customer's phone
    participant B as Bulb
    participant R as Wi-Fi router
    participant M as Broker
    B->>B: No Wi-Fi known: start Bluetooth
    C->>B: Connect, and prove the setup code from the label
    C->>B: Wi-Fi name and password, encrypted
    B->>R: Join
    B->>M: Connect with its own certificate
```

To start again, switch the bulb off and on five times quickly, leaving it on for about a second each time.

### Add a bulb

```mermaid
sequenceDiagram
    participant U as Customer
    participant A as Customer app
    participant D as Database
    U->>A: Scan the QR code, or type the ID and claim code
    A->>D: Ready, without an owner, and the right code?
    D-->>A: Yes: save the owner
    A-->>U: Bulb added
```

Every other case gets the same answer, so nobody can find out which IDs exist.

### Control a bulb

```mermaid
sequenceDiagram
    participant U as Web page
    participant A as Customer app
    participant M as Broker
    participant B as Bulb
    U->>A: New colour
    A->>A: Is it yours, and is it online?
    A->>M: Publish to bulbs/ID/cmd
    M->>B: Deliver
    B->>M: Publish its new state
    M->>A: Deliver, and save
    U->>A: Ask for the state, every 2 seconds
```

### Update the firmware

```mermaid
flowchart TB
    sign["Build and sign version 1.1.0"] --> one["Offer it to one test bulb"]
    one --> few["Offer it to 5%"] --> all["Offer it to everyone"]
    all --> newer{"Newer than mine?"}
    newer -->|no| ignore["Ignore"]
    newer -->|yes| get["Download over HTTPS, check, restart"]
    get --> cloud{"Reaches the cloud?"}
    cloud -->|yes| keep["Keep it"]
    cloud -->|no| back["Go back to the old version at the next restart"]
```

Commands: [Release an update](../firmware/README.md#release-an-update).

### Block a stolen or hacked bulb

Find it by its ID in the factory app and choose **Block**. Its owner loses it, and it can never be used again.
On AWS the broker shuts it out by itself. On one machine, also run `docker compose restart broker`.

## 10. Run it day to day

| When | One server | AWS |
|---|---|---|
| Always | Watch `/healthz` of both apps from outside | The same. Alarms also arrive by email |
| Daily | [Back up the database](../local/README.md#run-it-on-one-server) | Automatic |
| Monthly | Update dependencies, run the tests, deploy | The same |
| Twice a year | Practise restoring a backup | The same |
| Before two years pass | Renew the broker certificate with `setup.sh` | Automatic |
| Someone leaves the factory | Remove them in the factory app | The same |

To update the apps: on one server, back up, run `git pull`, then `docker compose up -d --build`. On AWS, run `./deploy.sh india`.

**Never lose these:**

| Item | If it is lost | If it is stolen |
|---|---|---|
| Firmware signing key | Sold bulbs can never be updated | Others can make firmware your bulbs accept |
| Certificate authority key (`local/certs/ca/`) | You can't make more bulbs for that server | Others can make bulbs your cloud trusts |
| Database | Accounts, ownership and the list of bulbs are gone | Customers' emails and the history are exposed |
| Batch ZIP file | Register a new batch | Others can pose as those bulbs: block them |

## 11. When something is wrong

| What you see | Likely cause |
|---|---|
| `setup.sh` or Docker reports overlapping networks | Set `SUBNET` in `local/.env` to a free range |
| No confirmation email | On your own computer it is in `docker compose logs customer` |
| Adding a bulb says wrong ID or code | It isn't marked ready, already has an owner, or the code is mistyped |
| The bulb shows as offline | No Wi-Fi, wrong broker address, or it was blocked |
| Board says `No factory identity` | Its identity wasn't uploaded, or was erased since |
| The phone finds no bulb | Prefix still `PROV_`, Bluetooth off, or the bulb already has a Wi-Fi |
| Connects and drops again and again | Two boards have the same identity |
| The factory page shows 403 on AWS | Your address is not in `factory_allowed_cidrs` |
| Upload fails | Cable, port in use, or the board isn't in upload mode |

Longer lists: [firmware](../firmware/README.md#when-something-is-wrong) ·
[upload tool](../factory-upload/README.md#when-a-board-fails) ·
[AWS](../aws-cloud/README.md#when-something-is-wrong). Still stuck? [Open an issue](https://github.com/JK-0/bulbstack/issues).

## 12. Security

| Threat | Protection |
|---|---|
| A hacked bulb attacks others | One certificate per bulb; the broker allows only its own topics |
| A stranger adds your bulb | Random claim code on the label, stored only as a hash; limited attempts |
| A neighbour sets up your bulb | Wi-Fi setup code on the label |
| Someone listens on the network | TLS on every public connection |
| Stolen customer database | Argon2 password hashes; sessions and claim codes stored as hashes |
| A break-in at the customer app | It can't sign or register bulbs |
| A stolen factory password | An authenticator code is needed too; on AWS, also the right network |
| Someone opens a bulb to copy it | With `--secure`: encrypted memory, signed firmware, no reading through the pads |
| A faulty update | Signed, offered in steps, and undone if the cloud can't be reached |

What remains: a well-equipped lab may still open a single bulb, and [AWS limits](../aws-cloud/README.md#limits) are
listed in that guide. No outside expert has tested this project. Found a problem? [Report it privately](../SECURITY.md).

## 13. Data and messages

```mermaid
erDiagram
    users ||--o{ sessions : "signs in"
    users |o--o{ devices : owns
    batches ||--o{ devices : contains
    staff ||--o{ staff_sessions : "signs in"
    users {
        uuid id PK
        text email
        text password_hash
    }
    devices {
        text id PK
        text status "made, ready or blocked"
        bytea claim_hash
        uuid owner FK
        jsonb state "last report"
    }
    batches {
        bigint id PK
        text model
    }
    staff {
        uuid id PK
        text email
        text totp_secret
    }
```

Full tables: [customer app](../customer-app/README.md#data), [factory app](../factory-app/README.md#data).

| Topic | Direction | Content |
|---|---|---|
| `bulbs/ID/cmd` | To the bulb | What should change |
| `bulbs/ID/state` | From the bulb | Its full state |
| `bulbs/ID/online` | From the bulb | `1`, or `0` when it drops off |
| `bulbs/ID/ota` | To the bulb | Firmware offer |

```json
{"on": true, "brightness": 40, "mode": "color", "kelvin": 3000, "color": [0, 0, 255], "firmware": "1.0.0"}
```

| Field | Values |
|---|---|
| `on` | `true`, `false` |
| `brightness` | 1 to 100 |
| `mode` | `white` uses `kelvin`; `color` uses `color` |
| `kelvin` | 2700 to 6500 |
| `color` | Red, green and blue, 0 to 255 each |
| `firmware` | Version. Only in reports |

HTTP endpoints: [customer API](../customer-app/README.md#api), [factory API](../factory-app/README.md#api).

## 14. Settings

### One machine: `local/.env`

`setup.sh` creates this file. Add only what you need.

| Setting | Default | Use |
|---|---|---|
| `DB_PASSWORD`, `HOST_UID`, `HOST_GID` | Created by `setup.sh` | Leave them |
| `MQTT_PUBLIC_HOST` | `localhost` | Broker address written into new bulbs. Change it with `./setup.sh ADDRESS` |
| `MQTT_BIND` | `127.0.0.1` | `0.0.0.0` lets other devices reach the broker |
| `MQTT_PORT` | `8883` | Broker port on this machine |
| `CUSTOMER_PORT`, `FACTORY_PORT` | `8081`, `8082` | Ports of the apps, on this machine only |
| `CUSTOMER_URL`, `FACTORY_URL` | `http://localhost:8081`, `:8082` | Public addresses, used in emails and QR codes |
| `CUSTOMER_DOMAIN`, `FACTORY_DOMAIN` | None | Names for HTTPS |
| `COMPOSE_PROFILES` | None | `https` starts the HTTPS proxy |
| `HTTP_PORT`, `HTTPS_PORT` | `80`, `443` | Ports of the HTTPS proxy |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | Port `587` | Email provider. Required with an https address |
| `MAIL_FROM` | `Smart Bulb <no-reply@localhost>` | Sender of emails |
| `SUBNET` | `172.30.57.0/24` | Docker's internal network |

### AWS: `aws-cloud/envs/india.tfvars`

| Setting | Default | Use |
|---|---|---|
| `name`, `region`, `zone` | Required | Prefix, AWS region, your domain |
| `customer_host`, `factory_host`, `mqtt_host` | Required | The three public names |
| `alarm_email` | Required | Who gets alarms |
| `factory_allowed_cidrs` | Anywhere | Networks that may open the factory app. Limit it |
| `customer_min_tasks`, `customer_max_tasks` | `2`, `6` | Copies of the customer app |
| `app_cpu`, `app_memory` | `256`, `512` | Size of each copy |
| `db_class`, `db_multi_az` | `db.t4g.micro`, `true` | Database size, and a standby copy |
| `db_password_version` | `1` | Raise by one to change the password |
| `deletion_protection` | `true` | `false` only to delete a trial |
| `vpc_cidr` | `10.20.0.0/16` | Internal network |

### Firmware

`idf.py menuconfig`, under **Smart bulb**, sets the five LED pins. The version is `PROJECT_VER` in
[`firmware/CMakeLists.txt`](../firmware/CMakeLists.txt). Settings for sold bulbs are in
[`sdkconfig.production`](../firmware/sdkconfig.production).

## 15. Commands

| Run in | Command | Does |
|---|---|---|
| `local/` | `./setup.sh [ADDRESS]` | Prepare, or change the broker's address |
| `local/` | `docker compose up -d --wait` | Start |
| `local/` | `docker compose down` | Stop, and keep the data |
| `local/` | `docker compose down -v` | Stop, and **delete the database** |
| `local/` | `docker compose logs -f customer factory` | Watch the logs |
| `local/` | `docker compose exec factory python manage.py invite EMAIL` | Invite an admin |
| `local/` | `docker compose exec customer python manage.py ota VERSION URL --percent N` | Offer an update. `--device ID` for one bulb |
| `local/` | `./tool.sh virtual_bulb.py FOLDER` | Switch on a virtual bulb |
| `local/` | `./test.sh` | Test both apps in a throwaway copy |
| `firmware/` | `idf.py build flash monitor` | Build, upload and watch |
| `firmware/` | `python release.py new-key FILE` | Create the signing key |
| `firmware/` | `python release.py build FILE` | Build and sign for sale |
| `factory-upload/` | `python upload.py ZIP merged-binary.bin` | Upload for development |
| `factory-upload/` | `python upload.py ZIP secure-firmware.bin --secure` | Upload, and **lock the chip for ever** |
| `aws-cloud/` | `./deploy.sh india` | Create or update the cloud |
| `aws-cloud/` | `./manage.sh invite EMAIL` | Invite an admin |
| `aws-cloud/` | `./manage.sh ota VERSION FILE --percent N` | Upload and offer an update |

## 16. From prototype to shop

```mermaid
flowchart LR
    usb["Prove it on a USB board"] --> pcb["Review and build the control board"]
    pcb --> maker["Manufacturer designs the 230V part"]
    maker --> samples["Samples pass the tests"]
    samples --> cert["Certify the exact model"]
    cert --> pilot["100 to 500 bulbs in real homes"]
    pilot --> sell["Sell, one country at a time"]
```

| Send or read | For |
|---|---|
| [Hardware specification](../hardware/README.md) | Asking manufacturers for a quotation |
| [Control board package](../hardware/control-board/README.md) | Ordering prototypes of the PCB |
| [Launch plan](LAUNCH.md) | Certification in India, then the UK, EU and US |

**Don't sell a bulb before that exact model has its safety and radio approvals.** The module's own approval does not cover the finished bulb.

## 17. Words used here

| Word | Meaning |
|---|---|
| Broker | Server that passes messages between the app and the bulbs |
| Batch | Bulbs registered together; one ZIP file |
| Certificate authority | The key whose signature makes the broker trust a bulb |
| Claim code | Code on the label that adds the bulb to an account |
| Control board | The small 3.3V board with the ESP32-C3 |
| Driver board | The manufacturer's board with the 230V parts |
| Firmware | The program in the bulb |
| Identity | A bulb's ID, private key, certificate and setup code, in `nvs.bin` |
| Jig | Holder with spring pins that touch the board's test pads |
| Locked | Accepts only your signed firmware, and can't be read |
| MQTT | The messaging standard used by the bulbs |
| OTA | "Over the air": a firmware update through the internet |
| PWM | Switching an LED on and off very quickly to dim it |
| Ready | Released by the factory, so a customer can add it |
| Signing key | Proves that firmware comes from you |
| Wi-Fi setup code | Code on the label that protects Wi-Fi setup |
