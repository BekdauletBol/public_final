"""F-ALERT-1: the webhook dispatcher against a local receiver (ADR 0012)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import socket
import time
from collections.abc import Callable, Iterator

import pytest
from pydantic import ValidationError

from publicsafe.config import Settings
from publicsafe.core.state_machine import ZoneStateMachine
from publicsafe.core.timing import now_ms
from publicsafe.worker.alerts import SIGNATURE_HEADER, AlertDispatcher
from tests.integration.webhook_receiver import WebhookReceiver, wait_until


def event(n: int, type_: str = "zone_entered") -> dict[str, object]:
    return {"id": f"ev-{n}", "type": type_, "zone_name": "kerb", "count_after": 1}


@pytest.fixture
def dispatcher() -> Iterator[Callable[..., AlertDispatcher]]:
    made: list[AlertDispatcher] = []

    def _make(url: str, **kwargs: object) -> AlertDispatcher:
        kwargs.setdefault("backoff_s", 0.01)
        made.append(AlertDispatcher(url, **kwargs))  # type: ignore[arg-type]
        made[-1].start()
        return made[-1]

    yield _make
    for d in made:
        d.stop()


def test_delivers_entered_and_cleared_in_order_and_skips_other_types(dispatcher) -> None:
    with WebhookReceiver() as rx:
        d = dispatcher(rx.url)
        for n, type_ in enumerate(["zone_entered", "occupancy_changed", "zone_cleared"]):
            d.submit(event(n, type_), now_ms())
        wait_until(lambda: d.stats()["sent"] == 2)
        assert [r["json"]["type"] for r in rx.requests] == ["zone_entered", "zone_cleared"]
        assert rx.requests[0]["json"] == event(0)


def test_signature_is_hmac_of_the_exact_body(dispatcher) -> None:
    with WebhookReceiver() as rx:
        dispatcher(rx.url, secret="s3cret").submit(event(1), now_ms())
        wait_until(lambda: len(rx.requests) == 1)
        expected = hmac.new(b"s3cret", rx.requests[0]["body"], hashlib.sha256).hexdigest()
        headers = {k.lower(): v for k, v in rx.requests[0]["headers"].items()}
        assert headers[SIGNATURE_HEADER.lower()] == f"sha256={expected}"


def test_retries_server_errors_then_succeeds(dispatcher) -> None:
    with WebhookReceiver(statuses=[503, 500]) as rx:
        d = dispatcher(rx.url)
        d.submit(event(1), now_ms())
        wait_until(lambda: d.stats()["sent"] == 1)
        assert len(rx.requests) == 3
        assert d.stats()["retries"] == 2 and d.stats()["failed"] == 0


@pytest.mark.parametrize("status", [400, 404, 302])
def test_client_errors_and_redirects_are_not_retried_or_followed(dispatcher, status) -> None:
    with WebhookReceiver(statuses=[status]) as rx:
        d = dispatcher(rx.url)
        d.submit(event(1), now_ms())
        wait_until(lambda: d.stats()["failed"] == 1)
        assert [r["path"] for r in rx.requests] == ["/light"]


def test_unreachable_receiver_fails_after_max_attempts_without_leaking_the_url(
    dispatcher, caplog
) -> None:
    with socket.socket() as s:  # a port nobody listens on
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    d = dispatcher(f"http://127.0.0.1:{port}/token-abc", max_attempts=2, secret="s3cret")
    with caplog.at_level(logging.WARNING, logger="publicsafe.alerts"):
        d.submit(event(1), now_ms())
        wait_until(lambda: d.stats()["failed"] == 1)
    assert d.stats()["retries"] == 1
    assert "ev-1" in caplog.text
    for secret in ("token-abc", "s3cret"):
        assert secret not in caplog.text


def test_submit_never_waits_for_a_hung_receiver_and_the_queue_is_bounded(dispatcher) -> None:
    with WebhookReceiver(hang_s=1.0) as rx:
        d = dispatcher(rx.url, timeout_s=0.3, max_attempts=1, queue_size=5)
        d.submit(event(0), now_ms())
        wait_until(lambda: len(rx.requests) == 1)  # event 0 is in flight, the queue is empty
        t0 = time.perf_counter()
        for n in range(1, 21):
            d.submit(event(n), now_ms())
        elapsed = time.perf_counter() - t0
        stats = d.stats()
        assert elapsed < 0.1
        assert stats["queued"] == 5 and stats["dropped"] == 15
        rx.hang_s = 0.0
        wait_until(lambda: d.stats()["sent"] == 5)
        delivered = [r["json"]["id"] for r in rx.requests[1:]]
        assert delivered == [f"ev-{n}" for n in range(16, 21)]  # the newest five, in order


def test_latency_is_measured_from_the_first_frame_inside() -> None:
    machine = ZoneStateMachine(enter_frames=3)
    assert machine.step(1, 1000.0) == []
    assert machine.step(0, 1100.0) == []  # a flicker restarts the onset
    machine.step(1, 1200.0)
    machine.step(1, 1300.0)
    (entered,) = machine.step(1, 1400.0)
    assert entered.t_ms == 1400.0 and entered.onset_ms == 1200.0


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://host/x", "light.local/on", "http://"])
def test_config_rejects_urls_that_are_not_http(url: str) -> None:
    with pytest.raises(ValidationError, match="ALERT_WEBHOOK_URL"):
        Settings(_env_file=None, alert_webhook_url=url)  # type: ignore[call-arg]


def test_config_rejects_credentials_in_the_url_without_echoing_them() -> None:
    """urllib would look up ``user:pw@light.local`` in DNS (found by the macOS run)."""
    with pytest.raises(ValidationError, match="must not contain user:password") as exc:
        Settings(_env_file=None, alert_webhook_url="http://user:hunter2@light.local/on")  # type: ignore[call-arg]
    assert "hunter2" not in str(exc.value)


def test_blank_url_means_off() -> None:
    assert Settings(_env_file=None, alert_webhook_url=" ").alert_webhook_url is None  # type: ignore[call-arg]
