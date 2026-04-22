"""Webhook runtime context for template resolution."""

import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..platform import expand_env, file_exists
from ..sessionname import generate_session_label


TEMPLATE_PATTERN = re.compile(r'\$\{\{\s*([^{}]+?)\s*\}\}')


class RuntimeContext:
    """Context for resolving webhook templates."""

    def __init__(
        self,
        send_ctx: "SendContext",
        status_info: "StatusInfo",
        git_meta: Optional[Dict[str, str]] = None,
    ):
        self.send_ctx = send_ctx
        self.status_info = status_info
        self.now = time.time()
        self._git_meta = git_meta
        self._git_loaded = git_meta is not None

    def resolve_headers(self, headers: Dict[str, str]) -> Dict[str, str]:
        """Resolve headers with template values."""
        if not headers:
            return {}

        resolved = {}
        for key, value in headers.items():
            rendered = self._resolve_string(value)
            if rendered[2]:
                resolved[key] = rendered[0]
        return resolved

    def resolve_payload_fields(self, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Resolve payload fields with template values."""
        if not fields:
            return None

        result, ok, _ = self._resolve_value("", fields)
        if not ok:
            return {}
        if isinstance(result, dict):
            return result
        return None

    def _resolve_value(self, path: str, value: Any) -> Tuple[Any, bool, Optional[Exception]]:
        """Resolve a value, handling nested structures."""
        if isinstance(value, str):
            result, ok, err = self._resolve_string(value)
            return result, ok, err
        elif isinstance(value, dict):
            resolved = {}
            for k, v in value.items():
                child_path = k if not path else f"{path}.{k}"
                res, ok, err = self._resolve_value(child_path, v)
                if ok:
                    resolved[k] = res
            return resolved, True, None
        elif isinstance(value, list):
            resolved = []
            for i, item in enumerate(value):
                child_path = f"[{i}]"
                res, ok, err = self._resolve_value(child_path, item)
                if ok:
                    resolved.append(res)
            return resolved, True, None
        else:
            return value, True, None

    def _resolve_string(self, input_str: str) -> Tuple[str, bool, Optional[Exception]]:
        """Resolve template placeholders in a string."""
        matches = TEMPLATE_PATTERN.findall(input_str)
        if not matches:
            return input_str, True, None

        if len(matches) == 1 and input_str.startswith("{{") and input_str.endswith("}}"):
            token = matches[0].strip()
            value, ok, err = self._lookup_template_value(token)
            if err or not ok:
                return "", ok, err
            return str(value), True, None

        result = input_str
        for match in TEMPLATE_PATTERN.finditer(input_str):
            token = match.group(1).strip()
            value, ok, err = self._lookup_template_value(token)
            if err:
                return "", False, err
            if not ok:
                return "", False, None
            result = result.replace(match.group(0), str(value))

        return result, True, None

    def _lookup_template_value(self, token: str) -> Tuple[Any, bool, Optional[Exception]]:
        """Look up a template value by token name."""
        ctx = self.send_ctx

        if token == "status":
            return ctx.status, True, None
        elif token == "title":
            return self.status_info.title, True, None
        elif token == "message":
            return ctx.message, True, None
        elif token == "session_id":
            return ctx.session_id, True, None
        elif token == "session_name":
            if ctx.session_name:
                return ctx.session_name, True, None
            return generate_session_label(ctx.session_id), True, None
        elif token == "source":
            return "claude-notifications", True, None
        elif token == "cwd":
            return ctx.cwd, True, None
        elif token == "folder":
            if ctx.folder:
                return ctx.folder, True, None
            if not ctx.cwd:
                return "", False, None
            return str(Path(ctx.cwd).name), True, None
        elif token == "raw_body":
            return ctx.raw_body, bool(ctx.raw_body), None
        elif token == "action_summary":
            return ctx.action_summary, bool(ctx.action_summary), None
        elif token == "time.rfc3339":
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.now)), True, None
        elif token == "time.unix":
            return int(self.now), True, None
        elif token == "time.unix_ms":
            return int(self.now * 1000), True, None

        if token.startswith("env."):
            name = token[4:]
            value = os.environ.get(name)
            if value is not None:
                return value, True, None
            return None, False, None

        if token.startswith("git."):
            return self._lookup_git_template_value(token)

        return None, False, ValueError(f"unknown webhook template '{token}'")

    def _lookup_git_template_value(self, token: str) -> Tuple[Any, bool, Optional[Exception]]:
        """Look up git-related template values."""
        meta = self._git_metadata()

        git_token_map = {
            "git.branch": ("branch", meta.branch),
            "git.user.name": ("user_name", meta.user_name),
            "git.user.email": ("user_email", meta.user_email),
            "git.commit.hash": ("commit_hash", meta.commit_hash),
            "git.commit.short_hash": ("commit_short_hash", meta.commit_short_hash),
            "git.commit.author.name": ("commit_author_name", meta.commit_author_name),
            "git.commit.author.email": ("commit_author_email", meta.commit_author_email),
        }

        if token in git_token_map:
            attr, _ = git_token_map[token]
            value = getattr(meta, attr, "")
            return value, bool(value), None

        return None, False, ValueError(f"unknown webhook template '{token}'")

    def _git_metadata(self) -> "GitMetadata":
        """Get git metadata, loading if necessary."""
        if not self._git_loaded:
            self._git_meta = _get_git_metadata(self.send_ctx.cwd)
            self._git_loaded = True
        return self._git_meta


class GitMetadata:
    """Git metadata container."""

    def __init__(self):
        self.branch = ""
        self.user_name = ""
        self.user_email = ""
        self.commit_hash = ""
        self.commit_short_hash = ""
        self.commit_author_name = ""
        self.commit_author_email = ""


def _get_git_metadata(cwd: str) -> GitMetadata:
    """Get git metadata for the given directory."""
    meta = GitMetadata()
    if not cwd:
        return meta

    import subprocess

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            meta.branch = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        result = subprocess.run(
            ["git", "config", "user.name"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            meta.user_name = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        result = subprocess.run(
            ["git", "config", "user.email"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            meta.user_email = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            meta.commit_hash = result.stdout.strip()
            meta.commit_short_hash = meta.commit_hash[:7]
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%ae"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            meta.commit_author_email = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%an"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            meta.commit_author_name = result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass

    return meta


def merge_payload_maps(base: Dict, overrides: Dict) -> None:
    """Merge override map into base map recursively."""
    for key, value in overrides.items():
        if key in base:
            existing = base[key]
            if isinstance(existing, dict) and isinstance(value, dict):
                merge_payload_maps(existing, value)
                continue
        base[key] = value


def stringify_template_value(value: Any) -> str:
    """Convert a template value to string."""
    if isinstance(value, str):
        return value
    return str(value)
