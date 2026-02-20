# NormanOS — Deployment Checklist

Manual steps required to get the app live. Infrastructure is managed via
Terraform (`infra/terraform/`). Work through each section in order.

---

## 1. Prerequisites

- [x] AWS CLI v2 installed (`brew install awscli`)
- [x] AWS Identity Center (SSO) configured — see step 1b below
- [x] Terraform >= 1.5 installed (`brew install terraform` or [tfenv](https://github.com/tfutils/tfenv))
- [x] Docker installed and running locally
- [x] Python 3.11 installed (for local testing)
- [x] A personal Telegram account (to message the bot)
- [x] Make installed (ships with macOS / Xcode CLI tools)

### 1b. AWS SSO Profile Setup

NormanOS uses AWS Identity Center (SSO) instead of static access keys.

- [x] Configure an SSO profile (one-time):
  ```bash
  aws configure sso
  # Follow prompts:
  #   SSO session name: normanos
  #   SSO start URL: https://your-org.awsapps.com/start
  #   SSO region: us-east-1
  #   SSO registration scopes: sso:account:access
  # Then select your account and role, and set:
  #   CLI profile name: normanos-prod
  ```
- [x] Login to refresh your session:
  ```bash
  make sso-login
  # or: aws sso login --profile normanos-prod
  ```
- [x] Verify access:
  ```bash
  aws sts get-caller-identity --profile normanos-prod
  ```
- [x] Set `AWS_PROFILE` in your `.env` and `terraform.tfvars`:
  ```
  AWS_PROFILE=normanos-prod
  aws_profile = "normanos-prod"
  ```

---

## 2. Create the Telegram Bot

- [x] Open Telegram, search for **@BotFather**, start a chat
- [x] Send `/newbot`, follow the prompts to name your bot
- [x] Copy the **bot token** (looks like `110201543:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw`)
- [x] Send `/setdescription` — set to "NormanOS — your family executive assistant"
- [x] Generate a **webhook secret token**:
  ```bash
  openssl rand -hex 32
  ```
- [ ] Save both values — Terraform will store them in SSM in step 5

---

## 3. Google Calendar Setup (Optional for v0)

Only needed if you want real calendar integration. Skip to step 4 otherwise.

- [x] Go to [Google Cloud Console](https://console.cloud.google.com/)
- [x] Create a project (or use existing)
- [x] Enable the **Google Calendar API**
- [x] Create a **Service Account** (IAM & Admin → Service Accounts)
- [x] Download the JSON key file
- [x] Share each family calendar with the Service Account email
  (e.g., `normanos@your-project.iam.gserviceaccount.com` → give "See all event details")
- [x] Keep the JSON file contents ready — Terraform will store them in SSM

---

## 4. Todoist Setup (Optional for v0)

Only needed if you want real task integration. Skip to step 5 otherwise.

- [x] Go to [Todoist Developer](https://developer.todoist.com/)
- [x] Create an app or use a personal API token from Settings → Integrations → Developer
- [x] Copy the API token — Terraform will store it in SSM

---

## 5. AWS — Enable Bedrock Model Access

This is the one step Terraform **cannot** automate — it requires console approval.

- [x] Open the **AWS Bedrock console** → Model access
- [x] Request access to **Anthropic Claude Sonnet 4.5** (`anthropic.claude-sonnet-4-5-20250929-v1:0`)
- [x] Wait for approval (usually instant for Sonnet)
- [x] Verify access:
  ```bash
  aws bedrock list-foundation-models \
    --query "modelSummaries[?modelId=='anthropic.claude-sonnet-4-5-20250929-v1:0'].modelId" \
    --region us-east-1
  ```

---

## 6. Terraform — Bootstrap State Backend

Terraform needs an S3 bucket for remote state before `init`.
Run this once manually (or comment out the `backend "s3"` block for local state).

- [x] Create the state bucket:
  ```bash
  aws s3api create-bucket \
    --bucket normanos-terraform-state \
    --region us-east-1
  ```
- [x] Enable versioning on the bucket:
  ```bash
  aws s3api put-bucket-versioning \
    --bucket normanos-terraform-state \
    --versioning-configuration Status=Enabled
  ```

---

## 7. Terraform — Configure Variables

- [x] Copy the example tfvars file:
  ```bash
  cp infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars
  ```
- [x] Edit `infra/terraform/terraform.tfvars` with your values:
  ```hcl
  aws_profile   = "normanos-prod"   # Your SSO profile from step 1b
  aws_region    = "us-east-1"
  environment   = "prod"
  project_name  = "normanos"

  telegram_bot_token      = "YOUR_BOT_TOKEN_FROM_STEP_2"
  telegram_secret_token   = "YOUR_SECRET_FROM_STEP_2"
  google_credentials_json = "{...}"   # From step 3, or leave ""
  todoist_api_token       = "YOUR_TOKEN"  # From step 4, or leave ""
  ```
  > **Never commit `terraform.tfvars`** — it's already in `.gitignore`.

---

## 8. Local Dev — Build & Test with LocalStack

Before deploying to AWS, verify everything works locally using **LocalStack**
to emulate DynamoDB and SSM Parameter Store. No real AWS connection needed.

- [ ] Install `terraform-local` (`tflocal` CLI):
  ```bash
  pip install terraform-local
  ```
- [ ] Copy `.env.example` to `.env`:
  ```bash
  cp .env.example .env
  ```
- [ ] Start LocalStack + the app:
  ```bash
  make compose-up
  ```
- [ ] Seed LocalStack with the same Terraform that provisions prod:
  ```bash
  make tf-local-init
  make tf-local-apply
  ```
  This runs `tflocal` against LocalStack, targeting just the DynamoDB table
  and SSM parameters using dummy values from `infra/terraform/local.tfvars`.

  > **Note:** Bedrock is not emulated — the agent falls back to keyword-based
  > intent classification locally. LLM responses only work against real AWS.

- [ ] Test health check:
  ```bash
  curl http://localhost:8000/health
  # Expected: {"status":"ok"}
  ```
- [ ] Test webhook simulation:
  ```bash
  python tests/simulate_webhook.py -m "Hello NormanOS!"
  ```
- [ ] Run full test suite:
  ```bash
  make test
  ```
- [ ] Tear down when done:
  ```bash
  make compose-down
  ```

### Host-side dev (without Docker for the app)

To run `make dev` (bare uvicorn) against LocalStack:

1. Start LocalStack only:
   ```bash
   docker compose -f infra/docker-compose.yml up localstack -d
   ```
2. Seed it:
   ```bash
   make tf-local-init && make tf-local-apply
   ```
3. Uncomment the LocalStack lines in `.env`:
   ```
   AWS_ENDPOINT_URL=http://localhost:4566
   AWS_ACCESS_KEY_ID=test
   AWS_SECRET_ACCESS_KEY=test
   ```
4. Run the app:
   ```bash
   make dev
   ```

---

## 9. Terraform — Deploy All Infrastructure

This single step creates everything: ECR, DynamoDB, IAM roles, SSM secrets,
App Runner service, and auto-scaling config. It also builds and pushes the
Docker image via the Docker provider.

- [x] Initialize Terraform:
  ```bash
  make tf-init
  ```
- [x] Preview what will be created:
  ```bash
  make tf-plan
  ```
- [x] Review the plan — you should see ~11-13 resources to create:
  - `aws_dynamodb_table.family_context`
  - `aws_ecr_repository.normanos`
  - `aws_ecr_lifecycle_policy.normanos`
  - `aws_iam_role.apprunner_instance` + 3 inline policies
  - `aws_iam_role.apprunner_ecr_access` + policy attachment
  - `aws_ssm_parameter` × 2-4 (depending on optional secrets)
  - `aws_apprunner_auto_scaling_configuration_version.normanos`
  - `aws_apprunner_service.normanos`
  - `docker_image.normanos` + `docker_registry_image.normanos`
- [x] Apply:
  ```bash
  make tf-apply
  ```
  Type `yes` when prompted.
- [ ] Note the outputs:
  ```bash
  cd infra/terraform && terraform output
  ```
  You'll need `apprunner_service_url` and `webhook_url`.

---

## 10. Register the Telegram Webhook

Terraform outputs a ready-to-use curl command, but you need to fill in your tokens.

- [ ] Option A — Use the Terraform output command:
  ```bash
  cd infra/terraform && terraform output telegram_set_webhook_command
  ```
  Copy the command, replace `<BOT_TOKEN>` and `<SECRET_TOKEN>`, and run it.

- [ ] Option B — Register manually:
  ```bash
  curl -X POST "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/setWebhook" \
    -H "Content-Type: application/json" \
    -d '{
      "url": "https://<SERVICE_URL_FROM_TF_OUTPUT>/webhook",
      "secret_token": "YOUR_SECRET_TOKEN"
    }'
  ```
- [ ] Verify webhook is registered:
  ```bash
  curl "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getWebhookInfo"
  ```
  Should show your URL with `pending_update_count: 0` and no errors.

- [ ] Update the App Runner `TELEGRAM_WEBHOOK_URL` env var so the app
  re-registers on restart (update `terraform.tfvars` or set via console):
  ```bash
  # In infra/terraform/apprunner.tf, the TELEGRAM_WEBHOOK_URL is initially "".
  # After first deploy, update it to the real URL and re-apply:
  make tf-apply
  ```

---

## 11. Smoke Test — End to End

- [ ] Open Telegram, find your bot by username
- [ ] Send: `Hello!` → should get a conversational response
- [ ] Send: `What's on my calendar this week?` → schedule response (mock if no Google creds)
- [ ] Send: `Add task: Buy milk` → task creation response (mock if no Todoist token)
- [ ] Send: `How much did we spend?` → finance response (always mocked for v0)
- [ ] Check App Runner service status:
  ```bash
  aws apprunner describe-service \
    --service-arn "$(cd infra/terraform && terraform output -raw apprunner_service_arn)" \
    --query "Service.Status"
  ```

---

## 12. CI/CD — GitHub Actions Setup

The pipeline (`.github/workflows/deploy.yml`) is already configured. You just
need to set up the GitHub repo and secrets.

- [ ] Initialize git and push to GitHub:
  ```bash
  git init
  git add .
  git commit -m "Initial commit — NormanOS v0"
  gh repo create normanos --private --push --source=.
  ```
- [ ] Create an IAM OIDC identity provider for GitHub Actions:
  ```bash
  # See: https://docs.github.com/en/actions/security-for-github-actions/security-hardening-your-deployments/configuring-openid-connect-in-amazon-web-services
  ```
- [ ] Create a deploy role that GitHub Actions can assume (needs ECR push + App Runner deploy permissions)
- [ ] Add GitHub repo secrets (Settings → Secrets → Actions):
  - `AWS_DEPLOY_ROLE_ARN` — the OIDC role ARN
  - `APPRUNNER_SERVICE_ARN` — from `terraform output apprunner_service_arn`
  - `APPRUNNER_SERVICE_URL` — from `terraform output apprunner_service_url`
- [ ] Push to `main` and watch the pipeline run

---

## 13. Post-Deploy Hardening

- [ ] Restrict CORS origins in `main.py` (replace `"*"` with your frontend domain)
- [ ] Set up CloudWatch alarms for App Runner errors
- [ ] Rotate the Telegram webhook secret periodically
- [ ] Enable Terraform state encryption (already using S3 with `encrypt = true`)
- [ ] Consider adding a `staging` environment (`terraform workspace new staging`)

---

## 14. Day-2 Operations

Common tasks after the initial deploy:

**Redeploy after code changes:**
```bash
make tf-apply          # Rebuilds Docker image and pushes automatically
```

**Or via CI/CD:**
```bash
git add . && git commit -m "Update" && git push
# GitHub Actions handles build → push → deploy
```

**View logs:**
```bash
aws apprunner describe-service \
  --service-arn "$(cd infra/terraform && terraform output -raw apprunner_service_arn)"
```

**Tear down everything:**
```bash
make tf-destroy
# Also delete the state bucket manually if no longer needed
```

**Switch to CloudFormation instead:**
```bash
aws cloudformation deploy \
  --template-file infra/cloudformation/normanos-stack.yaml \
  --stack-name normanos-prod \
  --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides \
    TelegramBotToken=XXX \
    TelegramSecretToken=YYY
```

---

## Quick Reference — Make Targets

```
make help           Show all available targets
make sso-login      Refresh AWS SSO session
make dev            Run locally with hot reload (uvicorn)
make build          Build Docker image
make run            Build and run Docker container
make compose-up     Start full local stack (app + LocalStack)
make compose-down   Stop local stack and remove volumes
make compose-logs   Tail LocalStack + app logs
make test           Run all webhook simulation tests
make lint           Run black + mypy checks
make format         Auto-format with black
make tf-init        Initialize Terraform
make tf-plan        Preview infrastructure changes
make tf-apply       Apply infrastructure changes
make tf-destroy     Tear down all infrastructure
make tf-local-init  Initialize Terraform for LocalStack
make tf-local-apply Seed LocalStack (DynamoDB + SSM)
make clean          Remove build artifacts
```

## Quick Reference — Environment Variables

| Variable              | Managed By         | Example Value                                    |
|-----------------------|--------------------|--------------------------------------------------|
| `AWS_PROFILE`         | .env / shell       | `normanos-prod`                                  |
| `AWS_ENDPOINT_URL`    | .env / compose     | `http://localhost:4566` (local only)             |
| `AWS_REGION`          | Terraform / env    | `us-east-1`                                      |
| `DYNAMODB_TABLE`      | Terraform / env    | `FamilyContext`                                   |
| `SSM_PREFIX`          | Terraform / env    | `/normanos/prod`                                  |
| `TELEGRAM_WEBHOOK_URL`| Terraform / env    | `https://xxx.awsapprunner.com/webhook`            |
| `TELEGRAM_BOT_TOKEN`  | Terraform → SSM    | `110201543:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw`   |
| `TELEGRAM_SECRET_TOKEN`| Terraform → SSM   | (output of `openssl rand -hex 32`)               |
| `GOOGLE_CREDENTIALS_JSON` | Terraform → SSM | `{"type":"service_account",...}`                  |
| `TODOIST_API_TOKEN`   | Terraform → SSM    | (from Todoist developer settings)                |
