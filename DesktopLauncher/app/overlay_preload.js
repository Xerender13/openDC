'use strict';
// the bots tab over the game (backend/overlay.js): its state in, a click out
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('ov', {
  onState: (fn) => ipcRenderer.on('ov:state', (_e, d) => fn(d)),
  onNitro: (fn) => ipcRenderer.on('ov:nitro', (_e, d) => fn(d)),
  toggle: () => ipcRenderer.send('ov:toggle'),
  pick: (cid) => ipcRenderer.send('ov:pick', cid),
  inv: (cid) => ipcRenderer.send('ov:inv', cid),
  size: (w, h) => ipcRenderer.send('ov:size', { w, h }),
  bot: (what, cid, arg) => ipcRenderer.invoke('ov:bot', what, cid, arg),
  formation: (key) => ipcRenderer.invoke('ov:formation', key),
  jobs: async () => { const r = await ipcRenderer.invoke('ov:jobs'); return r.ok ? { list: r.value, locked: r.locked || '' } : { list: [], locked: '' }; },
  rooms: async (cid) => { const r = await ipcRenderer.invoke('ov:rooms', cid); return r.ok ? r.value : null; },
  dragStart: () => ipcRenderer.send('ov:dragStart'),
  drag: (dy) => ipcRenderer.send('ov:drag', dy),
  dragEnd: () => ipcRenderer.send('ov:dragEnd'),
  // the bots' faces: the launcher's own icon reader (the game's DDS pictures)
  icons: async (names) => { const r = await ipcRenderer.invoke('icons', names); if (!r.ok) throw new Error(r.error); return r.value; },
});
