#!/usr/bin/env python3
"""CLI entry point for claude-notifications."""

import json
import os
import sys
from pathlib import Path

import click

from claude_notifications.internal import audio, config, errorhandler, hooks, logging


def get_plugin_root():
    """Determine the plugin root directory."""
    # Try CLAUDE_PLUGIN_ROOT environment variable first
    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if plugin_root:
        return plugin_root

    # Try to find plugin root relative to executable
    exe = sys.executable
    if exe:
        exe_dir = Path(exe).parent
        if exe_dir.name == "bin" or exe_dir.name == "Scripts":
            return str(exe_dir.parent)

    # Fallback to current directory
    return os.getcwd()


@click.group()
@click.version_option(version="1.38.0")
def main():
    """Claude Notifications - Smart notifications for Claude Code."""
    pass


@main.command()
@click.argument("hook_event")
def handle_hook(hook_event: str):
    """Handle a Claude Code hook event."""
    # Initialize global error handler with panic recovery
    errorhandler.init(log_to_console=True, exit_on_critical=False, recovery_enabled=True)

    # Add global panic recovery
    try:
        errorhandler.handle_panic()
    except Exception:
        errorhandler.handle_panic()
        sys.exit(1)

    plugin_root = get_plugin_root()

    # Initialize logger
    try:
        logging.init_logger(plugin_root)
    except Exception as e:
        errorhandler.handle_critical_error(e, "Failed to initialize logger")
        sys.exit(1)

    logging.close_on_exit(True)

    # Create handler
    try:
        handler = hooks.Handler(plugin_root)
    except Exception as e:
        errorhandler.handle_critical_error(e, "Failed to create handler")
        sys.exit(1)

    # Read JSON from stdin
    try:
        hook_data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as e:
        errorhandler.handle_critical_error(e, "Failed to parse hook data")
        sys.exit(1)

    # Handle hook
    try:
        handler.handle_hook(hook_event, hook_data)
    except Exception as e:
        errorhandler.handle_critical_error(e, "Failed to handle hook")
        sys.exit(1)


@main.command()
@click.argument("sound_path")
@click.option("--volume", "-v", default=1.0, help="Volume level (0.0-1.0)")
@click.option("--device", "-d", default="", help="Audio device name")
def play_sound(sound_path: str, volume: float, device: str):
    """Play a sound file."""
    player = None
    try:
        player = audio.Player(device, volume)
        player.play(sound_path)
    except Exception as e:
        click.echo(f"play-sound: failed to play {sound_path}: {e}", err=True)
        if player:
            player.close()
        sys.exit(1)

    if player:
        player.close()


@main.command()
def daemon():
    """Run the notification daemon (Linux only)."""
    if sys.platform != "linux":
        click.echo("daemon: Linux only command", err=True)
        sys.exit(1)

    # Import here to avoid import errors on non-Linux platforms
    from claude_notifications.internal.daemon import run_daemon

    run_daemon()


@main.command()
@click.argument("bundle_id")
@click.argument("cwd")
def focus_window(bundle_id: str, cwd: str):
    """Focus specific app window (internal, used by click-to-focus)."""
    # Import here to avoid import errors
    from claude_notifications.internal.notifier import focus_app_window

    try:
        focus_app_window(bundle_id, cwd)
    except Exception as e:
        click.echo(f"focus-window: {e}", err=True)
        sys.exit(1)


@main.command()
def version():
    """Show version information."""
    click.echo("claude-notifications v1.38.0")


if __name__ == "__main__":
    main()
