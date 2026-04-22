"""Per-session state management."""
import json
import os
import time
from pathlib import Path
from typing import Optional

# Platform abstraction - temp directory
def get_temp_dir() -> str:
    """Return the platform-specific temporary directory."""
    return os.path.normpath(os.path.expanduser(os.environ.get('TMP', os.environ.get('TEMP', os.path.join(os.path.expanduser('~'), '.tmp')))))


class SessionState:
    """Represents per-session state."""

    def __init__(
        self,
        session_id: str = "",
        last_interactive_tool: str = "",
        last_timestamp: int = 0,
        last_task_complete_time: int = 0,
        last_notification_time: int = 0,
        last_notification_status: str = "",
        last_notification_message: str = "",
        cwd: str = "",
    ):
        self.session_id = session_id
        self.last_interactive_tool = last_interactive_tool
        self.last_timestamp = last_timestamp
        self.last_task_complete_time = last_task_complete_time
        self.last_notification_time = last_notification_time
        self.last_notification_status = last_notification_status
        self.last_notification_message = last_notification_message
        self.cwd = cwd

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "last_interactive_tool": self.last_interactive_tool,
            "last_ts": self.last_timestamp,
            "last_task_complete_ts": self.last_task_complete_time or None,
            "last_notification_ts": self.last_notification_time or None,
            "last_notification_status": self.last_notification_status or None,
            "last_notification_message": self.last_notification_message or None,
            "cwd": self.cwd,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SessionState":
        return cls(
            session_id=data.get("session_id", ""),
            last_interactive_tool=data.get("last_interactive_tool", ""),
            last_timestamp=data.get("last_ts", 0),
            last_task_complete_time=data.get("last_task_complete_ts", 0),
            last_notification_time=data.get("last_notification_ts", 0),
            last_notification_status=data.get("last_notification_status", ""),
            last_notification_message=data.get("last_notification_message", ""),
            cwd=data.get("cwd", ""),
        )


class Manager:
    """Manages session state."""

    def __init__(self, temp_dir: Optional[str] = None):
        self.temp_dir = temp_dir or get_temp_dir()

    def _get_state_path(self, session_id: str) -> str:
        return os.path.join(self.temp_dir, f"claude-session-state-{session_id}.json")

    def _file_exists(self, path: str) -> bool:
        return os.path.exists(path)

    def _current_timestamp(self) -> int:
        return int(time.time())

    def load(self, session_id: str) -> Optional[SessionState]:
        """Load session state from disk.

        Returns None if state file doesn't exist.
        """
        path = self._get_state_path(session_id)
        if not self._file_exists(path):
            return None

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return SessionState.from_dict(data)
        except (json.JSONDecodeError, IOError):
            return None

    def save(self, state: SessionState) -> None:
        """Save session state to disk."""
        path = self._get_state_path(state.session_id)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(state.to_dict(), f, indent=2)

    def delete(self, session_id: str) -> None:
        """Delete session state."""
        path = self._get_state_path(session_id)
        if self._file_exists(path):
            os.remove(path)

    def update_interactive_tool(self, session_id: str, tool_name: str, cwd: str) -> None:
        """Update the last interactive tool and timestamp."""
        state = self.load(session_id) or SessionState(session_id=session_id)
        state.last_interactive_tool = tool_name
        state.last_timestamp = self._current_timestamp()
        state.cwd = cwd
        self.save(state)

    def update_task_complete(self, session_id: str) -> None:
        """Update the last task complete timestamp."""
        state = self.load(session_id) or SessionState(session_id=session_id)
        state.last_task_complete_time = self._current_timestamp()
        self.save(state)

    def should_suppress_question(self, session_id: str, cooldown_seconds: int) -> bool:
        """Check if a question notification should be suppressed.

        Due to being within the cooldown window after a task completion.
        """
        if cooldown_seconds <= 0:
            return False

        state = self.load(session_id)
        if state is None or state.last_task_complete_time == 0:
            return False

        now = self._current_timestamp()
        elapsed = now - state.last_task_complete_time
        return elapsed < cooldown_seconds

    def update_state(self, session_id: str, status: str, tool_name: str, cwd: str) -> None:
        """Update state based on the detected status."""
        if status in ("task_complete",):
            self.update_task_complete(session_id)
        elif status in ("plan_ready", "question"):
            if tool_name:
                self.update_interactive_tool(session_id, tool_name, cwd)

    def cleanup(self, max_age: int) -> None:
        """Clean up old state files (older than max_age seconds)."""
        self._cleanup_old_files("claude-session-state-*.json", max_age)

    def _cleanup_old_files(self, pattern: str, max_age: int) -> None:
        """Remove files older than maxAge seconds matching a pattern."""
        import glob
        temp_dir = self.temp_dir

        # Find files matching pattern
        search_pattern = os.path.join(temp_dir, pattern)
        matching_files = glob.glob(search_pattern)

        for path in matching_files:
            age = self._file_age(path)
            if age >= 0 and age > max_age:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _file_age(self, path: str) -> float:
        """Return the age of a file in seconds. Returns -1 if file doesn't exist."""
        try:
            mtime = os.path.getmtime(path)
            return self._current_timestamp() - mtime
        except OSError:
            return -1

    def update_last_notification(self, session_id: str, status: str, message: str) -> None:
        """Update the last notification timestamp, status, and message."""
        state = self.load(session_id) or SessionState(session_id=session_id)
        state.last_notification_time = self._current_timestamp()
        state.last_notification_status = status
        state.last_notification_message = message
        self.save(state)

    def should_suppress_question_after_any_notification(self, session_id: str, cooldown_seconds: int) -> bool:
        """Check if a question notification should be suppressed.

        Due to being within the cooldown window after ANY notification.
        """
        if cooldown_seconds <= 0:
            return False

        state = self.load(session_id)
        if state is None or state.last_notification_time == 0:
            return False

        now = self._current_timestamp()
        elapsed = now - state.last_notification_time
        return elapsed < cooldown_seconds

    def is_duplicate_message(self, session_id: str, message: str, window_seconds: int) -> bool:
        """Check if the given message is a duplicate of a recent notification.

        Within the specified time window (in seconds).
        """
        if window_seconds <= 0:
            return False

        state = self.load(session_id)
        if state is None or state.last_notification_time == 0 or not state.last_notification_message:
            return False

        now = self._current_timestamp()
        elapsed = now - state.last_notification_time
        if elapsed > window_seconds:
            return False

        # Compare normalized messages
        return self._normalize_message(message) == self._normalize_message(state.last_notification_message)

    def _normalize_message(self, msg: str) -> str:
        """Normalize a message for comparison.

        - Trimming whitespace
        - Removing trailing dots
        - Converting to lowercase
        """
        msg = msg.strip().rstrip('.').lower()
        return msg