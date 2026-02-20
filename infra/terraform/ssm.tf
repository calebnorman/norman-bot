resource "aws_ssm_parameter" "telegram_bot_token" {
  name  = "${var.ssm_prefix}/telegram-bot-token"
  type  = "SecureString"
  value = var.telegram_bot_token

  tags = {
    Name = "${local.name_prefix}-telegram-bot-token"
  }

  lifecycle {
    ignore_changes = [value]
  }
}

resource "aws_ssm_parameter" "telegram_secret_token" {
  name  = "${var.ssm_prefix}/telegram-secret-token"
  type  = "SecureString"
  value = var.telegram_secret_token

  tags = {
    Name = "${local.name_prefix}-telegram-secret-token"
  }

  lifecycle {
    ignore_changes = [value]
  }
}

resource "aws_ssm_parameter" "google_credentials_json" {
  count = var.google_credentials_json != "" ? 1 : 0

  name  = "${var.ssm_prefix}/google-credentials-json"
  type  = "SecureString"
  value = var.google_credentials_json

  tags = {
    Name = "${local.name_prefix}-google-credentials-json"
  }

  lifecycle {
    ignore_changes = [value]
  }
}

resource "aws_ssm_parameter" "todoist_api_token" {
  count = var.todoist_api_token != "" ? 1 : 0

  name  = "${var.ssm_prefix}/todoist-api-token"
  type  = "SecureString"
  value = var.todoist_api_token

  tags = {
    Name = "${local.name_prefix}-todoist-api-token"
  }

  lifecycle {
    ignore_changes = [value]
  }
}
