# API

The backend of the smart bulb: accounts, a web app, and control of every bulb.
It is written in Python with FastAPI. This guide explains how it works, how to
run it and how to change it. To deploy it on AWS, see [`cloud/`](../cloud/README.md).

- [Design](#design)
- [Workflows](#workflows)
- [Run it](#run-it)
- [Code](#code)
- [API](#api-1)
- [Email](#email)
- [Security](#security)
- [Run it on one server](#run-it-on-one-server)
- [Develop](#develop)

## Design

```mermaid
flowchart LR
    browser["Web app in the browser"] -->|HTTPS| proxy["HTTPS proxy or load balancer"]
    proxy --> api["FastAPI"]
    api --> db[("PostgreSQL")]
    api --> mail["Email service"]
    api <-->|"MQTT over TLS"| broker["MQTT broker"]
    broker <-->|"MQTT over TLS"| bulb["Bulbs"]
```

| Part | Job | On your machine | On AWS |
|---|---|---|---|
| Proxy | HTTPS | None, or Caddy | Application Load Balancer |
| API | Rules, accounts, web app | One container | ECS Fargate, two or more copies |
| Database | Users, sessions, bulbs | PostgreSQL container | RDS for PostgreSQL |
| Broker | Passes messages to and from bulbs | Mosquitto container | AWS IoT Core |
| Email | Confirmation and reset links | Written to the log | Amazon SES |

The same API code runs in both places. Only its [settings](app/settings.py) differ.

Main ideas:

- **The bulb holds the true state.** The database keeps a copy of what the bulb
  last reported. If a bulb is offline, the API returns an error instead of
  queueing the command, so a light never changes by surprise hours later.
- **The API keeps nothing in memory.** Sessions and attempt limits are in the
  database, so you can run any number of copies.
- **Bulbs are not trusted.** Each has its own certificate and can only use its
  own topics. The broker enforces this, not the API.

### Data

```mermaid
erDiagram
    users ||--o{ sessions : "signs in"
    users ||--o{ email_tokens : "gets links"
    users |o--o{ devices : owns
    users {
        uuid id PK
        text email
        text password_hash
        timestamptz verified_at
    }
    sessions {
        bytea token_hash PK
        uuid user_id FK
        timestamptz expires_at
    }
    email_tokens {
        bytea token_hash PK
        uuid user_id FK
        text purpose "verify or reset"
        timestamptz expires_at
    }
    devices {
        text id PK "from the factory"
        bytea claim_hash
        uuid owner FK "empty until claimed"
        text name
        jsonb state "last report"
        boolean online
    }
    attempts {
        text key "who tried what"
        timestamptz at
    }
```

### MQTT topics

| Topic | Direction | Content |
|---|---|---|
| `bulbs/ID/cmd` | API to bulb | Settings to change |
| `bulbs/ID/ota` | API to bulb | Firmware offer. Kept by the broker for bulbs that are offline |
| `bulbs/ID/state` | Bulb to API | Full state |
| `bulbs/ID/online` | Bulb to API | `1`, or `0` sent by the broker when the bulb drops off |

## Workflows

### Every request

```mermaid
flowchart LR
    request["Request"] --> format{"Right format?"}
    format -->|no| e422["422"]
    format -->|yes| signed{"Signed in?"}
    signed -->|no| e401["401"]
    signed -->|yes| limit{"Within limits?"}
    limit -->|no| e429["429"]
    limit -->|yes| owner{"Owns the bulb?"}
    owner -->|no| e404["404"]
    owner -->|yes| work["Do the work"]
```

Each step applies only where it makes sense; signup needs no session, for example.
Someone else's bulb gives 404, the same as one that does not exist.

### Create an account

```mermaid
sequenceDiagram
    participant U as User
    participant A as API
    participant D as Database
    participant E as Email
    U->>A: POST /v1/signup
    A->>D: Save unconfirmed user and hash of link token
    A-->>U: Check your email (same answer if the account exists)
    A->>E: Send link
    U->>A: Open link: POST /v1/email/verify
    A->>D: Delete token, mark email confirmed
    U->>A: POST /v1/login
    A->>D: Save hash of session token
    A-->>U: Session token
```

Until the email is confirmed, the latest signup replaces earlier ones. Otherwise
someone could register your email with their password and wait for you to confirm it.

### Add a bulb

```mermaid
sequenceDiagram
    participant F as factory.py
    participant D as Database
    participant A as API
    participant U as User
    F->>F: Create ID, certificate and claim code
    F->>D: Import ID and hash of claim code (manage.py import)
    F->>U: Claim code on the bulb's label
    U->>A: POST /v1/devices with ID and code
    A->>D: Set owner, if the code is right and it has no owner
    A-->>U: Bulb added
```

### Control a bulb

```mermaid
sequenceDiagram
    participant U as Web app
    participant A as API
    participant M as Broker
    participant B as Bulb
    U->>A: POST /v1/devices/ID/state
    A->>A: Check owner and online
    A->>M: Publish to bulbs/ID/cmd
    A-->>U: 202 Sent
    M->>B: Deliver
    B->>M: Publish new state to bulbs/ID/state
    M->>A: Deliver
    A->>A: Save state
    U->>A: GET /v1/devices (every 2 seconds)
    A-->>U: New state
```

## Run it

Needs Linux with Docker.

```sh
cd api
./setup.sh
docker compose up -d
```

Open <http://localhost:8081/>. To add a virtual bulb, follow
[Try it without hardware](../README.md#try-it-without-hardware).

| Command | Purpose |
|---|---|
| `docker compose logs -f api` | Watch the log, including emails |
| `docker compose down` | Stop, and keep the data |
| `docker compose down -v` | Stop, and **delete the database** |
| `./tool.sh SCRIPT.py` | Run a script without installing anything |

## Code

| File | Job |
|---|---|
| `app/main.py` | Starts the app, request log, security headers, health check |
| `app/routers/account.py` | Signup, login, passwords, data export |
| `app/routers/devices.py` | Adding and controlling bulbs |
| `app/schemas.py` | Request and response formats, with their limits |
| `app/security.py` | Password hashing, sessions, email links, attempt limits |
| `app/mqtt.py`, `app/db.py`, `app/mail.py` | Broker, database and email |
| `app/settings.py` | Settings from environment variables |
| `app/migrations/` | Database changes, run in order at startup |
| `app/static/` | Web app |
| `manage.py` | Operator commands |
| `Dockerfile` | The API image, for your machine and for AWS |
| `compose.yaml`, `broker/`, `Caddyfile`, `setup.sh` | Running on one machine |
| `test.sh`, `test_api.py` | End-to-end test |

## API

Interactive documentation: `http://localhost:8081/docs`. Send the token from
login as `Authorization: Bearer TOKEN`.

| Method and path | Purpose |
|---|---|
| `POST /v1/signup` | Create an account; sends a confirmation email |
| `POST /v1/email/verify` | Confirm the email with the token from the link |
| `POST /v1/login`, `/v1/logout` | Start and end a session |
| `POST /v1/password/forgot`, `/v1/password/reset` | Reset a forgotten password by email |
| `POST /v1/password/change` | Change the password and sign out other devices |
| `GET /v1/account`, `/v1/account/export` | Account details; all stored personal data |
| `DELETE /v1/account` | Delete the account and release its bulbs |
| `GET /v1/devices` | List your bulbs with their state |
| `POST /v1/devices` | Add a bulb: `{"id": "...", "code": "..."}` |
| `PATCH /v1/devices/ID` | Rename: `{"name": "Kitchen"}` |
| `DELETE /v1/devices/ID` | Remove from your account |
| `POST /v1/devices/ID/state` | Change `on`, `brightness` (1-100), `mode` (`white`, `color`), `kelvin` (2700-6500), `color` (`[r, g, b]`) |
| `GET /healthz` | For your uptime monitor |

Errors have a `detail` field. Every response has an `X-Request-ID` that matches
its line in the log.

## Email

On your own machine, emails are not sent. They are written to the log:

```sh
docker compose logs api
```

For real email, add your provider's details to `api/.env`. Port 587 uses
STARTTLS and 465 uses TLS; unencrypted email is not supported. On AWS the API uses
Amazon SES instead, switched on by `SES_REGION`.

```
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=your-user
SMTP_PASSWORD=your-password
MAIL_FROM=Smart Bulb <no-reply@example.com>
```

If `PUBLIC_URL` is https, the API refuses to start without `SMTP_HOST` or
`SES_REGION`, because
the log would otherwise hold working sign-in links.

## Security

- Each bulb has its own certificate. The broker limits it to its own topics, so
  one hacked bulb can't read or control another.
- Adding a bulb needs the random code printed on its label.
- Passwords are stored as Argon2 hashes. Session tokens and claim codes are
  stored only as hashes.
- An account works only after its email is confirmed. Email links work once, and
  expire after 24 hours (confirm) or 1 hour (password reset).
- Signup and password reset do not reveal who has an account.
- Login, signup, email and claim attempts are limited.
- The request log has no addresses, emails or tokens.

To block a stolen or hacked bulb (on AWS, use `cloud/revoke.sh` instead):

```sh
./tool.sh ../factory/factory.py revoke b-BULB-ID
docker compose restart broker
```

## Run it on one server

A single server suits a trial. For AWS, use [`cloud/`](../cloud/README.md) instead.

1. Get a Linux server with Docker in the region you are serving, for example
   Mumbai for India, and two DNS names, such as `app.in.example.com` and
   `mqtt.in.example.com`.
2. Clone this repository on it, then run `./setup.sh mqtt.in.example.com` in `api/`.
3. Add to `api/.env`, with your email settings from [above](#email):

   ```
   DOMAIN=app.in.example.com
   PUBLIC_URL=https://app.in.example.com
   MQTT_BIND=0.0.0.0
   COMPOSE_PROFILES=https
   ```

4. The `https` profile starts Caddy, which gets and renews the HTTPS certificate
   by itself. If the server already has a web server on ports 80 and 443, leave
   out `COMPOSE_PROFILES` and point that server at `127.0.0.1:8081`. It must
   set `X-Forwarded-For` to the visitor's address, or the attempt limits will
   treat all visitors as one.
5. Open only ports 443, 80 (for the HTTPS certificate) and 8883.
6. Run `docker compose up -d`.
7. Move `factory/out/ca.key` off the server. It is only needed to create or
   revoke identities, and whoever has it can create bulbs your cloud trusts.
8. Back up daily and practise restoring:

   ```sh
   docker compose exec -T db pg_dump -U bulb bulb | gzip > backup.sql.gz
   ```

The broker and API certificates last two years. Renew them by running
`setup.sh` again with the same hostname and restarting. Put the date in your calendar.

To update later, back up, run `git pull`, then `docker compose up -d --build`.
Database changes are applied at startup.

If Docker reports that its network overlaps with another, set `SUBNET` in `.env`
to a free range, such as `172.30.60.0/24`.

## Develop

```mermaid
flowchart LR
    edit["Edit the code"] --> test["./test.sh"]
    test -->|fails| edit
    test -->|passes| commit["Commit"]
    commit --> deploy["cloud/deploy.sh"]
```

`./test.sh` takes under a minute. It starts a throwaway copy on other ports, so
your running copy and its data are not touched. It covers accounts, email links,
HTTPS, bulb control and attempted attacks. Real bulbs and real email delivery are
not covered.

### Add an endpoint

1. Describe the request and response in `app/schemas.py`.
2. Add the function to a file in `app/routers/`. Take `user: User` as an argument
   to require sign-in, and always include `owner = %s` in bulb queries.
3. Add a check to `test_api.py`, including that another user is refused.

### Change the database

Add a new numbered file to `app/migrations/`. It runs once, at the next start.
Never edit a released one. While an update rolls out, old and new copies of the
API run side by side, so add columns in one release and remove old ones in a later one.
