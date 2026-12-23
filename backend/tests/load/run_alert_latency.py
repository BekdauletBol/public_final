"""``make test-alerts``: alert latency and isolation with a healthy and a hung receiver (SC6).

Streams ``PHONES`` simulated phones at ``FPS`` to a real server process. Each phone repeats
1.5 s "nobody" and 1.5 s "person in the zone". The detector is a stand-in that takes
20 ms and reports a person when the frame is bright, so the ground truth is exact and the
same on every machine; everything else is the production path.

Modes:
  healthy  queued dispatcher (ADR 0012), receiver answers at once
  hung     queued dispatcher, receiver accepts and never answers in time
  inline   the rejected design: the webhook is called on the inference thread, receiver hung

Asserts for ``healthy``: every zone_entered delivered, p95 <= 1000 ms from the server's receipt
of the first frame with the person inside. For ``hung``: no camera loses more than 10 % of its
processed fps against ``healthy``. ``inline`` is reported only.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

import cv2  # noqa: E402
import httpx  # noqa: E402
import numpy as np  # noqa: E402
import websockets  # noqa: E402

from tests.integration.webhook_receiver import WebhookReceiver  # noqa: E402
from tests.load.run_loadtest import free_port  # noqa: E402

DURATION = float(os.environ.get("ALERT_DURATION", "60"))
PHONES = int(os.environ.get("ALERT_PHONES", "3"))
FPS = float(os.environ.get("ALERT_FPS", "10"))
HALF_CYCLE_S = 1.5
TIMEOUT_S = 2.0
PASSWORD = "alert-test-password"
W, H = 1280, 720
ZONE = [[0.2, 0.6], [0.8, 0.6], [0.8, 0.95], [0.2, 0.95]]


def serve(port: int, inline: bool) -> None:
    """Child process: the real app with a brightness detector, optionally with inline alerts."""
    import uvicorn

    from publicsafe import main as app_main
    from publicsafe.core.models import Detection
    from publicsafe.worker import alerts

    class BrightnessDetector:
        name = "brightness"

        def detect(self, image: np.ndarray, conf: float | None = None) -> list[Detection]:
            time.sleep(0.020)
            if image[::16, ::16].mean() < 128:
                return []
            return [Detection((560.0, 250.0, 720.0, 620.0), 0.9)]

    app_main.make_detector = lambda settings: BrightnessDetector()  # type: ignore[assignment]
    if inline:

        def submit_inline(self: Any, event: dict[str, Any], onset_ms: float) -> None:
            if event["type"] in alerts.ALERT_EVENT_TYPES:
                body = json.dumps(event).encode()
                self._deliver(alerts._Pending(body, event["id"], event["type"], onset_ms))

        alerts.AlertDispatcher.submit = submit_inline  # type: ignore[method-assign]
    uvicorn.run(
        app_main.create_app(), host="127.0.0.1", port=port, log_level="warning", log_config=None
    )


def start(port: int, work: Path, url: str, inline: bool) -> subprocess.Popen[bytes]:
    from argon2 import PasswordHasher

    env = {
        **os.environ,
        "ADMIN_PASSWORD_HASH": PasswordHasher(time_cost=1, memory_cost=8192).hash(PASSWORD),
        "DATABASE_URL": f"sqlite+pysqlite:///{work / f'alerts-{port}.db'}",
        "FRONTEND_DIST": str(work / "no-dist"),
        "TEST_MODE": "1",
        "LOG_LEVEL": "ERROR",
        "ALERT_WEBHOOK_URL": url,
        "ALERT_TIMEOUT_S": str(TIMEOUT_S),
    }
    args = [sys.executable, __file__, "--serve", str(port), "inline" if inline else "queued"]
    proc = subprocess.Popen(args, env=env, cwd=ROOT / "backend")
    for _ in range(150):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1):
                return proc
        except OSError:
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("server did not start")


def frame(level: int) -> bytes:
    noise = np.random.default_rng(level).integers(-20, 20, (H, W, 3))
    image = np.clip(level + noise, 0, 255).astype(np.uint8)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 65])[1].tobytes()


async def drain(ws: websockets.ClientConnection) -> None:
    """Read the server's acks; an unread socket would stop answering keepalive pings."""
    with contextlib.suppress(websockets.ConnectionClosed):
        async for _ in ws:
            pass


async def phone(port: int, token: str, index: int, frames: tuple[bytes, bytes]) -> None:
    async with websockets.connect(f"ws://127.0.0.1:{port}/ws/camera", max_size=None) as ws:
        client = {"ua": "alert-test/1", "w": W, "h": H, "remember": False}
        await ws.send(json.dumps({"type": "auth", "token": token, "client": client}))
        await ws.recv()
        reader = asyncio.create_task(drain(ws))
        await asyncio.sleep(index * 0.5)  # spread the entries over the cycle
        start_t = time.monotonic()
        for seq in range(1, int(DURATION * FPS) + 1):
            await asyncio.sleep(max(0.0, start_t + seq / FPS - time.monotonic()))
            inside = int((seq / FPS) / HALF_CYCLE_S) % 2
            meta = {"type": "frame_meta", "seq": seq, "t_phone_ms": time.time() * 1000}
            await ws.send(json.dumps({**meta, "w": W, "h": H}))
            await ws.send(frames[inside])
    await reader


async def drive(port: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}",
        headers={"X-Requested-With": "publicsafe"},
        trust_env=False,
        timeout=30,
    ) as api:
        r = await api.post("/api/auth/login", json={"username": "admin", "password": PASSWORD})
        r.raise_for_status()
        api.headers["Cookie"] = r.headers["set-cookie"].split(";")[0]  # Secure cookie over http
        session = (await api.post("/api/sessions", json={"name": "alerts"})).json()["id"]
        tokens = []
        for i in range(PHONES):
            body = {"session_id": session, "name": f"phone-{i + 1}"}
            cam = (await api.post("/api/test/cameras", json=body)).json()
            zone = {"name": "bay", "points": ZONE, "frame_w": W, "frame_h": H}
            r = await api.post(f"/api/cameras/{cam['camera_id']}/zones", json=zone)
            r.raise_for_status()
            tokens.append(cam["device_token"])
        frames = (frame(60), frame(190))
        await asyncio.gather(*(phone(port, t, i, frames) for i, t in enumerate(tokens)))
        await asyncio.sleep(1.0)
        metrics = (await api.get("/api/metrics")).json()
        events: list[dict[str, Any]] = []
        cursor = None
        while True:
            params = {"limit": 200, **({"cursor": cursor} if cursor else {})}
            page = (await api.get("/api/events", params=params)).json()
            events += page["items"]
            cursor = page.get("next_cursor")
            if not cursor:
                return metrics, events


def measure(mode: str, work: Path) -> dict[str, Any]:
    port = free_port()
    with WebhookReceiver(hang_s=0.0 if mode == "healthy" else TIMEOUT_S * 5) as rx:
        proc = start(port, work, rx.url, inline=mode == "inline")
        try:
            metrics, events = asyncio.run(drive(port))
        finally:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
        got = {r["json"]["id"] for r in rx.requests if r["json"]["type"] == "zone_entered"}
    entered = [e for e in events if e["type"] == "zone_entered"]
    cams = list(metrics["cameras"].values())
    return {
        "mode": mode,
        "expected_entries": PHONES * int(DURATION / (2 * HALF_CYCLE_S)),
        "zone_entered": len(entered),
        "received_by_light": len(got & {e["id"] for e in entered}),
        "processed_fps": [round(c["processed"] / DURATION, 2) for c in cams],
        "alerts": metrics["server"]["alerts"],
        "frame_total_p99_ms": max(c["spans"]["total"]["p99"] for c in cams),
    }


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for mode in ("healthy", "hung", "inline"):
            results.append(measure(mode, Path(tmp)))
            print(json.dumps(results[-1]))
    healthy, hung, _ = results
    failures = []
    if healthy["received_by_light"] != healthy["zone_entered"] or not healthy["zone_entered"]:
        failures.append("healthy: not every zone_entered was delivered")
    if (healthy["alerts"]["latency_p95_ms"] or 1e9) > 1000:
        failures.append("healthy: p95 alert latency above 1000 ms")
    if min(hung["processed_fps"]) < 0.9 * min(healthy["processed_fps"]):
        failures.append("hung receiver slowed the pipeline by more than 10 %")
    print("FAILED: " + "; ".join(failures) if failures else "PASS")
    if out := os.environ.get("ALERT_OUT"):
        Path(out).write_text(json.dumps(results, indent=2) + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(int(sys.argv[2]), sys.argv[3] == "inline")
    else:
        raise SystemExit(main())
