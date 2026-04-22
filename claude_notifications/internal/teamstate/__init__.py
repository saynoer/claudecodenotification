"""Team mode state management."""

import os
from typing import Optional

from claude_notifications.internal import platform


class TeamInfo:
    """Team information."""

    def __init__(self, team_name: str = "", members: list[str] = None):
        self.team_name = team_name
        self.members = members or []


class Manager:
    """Manages team state for team mode notifications."""

    def __init__(self):
        self.temp_dir = platform.GetStateDir()
        os.makedirs(self.temp_dir, exist_ok=True)

    def _get_team_path(self, team_name: str) -> str:
        """Get the path to the team state file."""
        return os.path.join(self.temp_dir, f"claude-team-{team_name}.json")

    def _get_idle_path(self, team_name: str) -> str:
        """Get the path to the idle state file."""
        return os.path.join(self.temp_dir, f"claude-team-idle-{team_name}.json")

    def detect_team_lead(self, session_id: str) -> Optional[TeamInfo]:
        """Detect if this session is a team lead.

        In the Python implementation, this is a simplified version
        that relies on environment variables set by Claude Code.
        """
        # Team detection would require Claude Code integration
        # For now, return None (no team detection)
        return None

    def detect_team_by_name(self, team_name: str) -> Optional[TeamInfo]:
        """Get team info by team name."""
        path = self._get_team_path(team_name)
        if not platform.FileExists(path):
            return None

        try:
            import json

            with open(path) as f:
                data = json.load(f)
            return TeamInfo(team_name=data.get("team_name", team_name), members=data.get("members", []))
        except (json.JSONDecodeError, OSError):
            return None

    def record_lead_stopped(self, team_name: str) -> Optional[Exception]:
        """Record that the team lead has stopped."""
        try:
            path = self._get_team_path(team_name)
            os.makedirs(os.path.dirname(path), exist_ok=True)

            import json

            data = {"team_name": team_name, "lead_stopped": True}
            with open(path, "w") as f:
                json.dump(data, f)
            return None
        except OSError as e:
            return e

    def record_teammate_idle(self, team_name: str, teammate_name: str) -> Optional[Exception]:
        """Record that a teammate is idle."""
        try:
            path = self._get_idle_path(team_name)
            os.makedirs(os.path.dirname(path), exist_ok=True)

            import json

            data = {}
            if platform.FileExists(path):
                try:
                    with open(path) as f:
                        data = json.load(f)
                except json.JSONDecodeError:
                    pass

            idle_list = data.get("idle_teammates", [])
            if teammate_name not in idle_list:
                idle_list.append(teammate_name)

            data["idle_teammates"] = idle_list
            data["team_name"] = team_name

            with open(path, "w") as f:
                json.dump(data, f)
            return None
        except OSError as e:
            return e

    def check_all_idle(self, team_name: str, members: list[str]) -> tuple[bool, Optional[Exception]]:
        """Check if all teammates are idle."""
        path = self._get_idle_path(team_name)
        if not platform.FileExists(path):
            return False, None

        try:
            import json

            with open(path) as f:
                data = json.load(f)

            idle_list = data.get("idle_teammates", [])
            for member in members:
                if member not in idle_list:
                    return False, None

            return True, None
        except (json.JSONDecodeError, OSError) as e:
            return False, e

    def mark_notified(self, team_name: str) -> Optional[Exception]:
        """Mark team as notified to prevent duplicate notifications."""
        try:
            path = self._get_team_path(team_name)
            import json

            data = {"team_name": team_name, "notified": True}
            with open(path, "w") as f:
                json.dump(data, f)
            return None
        except OSError as e:
            return e