"""Kitty integration for click-to-focus notifications."""

import os
import subprocess


def is_kitty() -> bool:
    """Check if running inside Kitty with remote control enabled."""
    return os.getenv("KITTY_WINDOW_ID") != "" and os.getenv("KITTY_LISTEN_ON") != ""


def get_kitty_path() -> str:
    """Return absolute path to kitten binary."""
    try:
        result = subprocess.run(["which", "kitten"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "kitten"


def get_kitty_window_target() -> tuple[str, str]:
    """Get window ID and listen socket path from environment.

    Returns:
        Tuple of (window_id, listen_on) or (None, None) on failure.
    """
    window_id = os.getenv("KITTY_WINDOW_ID", "")
    if not window_id:
        return "", ""

    listen_on = os.getenv("KITTY_LISTEN_ON", "")
    if not listen_on:
        return "", ""

    return window_id, listen_on


def build_kitty_notifier_args(title: str, message: str, window_id: str, listen_on: str, bundle_id: str) -> list:
    """Build command-line arguments for terminal-notifier when running inside Kitty."""
    import time

    kitten_path = get_kitty_path()
    execute_cmd = f"'{kitten_path}' @ --to '{listen_on}' focus-window --match id:{window_id}"

    return [
        "-title", title,
        "-message", message,
        "-activate", bundle_id,
        "-execute", execute_cmd,
        "-group", f"claude-notif-{time.time_ns()}"
    ]
