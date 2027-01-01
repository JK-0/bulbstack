# Factory app

The web app for the manufacturer's staff. They register new bulbs, follow their
testing, release them for sale, and block stolen ones. It runs in its own
container, with its own address and its own accounts. Customers can't sign in here.

- [Design](#design)
- [Make a batch of bulbs](#make-a-batch-of-bulbs)
- [Staff](#staff)
- [Block a stolen or hacked bulb](#block-a-stolen-or-hacked-bulb)
- [API](#api)
- [Security](#security)
- [Code](#code)

![Factory page](../docs/factory-app.png)

## Design

```mermaid
flowchart LR
    staff["Staff browser"] -->|HTTPS| app["Factory app (FastAPI)"]
    app --> db[("PostgreSQL, shared with the customer app")]
    app -->|"sign this certificate"| ca["Certificate authority key"]
    app -->|"block this bulb"| broker["MQTT broker"]
    app -->|"ZIP file, once"| staff
    staff -->|"flash and label"| bulb["Bulbs"]
```

| Part | On one machine | On AWS |
|---|---|---|
| Certificate authority key | File on the server | AWS KMS. The key can be used, but never read |
| Blocking | List of blocked certificates, read by Mosquitto at restart | AWS IoT Core revokes the certificate |
| Who can open the page | Anyone who can reach the server | Only the networks in `factory_allowed_cidrs` |

Each bulb gets:

| Item | Where it goes |
|---|---|
| ID, such as `b-0123456789ab` | Bulb, label, database |
| Certificate, and its private key | Bulb. The database keeps the certificate, never the key |
| Claim code, to add the bulb to an account | Label. The database keeps only its hash |
| Wi-Fi setup code | Bulb and label |

### Data

```mermaid
erDiagram
    staff ||--o{ staff_sessions : "signs in"
    staff ||--o| staff_invites : "is invited"
    batches ||--o{ devices : contains
    staff {
        uuid id PK
        text email
        text password_hash "empty until accepted"
        text totp_secret "authenticator"
    }
    batches {
        bigint id PK
        text model
        timestamptz created_at
        text created_by
    }
    devices {
        text id PK
        bigint batch_id FK
        text status "made, ready or blocked"
        timestamptz first_seen_at "set by the first connection"
        text certificate
    }
    audit {
        timestamptz at
        text who
        text action
        text detail
    }
```

The customer app uses the same `devices` table. It records `first_seen_at`, and
refuses bulbs that are not `ready`.

## Make a batch of bulbs

For your first single board, follow the [firmware guide](../firmware/README.md)
instead. It explains every step, including what to buy.

```mermaid
sequenceDiagram
    participant S as Staff
    participant F as Factory app
    participant B as Bulbs
    participant C as Customer app
    S->>F: Register 100 bulbs
    F->>F: Create identities, save IDs and hashes
    F-->>S: ZIP file with keys and labels
    S->>B: Flash firmware and identity, attach label
    B->>C: Connect over the test Wi-Fi
    C->>C: Record the first connection
    F-->>S: Shown as tested
    S->>F: Mark ready
    Note over C: Customers can now add these bulbs
```

1. Under **Register new bulbs**, enter the model and how many (up to 200 at a
   time). Your browser downloads `batch-1.zip`:

   | File | Use |
   |---|---|
   | `b-.../nvs.bin` | The bulb's identity, ready to flash |
   | `b-.../device.key`, `device.pem`, `ca.pem` | The same identity as separate files, used by the virtual bulb |
   | `labels.html` | Labels to print, with a QR code |
   | `labels.csv` | The same label data, for a label printer |
   | `README.txt` | These steps, for the production line |

   > **Keep this file secret.** It holds the bulbs' private keys and can't be
   > downloaded again. If you lose it, register a new batch. Delete every copy
   > once the bulbs are flashed.

2. Flash the [firmware](../firmware/README.md), then each bulb's own identity:

   ```sh
   esptool.py --chip esp32c3 write_flash 0x16000 b-0123456789ab/nvs.bin
   ```

3. Stick the matching label on each bulb. A wrong label means that the customer can't add the bulb.
4. Connect each bulb to the factory's test Wi-Fi, with the setup code on its
   label. The page then counts it as tested. This proves that its radio, identity
   and cloud connection work. **Check the light, colours and electrical safety
   separately**; see the [hardware tests](../hardware/README.md#tests-before-mass-production).
5. Switch the bulb off and on five times quickly, so that it forgets the test Wi-Fi.
6. Choose **Mark ready**. Only tested bulbs are released. Repeat it after testing the rest.

The QR code on the label opens the customer app with the ID and claim code filled in.

## Staff

Create the first admin from the command line. It prints a link that works once, for 48 hours:

```sh
docker compose exec factory python manage.py invite boss@example.com   # one machine, in local/
./manage.sh invite boss@example.com                                    # AWS, in aws-cloud/
```

After that, admins invite each other by email, under **Staff** on the page.
Everyone there can do everything, so invite only people you trust with that.

| Situation | What to do |
|---|---|
| Someone leaves | Remove them. They are signed out at once |
| Lost phone or password | Another admin invites the same email again. The old sign-in works until the new link is used, so if the phone was stolen, remove the person first |
| Nobody can sign in | Run the `invite` command again |
| Who did that? | See **History** on the page |

## Block a stolen or hacked bulb

Find it by its ID and choose **Block**. It is taken out of its owner's account
and can never be used again.

- **On AWS**, the broker refuses it from its next connection attempt, and AWS
  ends an open connection within a few minutes.
- **On one machine**, the app ignores the bulb at once, but Mosquitto reads its list
  only when it starts. Run `docker compose restart broker` in `local/` to shut the bulb out.

Bulbs registered before this app existed have no stored certificate. They are
blocked in the apps, but not at the broker.

## API

Interactive documentation: `http://localhost:8082/docs`. Send the token from
login as `Authorization: Bearer TOKEN`.

| Method and path | Purpose |
|---|---|
| `POST /v1/invite/open`, `/v1/invite/accept` | Show an invitation; set a password and authenticator |
| `POST /v1/login`, `/v1/logout` | Start a 12-hour session with email, password and code; end it |
| `GET /v1/batches` | List batches with their progress |
| `POST /v1/batches` | Register bulbs: `{"model": "B22 9W", "count": 100}`. Returns the ZIP file |
| `GET /v1/batches/ID/bulbs` | The bulbs of a batch |
| `POST /v1/batches/ID/ready` | Release the tested bulbs for sale |
| `GET /v1/bulbs/ID` | Find one bulb |
| `POST /v1/bulbs/ID/block` | Block a bulb for good |
| `GET /v1/staff`, `POST /v1/staff`, `DELETE /v1/staff/ID` | List, invite and remove staff |
| `GET /v1/audit` | The latest 200 actions |
| `GET /healthz` | For your uptime monitor |

## Security

Whoever controls this app can create bulbs that your cloud trusts. Therefore:

- Staff accounts are separate from customer accounts, and exist only by invitation.
- Signing in needs a password and a code from an authenticator app. Each code works once.
- Attempts are limited, and every change is recorded in the history.
- Private keys of bulbs are never stored. They exist only in the ZIP file.
- On AWS, limit `factory_allowed_cidrs` to your factory and office.
- The history is kept in the same database, so it does not protect against
  someone who controls the database itself.

## Code

| File | Job |
|---|---|
| `app/routers/bulbs.py` | Batches, release and blocking |
| `app/routers/staff.py` | Invitations, sign-in, history |
| `app/auth.py` | Invitations, authenticator codes, sessions |
| `app/ca.py` | Signs certificates, with a key file or AWS KMS |
| `app/package.py` | Builds the ZIP file and the labels |
| `app/broker.py` | Shuts blocked bulbs out of the broker |
| `app/settings.py` | Settings from environment variables |
| `app/static/` | The web page |
| `manage.py` | Setup commands |

To run and test it, see [One machine](../local/README.md).
