"""Webhook metrics tracking."""

import time
import threading
from typing import Dict, Optional

from ..analyzer import Status


class CircuitBreakerState:
    """Enum-like class for circuit breaker states."""
    CLOSED = 0
    OPEN = 1
    HALF_OPEN = 2


class Metrics:
    """Track webhook statistics."""

    def __init__(self):
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.retried_requests = 0
        self.rate_limited_requests = 0
        self.circuit_open_requests = 0
        self.total_latency = 0
        self.request_count = 0
        self.circuit_breaker_state = 0
        self._lock = threading.Lock()
        self._status_counters: Dict[str, int] = {}

    def record_request(self) -> None:
        """Record a webhook request attempt."""
        with self._lock:
            self.total_requests += 1

    def record_success(self, status: Status, latency: float) -> None:
        """Record a successful webhook delivery."""
        with self._lock:
            self.successful_requests += 1
            self.total_latency += int(latency * 1000)
            self.request_count += 1

            status_key = str(status)
            if status_key not in self._status_counters:
                self._status_counters[status_key] = 0
            self._status_counters[status_key] += 1

    def record_failure(self) -> None:
        """Record a failed webhook delivery."""
        with self._lock:
            self.failed_requests += 1

    def record_retry(self) -> None:
        """Record a retry attempt."""
        with self._lock:
            self.retried_requests += 1

    def record_rate_limited(self) -> None:
        """Record a rate-limited request."""
        with self._lock:
            self.rate_limited_requests += 1

    def record_circuit_open(self) -> None:
        """Record a request blocked by circuit breaker."""
        with self._lock:
            self.circuit_open_requests += 1

    def update_circuit_breaker_state(self, state: CircuitBreakerState) -> None:
        """Update the circuit breaker state."""
        self.circuit_breaker_state = int(state)

    def get_stats(self) -> "Stats":
        """Return current statistics."""
        with self._lock:
            status_counts = dict(self._status_counters)

        avg_latency = 0
        if self.request_count > 0:
            avg_latency = self.total_latency // self.request_count

        return Stats(
            total_requests=self.total_requests,
            successful_requests=self.successful_requests,
            failed_requests=self.failed_requests,
            retried_requests=self.retried_requests,
            rate_limited_requests=self.rate_limited_requests,
            circuit_open_requests=self.circuit_open_requests,
            status_counts=status_counts,
            average_latency_ms=avg_latency,
            circuit_breaker_state=CircuitBreakerState(self.circuit_breaker_state),
        )

    def reset(self) -> None:
        """Reset all metrics (useful for testing)."""
        with self._lock:
            self.total_requests = 0
            self.successful_requests = 0
            self.failed_requests = 0
            self.retried_requests = 0
            self.rate_limited_requests = 0
            self.circuit_open_requests = 0
            self.total_latency = 0
            self.request_count = 0
            self.circuit_breaker_state = 0
            self._status_counters = {}


class Stats:
    """Represents a snapshot of metrics."""

    def __init__(
        self,
        total_requests: int,
        successful_requests: int,
        failed_requests: int,
        retried_requests: int,
        rate_limited_requests: int,
        circuit_open_requests: int,
        status_counts: Dict[str, int],
        average_latency_ms: int,
        circuit_breaker_state: CircuitBreakerState,
    ):
        self.total_requests = total_requests
        self.successful_requests = successful_requests
        self.failed_requests = failed_requests
        self.retried_requests = retried_requests
        self.rate_limited_requests = rate_limited_requests
        self.circuit_open_requests = circuit_open_requests
        self.status_counts = status_counts
        self.average_latency_ms = average_latency_ms
        self.circuit_breaker_state = circuit_breaker_state

    def success_rate(self) -> float:
        """Return the success rate as a percentage."""
        if self.total_requests == 0:
            return 0
        return (self.successful_requests / self.total_requests) * 100

    def failure_rate(self) -> float:
        """Return the failure rate as a percentage."""
        if self.total_requests == 0:
            return 0
        return (self.failed_requests / self.total_requests) * 100
