output "ecr_repository_url" {
  description = "ECR repository URL for docker push"
  value       = aws_ecr_repository.familyos.repository_url
}

output "apprunner_service_url" {
  description = "App Runner service URL (set as TELEGRAM_WEBHOOK_URL + /webhook)"
  value       = "https://${aws_apprunner_service.familyos.service_url}"
}

output "apprunner_service_arn" {
  description = "App Runner service ARN"
  value       = aws_apprunner_service.familyos.arn
}

output "apprunner_service_id" {
  description = "App Runner service ID"
  value       = aws_apprunner_service.familyos.service_id
}

output "dynamodb_table_name" {
  description = "DynamoDB table name"
  value       = aws_dynamodb_table.family_context.name
}

output "dynamodb_table_arn" {
  description = "DynamoDB table ARN"
  value       = aws_dynamodb_table.family_context.arn
}

output "instance_role_arn" {
  description = "App Runner instance IAM role ARN"
  value       = aws_iam_role.apprunner_instance.arn
}

output "webhook_url" {
  description = "Full Telegram webhook URL to register"
  value       = "https://${aws_apprunner_service.familyos.service_url}/webhook"
}

output "telegram_set_webhook_command" {
  description = "curl command to register the Telegram webhook (fill in bot token)"
  value       = <<-EOT
    curl -X POST "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
      -H "Content-Type: application/json" \
      -d '{"url":"https://${aws_apprunner_service.familyos.service_url}/webhook","secret_token":"<SECRET_TOKEN>"}'
  EOT
}
