"""Deduplication using file locks."""

import os
from typing import Optional

from claude_notifications.internal import platform


class Manager:
    """Handles deduplication using two-phase locking."""

    def __init__(self):
        self.temp_dir = platform.GetStateDir()
        os.makedirs(self.temp_dir, exist_ok=True)

    def _get_lock_path(self, session_id: str, *hook_event: str) -> str:
        """Get the path to the lock file."""
        if hook_event and hook_event[0]:
            return os.path.join(self.temp_dir, f"claude-notification-{session_id}-{hook_event[0]}.lock")
        return os.path.join(self.temp_dir, f"claude-notification-{session_id}.lock")

    def check_early_duplicate(self, session_id: str, *hook_event: str) -> bool:
        """Phase 1 check for duplicates. Returns True if duplicate."""
        lock_path = self._get_lock_path(session_id, *hook_event)

        if not platform.FileExists(lock_path):
            return False

        age = platform.FileAge(lock_path)

        if age == -1:
            return True
        if age >= 0 and age < 2:
            return True

        return False

    def acquire_lock(self, session_id: str, *hook_event: str) -> tuple[bool, Optional[Exception]]:
        """Phase 2 lock acquisition. Returns (True, None) if lock acquired."""
        lock_path = self._get_lock_path(session_id, *hook_event)

        created, err = platform.AtomicCreateFile(lock_path)
        if err:
            return False, err

        if created:
            return True, None

        age = platform.FileAge(lock_path)

        if age >= 0 and age < 2:
            return False, None

        # Lock is stale - try to replace it
        try:
            os.remove(lock_path)
        except OSError:
            pass

        created, err = platform.AtomicCreateFile(lock_path)
        if err:
            return False, err

        return created, None

    def release_lock(self, session_id: str, *hook_event: str) -> Optional[Exception]:
        """Release a lock."""
        lock_path = self._get_lock_path(session_id, *hook_event)
        try:
            if platform.FileExists(lock_path):
                os.remove(lock_path)
            return None
        except OSError as e:
            return e

    def cleanup(self, max_age: int) -> None:
        """Clean up old lock files."""
        platform.CleanupOldFiles(self.temp_dir, "claude-notification-*.lock", max_age)

    def cleanup_for_session(self, session_id: str) -> None:
        """Clean up lock file for a specific session."""
        lock_path = self._get_lock_path(session_id)
        try:
            if platform.FileExists(lock_path):
                os.remove(lock_path)
        except OSError:
            pass

    def acquire_content_lock(self, session_id: str) -> tuple[bool, Optional[Exception]]:
        """Acquire lock for content-based deduplication (5s TTL)."""
        lock_path = os.path.join(self.temp_dir, f"claude-notification-{session_id}-content.lock")

        created, err = platform.AtomicCreateFile(lock_path)
        if err:
            return False, err

        if created:
            return True, None

        age = platform.FileAge(lock_path)
        if age >= 0 and age < 5:
            return False, None

        try:
            os.remove(lock_path)
        except OSError:
            pass

        created, err = platform.AtomicCreateFile(lock_path)
        if err:
            return False, err

        return created, None

    def release_content_lock(self, session_id: str) -> Optional[Exception]:
        """Release the content-based deduplication lock."""
        lock_path = os.path.join(self.temp_dir, f"claude-notification-{session_id}-content.lock")
        try:
            if platform.FileExists(lock_path):
                os.remove(lock_path)
            return None
        except OSError as e:
            return e