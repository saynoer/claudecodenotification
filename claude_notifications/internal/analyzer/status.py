"""Status constants for claude notifications."""

from enum import Enum
from typing import Literal


class Status(str, Enum):
    """Represents the current task status."""

    TASK_COMPLETE = "task_complete"
    REVIEW_COMPLETE = "review_complete"
    QUESTION = "question"
    PLAN_READY = "plan_ready"
    SESSION_LIMIT_REACHED = "session_limit_reached"
    API_ERROR = "api_error"
    API_ERROR_OVERLOADED = "api_error_overloaded"
    UNKNOWN = "unknown"


# Tool categories for state machine classification
ACTIVE_TOOLS = ["Write", "Edit", "Bash", "NotebookEdit", "SlashCommand", "KillShell"]
QUESTION_TOOLS = ["AskUserQuestion"]
PLANNING_TOOLS = ["ExitPlanMode", "TodoWrite"]
PASSIVE_TOOLS = ["Read", "Grep", "Glob", "WebFetch", "WebSearch", "Search", "Fetch", "Task"]
