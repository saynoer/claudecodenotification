"""Notification scheduler - coordinates audio, desktop notifications, and webhooks."""
import os
import sys
import subprocess

DEBUG_FILE = os.path.expanduser("~/claude_notifications_debug.log")

def log(msg):
    try:
        with open(DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(f"  [notifier] {msg}\n")
    except Exception:
        pass


class NotificationScheduler:
    """Coordinates sending notifications across multiple channels."""

    def __init__(self):
        self.config = get_settings()
        self.dedup = DedupManager()
        self.webhook = WebhookSender(self.config.webhook.get("url", "")) if self.config.webhook.get("enabled") else None

    def send(
        self,
        notification_type: str,
        message: str,
        session_id: str = None,
        cwd: str = None,
    ):
        """发送通知：去重 -> 桌面通知 -> 音频 -> Webhook"""
        log(f"send() called: type={notification_type}, message={message}, session_id={session_id}")

        # Check if notification type is enabled
        if not self.config.notifications.get(notification_type, {}).get("enabled", True):
            log(f"  notification type {notification_type} is disabled, returning")
            return

        # Use session_id based deduplication like Go version
        if session_id:
            hook_event = notification_type
            # Phase 1: early duplicate check
            if self.dedup.check_early_duplicate(session_id, hook_event):
                log(f"  early duplicate detected (session_id={session_id}), returning")
                return
            # Phase 2: acquire lock
            if not self.dedup.acquire_lock(session_id, hook_event):
                log(f"  failed to acquire lock (session_id={session_id}), returning")
                return
            log(f"  dedup lock acquired for session_id={session_id}")

        branch = get_git_branch(cwd) if self.config.git_branch.get("enabled") else ""
        title = self._format_title(notification_type, branch)
        log(f"  showing notification: title={title}")

        # Show notification
        self._show_notification(title, message)
        log(f"  _show_notification completed")

        if self.config.notifications.get(notification_type, {}).get("sound", True):
            sound_file = self.config.sound.get("file", "")
            volume = self.config.sound.get("volume", 80)
            play_sound(sound_file, volume)

        if self.webhook:
            webhook_data = {
                "status": notification_type,
                "message": message,
                "session_id": session_id,
                "source": "claude-notifications-python"
            }
            self.webhook.send_async(webhook_data)

    def _show_notification(self, title, message):
        """Show notification using PowerShell System.Windows.Forms."""
        log(f"_show_notification called: title={title}, message={message}")
        try:
            escaped_title = title.replace('"', '\\"').replace("'", "''")
            escaped_message = message.replace('"', '\\"').replace("'", "''")

            ps_script = f'''
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Information
$notify.Visible = $true
$notify.BalloonTipTitle = "{escaped_title}"
$notify.BalloonTipText = "{escaped_message}"
$notify.BalloonTipIcon = [System.Windows.Forms.ToolTipIcon]::Info
$notify.ShowBalloonTip(10000)
Start-Sleep -Seconds 5
$notify.Dispose()
'''

            CREATE_NO_WINDOW = 0x08000000
            subprocess.Popen(
                ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', ps_script],
                creationflags=CREATE_NO_WINDOW,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            log(f"  PowerShell notification started")
        except Exception as e:
            log(f"  exception: {e}")

    def _format_title(self, notification_type: str, branch: str = "") -> str:
        """格式化通知标题"""
        emoji_map = {
            "task_complete": "[OK]",
            "review_complete": "[Review]",
            "question": "[?]",
            "plan_ready": "[Plan]",
            "session_limit": "[Time]",
            "api_error": "[Error]"
        }
        prefix = emoji_map.get(notification_type, "[!]")
        branch_suffix = f" [{branch}]" if branch else ""
        return f"{prefix} {notification_type.replace('_', ' ').title()}{branch_suffix}"


# Import at module level
from .audio import play_sound
from .config import get_settings
from .dedup import DedupManager
from .git import get_git_branch
from .platform import send_notification, focus_window
from .webhook import WebhookSender