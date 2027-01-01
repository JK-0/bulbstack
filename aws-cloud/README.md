# AWS infrastructure

Terraform that runs the [customer app](../customer-app/README.md) and the
[factory app](../factory-app/README.md) on AWS, with AWS IoT Core as the broker.
One deployment serves one region, such as India.

> **Not yet deployed to a real AWS account.** It passes Terraform's validation and
> its own tests, and the previous version, with one app, was mostly created in a simulator.
> Deploy a trial environment first, and do the [first check](#5-check-it).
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
    user["Customer"] -->|"app.in.example.com"| alb
    staff["Factory staff, allowed networks only"] -->|"factory.in.example.com"| alb
    bulb["Bulbs"] <-->|"MQTT over TLS, mqtt.in.example.com"| iot["AWS IoT Core"]
    bulb -->|"HTTPS, firmware updates"| cdn["CloudFront"] --> fw[("S3 firmware")]

    subgraph vpc["VPC, two data centres"]
        subgraph public["Public subnets"]
            alb["Load balancer"] --> customer["Customer app, 2 to 6 copies"]
            alb --> factory["Factory app, 1 copy"]
        end
        subgraph private["Private subnets"]
            db[("RDS PostgreSQL with standby")]
        end
        customer --> db
        factory --> db
    end

    customer <-->|"MQTT over TLS"| iot
    factory -->|"block a bulb"| iot
    factory -->|"sign a certificate"| kms["AWS KMS"]
```

Not drawn: both apps send email through Amazon SES, read passwords from Secrets
Manager, and write logs to CloudWatch, which sends alarms.

| File | Creates |
|---|---|
| [`network.tf`](network.tf) | VPC, subnets and firewall rules |
| [`apps.tf`](apps.tf) | Both apps: image registries, containers, permissions, load balancer, autoscaling |
| [`database.tf`](database.tf) | PostgreSQL |
| [`iot.tf`](iot.tf) | The key that signs bulbs, broker rules, bulb self-registration, the customer app's identity |
| [`dns.tf`](dns.tf) | HTTPS certificates, DNS records, email domain |
| [`storage.tf`](storage.tf) | Firmware downloads |
| [`secrets.tf`](secrets.tf) | Database password and the customer app's broker key |
| [`monitoring.tf`](monitoring.tf) | Alarms by email |
| [`variables.tf`](variables.tf), [`outputs.tf`](outputs.tf) | Settings and results |

### Why it is built this way

| Choice | Reason |
|---|---|
| AWS IoT Core, not Mosquitto | Mosquitto runs on one server. IoT Core has no server to run, and survives a data centre failure |
| Fargate | Containers without servers to patch |
| Your own broker name (`mqtt_host`) | The address is written into every bulb for life. Owning it lets you leave AWS later |
| Public subnets for the apps | Saves the fixed cost of NAT gateways. The firewall accepts traffic from the load balancer only |
| Two apps, not one | A break-in at the public customer app gives no right to sign or block bulbs. Each app has its own AWS permissions |
| Signing key in KMS | Nobody can copy it, not even you or the factory app. They can only ask for signatures, and AWS can log each one |
| Separate health checks | The load balancer checks only that the apps answer. Restarting it would not fix a broker or database problem |

### Who can reach what

```mermaid
flowchart LR
    net["Internet"] -->|"443, 80 redirects"| alb["Load balancer"]
    alb -->|"any network"| customer["Customer app"]
    alb -->|"factory_allowed_cidrs only"| factory["Factory app"]
    customer --> db["Database"]
    factory --> db
    net -.->|blocked| db
```

- From any other network, the factory address answers 403.
- The database is encrypted and has no public address. The apps verify its certificate.
- The database password is generated during deployment and the broker key is
  uploaded by `deploy.sh`. Both live in Secrets Manager, not in Terraform's state.
- Only the factory app may use the signing key and block bulbs. Both apps may
  only send email from your domain.
- A bulb may only connect under its own name and use its own topics, as in
  [`local/broker/acl`](../local/broker/acl).
- Deletion protection is on for the database and load balancer.

## Workflows

### A new bulb

```mermaid
sequenceDiagram
    participant S as Staff
    participant F as Factory app
    participant K as AWS KMS
    participant I as AWS IoT Core
    participant B as Bulb
    S->>F: Register a batch
    F->>K: Sign a certificate for each bulb
    F-->>S: ZIP file with identities and labels
    S->>B: Flash
    B->>I: First connection
    I->>I: Signed by our authority: create the bulb, attach the rules
    I-->>B: Disconnect
    B->>I: Connect again after a few seconds
    I-->>B: Accepted
    Note over F: The bulb now shows as tested
```

Nothing needs registering in AWS per bulb.

### Deployment

```mermaid
flowchart TB
    start["./deploy.sh india"] --> clean{"Apps committed?"}
    clean -->|no| stop["Stop"]
    clean -->|yes| one["1. Create image registries and the signing key"]
    one --> two["2. Build and upload both images, tagged with the git commit"]
    two --> three["3. First time only: create the authority's certificate and the customer app's broker key"]
    three --> four["4. Show the plan, then create or update everything else"]
    four --> healthy{"New copies healthy?"}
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
    participant T as One-off task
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
cd aws-cloud
cp envs/india.tfvars.example envs/india.tfvars
cp envs/india.backend.hcl.example envs/india.backend.hcl
```

Edit both files:

- Choose `mqtt_host` carefully, because you can't change it in bulbs you have sold.
- Set `factory_allowed_cidrs` to the fixed internet addresses of your factory and
  office. Ask your internet provider for a fixed address if you have none.
- For a trial, use the cheaper settings at the end of the file.

There are no keys to create or back up yourself: `deploy.sh` makes them inside AWS.

### 3. Deploy

```sh
./deploy.sh india
```

Creating the database and certificates can take a while the first time. Then:

- Open the email from AWS and confirm the alarm subscription.
- In the SES console, [ask for production access](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html).
  Until AWS agrees, emails only reach addresses you have verified there, so nobody else can sign up.

### 4. Create the first admin

```sh
./manage.sh invite boss@example.com
```

Open the link it prints, from an allowed network, and set up your sign-in. See
[Staff](../factory-app/README.md#staff) for everyone after that.

### 5. Check it

1. On the factory page, register a batch of one. Unpack the ZIP file into `local/trial`.
2. Connect it as a virtual bulb to the real broker:

   ```sh
   cd ../local
   ./setup.sh     # only if you have never run it on this computer
   ./tool.sh virtual_bulb.py trial/b-YOUR-ID --host mqtt.in.example.com
   ```

   It should fail once, then print `Connected: Success`.
3. On the factory page, choose **Mark ready**.
4. Open `https://app.in.example.com`, create an account, add the bulb with the code
   from `trial/labels.html`, and control it.
5. On the factory page, block the bulb. Within a few minutes the virtual bulb
   should lose its connection and not get back in.
6. Open `/healthz` on both addresses. Each should show `{"ok":true}`.

**Do this before making any real bulbs.** AWS does not document whether
self-registration works through a custom broker name. If the bulb never connects,
try AWS's own address as `--host`. This shows it:

```sh
aws iot describe-endpoint --endpoint-type iot:Data-ATS --region ap-south-1
```

If only that one works, solve it before production. Using AWS's address in real
bulbs would tie them to AWS for life.

## Operate

`manage.sh` acts on the environment you deployed last from this folder. Check it
with `terraform output customer_url`.

Registering, releasing and blocking bulbs is done on the
[factory page](../factory-app/README.md#make-a-batch-of-bulbs).

### Update the apps

Run `../local/test.sh`, commit, then run `./deploy.sh india`.

### Update firmware

Use a file built and signed as in the [firmware guide](../docs/FIRMWARE.md#release-an-update):

```sh
./manage.sh ota 1.1.0 ../firmware/build/smart_bulb.bin --device b-TEST-ID
./manage.sh ota 1.1.0 ../firmware/build/smart_bulb.bin --percent 5
./manage.sh ota 1.1.0 ../firmware/build/smart_bulb.bin --percent 100
```

### When something is wrong

| Sign | Look at |
|---|---|
| Alarm `customer-down` or `customer-errors` | `aws logs tail /bulb-in/customer --since 1h --region ap-south-1` |
| Alarm `factory-down` or `factory-errors` | The same command with `/bulb-in/factory` |
| The factory page shows 403 | Your internet address is not in `factory_allowed_cidrs` |
| `/healthz` says the broker is not connected | The customer app's certificate should be active in AWS IoT |
| Emails do not arrive | SES production access, and "Could not send an email" in the log |
| Alarm `db-cpu` | RDS Performance Insights, then a larger `db_class` |
| Alarm `db-storage` | It should grow by itself up to 200 GB; see the RDS events |
| Deployment fails on a deleted secret or a name that exists | Left over from an earlier deployment; delete it in the console |

### Regular tasks

| When | What |
|---|---|
| Every 6 months | Restore a database backup to a new instance, to prove that you can |
| Yearly, or after a leak | Change the database password: raise `db_password_version` by one and deploy. The apps can't reach the database until their new copies start, so do it at a quiet time |
| Monthly | Update dependencies, test and deploy |

After changing the password, also restart both apps, because running copies keep the old one:

```sh
aws ecs update-service --cluster bulb-in --service customer --force-new-deployment --region ap-south-1
aws ecs update-service --cluster bulb-in --service factory --force-new-deployment --region ap-south-1
```

### Costs

You pay for these even with no customers: the load balancer, copies of both
apps, database (double with a standby), signing key and public addresses. AWS IoT, email, logs and
downloads grow with use. Work out your figure with the
[AWS calculator](https://calculator.aws/), and set a budget alert before deploying.

### Delete a trial

This destroys all its data, and **its bulbs can never be used again**:

1. Set `deletion_protection = false` in the `.tfvars` file and run `./deploy.sh india`.
2. Run:

   ```sh
   export TF_VAR_image_tag=x TF_VAR_bulb_ca_pem=x TF_VAR_api_csr_pem=x
   terraform destroy -var-file=envs/india.tfvars
   aws ssm delete-parameters --region ap-south-1 \
     --names /bulb-in/ca-certificate /bulb-in/iot-request
   ```

   The last command matters if you deploy again under the same name. Otherwise the
   new deployment would reuse certificates whose keys are gone.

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
2. Run `./deploy.sh eu`. It creates a separate signing key, so a problem in one
   region does not affect the others.
3. Create the first admin for that region and repeat the check.

An account belongs to one region. A bulb taken abroad still works, only slower.

## Limits

- No web firewall. The apps limit attempts themselves, but consider AWS WAF when you grow.
- Alarms do not watch the connection to AWS IoT. Point an outside uptime monitor at `/healthz`.
- One copy of the factory app runs. If it fails, AWS starts another, and staff wait a minute or so.
- Both apps use the same database login, so a break-in at the customer app could
  still change bulb records there.
- Deployment runs from your computer. For a team, move it to a pipeline.

## Tests

These need no AWS account:

```sh
terraform init -backend=false
terraform validate
terraform test
```
