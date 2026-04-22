#!/bin/sh
# hook-wrapper.sh - Wrapper for Python claude-notifications
# Detects Python and runs the hook script

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_HOOK="$SCRIPT_DIR/hook.py"

# Find Python
if command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON="python"
else
    echo "Python not found" >&2
    exit 1
fi

# Export plugin root
if [ -z "$CLAUDE_PLUGIN_ROOT" ]; then
    CLAUDE_PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
fi
export CLAUDE_PLUGIN_ROOT

# Run hook
exec "$PYTHON" "$PYTHON_HOOK" "$@"
