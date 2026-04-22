"""D-Bus notification daemon server for Linux.

This daemon maintains a persistent D-Bus connection for click-to-focus notifications.
Listens on Unix socket for IPC requests and handles notification action callbacks.
"""

import json
import logging
import os
import signal
import socket
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


PROTOCOL_VERSION = "1.0"
MESSAGE_TYPE_NOTIFY = "notify"
MESSAGE_TYPE_PING = "ping"
MESSAGE_TYPE_STOP = "stop"


@dataclass
class ServerConfig:
    """Server configuration options."""
    idle_timeout_seconds: int = 300  # 5 minutes


@dataclass
class FocusInfo:
    """Holds focus context for a notification."""
    target: str = ""
    folder: str = ""
    window_id: str = ""
    window_title: str = ""


@dataclass
class Server:
    """Notification daemon server."""
    socket_path: str
    pid_file_path: str
    idle_timeout: float
    _socket: Optional[socket.socket] = field(default=None, repr=False)
    _running: bool = field(default=False, repr=False)
    _focus_ctx: dict = field(default_factory=dict, repr=False)
    _focus_ctx_mu: threading.RLock = field(default_factory=threading.RLock, repr=False)
    _activity_time: float = field(default=time.time)
    _activity_mu: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _shutdown_event: threading.Event = field(default_factory=threading.Event, repr=False)
    _wg: list = field(default_factory=list, repr=False)

    def shutdown(self) -> None:
        """Gracefully shutdown the server."""
        self._running = False
        self._shutdown_event.set()

        # Close listener
        if self._socket:
            try:
                self._socket.close()
            except Exception:
                pass

        # Wait for threads
        for t in self._wg:
            t.join(timeout=5)

        # Clean up socket and PID files
        try:
            os.remove(self.socket_path)
        except Exception:
            pass
        try:
            os.remove(self.pid_file_path)
        except Exception:
            pass

        logging.info("Daemon stopped")

    def _update_activity(self) -> None:
        """Update last activity timestamp."""
        with self._activity_mu:
            self._activity_time = time.time()


def get_socket_path() -> str:
    """Get Unix socket path for daemon."""
    if runtime_dir := os.getenv("XDG_RUNTIME_DIR"):
        return str(Path(runtime_dir) / "claude-notifications.sock")
    return f"/tmp/claude-notifications-{os.getuid()}.sock"


def get_pid_file_path() -> str:
    """Get PID file path."""
    if runtime_dir := os.getenv("XDG_RUNTIME_DIR"):
        return str(Path(runtime_dir) / "claude-notifications.pid")
    return f"/tmp/claude-notifications-{os.getuid()}.pid"


def create_server(cfg: ServerConfig = None) -> Server:
    """Create a new daemon server."""
    if cfg is None:
        cfg = ServerConfig()

    socket_path = get_socket_path()
    pid_path = get_pid_file_path()

    return Server(
        socket_path=socket_path,
        pid_file_path=pid_path,
        idle_timeout=cfg.idle_timeout_seconds
    )


def run_server(server: Server) -> None:
    """Run the daemon server."""
    # Remove existing socket
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        os.remove(server.socket_path)
    except FileNotFoundError:
        pass

    sock.bind(server.socket_path)
    sock.listen(5)
    os.chmod(server.socket_path, 0o600)

    server._socket = sock

    # Write PID file
    with open(server.pid_file_path, "w") as f:
        f.write(str(os.getpid()))

    logging.info(f"Daemon started, listening on {server.socket_path}")

    # Handle signals
    signal.signal(signal.SIGINT, lambda s, f: server.shutdown())
    signal.signal(signal.SIGTERM, lambda s, f: server.shutdown())

    server._running = True

    # Start idle timeout checker if enabled
    if server.idle_timeout > 0:
        t = threading.Thread(target=_idle_checker, args=(server,), daemon=True)
        t.start()
        server._wg.append(t)

    # Accept connections
    while server._running:
        try:
            sock.settimeout(1.0)
            try:
                conn, _ = sock.accept()
            except socket.timeout:
                continue

            t = threading.Thread(target=_handle_connection, args=(server, conn), daemon=True)
            t.start()
            server._wg.append(t)
        except Exception as e:
            if server._running:
                logging.error(f"Accept error: {e}")
                continue
            break

    server.shutdown()


def _idle_checker(server: Server) -> None:
    """Monitor for idle timeout."""
    while server._running:
        time.sleep(30)
        with server._activity_mu:
            idle = time.time() - server._activity_time

        if idle >= server.idle_timeout:
            logging.info(f"Idle timeout reached ({server.idle_timeout}s), shutting down")
            server._running = False
            server._shutdown_event.set()
            break


def _handle_connection(server: Server, conn: socket.socket) -> None:
    """Handle a single client connection."""
    server._update_activity()

    conn.settimeout(30)

    try:
        # Read request
        data = b""
        while b"\n" not in data:
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk

        if not data:
            conn.close()
            return

        req = json.loads(data.decode("utf-8"))

        # Handle request
        resp = _handle_request(server, req)

        # Send response
        conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))

    except json.JSONDecodeError:
        _send_error(conn, "invalid request")
    except Exception as e:
        logging.error(f"Connection handling error: {e}")
        _send_error(conn, str(e))
    finally:
        conn.close()


def _handle_request(server: Server, req: dict) -> dict:
    """Handle a request and return response."""
    msg_type = req.get("type", "")
    resp = {"type": msg_type}

    if msg_type == MESSAGE_TYPE_NOTIFY:
        notify_req = req.get("notify")
        if not notify_req:
            resp["error"] = "missing notify payload"
            return resp

        notify_resp, err = _handle_notification(server, notify_req)
        if err:
            resp["error"] = str(err)
        else:
            resp["notify"] = notify_resp

    elif msg_type == MESSAGE_TYPE_PING:
        resp["ping"] = {
            "version": PROTOCOL_VERSION,
            "uptime": int(time.time() - server._activity_time)
        }

    elif msg_type == MESSAGE_TYPE_STOP:
        resp["ping"] = {
            "version": PROTOCOL_VERSION,
            "uptime": int(time.time() - server._activity_time)
        }
        server._running = False
        server._shutdown_event.set()

    else:
        resp["error"] = "unknown message type"

    return resp


def _handle_notification(server: Server, req: dict) -> tuple[dict, Optional[Exception]]:
    """Process a notification request."""
    # Determine focus target
    focus_target = req.get("focus_target", "")
    if not focus_target:
        focus_target = _get_terminal_name()

    timeout = req.get("timeout", 30)
    if timeout <= 0:
        timeout = 30

    # Send notification via D-Bus
    try:
        notification_id = _send_dbus_notification(
            title=req.get("title", ""),
            body=req.get("body", ""),
            timeout=timeout * 1000  # milliseconds
        )

        # Store focus context
        with server._focus_ctx_mu:
            server._focus_ctx[notification_id] = FocusInfo(
                target=focus_target,
                folder=req.get("focus_folder", ""),
                window_id=req.get("focus_window_id", ""),
                window_title=req.get("focus_window_title", "")
            )

        logging.info(f"Notification sent: ID={notification_id}")

        return {"success": True, "notification_id": notification_id}, None

    except Exception as e:
        return {"success": False, "error": str(e)}, e


def _send_dbus_notification(title: str, body: str, timeout: int) -> int:
    """Send notification via D-Bus.

    Uses notify-send as a simple fallback. Full D-Bus implementation
    would use dbus-python with proper notification handling.
    """
    import subprocess

    try:
        result = subprocess.run(
            ["notify-send", title, body, "-t", str(timeout)],
            capture_output=True, timeout=timeout / 1000 + 5
        )

        if result.returncode == 0:
            return int(time.time() * 1000)  # Use timestamp as ID
        else:
            raise RuntimeError(f"notify-send failed")
    except FileNotFoundError:
        raise RuntimeError("notify-send not available")


def _get_terminal_name() -> str:
    """Detect current terminal from environment."""
    if term_prog := os.getenv("TERM_PROGRAM"):
        return term_prog
    if os.getenv("VSCODE_INJECTION") or os.getenv("VSCODE_GIT_IPC_HANDLE"):
        return "Code"
    if os.getenv("GNOME_TERMINAL_SCREEN") or os.getenv("GNOME_TERMINAL_SERVICE"):
        return "gnome-terminal"
    if os.getenv("TERMINATOR_UUID"):
        return "terminator"
    return "Terminal"


def _send_error(conn: socket.socket, msg: str) -> None:
    """Send error response."""
    try:
        resp = {"error": msg}
        conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
    except Exception:
        pass
