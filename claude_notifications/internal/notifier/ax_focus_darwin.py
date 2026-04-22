"""AX focus support for macOS.

This module provides Accessibility API-based window focus for macOS.
Currently this is a stub that delegates to the Go implementation via subprocess.
"""

import logging
import subprocess


def focus_app_window(bundle_id: str, cwd: str) -> None:
    """Focus the window matching cwd for the given bundleID app.

    Args:
        bundle_id: The app bundle ID.
        cwd: The working directory to match.

    Raises:
        RuntimeError: If focus fails.
    """
    import sys

    exe = sys.executable
    try:
        result = subprocess.run(
            [exe, "-m", "claude_notifications", "focus-window", bundle_id, cwd],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            error_msg = result.stderr.strip() if result.stderr else "unknown error"
            raise RuntimeError(f"focus-window: {error_msg}")
    except Exception as e:
        raise RuntimeError(f"Failed to focus window: {e}")


def retry_window_focus(func, delays=None):
    """Retry window focus with delays.

    This is a placeholder that calls the provided function once.
    In a full implementation, this would implement the retry logic.
    """
    if delays is None:
        delays = [0.15, 0.25, 0.4]

    import time

    result = None
    needs_retry = False

    for i, delay in enumerate(delays):
        time.sleep(delay)
        result = func()
        if result == 2:  # window was minimized, needs retry
            needs_retry = True
            continue
        if result != 0:
            break

    if needs_retry and result == 2:
        return 0  # Not found after retry

    return result
