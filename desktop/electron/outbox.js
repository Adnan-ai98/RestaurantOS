'use strict';
// Durable terminal outbox on SQLite. Works with better-sqlite3 (production) and node:sqlite (tests):
// both expose exec() and prepare().run/get/all().
const crypto = require('node:crypto');
const SCHEMA_VERSION = 1;
const MAX_BACKOFF = 300;

const backoffSeconds = (attempts, base = 2) => Math.min(Math.pow(base, Math.max(attempts, 0)), MAX_BACKOFF);

class Outbox {
  constructor(db, deviceId) {
    this.db = db; this.deviceId = deviceId;
    db.exec(`
      PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
      CREATE TABLE IF NOT EXISTS outbox(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, type TEXT NOT NULL,
        schema_version INTEGER NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'pending', error TEXT);
      CREATE TABLE IF NOT EXISTS local_orders(id TEXT PRIMARY KEY, data TEXT NOT NULL, created REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL);
    `);
  }
  /** Atomic: the business row and its event commit together or not at all. */
  createOrder(orderId, data, now = Date.now() / 1000) {
    const eventId = crypto.randomUUID();
    this.db.exec('BEGIN IMMEDIATE');
    try {
      this.db.prepare('INSERT INTO local_orders(id,data,created) VALUES(?,?,?)').run(orderId, JSON.stringify(data), now);
      this.db.prepare('INSERT INTO outbox(event_id,type,schema_version,payload,created) VALUES(?,?,?,?,?)')
        .run(eventId, 'order.created', SCHEMA_VERSION, JSON.stringify({ order_id: orderId, ...data }), now);
      this.db.exec('COMMIT');
    } catch (e) { this.db.exec('ROLLBACK'); throw e; }
    return eventId;
  }
  enqueue(type, payload, now = Date.now() / 1000) {
    const eventId = crypto.randomUUID();
    this.db.prepare('INSERT INTO outbox(event_id,type,schema_version,payload,created) VALUES(?,?,?,?,?)')
      .run(eventId, type, SCHEMA_VERSION, JSON.stringify(payload), now);
    return eventId;
  }
  due(now = Date.now() / 1000) {
    return this.db.prepare("SELECT seq,event_id,type,schema_version,payload FROM outbox WHERE status='pending' AND next_try<=? ORDER BY seq")
      .all(now).map(r => ({ seq: Number(r.seq), event_id: r.event_id, type: r.type, schema_version: Number(r.schema_version), payload: JSON.parse(r.payload) }));
  }
  ack(eventId) { this.db.prepare("UPDATE outbox SET status='synced' WHERE event_id=?").run(eventId); }
  fail(eventId, error, { now = Date.now() / 1000, permanent = false } = {}) {
    const row = this.db.prepare('SELECT attempts FROM outbox WHERE event_id=?').get(eventId);
    const attempts = Number(row.attempts) + 1;
    this.db.prepare('UPDATE outbox SET attempts=?,next_try=?,status=?,error=? WHERE event_id=?')
      .run(attempts, now + backoffSeconds(attempts), permanent ? 'failed' : 'pending', String(error), eventId);
  }
  retryFailed() { this.db.exec("UPDATE outbox SET status='pending', next_try=0 WHERE status='failed'"); }
  counts() {
    const out = { pending: 0, synced: 0, failed: 0 };
    for (const r of this.db.prepare('SELECT status, COUNT(*) AS n FROM outbox GROUP BY status').all()) out[r.status] = Number(r.n);
    return out;
  }
  failed() { return this.db.prepare("SELECT event_id,type,error FROM outbox WHERE status='failed'").all(); }
}

/** Push due events to the server in order; stop at the first transport error so ordering is preserved. */
async function flush(outbox, send, now = Date.now() / 1000) {
  const stats = { applied: 0, duplicate_acked: 0, conflict: 0, rejected: 0, error: 0 };
  const events = outbox.due(now);
  if (!events.length) return stats;
  let results;
  try { results = await send(events); }
  catch (e) { for (const ev of events) outbox.fail(ev.event_id, e.message, { now }); stats.error += events.length; return stats; }
  for (const r of results) {
    stats[r.status] = (stats[r.status] || 0) + 1;
    if (r.status === 'applied' || r.status === 'duplicate_acked') outbox.ack(r.event_id);
    else outbox.fail(r.event_id, r.detail || r.status, { now, permanent: true });
  }
  return stats;
}
module.exports = { Outbox, flush, backoffSeconds, SCHEMA_VERSION };
