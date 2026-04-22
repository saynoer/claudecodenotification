"""Configuration management for claude-notifications"""
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional


DEFAULT_CONFIG = {
    "notifications": {
        "task_complete": {"enabled": True, "sound": True},
        "review_complete": {"enabled": True, "sound": True},
        "question": {"enabled": True, "sound": True},
        "plan_ready": {"enabled": True, "sound": True},
        "session_limit": {"enabled": True, "sound": True},
        "api_error": {"enabled": True, "sound": True},
    },
    "sound": {
        "file": "sounds/default.mp3",
        "volume": 80,
    },
    "webhook": {
        "url": "",
        "enabled": False,
    },
    "git_branch": {
        "enabled": True,
    },
}


def expand_env_vars(value: str) -> str:
    """Expand environment variables in ${VAR} format."""
    if not isinstance(value, str):
        return value
    pattern = re.compile(r"\$\{([^}]+)\}")
    matches = pattern.findall(value)
    for var in matches:
        env_value = os.environ.get(var, f"${{{var}}}")
        value = value.replace(f"${{{var}}}", env_value)
    return value


def expand_value(value: Any) -> Any:
    """Recursively expand environment variables in a config value."""
    if isinstance(value, str):
        return expand_env_vars(value)
    elif isinstance(value, dict):
        return {k: expand_value(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [expand_value(item) for item in value]
    return value


def get_config_path() -> Path:
    """Get the config file path."""
    if sys.platform == "win32" or os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path.home()
    return base / ".claude" / "claude-notifications-go" / "config.json"


def _deep_merge(default: dict, user: dict) -> dict:
    """Deep merge user config into default config."""
    result = default.copy()
    for key, value in user.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(config_path: Optional[Path] = None) -> dict:
    """Load configuration from JSON file with defaults."""
    config = DEFAULT_CONFIG.copy()

    if config_path is None:
        config_path = get_config_path()

    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                user_config = json.load(f)
            config = _deep_merge(config, user_config)
        except (json.JSONDecodeError, IOError):
            pass

    config = expand_value(config)
    return config


def validate_config(config: dict) -> list[str]:
    """Validate configuration and return list of errors."""
    errors = []

    if "sound" in config:
        sound = config["sound"]
        if "volume" in sound:
            volume = sound["volume"]
            if not isinstance(volume, (int, float)) or volume < 0 or volume > 100:
                errors.append("sound.volume must be a number between 0 and 100")

    if "webhook" in config:
        webhook = config["webhook"]
        if webhook.get("url") and not webhook["url"].startswith(("http://", "https://")):
            errors.append("webhook.url must start with http:// or https://")

    if "notifications" in config:
        if not isinstance(config["notifications"], dict):
            errors.append("notifications must be a dictionary")
        else:
            for key in config["notifications"]:
                if key not in DEFAULT_CONFIG["notifications"]:
                    errors.append(f"unknown notification type: {key}")

    return errors


class Config:
    """Configuration manager class."""

    _instance: Optional["Config"] = None

    def __init__(self, config_path: Optional[Path] = None):
        self._config = load_config(config_path)
        self._errors = validate_config(self._config)

    @property
    def notifications(self) -> dict:
        return self._config.get("notifications", DEFAULT_CONFIG["notifications"])

    @property
    def sound(self) -> dict:
        return self._config.get("sound", DEFAULT_CONFIG["sound"])

    @property
    def sound_file(self) -> str:
        return self.sound.get("file", "sounds/default.mp3")

    @property
    def sound_volume(self) -> int:
        return int(self.sound.get("volume", 80))

    @property
    def webhook(self) -> dict:
        return self._config.get("webhook", DEFAULT_CONFIG["webhook"])

    @property
    def webhook_url(self) -> str:
        return self.webhook.get("url", "")

    @property
    def webhook_enabled(self) -> bool:
        return bool(self.webhook.get("enabled", False))

    @property
    def git_branch(self) -> dict:
        return self._config.get("git_branch", DEFAULT_CONFIG["git_branch"])

    @property
    def git_branch_enabled(self) -> bool:
        return bool(self.git_branch.get("enabled", True))

    def is_notification_enabled(self, notification_type: str) -> bool:
        """Check if a notification type is enabled."""
        return self.notifications.get(notification_type, {}).get("enabled", True)

    def is_notification_sound_enabled(self, notification_type: str) -> bool:
        """Check if sound is enabled for a notification type."""
        return self.notifications.get(notification_type, {}).get("sound", True)

    @property
    def errors(self) -> list[str]:
        """Return validation errors."""
        return self._errors

    @property
    def is_valid(self) -> bool:
        """Check if configuration is valid."""
        return len(self._errors) == 0


def get_settings() -> Config:
    """Get singleton Config instance."""
    if Config._instance is None:
        Config._instance = Config()
    return Config._instance
