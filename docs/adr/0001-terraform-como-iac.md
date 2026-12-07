# ADR 0001: Terraform como infraestrutura como código

- **Status:** Substituída pela [0009](0009-sam-no-lugar-do-terraform.md)
- **Data:** 2026-12-04

## Contexto

A plataforma será provisionada na AWS e precisa ser reproduzível, revisável por PR e destruível para controlar custo (conta Free Tier com créditos). O projeto também serve de portfólio de engenharia de dados.

## Decisão

Usar **Terraform** para toda a infraestrutura.

- State remoto em S3 com lockfile nativo, criado por um módulo de bootstrap separado (`infra/bootstrap`).
- Módulos reutilizáveis em `infra/modules` e um ambiente `dev` em `infra/envs/dev`, com estrutura pronta para `prod`.
- Validação no pre-commit (`terraform fmt`, depois `validate` e `tflint`) e `plan` no CI.
- Nada é criado manualmente no console.

## Alternativas consideradas

- **AWS CDK (Python):** mesma linguagem do pipeline, mas exige Node.js e gera CloudFormation por baixo.
- **CloudFormation / SAM:** nativo da AWS e sem dependências externas, porém mais verboso e menos valorizado como diferencial.

## Consequências

- Terraform ainda precisa ser instalado na máquina de desenvolvimento e no CI.
- O state passa a ser um recurso crítico: bucket versionado, criptografado e fora do `destroy` da plataforma.
- Há um passo extra de bootstrap antes de qualquer `terraform apply` do ambiente.
