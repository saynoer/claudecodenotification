#!/usr/bin/env python3
"""Main entry point for claude-notifications.

Can be run as: python -m claude_notifications
Or: python claude_notifications/__main__.py
"""
import json
import sys
import os

# Add parent directory to path for direct execution
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_notifications.config import get_settings
from claude_notifications.notifier import NotificationScheduler
from claude_notifications.protocol import parse_event, NotificationType


def main():
    """Read JSON from stdin and process notifications.

    Handles two modes:
    1. Direct mode: reads JSON events from stdin
    2. Handle-hook mode: called by Claude Code hooks with 'handle-hook <EventType>'
    """
    import argparse

    parser = argparse.ArgumentParser(description="claude-notifications")
    parser.add_argument("handle_hook", nargs="?", help="handle-hook mode")
    parser.add_argument("event_type", nargs="?", help="Event type for handle-hook mode")
    args = parser.parse_args()

    if args.handle_hook == "handle-hook":
        # Claude Code hook mode - just pass through to stdin processing
        pass

    config = get_settings()
    scheduler = NotificationScheduler()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            event = parse_event(line)
        except json.JSONDecodeError:
            print(json.dumps({"status": "error", "error": "Invalid JSON"}))
            sys.stdout.flush()
            continue

        if event.notification_type == NotificationType.UNKNOWN:
            print(json.dumps({"status": "ignored", "type": event.event_type}))
            sys.stdout.flush()
            continue

        if not config.is_notification_enabled(event.notification_type.value):
            print(json.dumps({"status": "disabled", "type": event.notification_type.value}))
            sys.stdout.flush()
            continue

        try:
            scheduler.send(
                notification_type=event.notification_type.value,
                message=event.message or "",
                session_id=event.session_id,
                cwd=event.cwd,
            )
            print(json.dumps({
                "status": "sent",
                "type": event.notification_type.value,
                "session_id": event.session_id,
            }))
        except NotImplementedError:
            print(json.dumps({
                "status": "pending",
                "type": event.notification_type.value,
                "session_id": event.session_id,
            }))
        except Exception as e:
            print(json.dumps({
                "status": "error",
                "type": event.notification_type.value,
                "error": str(e),
            }))

        sys.stdout.flush()


if __name__ == "__main__":
    main()
