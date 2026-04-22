"""Configuration loading with fallback chain."""

import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from ..logging import warn


@dataclass
class DebugConfig:
    """Debug/diagnostic settings."""
    benchmark: bool = False


@dataclass
class DesktopConfig:
    """Desktop notification settings."""
    enabled: bool = True
    sound: bool = True
    terminal_bell: Optional[bool] = True
    volume: float = 1.0
    audio_device: str = ""
    app_icon: str = ""
    click_to_focus: bool = True
    terminal_bundle_id: str = ""


@dataclass
class RetryConfig:
    """Retry settings."""
    enabled: bool = True
    max_attempts: int = 3
    initial_backoff: float = 1.0
    max_backoff: float = 10.0


@dataclass
class CircuitBreakerConfig:
    """Circuit breaker settings."""
    enabled: bool = True
    failure_threshold: int = 5
    timeout: float = 30.0
    success_threshold: int = 2


@dataclass
class RateLimitConfig:
    """Rate limiting settings."""
    enabled: bool = True
    requests_per_minute: int = 10


@dataclass
class WebhookConfig:
    """Webhook settings."""
    enabled: bool = False
    preset: str = "custom"
    url: str = ""
    chat_id: str = ""
    format: str = "json"
    headers: Dict[str, str] = field(default_factory=dict)
    payload_fields: Dict[str, Any] = field(default_factory=dict)
    retry: RetryConfig = field(default_factory=RetryConfig)
    circuit_breaker: CircuitBreakerConfig = field(default_factory=CircuitBreakerConfig)
    rate_limit: RateLimitConfig = field(default_factory=RateLimitConfig)


@dataclass
class NotificationsConfig:
    """Notification settings."""
    desktop: DesktopConfig = field(default_factory=DesktopConfig)
    webhook: WebhookConfig = field(default_factory=WebhookConfig)
    suppress_question_after_task_complete_seconds: Optional[int] = 12
    suppress_question_after_any_notification_seconds: Optional[int] = 7
    notify_on_subagent_stop: bool = False
    suppress_for_subagents: Optional[bool] = True
    notify_on_text_response: Optional[bool] = True
    respect_judge_mode: Optional[bool] = True
    suppress_filters: list = field(default_factory=list)
    team_mode: str = "always"


@dataclass
class StatusChannelConfig:
    """Per-channel status overrides."""
    enabled: Optional[bool] = None


@dataclass
class StatusInfo:
    """Configuration for a specific status."""
    enabled: Optional[bool] = True
    desktop: Optional[StatusChannelConfig] = None
    webhook: Optional[StatusChannelConfig] = None
    title: str = ""
    sound: str = ""


@dataclass
class SuppressFilter:
    """Rules for suppressing notifications."""
    name: str = ""
    status: Optional[str] = None
    git_branch: Optional[str] = None
    folder: Optional[str] = None

    def matches(self, status: str, git_branch: str, folder: str) -> bool:
        """Check if filter matches given values."""
        if self.status is not None and self.status != status:
            return False
        if self.git_branch is not None and self.git_branch != git_branch:
            return False
        if self.folder is not None and self.folder != folder:
            return False
        return True

    def has_conditions(self) -> bool:
        """Return True if filter has at least one condition."""
        return self.status is not None or self.git_branch is not None or self.folder is not None


@dataclass
class Config:
    """Main configuration class."""
    notifications: NotificationsConfig = field(default_factory=NotificationsConfig)
    statuses: Dict[str, StatusInfo] = field(default_factory=dict)
    debug: DebugConfig = field(default_factory=DebugConfig)


def _get_plugin_root() -> str:
    """Get plugin root from environment."""
    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT", "")
    if not plugin_root:
        plugin_root = "."
    return plugin_root


def _get_stable_config_dir() -> str:
    """Get stable config directory outside the plugin cache."""
    home = os.path.expanduser("~")
    return os.path.join(home, ".claude", "claude-notifications-python")


def _get_stable_config_path() -> str:
    """Get stable config file path outside the plugin cache."""
    return os.path.join(_get_stable_config_dir(), "config.json")


def default_config() -> Config:
    """Return a config with sensible defaults."""
    plugin_root = _get_plugin_root()

    cfg = Config()
    cfg.notifications = NotificationsConfig()
    cfg.notifications.desktop = DesktopConfig()
    cfg.notifications.desktop.app_icon = os.path.join(plugin_root, "claude_icon.png")
    cfg.notifications.desktop.click_to_focus = True

    cfg.notifications.webhook = WebhookConfig()
    cfg.notifications.webhook.retry = RetryConfig()
    cfg.notifications.webhook.circuit_breaker = CircuitBreakerConfig()
    cfg.notifications.webhook.rate_limit = RateLimitConfig()
    cfg.notifications.webhook.rate_limit.requests_per_minute = 10

    cfg.notifications.suppress_question_after_task_complete_seconds = 12
    cfg.notifications.suppress_question_after_any_notification_seconds = 7

    cfg.statuses = {
        "task_complete": StatusInfo(title="✅ Completed", sound=os.path.join(plugin_root, "sounds", "task-complete.mp3")),
        "review_complete": StatusInfo(title="🔍 Review", sound=os.path.join(plugin_root, "sounds", "review-complete.mp3")),
        "question": StatusInfo(title="❓ Question", sound=os.path.join(plugin_root, "sounds", "question.mp3")),
        "plan_ready": StatusInfo(title="📋 Plan", sound=os.path.join(plugin_root, "sounds", "plan-ready.mp3")),
        "session_limit_reached": StatusInfo(title="⏱️ Session Limit Reached", sound=os.path.join(plugin_root, "sounds", "error.mp3")),
        "api_error": StatusInfo(title="🔴 API Error: 401", sound=os.path.join(plugin_root, "sounds", "error.mp3")),
        "api_error_overloaded": StatusInfo(title="🔴 API Error", sound=os.path.join(plugin_root, "sounds", "error.mp3")),
    }

    return cfg


def load(path: str) -> Tuple[Config, Optional[str]]:
    """Load configuration from a file.

    Returns (config, error). If file doesn't exist, returns default config.
    """
    if not os.path.exists(path):
        return default_config(), None

    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        return default_config(), str(e)

    cfg = _parse_config(data)
    return cfg, None


def _parse_config(data: Dict[str, Any]) -> Config:
    """Parse config from dict."""
    cfg = Config()

    if "notifications" in data:
        notif = data["notifications"]
        cfg.notifications = _parse_notifications(notif)

    if "statuses" in data:
        cfg.statuses = _parse_statuses(data["statuses"])

    if "debug" in data:
        cfg.debug.benchmark = data["debug"].get("benchmark", False)

    return cfg


def _parse_notifications(data: Dict[str, Any]) -> NotificationsConfig:
    """Parse notifications config."""
    notif = NotificationsConfig()

    if "desktop" in data:
        notif.desktop = _parse_desktop(data["desktop"])
    if "webhook" in data:
        notif.webhook = _parse_webhook(data["webhook"])

    notif.suppress_question_after_task_complete_seconds = data.get("suppressQuestionAfterTaskCompleteSeconds")
    notif.suppress_question_after_any_notification_seconds = data.get("suppressQuestionAfterAnyNotificationSeconds")
    notif.notify_on_subagent_stop = data.get("notifyOnSubagentStop", False)
    notif.suppress_for_subagents = data.get("suppressForSubagents")
    notif.notify_on_text_response = data.get("notifyOnTextResponse")
    notif.respect_judge_mode = data.get("respectJudgeMode")
    notif.team_mode = data.get("teamMode", "always")

    if "suppressFilters" in data:
        notif.suppress_filters = _parse_suppress_filters(data["suppressFilters"])

    return notif


def _parse_desktop(data: Dict[str, Any]) -> DesktopConfig:
    """Parse desktop config."""
    desk = DesktopConfig()
    desk.enabled = data.get("enabled", True)
    desk.sound = data.get("sound", True)
    desk.terminal_bell = data.get("terminalBell")
    desk.volume = data.get("volume", 1.0)
    desk.audio_device = data.get("audioDevice", "")
    desk.app_icon = data.get("appIcon", "")
    desk.click_to_focus = data.get("clickToFocus", True)
    desk.terminal_bundle_id = data.get("terminalBundleId", "")
    return desk


def _parse_webhook(data: Dict[str, Any]) -> WebhookConfig:
    """Parse webhook config."""
    wh = WebhookConfig()
    wh.enabled = data.get("enabled", False)
    wh.preset = data.get("preset", "custom")
    wh.url = data.get("url", "")
    wh.chat_id = data.get("chat_id", "")
    wh.format = data.get("format", "json")
    wh.headers = data.get("headers", {})
    wh.payload_fields = data.get("payloadFields", {})

    if "retry" in data:
        wh.retry = RetryConfig(
            enabled=data["retry"].get("enabled", True),
            max_attempts=data["retry"].get("maxAttempts", 3),
            initial_backoff=_parse_backoff(data["retry"].get("initialBackoff", "1s")),
            max_backoff=_parse_backoff(data["retry"].get("maxBackoff", "10s")),
        )

    if "circuitBreaker" in data:
        cb = data["circuitBreaker"]
        wh.circuit_breaker = CircuitBreakerConfig(
            enabled=cb.get("enabled", True),
            failure_threshold=cb.get("failureThreshold", 5),
            timeout=_parse_backoff(cb.get("timeout", "30s")),
            success_threshold=cb.get("successThreshold", 2),
        )

    if "rateLimit" in data:
        rl = data["rateLimit"]
        wh.rate_limit = RateLimitConfig(
            enabled=rl.get("enabled", True),
            requests_per_minute=rl.get("requestsPerMinute", 10),
        )

    return wh


def _parse_backoff(value: str) -> float:
    """Parse duration string like '1s' to seconds."""
    if not value:
        return 1.0
    if isinstance(value, (int, float)):
        return float(value)
    value = str(value).strip()
    if value.endswith('s'):
        try:
            return float(value[:-1])
        except ValueError:
            return 1.0
    elif value.endswith('m'):
        try:
            return float(value[:-1]) * 60
        except ValueError:
            return 1.0
    try:
        return float(value)
    except ValueError:
        return 1.0


def _parse_statuses(data: Dict[str, Any]) -> Dict[str, StatusInfo]:
    """Parse statuses config."""
    statuses = {}
    for key, value in data.items():
        info = StatusInfo()
        info.title = value.get("title", "")
        info.sound = value.get("sound", "")
        info.enabled = value.get("enabled")
        if "desktop" in value:
            info.desktop = StatusChannelConfig(enabled=value["desktop"].get("enabled"))
        if "webhook" in value:
            info.webhook = StatusChannelConfig(enabled=value["webhook"].get("enabled"))
        statuses[key] = info
    return statuses


def _parse_suppress_filters(data: list) -> list:
    """Parse suppress filters."""
    filters = []
    for item in data:
        f = SuppressFilter(
            name=item.get("name", ""),
            status=item.get("status"),
            git_branch=item.get("gitBranch"),
            folder=item.get("folder"),
        )
        filters.append(f)
    return filters


def load_from_plugin_root(plugin_root: str) -> Config:
    """Load configuration with resilient fallback chain:

    1. Stable path (~/.claude/claude-notifications-python/config.json) - preferred
    2. Old path (pluginRoot/config/config.json) - fallback, auto-migrates to stable
    3. Default config - if neither path has valid config
    """
    # 1. Try stable path
    stable_path = _get_stable_config_path()
    if stable_path and os.path.exists(stable_path):
        cfg, err = load(stable_path)
        if err is None:
            return cfg
        warn(f"warning: failed to load config from {stable_path}: {err}, trying legacy path")

    # 2. Try old path
    old_path = os.path.join(plugin_root, "config", "config.json")
    if os.path.exists(old_path):
        cfg, err = load(old_path)
        if err is None and stable_path:
            # Migrate to stable path (best-effort)
            try:
                migrate_config(old_path, stable_path)
            except Exception as e:
                warn(f"warning: config migration failed: {e}")
        elif err:
            warn(f"warning: corrupted config at {old_path}, using defaults")
            return default_config()

        return cfg

    # 3. Neither path has config - return defaults
    return default_config()


def migrate_config(old_path: str, stable_path: str) -> None:
    """Copy config from oldPath to stablePath atomically."""
    if not os.path.exists(old_path):
        return

    with open(old_path, 'r', encoding='utf-8') as f:
        data = f.read()

    dir = os.path.dirname(stable_path)
    os.makedirs(dir, exist_ok=True)

    # Create temp file in same dir for atomic write
    fd, tmp_path = tempfile.mkstemp(dir=dir, prefix="config-", suffix=".json.tmp")
    try:
        os.write(fd, data.encode('utf-8'))
        os.close(fd)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, stable_path)
    except Exception:
        os.close(fd)
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def apply_defaults(cfg: Config) -> Config:
    """Apply default values to missing fields."""
    if cfg.notifications.desktop.volume == 0:
        cfg.notifications.desktop.volume = 1.0

    if not cfg.notifications.webhook.preset:
        cfg.notifications.webhook.preset = "custom"
    if not cfg.notifications.webhook.format:
        cfg.notifications.webhook.format = "json"
    if not cfg.notifications.webhook.headers:
        cfg.notifications.webhook.headers = {}
    if not cfg.notifications.webhook.payload_fields:
        cfg.notifications.webhook.payload_fields = {}

    if cfg.notifications.suppress_question_after_task_complete_seconds is None:
        cfg.notifications.suppress_question_after_task_complete_seconds = 12
    if cfg.notifications.suppress_question_after_any_notification_seconds is None:
        cfg.notifications.suppress_question_after_any_notification_seconds = 7

    defaults = default_config()
    if not cfg.statuses:
        cfg.statuses = defaults.statuses
    else:
        for key, val in defaults.statuses.items():
            if key not in cfg.statuses:
                cfg.statuses[key] = val

    return cfg


# Config methods

def is_webhook_enabled(cfg: Config) -> bool:
    """Return True if webhook notifications are enabled."""
    return cfg.notifications.webhook.enabled


def is_desktop_enabled(cfg: Config) -> bool:
    """Return True if desktop notifications are enabled."""
    return cfg.notifications.desktop.enabled


def get_status_info(cfg: Config, status: str) -> StatusInfo:
    """Return status information for a given status."""
    if status in cfg.statuses:
        return cfg.statuses[status]
    return StatusInfo()


def is_status_enabled(cfg: Config, status: str) -> bool:
    """Return True if notifications for this status are enabled."""
    if status not in cfg.statuses:
        return True
    info = cfg.statuses[status]
    if info.enabled is None:
        return True
    return info.enabled


def get_suppress_question_after_task_complete_seconds(cfg: Config) -> int:
    """Return cooldown in seconds after task completion before question notifications."""
    val = cfg.notifications.suppress_question_after_task_complete_seconds
    return val if val is not None else 12


def get_suppress_question_after_any_notification_seconds(cfg: Config) -> int:
    """Return cooldown in seconds after any notification before question notifications."""
    val = cfg.notifications.suppress_question_after_any_notification_seconds
    return val if val is not None else 7


def should_notify_on_text_response(cfg: Config) -> bool:
    """Return True if notifications should be sent for text-only responses."""
    val = cfg.notifications.notify_on_text_response
    return val if val is not None else True


def should_suppress_for_subagents(cfg: Config) -> bool:
    """Return True if notifications should be suppressed for subagents."""
    val = cfg.notifications.suppress_for_subagents
    return val if val is not None else True


def should_respect_judge_mode(cfg: Config) -> bool:
    """Return True if CLAUDE_HOOK_JUDGE_MODE should suppress notifications."""
    val = cfg.notifications.respect_judge_mode
    return val if val is not None else True


def get_team_mode(cfg: Config) -> str:
    """Return the team notification mode."""
    mode = cfg.notifications.team_mode
    if mode in ("wait-all", "never"):
        return mode
    return "always"


def should_filter(cfg: Config, status: str, git_branch: str, folder: str) -> bool:
    """Return True if any suppress-filter rule matches."""
    for f in cfg.notifications.suppress_filters:
        if f.has_conditions() and f.matches(status, git_branch, folder):
            return True
    return False
