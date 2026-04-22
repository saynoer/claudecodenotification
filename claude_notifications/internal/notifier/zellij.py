"""zellij integration for click-to-focus notifications."""

import os
import subprocess


def is_zellij() -> bool:
    """Check if running inside zellij session."""
    return os.getenv("ZELLIJ") != ""


def get_zellij_path() -> str:
    """Return absolute path to zellij binary."""
    try:
        result = subprocess.run(["which", "zellij"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "zellij"


def get_zellij_tab_target() -> tuple[str, str]:
    """Get active tab name and session name.

    Returns:
        Tuple of (tab_name, session_name) or (None, None) on failure.
    """
    session_name = os.getenv("ZELLIJ_SESSION_NAME", "")
    if not session_name:
        return "", ""

    zellij_path = get_zellij_path()

    try:
        result = subprocess.run([zellij_path, "action", "dump-layout"],
                                capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            return "", ""

        tab_name = _parse_active_tab_name(result.stdout)
        if not tab_name:
            return "", ""

        return tab_name, session_name
    except Exception:
        return "", ""


def _parse_active_tab_name(layout: str) -> str:
    """Extract name of focused tab from zellij dump-layout output (KDL format).

    Looks for lines matching: tab ... name="..." ... focus=true
    """
    for line in layout.split("\n"):
        trimmed = line.strip()

        if not trimmed.startswith("tab "):
            continue

        if "focus=true" not in trimmed:
            continue

        name = _extract_kdl_string_attr(trimmed, "name")
        if name:
            return name

    return ""


def _extract_kdl_string_attr(line: str, key: str) -> str:
    """Extract value of key="value" attribute from a KDL line."""
    search = key + '="'
    idx = line.find(search)
    if idx < 0:
        return ""

    start = idx + len(search)
    end = line.find('"', start)
    if end < 0:
        return ""

    return line[start:end]


def build_zellij_notifier_args(title: str, message: str, tab_name: str, session_name: str, bundle_id: str) -> list:
    """Build command-line arguments for terminal-notifier when running inside zellij."""
    import time

    zellij_path = get_zellij_path()
    execute_cmd = f"'{zellij_path}' -s '{session_name}' action go-to-tab-name '{tab_name}'"

    return [
        "-title", title,
        "-message", message,
        "-activate", bundle_id,
        "-execute", execute_cmd,
        "-group", f"claude-notif-{time.time_ns()}"
    ]
