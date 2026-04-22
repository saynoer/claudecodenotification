"""Webhook framework for sending notifications to various services."""

import json
import time
import threading
import urllib.error
import urllib.request
from typing import Optional


class WebhookSender:
    """Sends webhook notifications with retry and async support."""

    def __init__(self, url: str, timeout: int = 10, max_retries: int = 3):
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries

    def send(self, data: dict) -> bool:
        """Synchronously send a webhook request.

        Args:
            data: Dictionary payload to send.

        Returns:
            True if successful (2xx response), False otherwise.
        """
        for attempt in range(self.max_retries):
            try:
                json_data = json.dumps(data).encode("utf-8")
                req = urllib.request.Request(
                    self.url,
                    data=json_data,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    return 200 <= response.status < 300
            except Exception:
                if attempt < self.max_retries - 1:
                    time.sleep(1 * (attempt + 1))
                else:
                    return False
        return False

    def send_async(self, data: dict):
        """Asynchronously send a webhook request (non-blocking).

        Args:
            data: Dictionary payload to send.
        """
        thread = threading.Thread(target=self.send, args=(data,))
        thread.daemon = True
        thread.start()

    def format_slack(self, message: str) -> dict:
        """Format message for Slack webhook.

        Args:
            message: The message text to send.

        Returns:
            Slack-formatted payload dict.
        """
        return {"text": message}

    def format_discord(self, message: str, username: str = "Claude") -> dict:
        """Format message for Discord webhook.

        Args:
            message: The message text to send.
            username: Override the username shown in Discord.

        Returns:
            Discord-formatted payload dict.
        """
        return {"content": message, "username": username}

    def format_telegram(self, message: str, chat_id: str) -> dict:
        """Format message for Telegram bot API.

        Args:
            message: The message text to send.
            chat_id: Target chat ID.

        Returns:
            Telegram-formatted payload dict.
        """
        return {"chat_id": chat_id, "text": message}

    def format_lark(self, message: str) -> dict:
        """Format message for Lark/Feishu webhook.

        Args:
            message: The message text to send.

        Returns:
            Lark-formatted payload dict.
        """
        return {"msg_type": "text", "content": {"text": message}}

    def format_teams(self, message: str, title: str = "Claude Notification") -> dict:
        """Format message for Microsoft Teams webhook.

        Args:
            message: The message text to send.
            title: Title for the Teams card.

        Returns:
            Teams-formatted payload dict.
        """
        return {
            "@type": "MessageCard",
            "@context": "http://schema.org/extensions",
            "themeColor": "0078D7",
            "summary": title,
            "sections": [{"activityTitle": title, "facts": [], "text": message}],
        }

    def format_ntfy(self, message: str, topic: str, title: Optional[str] = None) -> dict:
        """Format message for ntfy.sh.

        Args:
            message: The message text to send.
            topic: ntfy topic name.
            title: Optional title for the notification.

        Returns:
            ntfy-formatted payload dict.
        """
        return {"topic": topic, "message": message, "title": title or ""}

    def format_custom(self, message: str, extra: Optional[dict] = None) -> dict:
        """Format message for a generic custom webhook.

        Args:
            message: The message text to send.
            extra: Additional fields to include.

        Returns:
            Custom-formatted payload dict with message field.
        """
        payload = {"message": message}
        if extra:
            payload.update(extra)
        return payload


class WebhookManager:
    """Manages multiple webhook senders for different platforms."""

    def __init__(self):
        self._senders: dict[str, WebhookSender] = {}

    def register(self, name: str, url: str, timeout: int = 10, max_retries: int = 3):
        """Register a webhook sender.

        Args:
            name: Identifier for this webhook.
            url: Webhook URL.
            timeout: Request timeout in seconds.
            max_retries: Maximum retry attempts.
        """
        self._senders[name] = WebhookSender(url, timeout, max_retries)

    def send(self, name: str, data: dict) -> bool:
        """Send to a registered webhook by name.

        Args:
            name: Registered webhook identifier.
            data: Payload to send.

        Returns:
            True if successful, False if not found or failed.
        """
        sender = self._senders.get(name)
        if not sender:
            return False
        return sender.send(data)

    def send_async(self, name: str, data: dict):
        """Asynchronously send to a registered webhook.

        Args:
            name: Registered webhook identifier.
            data: Payload to send.
        """
        sender = self._senders.get(name)
        if sender:
            sender.send_async(data)

    def has(self, name: str) -> bool:
        """Check if a webhook is registered.

        Args:
            name: Webhook identifier to check.

        Returns:
            True if registered, False otherwise.
        """
        return name in self._senders
