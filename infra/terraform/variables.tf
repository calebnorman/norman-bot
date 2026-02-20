variable "aws_profile" {
  description = "AWS CLI profile name (supports SSO profiles from AWS Identity Center)"
  type        = string
  default     = null
}

variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "prod"
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "normanos"
}

variable "dynamodb_table_name" {
  description = "DynamoDB table name for user context"
  type        = string
  default     = "FamilyContext"
}

variable "ecr_repository_name" {
  description = "ECR repository name"
  type        = string
  default     = "normanos"
}

variable "apprunner_cpu" {
  description = "App Runner instance CPU (1024 = 1 vCPU)"
  type        = string
  default     = "1024"
}

variable "apprunner_memory" {
  description = "App Runner instance memory (2048 = 2 GB)"
  type        = string
  default     = "2048"
}

variable "apprunner_min_instances" {
  description = "Minimum number of App Runner instances"
  type        = number
  default     = 1
}

variable "apprunner_max_instances" {
  description = "Maximum number of App Runner instances"
  type        = number
  default     = 3
}

variable "ssm_prefix" {
  description = "SSM Parameter Store prefix for secrets"
  type        = string
  default     = "/normanos/prod"
}

variable "telegram_bot_token" {
  description = "Telegram Bot Token (stored in SSM as SecureString)"
  type        = string
  sensitive   = true
}

variable "telegram_secret_token" {
  description = "Telegram Webhook Secret Token"
  type        = string
  sensitive   = true
}

variable "google_credentials_json" {
  description = "Google Service Account JSON (optional)"
  type        = string
  sensitive   = true
  default     = ""
}

variable "todoist_api_token" {
  description = "Todoist API Token (optional)"
  type        = string
  sensitive   = true
  default     = ""
}
