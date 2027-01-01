# One machine

Runs both apps, the database and the broker with Docker, on your own computer or
on a single server. For AWS, see [`aws-cloud/`](../aws-cloud/README.md).

- [Run it](#run-it)
- [Test](#test)
- [Email](#email)
- [Run it on one server](#run-it-on-one-server)

```mermaid
flowchart LR
    web["Browsers"] -->|"HTTPS, on a server"| proxy["proxy: Caddy"]
    proxy --> customer["customer: port 8081"]
    proxy --> factory["factory: port 8082"]
    customer --> db[("db: PostgreSQL")]
    factory --> db
    customer <--> broker["broker: Mosquitto, port 8883"]
    factory -.->|"list of blocked bulbs"| broker
    bulbs["Bulbs"] <--> broker
```

## Run it

Needs Linux with Docker.

```sh
cd local
./setup.sh
docker compose up -d --wait
docker compose exec factory python manage.py invite you@example.com
```

`setup.sh` creates the settings (`.env`), the certificate authority and the
certificates. Running it again keeps the settings and the authority.

A real board can't reach `localhost`. Give `setup.sh` an address it can reach, as in
[the firmware guide](../firmware/README.md#51-give-the-broker-an-address-the-board-can-reach).
Bulbs registered earlier keep the old address.

| Open | For |
|---|---|
| <http://localhost:8081/> | Customers |
| <http://localhost:8082/> | Factory staff, after the invitation link printed above |

Then follow [Try it without hardware](../README.md#try-it-without-hardware) to
register a bulb and switch on a virtual one.

| Command | Purpose |
|---|---|
| `docker compose logs -f customer factory` | Watch the logs, including emails |
| `docker compose restart broker` | Shut out bulbs that were just blocked |
| `docker compose down` | Stop, and keep the data |
| `docker compose down -v` | Stop, and **delete the database** |
| `./tool.sh virtual_bulb.py batch-1/b-ID` | Switch on a virtual bulb |

If Docker reports that its network overlaps with another, set `SUBNET` in `.env`
to a free range, such as `172.30.60.0/24`.

## Test

```sh
./test.sh
```

It takes under a minute. It starts a throwaway copy on other ports, so your
running copy and its data are not touched. It covers:

- **Factory:** invitations, authenticator codes, batches, testing, release, blocking, history
- **Customer:** accounts, email links, adding and controlling bulbs, HTTPS
- **Attacks:** a customer trying the factory app, one bulb posing as another, adding
  bulbs that are not released, using someone else's bulb

Real bulbs, real email delivery and the web pages themselves are not covered.

## Email

On your own machine, emails are not sent. They are written to the log:

```sh
docker compose logs customer factory
```

For real email, add your provider's details to `local/.env`. Port 587 uses
STARTTLS and 465 uses TLS; unencrypted email is not supported.

```
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=your-user
SMTP_PASSWORD=your-password
MAIL_FROM=Smart Bulb <no-reply@example.com>
```

With an https address, the apps refuse to start without `SMTP_HOST`, because the
log would otherwise hold working sign-in links.

## Run it on one server

A single server suits a trial.

> On a single server, the key that signs bulbs is a file next to the apps
> (`certs/ca/ca.key`). Whoever breaks into the server can create bulbs your cloud
> trusts. On AWS the key can't be read at all, so move there before selling in numbers.

1. Get a Linux server with Docker in the region you are serving, for example
   Mumbai for India, and three DNS names pointing to it, such as
   `app.in.example.com`, `factory.in.example.com` and `mqtt.in.example.com`.
2. Clone this repository on it, then run `./setup.sh mqtt.in.example.com` in
   `local/`. This name is written into every bulb, so you can't change it later.
3. Add to `local/.env`, with your settings from [Email](#email):

   ```
   CUSTOMER_DOMAIN=app.in.example.com
   CUSTOMER_URL=https://app.in.example.com
   FACTORY_DOMAIN=factory.in.example.com
   FACTORY_URL=https://factory.in.example.com
   MQTT_BIND=0.0.0.0
   COMPOSE_PROFILES=https
   ```

4. The `https` profile starts Caddy, which gets and renews the HTTPS certificates
   by itself. If the server already has a web server on ports 80 and 443, leave
   out `COMPOSE_PROFILES` and point that server at `127.0.0.1:8081` and
   `127.0.0.1:8082`. It must set `X-Forwarded-For` to the visitor's address, or the
   attempt limits will treat all visitors as one.
5. Open only ports 443, 80 (for the HTTPS certificates) and 8883.
6. Run `docker compose up -d --wait`, then invite the first admin as in [Run it](#run-it).
7. **Back up `local/certs/ca/` once, offline.** Without that key you can't make
   more bulbs for this server. Back up the database daily, and practise restoring it:

   ```sh
   docker compose exec -T db pg_dump -U bulb bulb | gzip > backup.sql.gz
   ```

The certificates of the broker and the customer app last two years. Renew them by
running `setup.sh` again with the same name, then
`docker compose restart broker customer`. Put the date in your calendar.

To update later, back up, run `git pull`, then `docker compose up -d --build`.
Database changes are applied at startup.
