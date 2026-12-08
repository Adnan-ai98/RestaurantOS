import os, tempfile, unittest, time
from domain.sync import TerminalOutbox, SyncServer, flush, backoff_seconds


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.path = os.path.join(self.d, "t.db")
        self.ob = TerminalOutbox(self.path, "dev1"); self.sv = SyncServer()

    def test_offline_then_sync(self):
        for i in range(3): self.ob.create_order_and_enqueue(f"o{i}", {"total": "10.00"})
        self.assertEqual(self.ob.counts()["pending"], 3)
        self.assertEqual(flush(self.ob, self.sv)["applied"], 3)
        self.assertEqual(self.sv.order_count(), 3); self.assertEqual(self.ob.counts()["synced"], 3)

    def test_duplicate_delivery_no_duplicate_orders(self):
        self.ob.create_order_and_enqueue("o1", {"total": "5.00"})
        ev = self.ob.due()[0]
        self.assertEqual(self.sv.ingest(ev)["status"], "applied")
        self.assertEqual(self.sv.ingest(ev)["status"], "duplicate_acked")  # lost ack, retried
        self.assertEqual(self.sv.order_count(), 1)

    def test_restart_recovery(self):
        self.ob.create_order_and_enqueue("o1", {"x": 1}); self.ob.close()
        ob2 = TerminalOutbox(self.path, "dev1")
        self.assertEqual(len(ob2.due()), 1)
        flush(ob2, self.sv); self.assertEqual(self.sv.order_count(), 1)

    def test_server_failure_backoff_and_retry(self):
        self.ob.create_order_and_enqueue("o1", {"x": 1})
        class Down:
            def ingest(self, ev): raise ConnectionError("down")
        now = time.time()
        self.assertEqual(flush(self.ob, Down(), now)["error"], 1)
        self.assertEqual(self.ob.due(now), [])                      # backing off
        self.assertEqual(len(self.ob.due(now + 10)), 1)
        flush(self.ob, self.sv, now + 10); self.assertEqual(self.sv.order_count(), 1)
        self.assertEqual(backoff_seconds(20), 300)

    def test_conflict_marks_failed_and_retry_action(self):
        other = TerminalOutbox(os.path.join(self.d, "o.db"), "dev2")
        self.ob.create_order_and_enqueue("same", {"x": 1}); other.create_order_and_enqueue("same", {"x": 2})
        flush(self.ob, self.sv); stats = flush(other, self.sv)
        self.assertEqual(stats["conflict"], 1); self.assertEqual(other.counts()["failed"], 1)
        other.retry_failed(); self.assertEqual(other.counts()["pending"], 1)

    def test_atomic_local_write_rolls_back(self):
        self.ob.create_order_and_enqueue("o1", {"x": 1})
        with self.assertRaises(Exception): self.ob.create_order_and_enqueue("o1", {"x": 1})  # dup PK
        self.assertEqual(self.ob.counts()["pending"], 1)

    def test_unsupported_schema_rejected(self):
        self.assertEqual(self.sv.ingest({"schema_version": 99})["status"], "rejected")
