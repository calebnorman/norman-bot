# NormanOS v0 — Construction Plan

## Overview
NormanOS is a serverless Telegram webhook bot deployed on AWS App Runner. It acts as
a family executive assistant — managing schedules (Google Calendar), tasks (Todoist),
and finances (Monarch Money, mocked for v0). The brain is a LangGraph state machine
powered by Claude Sonnet 4.5 on Amazon Bedrock.

---

## Stack

| Layer              | Technology                                              |
|--------------------|---------------------------------------------------------|
| Runtime            | Python 3.11 (typed, Pydantic everywhere)                |
| Web Framework      | FastAPI + Uvicorn                                       |
| Agent Framework    | LangGraph (compiled StateGraph — no langchain chains)   |
| LLM                | Bedrock `anthropic.claude-sonnet-4-5-20250929-v1:0`     |
| State Store        | DynamoDB (`FamilyContext` table, PK: `user_id`)         |
| Checkpointing      | LangGraph DynamoDB-backed checkpointer                  |
| Secrets            | AWS SSM Parameter Store (no .env in production)         |
| Hosting            | AWS App Runner (container-based)                        |
| Integrations       | Google Calendar (Service Account), Todoist (API Token)  |
| Future             | Monarch Money (interface only, mocked for v0)           |

## Repo Structure
```
norman-bot/
├── CONSTRUCTION_PLAN.md
├── Dockerfile                # Multi-stage build, python:3.11-slim
├── apprunner.yaml            # App Runner service config
├── requirements.txt          # Pinned dependencies
├── .env.example              # Local dev only — SSM is canonical
├── main.py                   # FastAPI gateway: /webhook, /health
├── agent/
│   ├── __init__.py
│   ├── graph.py              # LangGraph StateGraph: planner → executor → responder
│   ├── tools.py              # Google Calendar, Todoist, Monarch Money (mocked)
│   └── bedrock.py            # BedrockLLM wrapper class (boto3)
└── tests/
    └── simulate_webhook.py   # Send fake Telegram payloads to localhost
```

---

## Agent Team

### Lead (This Session)
- Owns architecture decisions, file consistency, integration review
- Writes CONSTRUCTION_PLAN.md
- Validates all outputs

### Teammate "Arch" — Infrastructure
- `Dockerfile` — Multi-stage build, python:3.11-slim, non-root, curl healthcheck
- `apprunner.yaml` — App Runner service config (port 8000, env vars, scaling)
- `requirements.txt` — Pinned dependencies
- `.env.example` — Local development env var template

### Teammate "Dev" — Application
- `main.py` — FastAPI gateway with webhook secret validation, CORS, lifespan
- `agent/graph.py` — Three-node LangGraph StateGraph (planner/executor/responder)
- `agent/tools.py` — Tool interfaces for Calendar, Todoist, Monarch
- `agent/bedrock.py` — BedrockLLM wrapper using boto3
- `tests/simulate_webhook.py` — Webhook simulation script

---

## Core Architecture

### A. The Gateway (`main.py`)
- `POST /webhook` — Validates `X-Telegram-Bot-Api-Secret-Token` header, parses
  Telegram Update JSON, passes to AgentGraph
- `GET /health` — Returns `{"status": "ok"}`
- `GET /` — Returns service info
- CORS middleware enabled (allow all origins for future React frontend)
- Lifespan: registers Telegram webhook on startup if URL configured
- All external calls wrapped in try/except — bot never crashes

### B. The Brain (`agent/graph.py`)
- **State Schema:** `messages` (list), `user_profile` (dict), `current_plan` (str)
- **Nodes:**
  - `planner` — Analyzes intent → Schedule, Task, or Chat
  - `executor` — Routes to appropriate tool based on plan
  - `responder` — Formats final answer for Telegram (Markdown/HTML)
- **Flow:** START → planner → executor → responder → END
- **Persistence:** LangGraph checkpointer (DynamoDB-backed, future)

### C. The Integration Layer (`agent/tools.py`)
- **Google Calendar:** Service Account auth, `get_composite_schedule(start, end)`
  merges multiple calendars into Busy/Free list
- **Todoist:** API token auth, `add_task(content, project_id)` via Sync API
- **Monarch Money:** Interface defined, implementation mocked for v0

### D. The LLM Wrapper (`agent/bedrock.py`)
- `BedrockLLM` class using `boto3.client("bedrock-runtime")`
- Model ID: `anthropic.claude-sonnet-4-5-20250929-v1:0`
- `invoke(messages, system_prompt) -> str`
- Handles Bedrock's `invoke_model` API with proper request/response marshaling

---

## Execution Phases

### Phase 1: Foundation ✅ COMPLETE
- [x] Init repo structure
- [x] `requirements.txt` with pinned deps
- [x] `Dockerfile` (multi-stage, python:3.11-slim)
- [x] `apprunner.yaml`
- [x] `main.py` with health check + webhook endpoint
- [x] `agent/graph.py` skeleton (planner/executor/responder)
- [x] `agent/bedrock.py` wrapper class
- [x] `agent/tools.py` interfaces (mocked)
- [x] `tests/simulate_webhook.py`

### Phase 2: Core Logic ✅ COMPLETE
- [x] Wire BedrockLLM into planner node (LLM intent classification with keyword fallback)
- [x] Implement DynamoDB read/write for FamilyContext (`agent/dynamo.py`)
- [x] Connect Telegram webhook → Graph → Telegram response loop
- [x] SSM Parameter Store secret loading (`main.py`)
- [x] Agent `configure()` lifecycle (initialized in lifespan)
- [x] Conversation history persistence (DynamoDB, 20-message window)
- [x] LLM-powered responder (formats tool output via Claude)

### Phase 3: Integration ✅ COMPLETE
- [x] Google Calendar Service Account auth flow (`_authenticate`, `_discover_calendars`)
- [x] Google Calendar real event fetching (`get_composite_schedule` via Calendar API v3)
- [x] Todoist REST API integration (`add_task`, `get_tasks` via `todoist-api-python`)
- [x] LLM-powered parameter extraction (`_extract_params` in executor)
- [x] Enhanced executor: date ranges, due dates, priority, event locations
- [x] Test suite: 8 intent-specific scenarios (`--all` flag)
- [x] Monarch Money remains mocked (interface ready for future implementation)

---

## Environment Variables

| Variable                   | Source      | Description                          |
|----------------------------|------------|--------------------------------------|
| `TELEGRAM_BOT_TOKEN`      | SSM / env  | Bot token from @BotFather            |
| `TELEGRAM_WEBHOOK_URL`    | SSM / env  | Public URL for webhook registration  |
| `TELEGRAM_SECRET_TOKEN`   | SSM / env  | Webhook secret for header validation |
| `AWS_REGION`               | env        | AWS region (default: us-east-1)      |
| `DYNAMODB_TABLE`           | env        | DynamoDB table name                  |
| `GOOGLE_CREDENTIALS_JSON` | SSM        | Service Account JSON string          |
| `TODOIST_API_TOKEN`        | SSM        | Todoist API token                    |

## Code Standards
- **Formatting:** Black
- **Docstrings:** Google-style
- **Error Handling:** All external API calls in try/except, return polite error to user
- **Types:** Pydantic models everywhere, typed function signatures
