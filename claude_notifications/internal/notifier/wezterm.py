"""WezTerm integration for click-to-focus notifications."""

import os
import subprocess


def is_wezterm() -> bool:
    """Check if running inside WezTerm."""
    return os.getenv("WEZTERM_PANE") != ""


def get_wezterm_path() -> str:
    """Return absolute path to wezterm binary."""
    try:
        result = subprocess.run(["which", "wezterm"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "wezterm"


def get_wezterm_pane_target() -> tuple[str, str]:
    """Get pane ID and unix socket path from environment.

    Returns:
        Tuple of (pane_id, socket_path) or (None, None) on failure.
    """
    pane_id = os.getenv("WEZTERM_PANE", "")
    if not pane_id:
        return "", ""

    socket_path = os.getenv("WEZTERM_UNIX_SOCKET", "")
    return pane_id, socket_path


def build_wezterm_notifier_args(title: str, message: str, pane_id: str, socket_path: str, bundle_id: str) -> list:
    """Build command-line arguments for terminal-notifier when running inside WezTerm."""
    import time

    wezterm_path = get_wezterm_path()

    if socket_path:
        execute_cmd = f"'{wezterm_path}' cli activate-pane --pane-id {pane_id} --unix-socket '{socket_path}'"
    else:
        execute_cmd = f"'{wezterm_path}' cli activate-pane --pane-id {pane_id}"

    return [
        "-title", title,
        "-message", message,
        "-activate", bundle_id,
        "-execute", execute_cmd,
        "-group", f"claude-notif-{time.time_ns()}"
    ]
