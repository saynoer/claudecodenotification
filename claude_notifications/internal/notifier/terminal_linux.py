"""Linux-specific notification handling with D-Bus daemon support.

Uses the background daemon for click-to-focus support when enabled.
"""

import logging
import os
import subprocess
from pathlib import Path
from typing import Optional


def get_terminal_bundle_id(config_override: str = "") -> str:
    """Return empty string on Linux (not applicable)."""
    return ""


def get_terminal_notifier_path() -> tuple[str, Exception]:
    """Return an error on Linux (terminal-notifier is macOS-only)."""
    return "", RuntimeError("terminal-notifier is only available on macOS")


def is_terminal_notifier_available() -> bool:
    """Return False on Linux."""
    return False


def ensure_claude_notifications_app() -> None:
    """No-op on Linux."""
    pass


def send_linux_notification(title: str, body: str, app_icon: str, cwd: str, click_to_focus: bool) -> None:
    """Send notification on Linux.

    When click_to_focus is enabled, uses the daemon for click-to-focus support.
    Falls back to plyer when daemon is unavailable.

    Args:
        title: Notification title.
        body: Notification body.
        app_icon: Path to app icon.
        cwd: Working directory for window-specific focus.
        click_to_focus: Whether to enable click-to-focus.
    """
    if not click_to_focus:
        logging.debug("Click-to-focus disabled, using plyer directly")
        _send_with_plyer(title, body, app_icon)
        return

    # Try daemon for click-to-focus
    try:
        send_via_daemon(title, body, cwd)
        logging.debug("Notification sent via daemon with click-to-focus support")
        return
    except Exception as e:
        logging.debug(f"Daemon not available ({e}), falling back to plyer")
        _send_with_plyer(title, body, app_icon)


def send_via_daemon(title: str, body: str, cwd: str) -> None:
    """Send a notification via the background daemon.

    Args:
        title: Notification title.
        body: Notification body.
        cwd: Working directory for window-specific focus.

    Raises:
        RuntimeError: If daemon is not available or fails.
    """
    from ..daemon import client as daemon_client

    # Start daemon on-demand (no-op if already running)
    if not daemon_client.start_daemon_on_demand():
        raise RuntimeError("daemon not available")

    # Create client and send notification
    try:
        client = daemon_client.Client()
    except Exception as e:
        raise RuntimeError(f"failed to connect to daemon: {e}")

    # Extract folder name from cwd for title-based window focus
    folder_name = ""
    if cwd:
        folder_name = Path(cwd).name

    # Detect focus target
    focus_target = daemon_client.get_terminal_name()
    focus_window_id = daemon_client.get_x11_window_id()
    focus_window_title = daemon_client.get_exact_window_title(focus_target)

    # Clear window ID if not on X11
    session_type = os.getenv("XDG_SESSION_TYPE", "")
    if session_type and session_type != "x11":
        focus_window_id = ""

    try:
        response = client.send_notification(
            title=title,
            body=body,
            focus_target=focus_target,
            focus_folder=folder_name,
            focus_window_id=focus_window_id,
            focus_window_title=focus_window_title,
            timeout=30
        )
        if not response.success:
            raise RuntimeError(response.error or "unknown error")
    except Exception as e:
        raise RuntimeError(f"failed to send notification: {e}")


def _send_with_plyer(title: str, message: str, app_icon: str) -> None:
    """Send notification using plyer."""
    try:
        from plyer import notification
        notification.notify(title=title, message=message, app_icon=app_icon or None, timeout=10)
    except ImportError:
        raise RuntimeError("plyer is required for desktop notifications. Install with: pip install plyer")


def is_daemon_available() -> bool:
    """Check if the notification daemon is running."""
    from ..daemon import client as daemon_client
    return daemon_client.is_daemon_running()


def start_daemon() -> bool:
    """Start the notification daemon on-demand."""
    from ..daemon import client as daemon_client
    return daemon_client.start_daemon_on_demand()


def stop_daemon() -> None:
    """Stop the running notification daemon."""
    from ..daemon import client as daemon_client
    try:
        client = daemon_client.Client()
        client.stop()
    except Exception:
        pass
