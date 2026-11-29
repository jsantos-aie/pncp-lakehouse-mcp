variable "aws_region" {
  description = "Região AWS do Lakehouse"
  type        = string
  default     = "us-east-2"
}

variable "bucket_name" {
  description = "Nome do bucket S3 do Lakehouse"
  type        = string
  default     = "pncp-lakehouse-jsantos"
}

variable "glue_database_name" {
  description = "Nome do database no AWS Glue"
  type        = string
  default     = "pncp_lakehouse"
}

variable "github_oidc_sub" {
  description = "Claim sub exato do token OIDC do GitHub Actions"
  type        = string
  default     = "repo:jsantos-aie@362536041/pncp-lakehouse-mcp@1476236117:ref:refs/heads/main"
}

variable "mcp_iam_user" {
  description = "Usuario IAM local autorizado a assumir a role pncp-mcp-readonly"
  type        = string
  default     = "claude-code"
}

variable "athena_scan_limit_bytes" {
  description = "Limite máximo de bytes escaneados por query no Athena (100 MB)"
  type        = number
  default     = 104857600
}
