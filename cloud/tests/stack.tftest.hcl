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
  target          = aws_ecr_repository.api
  override_during = plan
  values          = { repository_url = "123456789012.dkr.ecr.ap-south-1.amazonaws.com/bulb-in-api" }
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
  name         = "bulb-in"
  region       = "ap-south-1"
  zone         = "example.com"
  app_host     = "app.in.example.com"
  mqtt_host    = "mqtt.in.example.com"
  alarm_email  = "ops@example.com"
  image_tag    = "abc123"
  bulb_ca_pem  = "test"
  api_cert_pem = "API CERT"
}

run "stack" {
  command = plan

  # Everything except email DNS records: mocks cannot supply the DKIM tokens.
  plan_options {
    target = [
      aws_ecs_service.api, aws_appautoscaling_policy.api, aws_lb_listener.http,
      aws_iot_ca_certificate.bulbs, aws_iot_domain_configuration.mqtt,
      aws_s3_bucket_public_access_block.main, aws_s3_bucket_policy.firmware,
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
    condition     = !strcontains(aws_ecs_task_definition.api.container_definitions, "PRIVATE KEY") && length(jsondecode(aws_ecs_task_definition.api.container_definitions)[0].secrets) == 2
    error_message = "Secrets must come from Secrets Manager"
  }
  assert {
    condition     = alltrue([for b in aws_s3_bucket_public_access_block.main : b.block_public_policy && b.restrict_public_buckets])
    error_message = "Buckets must not be public"
  }
}

run "rejects_a_bad_name" {
  command = plan
  variables {
    name = "Bad_Name"
  }
  expect_failures = [var.name]
}
