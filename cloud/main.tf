data "aws_caller_identity" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
  filter {
    name   = "opt-in-status"
    values = ["opt-in-not-required"]
  }
}

locals {
  account  = data.aws_caller_identity.current.account_id
  zones    = slice(data.aws_availability_zones.available.names, 0, 2)
  app_port = 8000
  apps     = toset(["customer", "factory"])
  app_hosts = {
    customer = var.customer_host
    factory  = var.factory_host
  }
  iot_arn = "arn:aws:iot:${var.region}:${local.account}"
}
