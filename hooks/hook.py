#!/usr/bin/env python3
"""Hook wrapper for claude-notifications Python rewrite."""
import sys
import os

DEBUG_FILE = os.path.expanduser("~/claude_notifications_debug.log")

def log(msg):
    try:
        with open(DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{msg}\n")
    except Exception:
        pass

try:
    log(f"=== hook.py called at {sys.argv} ===")
except Exception:
    pass

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PLUGIN_ROOT)
try:
    log(f"PLUGIN_ROOT: {PLUGIN_ROOT}")
except Exception:
    pass

from claude_notifications.main import main

if __name__ == "__main__":
    log("Calling main()...")
    try:
        main()
        log("main() completed successfully")
    except Exception as e:
        log(f"main() Exception: {e}")
        import traceback
        log(traceback.format_exc())
    log("hook.py done")
