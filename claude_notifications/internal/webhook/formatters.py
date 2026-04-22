"""Webhook formatters for Slack, Discord, Telegram, Lark/Feishu, and Custom formats."""

import re
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from ..sessionname import generate_session_label


# Discord embed limits
DISCORD_EMBED_AUTHOR_LIMIT = 256
DISCORD_EMBED_FOOTER_LIMIT = 2048

# Template pattern for resolving placeholders
TEMPLATE_PATTERN = re.compile(r'\$\{\{\s*([^{}]+?)\s*\}\}')


class Formatter(ABC):
    """Abstract base class for webhook formatters."""

    @abstractmethod
    def format(self, ctx: "SendContext", status_info: "StatusInfo") -> Dict[str, Any]:
        """Format the context into a webhook payload."""
        pass


class StatusInfo:
    """Configuration for a specific status."""

    def __init__(self, title: str = "", enabled: Optional[bool] = True):
        self.enabled = enabled
        self.title = title
        self.desktop = None
        self.webhook = None
        self.sound = ""


class SendContext:
    """Context for webhook notifications."""

    def __init__(
        self,
        status: str,
        message: str,
        session_id: str,
        cwd: str = "",
        session_name: str = "",
        git_branch: str = "",
        folder: str = "",
        raw_body: str = "",
        action_summary: str = "",
    ):
        self.status = status
        self.message = message
        self.session_id = session_id
        self.cwd = cwd
        self.session_name = session_name
        self.git_branch = git_branch
        self.folder = folder
        self.raw_body = raw_body
        self.action_summary = action_summary


class SlackFormatter(Formatter):
    """Format messages for Slack."""

    def format(self, ctx: SendContext, status_info: StatusInfo) -> Dict[str, Any]:
        color = _get_color_for_status(ctx.status)

        return {
            "attachments": [{
                "color": color,
                "title": status_info.title,
                "text": ctx.message,
                "footer": f"Session: {ctx.session_id} | Claude Notifications",
                "footer_icon": "https://claude.ai/favicon.ico",
                "ts": int(time.time()),
                "mrkdwn_in": ["text"],
            }]
        }


class DiscordFormatter(Formatter):
    """Format messages for Discord using native embed structure."""

    def format(self, ctx: SendContext, status_info: StatusInfo) -> Dict[str, Any]:
        embed = {
            "title": status_info.title,
            "color": _get_discord_color_int(ctx.status),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

        author = _build_discord_author(ctx)
        if author:
            embed["author"] = {"name": author}

        description = ctx.raw_body.strip() if ctx.raw_body else ctx.message
        if description:
            embed["description"] = description

        fields = _parse_action_summary(ctx.action_summary)
        if fields:
            embed["fields"] = fields

        embed["footer"] = {"text": _build_discord_footer(ctx)}

        return {
            "username": "Claude Code",
            "embeds": [embed],
        }


def _build_discord_author(ctx: SendContext) -> str:
    """Build the Discord embed author line."""
    name = ctx.session_name
    if not name and ctx.session_id:
        name = generate_session_label(ctx.session_id)
    if not name:
        return ""

    parts = [name]
    if ctx.folder:
        parts.append(ctx.folder)
    author = " · ".join(parts)
    if ctx.git_branch:
        author += f" ({ctx.git_branch})"
    return _truncate_middle(author, DISCORD_EMBED_AUTHOR_LIMIT)


def _build_discord_footer(ctx: SendContext) -> str:
    """Build the Discord embed footer text."""
    if not ctx.session_id:
        return "Claude Code"
    return _truncate_middle(f"Session: {ctx.session_id} · Claude Code", DISCORD_EMBED_FOOTER_LIMIT)


def _truncate_middle(s: str, limit: int) -> str:
    """Truncate string in the middle to enforce character limit."""
    runes = list(s)
    if len(runes) <= limit or limit <= 0:
        return s
    if limit == 1:
        return runes[0]
    if limit == 2:
        return ".."

    ellipsis = "..."
    available = limit - len(ellipsis)
    head = available // 2
    tail = available - head

    return "".join(runes[:head]) + ellipsis + "".join(runes[-tail:])


# Action emoji field mapping
ACTION_EMOJI_FIELD = [
    ("📝", "New"),
    ("✏️", "Edited"),
    ("▶", "Commands"),
    ("⏱", "Duration"),
]


def _parse_action_summary(s: str) -> list:
    """Parse action summary string into Discord embed fields."""
    s = s.strip()
    if not s:
        return []

    segments = s.split("  ")
    fields = []
    unknown = []

    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue

        matched = False
        for prefix, name in ACTION_EMOJI_FIELD:
            if seg.startswith(prefix):
                value = seg[len(prefix):].strip()
                if value:
                    fields.append({
                        "name": name,
                        "value": value,
                        "inline": True,
                    })
                matched = True
                break

        if not matched:
            unknown.append(seg)

    if unknown:
        fields.append({
            "name": "Details",
            "value": " ".join(unknown),
            "inline": True,
        })

    return fields


class TelegramFormatter(Formatter):
    """Format messages for Telegram with HTML."""

    def __init__(self, chat_id: str = ""):
        self.chat_id = chat_id

    def format(self, ctx: SendContext, status_info: StatusInfo) -> Dict[str, Any]:
        emoji = _get_emoji_for_status(ctx.status)
        text = f"<b>{emoji} {status_info.title}</b>\n\n{ctx.message}\n\n<i>Session: {ctx.session_id}</i>"

        return {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
        }


class LarkFormatter(Formatter):
    """Format messages for Feishu/Lark with interactive cards."""

    def format(self, ctx: SendContext, status_info: StatusInfo) -> Dict[str, Any]:
        return {
            "msg_type": "interactive",
            "card": {
                "config": {
                    "wide_screen_mode": True,
                },
                "header": {
                    "title": {
                        "tag": "plain_text",
                        "content": status_info.title,
                    },
                    "template": _get_lark_color_template(ctx.status),
                },
                "elements": [
                    {
                        "tag": "div",
                        "text": {
                            "tag": "plain_text",
                            "content": ctx.message,
                        },
                    },
                    {"tag": "hr"},
                    {
                        "tag": "div",
                        "text": {
                            "tag": "plain_text",
                            "content": f"Session: {ctx.session_id}",
                        },
                    },
                ],
            },
        }


def _get_color_for_status(status: str) -> str:
    """Return color hex code for status (Slack)."""
    colors = {
        "task_complete": "#28a745",
        "review_complete": "#17a2b8",
        "question": "#ffc107",
        "plan_ready": "#007bff",
    }
    return colors.get(status, "#6c757d")


def _get_discord_color_int(status: str) -> int:
    """Return Discord color integer for status."""
    colors = {
        "task_complete": 0x28a745,
        "review_complete": 0x17a2b8,
        "question": 0xffc107,
        "plan_ready": 0x007bff,
    }
    return colors.get(status, 0x6c757d)


def _get_emoji_for_status(status: str) -> str:
    """Return emoji for status (Telegram)."""
    emojis = {
        "task_complete": "✅",
        "review_complete": "🔍",
        "question": "❓",
        "plan_ready": "📋",
    }
    return emojis.get(status, "ℹ️")


def _get_lark_color_template(status: str) -> str:
    """Return Lark color template for status."""
    colors = {
        "task_complete": "green",
        "review_complete": "yellow",
        "question": "red",
        "plan_ready": "blue",
    }
    return colors.get(status, "grey")
