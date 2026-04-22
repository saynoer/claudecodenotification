"""macOS-specific notification handling with terminal-notifier support.

This module provides the macOS implementation for notifications,
using terminal-notifier for native notifications with click-to-focus support.
"""

import logging
import os
import subprocess
import time
from typing import Optional, Tuple


# Terminal bundle ID map
TERMINAL_BUNDLE_ID_MAP = {
    "Apple_Terminal": "com.apple.Terminal",
    "iTerm.app": "com.googlecode.iterm2",
    "WarpTerminal": "dev.warp.Warp-Stable",
    "kitty": "net.kovidgoyal.kitty",
    "ghostty": "com.mitchellh.ghostty",
    "WezTerm": "com.github.wez.wezterm",
    "Alacritty": "org.alacritty",
    "Hyper": "co.zeit.hyper",
    "vscode": "com.microsoft.VSCode",
}


def get_terminal_bundle_id(config_override: str = "") -> str:
    """Determine the bundle ID of the current terminal.

    Priority:
    1. configOverride (if provided)
    2. __CFBundleIdentifier env var
    3. TERM_PROGRAM env var mapped to known bundle IDs
    4. Inside tmux: TERM_PROGRAM from tmux session environment
    5. Fallback to com.apple.Terminal
    """
    if config_override:
        return config_override

    if bundle_id := os.getenv("__CFBundleIdentifier"):
        return bundle_id

    if term_program := os.getenv("TERM_PROGRAM"):
        if bundle_id := TERMINAL_BUNDLE_ID_MAP.get(term_program):
            return bundle_id

    if is_tmux():
        if bundle_id := _get_bundle_id_from_tmux_env():
            return bundle_id

    return "com.apple.Terminal"


def _get_bundle_id_from_tmux_env() -> str:
    """Retrieve TERM_PROGRAM from the tmux environment."""
    import subprocess

    for flag in ["", "-g"]:
        args = ["tmux", "show-environment", flag, "TERM_PROGRAM"]
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                line = result.stdout.strip()
                if "=" in line:
                    _, value = line.split("=", 1)
                    if bundle_id := TERMINAL_BUNDLE_ID_MAP.get(value):
                        return bundle_id
        except Exception:
            continue
    return ""


def get_terminal_notifier_path() -> Tuple[str, None]:
    """Return the path to terminal-notifier binary.

    Priority:
    1. ClaudeNotifier.app (embedded in plugin)
    2. terminal-notifier.app (legacy)
    3. System-installed via brew
    """
    import sys
    from pathlib import Path

    plugin_root = os.getenv("CLAUDE_PLUGIN_ROOT", "")

    if plugin_root:
        # Check ClaudeNotifier (preferred)
        modern_path = Path(plugin_root) / "bin" / "ClaudeNotifier.app" / "Contents" / "MacOS" / "terminal-notifier-modern"
        if modern_path.exists():
            return str(modern_path), None

        # Check legacy terminal-notifier
        legacy_path = Path(plugin_root) / "bin" / "terminal-notifier.app" / "Contents" / "MacOS" / "terminal-notifier"
        if legacy_path.exists():
            return str(legacy_path), None

    # Check system installation
    try:
        result = subprocess.run(["which", "terminal-notifier"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip(), None
    except Exception:
        pass

    return "", RuntimeError("terminal-notifier not found")


def is_terminal_notifier_available() -> bool:
    """Check if terminal-notifier is available."""
    try:
        _, err = get_terminal_notifier_path()
        return err is None
    except Exception:
        return False


def send_with_terminal_notifier(title: str, message: str, subtitle: str, session_id: str,
                                 time_sensitive: bool, cwd: str, click_to_focus: bool) -> None:
    """Send notification via terminal-notifier with click-to-focus support.

    Args:
        title: Notification title.
        message: Notification message.
        subtitle: Subtitle text.
        session_id: Session ID for thread grouping.
        time_sensitive: Whether notification is time-sensitive.
        cwd: Working directory for window-specific focus.
        click_to_focus: Whether to enable click-to-focus.

    Raises:
        NotificationPermissionDeniedError: If permission is denied.
        RuntimeError: If notification sending fails.
    """
    from . import multiplexer

    notifier_path, err = get_terminal_notifier_path()
    if err:
        raise err

    bundle_id = get_terminal_bundle_id("")

    # Detect multiplexer and build args
    mux_args, mux_name = multiplexer.detect_multiplexer_args(title, message, bundle_id)
    if mux_args:
        args = mux_args
        logging.debug(f"{mux_name} detected, using multiplexer-specific -execute")
    else:
        if mux_name:
            logging.debug(f"{mux_name} detected but target capture failed, falling back to -activate")

        # Build args for non-multiplexer case
        args = _build_terminal_notifier_args(title, message, bundle_id, cwd, click_to_focus)

    # Append shared options
    if subtitle:
        args.extend(["-subtitle", subtitle])
    if session_id:
        args.extend(["-threadID", session_id])
    if time_sensitive:
        args.extend(["-timeSensitive"])
    args.append("-nosound")

    # Check if this is ClaudeNotifier.app
    if _is_claude_notifier_app(notifier_path):
        _run_claude_notifier_app(notifier_path, args)
    else:
        cmd = [notifier_path] + args
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"terminal-notifier error: {result.stderr.decode('utf-8', errors='replace')}")


def _is_claude_notifier_app(notifier_path: str) -> bool:
    """Check if notifier_path is ClaudeNotifier.app."""
    from pathlib import Path
    p = Path(notifier_path)
    return p.parent.name == "MacOS" and p.grandparent.name == "Contents" and "ClaudeNotifier.app" in str(p)


def _run_claude_notifier_app(app_path: str, args: list) -> None:
    """Run ClaudeNotifier.app via open command."""
    import tempfile
    from pathlib import Path

    temp_dir = tempfile.mkdtemp(prefix="claude-notifier-open-")
    stdout_path = Path(temp_dir) / "stdout.log"
    stderr_path = Path(temp_dir) / "stderr.log"

    try:
        open_args = [
            "-W", "-n", "-i", "/dev/null",
            "-o", str(stdout_path),
            "--stderr", str(stderr_path),
            app_path,
            "--args", "-launchedViaLaunchServices"
        ]
        open_args.extend(args)

        result = subprocess.run(["open"] + open_args, capture_output=True, timeout=30)

        # Check stderr for permission denied
        try:
            stderr_text = stderr_path.read_text().strip()
        except Exception:
            stderr_text = ""

        if "Notification permission denied" in stderr_text or "permission denied" in stderr_text.lower():
            from .notifier import NotificationPermissionDeniedError
            raise NotificationPermissionDeniedError(stderr_text)

        if result.returncode != 0:
            if stderr_text:
                raise RuntimeError(f"ClaudeNotifier open failed: {result.stderr.decode('utf-8', errors='replace')}, stderr: {stderr_text}")
            raise RuntimeError(f"ClaudeNotifier open failed: {result.stderr.decode('utf-8', errors='replace')}")

        if stderr_text:
            # Check for error messages
            if "error" in stderr_text.lower() or "failed" in stderr_text.lower():
                raise RuntimeError(f"ClaudeNotifier reported an error: {stderr_text}")

    finally:
        # Clean up temp dir
        import shutil
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass


def _build_terminal_notifier_args(title: str, message: str, bundle_id: str, cwd: str, click_to_focus: bool) -> list:
    """Build command-line arguments for terminal-notifier."""
    args = ["-title", title, "-message", message]

    if click_to_focus:
        focus_script = _build_focus_script(bundle_id, cwd)
        if focus_script:
            args.extend(["-execute", focus_script])
        else:
            args.extend(["-activate", bundle_id])

    args.extend(["-group", f"claude-notif-{time.time_ns()}"])

    return args


def _build_focus_script(bundle_id: str, cwd: str) -> str:
    """Build the shell command for -execute in terminal-notifier."""
    from . import tmux, zellij, wezterm, kitty

    # Check multiplexer-specific scripts
    if _is_iterm2_bundle_id(bundle_id):
        return _build_iterm2_focus_script(cwd)

    if _is_ghostty_bundle_id(bundle_id):
        if cwd:
            return _build_ghostty_focus_script(bundle_id, cwd)
        return ""

    if cwd:
        folder_name = os.path.basename(cwd)
        if folder_name and folder_name != "." and folder_name != os.sep:
            if _is_electron_editor_bundle_id(bundle_id):
                return _build_electron_editor_focus_script(bundle_id, cwd)
            return _build_binary_focus_script(bundle_id, cwd)

    return ""


def _is_iterm2_bundle_id(bundle_id: str) -> bool:
    """Check if bundle ID is iTerm2."""
    return bundle_id == "com.googlecode.iterm2"


def _is_ghostty_bundle_id(bundle_id: str) -> bool:
    """Check if bundle ID is Ghostty."""
    return bundle_id == "com.mitchellh.ghostty"


def _is_electron_editor_bundle_id(bundle_id: str) -> bool:
    """Check if bundle ID is an Electron-based editor."""
    return bundle_id in ["com.microsoft.VSCode", "com.microsoft.VSCodeInsiders", "com.todesktop.230313mzl4w4u92"]


def _shell_quote(s: str) -> str:
    """Wrap s in single quotes, escaping internal single quotes."""
    return "'" + s.replace("'", "'\\''") + "'"


def _build_binary_focus_script(bundle_id: str, cwd: str) -> str:
    """Build the -execute script for binary focus-window subcommand."""
    import sys
    exe = sys.executable
    return f"{_shell_quote(exe)} focus-window {_shell_quote(bundle_id)} {_shell_quote(cwd)}"


def _build_electron_editor_focus_script(bundle_id: str, cwd: str) -> str:
    """Build the -execute script for Electron-based editors."""
    return _build_binary_focus_script(bundle_id, cwd)


def _build_ghostty_focus_script(bundle_id: str, cwd: str) -> str:
    """Build the -execute script for Ghostty."""
    return _build_binary_focus_script(bundle_id, cwd)


def _build_iterm2_focus_script(cwd: str) -> str:
    """Build iTerm2 focus script using Python API helper."""
    from . import iterm2_helper

    python_path, script_path, ok = iterm2_helper.get_iterm2_python_env()
    if not ok:
        return ""

    helper_cmd = f"{_shell_quote(python_path)} {_shell_quote(script_path)}"

    session_id = os.getenv("ITERM_SESSION_ID", "")
    if session_id:
        helper_cmd += f" --termid {_shell_quote(session_id)}"

    if cwd:
        helper_cmd += f" --cwd {_shell_quote(cwd)}"

    # Fallback to app activation if helper fails
    return f"{helper_cmd} >/dev/null 2>&1 || open -a iTerm"


def _build_tmux_focus_script(bundle_id: str, cwd: str) -> str:
    """Build tmux focus script."""
    from . import tmux

    pane_target = tmux.get_tmux_pane_target()
    if not pane_target:
        return ""

    tmux_path = tmux.get_tmux_path()
    socket_path = tmux.get_tmux_socket_path()

    if socket_path:
        tmux_cmd = (
            f"'tmux' -S '{socket_path}' switch-client -t '{pane_target}' 2>/dev/null; "
            f"'tmux' -S '{socket_path}' select-window -t '{pane_target}' \\; select-pane -t '{pane_target}'"
        )
    else:
        tmux_cmd = (
            f"'tmux' switch-client -t '{pane_target}' 2>/dev/null; "
            f"'tmux' select-window -t '{pane_target}' \\; select-pane -t '{pane_target}'"
        )

    return tmux_cmd


def _build_zellij_focus_script(bundle_id: str, cwd: str) -> str:
    """Build zellij focus script."""
    from . import zellij

    tab_name, session_name = zellij.get_zellij_tab_target()
    if not tab_name or not session_name:
        return ""

    return f"'zellij' -s '{session_name}' action go-to-tab-name '{tab_name}'"


def _build_wezterm_focus_script(bundle_id: str, cwd: str) -> str:
    """Build wezterm focus script."""
    from . import wezterm

    pane_id, socket_path = wezterm.get_wezterm_pane_target()
    if not pane_id:
        return ""

    wezterm_path = wezterm.get_wezterm_path()
    if socket_path:
        return f"{_shell_quote(wezterm_path)} cli activate-pane --pane-id {pane_id} --unix-socket '{socket_path}'"
    return f"{_shell_quote(wezterm_path)} cli activate-pane --pane-id {pane_id}"


def _build_kitty_focus_script(bundle_id: str, cwd: str) -> str:
    """Build kitty focus script."""
    from . import kitty

    window_id, listen_on = kitty.get_kitty_window_target()
    if not window_id or not listen_on:
        return ""

    kitten_path = kitty.get_kitty_path()
    return f"{_shell_quote(kitten_path)} @ --to '{listen_on}' focus-window --match id:{window_id}"


# Multiplexer detection and args building
def detect_multiplexer_args(title: str, message: str, bundle_id: str) -> tuple[Optional[list], str]:
    """Try each registered multiplexer.

    Returns:
        (args, name) if detected and target obtained,
        (None, name) if detected but target failed,
        (None, "") if no multiplexer detected.
    """
    from . import multiplexer

    # Check tmux
    if multiplexer.is_tmux():
        args = multiplexer.build_tmux_click_args(title, message, bundle_id)
        if args:
            return args, "tmux"
        return None, "tmux"

    # Check zellij
    if multiplexer.is_zellij():
        args = multiplexer.build_zellij_click_args(title, message, bundle_id)
        if args:
            return args, "zellij"
        return None, "zellij"

    # Check wezterm
    if multiplexer.is_wezterm():
        args = multiplexer.build_wezterm_click_args(title, message, bundle_id)
        if args:
            return args, "wezterm"
        return None, "wezterm"

    # Check kitty
    if multiplexer.is_kitty():
        args = multiplexer.build_kitty_click_args(title, message, bundle_id)
        if args:
            return args, "kitty"
        return None, "kitty"

    return None, ""


def is_tmux() -> bool:
    """Check if running inside tmux."""
    return os.getenv("TMUX") != ""


def get_tmux_pane_target() -> str:
    """Get the tmux pane ID."""
    from . import tmux
    return tmux.get_tmux_pane_target()


def is_zellij() -> bool:
    """Check if running inside zellij."""
    return os.getenv("ZELLIJ") != ""


def is_wezterm() -> bool:
    """Check if running inside WezTerm."""
    return os.getenv("WEZTERM_PANE") != ""


def is_kitty() -> bool:
    """Check if running inside Kitty."""
    return os.getenv("KITTY_WINDOW_ID") != "" and os.getenv("KITTY_LISTEN_ON") != ""
