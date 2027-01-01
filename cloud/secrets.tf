# Secret values never enter the Terraform state: the database password is
# "ephemeral", and deploy.sh uploads the broker key.

ephemeral "random_password" "db" {
  length  = 40
  special = false
}

resource "aws_secretsmanager_secret" "db_password" {
  name_prefix = "${var.name}-db-password-"
}

resource "aws_secretsmanager_secret_version" "db_password" {
  secret_id                = aws_secretsmanager_secret.db_password.id
  secret_string_wo         = ephemeral.random_password.db.result
  secret_string_wo_version = var.db_password_version
}

# Read back what was stored, so the database always gets the same value.
ephemeral "aws_secretsmanager_secret_version" "db_password" {
  secret_id = aws_secretsmanager_secret_version.db_password.secret_id
}

resource "aws_secretsmanager_secret" "api_key" {
  name_prefix = "${var.name}-iot-key-"
  description = "Private key of the customer app's AWS IoT certificate"
}
