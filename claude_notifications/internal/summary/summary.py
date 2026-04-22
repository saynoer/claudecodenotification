"""Message text generation from Claude Code transcript messages."""

import os
import re
import time
from typing import List, Optional, Tuple

from ..analyzer import Status
from ..config import Config
from ..platform import expand_env
from ...pkg.jsonl import parser as jsonl_pkg


# Message window sizes for different notification types
QUESTION_MESSAGES_WINDOW = 8
REVIEW_MESSAGES_WINDOW = 5
TASK_MESSAGES_WINDOW = 5

# Regex patterns for markdown cleanup
CODE_BLOCK_PATTERN = re.compile(r'```[\s\S]*?```')
LINK_PATTERN = re.compile(r'\[([^\]]+)\]\([^\)]+\)')
IMAGE_PATTERN = re.compile(r'!\[([^\]]*)\]\([^\)]+\)')
BOLD_PATTERN = re.compile(r'(\*\*|__)(.+?)(\*\*|__)')
ITALIC_PATTERN = re.compile(r'(\*|_)([^*_]+)(\*|_)')
STRIKETHROUGH_PATTERN = re.compile(r'~~(.+?)~~')
HEADER_PATTERN = re.compile(r'^#+\s*')
BULLET_PATTERN = re.compile(r'^[-*•]\s*')
BACKTICK_PATTERN = re.compile('`')
MULTI_SPACE_PATTERN = re.compile(r'\s+')
BLOCKQUOTE_PATTERN = re.compile(r'^>\s*')
EMOJI_PATTERN = re.compile(r'^[^\w\s]+\s*')


def get_recent_assistant_messages(messages: List[jsonl_pkg.Message], limit: int) -> List[jsonl_pkg.Message]:
    """Extract recent assistant messages from current response.

    Filters by last user timestamp to ensure we only get messages from
    the CURRENT response, not from previous user requests.
    """
    user_ts = jsonl_pkg.get_last_user_timestamp(messages)
    filtered = jsonl_pkg.filter_messages_after_timestamp(messages, user_ts)

    if filtered:
        if len(filtered) > limit:
            return filtered[-limit:]
        return filtered

    return jsonl_pkg.get_last_assistant_messages(messages, limit)


def generate_from_messages(messages: List[jsonl_pkg.Message], status: Status, cfg: Config) -> str:
    """Generate a status-specific summary from already-parsed messages.

    Returns the joined "<body> <actions>" string.
    """
    body, actions = generate_from_messages_structured(messages, status, cfg)
    if actions:
        return f"{body} {actions}"
    return body


def generate_from_messages_structured(messages: List[jsonl_pkg.Message], status: Status, cfg: Config) -> Tuple[str, str]:
    """Generate body and action summary separately.

    Webhook formatters that render structured layouts use this.
    """
    if not messages:
        return get_default_message(status, cfg), ""

    if status == Status.API_ERROR:
        return generate_api_error_body(), ""
    elif status == Status.API_ERROR_OVERLOADED:
        return generate_api_error_overloaded_body(messages), ""

    actions = _get_actions_string(messages)

    if status == Status.QUESTION:
        body = _generate_question_body(messages)
    elif status == Status.PLAN_READY:
        body = _generate_plan_body(messages)
    elif status == Status.REVIEW_COMPLETE:
        body = _generate_review_body(messages)
    elif status == Status.TASK_COMPLETE:
        body = _generate_task_body(messages, cfg)
    elif status == Status.SESSION_LIMIT_REACHED:
        body = "Session limit reached. Please start a new conversation."
    else:
        body = _generate_task_body(messages, cfg)

    return body, actions


def generate_from_transcript(transcript_path: str, status: Status, cfg: Config) -> str:
    """Generate a status-specific summary from transcript."""
    messages = jsonl_pkg.parse_file(transcript_path)
    if not messages:
        return get_default_message(status, cfg)
    return generate_from_messages(messages, status, cfg)


def _generate_question_body(messages: List[jsonl_pkg.Message]) -> str:
    """Generate body text for question status."""
    question, is_recent = _extract_ask_user_question(messages)
    if question and is_recent:
        return _truncate_text(clean_markdown(question), 150)

    recent_messages = get_recent_assistant_messages(messages, QUESTION_MESSAGES_WINDOW)
    texts = jsonl_pkg.extract_text_from_messages(recent_messages)

    # Find texts with "?" and prioritize short ones
    question_texts = [t for t in texts if '?' in t]
    if question_texts:
        shortest = question_texts[0]
        for q in question_texts:
            if len(q) < len(shortest) and len(q) > 10:
                shortest = q
        return _truncate_text(clean_markdown(shortest), 150)

    if texts:
        last_text = texts[-1]
        cleaned = clean_markdown(last_text)
        first_sentence = _extract_first_sentence(cleaned)
        if len(first_sentence) > 10:
            return _truncate_text(first_sentence, 150)

    return "Claude needs your input to continue"


def _generate_plan_body(messages: List[jsonl_pkg.Message]) -> str:
    """Generate body text for plan_ready status."""
    plan = _extract_exit_plan_mode_plan(messages)
    if plan:
        for line in plan.split('\n'):
            cleaned = clean_markdown(line.strip())
            if cleaned:
                return _truncate_text(cleaned, 150)
    return "Plan is ready for review"


def _generate_review_body(messages: List[jsonl_pkg.Message]) -> str:
    """Generate body text for review_complete status."""
    recent_messages = get_recent_assistant_messages(messages, REVIEW_MESSAGES_WINDOW)
    texts = jsonl_pkg.extract_text_from_messages(recent_messages)
    combined = " ".join(texts)

    review_keywords = ["review", "анализ", "проверка", "analyzed", "analysis"]
    for keyword in review_keywords:
        if keyword.lower() in combined.lower():
            for text in texts:
                if keyword.lower() in text.lower():
                    return _truncate_text(clean_markdown(text), 150)

    # Count Read tool usage
    read_count = 0
    for msg in recent_messages:
        for content in msg.message.content:
            if content.type == "tool_use" and content.name == "Read":
                read_count += 1

    if read_count > 0:
        noun = "file" if read_count == 1 else "files"
        return f"Reviewed {read_count} {noun}"

    return "Code review completed"


def _generate_task_body(messages: List[jsonl_pkg.Message], cfg: Config) -> str:
    """Generate body text for task_complete status."""
    recent_messages = get_recent_assistant_messages(messages, TASK_MESSAGES_WINDOW)
    if not recent_messages:
        return get_default_message(Status.TASK_COMPLETE, cfg)

    texts = jsonl_pkg.extract_text_from_messages(recent_messages)
    if texts:
        last_text = texts[-1]
        cleaned = clean_markdown(last_text)
        if len(cleaned) >= 150:
            message_text = _extract_first_sentence(cleaned)
        else:
            message_text = cleaned
        return _truncate_text(message_text, 150)

    return "Task completed successfully"


def _generate_api_error_body() -> str:
    """Return body text for api_error (401 authentication) status."""
    return "Please run /login"


def _generate_api_error_overloaded_body(messages: List[jsonl_pkg.Message]) -> str:
    """Extract actual error text from API error message."""
    error_messages = jsonl_pkg.get_last_api_error_messages(messages, 1)
    if error_messages:
        for msg in error_messages:
            for text in jsonl_pkg.extract_text_from_messages([msg]):
                cleaned = clean_markdown(text.strip())
                if cleaned:
                    return _truncate_text(cleaned, 150)
    return "API error occurred"


def _extract_ask_user_question(messages: List[jsonl_pkg.Message]) -> Tuple[str, bool]:
    """Extract the last AskUserQuestion with recency check.

    Returns (question, isRecent).
    """
    question_text = ""
    question_timestamp = ""

    for msg in reversed(messages):
        if msg.type != "assistant":
            continue

        for content in msg.message.content:
            if content.type == "tool_use" and content.name == "AskUserQuestion":
                questions = content.input.get("questions", [])
                if questions and isinstance(questions[0], dict):
                    qtext = questions[0].get("question", "")
                    if qtext:
                        question_text = qtext
                        question_timestamp = msg.timestamp
                        break
        if question_text:
            break

    if not question_text:
        return "", False

    # Check recency (60s window)
    last_assistant_ts = jsonl_pkg.get_last_assistant_timestamp(messages)
    if not last_assistant_ts or not question_timestamp:
        return question_text, False

    try:
        question_time = time.strptime(question_timestamp, "%Y-%m-%dT%H:%M:%S%z")
        last_time = time.strptime(last_assistant_ts, "%Y-%m-%dT%H:%M:%S%z")
        age = time.mktime(last_time) - time.mktime(question_time)
        return question_text, 0 <= age <= 60
    except ValueError:
        return question_text, False


def _extract_exit_plan_mode_plan(messages: List[jsonl_pkg.Message]) -> str:
    """Extract plan text from ExitPlanMode tool."""
    tool_input = jsonl_pkg.extract_tool_input(messages, "ExitPlanMode")
    if isinstance(tool_input, dict):
        plan = tool_input.get("plan", "")
        if plan:
            return plan
    return ""


def _calculate_duration(messages: List[jsonl_pkg.Message]) -> str:
    """Calculate duration between last user and last assistant messages."""
    user_ts = jsonl_pkg.get_last_user_timestamp(messages)
    assistant_ts = jsonl_pkg.get_last_assistant_timestamp(messages)

    if not user_ts or not assistant_ts:
        return ""

    try:
        user_time = time.strptime(user_ts, "%Y-%m-%dT%H:%M:%S%z")
        assistant_time = time.strptime(assistant_ts, "%Y-%m-%dT%H:%M:%S%z")
        duration = time.mktime(assistant_time) - time.mktime(user_time)
        if duration < 0:
            return ""
        return _format_duration(duration)
    except ValueError:
        return ""


def _format_duration(seconds: float) -> str:
    """Format duration into human-readable string."""
    seconds = int(seconds)

    if seconds < 60:
        return f"⏱ {seconds}s"

    minutes = seconds // 60
    secs = seconds % 60

    if minutes < 60:
        if secs > 0:
            return f"⏱ {minutes}m {secs}s"
        return f"⏱ {minutes}m"

    hours = minutes // 60
    mins = minutes % 60

    if mins > 0:
        return f"⏱ {hours}h {mins}m"
    return f"⏱ {hours}h"


def _count_tools_by_type(messages: List[jsonl_pkg.Message]) -> dict:
    """Count tools since last user message."""
    counts = {}

    user_ts = jsonl_pkg.get_last_user_timestamp(messages)
    since_time = None
    if user_ts:
        try:
            since_time = time.strptime(user_ts, "%Y-%m-%dT%H:%M:%S%z")
        except ValueError:
            pass

    for msg in messages:
        if msg.type != "assistant":
            continue

        if since_time and msg.timestamp:
            try:
                msg_time = time.strptime(msg.timestamp, "%Y-%m-%dT%H:%M:%S%z")
                if msg_time < since_time:
                    continue
            except ValueError:
                continue

        for content in msg.message.content:
            if content.type == "tool_use":
                name = content.name
                counts[name] = counts.get(name, 0) + 1

    return counts


def _get_actions_string(messages: List[jsonl_pkg.Message]) -> str:
    """Calculate duration, counts tools, and return formatted actions string."""
    return _build_actions_string(_count_tools_by_type(messages), _calculate_duration(messages))


def _build_actions_string(tool_counts: dict, duration: str) -> str:
    """Build actions summary with tool counts and duration."""
    parts = []

    if tool_counts.get("Write", 0) > 0:
        parts.append(f"📝 {tool_counts['Write']} new")
    if tool_counts.get("Edit", 0) > 0:
        parts.append(f"✏️ {tool_counts['Edit']} edited")
    if tool_counts.get("Bash", 0) > 0:
        parts.append(f"▶ {tool_counts['Bash']} cmds")

    if duration:
        parts.append(duration)

    if not parts:
        return ""

    return "  ".join(parts)


def _extract_first_sentence(text: str) -> str:
    """Extract first sentence, trying to include second if too short."""
    min_sentence_length = 20
    max_length = 200

    sentences = []
    current_start = 0
    runes = list(text)
    found_period = False

    for i, char in enumerate(runes):
        if char in '.!?':
            if char == '.':
                # Skip version numbers like v1.6.0
                if i > 0 and runes[i-1].isdigit():
                    continue
                if i+1 < len(runes) and runes[i+1].isdigit():
                    continue
                if i+1 < len(runes) and runes[i+1] not in '  \n':
                    continue

            sentence = ''.join(runes[current_start:i+1]).strip()
            if sentence:
                sentences.append(sentence)
                current_start = i + 1

                total_length = len(' '.join(sentences))
                if len(sentences) == 1 and total_length < min_sentence_length and total_length < max_length:
                    continue

                if total_length >= max_length and len(sentences) > 1:
                    return ' '.join(sentences[:-1])

                return ' '.join(sentences)

    if sentences:
        return ' '.join(sentences)

    if len(runes) > 100:
        return ''.join(runes[:100])

    return text


def _truncate_text(text: str, max_len: int) -> str:
    """Truncate text to max_len, preferring sentence boundaries."""
    runes = list(text)
    if len(runes) <= max_len:
        return text

    search_text = ''.join(runes[:max_len])

    # Try sentence endings: ". ", "! ", "? ", ".\n", "!\n", "?\n"
    sentence_enders = [". ", "! ", "? ", ".\n", "!\n", "?\n"]
    last_sentence_end = -1

    for ender in sentence_enders:
        idx = search_text.find(ender)
        if idx > max_len // 3 and idx >= 0:
            last_sentence_end = idx
            break

    # Also check last char
    if last_sentence_end < 0 and len(search_text) > 0:
        last_char = search_text[-1]
        if last_char in '.!?':
            last_sentence_end = len(search_text) - 1

    if last_sentence_end >= 0:
        return search_text[:last_sentence_end+1].strip()

    # Try word boundary
    truncated = ''.join(runes[:max_len-3])
    last_space = truncated.rfind(' ')
    if last_space > max_len // 2:
        truncated = truncated[:last_space]

    return truncated + "..."


def clean_markdown(text: str) -> str:
    """Clean markdown formatting from text while preserving actual content."""
    # Remove code blocks
    text = CODE_BLOCK_PATTERN.sub('', text)

    # Convert images to alt text
    text = IMAGE_PATTERN.sub(r'\1', text)

    # Convert links to text
    text = LINK_PATTERN.sub(r'\1', text)

    # Remove strikethrough
    text = STRIKETHROUGH_PATTERN.sub(r'\1', text)

    # Remove bold
    text = BOLD_PATTERN.sub(r'\2', text)

    # Remove italic
    text = ITALIC_PATTERN.sub(r'\2', text)

    # Remove backticks
    text = BACKTICK_PATTERN.sub('', text)

    # Process line by line
    lines = text.split('\n')
    cleaned = []

    for line in lines:
        line = line.strip()
        if not line:
            continue

        line = HEADER_PATTERN.sub('', line)
        line = BLOCKQUOTE_PATTERN.sub('', line)
        line = BULLET_PATTERN.sub('', line)
        line = line.strip()

        if line:
            cleaned.append(line)

    result = ' '.join(cleaned)
    result = MULTI_SPACE_PATTERN.sub(' ', result)
    return result.strip()


def get_default_message(status: Status, cfg: Config) -> str:
    """Return a default message for a status."""
    if status.value in cfg.statuses:
        info = cfg.statuses[status.value]
        title = info.title
        # Remove emoji from title
        title = EMOJI_PATTERN.sub('', title).strip()
        return title
    return "Claude Code notification"


def generate_simple(status: Status, cfg: Config) -> str:
    """Generate a simple message based on status."""
    return get_default_message(status, cfg)
