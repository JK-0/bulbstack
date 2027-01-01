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
  api_port = 8000
  iot_arn  = "arn:aws:iot:${var.region}:${local.account}"
}
