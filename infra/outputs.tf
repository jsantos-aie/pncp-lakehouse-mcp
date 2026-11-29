output "s3_bucket_name" {
  value = aws_s3_bucket.lakehouse.bucket
}

output "athena_workgroup_name" {
  value = aws_athena_workgroup.mcp_readonly.name
}

output "github_actions_role_arn" {
  description = "Salve este ARN como secret AWS_ROLE_ARN no GitHub"
  value       = aws_iam_role.github_extractor.arn
}

output "mcp_readonly_policy_arn" {
  value = aws_iam_policy.mcp_readonly.arn
}

output "mcp_readonly_role_arn" {
  description = "Use este ARN no ~/.aws/config em um profile com role_arn"
  value       = aws_iam_role.mcp_readonly.arn
}
