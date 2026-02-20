.PHONY: help sso-login dev build run test lint deploy clean

SHELL := /bin/bash
IMAGE_NAME := normanos
PORT := 8000

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'

sso-login: ## Refresh AWS SSO session (run before any AWS/Terraform commands)
	aws sso login --profile $${AWS_PROFILE:-default}

dev: ## Run locally with uvicorn (hot reload)
	uvicorn main:app --host 0.0.0.0 --port $(PORT) --reload

build: ## Build Docker image
	docker build -t $(IMAGE_NAME) .

run: build ## Build and run Docker container
	docker run -p $(PORT):$(PORT) --env-file .env $(IMAGE_NAME)

compose-up: ## Start local stack (app + LocalStack for DynamoDB & SSM)
	docker compose -f infra/docker-compose.yml up --build -d

compose-down: ## Stop local stack and remove volumes
	docker compose -f infra/docker-compose.yml down -v

compose-logs: ## Tail LocalStack + app logs
	docker compose -f infra/docker-compose.yml logs -f

test: ## Run webhook simulation tests
	python tests/simulate_webhook.py --all

test-single: ## Run single test (usage: make test-single MSG="Hello")
	python tests/simulate_webhook.py -m "$(MSG)"

lint: ## Run black and mypy
	black --check .
	mypy main.py agent/ --ignore-missing-imports

format: ## Auto-format with black
	black .

tf-init: ## Initialize Terraform
	cd infra/terraform && terraform init

tf-plan: ## Plan Terraform changes
	cd infra/terraform && terraform plan

tf-apply: ## Apply Terraform changes
	cd infra/terraform && terraform apply

tf-destroy: ## Destroy Terraform resources
	cd infra/terraform && terraform destroy

tf-local-init: ## Initialize Terraform for LocalStack
	cd infra/terraform && tflocal init

tf-local-apply: ## Seed LocalStack with DynamoDB table + SSM params
	cd infra/terraform && tflocal apply \
		-var-file=local.tfvars \
		-var-file=terraform.tfvars \
		-var 'environment=local' \
		-var 'ssm_prefix=/normanos/local' \
		-target=aws_dynamodb_table.family_context \
		-target=aws_ssm_parameter.telegram_bot_token \
		-target=aws_ssm_parameter.telegram_secret_token \
		-target=aws_ssm_parameter.google_credentials_json \
		-target=aws_ssm_parameter.todoist_api_token \
		-auto-approve

clean: ## Remove build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	docker rmi $(IMAGE_NAME) 2>/dev/null || true
