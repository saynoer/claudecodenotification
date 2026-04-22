"""Platform utilities for cross-platform operations."""

import os
import sys
import time
from pathlib import Path
from typing import Optional


def os_name() -> str:
    """Return the current operating system."""
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        return "macos"
    elif sys.platform == "linux":
        return "linux"
    else:
        return "unknown"


def temp_dir() -> str:
    """Return the platform-specific temporary directory (without trailing slash)."""
    temp = os.path.expanduser("~/AppData/Local/Temp" if is_windows() else "/tmp")
    return temp.rstrip(os.sep)


def file_mtime(path: str) -> int:
    """Return the modification time of a file as Unix timestamp."""
    try:
        return int(Path(path).stat().st_mtime)
    except (OSError, FileNotFoundError):
        return 0


def current_timestamp() -> int:
    """Return the current Unix timestamp."""
    return int(time.time())


def file_age(path: str) -> int:
    """Return the age of a file in seconds. Returns -1 if the file doesn't exist."""
    mtime = file_mtime(path)
    if mtime == 0:
        return -1
    return current_timestamp() - mtime


def file_exists(path: str) -> bool:
    """Check if a file exists."""
    return os.path.exists(path)


def cleanup_old_files(directory: str, pattern: str, max_age: int) -> None:
    """Remove files older than maxAge seconds matching a pattern."""
    import glob
    matches = glob.glob(os.path.join(directory, pattern))
    for path in matches:
        age = file_age(path)
        if age >= 0 and age > max_age:
            try:
                os.remove(path)
            except OSError:
                pass


def atomic_create_file(path: str) -> tuple:
    """Create a file atomically using O_EXCL flag.

    Returns (True, None) if file was created, (False, None) if it already exists.
    """
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        os.close(fd)
        return (True, None)
    except FileExistsError:
        return (False, None)
    except OSError as e:
        return (False, e)


def normalize_path(path: str) -> str:
    """Normalize a file path (removes double slashes, etc.)."""
    return os.path.normpath(path)


def expand_env(s: str) -> str:
    """Expand environment variables in a string (like ${VAR} or $VAR)."""
    return os.path.expandvars(s)


def is_windows() -> bool:
    """Return True if running on Windows."""
    return sys.platform == "win32"


def is_macos() -> bool:
    """Return True if running on macOS."""
    return sys.platform == "darwin"


def is_linux() -> bool:
    """Return True if running on Linux."""
    return sys.platform == "linux"
