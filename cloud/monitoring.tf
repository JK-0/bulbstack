resource "aws_sns_topic" "alarms" {
  name = "${var.name}-alarms"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

locals {
  app_alarms = merge([for app in local.apps : {
    "${app}-errors" = {
      about     = "The ${app} app returned more than 10 server errors in 5 minutes"
      namespace = "AWS/ApplicationELB", metric = "HTTPCode_Target_5XX_Count", statistic = "Sum"
      compare   = "GreaterThanThreshold", threshold = 10
      dimensions = {
        LoadBalancer = aws_lb.main.arn_suffix
        TargetGroup  = aws_lb_target_group.app[app].arn_suffix
      }
    }
    "${app}-down" = {
      about     = "No healthy copy of the ${app} app"
      namespace = "AWS/ApplicationELB", metric = "HealthyHostCount", statistic = "Minimum"
      compare   = "LessThanThreshold", threshold = 1
      dimensions = {
        LoadBalancer = aws_lb.main.arn_suffix
        TargetGroup  = aws_lb_target_group.app[app].arn_suffix
      }
    }
  }]...)
  db_alarms = {
    db-cpu = {
      about      = "Database CPU above 80%"
      namespace  = "AWS/RDS", metric = "CPUUtilization", statistic = "Average"
      compare    = "GreaterThanThreshold", threshold = 80
      dimensions = { DBInstanceIdentifier = aws_db_instance.main.identifier }
    }
    db-storage = {
      about      = "Less than 3 GB of database storage left"
      namespace  = "AWS/RDS", metric = "FreeStorageSpace", statistic = "Minimum"
      compare    = "LessThanThreshold", threshold = 3000000000
      dimensions = { DBInstanceIdentifier = aws_db_instance.main.identifier }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "main" {
  for_each            = merge(local.app_alarms, local.db_alarms)
  alarm_name          = "${var.name}-${each.key}"
  alarm_description   = each.value.about
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  statistic           = each.value.statistic
  comparison_operator = each.value.compare
  threshold           = each.value.threshold
  dimensions          = each.value.dimensions
  period              = 300
  evaluation_periods  = 1
  # No traffic means no error count. For the other alarms, silence is a problem.
  treat_missing_data = endswith(each.key, "-errors") ? "notBreaching" : "breaching"
  alarm_actions      = [aws_sns_topic.alarms.arn]
  ok_actions         = [aws_sns_topic.alarms.arn]
}
