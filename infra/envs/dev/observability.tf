# Fase 8 - Observabilidade: alarmes, notificacao por e-mail, dashboard e budget.
# Logs: cada Lambda e o Step Functions tem log group com retencao (var.log_retention_days).

locals {
  pipeline_functions = {
    oltp_loader = module.oltp_loader.function_name
    extractor   = module.extractor.function_name
    silver      = module.silver.function_name
    gold        = module.gold.function_name
  }
  alarm_actions = [aws_sns_topic.alerts.arn]
}

# --- Notificacao ---------------------------------------------------------------

# A policy do topico substitui a padrao: libera a conta, o CloudWatch e o Budgets.
data "aws_iam_policy_document" "alerts_topic" {
  statement {
    sid       = "AccountOwner"
    actions   = ["sns:Publish", "sns:Subscribe", "sns:GetTopicAttributes", "sns:SetTopicAttributes"]
    resources = [aws_sns_topic.alerts.arn]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${local.account_id}:root"]
    }
  }

  statement {
    sid       = "AwsServicesPublish"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com", "budgets.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }
}

resource "aws_sns_topic_policy" "alerts" {
  arn    = aws_sns_topic.alerts.arn
  policy = data.aws_iam_policy_document.alerts_topic.json
}

# O e-mail vem de terraform.tfvars (ignorado pelo git). A AWS envia um e-mail de
# confirmacao: a assinatura so passa a valer depois do clique no link.
resource "aws_sns_topic_subscription" "email" {
  count = var.alert_email == null ? 0 : 1

  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# --- Alarmes -------------------------------------------------------------------

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  for_each = local.pipeline_functions

  alarm_name          = "${each.value}-errors"
  alarm_description   = "A Lambda ${each.value} terminou com erro"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = each.value }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
  ok_actions          = local.alarm_actions
}

resource "aws_cloudwatch_metric_alarm" "pipeline_failed" {
  for_each = toset(["ExecutionsFailed", "ExecutionsTimedOut", "ExecutionsAborted"])

  alarm_name          = "${local.state_machine_name}-${lower(each.key)}"
  alarm_description   = "Execucao do pipeline com status ${each.key}"
  namespace           = "AWS/States"
  metric_name         = each.key
  dimensions          = { StateMachineArn = aws_sfn_state_machine.pipeline.arn }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
}

# Publicada pela Silver via Embedded Metric Format (src/pipeline/metrics.py).
resource "aws_cloudwatch_metric_alarm" "data_quality_failed" {
  alarm_name          = "${local.name_prefix}-data-quality-failed"
  alarm_description   = "A Silver reprovou a Data Quality (quarentena acima do limite). Ver s3://<silver>/_dq/reports/"
  namespace           = "EcomDataPlatform"
  metric_name         = "DQFailed"
  dimensions          = { Layer = "silver" }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = local.alarm_actions
}

# --- Dashboard -----------------------------------------------------------------

resource "aws_cloudwatch_dashboard" "pipeline" {
  dashboard_name = local.name_prefix

  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title   = "Execucoes do pipeline"
          region  = var.region
          stat    = "Sum"
          period  = 3600
          view    = "timeSeries"
          metrics = [for m in ["ExecutionsSucceeded", "ExecutionsFailed", "ExecutionsTimedOut"] : ["AWS/States", m, "StateMachineArn", aws_sfn_state_machine.pipeline.arn]]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title  = "Erros e duracao das Lambdas"
          region = var.region
          period = 3600
          view   = "timeSeries"
          metrics = concat(
            [for f in values(local.pipeline_functions) : ["AWS/Lambda", "Errors", "FunctionName", f, { stat = "Sum" }]],
            [for f in values(local.pipeline_functions) : ["AWS/Lambda", "Duration", "FunctionName", f, { stat = "Maximum", yAxis = "right" }]],
          )
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title   = "Data Quality: linhas em quarentena por entidade"
          region  = var.region
          stat    = "Sum"
          period  = 3600
          view    = "bar"
          metrics = [for e in local.silver_entities : ["EcomDataPlatform", "RowsQuarantined", "Layer", "silver", "Entity", e]]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title   = "Gold: linhas gravadas por tabela"
          region  = var.region
          stat    = "Maximum"
          period  = 3600
          view    = "bar"
          metrics = [for t in keys(local.contracts.gold.tables) : ["EcomDataPlatform", "RowsWritten", "Layer", "gold", "Table", t]]
        }
      },
    ]
  })
}

# --- Custo ---------------------------------------------------------------------

resource "aws_budgets_budget" "monthly" {
  name         = "${local.name_prefix}-mensal"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = {
      ACTUAL     = 80
      FORECASTED = 100
    }

    content {
      notification_type          = notification.key
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      subscriber_sns_topic_arns  = [aws_sns_topic.alerts.arn]
      subscriber_email_addresses = var.alert_email == null ? [] : [var.alert_email]
    }
  }

  depends_on = [aws_sns_topic_policy.alerts]
}
