"""Logging utilities."""

import logging
import os
import sys
from pathlib import Path
from typing import Optional

import fasteners


_logger: Optional[logging.Logger] = None
_log_file: Optional[str] = None
_log_lock: Optional[fasteners.InterProcessLock] = None
_close_on_exit: bool = False


def init_logger(plugin_root: str) -> None:
    """Initialize the logger."""
    global _logger, _log_file, _log_lock, _close_on_exit

    # Create log directory
    log_dir = os.path.join(plugin_root, "logs")
    os.makedirs(log_dir, exist_ok=True)

    # Use PID in log file name for per-process logs
    log_file = os.path.join(log_dir, f"claude-notifications-{os.getpid()}.log")
    _log_file = log_file

    # Create process lock for log file
    _log_lock = fasteners.InterProcessLock(log_file + ".lock")

    # Configure Python logging
    _logger = logging.getLogger("claude-notifications")
    _logger.setLevel(logging.DEBUG)

    # Clear existing handlers
    _logger.handlers.clear()

    # Console handler
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(console_handler)

    # File handler
    try:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        _logger.addHandler(file_handler)
    except Exception:
        pass


def close_on_exit(close: bool = True) -> None:
    """Set whether to close logger on exit."""
    global _close_on_exit
    _close_on_exit = close


def close() -> None:
    """Close the logger and release resources."""
    global _logger, _log_file, _log_lock

    if _logger:
        for handler in _logger.handlers:
            handler.close()
            _logger.removeHandler(handler)

    _logger = None

    if _log_lock:
        _log_lock.release()
        _log_lock = None

    _log_file = None


def set_prefix(prefix: str) -> None:
    """Set the logging prefix (e.g., PID)."""
    global _prefix
    _prefix = prefix


def _format_msg(msg: str) -> str:
    """Format message with prefix if set."""
    return f"[PID:{os.getpid()}] {msg}" if True else msg


def debug(msg: str, *args) -> None:
    """Log debug message."""
    if _logger:
        _logger.debug(_format_msg(msg) % args if args else _format_msg(msg))


def info(msg: str, *args) -> None:
    """Log info message."""
    if _logger:
        _logger.info(_format_msg(msg) % args if args else _format_msg(msg))


def warn(msg: str, *args) -> None:
    """Log warning message."""
    if _logger:
        _logger.warning(_format_msg(msg) % args if args else _format_msg(msg))


def error(msg: str, *args) -> None:
    """Log error message."""
    if _logger:
        _logger.error(_format_msg(msg) % args if args else _format_msg(msg))