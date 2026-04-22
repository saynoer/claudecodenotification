"""Notifications package."""

from claude_notifications.internal.notifier import (
    NotificationPermissionDeniedError,
    send_desktop_notification,
    focus_app_window,
)

__all__ = [
    "NotificationPermissionDeniedError",
    "send_desktop_notification",
    "focus_app_window",
]