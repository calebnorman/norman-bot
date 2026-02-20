"""NormanOS — FastAPI Telegram Webhook Gateway.

Phase 2: SSM secret loading, agent graph configuration, DynamoDB integration.
"""

import logging
from contextlib import asynccontextmanager
from typing import Any

import boto3
import httpx
from botocore.exceptions import ClientError
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings

from agent.graph import configure as configure_agent, run_agent

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


class Settings(BaseSettings):
    """Application settings — loaded from env vars or .env for local dev.

    For production, sensitive values come from AWS SSM Parameter Store.
    Env vars / .env are used as fallback for local development.
    """

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_WEBHOOK_URL: str = ""
    TELEGRAM_SECRET_TOKEN: str = ""
    AWS_REGION: str = "us-east-1"
    DYNAMODB_TABLE: str = "FamilyContext"

    # Google Calendar IDs to query (comma-separated)
    GOOGLE_CALENDAR_IDS: str = ""

    # SSM parameter paths (set these to enable SSM secret loading)
    SSM_PREFIX: str = ""  # e.g. "/normanos/prod"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


try:
    settings = Settings()
except Exception:
    settings = Settings(
        TELEGRAM_BOT_TOKEN="",
        TELEGRAM_WEBHOOK_URL="",
        TELEGRAM_SECRET_TOKEN="",
    )


# ---------------------------------------------------------------------------
# SSM Parameter Store Helper
# ---------------------------------------------------------------------------


def load_ssm_parameter(name: str, decrypt: bool = True) -> str | None:
    """Load a parameter from AWS SSM Parameter Store.

    Args:
        name: The full parameter path (e.g. /normanos/prod/telegram-bot-token).
        decrypt: Whether to decrypt SecureString parameters.

    Returns:
        The parameter value, or None if not found.
    """
    try:
        client = boto3.client("ssm", region_name=settings.AWS_REGION)
        response = client.get_parameter(Name=name, WithDecryption=decrypt)
        return response["Parameter"]["Value"]
    except ClientError as e:
        logger.warning("SSM parameter '%s' not found: %s", name, e)
        return None


def load_secrets_from_ssm() -> dict[str, str | None]:
    """Load all NormanOS secrets from SSM if SSM_PREFIX is configured.

    Returns:
        Dict with secret names and their values (or None if not found).
    """
    if not settings.SSM_PREFIX:
        logger.info("SSM_PREFIX not set — skipping SSM secret loading.")
        return {}

    prefix = settings.SSM_PREFIX.rstrip("/")
    secrets = {}

    param_map = {
        "telegram_bot_token": f"{prefix}/telegram-bot-token",
        "telegram_secret_token": f"{prefix}/telegram-secret-token",
        "google_credentials_json": f"{prefix}/google-credentials-json",
        "todoist_api_token": f"{prefix}/todoist-api-token",
    }

    for key, path in param_map.items():
        value = load_ssm_parameter(path)
        if value:
            secrets[key] = value
            logger.info("Loaded SSM secret: %s", key)
        else:
            logger.info("SSM secret not found: %s", key)

    # Override settings with SSM values where available
    if secrets.get("telegram_bot_token"):
        settings.TELEGRAM_BOT_TOKEN = secrets["telegram_bot_token"]
    if secrets.get("telegram_secret_token"):
        settings.TELEGRAM_SECRET_TOKEN = secrets["telegram_secret_token"]

    return secrets


# ---------------------------------------------------------------------------
# Telegram Helpers
# ---------------------------------------------------------------------------

TELEGRAM_API = "https://api.telegram.org/bot{token}"


async def send_telegram_message(chat_id: int, text: str) -> dict[str, Any]:
    """Send a message to a Telegram chat.

    Args:
        chat_id: The target chat ID.
        text: The message text to send.

    Returns:
        The Telegram API response dict.
    """
    url = f"{TELEGRAM_API.format(token=settings.TELEGRAM_BOT_TOKEN)}/sendMessage"
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                url, json={"chat_id": chat_id, "text": text}
            )
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        logger.error("Failed to send Telegram message: %s", e)
        return {"ok": False, "error": str(e)}


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle.

    1. Load secrets from SSM (if configured).
    2. Configure the agent graph with dependencies.
    3. Register the Telegram webhook (if configured).
    """
    # Step 1: Load secrets from SSM
    secrets = load_secrets_from_ssm()

    # Step 2: Configure the agent graph
    calendar_ids = [
        cid.strip() for cid in settings.GOOGLE_CALENDAR_IDS.split(",") if cid.strip()
    ]
    configure_agent(
        region=settings.AWS_REGION,
        dynamo_table=settings.DYNAMODB_TABLE,
        google_creds=secrets.get("google_credentials_json"),
        google_calendar_ids=calendar_ids,
        todoist_token=secrets.get("todoist_api_token"),
    )

    # Step 3: Register Telegram webhook
    if settings.TELEGRAM_WEBHOOK_URL and settings.TELEGRAM_BOT_TOKEN:
        url = (
            f"{TELEGRAM_API.format(token=settings.TELEGRAM_BOT_TOKEN)}/setWebhook"
        )
        payload: dict[str, Any] = {"url": settings.TELEGRAM_WEBHOOK_URL}
        if settings.TELEGRAM_SECRET_TOKEN:
            payload["secret_token"] = settings.TELEGRAM_SECRET_TOKEN
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, json=payload)
                logger.info("Webhook registration: %s", resp.json())
        except Exception as e:
            logger.error("Webhook registration failed: %s", e)
    else:
        logger.info("Webhook URL or bot token not set — skipping registration.")

    yield


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------

app = FastAPI(title="NormanOS", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    """Health check endpoint for App Runner."""
    return {"status": "ok"}


@app.get("/")
async def root() -> dict[str, str]:
    """Service info endpoint."""
    return {"name": "NormanOS", "version": "0.2.0"}


@app.post("/webhook")
async def webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    """Receive and process a Telegram webhook update.

    Validates the secret token header, extracts the message,
    runs it through the agent graph, and sends the response.

    Args:
        request: The incoming HTTP request.
        x_telegram_bot_api_secret_token: Telegram's webhook secret header.

    Returns:
        Acknowledgement dict.

    Raises:
        HTTPException: If the secret token is invalid.
    """
    # Validate webhook secret token
    if settings.TELEGRAM_SECRET_TOKEN:
        if x_telegram_bot_api_secret_token != settings.TELEGRAM_SECRET_TOKEN:
            raise HTTPException(status_code=403, detail="Invalid secret token")

    body = await request.json()

    message = body.get("message")
    if not message:
        return {"ok": True}

    text = message.get("text")
    if not text:
        return {"ok": True}

    chat_id: int = message["chat"]["id"]
    user_id: str = str(message.get("from", {}).get("id", chat_id))

    # Run through the NormanOS agent graph
    try:
        response_text = run_agent(message_text=text, user_id=user_id)
    except Exception as e:
        logger.error("Agent graph error: %s", e)
        response_text = "Sorry, something went wrong. Please try again."

    # Send response back to Telegram
    await send_telegram_message(chat_id=chat_id, text=response_text)

    return {"ok": True}
