# Claude Notifications (Python) - Architecture Specification

## Overview

Claude Notifications is a Python re-implementation of the claude-notifications-go plugin for Claude Code. It provides smart desktop and webhook notifications for Claude Code task statuses with cross-platform support.

## Project Structure

```
claude-notifications-python/
├── claude_notifications/           # Main package
│   ├── __init__.py                 # Package initialization, version
│   ├── cli.py                      # CLI entry point
│   ├── internal/
│   │   ├── analyzer/               # Transcript analysis and status detection
│   │   ├── audio/                  # Audio playback with pygame
│   │   ├── config/                 # Configuration loading and validation
│   │   ├── daemon/                 # Linux D-Bus daemon for click-to-focus
│   │   ├── dedup/                  # Deduplication using file locks
│   │   ├── errorhandler/           # Panic recovery and error handling
│   │   ├── hooks/                  # Hook handler implementation
│   │   ├── logging/                # Logging utilities
│   │   ├── notifier/               # Desktop notifications (plyer)
│   │   ├── platform/              # Platform-specific utilities
│   │   ├── sessionname/           # Session label generation
│   │   ├── sounds/               # Sound file management
│   │   ├── state/                # Session state management
│   │   ├── summary/              # Message summarization
│   │   ├── teamstate/           # Team mode state management
│   │   └── webhook/             # Webhook sender with retry/circuit breaker
│   └── pkg/
│       └── jsonl/                # JSONL transcript parsing
├── bin/                          # Executable scripts
├── commands/                     # Claude Code slash commands
├── hooks/                        # Claude Code hook definitions
├── sounds/                       # Built-in notification sounds
├── .claude-plugin/               # Plugin manifest
├── SPEC.md                       # This specification
├── README.md                     # Setup and usage instructions
├── requirements.txt              # Python dependencies
└── pyproject.toml               # Package configuration
```

## Core Components

### 1. CLI Entry Point (cli.py)

The CLI handles these commands:
- `handle-hook <HookName>` - Process a Claude Code hook event
- `play-sound <path> [--volume V] [--device D]` - Play a sound file
- `daemon` - Run the Linux D-Bus daemon
- `focus-window <bundleID> <cwd>` - Focus a specific app window
- `version` - Show version information

### 2. Hook Handler (hooks/handler.py)

The `Handler` class processes hook events from Claude Code:
- **PreToolUse**: Detects `ExitPlanMode` (plan ready) and `AskUserQuestion` (question)
- **Notification**: Triggered for permission prompts
- **Stop**: Analyzes transcript to determine completion status
- **SubagentStop**: Handles subagent (Task tool) completions
- **TeammateIdle**: Team mode notification when all teammates are idle

### 3. Analyzer (analyzer/)

Determines notification status by analyzing Claude Code transcripts:

**Status Types:**
- `task_complete` - Active tool usage (Write/Edit/Bash) detected
- `review_complete` - Read-like tools only (Read/Grep/Glob) with substantial text
- `question` - AskUserQuestion tool or Notification hook
- `plan_ready` - ExitPlanMode tool
- `session_limit_reached` - "Session limit reached" text detected
- `api_error` - 401 authentication error
- `api_error_overloaded` - Other API errors (429, 500, 529)

**Tool Classification:**
- Active tools: Write, Edit, Bash, NotebookEdit, SlashCommand, KillShell
- Question tools: AskUserQuestion
- Planning tools: ExitPlanMode, TodoWrite
- Passive tools: Read, Grep, Glob, WebFetch, WebSearch, Search, Fetch, Task

### 4. Notifier (notifier/)

Cross-platform desktop notifications using plyer:
- macOS: Falls back to osascript if plyer fails
- Linux: Uses daemon for click-to-focus support
- Windows: Native toast notifications via plyer

Click-to-focus support:
- macOS: AX API via focus-window subcommand
- Linux: D-Bus daemon with compositor detection (GNOME/KDE/Sway/X11)

**Multiplexer Support:**
- tmux (including iTerm2 -CC integration)
- zellij
- kitty
- WezTerm

### 5. Audio (audio/)

Audio playback using pygame:
- Supported formats: MP3, WAV, FLAC, OGG, AIFF
- Volume control (0.0-1.0)
- Device selection
- Detached playback for non-blocking notifications

### 6. Configuration (config/)

Config file: `~/.claude/claude-notifications-python/config.json`

Configuration schema:
```json
{
  "notifications": {
    "desktop": {
      "enabled": true,
      "sound": true,
      "volume": 1.0,
      "audioDevice": "",
      "clickToFocus": true,
      "terminalBundleId": "",
      "appIcon": "${CLAUDE_PLUGIN_ROOT}/claude_icon.png"
    },
    "webhook": {
      "enabled": false,
      "preset": "slack",
      "url": "",
      "chat_id": "",
      "format": "json",
      "headers": {},
      "payloadFields": {},
      "retry": { "enabled": true, "maxAttempts": 3, "initialBackoff": "1s", "maxBackoff": "10s" },
      "circuitBreaker": { "enabled": true, "failureThreshold": 5, "timeout": "30s", "successThreshold": 2 },
      "rateLimit": { "enabled": true, "requestsPerMinute": 10 }
    },
    "suppressQuestionAfterTaskCompleteSeconds": 12,
    "suppressQuestionAfterAnyNotificationSeconds": 7,
    "notifyOnSubagentStop": false,
    "notifyOnTextResponse": true,
    "respectJudgeMode": true,
    "suppressFilters": []
  },
  "statuses": {
    "task_complete": { "title": "✅ Completed", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/task-complete.mp3" },
    "review_complete": { "title": "🔍 Review", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/review-complete.mp3" },
    "question": { "title": "❓ Question", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/question.mp3" },
    "plan_ready": { "title": "📋 Plan", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/plan-ready.mp3" },
    "session_limit_reached": { "title": "⏱️ Session Limit Reached", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/error.mp3" },
    "api_error": { "title": "🔴 API Error: 401", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/error.mp3" },
    "api_error_overloaded": { "title": "🔴 API Error", "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/error.mp3" }
  }
}
```

### 7. Deduplication (dedup/)

Two-phase locking mechanism:
1. **Early duplicate check**: Fast check of lock file age (<2s)
2. **Lock acquisition**: Atomic file creation with stale lock cleanup

Content-based deduplication:
- 5s TTL content locks prevent races between Stop and Notification hooks
- 180s message deduplication window

### 8. State Management (state/)

Per-session state stored in temp files:
- Last interactive tool (PlanReady/Question tracking)
- Task complete timestamp (for question suppression)
- Last notification time/status/message (for deduplication)

### 9. Webhook Sender (webhook/)

Async webhook notifications with professional patterns:

**Presets:** slack, discord, telegram, lark, custom

**Features:**
- Retry with exponential backoff
- Circuit breaker (failure threshold, timeout, success threshold)
- Rate limiting (requests per minute)
- Async sending with graceful shutdown

**Formatters:**
- Slack: Color-coded attachments
- Discord: Rich embeds with fields
- Telegram: Bot API format
- Lark/Feishu: Interactive cards

### 10. JSONL Parser (jsonl/)

Streaming JSONL transcript parsing:
- Handles large transcripts (64KB buffer)
- Extracts tools, messages, timestamps
- Filters messages by timestamp
- Supports both string and array content

## Data Flow

### Hook Processing Flow

```
1. CLI receives hook event + JSON from stdin
2. Initialize logger and error handler
3. Load configuration
4. Parse hook data (session_id, transcript_path, tool_name)
5. Early duplicate check (Phase 1)
6. Determine status:
   - PreToolUse: Map tool_name to status
   - Stop: Analyze transcript for status
   - Notification: Return question status
7. Check suppress-filters (git branch, folder)
8. Acquire deduplication lock (Phase 2)
9. Check question cooldowns
10. Generate notification message
11. Acquire content lock
12. Check for duplicate message content
13. Send notifications:
    - Desktop: plyer notification + audio
    - Webhook: async HTTP POST
14. Update session state
15. Cleanup old locks
```

### Click-to-Focus Flow (Linux)

```
1. Notification clicked
2. D-Bus signal sent to daemon
3. Daemon activates correct window using:
   - GNOME Shell extension (GNOME)
   - wlrctl (Sway/wlroots)
   - kdotool (KDE)
   - xdotool (X11)
4. Window focused based on CWD matching
```

## Dependencies

- **plyer**: Cross-platform desktop notifications
- **pygame**: Audio playback (MP3, WAV, FLAC, OGG, AIFF)
- **dbus-python**: Linux D-Bus for daemon
- **aiohttp**: Async HTTP for webhooks
- **fasteners**: File locking for deduplication
- **ijson**: Streaming JSON parsing
- **watchdog**: File watching for dedup
- **click**: CLI framework

## Platform Support

- **macOS**: Native notifications, click-to-focus via AX API
- **Linux**: Desktop notifications, D-Bus daemon for click-to-focus
- **Windows**: Toast notifications (no click-to-focus)

## Environment Variables

- `CLAUDE_PLUGIN_ROOT`: Plugin root directory
- `CLAUDE_HOOK_JUDGE_MODE`: Suppress notifications for background evaluation
- `CLAUDE_SESSION_ID`: Current session ID
- `CLAUDE_CWD`: Current working directory