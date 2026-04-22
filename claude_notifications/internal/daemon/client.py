"""D-Bus notification daemon client for Linux.

This module provides the client library for communicating with the notification daemon.
"""

import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


PROTOCOL_VERSION = "1.0"
MESSAGE_TYPE_NOTIFY = "notify"
MESSAGE_TYPE_PING = "ping"
MESSAGE_TYPE_STOP = "stop"


@dataclass
class NotifyRequest:
    """Request for sending a notification."""
    title: str
    body: str
    focus_target: str = ""
    focus_folder: str = ""
    focus_window_id: str = ""
    focus_window_title: str = ""
    timeout: int = 30


@dataclass
class NotifyResponse:
    """Response from notification request."""
    success: bool
    notification_id: int = 0
    error: str = ""


@dataclass
class PingResponse:
    """Response from ping request."""
    version: str
    uptime: int


class Client:
    """Client for communicating with the daemon via Unix socket."""

    def __init__(self):
        """Create a new daemon client."""
        self.socket_path = _get_socket_path()

        if not Path(self.socket_path).exists():
            raise RuntimeError("daemon not running: socket does not exist")

    def send_notification(self, title: str, body: str, focus_target: str = "",
                          focus_folder: str = "", focus_window_id: str = "",
                          focus_window_title: str = "", timeout: int = 30) -> NotifyResponse:
        """Send a notification request to the daemon.

        Args:
            title: Notification title.
            body: Notification body.
            focus_target: Terminal identifier (empty = auto-detect).
            focus_folder: Project folder name for window-specific focus.
            focus_window_id: Exact X11 window ID.
            focus_window_title: Exact window title.
            timeout: Notification timeout in seconds.

        Returns:
            NotifyResponse with success status and notification ID.

        Raises:
            RuntimeError: If communication with daemon fails.
        """
        request = {
            "type": MESSAGE_TYPE_NOTIFY,
            "version": PROTOCOL_VERSION,
            "notify": {
                "title": title,
                "body": body,
                "focus_target": focus_target,
                "focus_folder": focus_folder,
                "focus_window_id": focus_window_id,
                "focus_window_title": focus_window_title,
                "timeout": timeout
            }
        }

        resp = self._send(request)

        if "error" in resp and resp["error"]:
            raise RuntimeError(f"daemon error: {resp['error']}")

        if "notify" not in resp or not resp["notify"]:
            raise RuntimeError("invalid daemon response")

        notify_resp = resp["notify"]
        return NotifyResponse(
            success=notify_resp.get("success", False),
            notification_id=notify_resp.get("notification_id", 0),
            error=notify_resp.get("error", "")
        )

    def ping(self) -> PingResponse:
        """Check if daemon is responding.

        Returns:
            PingResponse with version and uptime.

        Raises:
            RuntimeError: If communication with daemon fails.
        """
        request = {
            "type": MESSAGE_TYPE_PING,
            "version": PROTOCOL_VERSION
        }

        resp = self._send(request)

        if "error" in resp and resp["error"]:
            raise RuntimeError(f"daemon error: {resp['error']}")

        if "ping" not in resp or not resp["ping"]:
            raise RuntimeError("invalid daemon response")

        ping_resp = resp["ping"]
        return PingResponse(
            version=ping_resp.get("version", ""),
            uptime=ping_resp.get("uptime", 0)
        )

    def stop(self) -> None:
        """Request daemon shutdown."""
        request = {
            "type": MESSAGE_TYPE_STOP,
            "version": PROTOCOL_VERSION
        }

        try:
            self._send(request)
        except Exception:
            pass  # Ignore errors on stop

    def _send(self, request: dict) -> dict:
        """Send request to daemon and return response."""
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(30)

        try:
            sock.connect(self.socket_path)
            sock.sendall((json.dumps(request) + "\n").encode("utf-8"))

            # Read response
            data = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                data += chunk
                if b"\n" in data:
                    break

            if not data:
                raise RuntimeError("empty daemon response")

            return json.loads(data.decode("utf-8"))
        finally:
            sock.close()


def _get_socket_path() -> str:
    """Get Unix socket path for daemon."""
    # Prefer XDG_RUNTIME_DIR
    if runtime_dir := os.getenv("XDG_RUNTIME_DIR"):
        return str(Path(runtime_dir) / "claude-notifications.sock")

    # Fallback to /tmp with UID
    return f"/tmp/claude-notifications-{os.getuid()}.sock"


def is_daemon_running() -> bool:
    """Check if daemon is running and responsive."""
    try:
        client = Client()
        client.ping()
        return True
    except Exception:
        return False


def start_daemon_on_demand() -> bool:
    """Start daemon if not already running.

    Returns:
        True if daemon is running (either started or was already running).
    """
    if is_daemon_running():
        return True

    # Find daemon binary
    daemon_path = _find_daemon_binary()
    if not daemon_path:
        return False

    # Start daemon in background
    try:
        # Create new session to detach from terminal
        if sys.platform.startswith("linux"):
            import resource
            # On Linux, use setsid via subprocess
            proc = subprocess.Popen(
                [daemon_path, "--daemon"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )
        else:
            proc = subprocess.Popen(
                [daemon_path, "--daemon"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

        # Wait for daemon to be ready (up to 5 seconds)
        for _ in range(50):
            time.sleep(0.1)
            if is_daemon_running():
                return True

        return False
    except Exception:
        return False


def stop_daemon() -> None:
    """Stop the running daemon."""
    try:
        client = Client()
        client.stop()
    except Exception:
        pass


def _find_daemon_binary() -> Optional[str]:
    """Locate the daemon binary."""
    import sys

    # Check CLAUDE_PLUGIN_ROOT
    if plugin_root := os.getenv("CLAUDE_PLUGIN_ROOT"):
        for name in ["claude-notifications", "claude-notifications-python"]:
            path = Path(plugin_root) / "bin" / name
            if path.exists():
                return str(path)

    # Check if current executable supports daemon mode
    exe = sys.executable
    return exe


def get_terminal_name() -> str:
    """Detect the current terminal from environment variables."""
    # Try TERM_PROGRAM first
    if term_prog := os.getenv("TERM_PROGRAM"):
        return term_prog

    # Check VS Code indicators
    if os.getenv("VSCODE_INJECTION") or os.getenv("VSCODE_GIT_IPC_HANDLE"):
        return "Code"

    # Check GNOME Terminal indicators
    if os.getenv("GNOME_TERMINAL_SCREEN") or os.getenv("GNOME_TERMINAL_SERVICE"):
        return "gnome-terminal"

    # Check Terminator
    if os.getenv("TERMINATOR_UUID"):
        return "terminator"

    # Fallback
    return "Terminal"


def get_x11_window_id() -> str:
    """Get current terminal's X11 window ID."""
    return os.getenv("WINDOWID", "").strip()


def get_exact_window_title(terminal_name: str) -> str:
    """Get exact window title for terminals that expose it.

    Currently only Terminator provides this via remotinator.
    """
    if terminal_name.lower() == "terminator":
        return _get_terminator_window_title()
    return ""


def _get_terminator_window_title() -> str:
    """Get Terminator window title via remotinator."""
    if not os.getenv("TERMINATOR_UUID"):
        return ""

    try:
        result = subprocess.run(
            ["remotinator", "get_window_title"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass

    return ""
