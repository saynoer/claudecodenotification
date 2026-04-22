"""AX focus stub for non-macOS platforms."""

def focus_app_window(bundle_id: str, cwd: str) -> None:
    """Focus the window (stub on non-macOS)."""
    raise NotImplementedError("AX focus is only available on macOS")


def retry_window_focus(func, delays=None):
    """Retry window focus (stub)."""
    return 0
