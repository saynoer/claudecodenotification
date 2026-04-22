"""Circuit breaker implementation."""

import asyncio
import time
from enum import IntEnum
from typing import Optional


class CircuitBreakerState(IntEnum):
    """Circuit breaker states."""
    CLOSED = 0
    OPEN = 1
    HALF_OPEN = 2


class CircuitOpenError(Exception):
    """Raised when circuit breaker is open."""
    pass


class CircuitBreaker:
    """Implement the circuit breaker pattern."""

    def __init__(self, failure_threshold: int = 5, success_threshold: int = 2, timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.success_threshold = success_threshold
        self.timeout = timeout

        self._state = CircuitBreakerState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_state_change = time.time()
        self._lock = asyncio.Lock()

    async def execute(self, fn) -> None:
        """Run the function through the circuit breaker."""
        state = await self._get_state()

        if state == CircuitBreakerState.OPEN:
            raise CircuitOpenError("circuit breaker is open")

        try:
            result = await fn()
            await self._record_success()
            return result
        except Exception as e:
            await self._record_failure()
            raise e

    async def _get_state(self) -> CircuitBreakerState:
        """Return the current state, potentially transitioning from Open to HalfOpen."""
        async with self._lock:
            state = self._state

            if state == CircuitBreakerState.OPEN:
                if time.time() - self._last_state_change >= self.timeout:
                    self._state = CircuitBreakerState.HALF_OPEN
                    self._success_count = 0
                    self._failure_count = 0
                    self._last_state_change = time.time()
                    state = CircuitBreakerState.HALF_OPEN

            return state

    async def _record_success(self) -> None:
        """Record a successful call."""
        async with self._lock:
            if self._state == CircuitBreakerState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.success_threshold:
                    self._state = CircuitBreakerState.CLOSED
                    self._failure_count = 0
                    self._success_count = 0
                    self._last_state_change = time.time()
            elif self._state == CircuitBreakerState.CLOSED:
                self._failure_count = 0

    async def _record_failure(self) -> None:
        """Record a failed call."""
        async with self._lock:
            if self._state == CircuitBreakerState.HALF_OPEN:
                self._state = CircuitBreakerState.OPEN
                self._failure_count = 0
                self._success_count = 0
                self._last_state_change = time.time()
            elif self._state == CircuitBreakerState.CLOSED:
                self._failure_count += 1
                if self._failure_count >= self.failure_threshold:
                    self._state = CircuitBreakerState.OPEN
                    self._failure_count = 0
                    self._last_state_change = time.time()

    def get_state(self) -> CircuitBreakerState:
        """Return the current state (for monitoring/metrics)."""
        return self._state

    def get_stats(self) -> tuple:
        """Return current statistics (state, failures, successes)."""
        return (self._state, self._failure_count, self._success_count)

    def __str__(self) -> str:
        return {
            CircuitBreakerState.CLOSED: "closed",
            CircuitBreakerState.OPEN: "open",
            CircuitBreakerState.HALF_OPEN: "half-open",
        }.get(self._state, "unknown")
