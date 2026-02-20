"""NormanOS integration tools.

Phase 3: Real Google Calendar and Todoist implementations.
Monarch Money remains mocked for v0.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Google Calendar
# ---------------------------------------------------------------------------


class CalendarEvent(BaseModel):
    """Represents a calendar event.

    Attributes:
        summary: Event title/summary.
        start: Event start time.
        end: Event end time.
        calendar_name: Which calendar this event belongs to.
        location: Optional event location.
    """

    summary: str
    start: datetime
    end: datetime
    calendar_name: str
    location: str = ""


class GoogleCalendarTool:
    """Google Calendar integration via Service Account.

    Authenticates using a Service Account JSON credential string,
    then queries the Calendar API for events across multiple calendars.
    Falls back to mock mode if no credentials are provided.
    """

    SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]

    def __init__(
        self,
        credentials_json: str | None = None,
        calendar_ids: list[str] | None = None,
    ) -> None:
        """Initialize the Google Calendar tool.

        Args:
            credentials_json: Service Account JSON string from SSM.
                If None, the tool operates in mock mode.
            calendar_ids: Explicit list of calendar IDs to query.
                Service account must have been granted access to these.
        """
        self._credentials_json = credentials_json
        self._configured_calendar_ids = calendar_ids or []
        self._service: Any = None
        self._authenticated = False
        self._calendar_ids: list[str] = []

        if credentials_json:
            self._authenticate()

    def _authenticate(self) -> None:
        """Authenticate with Google Calendar API using Service Account credentials."""
        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            creds_dict = json.loads(self._credentials_json, strict=False)  # type: ignore[arg-type]
            credentials = service_account.Credentials.from_service_account_info(
                creds_dict, scopes=self.SCOPES
            )
            self._service = build("calendar", "v3", credentials=credentials)
            self._authenticated = True

            # Discover accessible calendars
            self._discover_calendars()
            logger.info("Google Calendar authenticated successfully.")
        except Exception as e:
            logger.error("Google Calendar authentication failed: %s", e)
            self._authenticated = False

    def _discover_calendars(self) -> None:
        """Discover all calendars accessible to the Service Account.

        If explicit calendar IDs were configured, use those directly
        (the service account has read access but can't modify its calendarList
        with a readonly scope). Otherwise, fall back to calendarList discovery.
        """
        if self._configured_calendar_ids:
            self._calendar_ids = list(self._configured_calendar_ids)
            logger.info(
                "Using %d configured calendar(s): %s",
                len(self._calendar_ids),
                ", ".join(self._calendar_ids),
            )
            return

        try:
            calendar_list = self._service.calendarList().list().execute()
            self._calendar_ids = []
            for cal in calendar_list.get("items", []):
                cal_id = cal["id"]
                cal_summary = cal.get("summary", cal_id)
                self._calendar_ids.append(cal_id)
                logger.info("Discovered calendar: %s (%s)", cal_summary, cal_id)
            if not self._calendar_ids:
                logger.warning("No calendars found — using primary.")
                self._calendar_ids = ["primary"]
        except Exception as e:
            logger.error("Calendar discovery failed: %s", e)
            self._calendar_ids = ["primary"]

    def get_composite_schedule(
        self, start: datetime, end: datetime
    ) -> list[CalendarEvent]:
        """Fetch events from all calendars and merge into a sorted list.

        Args:
            start: Start of the time window.
            end: End of the time window.

        Returns:
            Sorted list of CalendarEvent objects within the time range.
        """
        if not self._authenticated or self._service is None:
            logger.warning("Not authenticated — returning mock schedule.")
            return [
                CalendarEvent(
                    summary="Mock Event — Family Dinner",
                    start=start,
                    end=end,
                    calendar_name="Family",
                )
            ]

        all_events: list[CalendarEvent] = []
        time_min = start.astimezone(timezone.utc).isoformat()
        time_max = end.astimezone(timezone.utc).isoformat()

        for cal_id in self._calendar_ids:
            try:
                # Get calendar name for display
                cal_meta = self._service.calendars().get(calendarId=cal_id).execute()
                cal_name = cal_meta.get("summary", cal_id)

                # Fetch events
                events_result = (
                    self._service.events()
                    .list(
                        calendarId=cal_id,
                        timeMin=time_min,
                        timeMax=time_max,
                        singleEvents=True,
                        orderBy="startTime",
                        maxResults=50,
                    )
                    .execute()
                )

                for event in events_result.get("items", []):
                    # Handle all-day events (date) vs timed events (dateTime)
                    start_raw = event["start"].get("dateTime") or event["start"].get("date")
                    end_raw = event["end"].get("dateTime") or event["end"].get("date")

                    # Parse datetime strings
                    event_start = _parse_gcal_datetime(start_raw)
                    event_end = _parse_gcal_datetime(end_raw)

                    all_events.append(
                        CalendarEvent(
                            summary=event.get("summary", "(No Title)"),
                            start=event_start,
                            end=event_end,
                            calendar_name=cal_name,
                            location=event.get("location", ""),
                        )
                    )
            except Exception as e:
                logger.error("Failed to fetch events from calendar %s: %s", cal_id, e)

        # Sort by start time
        all_events.sort(key=lambda e: e.start)
        logger.info("Fetched %d events across %d calendars.", len(all_events), len(self._calendar_ids))
        return all_events


def _parse_gcal_datetime(raw: str) -> datetime:
    """Parse a Google Calendar datetime or date string.

    Args:
        raw: ISO format datetime string or YYYY-MM-DD date string.

    Returns:
        A timezone-aware datetime object.
    """
    try:
        # Try full datetime first (e.g. "2024-01-15T10:00:00-05:00")
        dt = datetime.fromisoformat(raw)
        # Ensure timezone-aware (some responses omit offset)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        # Fall back to date-only (e.g. "2024-01-15") — treat as midnight UTC
        return datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Todoist
# ---------------------------------------------------------------------------


class TodoistTask(BaseModel):
    """Represents a Todoist task.

    Attributes:
        id: Task ID.
        content: Task description.
        project_id: Project the task belongs to.
        due_string: Human-readable due date string.
        url: URL to the task in Todoist.
        status: Creation status.
    """

    id: str
    content: str
    project_id: str = ""
    due_string: str = ""
    url: str = ""
    status: str = "created"


class TodoistTool:
    """Todoist integration via the REST API.

    Uses the todoist-api-python SDK for task management.
    Falls back to mock mode if no API token is provided.
    """

    def __init__(self, api_token: str | None = None) -> None:
        """Initialize the Todoist tool.

        Args:
            api_token: Todoist API token from SSM. If None, operates in mock mode.
        """
        self._api_token = api_token
        self._api: Any = None

        if api_token:
            self._init_client()

    def _init_client(self) -> None:
        """Initialize the Todoist API client."""
        try:
            from todoist_api_python.api import TodoistAPI

            self._api = TodoistAPI(self._api_token)
            logger.info("Todoist API client initialized.")
        except Exception as e:
            logger.error("Todoist client initialization failed: %s", e)
            self._api = None

    def add_task(
        self,
        content: str,
        project_id: str | None = None,
        due_string: str | None = None,
        priority: int = 1,
    ) -> dict[str, Any]:
        """Add a task to Todoist.

        Args:
            content: The task description.
            project_id: Optional Todoist project ID.
            due_string: Optional natural language due date (e.g. "tomorrow", "next Monday").
            priority: Task priority (1=normal, 4=urgent).

        Returns:
            Dict with task details (or mock response).
        """
        if not self._api:
            logger.warning("No Todoist API client — returning mock response.")
            return {
                "id": "mock-task-001",
                "content": content,
                "project_id": project_id or "inbox",
                "due_string": due_string or "",
                "status": "mock",
            }

        try:
            kwargs: dict[str, Any] = {"content": content, "priority": priority}
            if project_id:
                kwargs["project_id"] = project_id
            if due_string:
                kwargs["due_string"] = due_string

            task = self._api.add_task(**kwargs)
            result = TodoistTask(
                id=task.id,
                content=task.content,
                project_id=task.project_id or "",
                due_string=task.due.string if task.due else "",
                url=task.url,
                status="created",
            )
            logger.info("Todoist task created: %s", result.id)
            return result.model_dump()
        except Exception as e:
            logger.error("Todoist add_task failed: %s", e)
            return {"error": str(e), "content": content, "status": "failed"}

    def get_tasks(self, project_id: str | None = None) -> list[dict[str, Any]]:
        """Get active tasks from Todoist.

        Args:
            project_id: Optional project ID to filter by.

        Returns:
            List of task dicts.
        """
        if not self._api:
            logger.warning("No Todoist API client — returning mock tasks.")
            return [{"id": "mock-1", "content": "Mock task", "status": "mock"}]

        try:
            kwargs: dict[str, Any] = {}
            if project_id:
                kwargs["project_id"] = project_id

            tasks = self._api.get_tasks(**kwargs)
            return [
                TodoistTask(
                    id=t.id,
                    content=t.content,
                    project_id=t.project_id or "",
                    due_string=t.due.string if t.due else "",
                    url=t.url,
                    status="active",
                ).model_dump()
                for t in tasks
            ]
        except Exception as e:
            logger.error("Todoist get_tasks failed: %s", e)
            return [{"error": str(e), "status": "failed"}]


# ---------------------------------------------------------------------------
# Monarch Money (v0: Interface only, mocked)
# ---------------------------------------------------------------------------


class MonarchMoneyTool:
    """Monarch Money integration — mocked for v0.

    Defines the interface for future implementation.
    When implemented, will use the Monarch Money API for
    spending tracking and account balance queries.
    """

    def get_spending_summary(
        self, start: datetime, end: datetime
    ) -> dict[str, Any]:
        """Get a spending summary for a date range.

        Args:
            start: Start date.
            end: End date.

        Returns:
            Dict with spending categories and totals.
        """
        logger.info("Monarch Money is mocked for v0.")
        return {
            "period": {"start": start.isoformat(), "end": end.isoformat()},
            "total_spent": 0.0,
            "categories": [],
            "status": "mocked",
        }

    def get_account_balances(self) -> dict[str, Any]:
        """Get current account balances.

        Returns:
            Dict with account balances.
        """
        logger.info("Monarch Money is mocked for v0.")
        return {"accounts": [], "net_worth": 0.0, "status": "mocked"}
