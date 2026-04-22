#!/usr/bin/env python3
"""Main entry point for claude-notifications Python rewrite"""
import sys
import json
import os

DEBUG_FILE = os.path.expanduser("~/claude_notifications_debug.log")

def log(msg):
    try:
        with open(DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(f"  [main] {msg}\n")
    except Exception:
        pass

from .protocol import read_stdin_events, HookEvent, NotificationType
from .notifier import NotificationScheduler
from .config import get_settings


def main():
    """Main loop: read events from stdin and send notifications"""
    log("Starting main()")

    settings = get_settings()
    log(f"Settings loaded")

    scheduler = NotificationScheduler()
    log("Scheduler created")

    event_count = 0
    for event in read_stdin_events():
        event_count += 1
        log(f"Event {event_count}: type={event.event_type}")

        try:
            if event.event_type == "Stop" or event.event_type == "SubagentStop":
                notification_type = _determine_type_from_event(event)
                log(f"Stop event -> type: {notification_type}")
                if notification_type:
                    log("Calling scheduler.send()...")
                    scheduler.send(
                        notification_type=notification_type,
                        message=event.message or "Task completed",
                        session_id=event.session_id,
                        cwd=event.cwd,
                    )
                    log("scheduler.send() completed")

            elif event.event_type == "PreToolUse":
                if event.tool_name == "ExitPlanMode":
                    scheduler.send(
                        notification_type=NotificationType.PLAN_READY.value,
                        message=event.message or "Plan ready",
                        session_id=event.session_id,
                        cwd=event.cwd,
                    )
                elif event.tool_name == "AskUserQuestion":
                    scheduler.send(
                        notification_type=NotificationType.QUESTION.value,
                        message=event.message or "Question",
                        session_id=event.session_id,
                        cwd=event.cwd,
                    )

            elif event.event_type == "Notification":
                scheduler.send(
                    notification_type=NotificationType.QUESTION.value,
                    message=event.message or "New notification",
                    session_id=event.session_id,
                    cwd=event.cwd,
                )

        except Exception as e:
            log(f"Exception: {e}")

    log(f"No more events (count={event_count})")


def _determine_type_from_event(event: HookEvent) -> str:
    """Determine notification type from event"""
    if event.tool_name == "ExitPlanMode":
        return NotificationType.PLAN_READY.value
    elif event.tool_name == "AskUserQuestion":
        return NotificationType.QUESTION.value
    else:
        return NotificationType.TASK_COMPLETE.value


if __name__ == "__main__":
    main()
