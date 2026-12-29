'use strict';
const { contextBridge, ipcRenderer } = require('electron');

const NAMES = ['state', 'install', 'play', 'serverStart', 'serverStop', 'checkUpdate', 'update', 'commits',
  'accList', 'accGet', 'accCreate', 'accPassword', 'accGm', 'accBan', 'accCoin', 'accDelete', 'charGet', 'charRename',
  'charDelete', 'carDelete', 'itemDelete', 'invGet', 'invDo', 'icons', 'models', 'accExport', 'accImportOpen', 'accImport', 'charMito', 'charSide', 'charLevel', 'giveCar', 'giveItem', 'catalog', 'gmRun', 'notices', 'auc', 'more', 'video', 'videoSave', 'videoRestore', 'saveConfig', 'serverRules', 'setServerRule',
  'laa', 'verifyFiles', 'repairFiles', 'modsList', 'modPreview', 'modEnable', 'modDisable', 'modUpdate', 'botsGet', 'botsSave', 'bots', 'protonState', 'protonReleases', 'protonDownload', 'protonImport', 'protonUse', 'protonRemove', 'pickRoot', 'adopt', 'openPath', 'readLog', 'testRemote', 'lanScan', 'backup', 'refreshTables', 'minimize', 'close', 'openUrl', 'botWin',
  'membersView', 'memberSet', 'hostLostOk', 'memberHello', 'memberImportCheck', 'memberAnswer', 'localAccList', 'localImportOpen'];

// the calls that make the window wait (the helper reads the database / the game's files): while one runs the page gets
// 'odc-busy' events with the count, and shows its loading screen (background polls, icons and 3D files are left out)
const QUIET = new Set(['botWin', 'state', 'notices', 'icons', 'models', 'commits', 'readLog', 'minimize', 'close', 'openUrl', 'openPath', 'checkUpdate', 'protonState', 'saveConfig', 'serverRules', 'setServerRule', 'membersView']);
let busy = 0;
const tell = () => { try { window.dispatchEvent(new CustomEvent('odc-busy', { detail: busy })); } catch { /* no page yet */ } };
const api = {};
for (const n of NAMES) {
  api[n] = async (...args) => {
    const loud = !QUIET.has(n) && !(n === 'more' && args[0] === 'gotcha')
      // the bot window's polls and the Simular's map / orders (every second): never the loading screen
      && !(n === 'bots' && ['status', 'sim', 'map', 'world', 'jobs', 'order', 'stats', 'speednow', 'licMain', 'keep', 'party', 'randName'].includes(args[0]));
    if (loud) { busy++; tell(); }
    try {
      const r = await ipcRenderer.invoke(n, ...args);
      if (!r.ok) throw new Error(r.error);
      return r.value;
    } finally { if (loud) { busy--; tell(); } }
  };
}
api.on = (ch, fn) => { if (['log', 'state', 'progress', 'game', 'quitting', 'notice', 'openBot', 'hostLost'].includes(ch)) ipcRenderer.on(ch, (_e, d) => fn(d)); };
contextBridge.exposeInMainWorld('odc', api);
