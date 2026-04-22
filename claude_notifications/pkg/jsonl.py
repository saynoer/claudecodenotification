"""JSONL message parsing for Claude Code transcripts."""

import json
import os
import time
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any, Union


@dataclass
class Message:
    """Represents a Claude Code transcript message."""
    parent_uuid: str = ""
    type: str = ""
    message: "MessageContent" = field(default_factory=MessageContent)
    timestamp: str = ""
    is_api_error_message: bool = False
    error: str = ""


@dataclass
class MessageContent:
    """Represents the content of a message."""
    role: str = ""
    content: List["Content"] = field(default_factory=list)
    content_string: str = ""


@dataclass
class Content:
    """Represents a content block in a message."""
    type: str = ""
    name: str = ""
    text: str = ""
    input: Dict[str, Any] = field(default_factory=dict)


def parse_file(path: str) -> List[Message]:
    """Parse a JSONL file and return all messages."""
    if not os.path.exists(path):
        return []

    messages = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\r\n')
            if not line:
                continue
            try:
                msg = parse_message(line)
                if msg:
                    messages.append(msg)
            except json.JSONDecodeError:
                continue
    return messages


def parse_message(line: str) -> Optional[Message]:
    """Parse a single JSON line into a Message."""
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None

    msg = Message()
    msg.parent_uuid = data.get('parentUuid', '')
    msg.type = data.get('type', '')
    msg.timestamp = data.get('timestamp', '')
    msg.is_api_error_message = data.get('isApiErrorMessage', False)
    msg.error = data.get('error', '')

    # Parse message content
    if 'message' in data:
        msg_data = data['message']
        if isinstance(msg_data, dict):
            msg.message.role = msg_data.get('role', '')
            content = msg_data.get('content')
            if isinstance(content, str):
                msg.message.content_string = content
            elif isinstance(content, list):
                for item in content:
                    c = Content()
                    c.type = item.get('type', '')
                    c.name = item.get('name', '')
                    c.text = item.get('text', '')
                    c.input = item.get('input', {})
                    msg.message.content.append(c)

    return msg


def get_last_api_error_messages(messages: List[Message], count: int) -> List[Message]:
    """Return the last N messages with isApiErrorMessage=True."""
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
    assistant_messages = [msg for msg in messages if msg.type == 'assistant']
    if len(assistant_messages) <= count:
        return assistant_messages
    return assistant_messages[-count:]


def extract_tools(messages: List[Message]) -> List["ToolUse"]:
    """Extract all tools from messages with their positions."""
    tools = []
    for pos, msg in enumerate(messages):
        for content in msg.message.content:
            if content.type == 'tool_use':
                tools.append(ToolUse(position=pos, name=content.name))
    return tools


@dataclass
class ToolUse:
    """Represents a tool use with its position."""
    position: int
    name: str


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
            if content.type == 'text' and content.text:
                texts.append(content.text)
    return texts


def find_last_tool_use(messages: List[Message], tool_name: str) -> Optional[Content]:
    """Find the last occurrence of a specific tool use in messages."""
    last_tool = None
    for msg in messages:
        if msg.type != 'assistant':
            continue
        for i, content in enumerate(msg.message.content):
            if content.type == 'tool_use' and content.name == tool_name:
                last_tool = msg.message.content[i]
    return last_tool


def extract_tool_input(messages: List[Message], tool_name: str) -> Dict[str, Any]:
    """Extract the input parameters from a specific tool use."""
    tool = find_last_tool_use(messages, tool_name)
    if tool is None:
        return {}
    return tool.input


def get_last_user_timestamp(messages: List[Message]) -> str:
    """Return the timestamp of the last user message with text content."""
    for msg in reversed(messages):
        if msg.type == 'user':
            if msg.message.content_string:
                return msg.timestamp
            if msg.message.content and msg.message.content[0].type == 'text':
                return msg.timestamp
    return ""


def get_last_assistant_timestamp(messages: List[Message]) -> str:
    """Return the timestamp of the last assistant message."""
    for msg in reversed(messages):
        if msg.type == 'assistant':
            return msg.timestamp
    return ""


def filter_messages_after_timestamp(messages: List[Message], after_timestamp: str) -> List[Message]:
    """Filter messages that occurred after given timestamp."""
    if not after_timestamp:
        return [msg for msg in messages if msg.type == 'assistant']

    try:
        after_time = time.strptime(after_timestamp, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return [msg for msg in messages if msg.type == 'assistant']

    filtered = []
    for msg in messages:
        if msg.type != 'assistant':
            continue
        if not msg.timestamp:
            continue
        try:
            msg_time = time.strptime(msg.timestamp, "%Y-%m-%dT%H:%M:%S%z")
            if msg_time > after_time:
                filtered.append(msg)
        except ValueError:
            continue
    return filtered


def count_tools_by_names(tools: List[ToolUse], names: List[str]) -> int:
    """Count tools matching any of the given names."""
    return sum(1 for tool in tools if tool.name in names)


def has_any_active_tool(tools: List[ToolUse], active_tools: List[str]) -> bool:
    """Check if any active tool was used."""
    return any(tool.name in active_tools for tool in tools)


def extract_recent_text(messages: List[Message], count: int) -> str:
    """Extract concatenated text from last N assistant messages."""
    recent_messages = get_last_assistant_messages(messages, count)
    texts = extract_text_from_messages(recent_messages)
    return " ".join(texts)
