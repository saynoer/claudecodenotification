"""Hook handler orchestration for claude-notifications."""
import os
import sys
import time
from typing import Optional

from .. import analyzer, config, dedup, logging, notifier, platform, state, summary, teamstate, webhook
from ...pkg.jsonl import parser as jsonl


class HookData:
    """Represents the data received from Claude Code hooks."""

    def __init__(
        self,
        transcript_path: str = "",
        session_id: str = "",
        cwd: str = "",
        tool_name: str = "",
        hook_event_name: str = "",
        team_name: str = "",
        teammate_name: str = "",
    ):
        self.transcript_path = transcript_path
        self.session_id = session_id
        self.cwd = cwd
        self.tool_name = tool_name
        self.hook_event_name = hook_event_name
        self.team_name = team_name
        self.teammate_name = teammate_name

    @classmethod
    def from_dict(cls, data: dict) -> "HookData":
        return cls(
            transcript_path=data.get("transcript_path", ""),
            session_id=data.get("session_id", ""),
            cwd=data.get("cwd", ""),
            tool_name=data.get("tool_name", ""),
            hook_event_name=data.get("hook_event_name", ""),
            team_name=data.get("team_name", ""),
            teammate_name=data.get("teammate_name", ""),
        )


class Handler:
    """Handles hook events."""

    def __init__(self, plugin_root: str):
        """Create a new hook handler."""
        self.plugin_root = plugin_root
        self.cfg = config.load_from_plugin_root(plugin_root)
        self.dedup_mgr = dedup.Manager()
        self.state_mgr = state.Manager()
        self.team_state_mgr = teamstate.Manager("")
        self.notifier_svc = notifier.Notifier(self.cfg)
        self.webhook_svc = webhook.new(self.cfg)

    def handle_hook(self, hook_event: str, hook_data: HookData) -> None:
        """Handle a hook event."""
        # Skip notifications when running in background judge mode
        if self.cfg.should_respect_judge_mode() and os.environ.get("CLAUDE_HOOK_JUDGE_MODE") == "true":
            return

        logging.set_prefix(f"PID:{os.getpid()}")
        logging.debug(f"=== Hook triggered: {hook_event} ===")

        # Validate session ID
        if not hook_data.session_id:
            hook_data.session_id = "unknown"
            logging.warn("Session ID is empty, using 'unknown'")

        logging.debug(
            f"Hook data: session={hook_data.session_id}, transcript={hook_data.transcript_path}, tool={hook_data.tool_name}"
        )

        # Phase 1: Early duplicate check (per hook event type)
        if self.dedup_mgr.check_early_duplicate(hook_data.session_id, hook_event):
            logging.debug("Early duplicate detected, skipping")
            return

        # Check if any notification method is enabled
        if not self.cfg.is_any_notification_enabled():
            logging.debug("All notifications disabled, exiting")
            return

        # Determine status based on hook type
        status = None
        parsed_messages = []

        if hook_event == "PreToolUse":
            status = self._handle_pre_tool_use(hook_data)
        elif hook_event == "Notification":
            status, err = self._handle_notification_event(hook_data)
            if err:
                raise err
        elif hook_event in ("Stop", "SubagentStop"):
            # Check if this is a subagent transcript and should be suppressed
            if self.cfg.should_suppress_for_subagents() and self._is_subagent_transcript(hook_data.transcript_path):
                logging.debug(
                    f"Stop: subagent transcript detected ({hook_data.transcript_path}), suppressing (config: suppressForSubagents)"
                )
                return

            # Team mode handling
            if self.cfg.get_team_mode() == "wait-all":
                team_info = self.team_state_mgr.detect_team_lead(hook_data.session_id)
                if team_info:
                    logging.debug(
                        f"Stop: team lead detected for team {team_info.team_name!r} (members: {len(team_info.members)}), checking team state"
                    )

                    # Record that the lead has stopped
                    self.team_state_mgr.record_lead_stopped(team_info.team_name)

                    # Check if all teammates are already idle
                    all_idle, err = self.team_state_mgr.check_all_idle(team_info.team_name, team_info.members)
                    if err:
                        logging.warn(f"Stop: failed to check team idle state: {err}")

                    if not all_idle:
                        logging.debug(f"Stop: team {team_info.team_name!r} has active teammates, suppressing notification")
                        return

                    logging.debug(f"Stop: team {team_info.team_name!r} all teammates idle, sending notification")
                    self.team_state_mgr.mark_notified(team_info.team_name)
            elif self.cfg.get_team_mode() == "never":
                team_info = self.team_state_mgr.detect_team_lead(hook_data.session_id)
                if team_info:
                    logging.debug(f"Stop: team mode is 'never', suppressing for team {team_info.team_name!r}")
                    return

            # Analyze the transcript to determine status
            status, parsed_messages, err = self._handle_stop_event(hook_data)
            if err:
                raise err

            # Cleanup old locks
            self._cleanup_old_locks()

        elif hook_event == "SubagentStop":
            # Check config: should we suppress subagent notifications?
            if self.cfg.should_suppress_for_subagents() and self._is_subagent_transcript(hook_data.transcript_path):
                logging.debug(
                    f"SubagentStop: subagent transcript detected ({hook_data.transcript_path}), suppressing (config: suppressForSubagents)"
                )
                return

            if not self.cfg.notifications.notify_on_subagent_stop:
                logging.debug("SubagentStop: notifications disabled (config: notifyOnSubagentStop), skipping")
                return

            logging.debug("SubagentStop: notifications enabled (config), processing")
            status, parsed_messages, err = self._handle_stop_event(hook_data)
            if err:
                raise err

            self._cleanup_old_locks()

        elif hook_event == "TeammateIdle":
            return self._handle_teammate_idle(hook_data)
        else:
            raise ValueError(f"unknown hook event: {hook_event}")

        # If status is unknown, skip
        if status == analyzer.Status.UNKNOWN:
            logging.debug("Status is unknown, skipping notification")
            return

        # Check suppress-filters before any state mutations
        git_branch = platform.get_git_branch(hook_data.cwd)
        folder_name = os.path.basename(hook_data.cwd) if hook_data.cwd else ""
        if self.cfg.should_filter(status, git_branch, folder_name):
            logging.debug(f"Notification suppressed by filter: status={status} branch={git_branch!r} folder={folder_name}")
            return

        # Phase 2: Acquire lock before sending (per hook event type)
        acquired, lock_err = self.dedup_mgr.acquire_lock(hook_data.session_id, hook_event)
        if lock_err:
            raise ValueError(f"failed to acquire lock: {lock_err}")
        if not acquired:
            logging.debug("Failed to acquire lock (duplicate), skipping")
            return

        logging.debug("Lock acquired, proceeding with notification")
        # Note: Lock is NOT released - it ages out naturally after 2s to prevent rapid duplicates

        # Check cooldown for question status BEFORE updating notification time
        if status == analyzer.Status.QUESTION:
            logging.debug(f"Checking question cooldown: cooldownSeconds={self.cfg.get_suppress_question_after_any_notification_seconds()}")

            # First, check if we should suppress question after ANY notification
            suppress_after_any, err = self.state_mgr.should_suppress_question_after_any_notification(
                hook_data.session_id,
                self.cfg.get_suppress_question_after_any_notification_seconds(),
            )
            if err:
                logging.warn(f"Failed to check cooldown after any notification: {err}")
            elif suppress_after_any:
                logging.debug("Question suppressed due to recent notification from this session")
                return

            # Also check legacy cooldown after task_complete
            suppress, err = self.state_mgr.should_suppress_question(
                hook_data.session_id,
                self.cfg.get_suppress_question_after_task_complete_seconds(),
            )
            if err:
                logging.warn(f"Failed to check cooldown: {err}")
            elif suppress:
                logging.debug("Question suppressed due to cooldown after task complete")
                return

        # Update state (only for task_complete, PreToolUse already updated state)
        if status == analyzer.Status.TASK_COMPLETE:
            if err := self.state_mgr.update_task_complete(hook_data.session_id):
                logging.warn(f"Failed to update task complete state: {err}")

        # Generate message
        body, actions = self._generate_message(hook_data, status, parsed_messages)
        message = self._join_message_parts(body, actions)

        # Acquire content lock to prevent race between different hooks
        content_lock_acquired, content_lock_err = self.dedup_mgr.acquire_content_lock(hook_data.session_id)
        if content_lock_err:
            logging.warn(f"Failed to acquire content lock: {content_lock_err}")
        elif not content_lock_acquired:
            logging.warn(
                f"Content lock held by another process: session={hook_data.session_id} hook={hook_event} (notification skipped)"
            )
            return

        # Release lock on exit if acquired
        if content_lock_acquired:
            try:
                self.dedup_mgr.release_content_lock(hook_data.session_id)
            except Exception as e:
                logging.warn(f"Failed to release content lock: {e}")

        # Check for duplicate message content (3 minutes = 180 seconds window)
        is_duplicate, err = self.state_mgr.is_duplicate_message(hook_data.session_id, message, 180)
        if err:
            logging.warn(f"Failed to check duplicate message: {err}")
        elif is_duplicate:
            logging.debug("Duplicate message content detected within 3 minutes, skipping")
            return

        # Update last notification time and message
        if err := self.state_mgr.update_last_notification(hook_data.session_id, status, message):
            logging.warn(f"Failed to update last notification: {err}")

        # Send notifications
        self._send_notifications(status, body, actions, hook_data.session_id, hook_data.cwd)

        logging.debug(f"=== Hook completed: {hook_event} ===")

    def _handle_pre_tool_use(self, hook_data: HookData) -> str:
        """Handle PreToolUse hook."""
        logging.debug(f"PreToolUse: tool_name='{hook_data.tool_name}'")

        status = analyzer.get_status_for_pre_tool_use(hook_data.tool_name)

        # Write session state BEFORE returning (prevents race with Notification hook)
        if status in (analyzer.Status.PLAN_READY, analyzer.Status.QUESTION):
            if err := self.state_mgr.update_interactive_tool(hook_data.session_id, hook_data.tool_name, hook_data.cwd):
                logging.warn(f"Failed to update interactive tool state: {err}")
            else:
                logging.debug(f"PreToolUse: session state written (tool={hook_data.tool_name})")

        return status

    def _handle_notification_event(self, hook_data: HookData) -> tuple:
        """Handle Notification hook."""
        logging.debug("Notification event received → question status")
        return analyzer.Status.QUESTION, None

    def _handle_teammate_idle(self, hook_data: HookData) -> None:
        """Handle the TeammateIdle hook event."""
        if not hook_data.team_name or not hook_data.teammate_name:
            logging.debug("TeammateIdle: missing team_name or teammate_name, skipping")
            return

        team_mode = self.cfg.get_team_mode()
        if team_mode != "wait-all":
            logging.debug(f"TeammateIdle: teamMode={team_mode!r}, skipping (only active in wait-all mode)")
            return

        # Dedup: prevent rapid duplicate TeammateIdle events for the same teammate
        dedup_key = f"{hook_data.session_id}-{hook_data.teammate_name}"
        if self.dedup_mgr.check_early_duplicate(dedup_key, "TeammateIdle"):
            logging.debug(f"TeammateIdle: duplicate for {hook_data.teammate_name!r}, skipping")
            return

        logging.debug(f"TeammateIdle: teammate={hook_data.teammate_name!r} team={hook_data.team_name!r}")

        # Get team info to know all expected members
        team_info = self.team_state_mgr.detect_team_by_name(hook_data.team_name)
        if not team_info:
            logging.debug(f"TeammateIdle: team {hook_data.team_name!r} config not found, skipping")
            return

        # Record this teammate as idle
        if err := self.team_state_mgr.record_teammate_idle(hook_data.team_name, hook_data.teammate_name):
            logging.warn(f"TeammateIdle: failed to record idle state: {err}")
            return

        # Check if all conditions are met: lead stopped + all teammates idle
        all_idle, err = self.team_state_mgr.check_all_idle(hook_data.team_name, team_info.members)
        if err:
            logging.warn(f"TeammateIdle: failed to check team idle state: {err}")
            return

        if not all_idle:
            logging.debug(f"TeammateIdle: not all conditions met yet for team {hook_data.team_name!r}")
            return

        # All conditions met — send notification
        logging.debug(f"TeammateIdle: all teammates idle + lead stopped for team {hook_data.team_name!r}, sending notification")

        if err := self.team_state_mgr.mark_notified(hook_data.team_name):
            logging.warn(f"TeammateIdle: failed to mark team notified: {err}")

        status = analyzer.Status.TASK_COMPLETE
        body = f"Team {hook_data.team_name!r}: all teammates finished work"

        self._send_notifications(status, body, "", hook_data.session_id, hook_data.cwd)

        logging.debug("=== Hook completed: TeammateIdle (team notification sent) ===")

    def _handle_stop_event(self, hook_data: HookData) -> tuple:
        """Handle Stop/SubagentStop hooks."""
        if not hook_data.transcript_path:
            logging.warn("Transcript path is empty, skipping notification")
            return analyzer.Status.UNKNOWN, [], None

        if not platform.file_exists(hook_data.transcript_path):
            logging.warn(f"Transcript file not found: {hook_data.transcript_path}")
            return analyzer.Status.UNKNOWN, [], None

        status, messages, err = analyzer.analyze_transcript_with_messages(hook_data.transcript_path, self.cfg)
        if err:
            logging.error(f"Failed to analyze transcript: {err}")
            return analyzer.Status.UNKNOWN, [], None

        logging.debug(f"Analyzed status: {status}")
        return status, messages, None

    def _generate_message(self, hook_data: HookData, status: str, messages: list) -> tuple:
        """Generate a notification body and action summary."""
        # Use pre-parsed messages if available
        if messages:
            body, actions = summary.generate_from_messages_structured(messages, status, self.cfg)
        elif hook_data.transcript_path and platform.file_exists(hook_data.transcript_path):
            # Fallback: read transcript from file (for non-Stop hooks)
            try:
                parsed = jsonl.parse_file(hook_data.transcript_path)
                body, actions = summary.generate_from_messages_structured(parsed, status, self.cfg)
            except Exception:
                body, actions = "", ""
        else:
            body, actions = "", ""

        if not body:
            body = summary.generate_simple(status, self.cfg)

        return body, actions

    def _join_message_parts(self, body: str, actions: str) -> str:
        """Join body and actions with a single space when actions is non-empty."""
        if not actions:
            return body
        return f"{body} {actions}"

    def _send_notifications(self, status: str, body: str, actions: str, session_id: str, cwd: str) -> None:
        """Send desktop and webhook notifications."""
        # Import sessionname here to avoid circular imports
        from .. import sessionname

        session_name = sessionname.generate_session_label(session_id)
        git_branch = platform.get_git_branch(cwd)
        folder_name = os.path.basename(cwd) if cwd else ""

        joined = self._join_message_parts(body, actions)

        # Format: "[sessionname|branch folder] message" or "[sessionname folder] message"
        if git_branch:
            enhanced_message = f"[{session_name}|{git_branch} {folder_name}] {joined}"
        else:
            enhanced_message = f"[{session_name} {folder_name}] {joined}"

        logging.debug(f"Session name: {session_name}, git branch: {git_branch}, folder: {folder_name}")

        status_str = str(status)

        # Send desktop notification (check per-status enabled)
        if self.cfg.is_status_desktop_enabled(status_str):
            try:
                self.notifier_svc.send_desktop(status, enhanced_message, session_id, cwd)
            except Exception as e:
                self._maybe_emit_desktop_permission_guidance(e)
                logging.error(f"Failed to send desktop notification: {e}")
        else:
            logging.debug(f"Desktop notification disabled for status: {status_str}")

        # Send webhook notification (async, check per-status enabled)
        if self.cfg.is_status_webhook_enabled(status_str):
            self.webhook_svc.send_async_with_context(
                webhook.SendContext(
                    status=status,
                    message=enhanced_message,
                    session_id=session_id,
                    cwd=cwd,
                    session_name=session_name,
                    git_branch=git_branch,
                    folder=folder_name,
                    raw_body=body,
                    action_summary=actions,
                )
            )
        else:
            logging.debug(f"Webhook notification disabled for status: {status_str}")

    def _is_subagent_transcript(self, transcript_path: str) -> bool:
        """Check if the transcript path indicates a subagent session."""
        normalized = transcript_path.replace("\\", "/")
        return "/subagents/" in normalized

    def _cleanup_old_locks(self) -> None:
        """Clean up old lock and state files but preserve session state for cooldown."""
        # Cleanup old locks (older than 60 seconds)
        try:
            self.dedup_mgr.cleanup(60)
        except Exception as e:
            logging.warn(f"Failed to cleanup old locks: {e}")

        # Cleanup old state files (older than 60 seconds)
        try:
            self.state_mgr.cleanup(60)
        except Exception as e:
            logging.warn(f"Failed to cleanup old state files: {e}")

    def _maybe_emit_desktop_permission_guidance(self, err: Exception) -> None:
        """Emit guidance for macOS notification permission issues."""
        if not platform.is_macos():
            return

        # Check if it's a permission denied error
        # In Python implementation, we'd check the error type
        if not self._should_emit_permission_guidance():
            return

        message = "[claude-notifications] macOS is blocking ClaudeNotifier notifications. Open System Settings > Notifications > Claude Notifier and enable notifications."
        print(f'{{"systemMessage":{message!r}}}')

    def _should_emit_permission_guidance(self) -> bool:
        """Check if we should emit permission guidance (once per 24 hours)."""
        cache_dir = platform.get_user_cache_dir()
        if not cache_dir:
            return True

        stamp_dir = os.path.join(cache_dir, "claude-notifications-python")
        stamp_path = os.path.join(stamp_dir, "macos-notification-permission-reminder")

        try:
            if os.path.exists(stamp_path):
                mtime = os.path.getmtime(stamp_path)
                if time.time() - mtime < 24 * 3600:
                    return False
        except OSError:
            pass

        try:
            os.makedirs(stamp_dir, 0o755)
            with open(stamp_path, "w") as f:
                f.write(time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()))
        except OSError:
            return True

        return True


def new_handler(plugin_root: str) -> Handler:
    """Create a new hook handler."""
    return Handler(plugin_root)