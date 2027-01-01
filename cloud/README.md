# AWS infrastructure

Terraform that runs the [API](../api/README.md) on AWS, with AWS IoT Core as the
broker. One deployment serves one region, such as India.

> **Not yet deployed to a real AWS account.** It passes Terraform's validation and
> its own tests, and most of it was created successfully in a simulator.
> Deploy a trial environment first, and do the [first check](#4-check-it).
> AWS charges you from the first deployment.

- [Design](#design)
- [Workflows](#workflows)
- [Deploy](#deploy)
- [Operate](#operate)
- [Going global](#going-global)
- [Limits](#limits)

## Design

```mermaid
flowchart TB
    user["Phone browser"] -->|"HTTPS, app.in.example.com"| alb
    bulb["Bulbs"] <-->|"MQTT over TLS, mqtt.in.example.com"| iot["AWS IoT Core"]
    bulb -->|"HTTPS, firmware updates"| cdn["CloudFront"] --> fw[("S3 firmware")]

    subgraph vpc["VPC, two data centres"]
        subgraph public["Public subnets"]
            alb["Load balancer"] --> ecs["API on ECS Fargate, 2 to 6 copies"]
        end
        subgraph private["Private subnets"]
            db[("RDS PostgreSQL with standby")]
        end
        ecs --> db
    end

    ecs <-->|"MQTT over TLS"| iot
    ecs --> ses["Amazon SES"]
    secrets["Secrets Manager"] -.-> ecs
    ecs -.-> logs["CloudWatch logs and alarms"]
```

| File | Creates |
|---|---|
| [`network.tf`](network.tf) | VPC, subnets and firewall rules |
| [`api.tf`](api.tf) | Image registry, containers, load balancer, autoscaling |
| [`database.tf`](database.tf) | PostgreSQL |
| [`iot.tf`](iot.tf) | Broker rules, bulb self-registration, the API's own identity |
| [`dns.tf`](dns.tf) | HTTPS certificates, DNS records, email domain |
| [`storage.tf`](storage.tf) | Firmware downloads, and a bucket for import files |
| [`secrets.tf`](secrets.tf) | Database password and the API's broker key |
| [`monitoring.tf`](monitoring.tf) | Alarms by email |
| [`variables.tf`](variables.tf), [`outputs.tf`](outputs.tf) | Settings and results |

### Why it is built this way

| Choice | Reason |
|---|---|
| AWS IoT Core, not Mosquitto | Mosquitto runs on one server. IoT Core has no server to run, and survives a data centre failure |
| Fargate | Containers without servers to patch |
| Your own broker name (`mqtt_host`) | The address is written into every bulb for life. Owning it lets you leave AWS later |
| Public subnets for the API | Saves the fixed cost of NAT gateways. The firewall accepts traffic from the load balancer only |
| Separate health checks | The load balancer checks only that the API answers. Restarting it would not fix a broker or database problem |

### Who can reach what

```mermaid
flowchart LR
    net["Internet"] -->|"443, 80 redirects"| alb["Load balancer"]
    alb -->|8000| api["API"]
    api -->|5432| db["Database"]
    net -.->|blocked| api
    net -.->|blocked| db
```

- The database is encrypted and has no public address. The API verifies its certificate.
- The database password is generated during deployment and the broker key is
  uploaded by `deploy.sh`. Both live in Secrets Manager, not in Terraform's state.
- The API may only send email from your domain and read import files.
- A bulb may only connect under its own name and use its own topics, as in
  [`api/broker/acl`](../api/broker/acl).
- Deletion protection is on for the database and load balancer.

## Workflows

### A bulb connects for the first time

```mermaid
sequenceDiagram
    participant F as factory.py
    participant T as Terraform
    participant I as AWS IoT Core
    participant B as Bulb
    F->>T: Your certificate authority (public part)
    T->>I: Register the authority and the bulb rules
    F->>B: Certificate signed by that authority
    B->>I: First connection
    I->>I: Signature is valid: create the bulb, attach the rules
    I-->>B: Disconnect
    B->>I: Connect again after a few seconds
    I-->>B: Accepted
```

Nothing needs registering in AWS per bulb. To let customers add a bulb, its claim
code must still be [imported](#add-bulbs).

### Deployment

```mermaid
flowchart TB
    start["./deploy.sh india"] --> clean{"api/ committed?"}
    clean -->|no| stop["Stop"]
    clean -->|yes| one["1. Create image registry and secret"]
    one --> two["2. Build and upload the image, tagged with the git commit. Upload the broker key"]
    two --> three["3. Show the plan, then create or update everything"]
    three --> roll["Start new API copies, which update the database"]
    roll --> healthy{"Healthy?"}
    healthy -->|yes| done["Stop the old copies"]
    healthy -->|no| back["Return to the previous version"]
```

Terraform asks for a `yes` before each change. Returning to the previous version
does not undo database changes.

### Firmware update

```mermaid
sequenceDiagram
    participant Y as You
    participant S as S3 and CloudFront
    participant T as One-off API task
    participant I as AWS IoT Core
    participant B as Bulb
    Y->>S: manage.sh ota: upload the file
    Y->>T: Start
    T->>I: Publish an offer to the chosen bulbs
    I->>B: Deliver, now or when it comes online
    B->>S: Download over HTTPS
    B->>B: Check, restart, keep it only if the cloud is reachable
```

## Deploy

### 1. Prepare

You need:

- An AWS account, and the [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
  signed in to it. `aws sts get-caller-identity` shows which account you are using
- [Terraform](https://developer.hashicorp.com/terraform/install) 1.11 or newer, Docker with buildx, Git, Python 3 and OpenSSL
- A domain with a public hosted zone in Route 53
- On an Intel or AMD computer, support for building ARM images:
  `docker run --privileged --rm tonistiigi/binfmt --install arm64`

Create a bucket for Terraform's state, once per account. Bucket names are shared
by everyone on AWS, so choose your own:

```sh
BUCKET=my-terraform-state-123456789012
aws s3api create-bucket --bucket $BUCKET --region ap-south-1 \
  --create-bucket-configuration LocationConstraint=ap-south-1
aws s3api put-bucket-versioning --bucket $BUCKET --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket $BUCKET --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```

### 2. Configure

```sh
cd cloud
cp envs/india.tfvars.example envs/india.tfvars
cp envs/india.backend.hcl.example envs/india.backend.hcl
```

Edit both files. Choose `mqtt_host` carefully, because you can't change it in
bulbs you have sold. For a trial, use the cheaper settings at the end of the file.

Create your certificate authority and the API's certificate, if you have not yet:

```sh
../api/setup.sh mqtt.in.example.com
```

**Back up `factory/out/ca.key` offline and protect it.** Whoever has it can make
bulbs your cloud trusts. Without it you can't make more bulbs for this deployment.

### 3. Deploy

```sh
./deploy.sh india
```

Creating the database and certificates can take a while the first time. Then:

- Open the email from AWS and confirm the alarm subscription.
- In the SES console, [ask for production access](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html).
  Until AWS agrees, emails only reach addresses you have verified there, so nobody else can sign up.

### 4. Check it

Connect a virtual bulb to the real broker:

```sh
curl -o AmazonRootCA1.pem https://www.amazontrust.com/repository/AmazonRootCA1.pem
cp AmazonRootCA1.pem ../factory/out/
../api/tool.sh ../factory/factory.py make --host mqtt.in.example.com \
  --server-ca ../factory/out/AmazonRootCA1.pem
./manage.sh import
../api/tool.sh ../factory/virtual_bulb.py b-YOUR-ID --host mqtt.in.example.com
```

It should fail once, then print `Connected: Success`. Open `https://app.in.example.com`,
create an account, add the bulb with the code from its `label.txt`, and control it.
Also open `https://app.in.example.com/healthz`, which should show `{"ok":true}`.

**Do this before making any real bulbs.** AWS does not document whether
self-registration works through a custom broker name. If the bulb never connects,
try AWS's own address, shown by this command, as `--host`:

```sh
aws iot describe-endpoint --endpoint-type iot:Data-ATS --region ap-south-1
```

If only that one works, solve it before production. Using AWS's address in real
bulbs would tie them to AWS for life.

## Operate

`manage.sh` and `revoke.sh` act on the environment you deployed last from this
folder. Check it with `terraform output app_url`.

### Add bulbs

Make them as in step 4, with `--count 100` for example, then run `./manage.sh import`.
Importing the same list again is harmless.

### Update the API

Run `../api/test.sh`, commit, then run `./deploy.sh india`.

### Update firmware

Use a file built and signed as in the [firmware guide](../docs/FIRMWARE.md#release-an-update):

```sh
./manage.sh ota 1.1.0 ../firmware/build/smart_bulb.bin --device b-TEST-ID
./manage.sh ota 1.1.0 ../firmware/build/smart_bulb.bin --percent 5
./manage.sh ota 1.1.0 ../firmware/build/smart_bulb.bin --percent 100
```

### Block a stolen or hacked bulb

```sh
./revoke.sh b-BULB-ID
```

### When something is wrong

| Sign | Look at |
|---|---|
| Alarm `api-down` or `api-errors` | `aws logs tail /bulb-in/api --since 1h --region ap-south-1` |
| `/healthz` says the broker is not connected | The API's certificate: valid for two years, and active in AWS IoT |
| Emails do not arrive | SES production access, and "Could not send an email" in the log |
| Alarm `db-cpu` | RDS Performance Insights, then a larger `db_class` |
| Alarm `db-storage` | It should grow by itself up to 200 GB; see the RDS events |
| Deployment fails on a deleted secret or a name that exists | Left over from an earlier deployment; delete it in the console |

### Regular tasks

| When | What |
|---|---|
| Every 20 months | Renew the API certificate: run `../api/setup.sh mqtt.in.example.com` and `./deploy.sh india`. It lasts two years |
| Every 6 months | Restore a database backup to a new instance, to prove that you can |
| Yearly, or after a leak | Change the database password: raise `db_password_version` by one and deploy. The API can't reach the database until its new copies start, so do it at a quiet time |
| Monthly | Update dependencies, test and deploy |

After changing the password, also restart the API, because running copies keep the old one:

```sh
aws ecs update-service --cluster bulb-in --service api --force-new-deployment --region ap-south-1
```

### Costs

You pay for these even with no customers: the load balancer, API copies,
database (double with a standby) and public addresses. AWS IoT, email, logs and
downloads grow with use. Work out your figure with the
[AWS calculator](https://calculator.aws/), and set a budget alert before deploying.

### Delete a trial

This destroys all its data:

1. Set `deletion_protection = false` in the `.tfvars` file and run `./deploy.sh india`.
2. Run:

   ```sh
   export TF_VAR_image_tag=x TF_VAR_bulb_ca_pem=x TF_VAR_api_cert_pem=x
   terraform destroy -var-file=envs/india.tfvars
   ```

## Going global

Deploy a separate copy per region. Each bulb is made for one region, because its
broker address is written at the factory.

```mermaid
flowchart TB
    code["This repository"] --> india["india.tfvars: Mumbai"]
    code --> eu["eu.tfvars: Frankfurt"]
    code --> us["us.tfvars: Virginia"]
    india --- inb["Bulbs sold in India"]
    eu --- eub["Bulbs sold in the EU and UK"]
    us --- usb["Bulbs sold in the US"]
```

This keeps personal data in its region, keeps responses quick, and limits a
failure to one region. To add one:

1. Copy the two files in `envs/` and give them a new `name`, `region`, hosts and state `key`.
2. Use a separate certificate authority, from a separate copy of this repository.
   Sharing one means that a leak affects every region.
3. Run `./deploy.sh eu` and repeat the check.

An account belongs to one region. A bulb taken abroad still works, only slower.

## Limits

- No web firewall. The API limits attempts itself, but consider AWS WAF when you grow.
- Alarms do not watch the connection to AWS IoT. Point an outside uptime monitor at `/healthz`.
- Deployment runs from your computer. For a team, move it to a pipeline.

## Tests

These need no AWS account:

```sh
terraform init -backend=false
terraform validate
terraform test
```
