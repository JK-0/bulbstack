output "app_url" {
  value = "https://${var.app_host}"
}

output "mqtt_host" {
  value = var.mqtt_host
}

output "region" {
  value = var.region
}

output "repository" {
  value = aws_ecr_repository.api.repository_url
}

output "api_key_secret" {
  value = aws_secretsmanager_secret.api_key.arn
}

output "firmware_bucket" {
  value = aws_s3_bucket.main["firmware"].id
}

output "firmware_url" {
  value = "https://${aws_cloudfront_distribution.firmware.domain_name}"
}

output "ops_bucket" {
  value = aws_s3_bucket.main["ops"].id
}

output "log_group" {
  value = aws_cloudwatch_log_group.api.name
}

# For manage.sh
output "task" {
  value = {
    cluster    = aws_ecs_cluster.main.name
    definition = aws_ecs_task_definition.api.family
    network    = "awsvpcConfiguration={subnets=[${join(",", aws_subnet.public[*].id)}],securityGroups=[${aws_security_group.api.id}],assignPublicIp=ENABLED}"
  }
}
