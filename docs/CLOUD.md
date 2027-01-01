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

## API

Interactive documentation: `http://localhost:8081/docs`. Send the token from
signup or login as `Authorization: Bearer TOKEN`.

| Method and path | Purpose |
|---|---|
| `POST /v1/signup`, `/v1/login`, `/v1/logout` | Accounts and sessions |
| `DELETE /v1/account` | Delete the account and release its bulbs |
| `GET /v1/devices` | List your bulbs with their state |
| `POST /v1/devices` | Add a bulb: `{"id": "...", "code": "..."}` |
| `PATCH /v1/devices/ID` | Rename: `{"name": "Kitchen"}` |
| `DELETE /v1/devices/ID` | Remove from your account |
| `POST /v1/devices/ID/state` | Change `on`, `brightness` (1-100), `mode` (`white`, `color`), `kelvin` (2700-6500), `color` (`[r, g, b]`) |
| `GET /healthz` | For your uptime monitor |

## Security

- Each bulb has its own certificate. The broker limits it to its own topics, so
  one hacked bulb can't read or control another.
- Adding a bulb needs the random code printed on its label.
- Passwords are stored as Argon2 hashes. Session tokens and claim codes are
  stored only as hashes.
- Login, signup and claim attempts are limited.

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
3. Add to `cloud/.env`:

   ```
   MQTT_BIND=0.0.0.0
   ```

4. Put an HTTPS proxy, such as Caddy, in front of `127.0.0.1:8081`. With Caddy:

   ```
   app.in.example.com {
       reverse_proxy 127.0.0.1:8081
   }
   ```

   Behind a proxy, every visitor seems to come from the proxy's address, which
   weakens the attempt limits. Set `FORWARDED_ALLOW_IPS` in `.env` to the
   address the API sees the proxy coming from. Never set it to `*` if the port
   can be reached any other way.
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

With the stack running, use two fresh bulbs:

```sh
./tool.sh ../factory/factory.py make --count 2 --host localhost
docker compose exec -T api python manage.py import < ../factory/out/devices.csv
./tool.sh test_cloud.py b-FIRST-ID b-SECOND-ID
```

The test uses up login and signup attempts, so wait 15 minutes between repeated runs.
