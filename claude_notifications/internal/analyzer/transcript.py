"""Transcript analysis for determining notification status."""

import os
from typing import List, Optional, Tuple

from ..analyzer import Status
from ..config import Config
from ..pkg import jsonl as jsonl_pkg


ACTIVE_TOOLS = ["Write", "Edit", "Bash", "NotebookEdit", "SlashCommand", "KillShell"]
QUESTION_TOOLS = ["AskUserQuestion"]
PLANNING_TOOLS = ["ExitPlanMode", "TodoWrite"]
PASSIVE_TOOLS = ["Read", "Grep", "Glob", "WebFetch", "WebSearch", "Search", "Fetch", "Task"]


def analyze_transcript(transcript_path: str, cfg: Config) -> Tuple[Status, List[jsonl_pkg.Message]]:
    """Analyze a transcript file and determine the current status."""
    status, messages, _ = analyze_transcript_with_messages(transcript_path, cfg)
    return status, messages


def analyze_transcript_with_messages(transcript_path: str, cfg: Config) -> Tuple[Status, List[jsonl_pkg.Message], Optional[str]]:
    """Analyze a transcript and also return the parsed messages.

    This allows callers to reuse the messages for summary generation.
    """
    if not os.path.exists(transcript_path):
        return Status.UNKNOWN, [], None

    messages = jsonl_pkg.parse_file(transcript_path)
    if not messages:
        return Status.UNKNOWN, [], None

    # PRIORITY CHECK 1: Session limit reached
    if _detect_session_limit_reached(messages):
        return Status.SESSION_LIMIT_REACHED, messages, None

    # PRIORITY CHECK 2: API errors
    api_status = _detect_api_errors(messages)
    if api_status != Status.UNKNOWN:
        return api_status, messages, None

    # Find last user message timestamp
    user_ts = jsonl_pkg.get_last_user_timestamp(messages)

    # Filter assistant messages AFTER last user message
    filtered_messages = jsonl_pkg.filter_messages_after_timestamp(messages, user_ts)

    if not filtered_messages:
        return Status.UNKNOWN, messages, None

    # Take last 15 messages (temporal window)
    recent_messages = filtered_messages
    if len(filtered_messages) > 15:
        recent_messages = filtered_messages[-15:]

    # Extract tools
    tools = jsonl_pkg.extract_tools(recent_messages)

    # STATE MACHINE LOGIC

    if tools:
        last_tool = jsonl_pkg.get_last_tool(tools)

        # 1a. Last tool is ExitPlanMode -> plan just created
        if last_tool == "ExitPlanMode":
            return Status.PLAN_READY, messages, None

        # 1b. Last tool is AskUserQuestion -> waiting for user
        if last_tool == "AskUserQuestion":
            return Status.QUESTION, messages, None

        # 1c. ExitPlanMode exists AND tools after it -> plan executed
        exit_plan_pos = jsonl_pkg.find_tool_position(tools, "ExitPlanMode")
        if exit_plan_pos >= 0:
            tools_after = jsonl_pkg.count_tools_after_position(tools, exit_plan_pos)
            if tools_after > 0:
                return Status.TASK_COMPLETE, messages, None

        # 1d. Review detection
        read_like_tools = ["Read", "Grep", "Glob"]
        read_like_count = jsonl_pkg.count_tools_by_names(tools, read_like_tools)
        has_active = jsonl_pkg.has_any_active_tool(tools, ACTIVE_TOOLS)

        if read_like_count >= 1 and not has_active:
            recent_text = jsonl_pkg.extract_recent_text(recent_messages, 5)
            if len(recent_text) > 200:
                return Status.REVIEW_COMPLETE, messages, None

        # 1e. Last tool is active (Write/Edit/Bash) -> work completed
        if last_tool in ACTIVE_TOOLS:
            return Status.TASK_COMPLETE, messages, None

        # 1f. Any tool usage at all -> likely task completed
        return Status.TASK_COMPLETE, messages, None

    # 2. No tools found
    # If notifyOnTextResponse is enabled (default: true), treat as task_complete
    if cfg.notifications.notify_on_text_response is not False:
        return Status.TASK_COMPLETE, messages, None

    return Status.UNKNOWN, messages, None


def get_status_for_pre_tool_use(tool_name: str) -> Status:
    """Determine status for PreToolUse hook.

    Called BEFORE tool execution, so we only have the tool name.
    """
    if tool_name == "ExitPlanMode":
        return Status.PLAN_READY
    if tool_name == "AskUserQuestion":
        return Status.QUESTION
    return Status.UNKNOWN


def _detect_session_limit_reached(messages: List[jsonl_pkg.Message]) -> bool:
    """Check if the last assistant messages contain 'Session limit reached'."""
    recent_messages = jsonl_pkg.get_last_assistant_messages(messages, 3)
    if not recent_messages:
        return False

    texts = jsonl_pkg.extract_text_from_messages(recent_messages)

    for text in texts:
        text_lower = text.lower()
        if "session limit reached" in text_lower:
            return True

    return False


def _detect_api_errors(messages: List[jsonl_pkg.Message]) -> Status:
    """Check for API errors using the isApiErrorMessage flag.

    Returns the specific error status or Status.UNKNOWN.
    """
    if not jsonl_pkg.has_recent_api_error(messages):
        return Status.UNKNOWN

    error_messages = jsonl_pkg.get_last_api_error_messages(messages, 3)
    if not error_messages:
        return Status.UNKNOWN

    last_error = error_messages[-1]

    # Primary check: use structured error field
    if last_error.error == "authentication_failed":
        return Status.API_ERROR

    # Fallback: check text content for 401 indicators
    texts = jsonl_pkg.extract_text_from_messages([last_error])
    for text in texts:
        text_lower = text.lower()
        if "401" in text and ("authentication_error" in text_lower or "run /login" in text_lower):
            return Status.API_ERROR

    # Any other API error
    return Status.API_ERROR_OVERLOADED
