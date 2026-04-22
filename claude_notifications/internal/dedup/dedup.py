"""Two-phase deduplication logic."""
import os
import time
from typing import Optional

# Platform abstraction
def get_temp_dir() -> str:
    """Return the platform-specific temporary directory."""
    return os.path.normpath(os.path.expanduser(os.environ.get('TMP', os.environ.get('TEMP', os.path.join(os.path.expanduser('~'), '.tmp')))))


def file_exists(path: str) -> bool:
    """Check if a file exists."""
    return os.path.exists(path)


def file_age(path: str) -> float:
    """Return the age of a file in seconds. Returns -1 if file doesn't exist."""
    try:
        mtime = os.path.getmtime(path)
        return time.time() - mtime
    except OSError:
        return -1


def atomic_create_file(path: str) -> tuple:
    """Create a file atomically using O_EXCL flag.

    Returns (True, None) if file was created, (False, None) if it already exists,
    (False, error) on other errors.
    """
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        os.close(fd)
        return True, None
    except OSError as e:
        if e.errno == 17:  # File exists
            return False, None
        return False, e


def cleanup_old_files(dir: str, pattern: str, max_age: int) -> None:
    """Remove files older than maxAge seconds matching a pattern."""
    import glob

    search_pattern = os.path.join(dir, pattern)
    matching_files = glob.glob(search_pattern)

    for path in matching_files:
        age = file_age(path)
        if age >= 0 and age > max_age:
            try:
                os.remove(path)
            except OSError:
                pass


class Manager:
    """Handles deduplication using two-phase locking."""

    def __init__(self, temp_dir: Optional[str] = None):
        self.temp_dir = temp_dir or get_temp_dir()

    def _get_lock_path(self, session_id: str, hook_event: Optional[str] = None) -> str:
        """Return the path to the lock file for a session and hook event.

        If hookEvent is empty, uses a global lock for the session (backward compatibility).
        """
        if hook_event:
            return os.path.join(self.temp_dir, f"claude-notification-{session_id}-{hook_event}.lock")
        return os.path.join(self.temp_dir, f"claude-notification-{session_id}.lock")

    def check_early_duplicate(self, session_id: str, hook_event: Optional[str] = None) -> bool:
        """Perform Phase 1 check for duplicates.

        Returns True if this is a duplicate and should be skipped.
        hook_event parameter is optional - if provided, checks hook-specific lock file.
        """
        lock_path = self._get_lock_path(session_id, hook_event)

        if not file_exists(lock_path):
            return False

        # Check lock age
        age = file_age(lock_path)

        # If mtime is unavailable (Windows issue) or lock is fresh (<2s), treat as duplicate
        if age == -1:
            # Lock file mtime unavailable - log warning (in real impl would use logging)
            print(f"Lock file mtime unavailable: {lock_path} (treating as duplicate)")
            return True
        if age >= 0 and age < 2:
            return True

        return False

    def acquire_lock(self, session_id: str, hook_event: Optional[str] = None) -> tuple:
        """Perform Phase 2 lock acquisition.

        Returns (True, None) if lock was successfully acquired, (False, None) if duplicate.
        hook_event parameter is optional - if provided, uses hook-specific lock file.
        """
        lock_path = self._get_lock_path(session_id, hook_event)

        # Try to create lock atomically
        created, err = atomic_create_file(lock_path)
        if err:
            return False, f"failed to create lock file: {err}"

        if created:
            # Lock acquired successfully
            return True, None

        # Lock exists - check if it's stale
        age = file_age(lock_path)

        # If lock is fresh (<2s), we're a duplicate
        if age >= 0 and age < 2:
            return False, None

        # Lock is stale - try to replace it
        try:
            os.remove(lock_path)
        except OSError:
            pass  # Someone else might have deleted it

        # Try again
        created, err = atomic_create_file(lock_path)
        if err:
            return False, f"failed to create lock file after cleanup: {err}"

        return created, None

    def release_lock(self, session_id: str, hook_event: Optional[str] = None) -> None:
        """Release a lock (optional, locks are cleaned up automatically).

        hook_event parameter is optional - if provided, releases hook-specific lock file.
        """
        lock_path = self._get_lock_path(session_id, hook_event)
        if file_exists(lock_path):
            try:
                os.remove(lock_path)
            except OSError:
                pass

    def cleanup(self, max_age: int) -> None:
        """Clean up old lock files (older than maxAge seconds)."""
        cleanup_old_files(self.temp_dir, "claude-notification-*.lock", max_age)

    def cleanup_for_session(self, session_id: str) -> None:
        """Clean up lock file for a specific session."""
        lock_path = self._get_lock_path(session_id)
        if file_exists(lock_path):
            try:
                os.remove(lock_path)
            except OSError:
                pass

    def acquire_content_lock(self, session_id: str) -> tuple:
        """Acquire a lock for content-based deduplication.

        Uses a separate lock file with longer TTL (5s) to prevent race conditions
        between different hook types (Stop, Notification) with same content.

        Returns (True, None) if lock acquired, (False, None) if lock held by another process.
        """
        lock_path = os.path.join(self.temp_dir, f"claude-notification-{session_id}-content.lock")

        # Try to create lock atomically
        created, err = atomic_create_file(lock_path)
        if err:
            return False, f"failed to create content lock file: {err}"

        if created:
            return True, None

        # Lock exists - check if it's stale (5s TTL for content lock)
        age = file_age(lock_path)
        if age >= 0 and age < 5:
            # Lock is fresh - wait a bit and try again
            # This gives the first process time to complete
            return False, None

        # Lock is stale - try to replace it
        try:
            os.remove(lock_path)
        except OSError:
            pass

        created, err = atomic_create_file(lock_path)
        if err:
            return False, f"failed to create content lock file after cleanup: {err}"

        return created, None

    def release_content_lock(self, session_id: str) -> None:
        """Release the content-based deduplication lock."""
        lock_path = os.path.join(self.temp_dir, f"claude-notification-{session_id}-content.lock")
        if file_exists(lock_path):
            try:
                os.remove(lock_path)
            except OSError:
                pass