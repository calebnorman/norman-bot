# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Local dev
make compose-up              # Start LocalStack + app container
make tf-local-init           # One-time: init tflocal for LocalStack
make tf-local-apply          # Seed LocalStack (DynamoDB table + SSM params)
make dev                     # Run bare uvicorn with hot reload (needs LocalStack running)
make compose-down            # Tear down containers and volumes

# Testing
make test                    # Run all 8 webhook simulation scenarios
make test-single MSG="Hello" # Run single test with custom message

# Lint
make lint                    # black --check + mypy
make format                  # Auto-format with black

# Infrastructure (real AWS)
make sso-login               # Refresh AWS SSO session
make tf-init                 # terraform init
make tf-plan                 # terraform plan
make tf-apply                # terraform apply
```

## Architecture

NormanOS is a Telegram webhook bot deployed on AWS App Runner. A message flows through:

```
Telegram → POST /webhook (main.py) → LangGraph agent → Telegram response
```

### Agent Graph (`agent/graph.py`)

Three-node LangGraph `StateGraph` compiled at module level:

1. **planner** — Calls Bedrock LLM to classify intent as SCHEDULE/TASK/FINANCE/CHAT. Falls back to keyword matching when LLM is unavailable (always the case on LocalStack).
2. **executor** — Uses LLM to extract structured JSON params, then dispatches to the appropriate tool (`GoogleCalendarTool`, `TodoistTool`, `MonarchMoneyTool`).
3. **responder** — Uses LLM to format tool output into a Telegram-friendly message. For chat intent, generates conversational response directly.

Flow: `START → planner → executor → responder → END`

Module-level singletons (`_llm`, `_dynamo`, `_calendar`, `_todoist`, `_monarch`) are initialized once by `configure()`, called from `main.py`'s FastAPI lifespan.

### Secrets Loading

On startup, `main.py` calls `load_secrets_from_ssm()` which reads from SSM paths like `/normanos/prod/telegram-bot-token`. If `SSM_PREFIX` is empty, falls back to env vars from `.env`. The `configure()` function then passes credentials to each tool.

### DynamoDB Persistence (`agent/dynamo.py`)

Table `FamilyContext` with PK `user_id` (String). Stores `UserProfile` (Pydantic model) containing preferences and a 20-message sliding conversation history window. Profile is loaded/saved on every request in `run_agent()`.

### Local Dev with LocalStack

`docker-compose.yml` starts LocalStack (DynamoDB + SSM on port 4566). The app container sets `AWS_ENDPOINT_URL=http://localstack:4566` so boto3 auto-routes. Run `make tf-local-apply` to seed resources using the same Terraform that provisions prod (targets only DynamoDB + SSM via `local.tfvars`). Bedrock is not emulated — the planner falls back to keyword classification locally.

For host-side dev without Docker for the app: start LocalStack only, uncomment `AWS_ENDPOINT_URL` in `.env`, then `make dev`.

## Key Files

- `main.py` — FastAPI gateway, SSM loading, Telegram webhook auth, lifespan
- `agent/graph.py` — LangGraph StateGraph, system prompts, `run_agent()` public API
- `agent/bedrock.py` — `BedrockLLM` wrapper (model: `us.anthropic.claude-sonnet-4-5-20250929-v1:0`)
- `agent/tools.py` — Google Calendar (real), Todoist (real), Monarch Money (mocked)
- `agent/dynamo.py` — `DynamoStore` + `UserProfile` Pydantic model
- `infra/terraform/` — All AWS resources (App Runner, ECR, DynamoDB, SSM, IAM)
- `infra/terraform/local.tfvars` — Dummy values for LocalStack seeding

## Code Conventions

- **Formatting**: Black, checked in CI
- **Type checking**: mypy with `--ignore-missing-imports`
- **Docstrings**: Google-style
- **Models**: Pydantic everywhere (UserProfile, CalendarEvent, TodoistTask, BedrockLLM, Settings)
- **Error handling**: All external calls (Bedrock, DynamoDB, Google, Todoist, Telegram) wrapped in try/except with graceful fallbacks
- **AWS auth**: SSO profiles via AWS Identity Center (no static keys). Profile set via `AWS_PROFILE` env var or `aws_profile` Terraform variable.
