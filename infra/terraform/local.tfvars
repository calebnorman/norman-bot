# LocalStack development values — used by `make tf-local-apply`
# Safe to commit: contains only dummy/placeholder values

aws_region    = "us-east-1"
environment   = "local"
project_name  = "normanos"

dynamodb_table_name = "FamilyContext"
ecr_repository_name = "normanos"
ssm_prefix          = "/normanos/local"

apprunner_cpu           = "1024"
apprunner_memory        = "2048"
apprunner_min_instances = 1
apprunner_max_instances = 1

# Dummy secrets for local dev
telegram_bot_token      = "000000000:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
telegram_secret_token   = "local-dev-secret-token-not-real"
google_credentials_json = ""
todoist_api_token       = ""
