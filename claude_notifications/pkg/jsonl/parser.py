"""Streaming JSONL parser for Claude Code transcripts."""
import json
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Content:
    """Represents a content block in a message."""
    type: str
    name: Optional[str] = None
    text: Optional[str] = None
    input: Optional[dict] = None


@dataclass
class MessageContent:
    """Represents the content of a message.

    Content can be either a string (user text messages) or an array (tool results, assistant messages).
    """
    role: str = ""
    content: List[Content] = field(default_factory=list)
    content_string: str = ""

    @classmethod
    def from_json(cls, data: dict) -> "MessageContent":
        """Create MessageContent from JSON data."""
        result = cls(role=data.get("role", ""))

        content = data.get("content")
        if content is None:
            pass
        elif isinstance(content, str):
            result.content_string = content
        elif isinstance(content, list):
            result.content = [Content(**item) for item in content if item]

        return result


@dataclass
class Message:
    """Represents a Claude Code transcript message."""
    parent_uuid: str = ""
    type: str = ""
    message: MessageContent = field(default_factory=MessageContent)
    timestamp: str = ""
    is_api_error_message: bool = False
    error: str = ""

    @classmethod
    def from_json(cls, data: dict) -> "Message":
        return cls(
            parent_uuid=data.get("parentUuid", ""),
            type=data.get("type", ""),
            message=MessageContent.from_json(data.get("message", {})),
            timestamp=data.get("timestamp", ""),
            is_api_error_message=data.get("isApiErrorMessage", False),
            error=data.get("error", ""),
        )


@dataclass
class ToolUse:
    """Represents a tool use with its position."""
    position: int
    name: str


def parse_file(path: str) -> List[Message]:
    """Parse a JSONL file and return all messages."""
    messages = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            try:
                data = json.loads(line)
                messages.append(Message.from_json(data))
            except json.JSONDecodeError:
                continue
    return messages


def parse(stream) -> List[Message]:
    """Parse JSONL from a reader and return all messages.

    Uses a buffer to handle arbitrarily long lines (e.g. base64-encoded images,
    large code diffs in Claude Code transcripts).
    """
    messages = []
    buffer = ""
    while True:
        chunk = stream.read(64 * 1024)  # 64KB buffer
        if not chunk:
            if buffer:
                try:
                    data = json.loads(buffer)
                    messages.append(Message.from_json(data))
                except json.JSONDecodeError:
                    pass
            break
        buffer += chunk

        # Process complete lines
        while '\n' in buffer:
            line, buffer = buffer.split('\n', 1)
            line = line.rstrip('\r\n')
            if line:
                try:
                    data = json.loads(line)
                    messages.append(Message.from_json(data))
                except json.JSONDecodeError:
                    continue

    return messages


def get_last_api_error_messages(messages: List[Message], count: int) -> List[Message]:
    """Return the last N messages with isApiErrorMessage=true."""
    error_messages = [msg for msg in messages if msg.is_api_error_message]
    if len(error_messages) <= count:
        return error_messages
    return error_messages[-count:]


def has_recent_api_error(messages: List[Message]) -> bool:
    """Check if there are API error messages after the last user message."""
    last_user_ts = get_last_user_timestamp(messages)

    for msg in reversed(messages):
        if msg.is_api_error_message:
            if not last_user_ts:
                return True
            if msg.timestamp >= last_user_ts:
                return True
    return False


def get_last_assistant_messages(messages: List[Message], count: int) -> List[Message]:
    """Return the last N assistant messages."""
    assistant_messages = [msg for msg in messages if msg.type == "assistant"]
    if len(assistant_messages) <= count:
        return assistant_messages
    return assistant_messages[-count:]


def extract_tools(messages: List[Message]) -> List[ToolUse]:
    """Extract all tools from messages with their positions."""
    tools = []
    for pos, msg in enumerate(messages):
        for content in msg.message.content:
            if content.type == "tool_use":
                tools.append(ToolUse(position=pos, name=content.name or ""))
    return tools


def get_last_tool(tools: List[ToolUse]) -> str:
    """Return the last tool used, or empty string if none."""
    if not tools:
        return ""
    return tools[-1].name


def count_tools_after_position(tools: List[ToolUse], position: int) -> int:
    """Count how many tools were used after a given position."""
    return sum(1 for tool in tools if tool.position > position)


def find_tool_position(tools: List[ToolUse], name: str) -> int:
    """Find the position of a tool by name (last occurrence). Returns -1 if not found."""
    position = -1
    for tool in tools:
        if tool.name == name:
            position = tool.position
    return position


def extract_text_from_messages(messages: List[Message]) -> List[str]:
    """Extract all text content from messages."""
    texts = []
    for msg in messages:
        for content in msg.message.content:
            if content.type == "text" and content.text:
                texts.append(content.text)
    return texts


def find_last_tool_use(messages: List[Message], tool_name: str) -> Optional[Content]:
    """Find the last occurrence of a specific tool use in messages. Returns None if not found."""
    last_tool = None
    for msg in messages:
        if msg.type != "assistant":
            continue
        for i, content in enumerate(msg.message.content):
            if content.type == "tool_use" and content.name == tool_name:
                last_tool = msg.message.content[i]
    return last_tool


def extract_tool_input(messages: List[Message], tool_name: str) -> dict:
    """Extract the input parameters from a specific tool use. Returns empty dict if not found."""
    tool = find_last_tool_use(messages, tool_name)
    if tool is None:
        return {}
    return tool.input or {}


def get_last_user_timestamp(messages: List[Message]) -> str:
    """Return the timestamp of the last user message with text content.

    Includes both string content (normal user messages) and array content with type="text"
    (interrupted tool use). Excludes tool_result messages.
    """
    for msg in reversed(messages):
        if msg.type == "user":
            # Check for string content (normal user text messages)
            if msg.message.content_string:
                return msg.timestamp
            # Check for array content with type="text" (interrupted tool use)
            if msg.message.content and msg.message.content[0].type == "text":
                return msg.timestamp
    return ""


def get_last_assistant_timestamp(messages: List[Message]) -> str:
    """Return the timestamp of the last assistant message."""
    for msg in reversed(messages):
        if msg.type == "assistant":
            return msg.timestamp
    return ""


def filter_messages_after_timestamp(messages: List[Message], after_timestamp: str) -> List[Message]:
    """Filter messages that occurred after given timestamp.

    Returns only assistant messages after the timestamp.
    This is used to filter messages to only those in the current response (after last user message).
    """
    from datetime import datetime

    if not after_timestamp:
        return filter_assistant_messages(messages)

    try:
        after_time = datetime.fromisoformat(after_timestamp.replace('Z', '+00:00'))
    except ValueError:
        return filter_assistant_messages(messages)

    filtered = []
    for msg in messages:
        if msg.type != "assistant":
            continue
        if not msg.timestamp:
            continue
        try:
            msg_time = datetime.fromisoformat(msg.timestamp.replace('Z', '+00:00'))
            if msg_time > after_time:
                filtered.append(msg)
        except ValueError:
            continue

    return filtered


def filter_assistant_messages(messages: List[Message]) -> List[Message]:
    """Return only assistant messages from the list."""
    return [msg for msg in messages if msg.type == "assistant"]


def count_tools_by_names(tools: List[ToolUse], names: List[str]) -> int:
    """Count tools matching any of the given names."""
    return sum(1 for tool in tools for name in names if tool.name == name)


def has_any_active_tool(tools: List[ToolUse], active_tools: List[str]) -> bool:
    """Check if any active tool was used."""
    return any(tool.name in active_tools for tool in tools)


def extract_recent_text(messages: List[Message], count: int) -> str:
    """Extract concatenated text from last N assistant messages."""
    recent_messages = get_last_assistant_messages(messages, count)
    texts = extract_text_from_messages(recent_messages)
    return " ".join(texts)