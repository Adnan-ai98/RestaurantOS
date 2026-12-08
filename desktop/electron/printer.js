'use strict';
// Printer transports. Network (raw TCP 9100) is built in; USB/serial/Windows-spooler printers are reached through
// the OS print spooler (Electron webContents.print is NOT used for raw ESC/POS). Real devices need driver setup: see docs.
const net = require('node:net');
const { execFile } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

function sendTcp(host, port, data, timeoutMs = 4000) {
  return new Promise((resolve, reject) => {
    const s = net.createConnection({ host, port }, () => s.end(data));
    s.setTimeout(timeoutMs, () => { s.destroy(); reject(new Error('printer timeout')); });
    s.on('error', reject); s.on('close', (hadErr) => { if (!hadErr) resolve(true); });
  });
}
// Raw bytes to a Windows spooler printer via PowerShell + winspool (PRINTER NAME must be validated by caller).
function sendSpooler(printerName, data) {
  return new Promise((resolve, reject) => {
    if (process.platform !== 'win32') return reject(new Error('spooler printing is only available on Windows'));
    const file = path.join(os.tmpdir(), `ros-${Date.now()}.bin`); fs.writeFileSync(file, data);
    const script = `Add-Type -AssemblyName System.Drawing; $b=[IO.File]::ReadAllBytes('${file.replace(/'/g, "''")}'); ` +
      `$p=New-Object System.Printing.LocalPrintServer; $q=$p.GetPrintQueue($env:ROS_PRINTER); $j=$q.AddJob('RestaurantOS'); ` +
      `$s=$j.JobStream; $s.Write($b,0,$b.Length); $s.Close()`;
    execFile('powershell.exe', ['-NoProfile', '-Command', `Add-Type -AssemblyName System.Printing; ${script}`],
      { env: { ...process.env, ROS_PRINTER: printerName }, timeout: 8000 },
      (err) => { fs.unlink(file, () => {}); err ? reject(err) : resolve(true); });
  });
}
async function print(cfg, data) {
  if (!cfg || !cfg.type) throw new Error('printer not configured');
  if (cfg.type === 'network') return sendTcp(cfg.host, Number(cfg.port || 9100), data);
  if (cfg.type === 'spooler') return sendSpooler(cfg.name, data);
  if (cfg.type === 'simulator') { cfg.sink && cfg.sink(data); return true; }
  throw new Error(`unsupported printer type ${cfg.type}`);
}
module.exports = { print, sendTcp };
