"""NormanOS LangGraph agent — planner/executor/responder state machine.

Phase 3: LLM-powered planner, executor with parameter extraction, responder.
Real tool integrations for Google Calendar and Todoist.
"""

import json
import logging
from typing import Any, TypedDict

from langgraph.graph import StateGraph, START, END

from agent.bedrock import BedrockLLM
from agent.dynamo import DynamoStore, UserProfile
from agent.tools import GoogleCalendarTool, TodoistTool, MonarchMoneyTool

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level singletons (initialized lazily by configure())
# ---------------------------------------------------------------------------

_llm: BedrockLLM | None = None
_dynamo: DynamoStore | None = None
_calendar: GoogleCalendarTool | None = None
_todoist: TodoistTool | None = None
_monarch: MonarchMoneyTool | None = None


def configure(
    region: str = "us-east-1",
    dynamo_table: str = "FamilyContext",
    google_creds: str | None = None,
    google_calendar_ids: list[str] | None = None,
    todoist_token: str | None = None,
) -> None:
    """Initialize agent dependencies.

    Called once at app startup from main.py lifespan.

    Args:
        region: AWS region for Bedrock and DynamoDB.
        dynamo_table: DynamoDB table name.
        google_creds: Google Service Account JSON string.
        google_calendar_ids: List of Google Calendar IDs to query.
        todoist_token: Todoist API token.
    """
    global _llm, _dynamo, _calendar, _todoist, _monarch
    _llm = BedrockLLM(region_name=region)
    _dynamo = DynamoStore(table_name=dynamo_table, region_name=region)
    _calendar = GoogleCalendarTool(credentials_json=google_creds, calendar_ids=google_calendar_ids)
    _todoist = TodoistTool(api_token=todoist_token)
    _monarch = MonarchMoneyTool()
    logger.info("Agent dependencies configured (region=%s, table=%s)", region, dynamo_table)


# ---------------------------------------------------------------------------
# State Schema
# ---------------------------------------------------------------------------


class AgentState(TypedDict):
    """State passed through the NormanOS agent graph.

    Attributes:
        messages: Conversation history (list of dicts with role/content).
        user_profile: User context loaded from DynamoDB.
        current_plan: The planner's analysis of intent.
        response_text: Final formatted response for Telegram.
        user_id: Telegram user ID for persistence.
    """

    messages: list[dict[str, Any]]
    user_profile: dict[str, Any]
    current_plan: str
    response_text: str
    user_id: str


# ---------------------------------------------------------------------------
# System Prompts
# ---------------------------------------------------------------------------

PLANNER_SYSTEM_PROMPT = """You are NormanOS, a family executive assistant. Your job is to classify the user's intent into exactly one of these categories:

- SCHEDULE: The user wants to check, create, or modify calendar events or schedules.
- TASK: The user wants to add, list, or manage tasks and to-do items.
- FINANCE: The user is asking about spending, budgets, or account balances.
- CHAT: General conversation that doesn't fit the above categories.

Respond with ONLY the category name (one word: SCHEDULE, TASK, FINANCE, or CHAT). Nothing else."""

RESPONDER_SYSTEM_PROMPT = """You are NormanOS, a helpful family executive assistant on Telegram.
Format your response for Telegram messaging:
- Keep responses concise and friendly.
- Use simple formatting (no complex HTML).
- If reporting tool results, summarize them clearly.

Take the tool output provided and craft a natural, helpful response for the user."""

EXECUTOR_SYSTEM_PROMPT = """You are a parameter extractor for NormanOS. Given a user message and intent type, extract structured parameters.

For TASK intent, respond with JSON only:
{"content": "the task description", "due_string": "natural language due date or empty string", "priority": 1}

For SCHEDULE intent, respond with JSON only:
{"action": "list", "days_ahead": 7}

For FINANCE intent, respond with JSON only:
{"action": "summary", "days_back": 30}

Respond with ONLY valid JSON. No other text."""


# ---------------------------------------------------------------------------
# Node Functions
# ---------------------------------------------------------------------------


def planner(state: AgentState) -> dict[str, Any]:
    """Analyze user intent using BedrockLLM.

    Calls Claude to classify the message as SCHEDULE, TASK, FINANCE, or CHAT.
    Falls back to keyword-based classification if LLM is unavailable.

    Args:
        state: Current agent state.

    Returns:
        Updated state with current_plan set.
    """
    last_message = ""
    if state.get("messages"):
        last_message = state["messages"][-1].get("content", "")

    # Try LLM-based classification
    if _llm is not None:
        try:
            llm_messages = [{"role": "user", "content": last_message}]
            result = _llm.invoke(messages=llm_messages, system_prompt=PLANNER_SYSTEM_PROMPT)
            plan = result.strip().upper()
            if plan in ("SCHEDULE", "TASK", "FINANCE", "CHAT"):
                logger.info("LLM planner classified intent as: %s", plan)
                return {"current_plan": plan.lower()}
            logger.warning("LLM returned unexpected classification: %s — falling back", result)
        except Exception as e:
            logger.error("LLM planner failed: %s — falling back to keywords", e)

    # Fallback: keyword-based classification
    plan = "chat"
    lower = last_message.lower()
    if any(word in lower for word in ["schedule", "calendar", "meeting", "event", "appointment"]):
        plan = "schedule"
    elif any(word in lower for word in ["task", "todo", "remind", "add task", "grocery", "buy"]):
        plan = "task"
    elif any(word in lower for word in ["spend", "budget", "money", "balance", "finance"]):
        plan = "finance"

    logger.info("Keyword planner classified intent as: %s", plan)
    return {"current_plan": plan}


def _extract_params(message: str, intent: str) -> dict[str, Any]:
    """Use LLM to extract structured parameters from a user message.

    Args:
        message: The user's raw message text.
        intent: The classified intent (schedule, task, finance).

    Returns:
        Dict of extracted parameters, or empty dict on failure.
    """
    if _llm is None:
        return {}

    try:
        prompt = f"Intent: {intent.upper()}\nUser message: {message}"
        result = _llm.invoke(
            messages=[{"role": "user", "content": prompt}],
            system_prompt=EXECUTOR_SYSTEM_PROMPT,
        )
        return json.loads(result.strip())
    except (json.JSONDecodeError, Exception) as e:
        logger.warning("Parameter extraction failed: %s — using defaults", e)
        return {}


def executor(state: AgentState) -> dict[str, Any]:
    """Execute the plan by calling the appropriate tool.

    Uses BedrockLLM to extract structured parameters from the user message,
    then dispatches to the appropriate tool with those parameters.

    Args:
        state: Current agent state.

    Returns:
        Updated state with response_text containing tool output.
    """
    plan = state.get("current_plan", "chat")
    last_message = ""
    if state.get("messages"):
        last_message = state["messages"][-1].get("content", "")

    try:
        if plan == "schedule" and _calendar is not None:
            params = _extract_params(last_message, plan)
            days = params.get("days_ahead", 7) if isinstance(params, dict) else 7
            from datetime import datetime, timedelta, timezone

            now = datetime.now(timezone.utc)
            events = _calendar.get_composite_schedule(now, now + timedelta(days=days))
            if events:
                event_lines = []
                for e in events:
                    line = f"- {e.summary} ({e.calendar_name})"
                    if e.location:
                        line += f" @ {e.location}"
                    line += f" | {e.start.strftime('%a %b %d %I:%M %p')} - {e.end.strftime('%I:%M %p')}"
                    event_lines.append(line)
                response = f"Schedule for the next {days} days:\n" + "\n".join(event_lines)
            else:
                response = f"Your calendar looks clear for the next {days} days."

        elif plan == "task" and _todoist is not None:
            params = _extract_params(last_message, plan)
            if isinstance(params, dict) and params.get("content"):
                result = _todoist.add_task(
                    content=params["content"],
                    due_string=params.get("due_string") or None,
                    priority=params.get("priority", 1),
                )
            else:
                result = _todoist.add_task(content=last_message)
            response = f"Task result: {json.dumps(result, indent=2)}"

        elif plan == "finance" and _monarch is not None:
            params = _extract_params(last_message, plan)
            days_back = params.get("days_back", 30) if isinstance(params, dict) else 30
            from datetime import datetime, timedelta, timezone

            now = datetime.now(timezone.utc)
            summary = _monarch.get_spending_summary(now - timedelta(days=days_back), now)
            response = (
                f"Spending summary (last {days_back} days):\n"
                f"Total: ${summary['total_spent']:.2f}\n"
                f"Status: {summary['status']}"
            )
            if summary.get("categories"):
                cat_lines = [f"- {c['name']}: ${c['amount']:.2f}" for c in summary["categories"]]
                response += "\n" + "\n".join(cat_lines)

        else:
            response = f"[Chat] {last_message}"

    except Exception as e:
        logger.error("Executor tool call failed: %s", e)
        response = "I ran into an issue accessing that service. Please try again."

    logger.info("Executor handled plan '%s'", plan)
    return {"response_text": response}


def responder(state: AgentState) -> dict[str, Any]:
    """Format the final response for Telegram delivery using BedrockLLM.

    Uses Claude to polish the tool output into a natural response.
    Falls back to raw tool output if LLM is unavailable.

    Args:
        state: Current agent state.

    Returns:
        Updated state with formatted response_text.
    """
    raw_response = state.get("response_text", "I couldn't process that request.")
    plan = state.get("current_plan", "chat")

    # For simple chat, use LLM to generate a conversational response
    if _llm is not None and plan != "chat":
        try:
            original_message = ""
            if state.get("messages"):
                original_message = state["messages"][-1].get("content", "")

            format_prompt = (
                f"The user asked: \"{original_message}\"\n\n"
                f"The tool returned: {raw_response}\n\n"
                "Please format this into a friendly, concise Telegram message."
            )
            llm_messages = [{"role": "user", "content": format_prompt}]
            formatted = _llm.invoke(messages=llm_messages, system_prompt=RESPONDER_SYSTEM_PROMPT)
            logger.info("Responder formatted via LLM.")
            return {"response_text": formatted}
        except Exception as e:
            logger.error("Responder LLM formatting failed: %s", e)

    # For chat intent, use LLM directly for conversation
    if _llm is not None and plan == "chat":
        try:
            conversation = state.get("messages", [])
            system = "You are NormanOS, a friendly family executive assistant on Telegram. Be helpful, concise, and warm."
            formatted = _llm.invoke(messages=conversation, system_prompt=system)
            logger.info("Responder generated chat response via LLM.")
            return {"response_text": formatted}
        except Exception as e:
            logger.error("Responder LLM chat failed: %s", e)

    logger.info("Responder returning raw response.")
    return {"response_text": raw_response}


# ---------------------------------------------------------------------------
# Graph Construction
# ---------------------------------------------------------------------------

_builder = StateGraph(AgentState)
_builder.add_node("planner", planner)
_builder.add_node("executor", executor)
_builder.add_node("responder", responder)
_builder.add_edge(START, "planner")
_builder.add_edge("planner", "executor")
_builder.add_edge("executor", "responder")
_builder.add_edge("responder", END)

agent_graph = _builder.compile()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def run_agent(message_text: str, user_id: str = "") -> str:
    """Run a message through the NormanOS agent graph.

    Loads user profile from DynamoDB, runs the graph, and persists
    the conversation back to DynamoDB.

    Args:
        message_text: The user's message text.
        user_id: The user's Telegram ID (for profile lookup).

    Returns:
        The agent's response text.
    """
    # Load user profile from DynamoDB
    user_profile: dict[str, Any] = {"user_id": user_id}
    messages: list[dict[str, Any]] = [{"role": "user", "content": message_text}]

    if _dynamo is not None and user_id:
        try:
            profile = _dynamo.get_user_profile(user_id)
            user_profile = profile.model_dump()
            # Prepend conversation history for context
            if profile.conversation_history:
                messages = profile.conversation_history + messages
        except Exception as e:
            logger.error("Failed to load user profile: %s", e)

    initial_state: AgentState = {
        "messages": messages,
        "user_profile": user_profile,
        "current_plan": "",
        "response_text": "",
        "user_id": user_id,
    }

    result = agent_graph.invoke(initial_state)
    response = result["response_text"]

    # Persist conversation to DynamoDB
    if _dynamo is not None and user_id:
        try:
            _dynamo.append_conversation(user_id, "user", message_text)
            _dynamo.append_conversation(user_id, "assistant", response)
        except Exception as e:
            logger.error("Failed to persist conversation: %s", e)

    return response
