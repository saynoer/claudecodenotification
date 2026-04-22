"""Platform detection and utilities."""

from .platform import (
    expand_env,
    file_age,
    file_exists,
    file_mtime,
    is_linux,
    is_macos,
    is_windows,
    normalize_path,
    os_name,
    temp_dir,
    current_timestamp,
    cleanup_old_files,
    atomic_create_file,
)

# Alias for get_git_branch if it exists elsewhere
try:
    from .platform import get_git_branch
except ImportError:
    def get_git_branch(cwd: str) -> str:
        """Get the current git branch (stub implementation)."""
        import subprocess
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass
        return ""
