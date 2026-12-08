'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const net = require('node:net');
const os = require('node:os'); const path = require('node:path'); const fs = require('node:fs');
const { DatabaseSync } = require('node:sqlite');
const { Outbox, flush, backoffSeconds } = require('../electron/outbox');
const { receipt, kitchenTicket, drawerKick, line } = require('../electron/escpos');
const printer = require('../electron/printer');

const tmp = () => path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'ros-')), 't.db');

test('order and outbox event commit atomically; duplicate order id rolls back both', () => {
  const ob = new Outbox(new DatabaseSync(tmp()), 'dev1');
  ob.createOrder('o1', { total: '10.00' });
  assert.throws(() => ob.createOrder('o1', { total: '10.00' }));
  assert.equal(ob.counts().pending, 1);
});

test('pending events survive an app restart', () => {
  const f = tmp(); const a = new DatabaseSync(f); const ob = new Outbox(a, 'd'); ob.createOrder('o1', { x: 1 }); a.close();
  const ob2 = new Outbox(new DatabaseSync(f), 'd');
  assert.equal(ob2.due().length, 1);
});

test('flush acks applied and duplicates, parks conflicts as failed, retry action requeues', async () => {
  const ob = new Outbox(new DatabaseSync(tmp()), 'd');
  ob.createOrder('a', {}); ob.createOrder('b', {}); ob.createOrder('c', {});
  const ids = ob.due().map(e => e.event_id);
  const stats = await flush(ob, async () => [
    { event_id: ids[0], status: 'applied' }, { event_id: ids[1], status: 'duplicate_acked' },
    { event_id: ids[2], status: 'conflict', detail: 'price changed' }]);
  assert.deepEqual([stats.applied, stats.duplicate_acked, stats.conflict], [1, 1, 1]);
  assert.deepEqual(ob.counts(), { pending: 0, synced: 2, failed: 1 });
  assert.equal(ob.failed()[0].error, 'price changed');
  ob.retryFailed(); assert.equal(ob.counts().pending, 1);
});

test('transport failure backs off exponentially and recovers', async () => {
  const ob = new Outbox(new DatabaseSync(tmp()), 'd'); ob.createOrder('a', {});
  const now = 1000;
  const s = await flush(ob, async () => { throw new Error('down'); }, now);
  assert.equal(s.error, 1);
  assert.equal(ob.due(now).length, 0); assert.equal(ob.due(now + 3).length, 1);
  const s2 = await flush(ob, async (evs) => evs.map(e => ({ event_id: e.event_id, status: 'applied' })), now + 3);
  assert.equal(s2.applied, 1); assert.equal(backoffSeconds(30), 300);
});

test('ESC/POS receipts: init, 48 vs 32 column layout, cut, drawer kick', () => {
  const r = { branch: 'Main', number: 'M-1', date: '2026-12-06T10:00:00Z', items: [{ name: 'Burger', quantity: 2, unit_price: 10 }],
    subtotal: 20, discount: 0, tax: 2, total: 22, payments: [{ method: 'cash', amount: 22 }] };
  const b80 = receipt(r, { paper: 80, openDrawer: true }), b58 = receipt(r, { paper: 58 });
  assert.deepEqual([...b80.subarray(0, 2)], [0x1b, 0x40]);
  assert.ok(b80.includes(Buffer.from([0x1d, 0x56, 0x42, 0x00])));          // cut
  assert.ok(b80.includes(Buffer.from([0x1b, 0x70, 0x00, 0x19, 0xfa])));    // drawer
  assert.ok(!b58.includes(Buffer.from([0x1b, 0x70])));
  assert.equal(line('TOTAL', '22.00', 48).length, 48); assert.equal(line('TOTAL', '22.00', 32).length, 32);
  assert.ok(b80.toString('latin1').includes('TOTAL'));
  assert.ok(receipt(r, { reprint: true }).toString('latin1').includes('REPRINT'));
});

test('kitchen ticket contains station, items and notes', () => {
  const t = kitchenTicket({ sequence: 7, table: 'T4', station: 'Grill', created_at: '2026-12-06T10:00:00Z', items: [{ quantity: 2, name: 'Burger', note: 'no onion' }] });
  const s = t.toString('latin1'); assert.ok(s.includes('Table T4') && s.includes('2 x Burger') && s.includes('no onion'));
});

test('network printer transport delivers exact bytes over TCP', async () => {
  const got = []; const srv = net.createServer(s => s.on('data', d => got.push(d))); await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const data = drawerKick(); await printer.print({ type: 'network', host: '127.0.0.1', port: srv.address().port }, data);
  await new Promise(r => setTimeout(r, 50)); srv.close();
  assert.deepEqual(Buffer.concat(got), data);
});

test('unconfigured printer fails loudly', async () => { await assert.rejects(printer.print(undefined, Buffer.alloc(1)), /not configured/); });
