"""Analyzer state machine for notification status detection."""
from typing import Optional

from pkg.jsonl.parser import (
    Message,
    extract_tools,
    get_last_tool,
    count_tools_after_position,
    find_tool_position,
    count_tools_by_names,
    has_any_active_tool,
    extract_recent_text,
    get_last_user_timestamp,
    filter_messages_after_timestamp,
    get_last_assistant_messages,
    extract_text_from_messages,
    has_recent_api_error,
    get_last_api_error_messages,
)

# Tool categories for state machine classification
ACTIVE_TOOLS = ["Write", "Edit", "Bash", "NotebookEdit", "SlashCommand", "KillShell"]
QUESTION_TOOLS = ["AskUserQuestion"]
PLANNING_TOOLS = ["ExitPlanMode", "TodoWrite"]
PASSIVE_TOOLS = ["Read", "Grep", "Glob", "WebFetch", "WebSearch", "Search", "Fetch", "Task"]


class Status:
    """Represents the current task status."""
    TASK_COMPLETE = "task_complete"
    REVIEW_COMPLETE = "review_complete"
    QUESTION = "question"
    PLAN_READY = "plan_ready"
    SESSION_LIMIT_REACHED = "session_limit_reached"
    API_ERROR = "api_error"
    API_ERROR_OVERLOADED = "api_error_overloaded"
    UNKNOWN = "unknown"


def contains_ignore_case(s: str, substr: str) -> bool:
    """Check if string contains substring (case insensitive)."""
    return substr.lower() in s.lower()


def analyze_transcript(transcript_path: str, cfg) -> tuple:
    """Analyze a transcript file and determine the current status.

    Returns (status, messages, error).
    """
    return analyze_transcript_with_messages(transcript_path, cfg)


def analyze_transcript_with_messages(transcript_path: str, cfg) -> tuple:
    """Analyze a transcript and also return the parsed messages.

    This allows callers to reuse the messages (e.g., for summary generation)
    without re-reading the file.

    Returns (status, messages, error).
    """
    import jsonl

    # Parse JSONL file
    try:
        messages = jsonl.parse_file(transcript_path)
    except Exception as e:
        return Status.UNKNOWN, [], str(e)

    # PRIORITY CHECK 1: Session limit reached
    if detect_session_limit_reached(messages):
        return Status.SESSION_LIMIT_REACHED, messages, None

    # PRIORITY CHECK 2: API errors
    api_status = detect_api_errors(messages)
    if api_status != Status.UNKNOWN:
        return api_status, messages, None

    # Find last user message timestamp
    # This ensures we only analyze tools from the CURRENT response,
    # not from previous user requests (avoids "ghost" ExitPlanMode problem)
    user_ts = get_last_user_timestamp(messages)

    # Filter assistant messages AFTER last user message
    filtered_messages = filter_messages_after_timestamp(messages, user_ts)

    if not filtered_messages:
        return Status.UNKNOWN, messages, None

    # Take last 15 messages (temporal window) from filtered set
    recent_messages = filtered_messages
    if len(filtered_messages) > 15:
        recent_messages = filtered_messages[-15:]

    # Extract tools with positions
    tools = extract_tools(recent_messages)

    # STATE MACHINE LOGIC - tool-based detection only

    # 1. If we have tools, analyze them
    if tools:
        last_tool = get_last_tool(tools)

        # 1a. Last tool is ExitPlanMode → plan just created
        if last_tool == "ExitPlanMode":
            return Status.PLAN_READY, messages, None

        # 1b. Last tool is AskUserQuestion → waiting for user
        if last_tool == "AskUserQuestion":
            return Status.QUESTION, messages, None

        # 1c. ExitPlanMode exists AND tools after it → plan executed
        exit_plan_pos = find_tool_position(tools, "ExitPlanMode")
        if exit_plan_pos >= 0:
            tools_after = count_tools_after_position(tools, exit_plan_pos)
            if tools_after > 0:
                return Status.TASK_COMPLETE, messages, None

        # 1d. Review detection: only read-like tools + long text response
        read_like_tools = ["Read", "Grep", "Glob"]
        read_like_count = count_tools_by_names(tools, read_like_tools)
        has_active = has_any_active_tool(tools, ACTIVE_TOOLS)

        if read_like_count >= 1 and not has_active:
            recent_text = extract_recent_text(recent_messages, 5)
            if len(recent_text) > 200:
                return Status.REVIEW_COMPLETE, messages, None

        # 1e. Last tool is active (Write/Edit/Bash) → work completed
        if last_tool in ACTIVE_TOOLS:
            return Status.TASK_COMPLETE, messages, None

        # 1f. Any tool usage at all → likely task completed
        return Status.TASK_COMPLETE, messages, None

    # 2. No tools found
    # If notifyOnTextResponse is enabled (default: true), treat as task_complete
    if cfg.should_notify_on_text_response():
        return Status.TASK_COMPLETE, messages, None

    return Status.UNKNOWN, messages, None


def get_status_for_pre_tool_use(tool_name: str) -> str:
    """Determine status for PreToolUse hook.

    This is called BEFORE tool execution, so we only have the tool name.
    """
    if tool_name == "ExitPlanMode":
        return Status.PLAN_READY
    if tool_name == "AskUserQuestion":
        return Status.QUESTION
    return Status.UNKNOWN


def detect_session_limit_reached(messages: list) -> bool:
    """Check if the last assistant messages contain 'Session limit reached'."""
    # Check last 3 assistant messages for the session limit text
    recent_messages = get_last_assistant_messages(messages, 3)
    if not recent_messages:
        return False

    # Extract text from recent messages
    texts = extract_text_from_messages(recent_messages)

    # Check each text for the session limit phrase
    for text in texts:
        if contains_ignore_case(text, "Session limit reached") or \
           contains_ignore_case(text, "session limit has been reached"):
            return True

    return False


def detect_api_errors(messages: list) -> str:
    """Check for API errors using the isApiErrorMessage flag in JSONL.

    Claude Code sets isApiErrorMessage=true on synthetic assistant messages
    when the API returns an error (400, 401, 429, 500, 529, etc).
    Returns the specific error status or StatusUnknown if no API error found.
    """
    # Check if there are any recent API error messages (after last user message)
    if not has_recent_api_error(messages):
        return Status.UNKNOWN

    # Get the last API error messages to determine the type
    error_messages = get_last_api_error_messages(messages, 3)
    if not error_messages:
        return Status.UNKNOWN

    # Check the last error message to determine the type
    last_error = error_messages[-1]

    # Primary check: use the structured "error" field from JSONL
    # Real values: "authentication_failed" for 401, "unknown" for others
    if last_error.error == "authentication_failed":
        return Status.API_ERROR

    # Fallback: check text content for 401 indicators
    texts = extract_text_from_messages([last_error])
    for text in texts:
        if contains_ignore_case(text, "401") and \
           (contains_ignore_case(text, "authentication_error") or
            contains_ignore_case(text, "run /login")):
            return Status.API_ERROR

    # Any other API error (400, 429, 500, 529, connection error, etc.)
    return Status.API_ERROR_OVERLOADED