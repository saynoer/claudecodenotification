#!/usr/bin/env python3
"""Setup script for claude-notifications Python rewrite.

Run this once to configure Claude Code hooks.
"""
import os
import sys
import json
import shutil
from pathlib import Path

PLUGIN_ROOT = Path(__file__).parent.parent.absolute()
HOOKS_JSON = PLUGIN_ROOT / "hooks" / "hooks.json"
HOOK_PY = PLUGIN_ROOT / "hooks" / "hook.py"
HOOK_WRAPPER = PLUGIN_ROOT / "bin" / "hook-wrapper-python.sh"


def get_claude_dir():
    """Get Claude config directory."""
    if sys.platform == "win32" or os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path.home()
    return base / ".claude"


def get_hooks_config_path():
    """Get path to user's hooks.json."""
    claude_dir = get_claude_dir()
    return claude_dir / "hooks.json"


def create_hooks_json():
    """Create hooks.json in user's Claude config."""
    hooks_config = {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "ExitPlanMode|AskUserQuestion",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{PLUGIN_ROOT}/hooks/hook.py handle-hook PreToolUse",
                            "timeout": 30
                        }
                    ]
                }
            ],
            "Notification": [
                {
                    "matcher": "permission_prompt",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{PLUGIN_ROOT}/hooks/hook.py handle-hook Notification",
                            "timeout": 30
                        }
                    ]
                }
            ],
            "Stop": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{PLUGIN_ROOT}/hooks/hook.py handle-hook Stop",
                            "timeout": 30
                        }
                    ]
                }
            ],
            "SubagentStop": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{PLUGIN_ROOT}/hooks/hook.py handle-hook SubagentStop",
                            "timeout": 30
                        }
                    ]
                }
            ]
        }
    }

    hooks_path = get_hooks_config_path()
    hooks_path.parent.mkdir(parents=True, exist_ok=True)

    with open(hooks_path, "w", encoding="utf-8") as f:
        json.dump(hooks_config, f, indent=2)

    print("[OK] Created {}".format(hooks_path))
    return hooks_path


def create_config():
    """Create default config file."""
    claude_dir = get_claude_dir()
    config_dir = claude_dir / "claude-notifications-go"
    config_dir.mkdir(parents=True, exist_ok=True)

    config = {
        "notifications": {
            "task_complete": {"enabled": True, "sound": True},
            "review_complete": {"enabled": True, "sound": True},
            "question": {"enabled": True, "sound": True},
            "plan_ready": {"enabled": True, "sound": True},
            "session_limit": {"enabled": True, "sound": True},
            "api_error": {"enabled": True, "sound": True}
        },
        "sound": {
            "file": "",
            "volume": 80
        },
        "webhook": {
            "url": "",
            "enabled": False
        },
        "git_branch": {
            "enabled": True
        }
    }

    config_path = config_dir / "config.json"
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)

    print("[OK] Created {}".format(config_path))
    return config_path


def main():
    print("=== claude-notifications Python Setup ===\n")

    # Check Python
    print("Checking Python...")
    if sys.version_info < (3, 10):
        print("[ERROR] Python 3.10+ required, got {}.{}".format(sys.version_info.major, sys.version_info.minor))
        sys.exit(1)
    print("[OK] Python {}.{}.{}".format(sys.version_info.major, sys.version_info.minor, sys.version_info.micro))

    # Create hooks.json
    print("\nConfiguring Claude Code hooks...")
    hooks_path = create_hooks_json()

    # Create config
    print("\nCreating config file...")
    config_path = create_config()

    print("\n=== Setup Complete ===")
    print(f"Hooks: {hooks_path}")
    print(f"Config: {config_path}")
    print("\nRestart Claude Code to enable notifications.")


if __name__ == "__main__":
    main()
