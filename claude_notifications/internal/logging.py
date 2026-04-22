"""Logging utilities."""

import logging
import sys
from typing import Optional


# Configure root logger
def _setup_logger():
    logger = logging.getLogger("claude_notifications")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        ))
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
    return logger


_logger = _setup_logger()


def debug(msg: str, *args) -> None:
    """Log a debug message."""
    _logger.debug(msg, *args)


def info(msg: str, *args) -> None:
    """Log an info message."""
    _logger.info(msg, *args)


def warn(msg: str, *args) -> None:
    """Log a warning message."""
    _logger.warning(msg, *args)


def error(msg: str, *args) -> None:
    """Log an error message."""
    _logger.error(msg, *args)
