resource "aws_apprunner_service" "familyos" {
  service_name = local.name_prefix

  source_configuration {
    authentication_configuration {
      access_role_arn = aws_iam_role.apprunner_ecr_access.arn
    }

    image_repository {
      image_identifier      = "${aws_ecr_repository.familyos.repository_url}:latest"
      image_repository_type = "ECR"

      image_configuration {
        port = "8000"

        runtime_environment_variables = {
          AWS_REGION           = var.aws_region
          DYNAMODB_TABLE       = var.dynamodb_table_name
          SSM_PREFIX           = var.ssm_prefix
          TELEGRAM_WEBHOOK_URL = ""  # Updated after service is created
        }
      }
    }

    auto_deployments_enabled = true
  }

  instance_configuration {
    cpu               = var.apprunner_cpu
    memory            = var.apprunner_memory
    instance_role_arn = aws_iam_role.apprunner_instance.arn
  }

  auto_scaling_configuration_arn = aws_apprunner_auto_scaling_configuration_version.familyos.arn

  health_check_configuration {
    protocol            = "HTTP"
    path                = "/health"
    interval            = 10
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }

  tags = {
    Name = local.name_prefix
  }
}

resource "aws_apprunner_auto_scaling_configuration_version" "familyos" {
  auto_scaling_configuration_name = "${local.name_prefix}-scaling"
  min_size                        = var.apprunner_min_instances
  max_size                        = var.apprunner_max_instances
  max_concurrency                 = 100

  tags = {
    Name = "${local.name_prefix}-scaling"
  }
}
