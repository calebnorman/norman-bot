"""Simulate Telegram webhook payloads for local testing.

Usage:
    python tests/simulate_webhook.py
    python tests/simulate_webhook.py --message "Schedule a meeting tomorrow"
    python tests/simulate_webhook.py --message "Add task: Buy groceries"
    python tests/simulate_webhook.py --all    # Run all test scenarios
"""

import argparse
import json
import sys

import httpx

BASE_URL = "http://localhost:8000"
DEFAULT_SECRET = ""

# ---------------------------------------------------------------------------
# Test Scenarios
# ---------------------------------------------------------------------------

TEST_SCENARIOS = [
    {
        "name": "Chat — Greeting",
        "message": "Hello NormanOS!",
        "expected_intent": "chat",
    },
    {
        "name": "Schedule — Weekly overview",
        "message": "What's on my calendar this week?",
        "expected_intent": "schedule",
    },
    {
        "name": "Schedule — Specific event",
        "message": "Do I have any meetings tomorrow?",
        "expected_intent": "schedule",
    },
    {
        "name": "Task — Add grocery task",
        "message": "Add task: Buy groceries for dinner tonight",
        "expected_intent": "task",
    },
    {
        "name": "Task — Reminder",
        "message": "Remind me to call the dentist tomorrow",
        "expected_intent": "task",
    },
    {
        "name": "Finance — Spending",
        "message": "How much did we spend last month?",
        "expected_intent": "finance",
    },
    {
        "name": "Finance — Balances",
        "message": "What's our current account balance?",
        "expected_intent": "finance",
    },
    {
        "name": "Chat — Family question",
        "message": "What can you help our family with?",
        "expected_intent": "chat",
    },
]


def build_telegram_update(message_text: str, chat_id: int = 12345) -> dict:
    """Build a fake Telegram Update payload.

    Args:
        message_text: The message text to simulate.
        chat_id: The simulated chat ID.

    Returns:
        A dict matching Telegram's Update JSON structure.
    """
    return {
        "update_id": 100000001,
        "message": {
            "message_id": 1,
            "from": {
                "id": chat_id,
                "is_bot": False,
                "first_name": "Test",
                "last_name": "User",
                "language_code": "en",
            },
            "chat": {
                "id": chat_id,
                "first_name": "Test",
                "last_name": "User",
                "type": "private",
            },
            "date": 1700000000,
            "text": message_text,
        },
    }


def send_webhook(
    message: str,
    secret_token: str = DEFAULT_SECRET,
    chat_id: int = 12345,
    verbose: bool = True,
) -> dict | None:
    """Send a simulated webhook POST to the local server.

    Args:
        message: The message text to send.
        secret_token: The webhook secret token header value.
        chat_id: The simulated chat ID.
        verbose: Whether to print request/response details.

    Returns:
        The response dict, or None on failure.
    """
    url = f"{BASE_URL}/webhook"
    payload = build_telegram_update(message, chat_id)
    headers = {"Content-Type": "application/json"}
    if secret_token:
        headers["X-Telegram-Bot-Api-Secret-Token"] = secret_token

    if verbose:
        print(f"  Sending: \"{message}\"")

    try:
        response = httpx.post(url, json=payload, headers=headers, timeout=30.0)
        result = response.json()
        if verbose:
            print(f"  Status: {response.status_code} | Response: {result}")
        return result
    except httpx.ConnectError:
        print("  ERROR: Could not connect. Is the server running?")
        print(f"    Start it with: uvicorn main:app --port 8000")
        return None
    except Exception as e:
        print(f"  ERROR: {e}")
        return None


def run_all_scenarios(secret_token: str = DEFAULT_SECRET) -> None:
    """Run all test scenarios sequentially.

    Args:
        secret_token: The webhook secret token header value.
    """
    print(f"Running {len(TEST_SCENARIOS)} test scenarios...\n")
    passed = 0
    failed = 0

    for i, scenario in enumerate(TEST_SCENARIOS, 1):
        print(f"[{i}/{len(TEST_SCENARIOS)}] {scenario['name']}")
        print(f"  Expected intent: {scenario['expected_intent']}")
        result = send_webhook(
            message=scenario["message"],
            secret_token=secret_token,
            chat_id=12345 + i,
        )
        if result and result.get("ok"):
            print(f"  PASS")
            passed += 1
        else:
            print(f"  FAIL")
            failed += 1
        print()

    print(f"Results: {passed} passed, {failed} failed out of {len(TEST_SCENARIOS)} scenarios")


def main() -> None:
    """Parse args and run the webhook simulation."""
    parser = argparse.ArgumentParser(description="Simulate Telegram webhooks.")
    parser.add_argument(
        "--message", "-m", default="Hello NormanOS!", help="Message text to send."
    )
    parser.add_argument(
        "--secret", "-s", default=DEFAULT_SECRET, help="Webhook secret token."
    )
    parser.add_argument(
        "--chat-id", "-c", type=int, default=12345, help="Simulated chat ID."
    )
    parser.add_argument(
        "--all", "-a", action="store_true", help="Run all test scenarios."
    )
    args = parser.parse_args()

    # Test health endpoint first
    print("=== Health Check ===")
    try:
        resp = httpx.get(f"{BASE_URL}/health", timeout=5.0)
        print(f"Health: {resp.json()}")
    except httpx.ConnectError:
        print("ERROR: Server not running.")
        print(f"  Start it with: uvicorn main:app --port 8000")
        sys.exit(1)
    print()

    if args.all:
        print("=== All Test Scenarios ===")
        run_all_scenarios(secret_token=args.secret)
    else:
        print("=== Webhook Simulation ===")
        send_webhook(message=args.message, secret_token=args.secret, chat_id=args.chat_id)


if __name__ == "__main__":
    main()
