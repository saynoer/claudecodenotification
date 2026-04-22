"""JSONL transcript parsing package."""

from .parser import (
    Content,
    Message,
    MessageContent,
    MessageContent,
    ToolUse,
    parse_file,
    parse,
    get_last_api_error_messages,
    has_recent_api_error,
    get_last_assistant_messages,
    extract_tools,
    get_last_tool,
    count_tools_after_position,
    find_tool_position,
    extract_text_from_messages,
    find_last_tool_use,
    extract_tool_input,
    get_last_user_timestamp,
    get_last_assistant_timestamp,
    filter_messages_after_timestamp,
    filter_assistant_messages,
    count_tools_by_names,
    has_any_active_tool,
    extract_recent_text,
)

# Aliases for compatibility (snake_case -> PascalCase)
ParseFile = parse_file
Parse = parse
GetLastApiErrorMessages = get_last_api_error_messages
HasRecentApiError = has_recent_api_error
GetLastAssistantMessages = get_last_assistant_messages
ExtractTools = extract_tools
GetLastTool = get_last_tool
CountToolsAfterPosition = count_tools_after_position
FindToolPosition = find_tool_position
ExtractTextFromMessages = extract_text_from_messages
FindLastToolUse = find_last_tool_use
ExtractToolInput = extract_tool_input
GetLastUserTimestamp = get_last_user_timestamp
GetLastAssistantTimestamp = get_last_assistant_timestamp
FilterMessagesAfterTimestamp = filter_messages_after_timestamp
CountToolsByNames = count_tools_by_names
HasAnyActiveTool = has_any_active_tool
ExtractRecentText = extract_recent_text
