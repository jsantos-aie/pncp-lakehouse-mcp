locals {
  silver_glue_arn = "arn:aws:glue:${var.aws_region}:${data.aws_caller_identity.current.account_id}"
}

resource "aws_iam_role_policy" "github_actions_silver_iceberg" {
  name = "pncp-github-actions-silver-iceberg"
  role = aws_iam_role.github_extractor.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListarBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:GetBucketLocation"]
        Resource = aws_s3_bucket.lakehouse.arn
      },
      {
        Sid      = "LerRaw"
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.lakehouse.arn}/raw/*"
      },
      {
        Sid    = "EscreverSilverEResultados"
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"]
        Resource = [
          "${aws_s3_bucket.lakehouse.arn}/silver/*",
          "${aws_s3_bucket.lakehouse.arn}/athena-results/etl/*"
        ]
      },
      {
        Sid      = "AthenaSoNoWorkgroupEtl"
        Effect   = "Allow"
        Action   = ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults", "athena:StopQueryExecution", "athena:GetWorkGroup"]
        Resource = aws_athena_workgroup.etl.arn
      },
      {
        Sid    = "GlueSoNoLakehouse"
        Effect = "Allow"
        Action = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:CreateTable", "glue:UpdateTable", "glue:GetPartitions"]
        Resource = [
          "${local.silver_glue_arn}:catalog",
          "${local.silver_glue_arn}:database/${var.glue_database_name}",
          "${local.silver_glue_arn}:table/${var.glue_database_name}/*"
        ]
      }
    ]
  })
}

resource "aws_iam_role_policy" "mcp_readonly_silver" {
  name = "pncp-mcp-readonly-silver"
  role = aws_iam_role.mcp_readonly.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.lakehouse.arn}/silver/*"
      }
    ]
  })
}
