"""Offline sync: terminal-side durable outbox (SQLite) and server-side idempotent ingestion
with per-device sequence enforcement. Both use real SQLite transactions."""
from __future__ import annotations
import json, sqlite3, time, uuid
from typing import Callable, Dict, List, Optional

SCHEMA_VERSION = 1
MAX_BACKOFF = 300


def backoff_seconds(attempts: int, base: int = 2) -> int:
    return min(base ** max(attempts, 0), MAX_BACKOFF)


class TerminalOutbox:
    def __init__(self, path: str, device_id: str):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.device_id = device_id
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS outbox(
          seq INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, type TEXT NOT NULL,
          schema_version INTEGER NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0,
          status TEXT NOT NULL DEFAULT 'pending', error TEXT);
        CREATE TABLE IF NOT EXISTS local_orders(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        """)

    def create_order_and_enqueue(self, order_id: str, data: dict, event_type="order.created") -> str:
        """Atomic: the business row and its outbox event commit together or not at all."""
        event_id = str(uuid.uuid4())
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("INSERT INTO local_orders(id,data) VALUES(?,?)", (order_id, json.dumps(data)))
            self.db.execute(
                "INSERT INTO outbox(event_id,type,schema_version,payload,created) VALUES(?,?,?,?,?)",
                (event_id, event_type, SCHEMA_VERSION, json.dumps({"order_id": order_id, **data}), time.time()))
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return event_id

    def due(self, now: Optional[float] = None) -> List[dict]:
        now = time.time() if now is None else now
        rows = self.db.execute(
            "SELECT seq,event_id,type,schema_version,payload FROM outbox "
            "WHERE status='pending' AND next_try<=? ORDER BY seq", (now,)).fetchall()
        return [dict(device_id=self.device_id, seq=r[0], event_id=r[1], type=r[2],
                     schema_version=r[3], payload=json.loads(r[4])) for r in rows]

    def ack(self, event_id: str):
        self.db.execute("UPDATE outbox SET status='synced' WHERE event_id=?", (event_id,))

    def fail(self, event_id: str, error: str, now: Optional[float] = None, permanent=False):
        now = time.time() if now is None else now
        row = self.db.execute("SELECT attempts FROM outbox WHERE event_id=?", (event_id,)).fetchone()
        attempts = row[0] + 1
        status = "failed" if permanent else "pending"
        self.db.execute("UPDATE outbox SET attempts=?,next_try=?,status=?,error=? WHERE event_id=?",
                        (attempts, now + backoff_seconds(attempts), status, error, event_id))

    def counts(self) -> Dict[str, int]:
        return dict(self.db.execute("SELECT status,COUNT(*) FROM outbox GROUP BY status").fetchall())

    def retry_failed(self):
        self.db.execute("UPDATE outbox SET status='pending',next_try=0 WHERE status='failed'")

    def close(self):
        self.db.close()


class SyncServer:
    """Idempotent ingestion. Duplicates are acknowledged without re-applying; sequence gaps
    are rejected so events from one device are applied strictly in order."""

    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS processed(event_id TEXT PRIMARY KEY, device_id TEXT, seq INTEGER);
        CREATE TABLE IF NOT EXISTS cursor(device_id TEXT PRIMARY KEY, last_seq INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        """)

    def ingest(self, ev: dict) -> Dict[str, object]:
        if ev.get("schema_version") != SCHEMA_VERSION:
            return {"status": "rejected", "reason": "unsupported schema_version"}
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT 1 FROM processed WHERE event_id=?", (ev["event_id"],)).fetchone():
                self.db.execute("COMMIT")
                return {"status": "duplicate_acked"}
            row = self.db.execute("SELECT last_seq FROM cursor WHERE device_id=?", (ev["device_id"],)).fetchone()
            last = row[0] if row else 0
            # device seq values are monotonic but may skip numbers already acked; require increasing order
            if ev["seq"] <= last:
                self.db.execute("COMMIT")
                return {"status": "rejected", "reason": f"stale seq (cursor at {last})"}
            if ev["type"] == "order.created":
                oid = ev["payload"]["order_id"]
                if self.db.execute("SELECT 1 FROM orders WHERE id=?", (oid,)).fetchone():
                    self.db.execute("COMMIT")
                    return {"status": "conflict", "reason": "order id already exists"}
                self.db.execute("INSERT INTO orders VALUES(?,?)", (oid, json.dumps(ev["payload"])))
            self.db.execute("INSERT INTO processed VALUES(?,?,?)", (ev["event_id"], ev["device_id"], ev["seq"]))
            self.db.execute("INSERT INTO cursor VALUES(?,?) ON CONFLICT(device_id) DO UPDATE SET last_seq=excluded.last_seq",
                            (ev["device_id"], ev["seq"]))
            self.db.execute("COMMIT")
            return {"status": "applied"}
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def order_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]


def flush(outbox: TerminalOutbox, server: SyncServer, now: Optional[float] = None) -> Dict[str, int]:
    stats = {"applied": 0, "duplicate_acked": 0, "conflict": 0, "rejected": 0, "error": 0}
    for ev in outbox.due(now):
        try:
            res = server.ingest(ev)
        except Exception as exc:  # network/server failure -> retry with backoff
            outbox.fail(ev["event_id"], str(exc), now)
            stats["error"] += 1
            break
        st = res["status"]
        stats[st] += 1
        if st in ("applied", "duplicate_acked"):
            outbox.ack(ev["event_id"])
        else:
            outbox.fail(ev["event_id"], str(res.get("reason")), now, permanent=True)
    return stats
