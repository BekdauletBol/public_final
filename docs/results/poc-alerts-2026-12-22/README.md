# PA2 proof of concept: webhook alerts, 2026-12-22

`ALERT_DURATION=120 make test-alerts` on a 2-core Linux x86 machine: 3 simulated phones
at 10 fps, 1280x720 JPEG, stand-in brightness detector (20 ms), receiver on loopback.
Not measured: a real phone, Wi-Fi, YOLOv8n, a real light.

`results.json` holds the three modes. Read `received_by_light` as "requests that
reached the receiver": in `hung` and `inline` it never answered, so `sent` is 0.

`results-macbook-m1-2026-12-23.json` is the author's run of the same command on an
Apple M1 laptop with macOS 26.2 (commit 99d1521): PASS, 120 of 120 entries delivered,
p50 246 ms, p95 295 ms.
