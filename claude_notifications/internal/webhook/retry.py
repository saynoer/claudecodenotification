"""Retry configuration and logic with exponential backoff."""

import asyncio
import contextlib
import random
import time
from dataclasses import dataclass
from typing import Callable, Awaitable


@dataclass
class RetryConfig:
    """Holds retry configuration."""
    enabled: bool = True
    max_attempts: int = 3
    initial_backoff: float = 1.0  # seconds
    max_backoff: float = 10.0  # seconds
    multiplier: float = 2.0


def default_retry_config() -> RetryConfig:
    """Return sensible defaults for retry."""
    return RetryConfig(
        enabled=True,
        max_attempts=3,
        initial_backoff=1.0,
        max_backoff=10.0,
        multiplier=2.0,
    )


RetryableFunc = Callable[[], Awaitable[None]]


class Retryer:
    """Handle retry logic with exponential backoff."""

    def __init__(self, config: RetryConfig):
        self.config = config
        self._rand = random.Random(time.time())

    async def do(self, fn: RetryableFunc) -> None:
        """Execute the function with retry logic.

        Returns error if all retries are exhausted.
        """
        if not self.config.enabled:
            await fn()
            return

        last_err = None
        for attempt in range(1, self.config.max_attempts + 1):
            err = await fn()

            if err is None:
                return

            last_err = err

            if not self._is_retryable(err):
                raise RuntimeError(f"permanent error (non-retryable): {err}")

            if attempt == self.config.max_attempts:
                break

            backoff = self._calculate_backoff(attempt)

            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.sleep(backoff)

        raise RuntimeError(f"max retry attempts ({self.config.max_attempts}) exhausted: {last_err}")

    def _calculate_backoff(self, attempt: int) -> float:
        """Calculate backoff duration with exponential growth and jitter."""
        backoff = self.config.initial_backoff * (self.config.multiplier ** (attempt - 1))

        if backoff > self.config.max_backoff:
            backoff = self.config.max_backoff

        jitter = self._rand.uniform(0, backoff * 0.25)
        backoff += jitter

        return backoff

    def _is_retryable(self, err: Exception) -> bool:
        """Determine if an error is retryable."""
        if isinstance(err, HTTPError):
            status = err.status_code
            if 400 <= status < 500:
                return status == 429
            if status >= 500:
                return True

        return True


class HTTPError(Exception):
    """Represent an HTTP error response."""

    def __init__(self, status_code: int, status: str, body: str = ""):
        self.status_code = status_code
        self.status = status
        self.body = body

    def __str__(self) -> str:
        if self.body:
            body = self.body[:200] + "..." if len(self.body) > 200 else self.body
            return f"HTTP {self.status_code}: {self.status} - {body}"
        return f"HTTP {self.status_code}: {self.status}"
