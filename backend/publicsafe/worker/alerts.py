"""Webhook alerts for zone events (F-ALERT-1, ADR 0012).

The inference worker is one thread shared by every camera, so it must never
wait for the network. :meth:`AlertDispatcher.submit` only puts the event into a
bounded queue; a separate thread does the HTTP work, with a timeout and a
limited number of attempts.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import logging
import threading
import urllib.error
import urllib.request
from collections import deque
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from publicsafe.core.timing import now_ms

log = logging.getLogger("publicsafe.alerts")

SIGNATURE_HEADER = "X-PublicSafe-Signature"
#: Events a warning light needs: switch on, switch off.
ALERT_EVENT_TYPES = frozenset({"zone_entered", "zone_cleared"})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would send the signed event to a host the operator did not configure."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


@dataclass(frozen=True)
class _Pending:
    body: bytes
    event_id: str
    event_type: str
    onset_ms: float


def sign(secret: str, body: bytes) -> str:
    """HMAC-SHA256 of the exact request body, as ``sha256=<hex>``."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


class AlertDispatcher:
    """Deliver zone events to one webhook, in order, from its own thread."""

    def __init__(
        self,
        url: str,
        *,
        secret: str | None = None,
        timeout_s: float = 2.0,
        max_attempts: int = 3,
        backoff_s: float = 0.25,
        queue_size: int = 100,
    ) -> None:
        self.url = url
        self.host = urlsplit(url).hostname or "?"  # the only part of the URL that is logged
        self.secret = secret
        self.timeout_s = timeout_s
        self.max_attempts = max_attempts
        self.backoff_s = backoff_s
        self.queue_size = queue_size
        self._queue: deque[_Pending] = deque()
        self._cond = threading.Condition()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._latencies: deque[float] = deque(maxlen=1000)
        self._sent = self._failed = self._dropped = self._retries = 0
        # ProxyHandler({}): the receiver is on the LAN, never go through an HTTP proxy.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="alerts", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop after the request in flight; events still queued are not sent."""
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(self.timeout_s + 1.0)

    def submit(self, event: dict[str, Any], onset_ms: float) -> None:
        """Queue one event; called on the inference thread, never blocks on the network."""
        if event["type"] not in ALERT_EVENT_TYPES:
            return
        body = json.dumps(event, separators=(",", ":")).encode("utf-8")
        with self._cond:
            if len(self._queue) >= self.queue_size:
                self._queue.popleft()  # the newest event matters most to a warning light
                self._dropped += 1
            self._queue.append(_Pending(body, str(event["id"]), event["type"], onset_ms))
            self._cond.notify()

    def stats(self) -> dict[str, Any]:
        with self._cond:
            ordered = sorted(self._latencies)
            return {
                "sent": self._sent,
                "failed": self._failed,
                "dropped": self._dropped,
                "retries": self._retries,
                "queued": len(self._queue),
                "latency_p50_ms": _percentile(ordered, 0.50),
                "latency_p95_ms": _percentile(ordered, 0.95),
            }

    # --- alert thread ----------------------------------------------------------

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._queue and not self._stop.is_set():
                    self._cond.wait()
                if self._stop.is_set():
                    return
                item = self._queue.popleft()
            try:
                self._deliver(item)
            except Exception:  # the thread must survive anything a receiver does
                log.exception("alert delivery crashed event=%s", item.event_id)
                with self._cond:
                    self._failed += 1

    def _deliver(self, item: _Pending) -> None:
        for attempt in range(1, self.max_attempts + 1):
            sent_at = now_ms()
            retryable, reason = self._post(item)
            if reason is None:
                with self._cond:
                    self._sent += 1
                    if item.event_type == "zone_entered":
                        self._latencies.append(sent_at - item.onset_ms)
                return
            if not retryable or attempt == self.max_attempts:
                break
            with self._cond:
                self._retries += 1
            if self._stop.wait(self.backoff_s * 2 ** (attempt - 1)):
                break
        with self._cond:
            self._failed += 1
        log.warning("alert not delivered host=%s event=%s: %s", self.host, item.event_id, reason)

    def _post(self, item: _Pending) -> tuple[bool, str | None]:
        """One attempt: ``(retryable, reason)``; ``reason`` is None on success."""
        headers = {"Content-Type": "application/json", "User-Agent": "public.safe"}
        if self.secret:
            headers[SIGNATURE_HEADER] = sign(self.secret, item.body)
        request = urllib.request.Request(self.url, data=item.body, headers=headers, method="POST")
        try:
            with self._opener.open(request, timeout=self.timeout_s):
                return False, None
        except urllib.error.HTTPError as exc:
            exc.close()
            return exc.code >= 500 or exc.code == 429, f"HTTP {exc.code}"
        except (OSError, http.client.HTTPException) as exc:  # refused, timeout, garbage reply
            return True, type(exc).__name__


def _percentile(ordered: list[float], q: float) -> float | None:
    if not ordered:
        return None
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 1)
