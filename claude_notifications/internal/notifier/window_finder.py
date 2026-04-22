"""Window focus utilities for click-to-focus support.

This module provides cross-platform window focus functionality.
"""

import logging
import os
import subprocess
import sys


def focus_window(bundle_id: str, cwd: str) -> None:
    """Focus the window matching cwd for the given bundleID app.

    This is the entry point for the focus-window subcommand.
    """
    from . import ax_focus_darwin

    try:
        ax_focus_darwin.focus_app_window(bundle_id, cwd)
    except Exception as e:
        logging.error(f"focus-window: {e}")
        sys.exit(1)


def find_window_by_title(title: str) -> str:
    """Find window by title using various platform tools.

    Returns:
        Window ID as string, or empty string if not found.
    """
    if sys.platform == "darwin":
        return _find_window_macos(title)
    elif sys.platform.startswith("linux"):
        return _find_window_linux(title)
    elif sys.platform == "win32":
        return _find_window_windows(title)
    return ""


def _find_window_macos(title: str) -> str:
    """Find window on macOS using osascript."""
    try:
        script = f'''
tell application "System Events"
    set frontApp to first application process whose windows contain title "{title}"
    set frontmost of frontApp to true
end tell
'''
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)
        return title
    except Exception:
        return ""


def _find_window_linux(title: str) -> str:
    """Find window on Linux using wmctrl or xdotool."""
    # Try wmctrl first
    try:
        result = subprocess.run(
            ["wmctrl", "-F", "-a", title],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return title
    except Exception:
        pass

    # Try xdotool
    try:
        result = subprocess.run(
            ["xdotool", "search", "--name", title],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            window_ids = result.stdout.strip().split("\n")
            if window_ids:
                return window_ids[0]
    except Exception:
        pass

    return ""


def _find_window_windows(title: str) -> str:
    """Find window on Windows using pywin32 or PowerShell."""
    try:
        import win32gui
        hwnd = win32gui.FindWindow(None, title)
        if hwnd:
            win32gui.SetForegroundWindow(hwnd)
            return str(hwnd)
    except Exception:
        pass
    return ""


def activate_window(window_id: str) -> bool:
    """Activate a window by its ID.

    Returns:
        True if successful, False otherwise.
    """
    if sys.platform == "darwin":
        return _activate_window_macos(window_id)
    elif sys.platform.startswith("linux"):
        return _activate_window_linux(window_id)
    elif sys.platform == "win32":
        return _activate_window_windows(window_id)
    return False


def _activate_window_macos(window_id: str) -> bool:
    """Activate window on macOS."""
    try:
        # Use osascript to activate by window ID
        script = f'''
tell application "System Events"
    activate
end tell
'''
        subprocess.run(["osascript", "-e", script], capture_output=True, timeout=10)
        return True
    except Exception:
        return False


def _activate_window_linux(window_id: str) -> bool:
    """Activate window on Linux using xdotool."""
    try:
        result = subprocess.run(
            ["xdotool", "windowactivate", "--sync", window_id],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0
    except Exception:
        return False


def _activate_window_windows(window_id: str) -> bool:
    """Activate window on Windows."""
    try:
        import win32gui
        hwnd = int(window_id)
        win32gui.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False
