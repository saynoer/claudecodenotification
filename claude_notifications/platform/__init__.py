"""Platform-specific implementations"""
import sys
import os

if sys.platform == "win32" or os.name == "nt":
    from .windows import send_notification, focus_window
else:
    from .linux import send_notification, focus_window
