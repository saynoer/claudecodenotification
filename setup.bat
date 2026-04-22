@echo off
REM One-key setup for claude-notifications Python
REM Run this in Claude Code terminal: /setup-py

echo === claude-notifications Python Setup ===
echo.

cd /d "%~dp0"
python setup.py

if errorlevel 1 (
    echo.
    echo Setup failed. Make sure Python 3.10+ is installed.
    pause
)
