"""Token bucket rate limiting."""

import time
from typing import Optional


class RateLimitExceededError(Exception):
    """Raised when rate limit is exceeded."""
    pass


class RateLimiter:
    """Implement token bucket rate limiting."""

    def __init__(self, requests_per_minute: int = 10):
        self.rate = requests_per_minute / 60.0
        self.capacity = requests_per_minute
        self.tokens = float(self.capacity)
        self.last_refill = time.time()
        self._lock = None

    def allow(self) -> bool:
        """Check if a request is allowed under the rate limit.

        Returns True if allowed, False if rate limit exceeded.
        """
        import threading
        if self._lock is None:
            self._lock = threading.Lock()

        with self._lock:
            now = time.time()
            elapsed = now - self.last_refill
            self.tokens += elapsed * self.rate

            if self.tokens > float(self.capacity):
                self.tokens = float(self.capacity)

            self.last_refill = now

            if self.tokens >= 1.0:
                self.tokens -= 1.0
                return True

            return False

    async def wait(self) -> None:
        """Block until a request is allowed."""
        import asyncio

        while True:
            if self.allow():
                return

            wait_time = self._time_until_next_token()
            await asyncio.sleep(wait_time)

    def _time_until_next_token(self) -> float:
        """Calculate how long to wait for next token."""
        import threading
        if self._lock is None:
            self._lock = threading.Lock()

        with self._lock:
            if self.tokens >= 1.0:
                return 0

            tokens_needed = 1.0 - self.tokens
            seconds_to_wait = tokens_needed / self.rate
            return seconds_to_wait

    def get_stats(self) -> tuple:
        """Return current rate limiter stats (tokens, capacity, rate)."""
        import threading
        if self._lock is None:
            self._lock = threading.Lock()

        with self._lock:
            return (self.tokens, self.capacity, self.rate)
