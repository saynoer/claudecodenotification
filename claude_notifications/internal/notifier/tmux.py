"""tmux integration for click-to-focus notifications."""

import os
import subprocess


def is_tmux() -> bool:
    """Check if running inside tmux."""
    return os.getenv("TMUX") != ""


def get_tmux_socket_path() -> str:
    """Extract tmux socket path from TMUX env var.

    TMUX format: "/private/tmp/tmux-501/default,12345,0"
    """
    tmux_env = os.getenv("TMUX", "")
    if not tmux_env:
        return ""
    idx = tmux_env.find(",")
    if idx > 0:
        return tmux_env[:idx]
    return tmux_env


def get_tmux_path() -> str:
    """Return absolute path to tmux binary."""
    try:
        result = subprocess.run(["which", "tmux"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "tmux"


def get_tmux_pane_target() -> str:
    """Get tmux pane ID (e.g. %42) for the current pane.

    Prefers TMUX_PANE env var, falls back to tmux display-message.
    """
    if pane := os.getenv("TMUX_PANE"):
        return pane

    tmux_path = get_tmux_path()
    socket_path = get_tmux_socket_path()

    try:
        if socket_path:
            result = subprocess.run(
                [tmux_path, "-S", socket_path, "display-message", "-p", "#{pane_id}"],
                capture_output=True, text=True, timeout=10
            )
        else:
            result = subprocess.run(
                [tmux_path, "display-message", "-p", "#{pane_id}"],
                capture_output=True, text=True, timeout=10
            )
        if result.returncode == 0:
            target = result.stdout.strip()
            if target.startswith("%"):
                return target
    except Exception:
        pass

    return ""


def is_tmux_control_mode() -> bool:
    """Check if any tmux client is in control mode (-CC).

    Uses list-clients to check if ANY attached client is in control mode.
    """
    if not is_tmux():
        return False

    tmux_path = get_tmux_path()
    socket_path = get_tmux_socket_path()

    try:
        if socket_path:
            result = subprocess.run(
                [tmux_path, "-S", socket_path, "list-clients", "-F", "#{client_control_mode}"],
                capture_output=True, text=True, timeout=10
            )
        else:
            result = subprocess.run(
                [tmux_path, "list-clients", "-F", "#{client_control_mode}"],
                capture_output=True, text=True, timeout=10
            )
        if result.returncode == 0:
            for line in result.stdout.split("\n"):
                if line.strip() == "1":
                    return True
    except Exception:
        pass

    return False


def build_tmux_notifier_args(title: str, message: str, pane_target: str, bundle_id: str) -> list:
    """Build command-line arguments for terminal-notifier when running inside tmux.

    Uses both -activate and -execute for click-to-focus.
    """
    import time

    tmux_path = get_tmux_path()
    socket_path = get_tmux_socket_path()

    if socket_path:
        tmux_cmd = (
            f"'{tmux_path}' -S '{socket_path}' switch-client -t '{pane_target}' 2>/dev/null; "
            f"'{tmux_path}' -S '{socket_path}' select-window -t '{pane_target}' \\; select-pane -t '{pane_target}'"
        )
    else:
        tmux_cmd = (
            f"'{tmux_path}' switch-client -t '{pane_target}' 2>/dev/null; "
            f"'{tmux_path}' select-window -t '{pane_target}' \\; select-pane -t '{pane_target}'"
        )

    return [
        "-title", title,
        "-message", message,
        "-activate", bundle_id,
        "-execute", tmux_cmd,
        "-group", f"claude-notif-{time.time_ns()}"
    ]
