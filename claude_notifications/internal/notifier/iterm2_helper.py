"""iTerm2 Python API helper for precise tab/pane focus.

This module provides integration with iTerm2's Python API for precise
tab/pane switching on notification click.
"""

import os
import subprocess
import time
from pathlib import Path
from typing import Optional, Tuple


# Healthcheck exit codes
HEALTHCHECK_EXIT_DISABLED = 11
HEALTHCHECK_EXIT_MODULE_MISS = 12
HEALTHCHECK_EXIT_OTHER = 13


def get_iterm2_python_env() -> Tuple[str, str, bool]:
    """Get iTerm2 Python environment paths.

    Returns:
        Tuple of (python_path, script_path, available).
    """
    import sys
    from pathlib import Path

    # Try to find iTerm2Python.so in common locations
    app_support = Path.home() / "Library" / "Application Support"
    iterm2_dir = app_support / "iTerm2"

    script_path = None
    for variant in ["iTerm2Python.so", "iTerm2Python"]:
        p = iterm2_dir / variant
        if p.exists():
            script_path = str(p)
            break

    if not script_path:
        return "", "", False

    # Find python
    python_path = sys.executable

    return python_path, script_path, True


def build_iterm2_tmux_notifier_args(title: str, message: str, pane_target: str, bundle_id: str) -> Tuple[Optional[list], Optional[Exception]]:
    """Build iTerm2 tmux notification args using Python API.

    For iTerm2 tmux -CC mode.
    """
    python_path, script_path, ok = get_iterm2_python_env()
    if not ok:
        return None, Exception("iTerm2 Python API not available")

    helper_cmd = f"'{python_path}' '{script_path}'"
    if session_id := os.getenv("ITERM_SESSION_ID", ""):
        helper_cmd += f" --termid '{session_id}'"

    return [
        "-title", title,
        "-message", message,
        "-activate", bundle_id,
        "-execute", f"{helper_cmd} >/dev/null 2>&1 || open -a iTerm",
        "-group", f"claude-notif-{time.time_ns()}"
    ], None


def check_iterm2_python_api_health(python_path: str, script_path: str) -> str:
    """Check iTerm2 Python API health.

    Returns:
        "ready" if healthy, "disabled" if disabled, "unavailable" if not available.
    """
    if _is_recent_marker(_healthcheck_success_marker_path(), 10 * 60):
        return "ready"

    try:
        result = subprocess.run(
            [python_path, script_path, "--healthcheck"],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode == 0:
            _touch_marker(_healthcheck_success_marker_path())
            return "ready"
    except Exception:
        pass

    # Check exit code
    try:
        result = subprocess.run(
            [python_path, script_path, "--healthcheck"],
            capture_output=True, text=True, timeout=30
        )
        return code_to_health(result.returncode)
    except Exception:
        return "unavailable"


def code_to_health(exit_code: int) -> str:
    """Convert exit code to health status."""
    if exit_code == HEALTHCHECK_EXIT_DISABLED:
        return "disabled"
    elif exit_code == HEALTHCHECK_EXIT_MODULE_MISS:
        return "unavailable"
    else:
        return "unavailable"


def _healthcheck_success_marker_path() -> str:
    """Get path to healthcheck success marker."""
    stable_dir = _get_stable_config_dir()
    if not stable_dir:
        return ""
    return str(Path(stable_dir) / ".iterm2-python-api-ok")


def _get_stable_config_dir() -> str:
    """Get stable config directory."""
    home = os.path.expanduser("~")
    return os.path.join(home, ".claude", "claude-notifications-python")


def _is_recent_marker(path: str, ttl_seconds: int) -> bool:
    """Check if marker file exists and is recent."""
    if not path:
        return False
    try:
        mtime = os.path.getmtime(path)
        return (time.time() - mtime) < ttl_seconds
    except Exception:
        return False


def _touch_marker(path: str) -> None:
    """Create marker file."""
    if not path:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Path(path).touch()
