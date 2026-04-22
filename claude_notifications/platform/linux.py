"""Linux platform implementation"""
import shutil
import subprocess
from typing import Optional


TERMINAL_APPS = {
    "vscode": ["code", "Code"],
    "iterm2": ["iTerm", "iTerm2"],
    "gnome_terminal": ["gnome-terminal", "gnome-terminal-server"],
    "konsole": ["konsole"],
    "tmux": ["tmux"],
    "zellij": ["zellij"],
    "kitty": ["kitty"],
    "wezterm": ["wezterm"],
    "alacritty": ["alacritty"],
    "xfce4_terminal": ["xfce4-terminal"],
    "lxterminal": ["lxterminal"],
    "terminator": ["terminator"],
}


def _command_exists(cmd: str) -> bool:
    """Check if a command exists in PATH."""
    return shutil.which(cmd) is not None


def send_notification(title: str, message: str, sound: bool = True) -> bool:
    """发送 Linux 通知，使用 notify-send 命令。

    Args:
        title: 通知标题
        message: 通知内容
        sound: 是否播放声音

    Returns:
        True if notification was sent successfully, False otherwise.
    """
    if not _command_exists("notify-send"):
        return False

    cmd = [
        "notify-send",
        "--app-name=Claude",
        title,
        message,
    ]

    if sound:
        cmd.append("--urgency=normal")
    else:
        cmd.append("--urgency=low")
        cmd.append("--hint=int:suppress-sound:1")

    try:
        result = subprocess.run(cmd, capture_output=True, timeout=10)
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def _focus_with_wmctrl(window_name: str) -> bool:
    """Use wmctrl to focus a window."""
    if not _command_exists("wmctrl"):
        return False

    try:
        result = subprocess.run(
            ["wmctrl", "-a", window_name],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def _focus_with_xdotool(window_name: str) -> bool:
    """Use xdotool to focus a window."""
    if not _command_exists("xdotool"):
        return False

    try:
        # Try searching by name first
        result = subprocess.run(
            ["xdotool", "search", "--name", window_name, "windowactivate", "--sync"],
            capture_output=True,
            timeout=5,
        )
        if result.returncode == 0:
            return True

        # Try searching by class
        result = subprocess.run(
            ["xdotool", "search", "--class", window_name, "windowactivate", "--sync"],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def _focus_with_wmctrl_by_class(class_name: str) -> bool:
    """Use wmctrl to focus a window by its class name."""
    if not _command_exists("wmctrl"):
        return False

    try:
        # Get window list and find matching class
        result = subprocess.run(
            ["wmctrl", "-x", "-l"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode != 0:
            return False

        for line in result.stdout.splitlines():
            if class_name.lower() in line.lower():
                # Extract window ID and activate
                parts = line.split(None, 1)
                if parts:
                    window_id = parts[0]
                    subprocess.run(
                        ["wmctrl", "-i", "-a", window_id],
                        capture_output=True,
                        timeout=5,
                    )
                    return True
        return False
    except (subprocess.TimeoutExpired, OSError):
        return False


def focus_window(window_name: str) -> bool:
    """使用 wmctrl 或 xdotool 聚焦窗口。

    支持的窗口名称/应用：
    - VS Code, Code, vscode
    - iTerm, iTerm2
    - GNOME Terminal, gnome-terminal
    - Konsole
    - tmux
    - zellij
    - kitty
    - WezTerm, wezterm
    - Alacritty
    - XFCE4 Terminal, xfce4-terminal
    - LXTerminal, lxterminal
    - Terminator, terminator

    Args:
        window_name: 窗口名称或应用名

    Returns:
        True if window was focused, False otherwise.
    """
    search_name = window_name.strip()

    # Try wmctrl first (faster and more reliable)
    if _focus_with_wmctrl(search_name):
        return True

    # Try xdotool
    if _focus_with_xdotool(search_name):
        return True

    # Try common terminal app classes with wmctrl
    search_lower = search_name.lower()
    for app_key, class_names in TERMINAL_APPS.items():
        if app_key in search_lower or any(c.lower() in search_lower for c in class_names):
            for class_name in class_names:
                if _focus_with_wmctrl_by_class(class_name):
                    return True

    return False


def focus_terminal() -> bool:
    """聚焦默认终端窗口。

    按优先级尝试：
    1. wmctrl 激活最近使用的窗口
    2. 按顺序尝试常见终端应用

    Returns:
        True if a terminal was focused, False otherwise.
    """
    # Try wmctrl to activate the most recently used window
    if _command_exists("wmctrl"):
        # Get the active window and try to focus it
        result = subprocess.run(
            ["wmctrl", "-a", "N/A"],
            capture_output=True,
        )
        # wmctrl -a with invalid window will list windows, but we just use it to check existence

    # Try common terminals in order of popularity
    priority_terminals = [
        "code",
        "Code",
        "iTerm",
        "iTerm2",
        "gnome-terminal",
        "konsole",
        "kitty",
        "wezterm",
        "alacritty",
        "xfce4-terminal",
    ]

    for terminal in priority_terminals:
        if focus_window(terminal):
            return True

    return False
