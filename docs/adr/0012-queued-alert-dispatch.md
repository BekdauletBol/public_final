# ADR 0012: Alerts leave through a bounded queue and their own thread

Status: Accepted (Capstone PA2, 2026-12-22)

## Context

F-ALERT-1 sends zone events to an external warning light. Zone events are
produced on the inference thread (`Hub.on_zone_event`), and that one thread
serves every camera (ADR 0006). An HTTP call made there waits for a device we
do not control. With a 2 s timeout and 3 attempts, one event for a dead
receiver costs about 6.75 s, during which no camera is processed.

## Decision

- `worker/alerts.py`: `AlertDispatcher.submit()` only appends to an in-memory
  queue. One `alerts` thread sends the queue in order.
- The event is stored in the database first. The webhook is a notification,
  the database stays the record.
- The queue is bounded (`ALERT_QUEUE_SIZE`, default 100). When it is full the
  oldest event is dropped and counted.
- 5xx, 429, timeouts and connection errors are retried up to
  `ALERT_MAX_ATTEMPTS` with backoff. Other 4xx and redirects are not.
- `/api/metrics` reports sent, failed, dropped, retries, queued and the latency
  p50/p95 from the first frame with the person inside.

## Alternatives

- **Call the webhook on the inference thread.** Simplest, no queue. Rejected
  after measurement (below).
- **`asyncio` task on the web server's event loop.** No extra thread, but needs
  an async HTTP client as a new runtime dependency, and ordering and the bound
  still have to be written.
- **Outbox table polled by a sender.** Survives a restart. Rejected for now: a
  warning about a person who was there before the restart is stale, and polling
  adds latency.
- **Message broker.** Excluded by the specification's non-goals (A.4).

## Evidence

`make test-alerts`, 3 simulated phones at 10 fps, 120 s per mode, 2-core Linux
x86, stand-in detector taking 20 ms
([results](../results/poc-alerts-2026-12-22/results.json)):

| Mode | Processed fps per camera | Entries detected | Frame p99 |
|---|---|---|---|
| Queue, healthy receiver | 10.0 | 120 of 120 | 76 ms |
| Queue, hung receiver | 10.0 | 120 of 120 | 74 ms |
| Inline, hung receiver | 0.60-0.65 | 9 of 120 | 6,829 ms |

With a healthy receiver all 120 entries were delivered, latency p50 242 ms and
p95 275 ms. About 200 ms of that is the 3-frame hysteresis at 10 fps.

## Consequences

- A broken light cannot stop detection.
- While the receiver is down alerts are lost, by design, and the light is wrong.
  The controller needs its own watchdog, and `failed`/`dropped` must be visible
  to the operator (backlog item B-07).
- Queued alerts are lost when the server stops.
- After an outage, up to 100 old events are sent first. They carry `t_server`,
  so a receiver can ignore stale ones.
- The timeout applies to each socket operation, not to the whole request.
