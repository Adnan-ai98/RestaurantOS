'use strict';
const { app, BrowserWindow, ipcMain, session, shell } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const crypto = require('node:crypto');
const Database = require('better-sqlite3');
const { Outbox, flush } = require('./outbox');
const { receipt, kitchenTicket, drawerKick } = require('./escpos');
const printer = require('./printer');

let win, outbox, db, displayWin;
const state = { deviceSecret: null, online: false, lastSync: null, serverUrl: null, token: null, terminalId: null, printers: {}, timer: null };

function initDb() {
  const dir = app.getPath('userData'); fs.mkdirSync(dir, { recursive: true });
  const file = path.join(dir, 'terminal.sqlite');
  try { db = new Database(file); db.pragma('integrity_check'); }
  catch (e) { // corruption: keep the damaged file for forensics and start fresh; unsynced data can be recovered from the .corrupt copy
    if (fs.existsSync(file)) fs.renameSync(file, `${file}.${Date.now()}.corrupt`);
    db = new Database(file);
  }
  let id = db.prepare("SELECT 1").get() && null;
  db.exec('CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL)');
  const row = db.prepare("SELECT v FROM kv WHERE k='device_id'").get();
  id = row ? row.v : crypto.randomUUID();
  if (!row) db.prepare("INSERT INTO kv VALUES('device_id',?)").run(id);
  outbox = new Outbox(db, id);
}

const PRINT_TYPES = new Set(['network', 'spooler', 'simulator']);
function validPrinter(c) {
  return c && PRINT_TYPES.has(c.type) && (c.type !== 'network' || (typeof c.host === 'string' && /^[\w.\-]+$/.test(c.host)))
    && (c.type !== 'spooler' || (typeof c.name === 'string' && c.name.length < 120));
}

async function request(pathname, opts = {}) {
  const res = await fetch(state.serverUrl + pathname, { ...opts, headers: { 'Content-Type': 'application/json', Authorization: `Token ${state.token}`, 'X-Device-Secret': state.deviceSecret || '', ...(opts.headers || {}) } });
  if (!res.ok && res.status >= 500) throw new Error(`server ${res.status}`);
  return res;
}
async function runSync() {
  if (!state.serverUrl || !state.token || !state.terminalId) return status();
  try {
    await flush(outbox, async (events) => {
      const res = await request('/api/v1/sync/events/', { method: 'POST', body: JSON.stringify({ terminal: state.terminalId, events }) });
      if (!res.ok) throw new Error(`sync rejected ${res.status}`);
      return (await res.json()).results;
    });
    state.online = true; state.lastSync = new Date().toISOString();
  } catch { state.online = false; }
  const s = status(); win && win.webContents.send('sync:changed', s); return s;
}
function status() { return { online: state.online, lastSync: state.lastSync, ...outbox.counts(), failedEvents: outbox.failed() }; }

function registerIpc() {
  ipcMain.handle('outbox:createOrder', (_e, { id, data }) => {
    if (typeof id !== 'string' || typeof data !== 'object') throw new Error('invalid payload');
    const ev = outbox.createOrder(id, data); setImmediate(runSync); return ev;
  });
  ipcMain.handle('outbox:enqueue', (_e, { type, payload }) => {
    if (!['order.transition', 'payment.recorded', 'refund.recorded'].includes(type)) throw new Error('event type not allowed');
    const ev = outbox.enqueue(type, payload); setImmediate(runSync); return ev;
  });
  ipcMain.handle('sync:status', () => status());
  ipcMain.handle('sync:now', () => runSync());
  ipcMain.handle('sync:retryFailed', () => { outbox.retryFailed(); return runSync(); });
  ipcMain.handle('sync:configure', (_e, c) => {
    const u = new URL(c.serverUrl); if (!['http:', 'https:'].includes(u.protocol)) throw new Error('bad url');
    Object.assign(state, { serverUrl: u.origin, token: String(c.token), terminalId: String(c.terminalId), deviceSecret: String(c.deviceSecret || '') });
    clearInterval(state.timer); state.timer = setInterval(runSync, 15000); return runSync();
  });
  ipcMain.handle('cache:setMenu', (_e, snap) => { db.prepare("INSERT INTO kv VALUES('menu',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v").run(JSON.stringify(snap)); return true; });
  ipcMain.handle('cache:getMenu', () => { const r = db.prepare("SELECT v FROM kv WHERE k='menu'").get(); return r ? JSON.parse(r.v) : null; });
  ipcMain.handle('display:show', () => { showCustomerDisplay(); return true; });
  ipcMain.handle('display:update', (_e, data) => { if (displayWin && !displayWin.isDestroyed()) displayWin.webContents.send('display:data', data); return true; });
  ipcMain.handle('print:configure', (_e, cfg) => {
    for (const k of ['receipt', 'kitchen']) if (cfg[k] && !validPrinter(cfg[k])) throw new Error(`invalid ${k} printer config`);
    state.printers = { receipt: cfg.receipt, kitchen: cfg.kitchen, paper: cfg.paper === 58 ? 58 : 80 }; return true;
  });
  ipcMain.handle('print:receipt', async (_e, { receipt: r, opts }) => printer.print(state.printers.receipt, receipt(r, { paper: state.printers.paper, ...opts })));
  ipcMain.handle('print:kitchen', async (_e, { ticket }) => printer.print(state.printers.kitchen || state.printers.receipt, kitchenTicket(ticket, { paper: state.printers.paper })));
  ipcMain.handle('print:drawer', async () => printer.print(state.printers.receipt, drawerKick()));
  ipcMain.handle('print:test', async (_e, { which }) => printer.print(state.printers[which === 'kitchen' ? 'kitchen' : 'receipt'],
    kitchenTicket({ sequence: 0, order_number: 'TEST', station: 'Printer test', created_at: new Date().toISOString(), items: [{ quantity: 1, name: 'Test line' }] }, { paper: state.printers.paper })));
}

function showCustomerDisplay() {
  if (displayWin && !displayWin.isDestroyed()) return displayWin.focus();
  const { screen } = require('electron'); const ext = screen.getAllDisplays().find((d) => d.id !== screen.getPrimaryDisplay().id) || screen.getPrimaryDisplay();
  displayWin = new BrowserWindow({ x: ext.bounds.x, y: ext.bounds.y, width: 900, height: 600, fullscreen: ext.id !== screen.getPrimaryDisplay().id, backgroundColor: '#0f1115',
    webPreferences: { preload: path.join(__dirname, 'display-preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true } });
  displayWin.loadFile(path.join(__dirname, 'display.html'));
}
function createWindow() {
  win = new BrowserWindow({
    width: 1440, height: 900, minWidth: 1024, minHeight: 700, backgroundColor: '#0f1115', show: false,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true },
  });
  win.once('ready-to-show', () => win.show());
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' }; });
  win.webContents.on('will-navigate', (e, url) => { if (!url.startsWith('http://localhost:5173') && !url.startsWith('file://')) e.preventDefault(); });
  const dev = process.env.VITE_DEV_SERVER_URL || (!app.isPackaged && 'http://localhost:5173');
  dev ? win.loadURL(dev) : win.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));
}

app.whenReady().then(() => {
  session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
  initDb(); registerIpc(); createWindow();
  app.on('activate', () => BrowserWindow.getAllWindows().length === 0 && createWindow());
});
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
