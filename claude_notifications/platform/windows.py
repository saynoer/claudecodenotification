"""Windows platform implementation"""
import subprocess
import os
import sys
from typing import Optional

# Use plyer for notifications
try:
    from plyer import notification as plyer_notification
    HAS_PLYER = True
except ImportError:
    HAS_PLYER = False


TERMINAL_PROCESS_NAMES = {
    "vscode": ["Code", "Code.exe"],
    "windows_terminal": ["WindowsTerminal", "WindowsTerminal.exe"],
    "wezterm": ["wezterm", "wezterm-gui"],
    "kitty": ["kitty"],
    "alacritty": ["Alacritty"],
    "cmd": ["cmd"],
    "powershell": ["powershell", "pwsh"],
}


def send_notification(title: str, message: str, sound: bool = True) -> bool:
    """发送 Windows 通知。"""
    if HAS_PLYER:
        try:
            plyer_notification.notify(
                title=title,
                message=message,
                timeout=10,
                app_name="Claude"
            )
            return True
        except Exception:
            pass

    # Fallback: PowerShell with explicit user context
    escaped_title = title.replace("'", "''")
    escaped_message = message.replace("'", "''")

    ps_script = '''
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# Create form in current user session
$form = New-Object System.Windows.Forms.Form
$form.WindowState = "Minimized"
$form.ShowInTaskbar = $false
$form.StartPosition = "Manual"
$form.Location = New-Object System.Drawing.Point(-10000, -10000)
$form.Size = New-Object System.Drawing.Size(1, 1)
$form.TopMost = $false

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Information
$notify.Visible = $true
$notify.BalloonTipTitle = '%s'
$notify.BalloonTipText = '%s'
$notify.BalloonTipIcon = [System.Windows.Forms.ToolTipIcon]::Info

$notify.ShowBalloonTip(45000)
Start-Sleep -Seconds 15

$notify.Dispose()
$form.Close()
$form.Dispose()
''' % (escaped_title, escaped_message)

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            timeout=20,
        )
        return result.returncode == 0
    except Exception:
        return False


def _get_process_names_for_app(app_name: str) -> list[str]:
    """Get process names for a given app name."""
    app_lower = app_name.lower().replace(" ", "_")
    if app_lower in TERMINAL_PROCESS_NAMES:
        return TERMINAL_PROCESS_NAMES[app_lower]
    return [app_name]


def _find_window_handle(process_name: str) -> Optional[int]:
    """Find window handle for a process by name."""
    ps_script = '''
$procs = Get-Process -Name "%s" -ErrorAction SilentlyContinue
if ($procs) {
    foreach ($p in $procs) {
        if ($p.MainWindowHandle -ne 0) {
            Write-Output $p.MainWindowHandle
            break
        }
    }
}
''' % process_name
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return int(result.stdout.strip())
    except (subprocess.TimeoutExpired, ValueError, OSError):
        pass
    return None


def _set_foreground_window(hwnd: int) -> bool:
    """Bring window to foreground using Win32 API."""
    ps_script = '''
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinAPI {
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool IsIconic(IntPtr hWnd);
}
"@
$hwnd = [IntPtr]::%d
if ([WinAPI]::IsIconic($hwnd)) {
    [WinAPI]::ShowWindow($hwnd, 9)
}
[WinAPI]::SetForegroundWindow($hwnd) | Out-Null
''' % hwnd
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def focus_window(window_name: str) -> bool:
    """使用 PowerShell + Win32 API 聚焦窗口。"""
    search_name = window_name.strip()
    process_names = _get_process_names_for_app(search_name)

    for proc_name in process_names:
        hwnd = _find_window_handle(proc_name)
        if hwnd:
            return _set_foreground_window(hwnd)

    ps_script = '''
$procs = Get-Process | Where-Object {$_.MainWindowTitle -ne "" -and ($_.MainWindowTitle -like "*%s*" -or $_.ProcessName -like "*%s*")}
if ($procs) {
    Write-Output $procs[0].MainWindowHandle
}
''' % (search_name, search_name)
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            hwnd = int(result.stdout.strip())
            if hwnd:
                return _set_foreground_window(hwnd)
    except (subprocess.TimeoutExpired, ValueError, OSError):
        pass

    return False


def focus_terminal() -> bool:
    """聚焦默认终端窗口。"""
    priority_apps = ["WindowsTerminal", "Code", "wezterm", "kitty", "Alacritty"]

    for app in priority_apps:
        if focus_window(app):
            return True

    return False
