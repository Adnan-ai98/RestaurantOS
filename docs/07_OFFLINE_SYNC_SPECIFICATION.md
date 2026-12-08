# Offline sync
Schema version 1. Events: order.created, order.transition, payment.recorded, refund.recorded.
Terminal: order row + outbox row in one SQLite transaction (tested); due() ordered by seq; backoff 2^attempts capped at 300 s; restart-safe (tested).
Server: dedupe by event_id; per-terminal seq cursor rejects stale seq; each event applied in its own transaction; business errors become `rejected` (parked on the terminal as failed; Retry button requeues).
Order ids are client UUIDs so a replay returns the existing order. Server re-prices; mismatch is reported as `conflict` (the order is still created at server price).
Behaviour for listed scenarios: duplicate events/payments -> acknowledged, not re-applied; price change -> conflict report; permission change -> refund events are authorized at sync time;
terminal disconnection -> queue grows, UI shows pending count; DB corruption -> file quarantined as *.corrupt and a fresh DB created (unsynced data must be recovered manually from the copy).
Limitations: concurrent stock conflicts between disconnected terminals are resolved by the server applying events in arrival order and rejecting those that would drive stock negative;
there is no automatic merge UI; a cursor gap (missing seq) is not detected, only stale/duplicate seq.
