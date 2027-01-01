# Customer app

The web app and API for the people who buy the bulbs: accounts, adding a bulb,
and controlling it. It is written in Python with FastAPI. Bulbs are registered in
the separate [factory app](../factory-app/README.md).

- [Design](#design)
- [Workflows](#workflows)
- [Code](#code)
- [API](#api)
- [Security](#security)
- [Develop](#develop)

To run it, see [One machine](../local/README.md) or [AWS](../aws-cloud/README.md).

## Design

```mermaid
flowchart LR
    browser["Web app in the browser"] -->|HTTPS| proxy["HTTPS proxy or load balancer"]
    proxy --> api["Customer app (FastAPI)"]
    api --> db[("PostgreSQL, shared with the factory app")]
    api --> mail["Email service"]
    api <-->|"MQTT over TLS"| broker["MQTT broker"]
    broker <-->|"MQTT over TLS"| bulb["Bulbs"]
```

| Part | Job | On your machine | On AWS |
|---|---|---|---|
| Proxy | HTTPS | None, or Caddy | Application Load Balancer |
| App | Rules, accounts, web page | One container | ECS Fargate, two or more copies |
| Database | Users, sessions, bulbs | PostgreSQL container | RDS for PostgreSQL |
| Broker | Passes messages to and from bulbs | Mosquitto container | AWS IoT Core |
| Email | Confirmation and reset links | Written to the log | Amazon SES |

The same code runs in both places. Only its [settings](app/settings.py) differ.

Main ideas:

- **The bulb holds the true state.** The database keeps a copy of what the bulb
  last reported. If a bulb is offline, the app returns an error instead of
  queueing the command, so a light never changes by surprise hours later.
- **The app keeps nothing in memory.** Sessions and attempt limits are in the
  database, so you can run any number of copies.
- **Bulbs are not trusted.** Each has its own certificate and can only use its
  own topics. The broker enforces this, not the app.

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
        text id PK "from the factory app"
        text status "must be ready"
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
| `bulbs/ID/cmd` | App to bulb | Settings to change |
| `bulbs/ID/ota` | App to bulb | Firmware offer. Kept by the broker for bulbs that are offline |
| `bulbs/ID/state` | Bulb to app | Full state |
| `bulbs/ID/online` | Bulb to app | `1`, or `0` sent by the broker when the bulb drops off |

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
    participant A as Customer app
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
    participant U as Customer
    participant A as Customer app
    participant D as Database
    U->>A: Scan the QR code on the label, or type its ID and claim code
    U->>A: POST /v1/devices with ID and code
    A->>D: Set owner, if the bulb is ready, has no owner, and the code is right
    A-->>U: Bulb added
```

The factory app puts the bulb in the database and marks it ready. Until then,
adding it fails with the same message as a wrong code.

### Control a bulb

```mermaid
sequenceDiagram
    participant U as Web app
    participant A as Customer app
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

## Code

| File | Job |
|---|---|
| `app/main.py` | Starts the app, request log, security headers, health check |
| `app/routers/account.py` | Signup, login, passwords, data export |
| `app/routers/devices.py` | Adding and controlling bulbs |
| `app/schemas.py` | Request and response formats, with their limits |
| `app/security.py` | Password hashing, sessions, email links, attempt limits |
| `app/mqtt.py` | Talks to the bulbs through the broker |
| `app/mail.py` | Text of the emails |
| `app/settings.py` | Settings from environment variables |
| `app/static/` | Web page |
| `manage.py` | Offers firmware updates |
| [`../common/`](../common) | Database, email, password hashing, request log; shared with the factory app |
| [`../Dockerfile`](../Dockerfile) | Builds the image of either app |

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

To block a stolen or hacked bulb, use the
[factory app](../factory-app/README.md#block-a-stolen-or-hacked-bulb).

## Develop

```mermaid
flowchart LR
    edit["Edit the code"] --> test["local/test.sh"]
    test -->|fails| edit
    test -->|passes| commit["Commit"]
    commit --> deploy["aws-cloud/deploy.sh"]
```

The test covers both apps; see [what it checks](../local/README.md#test).

### Add an endpoint

1. Describe the request and response in `app/schemas.py`.
2. Add the function to a file in `app/routers/`. Take `user: User` as an argument
   to require sign-in, and always include `owner = %s` in bulb queries.
3. Add a check to `local/test_local.py`, including that another user is refused.

### Change the database

Add a new numbered file to `common/migrations/`. Whichever app starts first runs it, once.
Never edit a released one. While an update rolls out, old and new copies of the
apps run side by side, so add columns in one release and remove old ones in a later one.
