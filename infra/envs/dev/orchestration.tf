# Fase 6 - Orquestracao: Step Functions (Extract -> raw -> Bronze -> Silver -> [DQ] -> Gold) e
# EventBridge Scheduler. Falhas e reprovacao de Data Quality notificam o SNS.

resource "aws_sns_topic" "alerts" {
  name = "${local.name_prefix}-alerts"
  # Sem SSE: a chave gerenciada aws/sns nao permite que o CloudWatch publique
  # alarmes no topico; uma CMK custaria USD 1/mes. As mensagens nao tem dados sensiveis.
}

locals {
  state_machine_name = "${local.name_prefix}-pipeline"

  lambda_retry = [
    {
      ErrorEquals     = ["Lambda.ServiceException", "Lambda.AWSLambdaException", "Lambda.SdkClientException", "Lambda.TooManyRequestsException"]
      IntervalSeconds = 2
      MaxAttempts     = 3
      BackoffRate     = 2
    },
    {
      ErrorEquals     = ["States.ALL"]
      IntervalSeconds = 30
      MaxAttempts     = 1
      BackoffRate     = 1
    },
  ]
  catch_all = [{ ErrorEquals = ["States.ALL"], ResultPath = "$.error", Next = "NotificarFalha" }]

  pipeline_definition = {
    Comment        = "Pipeline medalhao: RDS -> raw -> Bronze (contrato) -> Silver (Data Quality) -> Gold"
    TimeoutSeconds = 3600
    StartAt        = "Extrair"
    States = {
      Extrair = {
        Type     = "Task"
        Comment  = "RDS -> raw/ (incremental). run_id = nome da execucao"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = module.extractor.function_arn
          Payload      = { "run_id.$" = "$$.Execution.Name" }
        }
        OutputPath = "$.Payload"
        Retry      = local.lambda_retry
        Catch      = local.catch_all
        Next       = "PromoverBronze"
      }
      PromoverBronze = {
        Type     = "Task"
        Comment  = "raw/ -> Bronze: so promove o que passa no contrato (tudo ou nada)"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = module.bronze.function_arn
          "Payload.$"  = "$"
        }
        OutputPath = "$.Payload"
        Retry      = local.lambda_retry
        Catch      = local.catch_all
        Next       = "Silver"
      }
      Silver = {
        Type     = "Task"
        Comment  = "Bronze -> Silver com Data Quality"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = module.silver.function_arn
          "Payload.$"  = "$"
        }
        OutputPath = "$.Payload"
        Retry      = local.lambda_retry
        Catch      = local.catch_all
        Next       = "AvaliarDataQuality"
      }
      AvaliarDataQuality = {
        Type    = "Choice"
        Choices = [{ Variable = "$.dq_status", StringEquals = "FAIL", Next = "NotificarFalhaDQ" }]
        Default = "Gold"
      }
      Gold = {
        Type     = "Task"
        Comment  = "Silver -> Gold (star schema)"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = module.gold.function_arn
          "Payload.$"  = "$"
        }
        OutputPath = "$.Payload"
        Retry      = local.lambda_retry
        Catch      = local.catch_all
        Next       = "Sucesso"
      }
      Sucesso = { Type = "Succeed" }
      NotificarFalhaDQ = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.alerts.arn
          Subject     = "[${local.name_prefix}] Data Quality reprovada"
          "Message.$" = "States.Format('Execucao {} reprovada na Data Quality (limite de quarentena {}). Relatorio: s3://{}/{}', $$.Execution.Name, $.max_quarantine_ratio, $.silver_bucket, $.report_key)"
        }
        ResultPath = null
        Next       = "FalhaDataQuality"
      }
      FalhaDataQuality = {
        Type  = "Fail"
        Error = "DataQualityFailed"
        Cause = "Quarentena acima do limite; a Gold nao foi atualizada"
      }
      NotificarFalha = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.alerts.arn
          Subject     = "[${local.name_prefix}] Falha no pipeline"
          "Message.$" = "States.Format('Execucao {} falhou: {} - {}', $$.Execution.Name, $.error.Error, $.error.Cause)"
        }
        ResultPath = null
        Next       = "Falha"
      }
      Falha = {
        Type  = "Fail"
        Error = "PipelineFailed"
      }
    }
  }
}

resource "aws_cloudwatch_log_group" "pipeline" {
  name              = "/aws/vendedlogs/states/${local.state_machine_name}"
  retention_in_days = var.log_retention_days
}

data "aws_iam_policy_document" "states_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }
}

data "aws_iam_policy_document" "pipeline" {
  statement {
    sid     = "InvokePipelineLambdas"
    actions = ["lambda:InvokeFunction"]
    resources = flatten([
      for arn in [module.extractor.function_arn, module.bronze.function_arn, module.silver.function_arn, module.gold.function_arn] :
      [arn, "${arn}:*"]
    ])
  }

  statement {
    sid       = "PublishAlerts"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }

  # Entrega de logs do Step Functions: a AWS exige Resource "*" nessas acoes.
  statement {
    sid = "DeliverLogs"
    actions = [
      "logs:CreateLogDelivery",
      "logs:GetLogDelivery",
      "logs:UpdateLogDelivery",
      "logs:DeleteLogDelivery",
      "logs:ListLogDeliveries",
      "logs:PutResourcePolicy",
      "logs:DescribeResourcePolicies",
      "logs:DescribeLogGroups",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role" "pipeline" {
  name               = "${local.state_machine_name}-sfn"
  assume_role_policy = data.aws_iam_policy_document.states_assume.json
}

resource "aws_iam_role_policy" "pipeline" {
  name   = "pipeline"
  role   = aws_iam_role.pipeline.id
  policy = data.aws_iam_policy_document.pipeline.json
}

resource "aws_sfn_state_machine" "pipeline" {
  name       = local.state_machine_name
  role_arn   = aws_iam_role.pipeline.arn
  definition = jsonencode(local.pipeline_definition)

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.pipeline.arn}:*"
    include_execution_data = false
    level                  = "ERROR"
  }

  depends_on = [aws_iam_role_policy.pipeline]
}

# Agendamento diario. Comeca desligado: o RDS pode estar parado para poupar creditos.
data "aws_iam_policy_document" "scheduler_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.account_id]
    }
  }
}

data "aws_iam_policy_document" "scheduler" {
  statement {
    sid       = "StartPipeline"
    actions   = ["states:StartExecution"]
    resources = [aws_sfn_state_machine.pipeline.arn]
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "${local.state_machine_name}-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_assume.json
}

resource "aws_iam_role_policy" "scheduler" {
  name   = "start-pipeline"
  role   = aws_iam_role.scheduler.id
  policy = data.aws_iam_policy_document.scheduler.json
}

resource "aws_scheduler_schedule" "pipeline" {
  name                         = "${local.state_machine_name}-daily"
  description                  = "Dispara o pipeline medalhao"
  schedule_expression          = var.pipeline_schedule
  schedule_expression_timezone = "America/Sao_Paulo"
  state                        = var.pipeline_schedule_enabled ? "ENABLED" : "DISABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_sfn_state_machine.pipeline.arn
    role_arn = aws_iam_role.scheduler.arn
    input    = jsonencode({})

    retry_policy {
      maximum_retry_attempts       = 2
      maximum_event_age_in_seconds = 3600
    }
  }
}
