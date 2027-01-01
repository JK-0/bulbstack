# Two containers from one code base: "customer" for the people who buy bulbs, and
# "factory" for the staff who register them.

resource "aws_ecr_repository" "app" {
  for_each             = local.apps
  name                 = "${var.name}-${each.key}"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = !var.deletion_protection
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  for_each   = aws_ecr_repository.app
  repository = each.value.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 20 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 20 }
      action       = { type = "expire" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "app" {
  for_each          = local.apps
  name              = "/${var.name}/${each.key}"
  retention_in_days = 30
}

# Permissions

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Used by AWS to start the containers
resource "aws_iam_role" "execution" {
  for_each           = local.apps
  name               = "${var.name}-${each.key}-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  for_each   = local.apps
  role       = aws_iam_role.execution[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution" {
  for_each = local.apps
  name     = "read-secrets"
  role     = aws_iam_role.execution[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = values(local.secrets[each.key])
    }]
  })
}

# Used by our code. Only the factory app can sign certificates and block bulbs.
resource "aws_iam_role" "task" {
  for_each           = local.apps
  name               = "${var.name}-${each.key}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy" "email" {
  for_each = local.apps
  name     = "email"
  role     = aws_iam_role.task[each.key].id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "ses:SendEmail", Resource = aws_sesv2_email_identity.main.arn }]
  })
}

resource "aws_iam_role_policy" "factory" {
  name = "register-and-block-bulbs"
  role = aws_iam_role.task["factory"].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["kms:Sign", "kms:GetPublicKey"], Resource = aws_kms_key.ca.arn },
      { Effect = "Allow", Action = ["iot:DescribeCertificate", "iot:UpdateCertificate"], Resource = "${local.iot_arn}:cert/*" },
      # AWS offers no way to limit this one to certain certificates.
      { Effect = "Allow", Action = "iot:RegisterCertificateWithoutCA", Resource = "*" },
    ]
  })
}

# Containers

locals {
  common_environment = {
    DATABASE_URL = "postgresql://bulb@${aws_db_instance.main.endpoint}/bulb?sslmode=verify-full&sslrootcert=/srv/rds-ca.pem"
    SES_REGION   = var.region
    MAIL_FROM    = "Smart Bulb <no-reply@${var.customer_host}>"
    # Visitor addresses are believed only when they come from the load balancer.
    FORWARDED_ALLOW_IPS = var.vpc_cidr
  }

  environment = {
    customer = merge(local.common_environment, {
      PUBLIC_URL = "https://${var.customer_host}"
      MQTT_HOST  = data.aws_iot_endpoint.main.endpoint_address
      MQTT_PORT  = "8883"
      MQTT_CERT  = nonsensitive(aws_iot_certificate.api.certificate_pem)
    })
    factory = merge(local.common_environment, {
      PUBLIC_URL       = "https://${var.factory_host}"
      CUSTOMER_URL     = "https://${var.customer_host}"
      MQTT_PUBLIC_HOST = var.mqtt_host
      CA_KMS_KEY       = aws_kms_key.ca.arn
      CA_CERT          = var.bulb_ca_pem
      AWS_REGION       = var.region
      IOT_REGION       = var.region
      BROKER_CA_FILE   = "/srv/aws-root-ca.pem"
    })
  }

  secrets = {
    customer = {
      PGPASSWORD = aws_secretsmanager_secret.db_password.arn
      MQTT_KEY   = aws_secretsmanager_secret.api_key.arn
    }
    factory = {
      PGPASSWORD = aws_secretsmanager_secret.db_password.arn
    }
  }
}

resource "aws_ecs_cluster" "main" {
  name = var.name
}

resource "aws_ecs_task_definition" "app" {
  for_each                 = local.apps
  family                   = "${var.name}-${each.key}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.app_cpu
  memory                   = var.app_memory
  execution_role_arn       = aws_iam_role.execution[each.key].arn
  task_role_arn            = aws_iam_role.task[each.key].arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([{
    name         = "app"
    image        = "${aws_ecr_repository.app[each.key].repository_url}:${var.image_tag}"
    essential    = true
    portMappings = [{ containerPort = local.app_port }]
    environment  = [for k, v in local.environment[each.key] : { name = k, value = v }]
    secrets      = [for k, v in local.secrets[each.key] : { name = k, valueFrom = v }]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app[each.key].name
        awslogs-region        = var.region
        awslogs-stream-prefix = "app"
      }
    }
  }])
}

resource "aws_ecs_service" "app" {
  for_each                          = local.apps
  name                              = each.key
  cluster                           = aws_ecs_cluster.main.id
  task_definition                   = aws_ecs_task_definition.app[each.key].arn
  desired_count                     = each.key == "customer" ? var.customer_min_tasks : 1
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60
  wait_for_steady_state             = true

  # A release that does not become healthy is undone by itself.
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.app[each.key].arn
    container_name   = "app"
    container_port   = local.app_port
  }

  lifecycle {
    ignore_changes = [desired_count] # owned by autoscaling
  }

  depends_on = [
    aws_lb_listener.https,
    aws_lb_listener_rule.factory,
    aws_iam_role_policy.execution,
    aws_iam_role_policy.factory,
    aws_iam_role_policy_attachment.execution,
    aws_iot_policy_attachment.api,
    aws_route_table_association.public,
  ]
}

resource "aws_appautoscaling_target" "customer" {
  service_namespace  = "ecs"
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.app["customer"].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  min_capacity       = var.customer_min_tasks
  max_capacity       = var.customer_max_tasks
}

resource "aws_appautoscaling_policy" "customer" {
  name               = "cpu"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.customer.service_namespace
  resource_id        = aws_appautoscaling_target.customer.resource_id
  scalable_dimension = aws_appautoscaling_target.customer.scalable_dimension
  target_tracking_scaling_policy_configuration {
    target_value = 60
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
  }
}

# Load balancer

resource "aws_lb" "main" {
  name                       = var.name
  load_balancer_type         = "application"
  subnets                    = aws_subnet.public[*].id
  security_groups            = [aws_security_group.alb.id]
  drop_invalid_header_fields = true
  enable_deletion_protection = var.deletion_protection
  depends_on                 = [aws_internet_gateway.main]
}

resource "aws_lb_target_group" "app" {
  for_each             = local.apps
  name                 = "${var.name}-${each.key}"
  vpc_id               = aws_vpc.main.id
  target_type          = "ip"
  protocol             = "HTTP"
  port                 = local.app_port
  deregistration_delay = 30

  # Not /healthz: that fails when AWS IoT or the database is down, and
  # restarting the app would not help.
  health_check {
    path                = "/"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.main.arn
  protocol          = "HTTPS"
  port              = 443
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = aws_acm_certificate_validation.main["customer"].certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app["customer"].arn
  }
}

resource "aws_lb_listener_certificate" "factory" {
  listener_arn    = aws_lb_listener.https.arn
  certificate_arn = aws_acm_certificate_validation.main["factory"].certificate_arn
}

# The factory app opens only from the allowed networks. Everyone else gets 403.
resource "aws_lb_listener_rule" "factory" {
  listener_arn = aws_lb_listener.https.arn
  priority     = 10
  condition {
    host_header {
      values = [var.factory_host]
    }
  }
  condition {
    source_ip {
      values = var.factory_allowed_cidrs
    }
  }
  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app["factory"].arn
  }
}

resource "aws_lb_listener_rule" "factory_refused" {
  listener_arn = aws_lb_listener.https.arn
  priority     = 20
  condition {
    host_header {
      values = [var.factory_host]
    }
  }
  action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Not available from this network"
      status_code  = "403"
    }
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  protocol          = "HTTP"
  port              = 80
  default_action {
    type = "redirect"
    redirect {
      protocol    = "HTTPS"
      port        = "443"
      status_code = "HTTP_301"
    }
  }
}
