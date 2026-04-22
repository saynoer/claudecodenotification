"""Platform detection and utilities for claude-notifications."""

import os
import platform as platform_module
import time
from pathlib import Path


def os_name() -> str:
    """Return the current operating system."""
    system = platform_module.system().lower()
    if system == "windows":
        return "windows"
    elif system == "darwin":
        return "macos"
    elif system == "linux":
        return "linux"
    return "unknown"


def temp_dir() -> str:
    """Return the platform-specific temporary directory (without trailing slash)."""
    temp = os.getenv("TMPDIR", os.getenv("TMP", os.getenv("TEMP", os.path.expanduser("~/tmp"))))
    # Remove trailing slash if present
    while temp.endswith(os.sep) and len(temp) > 1:
        temp = temp[:-1]
    return temp


def file_mtime(path: str) -> int:
    """Return the modification time of a file as Unix timestamp.

    Returns 0 if the file doesn't exist or on error.
    """
    try:
        return int(Path(path).stat().st_mtime)
    except (OSError, FileNotFoundError):
        return 0


def current_timestamp() -> int:
    """Return the current Unix timestamp."""
    return int(time.time())


def file_age(path: str) -> int:
    """Return the age of a file in seconds.

    Returns -1 if the file does not exist.
    """
    mtime = file_mtime(path)
    if mtime == 0:
        return -1
    return current_timestamp() - mtime


def file_exists(path: str) -> bool:
    """Check if a file exists."""
    return Path(path).exists()


def cleanup_old_files(directory: str, pattern: str, max_age: int) -> None:
    """Remove files older than max_age seconds matching a pattern."""
    import glob
    matches = glob.glob(os.path.join(directory, pattern))
    for path in matches:
        age = file_age(path)
        if age >= 0 and age > max_age:
            try:
                os.remove(path)
            except OSError:
                pass  # Ignore errors


def atomic_create_file(path: str) -> tuple[bool, None | Exception]:
    """Create a file atomically using O_EXCL flag.

    Returns (True, None) if file was created, (False, None) if it already exists,
    (False, Exception) on error.
    """
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        os.close(fd)
        return True, None
    except FileExistsError:
        return False, None
    except OSError as e:
        return False, e


def normalize_path(path: str) -> str:
    """Normalize a file path (removes double slashes, etc.)."""
    return os.path.normpath(path)


def expand_env(s: str) -> str:
    """Expand environment variables in a string (like ${VAR} or $VAR)."""
    return os.path.expandvars(s)


def is_windows() -> bool:
    """Return True if running on Windows."""
    return platform_module.system().lower() == "windows"


def is_macos() -> bool:
    """Return True if running on macOS."""
    return platform_module.system().lower() == "darwin"


def is_linux() -> bool:
    """Return True if running on Linux."""
    return platform_module.system().lower() == "linux"
