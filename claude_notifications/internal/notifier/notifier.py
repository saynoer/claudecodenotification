"""Cross-platform desktop notifications with click-to-focus support.

This module provides the main notification interface for claude-notifications.
"""

import logging
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Optional

from . import platform as platform_module


# macOS permission denied message
MACOS_PERMISSION_DENIED_MESSAGE = "Notification permission denied. Enable in System Settings > Notifications."


class NotificationPermissionDeniedError(Exception):
    """macOS rejected the native notification path because permission is denied."""
    def __init__(self, details: str = ""):
        self.details = details
        super().__init__(details or MACOS_PERMISSION_DENIED_MESSAGE)


@dataclass
class StatusInfo:
    """Information about a notification status."""
    title: str
    sound: str


class Notifier:
    """Sends desktop notifications."""

    def __init__(self, config):
        """Create a new notifier.

        Args:
            config: Configuration object with notification settings.
        """
        self.config = config
        self._audio_player = None
        self._closing = False
        self._volume = config.notifications.desktop.volume if hasattr(config, 'notifications') else 1.0

    def send_desktop(self, status: str, message: str, session_id: str = "", cwd: str = "") -> None:
        """Send a desktop notification.

        Args:
            status: The notification status (e.g., "task_complete").
            message: The notification message.
            session_id: The session ID for thread grouping.
            cwd: The working directory of the project (for window-specific focus).

        Raises:
            Exception: If notification sending fails.
        """
        # Send terminal bell if enabled
        if self._is_terminal_bell_enabled():
            self._send_terminal_bell()

        if not self._is_desktop_enabled():
            logging.debug("Desktop notifications disabled, skipping")
            return

        status_info = self._get_status_info(status)
        if not status_info:
            raise ValueError(f"Unknown status: {status}")

        # Extract session name, git branch and folder name from message
        session_name, git_branch, clean_message = self._extract_session_info(message)

        # Build title
        title = status_info.title
        if session_name:
            title = f"{title} [{session_name}]"

        # Build subtitle
        subtitle = ""
        if git_branch:
            parts = git_branch.split(" ", 1)
            if len(parts) == 2:
                subtitle = f"{parts[0]} · {parts[1]}"
            else:
                subtitle = git_branch

        time_sensitive = self._is_time_sensitive_status(status)

        app_icon = self._get_app_icon()
        if app_icon and not platform_module.file_exists(app_icon):
            logging.warning(f"App icon not found: {app_icon}, using default")
            app_icon = ""

        # Platform-specific notification
        if platform_module.is_macos():
            self._send_macos_notification(title, clean_message, subtitle, session_id, time_sensitive, cwd)
        elif platform_module.is_linux():
            self._send_linux_notification(title, clean_message, app_icon, cwd)
        else:
            self._send_beeep_fallback(title, clean_message, app_icon, status_info.sound)

    def _send_macos_notification(self, title: str, message: str, subtitle: str, session_id: str,
                                  time_sensitive: bool, cwd: str) -> None:
        """Send notification on macOS."""
        from . import terminal_darwin

        if not terminal_darwin.is_terminal_notifier_available():
            logging.warning("terminal-notifier not available on macOS, falling back to beeep")
            self._send_beeep_fallback(title, message, "", None)
            return

        try:
            terminal_darwin.send_with_terminal_notifier(
                title, message, subtitle, session_id,
                time_sensitive, cwd,
                self.config.notifications.desktop.click_to_focus if hasattr(self.config, 'notifications') else True
            )
            logging.debug(f"Desktop notification sent via terminal-notifier: title={title}")
            self._play_sound_detached(None)
        except NotificationPermissionDeniedError as e:
            logging.warning(f"ClaudeNotifier permission denied on macOS: {e}")
            raise
        except Exception as e:
            logging.warning(f"terminal-notifier failed on macOS, falling back to beeep: {e}")
            self._send_beeep_fallback(title, message, "", None)

    def _send_linux_notification(self, title: str, message: str, app_icon: str, cwd: str) -> None:
        """Send notification on Linux."""
        from . import terminal_linux

        click_to_focus = self.config.notifications.desktop.click_to_focus if hasattr(self.config, 'notifications') else False

        if click_to_focus:
            try:
                terminal_linux.send_via_daemon(title, message, cwd)
                logging.debug(f"Desktop notification sent via Linux daemon: title={title}")
                self._play_sound_detached(None)
                return
            except Exception as e:
                logging.warning(f"Linux daemon notification failed, falling back to beeep: {e}")

        self._send_beeep_fallback(title, message, app_icon, None)

    def _send_beeep_fallback(self, title: str, message: str, app_icon: str, sound: Optional[str]) -> None:
        """Send notification via plyer/beeep fallback."""
        try:
            self._send_with_plyer(title, message, app_icon)
            logging.debug(f"Desktop notification sent via plyer: title={title}")
            self._play_sound_detached(sound)
        except Exception as e:
            logging.error(f"Failed to send notification: {e}")
            raise

    def _send_with_plyer(self, title: str, message: str, app_icon: str) -> None:
        """Send notification using plyer."""
        try:
            from plyer import notification
            notification.notify(
                title=title,
                message=message,
                app_icon=app_icon if app_icon else None,
                timeout=10
            )
        except ImportError:
            raise RuntimeError("plyer is required for desktop notifications. Install with: pip install plyer")

    def _play_sound_detached(self, sound: Optional[str]) -> None:
        """Play sound in a detached process."""
        if not sound:
            return

        if not platform_module.file_exists(sound):
            logging.warning(f"Sound file not found: {sound}")
            return

        volume = self._volume
        device = ""

        if hasattr(self.config, 'notifications') and hasattr(self.config.notifications, 'desktop'):
            if not self.config.notifications.desktop.sound:
                return
            volume = getattr(self.config.notifications.desktop, 'volume', 1.0)
            device = getattr(self.config.notifications.desktop, 'audio_device', '')

        # Spawn detached process to play sound
        import sys
        exe = sys.executable
        args = [exe, "-m", "claude_notifications", "play-sound", sound]
        if volume < 1.0:
            args.extend(["--volume", f"{volume:.2f}"])
        if device:
            args.extend(["--device", device])

        try:
            subprocess.Popen(args, start_new_session=True)
            logging.debug(f"Detached sound process spawned: sound={sound}")
        except Exception as e:
            logging.warning(f"Failed to spawn detached sound process, falling back to inline: {e}")
            self._play_sound_async(sound)

    def _play_sound_async(self, sound: str) -> None:
        """Play sound asynchronously."""
        import threading

        def play():
            try:
                from .audio import new_player
                player = new_player("", self._volume)
                player.play(sound)
                player.close()
            except Exception as e:
                logging.error(f"Failed to play sound {sound}: {e}")

        thread = threading.Thread(target=play, daemon=True)
        thread.start()

    def close(self) -> None:
        """Clean up resources."""
        self._closing = True
        if self._audio_player:
            try:
                self._audio_player.close()
            except Exception as e:
                logging.warning(f"Failed to close audio player: {e}")
            self._audio_player = None

    def _send_terminal_bell(self) -> None:
        """Send BEL character to /dev/tty for terminal tab indicators."""
        try:
            with open("/dev/tty", "w") as f:
                f.write("\a")
        except Exception:
            pass  # Ignore errors

    def _is_terminal_bell_enabled(self -> bool:
        """Check if terminal bell is enabled."""
        if not hasattr(self.config, 'notifications'):
            return True
        desktop = self.config.notifications.desktop
        terminal_bell = getattr(desktop, 'terminal_bell', None)
        return terminal_bell is None or terminal_bell

    def _is_desktop_enabled(self) -> bool:
        """Check if desktop notifications are enabled."""
        if not hasattr(self.config, 'notifications'):
            return True
        return getattr(self.config.notifications.desktop, 'enabled', True)

    def _get_app_icon(self) -> str:
        """Get the app icon path."""
        if not hasattr(self.config, 'notifications'):
            return ""
        return getattr(self.config.notifications.desktop, 'app_icon', "")

    def _get_status_info(self, status: str) -> Optional[StatusInfo]:
        """Get status information for a status."""
        if not hasattr(self.config, 'statuses'):
            return None
        statuses = self.config.statuses
        if status not in statuses:
            return None
        info = statuses[status]
        return StatusInfo(
            title=info.get('title', ''),
            sound=info.get('sound', '')
        )

    def _extract_session_info(self, message: str) -> tuple[str, str, str]:
        """Extract session name and git branch from message.

        Format: "[session-name|branch] message" or "[session-name] message"

        Returns:
            Tuple of (session_name, git_branch, clean_message)
        """
        message = message.strip()

        if not message.startswith("["):
            return "", "", message

        closing_idx = message.find("]")
        if closing_idx == -1:
            return "", "", message

        bracket_content = message[1:closing_idx]

        if "|" in bracket_content:
            session_name, git_branch = bracket_content.split("|", 1)
        else:
            session_name = bracket_content
            git_branch = ""

        clean_message = message[closing_idx + 1:].strip()

        return session_name, git_branch, clean_message

    def _is_time_sensitive_status(self, status: str) -> bool:
        """Check if status should break through Focus Mode."""
        time_sensitive_statuses = ["api_error", "api_error_overloaded", "session_limit_reached"]
        return status in time_sensitive_statuses


def send_quick_notification(title: str, message: str, execute_cmd: str = "") -> None:
    """Send a one-off notification without requiring a Notifier instance.

    Args:
        title: Notification title.
        message: Notification message.
        execute_cmd: Shell command to run when user clicks (may be empty).
    """
    from . import terminal_darwin

    if platform_module.is_macos() and terminal_darwin.is_terminal_notifier_available():
        try:
            notifier_path, _ = terminal_darwin.get_terminal_notifier_path()
            args = [
                notifier_path,
                "-title", title,
                "-message", message,
            ]
            if execute_cmd:
                args.extend(["-execute", execute_cmd])
            args.extend([
                "-group", f"claude-quick-{time.time_ns()}",
                "-nosound",
            ])

            subprocess.run(args, capture_output=True, timeout=30)
            return
        except Exception as e:
            logging.debug(f"terminal-notifier failed: {e}")

    # Fallback: osascript (no click action, just informational)
    if platform_module.is_macos():
        script = f'display notification "{message}" with title "{title}"'
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)
    else:
        # Generic fallback using plyer
        try:
            from plyer import notification
            notification.notify(title=title, message=message, timeout=10)
        except Exception:
            logging.error("All notification methods failed")
            raise RuntimeError("All notification methods failed")
