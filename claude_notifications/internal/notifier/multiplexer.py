"""Terminal multiplexer detection and focus script building.

Supports tmux, zellij, wezterm, and kitty.
"""

import os
import time


def detect_multiplexer_args(title: str, message: str, bundle_id: str):
    """Try each registered multiplexer.

    Returns:
        (args, name) if detected and target obtained,
        (None, name) if detected but target failed,
        (None, "") if no multiplexer detected.
    """
    # Check tmux
    if is_tmux():
        args = build_tmux_click_args(title, message, bundle_id)
        if args:
            return args, "tmux"
        return None, "tmux"

    # Check zellij
    if is_zellij():
        args = build_zellij_click_args(title, message, bundle_id)
        if args:
            return args, "zellij"
        return None, "zellij"

    # Check wezterm
    if is_wezterm():
        args = build_wezterm_click_args(title, message, bundle_id)
        if args:
            return args, "wezterm"
        return None, "wezterm"

    # Check kitty
    if is_kitty():
        args = build_kitty_click_args(title, message, bundle_id)
        if args:
            return args, "kitty"
        return None, "kitty"

    return None, ""


def is_tmux() -> bool:
    """Check if running inside tmux."""
    return os.getenv("TMUX") != ""


def is_zellij() -> bool:
    """Check if running inside zellij session."""
    return os.getenv("ZELLIJ") != ""


def is_wezterm() -> bool:
    """Check if running inside WezTerm."""
    return os.getenv("WEZTERM_PANE") != ""


def is_kitty() -> bool:
    """Check if running inside Kitty with remote control enabled."""
    return os.getenv("KITTY_WINDOW_ID") != "" and os.getenv("KITTY_LISTEN_ON") != ""


def build_tmux_click_args(title: str, message: str, bundle_id: str):
    """Build tmux notification args.

    For iTerm2 tmux -CC (control mode), uses the iTerm2 Python API helper.
    """
    from . import tmux

    target = tmux.get_tmux_pane_target()
    if not target:
        return None

    if _is_iterm2_bundle_id(bundle_id):
        from . import iterm2_helper
        args, err = iterm2_helper.build_iterm2_tmux_notifier_args(title, message, target, bundle_id)
        if err is None:
            return args
        # Fall through to standard tmux

    if tmux.is_tmux_control_mode():
        args, err = _build_tmux_cc_notifier_args(title, message, target, bundle_id)
        if err is None:
            return args

    return tmux.build_tmux_notifier_args(title, message, target, bundle_id)


def build_zellij_click_args(title: str, message: str, bundle_id: str):
    """Build zellij notification args."""
    from . import zellij

    tab_name, session_name = zellij.get_zellij_tab_target()
    if not tab_name or not session_name:
        return None
    return zellij.build_zellij_notifier_args(title, message, tab_name, session_name, bundle_id)


def build_wezterm_click_args(title: str, message: str, bundle_id: str):
    """Build wezterm notification args."""
    from . import wezterm

    pane_id, socket_path = wezterm.get_wezterm_pane_target()
    if not pane_id:
        return None
    return wezterm.build_wezterm_notifier_args(title, message, pane_id, socket_path, bundle_id)


def build_kitty_click_args(title: str, message: str, bundle_id: str):
    """Build kitty notification args."""
    from . import kitty

    window_id, listen_on = kitty.get_kitty_window_target()
    if not window_id or not listen_on:
        return None
    return kitty.build_kitty_notifier_args(title, message, window_id, listen_on, bundle_id)


def _is_iterm2_bundle_id(bundle_id: str) -> bool:
    """Check if bundle ID is iTerm2."""
    return bundle_id == "com.googlecode.iterm2"


def _build_tmux_cc_notifier_args(title: str, message: str, pane_target: str, bundle_id: str):
    """Build tmux control mode notification args."""
    from . import tmux, iterm2_helper

    target = tmux.get_tmux_pane_target()
    if not target:
        return None, Exception("failed to get tmux pane target")

    args, err = iterm2_helper.build_iterm2_tmux_notifier_args(title, message, target, bundle_id)
    return args, err
