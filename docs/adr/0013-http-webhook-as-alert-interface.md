# ADR 0013: The alert interface is a signed HTTP webhook

Status: Accepted (Capstone PA2, 2026-12-22)

## Context

public.safe has to tell another device that a person is in the zone. Which
device is not known: a relay with a lamp, a siren, a site controller, or a
script. The project has one developer and excludes brokers and its own hardware
(spec A.4).

## Decision

- `POST` the event as JSON to one configured URL (`ALERT_WEBHOOK_URL`). The body
  is the same object that `/api/events` and the dashboard socket return.
- Only `zone_entered` (light on) and `zone_cleared` (light off) are sent.
- With `ALERT_WEBHOOK_SECRET` set, `X-PublicSafe-Signature` carries the
  HMAC-SHA256 of the body.
- Only `http` and `https` URLs are accepted. Redirects are not followed. Logs
  contain the host, never the path or secret.
- URLs with `user:password@` are refused at startup. `urllib` treats that part as
  the host name, so it would leak into a DNS query (found by the macOS test run).
- Python's standard library sends the request; no new runtime dependency.

## Alternatives

- **MQTT.** Common for lamps and good at reconnecting, but needs a broker on
  the site, one more process to install and secure.
- **Direct GPIO or USB relay.** Lowest latency, but ties the light to the laptop
  and to one relay model, and needs hardware for every test.
- **Receiver connects to our WebSocket.** The server would not need the light's
  address, but every receiver would need a login and a reconnecting client.

## Consequences

- Any HTTP server can be a receiver, so tests run without hardware
  (`tests/integration/webhook_receiver.py`).
- One receiver only. Several lights need a small relay or a later change.
- The signature proves origin and integrity, not freshness. Receivers should
  ignore repeated event ids.
- Plain `http` on the LAN exposes event metadata (zone name, counts, time), but
  no images.
