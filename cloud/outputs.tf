output "customer_url" {
  value = "https://${var.customer_host}"
}

output "factory_url" {
  value = "https://${var.factory_host}"
}

output "firmware_bucket" {
  value = aws_s3_bucket.firmware.id
}

output "firmware_url" {
  value = "https://${aws_cloudfront_distribution.firmware.domain_name}"
}

# For deploy.sh and manage.sh

output "name" {
  value = var.name
}

output "region" {
  value = var.region
}

output "repositories" {
  value = { for app, r in aws_ecr_repository.app : app => r.repository_url }
}

output "api_key_secret" {
  value = aws_secretsmanager_secret.api_key.arn
}

output "ca_key" {
  value = aws_kms_key.ca.arn
}

output "network" {
  value = "awsvpcConfiguration={subnets=[${join(",", aws_subnet.public[*].id)}],securityGroups=[${aws_security_group.app.id}],assignPublicIp=ENABLED}"
}
