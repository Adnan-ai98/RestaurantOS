'use strict';
// ESC/POS builders for 80mm (48 cols) and 58mm (32 cols) thermal printers, kitchen tickets and cash drawer kick.
const ESC = 0x1b, GS = 0x1d;
const COLS = { 80: 48, 58: 32 };

const money = (v) => (Math.round(Number(v) * 100) / 100).toFixed(2);
function line(left, right, width) {
  left = String(left); right = String(right);
  const space = Math.max(1, width - left.length - right.length);
  if (left.length + right.length + 1 > width) left = left.slice(0, width - right.length - 1);
  return left + ' '.repeat(Math.max(1, width - left.length - right.length)) + right;
}
const wrap = (text, width) => String(text).match(new RegExp(`.{1,${width}}`, 'g')) || [''];

class Builder {
  constructor(width) { this.width = COLS[width] || COLS[80]; this.parts = [Buffer.from([ESC, 0x40])]; }
  raw(...b) { this.parts.push(Buffer.from(b)); return this; }
  text(t) { this.parts.push(Buffer.from(String(t) + '\n', 'latin1')); return this; }
  align(a) { return this.raw(ESC, 0x61, { left: 0, center: 1, right: 2 }[a]); }
  bold(on) { return this.raw(ESC, 0x45, on ? 1 : 0); }
  big(on) { return this.raw(GS, 0x21, on ? 0x11 : 0x00); }
  rule(ch = '-') { return this.text(ch.repeat(this.width)); }
  cut() { return this.raw(GS, 0x56, 0x42, 0x00); }
  drawer() { return this.raw(ESC, 0x70, 0x00, 0x19, 0xfa); }
  build() { return Buffer.concat(this.parts); }
}

function receipt(r, { paper = 80, openDrawer = false, reprint = false } = {}) {
  const b = new Builder(paper), w = b.width;
  b.align('center').bold(true).big(true).text(r.branch).big(false).bold(false);
  if (r.address) wrap(r.address, w).forEach(l => b.text(l));
  b.text(`Order ${r.number}`).text(new Date(r.date).toISOString().replace('T', ' ').slice(0, 16));
  if (reprint) b.bold(true).text('*** REPRINT ***').bold(false);
  b.align('left').rule();
  for (const it of r.items) {
    b.text(line(`${it.quantity} x ${it.name}`, money(it.unit_price * it.quantity), w));
    if (it.note) b.text('  ' + it.note);
  }
  b.rule();
  b.text(line('Subtotal', money(r.subtotal), w));
  if (Number(r.discount)) b.text(line('Discount', '-' + money(r.discount), w));
  b.text(line('Tax', money(r.tax), w)).bold(true).text(line('TOTAL', money(r.total), w)).bold(false);
  for (const p of r.payments || []) b.text(line(String(p.method).toUpperCase(), money(p.amount), w));
  b.rule().align('center').text(r.footer || 'Thank you!').text('\n\n').cut();
  if (openDrawer) b.drawer();
  return b.build();
}

function kitchenTicket(t, { paper = 80 } = {}) {
  const b = new Builder(paper);
  b.align('center').bold(true).big(true).text(`#${t.sequence}  ${t.table ? 'Table ' + t.table : t.order_number}`).big(false).bold(false);
  b.text(`${t.station || 'Kitchen'}  ${new Date(t.created_at).toISOString().slice(11, 16)}`).align('left').rule('=');
  for (const it of t.items) { b.bold(true).text(`${it.quantity} x ${it.name}`).bold(false); if (it.note) b.text('  >> ' + it.note); }
  return b.text('\n\n').cut().build();
}
const drawerKick = () => new Builder(80).drawer().build();
module.exports = { receipt, kitchenTicket, drawerKick, line, COLS };
