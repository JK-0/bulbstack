# Cloud guide

## How a command travels

```mermaid
sequenceDiagram
    participant P as Phone
    participant A as API
    participant M as Broker
    participant B as Bulb
    P->>A: POST /v1/devices/ID/state
    A->>A: Check the user owns the bulb and it is online
    A->>M: Publish to bulbs/ID/cmd
    M->>B: Deliver
    B->>M: Publish new state to bulbs/ID/state
    M->>A: Deliver
    A->>A: Save in PostgreSQL
    P->>A: GET /v1/devices (every 2 seconds)
```

The bulb holds the true state. If it is offline the API answers with an error
instead of queueing the command, so a light never changes by surprise hours later.

| Topic | Direction | Content |
|---|---|---|
| `bulbs/ID/cmd` | Cloud to bulb | Settings to change |
| `bulbs/ID/ota` | Cloud to bulb | Firmware offer |
| `bulbs/ID/state` | Bulb to cloud | Full state |
| `bulbs/ID/online` | Bulb to cloud | `1`, or `0` sent by the broker when the bulb drops off |

## Code

The API uses FastAPI. In `cloud/api/`:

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

To change the database, add a new numbered file to `migrations/`. Never edit a
released one.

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

For real email, add your provider's details to `cloud/.env`. Port 587 uses
STARTTLS and 465 uses TLS; unencrypted email is not supported.

```
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=your-user
SMTP_PASSWORD=your-password
MAIL_FROM=Smart Bulb <no-reply@example.com>
```

If `PUBLIC_URL` is https, the API refuses to start without `SMTP_HOST`, because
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

To block a stolen or hacked bulb:

```sh
./tool.sh ../factory/factory.py revoke b-BULB-ID
docker compose restart broker
```

## Put it on a server

1. Get a Linux server with Docker in the region you are serving, for example
   Mumbai for India, and two DNS names, such as `app.in.example.com` and
   `mqtt.in.example.com`.
2. Clone this repository on it, then run `./setup.sh mqtt.in.example.com` in `cloud/`.
3. Add to `cloud/.env`, with your email settings from [above](#email):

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

## Going global

Run a separate copy per region. Each bulb is made for one region: its broker
address is written at the factory.

```mermaid
flowchart TB
    india["Bulbs sold in India"] --> in["India cloud, Mumbai"]
    eu["Bulbs sold in the EU and UK"] --> euc["EU cloud, Frankfurt"]
    us["Bulbs sold in the US"] --> usc["US cloud, Virginia"]
```

This keeps response times low, keeps personal data in its region, and limits a
failure to one region. Use the same certificate authority everywhere only if you
accept that a leak affects every region; separate ones are safer.

A bulb taken abroad still works, only slower.

## When you grow

One server is enough for a pilot, but it is a single point of failure. Before
selling in volume:

| Part | Change |
|---|---|
| PostgreSQL | Managed database with automatic backups and failover |
| Mosquitto | Clustered or managed broker that supports client certificates, such as EMQX, HiveMQ or AWS IoT Core. The open-source Mosquitto runs on one server only |
| API | Several copies behind a load balancer. It keeps no state, so this works as is |
| Operations | Monitoring, alerts, log retention, a load test, and an outside security test |

## Tests

```sh
cd cloud
./test.sh
```

This takes under a minute. It starts a throwaway copy on other ports, so your
running cloud and its data are not touched. It covers accounts, email links,
HTTPS, bulb control and attempted attacks. Real bulbs and real email delivery
are not covered.
