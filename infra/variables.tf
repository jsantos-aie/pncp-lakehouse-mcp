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

variable "github_repo" {
  description = "Repositório GitHub autorizado via OIDC (org/repo)"
  type        = string
  default     = "jsantos-aie/pncp-lakehouse-mcp"
}

variable "athena_scan_limit_bytes" {
  description = "Limite máximo de bytes escaneados por query no Athena (100 MB)"
  type        = number
  default     = 104857600
}
