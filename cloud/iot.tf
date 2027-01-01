# The broker. Bulbs register themselves the first time they connect, because AWS
# IoT trusts the authority that signed their certificates.

# That authority's key. AWS never shows it to anyone: the factory app can only
# ask for signatures. Losing it means no new bulbs, so deletion takes 30 days.
resource "aws_kms_key" "ca" {
  description              = "${var.name} bulb certificate authority"
  key_usage                = "SIGN_VERIFY"
  customer_master_key_spec = "ECC_NIST_P256"
  deletion_window_in_days  = 30
}

resource "aws_iot_policy" "bulb" {
  name = "${var.name}-bulb"

  # The same rules as local/broker/acl: a bulb can only use its own name and topics.
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "iot:Connect"
        Resource = "${local.iot_arn}:client/$${iot:Certificate.Subject.CommonName}"
      },
      {
        Effect = "Allow"
        Action = ["iot:Publish", "iot:RetainPublish"]
        Resource = [for t in ["state", "online"] :
        "${local.iot_arn}:topic/bulbs/$${iot:Certificate.Subject.CommonName}/${t}"]
      },
      {
        Effect = "Allow"
        Action = "iot:Subscribe"
        Resource = [for t in ["cmd", "ota"] :
        "${local.iot_arn}:topicfilter/bulbs/$${iot:Certificate.Subject.CommonName}/${t}"]
      },
      {
        Effect = "Allow"
        Action = "iot:Receive"
        Resource = [for t in ["cmd", "ota"] :
        "${local.iot_arn}:topic/bulbs/$${iot:Certificate.Subject.CommonName}/${t}"]
      },
    ]
  })
}

resource "aws_iam_role" "provisioning" {
  name = "${var.name}-iot-provisioning"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "iot.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "provisioning" {
  role       = aws_iam_role.provisioning.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSIoTThingsRegistration"
}

resource "aws_iot_ca_certificate" "bulbs" {
  active                  = true
  allow_auto_registration = true
  ca_certificate_pem      = var.bulb_ca_pem
  certificate_mode        = "SNI_ONLY"

  registration_config {
    role_arn = aws_iam_role.provisioning.arn
    template_body = jsonencode({
      Parameters = {
        "AWS::IoT::Certificate::CommonName" = { Type = "String" }
        "AWS::IoT::Certificate::Id"         = { Type = "String" }
      }
      Resources = {
        thing = {
          Type       = "AWS::IoT::Thing"
          Properties = { ThingName = { Ref = "AWS::IoT::Certificate::CommonName" } }
        }
        certificate = {
          Type = "AWS::IoT::Certificate"
          Properties = {
            CertificateId = { Ref = "AWS::IoT::Certificate::Id" }
            Status        = "ACTIVE"
          }
        }
        policy = {
          Type       = "AWS::IoT::Policy"
          Properties = { PolicyName = aws_iot_policy.bulb.name }
        }
      }
    })
  }

  depends_on = [aws_iam_role_policy_attachment.provisioning]
}

# The customer app's own identity. Its key is made by deploy.sh

resource "aws_iot_certificate" "api" {
  active = true
  csr    = var.api_csr_pem
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_iot_policy" "api" {
  name = "${var.name}-api"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "iot:Connect", Resource = "${local.iot_arn}:client/api-*" },
      {
        Effect   = "Allow"
        Action   = ["iot:Publish", "iot:RetainPublish"]
        Resource = [for t in ["cmd", "ota"] : "${local.iot_arn}:topic/bulbs/*/${t}"]
      },
      {
        Effect   = "Allow"
        Action   = "iot:Subscribe"
        Resource = [for t in ["state", "online"] : "${local.iot_arn}:topicfilter/bulbs/+/${t}"]
      },
      {
        Effect   = "Allow"
        Action   = "iot:Receive"
        Resource = [for t in ["state", "online"] : "${local.iot_arn}:topic/bulbs/*/${t}"]
      },
    ]
  })
}

resource "aws_iot_policy_attachment" "api" {
  policy = aws_iot_policy.api.name
  target = aws_iot_certificate.api.arn
}

# Your own name for the broker, so bulbs are not tied to AWS for life.

data "aws_iot_endpoint" "main" {
  endpoint_type = "iot:Data-ATS"
}

resource "aws_iot_domain_configuration" "mqtt" {
  name                    = "${var.name}-mqtt"
  domain_name             = var.mqtt_host
  service_type            = "DATA"
  server_certificate_arns = [aws_acm_certificate_validation.main["mqtt"].certificate_arn]
}
