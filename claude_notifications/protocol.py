"""Protocol parser for Claude Code hook events."""

import json
import sys
from dataclasses import dataclass, field
from enum import Enum
from typing import Generator, Optional


class NotificationType(Enum):
    TASK_COMPLETE = "task_complete"
    REVIEW_COMPLETE = "review_complete"
    QUESTION = "question"
    PLAN_READY = "plan_ready"
    SESSION_LIMIT = "session_limit"
    API_ERROR = "api_error"
    UNKNOWN = "unknown"


@dataclass
class HookEvent:
    event_type: str
    session_id: Optional[str] = None
    cwd: Optional[str] = None
    message: Optional[str] = None
    tool_name: Optional[str] = None
    notification_type: NotificationType = NotificationType.UNKNOWN
    raw_data: dict = field(default_factory=dict)


def parse_event(json_line: str) -> HookEvent:
    """Parse a JSON line into a HookEvent.

    Args:
        json_line: A JSON string representing a hook event.

    Returns:
        A HookEvent instance with parsed data.
    """
    try:
        data = json.loads(json_line)
    except json.JSONDecodeError:
        return HookEvent(event_type="unknown", raw_data={})

    hook_event_name = data.get("hook_event_name", "")
    session_id = data.get("session_id", "")
    cwd = data.get("cwd", "")
    tool_name = data.get("tool_name", "")
    message = data.get("message", "")

    if not hook_event_name:
        return HookEvent(
            event_type="unknown",
            session_id=session_id or None,
            cwd=cwd or None,
            raw_data=data,
        )

    notification_type = NotificationType.UNKNOWN
    if hook_event_name == "PreToolUse":
        if tool_name:
            notification_type = _get_notification_type_for_tool(tool_name)
    elif hook_event_name == "Notification":
        notification_type = NotificationType.QUESTION
    elif hook_event_name == "Stop":
        notification_type = NotificationType.TASK_COMPLETE
    elif hook_event_name == "SubagentStop":
        notification_type = NotificationType.TASK_COMPLETE

    return HookEvent(
        event_type=hook_event_name,
        session_id=session_id or None,
        cwd=cwd or None,
        message=message or None,
        tool_name=tool_name or None,
        notification_type=notification_type,
        raw_data=data,
    )


def _get_notification_type_for_tool(tool_name: str) -> NotificationType:
    """Determine notification type based on tool name."""
    if not tool_name:
        return NotificationType.UNKNOWN

    tool_lower = tool_name.lower()

    if "read" in tool_lower or "edit" in tool_lower or "write" in tool_lower or "create" in tool_lower:
        return NotificationType.TASK_COMPLETE
    elif "review" in tool_lower:
        return NotificationType.REVIEW_COMPLETE
    elif "plan" in tool_lower:
        return NotificationType.PLAN_READY
    elif "ask" in tool_lower or "confirm" in tool_lower or "choice" in tool_lower:
        return NotificationType.QUESTION

    return NotificationType.UNKNOWN


def read_stdin_events() -> Generator[HookEvent, None, None]:
    """Read hook events from stdin.

    Reads JSON lines from stdin until EOF, yielding HookEvent instances.

    Yields:
        HookEvent instances for each parsed line.
    """
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        yield parse_event(line)
