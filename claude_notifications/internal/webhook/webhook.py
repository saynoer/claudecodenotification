"""Async webhook sender with retry, circuit breaker, and rate limiting."""

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..logging import debug, error, info, warn
from ..platform import expand_env
from .circuitbreaker import CircuitBreaker, CircuitBreakerState, CircuitOpenError
from .formatters import (
    DiscordFormatter,
    Formatter,
    LarkFormatter,
    SendContext,
    SlackFormatter,
    StatusInfo,
    TelegramFormatter,
)
from .metrics import Metrics
from .ratelimiter import RateLimiter, RateLimitExceededError
from .retry import HTTPError, RetryConfig, Retryer
from .runtime import RuntimeContext, merge_payload_maps


@dataclass
class WebhookSettings:
    """Webhook settings from config."""
    enabled: bool = False
    preset: str = "custom"
    url: str = ""
    chat_id: str = ""
    format: str = "json"
    headers: Dict[str, str] = field(default_factory=dict)
    payload_fields: Dict[str, Any] = field(default_factory=dict)
    retry: "RetrySettings" = field(default_factory=lambda: RetrySettings())
    circuit_breaker: "CircuitBreakerSettings" = field(default_factory=lambda: CircuitBreakerSettings())
    rate_limit: "RateLimitSettings" = field(default_factory=lambda: RateLimitSettings())


@dataclass
class RetrySettings:
    """Retry settings."""
    enabled: bool = True
    max_attempts: int = 3
    initial_backoff: float = 1.0
    max_backoff: float = 10.0


@dataclass
class CircuitBreakerSettings:
    """Circuit breaker settings."""
    enabled: bool = True
    failure_threshold: int = 5
    timeout: float = 30.0
    success_threshold: int = 2


@dataclass
class RateLimitSettings:
    """Rate limiting settings."""
    enabled: bool = True
    requests_per_minute: int = 10


class Sender:
    """Send webhook notifications with professional patterns."""

    def __init__(self, cfg: "Config"):
        self.cfg = cfg

        retry_config = _parse_retry_config(cfg.notifications.webhook.retry)
        self._retryer = Retryer(retry_config)

        cb_cfg = cfg.notifications.webhook.circuit_breaker
        if cb_cfg.enabled:
            self._circuit_breaker = CircuitBreaker(
                failure_threshold=cb_cfg.failure_threshold,
                success_threshold=cb_cfg.success_threshold,
                timeout=cb_cfg.timeout,
            )
        else:
            self._circuit_breaker = None

        if cfg.notifications.webhook.rate_limit.enabled:
            self._rate_limiter = RateLimiter(
                requests_per_minute=cfg.notifications.webhook.rate_limit.requests_per_minute,
            )
        else:
            self._rate_limiter = None

        self._metrics = Metrics()
        self._formatters = self._create_formatters()

        self._pending_tasks: List[asyncio.Task] = []
        self._shutdown = False

    def _create_formatters(self) -> Dict[str, Formatter]:
        """Create webhook formatters."""
        return {
            "slack": SlackFormatter(),
            "discord": DiscordFormatter(),
            "telegram": TelegramFormatter(chat_id=self.cfg.notifications.webhook.chat_id),
            "lark": LarkFormatter(),
        }

    def send(self, status: str, message: str, session_id: str) -> None:
        """Send a webhook notification synchronously."""
        return self.send_with_context(SendContext(
            status=status,
            message=message,
            session_id=session_id,
        ))

    def send_with_context(self, send_ctx: SendContext) -> None:
        """Send a webhook notification with optional runtime context."""
        if not self.cfg.is_webhook_enabled():
            debug("Webhooks disabled, skipping")
            return

        if self._rate_limiter and not self._rate_limiter.allow():
            self._metrics.record_rate_limited()
            warn("Rate limit exceeded, dropping webhook")
            raise RateLimitExceededError("rate limit exceeded")

        if self._circuit_breaker and self._circuit_breaker.get_state() == CircuitBreakerState.OPEN:
            self._metrics.record_circuit_open()
            warn("Circuit breaker is open, skipping webhook")
            raise CircuitOpenError("circuit breaker is open")

        request_id = str(uuid.uuid4())
        self._metrics.record_request()
        start = time.time()

        try:
            self._send_with_retry_and_circuit_breaker(request_id, send_ctx)
            latency = time.time() - start
            self._metrics.record_success(send_ctx.status, latency)
            info(f"[{request_id}] Webhook sent successfully (latency: {latency:.3f}s)")
        except Exception as e:
            latency = time.time() - start
            self._metrics.record_failure()
            error(f"[{request_id}] Webhook failed after retries: {e} (latency: {latency:.3f}s)")
            raise e

        if self._circuit_breaker:
            self._metrics.update_circuit_breaker_state(self._circuit_breaker.get_state())

    def _send_with_retry_and_circuit_breaker(self, request_id: str, send_ctx: SendContext) -> None:
        """Execute the webhook with retry and circuit breaker."""
        webhook_cfg = self.cfg.notifications.webhook
        status_info = self.cfg.get_status_info(send_ctx.status)
        runtime_ctx = RuntimeContext(send_ctx, status_info)

        payload, content_type, err = self._build_payload(runtime_ctx)
        if err:
            raise RuntimeError(f"failed to build payload: {err}")

        headers = runtime_ctx.resolve_headers(webhook_cfg.headers)

        url = expand_env(webhook_cfg.url)
        if not url:
            raise RuntimeError("webhook URL is empty")

        async def send_fn() -> None:
            await self._send_http_request(request_id, url, payload, content_type, headers)

        if self._circuit_breaker:
            asyncio.run(self._circuit_breaker.execute(send_fn))
        else:
            asyncio.run(send_fn())

    def _build_payload(self, runtime_ctx: RuntimeContext) -> tuple:
        """Build the webhook payload based on preset."""
        webhook_cfg = self.cfg.notifications.webhook
        send_ctx = runtime_ctx.send_ctx
        status_info = runtime_ctx.status_info

        if webhook_cfg.preset in self._formatters:
            formatter = self._formatters[webhook_cfg.preset]
            payload = formatter.format(send_ctx, status_info)
            payload = self._apply_payload_fields(payload, runtime_ctx)
            data = json.dumps(payload).encode('utf-8')
            return data, "application/json", None

        return self._build_custom_payload(runtime_ctx, webhook_cfg.format)

    def _build_custom_payload(self, runtime_ctx: RuntimeContext, format: str) -> tuple:
        """Build a custom webhook payload."""
        send_ctx = runtime_ctx.send_ctx

        if format == "text":
            text = f"[{send_ctx.status}] {send_ctx.message}"
            return text.encode('utf-8'), "text/plain", None

        payload = {
            "status": send_ctx.status,
            "message": send_ctx.message,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(runtime_ctx.now)),
            "session_id": send_ctx.session_id,
            "source": "claude-notifications",
            "title": runtime_ctx.status_info.title,
        }

        payload = self._apply_payload_fields(payload, runtime_ctx)
        data = json.dumps(payload).encode('utf-8')
        return data, "application/json", None

    def _apply_payload_fields(self, base: Any, runtime_ctx: RuntimeContext) -> Any:
        """Apply custom payload fields to the payload."""
        extra_fields = runtime_ctx.resolve_payload_fields(
            self.cfg.notifications.webhook.payload_fields
        )
        if not extra_fields:
            return base

        if not isinstance(base, dict):
            raise RuntimeError("payloadFields are only supported for JSON webhook payloads")

        merge_payload_maps(base, extra_fields)
        return base

    async def _send_http_request(
        self,
        request_id: str,
        url: str,
        payload: bytes,
        content_type: str,
        headers: Dict[str, str],
    ) -> None:
        """Send the actual HTTP request."""
        import aiohttp

        req_headers = {
            "Content-Type": content_type,
            "User-Agent": "claude-notifications/1.0",
            "X-Request-ID": request_id,
        }
        for key, value in headers.items():
            req_headers[key] = value

        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, data=payload, headers=req_headers) as resp:
                body = await resp.text()
                if resp.status < 200 or resp.status >= 300:
                    raise HTTPError(resp.status, resp.reason, body)

    def send_async(self, status: str, message: str, session_id: str) -> None:
        """Send a webhook asynchronously with graceful shutdown support."""
        self.send_async_with_context(SendContext(
            status=status,
            message=message,
            session_id=session_id,
        ))

    def send_async_with_context(self, send_ctx: SendContext) -> None:
        """Send a webhook asynchronously with optional runtime context."""
        task = asyncio.create_task(self._async_worker(send_ctx))
        self._pending_tasks.append(task)

    async def _async_worker(self, send_ctx: SendContext) -> None:
        """Async worker for webhook sending."""
        try:
            self.send_with_context(send_ctx)
        except Exception as e:
            error(f"Async webhook send failed: {e}")

    async def shutdown(self, timeout: float = 10.0) -> None:
        """Gracefully shut down the webhook sender.

        Wait for in-flight requests to complete (with timeout).
        Only cancel if timeout is reached.
        """
        info("Shutting down webhook sender...")
        self._shutdown = True

        if self._pending_tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self._pending_tasks, return_exceptions=True),
                    timeout=timeout
                )
            except asyncio.TimeoutError:
                warn(f"Webhook shutdown timeout after {timeout}s, some requests may be incomplete")

        info("All webhook requests completed")

    def get_metrics(self) -> Metrics:
        """Return current metrics."""
        return self._metrics


def _parse_retry_config(cfg: RetrySettings) -> "RetryConfig":
    """Parse retry configuration."""
    return RetryConfig(
        enabled=cfg.enabled,
        max_attempts=cfg.max_attempts,
        initial_backoff=cfg.initial_backoff,
        max_backoff=cfg.max_backoff,
    )
