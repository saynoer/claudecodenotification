"""Error handler with panic recovery."""

import os
import sys
import traceback
from typing import Optional


_log_to_console: bool = False
_exit_on_critical: bool = False
_recovery_enabled: bool = False


def init(log_to_console: bool = True, exit_on_critical: bool = False, recovery_enabled: bool = True):
    """Initialize the global error handler."""
    global _log_to_console, _exit_on_critical, _recovery_enabled
    _log_to_console = log_to_console
    _exit_on_critical = exit_on_critical
    _recovery_enabled = recovery_enabled


def handle_panic():
    """Global panic recovery handler."""
    if not _recovery_enabled:
        return

    exc = sys.exception()
    if exc is None:
        return

    error_msg = f"Panic recovered: {exc}\n{traceback.format_exc()}"

    if _log_to_console:
        print(error_msg, file=sys.stderr)

    # Write to a crash log if possible
    try:
        crash_log = os.path.join(os.path.expanduser("~"), ".claude", "claude-notifications-python", "crash.log")
        os.makedirs(os.path.dirname(crash_log), exist_ok=True)
        with open(crash_log, "a") as f:
            f.write(f"{error_msg}\n")
    except Exception:
        pass


def handle_error(err: Exception, context: str) -> None:
    """Handle a non-critical error."""
    if _log_to_console:
        print(f"[ERROR] {context}: {err}", file=sys.stderr)


def handle_critical_error(err: Exception, context: str) -> None:
    """Handle a critical error."""
    if _log_to_console:
        print(f"[CRITICAL] {context}: {err}", file=sys.stderr)

    if _exit_on_critical:
        sys.exit(1)


def safe_go(func):
    """Decorator for safe goroutine execution (async wrapper)."""
    import functools

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            handle_error(e, f"Error in async task")

    return wrapper