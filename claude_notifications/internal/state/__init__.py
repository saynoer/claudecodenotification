"""Session state management."""

import json
import os
from dataclasses import dataclass
from typing import Optional

from claude_notifications.internal import platform


@dataclass
class SessionState:
    """Per-session state."""

    session_id: str
    last_interactive_tool: str = ""
    last_timestamp: int = 0
    last_task_complete_time: int = 0
    last_notification_time: int = 0
    last_notification_status: str = ""
    last_notification_message: str = ""
    cwd: str = ""


class Manager:
    """Manages session state."""

    def __init__(self):
        self.temp_dir = platform.GetStateDir()
        os.makedirs(self.temp_dir, exist_ok=True)

    def _get_state_path(self, session_id: str) -> str:
        """Get the path to the state file."""
        return os.path.join(self.temp_dir, f"claude-session-state-{session_id}.json")

    def load(self, session_id: str) -> tuple[Optional[SessionState], Optional[Exception]]:
        """Load session state from disk. Returns (None, None) if doesn't exist."""
        path = self._get_state_path(session_id)

        if not platform.FileExists(path):
            return None, None

        try:
            with open(path) as f:
                data = json.load(f)
            state = SessionState(
                session_id=data.get("session_id", session_id),
                last_interactive_tool=data.get("last_interactive_tool", ""),
                last_timestamp=data.get("last_ts", 0),
                last_task_complete_time=data.get("last_task_complete_ts", 0),
                last_notification_time=data.get("last_notification_ts", 0),
                last_notification_status=data.get("last_notification_status", ""),
                last_notification_message=data.get("last_notification_message", ""),
                cwd=data.get("cwd", ""),
            )
            return state, None
        except (json.JSONDecodeError, OSError) as e:
            return None, e

    def save(self, state: SessionState) -> Optional[Exception]:
        """Save session state to disk."""
        path = self._get_state_path(state.session_id)

        data = {
            "session_id": state.session_id,
            "last_interactive_tool": state.last_interactive_tool,
            "last_ts": state.last_timestamp,
            "last_task_complete_ts": state.last_task_complete_time,
            "last_notification_ts": state.last_notification_time,
            "last_notification_status": state.last_notification_status,
            "last_notification_message": state.last_notification_message,
            "cwd": state.cwd,
        }

        try:
            with open(path, "w") as f:
                json.dump(data, f, indent=2)
            return None
        except OSError as e:
            return e

    def delete(self, session_id: str) -> Optional[Exception]:
        """Delete session state."""
        path = self._get_state_path(session_id)
        try:
            if platform.FileExists(path):
                os.remove(path)
            return None
        except OSError as e:
            return e

    def update_interactive_tool(self, session_id: str, tool_name: str, cwd: str) -> Optional[Exception]:
        """Update the last interactive tool and timestamp."""
        state, err = self.load(session_id)
        if err:
            return err

        if state is None:
            state = SessionState(session_id=session_id)

        state.last_interactive_tool = tool_name
        state.last_timestamp = platform.CurrentTimestamp()
        state.cwd = cwd

        return self.save(state)

    def update_task_complete(self, session_id: str) -> Optional[Exception]:
        """Update the last task complete timestamp."""
        state, err = self.load(session_id)
        if err:
            return err

        if state is None:
            state = SessionState(session_id=session_id)

        state.last_task_complete_time = platform.CurrentTimestamp()

        return self.save(state)

    def should_suppress_question(self, session_id: str, cooldown_seconds: int) -> tuple[bool, Optional[Exception]]:
        """Check if question should be suppressed due to cooldown after task complete."""
        if cooldown_seconds <= 0:
            return False, None

        state, err = self.load(session_id)
        if err:
            return False, err

        if state is None or state.last_task_complete_time == 0:
            return False, None

        now = platform.CurrentTimestamp()
        elapsed = now - state.last_task_complete_time

        return elapsed < cooldown_seconds, None

    def update_state(self, session_id: str, status: str, tool_name: str, cwd: str) -> Optional[Exception]:
        """Update state based on detected status."""
        if status == "task_complete":
            return self.update_task_complete(session_id)
        elif status in ("plan_ready", "question") and tool_name:
            return self.update_interactive_tool(session_id, tool_name, cwd)
        return None

    def cleanup(self, max_age: int) -> None:
        """Clean up old state files."""
        platform.CleanupOldFiles(self.temp_dir, "claude-session-state-*.json", max_age)

    def update_last_notification(
        self, session_id: str, status: str, message: str
    ) -> Optional[Exception]:
        """Update the last notification timestamp, status, and message."""
        state, err = self.load(session_id)
        if err:
            return err

        if state is None:
            state = SessionState(session_id=session_id)

        state.last_notification_time = platform.CurrentTimestamp()
        state.last_notification_status = status
        state.last_notification_message = message

        return self.save(state)

    def should_suppress_question_after_any_notification(
        self, session_id: str, cooldown_seconds: int
    ) -> tuple[bool, Optional[Exception]]:
        """Check if question should be suppressed due to cooldown after any notification."""
        if cooldown_seconds <= 0:
            return False, None

        state, err = self.load(session_id)
        if err:
            return False, err

        if state is None or state.last_notification_time == 0:
            return False, None

        now = platform.CurrentTimestamp()
        elapsed = now - state.last_notification_time

        return elapsed < cooldown_seconds, None

    def _normalize_message(self, msg: str) -> str:
        """Normalize message for comparison."""
        return msg.strip().rstrip(".").lower()

    def is_duplicate_message(
        self, session_id: str, message: str, window_seconds: int
    ) -> tuple[bool, Optional[Exception]]:
        """Check if message is a duplicate within time window."""
        if window_seconds <= 0:
            return False, None

        state, err = self.load(session_id)
        if err:
            return False, err

        if state is None or state.last_notification_time == 0 or not state.last_notification_message:
            return False, None

        now = platform.CurrentTimestamp()
        elapsed = now - state.last_notification_time
        if elapsed > window_seconds:
            return False, None

        return self._normalize_message(message) == self._normalize_message(state.last_notification_message), None