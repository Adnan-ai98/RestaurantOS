'use strict';
const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('display', { onData: (cb) => ipcRenderer.on('display:data', (_e, d) => cb(d)) });
