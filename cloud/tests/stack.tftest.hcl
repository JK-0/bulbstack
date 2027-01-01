# Checks the configuration without an AWS account: terraform test

mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-south-1a", "ap-south-1b", "ap-south-1c"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_iot_endpoint" {
    defaults = { endpoint_address = "example-ats.iot.ap-south-1.amazonaws.com" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

# Values AWS would only return after creating things, which a check below reads
override_resource {
  target          = aws_iot_certificate.api
  override_during = plan
  values          = { certificate_pem = "CERTIFICATE" }
}
override_resource {
  target          = aws_kms_key.ca
  override_during = plan
  values          = { arn = "arn:aws:kms:ap-south-1:123456789012:key/test" }
}
override_resource {
  target          = aws_ecr_repository.app
  override_during = plan
  values          = { repository_url = "123456789012.dkr.ecr.ap-south-1.amazonaws.com/bulb-in" }
}
override_resource {
  target          = aws_db_instance.main
  override_during = plan
  values          = { endpoint = "db.example:5432" }
}
override_resource {
  target          = aws_secretsmanager_secret.db_password
  override_during = plan
  values          = { arn = "arn:aws:secretsmanager:ap-south-1:123456789012:secret:db", id = "db" }
}
override_resource {
  target          = aws_secretsmanager_secret.api_key
  override_during = plan
  values          = { arn = "arn:aws:secretsmanager:ap-south-1:123456789012:secret:key", id = "key" }
}

mock_provider "random" {}

variables {
  name                  = "bulb-in"
  region                = "ap-south-1"
  zone                  = "example.com"
  customer_host         = "app.in.example.com"
  factory_host          = "factory.in.example.com"
  factory_allowed_cidrs = ["203.0.113.7/32"]
  mqtt_host             = "mqtt.in.example.com"
  alarm_email           = "ops@example.com"
  image_tag             = "abc123"
  bulb_ca_pem           = "test"
  api_csr_pem           = "test"
}

run "stack" {
  command = plan

  # Everything except email DNS records: mocks cannot supply the DKIM tokens.
  plan_options {
    target = [
      aws_ecs_service.app, aws_appautoscaling_policy.customer, aws_lb_listener.http,
      aws_lb_listener_rule.factory_refused, aws_lb_listener_certificate.factory,
      aws_iot_ca_certificate.bulbs, aws_iot_domain_configuration.mqtt,
      aws_s3_bucket_public_access_block.firmware, aws_s3_bucket_policy.firmware,
      aws_cloudwatch_metric_alarm.main,
    ]
  }

  assert {
    condition     = aws_db_instance.main.publicly_accessible != true && aws_db_instance.main.storage_encrypted && aws_db_instance.main.deletion_protection
    error_message = "The database must be private, encrypted and protected"
  }
  assert {
    condition     = length(aws_subnet.public[*].cidr_block) == 2 && length(setintersection(aws_subnet.public[*].cidr_block, aws_subnet.private[*].cidr_block)) == 0
    error_message = "Subnets must not overlap"
  }
  assert {
    condition = alltrue([for s in jsondecode(aws_iot_policy.bulb.policy).Statement :
    alltrue([for r in flatten([s.Resource]) : strcontains(r, "$${iot:Certificate.Subject.CommonName}") && !strcontains(r, "*")])])
    error_message = "A bulb must only reach its own topics"
  }
  assert {
    condition = alltrue([for app, want in { customer = ["MQTT_KEY", "PGPASSWORD"], factory = ["PGPASSWORD"] } :
    toset(jsondecode(aws_ecs_task_definition.app[app].container_definitions)[0].secrets[*].name) == toset(want)])
    error_message = "Each app must get only its own secrets"
  }
  assert {
    condition     = one([for c in aws_lb_listener_rule.factory.condition : c.source_ip if length(c.source_ip) > 0])[0].values == toset(["203.0.113.7/32"]) && aws_lb_listener_rule.factory.priority < aws_lb_listener_rule.factory_refused.priority
    error_message = "The factory app must open only from the allowed networks"
  }
  assert {
    condition     = aws_s3_bucket_public_access_block.firmware.block_public_policy && aws_s3_bucket_public_access_block.firmware.restrict_public_buckets
    error_message = "The firmware bucket must not be public"
  }
}

run "rejects_a_bad_name" {
  command = plan
  variables {
    name = "Bad_Name"
  }
  expect_failures = [var.name]
}
