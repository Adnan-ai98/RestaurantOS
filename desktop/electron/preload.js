'use strict';
const { contextBridge, ipcRenderer } = require('electron');
// Narrow, explicit API surface. The renderer never gets Node, fs, or arbitrary IPC channels.
contextBridge.exposeInMainWorld('ros', {
  isDesktop: true,
  createOrder: (id, data) => ipcRenderer.invoke('outbox:createOrder', { id, data }),
  enqueue: (type, payload) => ipcRenderer.invoke('outbox:enqueue', { type, payload }),
  syncStatus: () => ipcRenderer.invoke('sync:status'),
  syncNow: () => ipcRenderer.invoke('sync:now'),
  retryFailed: () => ipcRenderer.invoke('sync:retryFailed'),
  configure: (cfg) => ipcRenderer.invoke('sync:configure', cfg),
  cacheMenu: (snapshot) => ipcRenderer.invoke('cache:setMenu', snapshot),
  getCachedMenu: () => ipcRenderer.invoke('cache:getMenu'),
  printReceipt: (receipt, opts) => ipcRenderer.invoke('print:receipt', { receipt, opts }),
  printKitchen: (ticket, opts) => ipcRenderer.invoke('print:kitchen', { ticket, opts }),
  showCustomerDisplay: () => ipcRenderer.invoke('display:show'),
  updateCustomerDisplay: (data) => ipcRenderer.invoke('display:update', data),
  openDrawer: () => ipcRenderer.invoke('print:drawer'),
  testPrinter: (which) => ipcRenderer.invoke('print:test', { which }),
  setPrinters: (cfg) => ipcRenderer.invoke('print:configure', cfg),
  onSyncChange: (cb) => { const h = (_e, s) => cb(s); ipcRenderer.on('sync:changed', h); return () => ipcRenderer.removeListener('sync:changed', h); },
});
