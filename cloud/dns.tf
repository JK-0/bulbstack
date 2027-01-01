data "aws_route53_zone" "main" {
  name = var.zone
}

locals {
  hosts = merge(local.app_hosts, { mqtt = var.mqtt_host })
}

resource "aws_acm_certificate" "main" {
  for_each          = local.hosts
  domain_name       = each.value
  validation_method = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "validation" {
  for_each        = local.hosts
  zone_id         = data.aws_route53_zone.main.zone_id
  name            = one(aws_acm_certificate.main[each.key].domain_validation_options).resource_record_name
  type            = one(aws_acm_certificate.main[each.key].domain_validation_options).resource_record_type
  records         = [one(aws_acm_certificate.main[each.key].domain_validation_options).resource_record_value]
  ttl             = 300
  allow_overwrite = true
}

resource "aws_acm_certificate_validation" "main" {
  for_each                = local.hosts
  certificate_arn         = aws_acm_certificate.main[each.key].arn
  validation_record_fqdns = [aws_route53_record.validation[each.key].fqdn]
}

resource "aws_route53_record" "app" {
  for_each = local.app_hosts
  zone_id  = data.aws_route53_zone.main.zone_id
  name     = each.value
  type     = "A"
  alias {
    name                   = aws_lb.main.dns_name
    zone_id                = aws_lb.main.zone_id
    evaluate_target_health = true
  }
}

resource "aws_route53_record" "mqtt" {
  zone_id = data.aws_route53_zone.main.zone_id
  name    = var.mqtt_host
  type    = "CNAME"
  ttl     = 300
  records = [data.aws_iot_endpoint.main.endpoint_address]
}

# Email is sent from no-reply@CUSTOMER_HOST. DKIM proves that it is really from you.

resource "aws_sesv2_email_identity" "main" {
  email_identity = var.customer_host
}

resource "aws_route53_record" "dkim" {
  count   = 3
  zone_id = data.aws_route53_zone.main.zone_id
  name    = "${aws_sesv2_email_identity.main.dkim_signing_attributes[0].tokens[count.index]}._domainkey.${var.customer_host}"
  type    = "CNAME"
  ttl     = 300
  records = ["${aws_sesv2_email_identity.main.dkim_signing_attributes[0].tokens[count.index]}.dkim.amazonses.com"]
}

resource "aws_route53_record" "dmarc" {
  zone_id = data.aws_route53_zone.main.zone_id
  name    = "_dmarc.${var.customer_host}"
  type    = "TXT"
  ttl     = 300
  records = ["v=DMARC1; p=quarantine"]
}
