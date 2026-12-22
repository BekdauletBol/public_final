"""Thin end-to-end slice: phone frame -> detector -> zone event -> webhook (F-ALERT-1)."""

from __future__ import annotations

import time

from tests.cv.test_pipeline_events import IN_ZONE, H, W, jpeg, paired_with_zone
from tests.integration.fake_phone import FakePhone
from tests.integration.webhook_receiver import WebhookReceiver, wait_until


def stream(tc, token: str, camera_id: str, frames: int) -> float:
    """Send ``frames`` in lockstep with the worker; returns the seconds it took."""
    t0 = time.monotonic()
    with FakePhone(tc, token) as phone:
        phone.auth()
        for n in range(1, frames + 1):
            time.sleep(0.02)  # stay under 2x the 30 fps target (rate guard)
            phone.send_frame(jpeg(), w=W, h=H)
            wait_until(
                lambda n=n: (tc.get("/api/metrics").json()["cameras"][camera_id]["processed"] == n)
            )
    return time.monotonic() - t0


def test_person_entering_and_leaving_reaches_the_receiver(make_tc) -> None:
    with WebhookReceiver() as rx:
        tc = make_tc(detector="fake", alert_webhook_url=rx.url)
        camera_id, token, zone_id = paired_with_zone(tc)
        script = [[]] * 2 + [[IN_ZONE]] * 5 + [[]] * 6
        tc.post("/api/test/detector", json={"script": script})
        stream(tc, token, camera_id, len(script))
        wait_until(lambda: len(rx.requests) == 2)
        entered, cleared = (r["json"] for r in rx.requests)
        assert (entered["type"], cleared["type"]) == ("zone_entered", "zone_cleared")
        assert entered["zone_id"] == zone_id and entered["frame_seq"] == 5
        # the webhook carries exactly what the database and the dashboard have
        stored = {e["id"]: e for e in tc.get("/api/events").json()["items"]}
        assert stored[entered["id"]] == entered
        wait_until(lambda: tc.get("/api/metrics").json()["server"]["alerts"]["sent"] == 2)


def test_hung_receiver_does_not_slow_the_pipeline_or_lose_events(make_tc) -> None:
    with WebhookReceiver(hang_s=5.0) as rx:
        tc = make_tc(detector="fake", alert_webhook_url=rx.url, alert_timeout_s=2.0)
        camera_id, token, _ = paired_with_zone(tc)
        script = [[IN_ZONE]] * 4 + [[]] * 6 + [[IN_ZONE]] * 4
        tc.post("/api/test/detector", json={"script": script})
        elapsed = stream(tc, token, camera_id, len(script))
        assert len(rx.requests) >= 1  # the receiver was reached and is hanging
        assert elapsed < 2.0  # one inline call alone would have cost the full timeout
        assert len(tc.get("/api/events").json()["items"]) == 3


def test_alerts_are_off_by_default(make_tc) -> None:
    tc = make_tc(detector="fake")
    assert tc.app.state.hub.alerts is None
    assert tc.get("/api/metrics").json()["server"]["alerts"] is None
