"""Deduplication system for notifications.

Two-phase locking:
1. CheckEarlyDuplicate - fast check if lock exists and is fresh (<2s)
2. AcquireLock - atomic lock acquisition with stale lock cleanup
"""
import os
import time
import tempfile
import sys

DEBUG_FILE = os.path.expanduser("~/claude_notifications_debug.log")

def log(msg):
    try:
        with open(DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(f"  [dedup] {msg}\n")
    except Exception:
        pass

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


class DedupManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.lock_dir = tempfile.gettempdir()

    def _get_lock_path(self, session_id: str, hook_event: str = "") -> str:
        """Get lock file path for session + hook event."""
        if hook_event:
            return os.path.join(self.lock_dir, f"claude-notification-{session_id}-{hook_event}.lock")
        return os.path.join(self.lock_dir, f"claude-notification-{session_id}.lock")

    def check_early_duplicate(self, session_id: str, hook_event: str = "") -> bool:
        """Phase 1: Fast check for duplicates."""
        lock_path = self._get_lock_path(session_id, hook_event)

        if not os.path.exists(lock_path):
            return False

        # Check lock age
        try:
            mtime = os.path.getmtime(lock_path)
            age = time.time() - mtime
            if age < 2:  # Lock is fresh (<2s), treat as duplicate
                return True
        except OSError:
            # mtime unavailable, treat as duplicate
            return True

        return False

    def acquire_lock(self, session_id: str, hook_event: str = "") -> bool:
        """Phase 2: Atomic lock acquisition."""
        lock_path = self._get_lock_path(session_id, hook_event)
        log(f"      [dedup] acquire_lock: path={lock_path}")

        # Try atomic creation
        try:
            if sys.platform == "win32":
                lock_file = open(lock_path, 'x')
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                lock_file.write(str(time.time()))
                lock_file.flush()
                lock_file.close()
            else:
                lock_file = open(lock_path, 'x')
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                lock_file.write(str(time.time()))
                lock_file.flush()
                lock_file.close()
            log(f"      [dedup] lock created successfully")
            return True
        except FileExistsError:
            log(f"      [dedup] lock exists, checking age...")
            pass
        except Exception as e:
            log(f"      [dedup] create failed: {e}")
            return False

        # Lock exists - check age
        try:
            mtime = os.path.getmtime(lock_path)
            age = time.time() - mtime
            log(f"      [dedup] lock age: {age}s")
            if age < 2:
                log(f"      [dedup] lock is fresh (<2s), returning False")
                return False  # Lock is fresh, we're a duplicate

            # Lock is stale - try to remove and recreate
            log(f"      [dedup] lock is stale, removing...")
            try:
                os.remove(lock_path)
                log(f"      [dedup] lock removed")
            except OSError as e:
                log(f"      [dedup] remove failed: {e}")

            # Retry
            try:
                if sys.platform == "win32":
                    lock_file = open(lock_path, 'x')
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    lock_file.write(str(time.time()))
                    lock_file.flush()
                    lock_file.close()
                else:
                    lock_file = open(lock_path, 'x')
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    lock_file.write(str(time.time()))
                    lock_file.flush()
                    lock_file.close()
                log(f"      [dedup] lock recreated after stale removal")
                return True
            except FileExistsError:
                # Another process created it between our remove and recreate
                log(f"      [dedup] race condition, returning False")
                return False
            except Exception as e:
                log(f"      [dedup] retry failed: {e}")
                return False
        except OSError as e:
            log(f"      [dedup] mtime check failed: {e}")
            return False

    def release(self, session_id: str, hook_event: str = ""):
        """Release a lock."""
        lock_path = self._get_lock_path(session_id, hook_event)
        try:
            os.remove(lock_path)
        except OSError:
            pass

    def cleanup(self, max_age: float = 60.0):
        """Clean up old lock files."""
        try:
            prefix = "claude-notification-"
            for fname in os.listdir(self.lock_dir):
                if not fname.startswith(prefix):
                    continue
                fpath = os.path.join(self.lock_dir, fname)
                try:
                    age = time.time() - os.path.getmtime(fpath)
                    if age >= max_age:
                        os.remove(fpath)
                except Exception:
                    pass
        except Exception:
            pass


# Global singleton
_dedup_manager = DedupManager()


def check_early_duplicate(session_id: str, hook_event: str = "") -> bool:
    return _dedup_manager.check_early_duplicate(session_id, hook_event)


def acquire_lock(session_id: str, hook_event: str = "") -> bool:
    return _dedup_manager.acquire_lock(session_id, hook_event)


def release_lock(session_id: str, hook_event: str = "") -> None:
    _dedup_manager.release(session_id, hook_event)