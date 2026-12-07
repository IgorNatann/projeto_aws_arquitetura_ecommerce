# Acesso do GitHub Actions a AWS por OIDC: sem chaves de acesso de longa duracao.
# Duas roles, com escopos diferentes:
#   - plan:   qualquer PR do repositorio; leitura da conta + state (lock incluso).
#   - deploy: so jobs no environment "dev" do GitHub (com aprovacao manual
#             configurada no repositorio); aplica e destroi o ambiente.

# Sem thumbprint: a AWS valida o certificado do GitHub pela propria cadeia de confianca.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_plan_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "repo:${var.github_repository}:pull_request",
        "repo:${var.github_repository}:ref:refs/heads/main",
      ]
    }
  }
}

data "aws_iam_policy_document" "github_deploy_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repository}:environment:dev"]
    }
  }
}

# State: leitura e escrita do state e do lockfile (o plan tambem trava o state).
data "aws_iam_policy_document" "state_access" {
  statement {
    sid       = "ListState"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }

  statement {
    sid       = "ReadWriteState"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/envs/*"]
  }
}

resource "aws_iam_role" "github_plan" {
  name                 = "${var.project}-github-plan"
  description          = "GitHub Actions: terraform plan em pull requests"
  assume_role_policy   = data.aws_iam_policy_document.github_plan_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "github_plan_read" {
  role       = aws_iam_role.github_plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

resource "aws_iam_role_policy" "github_plan_state" {
  name   = "terraform-state"
  role   = aws_iam_role.github_plan.id
  policy = data.aws_iam_policy_document.state_access.json
}

resource "aws_iam_role" "github_deploy" {
  name                 = "${var.project}-github-deploy"
  description          = "GitHub Actions: terraform apply/destroy no environment dev"
  assume_role_policy   = data.aws_iam_policy_document.github_deploy_trust.json
  max_session_duration = 3600
}

# Terraform cria IAM, VPC, RDS, Lambda etc.: um escopo menor que admin seria uma
# lista enorme e fragil. O risco e contido pela trust policy (so o environment dev,
# que exige aprovacao manual no GitHub) e pela sessao de 1 hora.
resource "aws_iam_role_policy_attachment" "github_deploy_admin" {
  role       = aws_iam_role.github_deploy.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

# Guardrail do Free plan (ADR 0006): nega as acoes que convertem a conta para o
# plano pago, mesmo com AdministratorAccess. A policy e criada pela CLI
# (infra/iam/free-plan-guardrail.json) e so e referenciada aqui.
data "aws_iam_policy" "free_plan_guardrail" {
  name = "ecom-dp-free-plan-guardrail"
}

resource "aws_iam_role_policy_attachment" "github_deploy_guardrail" {
  role       = aws_iam_role.github_deploy.name
  policy_arn = data.aws_iam_policy.free_plan_guardrail.arn
}
