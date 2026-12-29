'use strict';
const { app, BrowserWindow, ipcMain, dialog, shell, screen, Menu, Tray, nativeImage } = require('electron');
// the Garage window is WebGL: where the GPU is blocklisted (or absent), Chromium's software renderer still draws it
app.commandLine.appendSwitch('enable-unsafe-swiftshader');
const fs = require('fs');
const path = require('path');
const os = require('os');
const C = require('./backend/core');
const S = require('./backend/server');
const G = require('./backend/game');
const I = require('./backend/install');
const A = require('./backend/accounts');
const V = require('./backend/settings');
const U = require('./backend/updates');
const M = require('./backend/mods');
const OV = require('./backend/overlay');
const VF = require('./backend/verify');
const LAN = require('./backend/lan');
const MB = require('./backend/members');

app.setName('openDC Launcher');
if (!app.requestSingleInstanceLock()) { app.quit(); process.exit(0); }

let win = null;
let busy = null;
let lastCheck = null;
let pendingImport = null, pendingImportLabel = '', pendingImportNames = [];  // the export file picked for import, until it is imported      // the last update check (what update() installs)          // 'install' | 'update' | 'start' | null
let quitting = false;

const res = (...p) => (app.isPackaged ? path.join(process.resourcesPath, ...p) : path.join(__dirname, ...p));

// the first time: fullscreen at the best resolution of the screen (settings.firstDisplay), once
function physicalScreen() { const d = screen.getPrimaryDisplay(); return { w: Math.round(d.size.width * d.scaleFactor), h: Math.round(d.size.height * d.scaleFactor) }; }
function firstDisplay() {
  if (C.config().displaySet || !I.installed()) return;
  try {
    const r = V.firstDisplay(physicalScreen());
    if (r) { C.saveConfig({ displaySet: true }); C.log(`video: first start, fullscreen ${r.width} x ${r.height}`); }
  } catch (e) { C.log('video: first start:', e.message); }
}

function osInfo() {
  if (C.IS_WIN) {
    const [maj, min, build] = os.release().split('.').map(Number);
    let name = 'Windows';
    if (maj === 10) name = build >= 22000 ? 'Windows 11' : 'Windows 10';
    else if (maj === 6) name = { 1: 'Windows 7', 2: 'Windows 8', 3: 'Windows 8.1' }[min] || 'Windows';
    return { name, linux: false, old: maj < 10 };
  }
  let name = 'Linux';
  try {
    const t = fs.readFileSync('/etc/os-release', 'utf8');
    const m = t.match(/^PRETTY_NAME="?([^"\n]+)"?/m) || t.match(/^NAME="?([^"\n]+)"?/m);
    if (m) name = m[1];
  } catch { /* no os-release */ }
  if (!/linux/i.test(name)) name += ' (Linux)';
  return { name, linux: true, old: false };
}

async function state() {
  const cfg = C.config();
  // Membros: the host's waiting computers and requests (the menu's badge); "Outro IP": this computer's place on the host
  const members = MB.remoteOn() ? { remote: MB.remoteState() } : { pending: MB.pendingCount() };
  return {
    members, lanIps: [...MB.myAddresses()].filter((a) => a !== '127.0.0.1'),
    installed: I.installed(), root: cfg.root, client: cfg.client, cfg, os: osInfo(), busy,
    server: S.serverRunning(), db: I.installed() && fs.existsSync(C.P().pyExe) ? await S.dbRunning().catch(() => false) : false,
    screen: (() => { const d = screen.getPrimaryDisplay(); const k = d.scaleFactor; return { w: Math.round(d.size.width * k), h: Math.round(d.size.height * k), ww: Math.round(d.workArea.width * k), wh: Math.round(d.workArea.height * k) }; })(),
    proton: (() => { try { return G.currentProton(); } catch { return null; } })(), game: G.gameRunning(), launching: G.gameLaunching(), clients: G.gameClients(), version: app.getVersion(), port: S.emuConfig() ? S.emuConfig().authPort : null,
  };
}

function send(ch, data) { if (win && !win.isDestroyed()) win.webContents.send(ch, data); }
C.bus.on('log', (l) => send('log', l));
C.bus.on('state', async () => send('state', await state()));
C.bus.on('game', (g) => send('game', g));

async function guard(kind, fn) {
  if (busy) throw new Error('busy:' + busy);
  busy = kind; send('state', await state());
  try { return await fn(); }
  finally { busy = null; send('state', await state()); }
}

// The database and the server stay on while the launcher is open (closing the game doesn't stop them).
// When the game opens, the launcher gets out of the way (cfg.onGame: 'tray' | 'minimize' | 'none');
// when the game closes, it comes back.
let tray = null;
function showWindow() {
  if (!win) return;
  if (tray) { tray.destroy(); tray = null; }
  win.setSkipTaskbar(false);
  if (win.isMinimized()) win.restore();
  win.show(); win.focus();
}
function makeTray() {
  if (tray) return true;
  try {
    tray = new Tray(nativeImage.createFromPath(path.join(__dirname, 'ui', 'assets', 'icon.png')).resize({ width: 24, height: 24 }));
    tray.setToolTip('openDC Launcher');
    const L = { pt: ['Abrir o launcher', 'Fechar tudo'], en: ['Open the launcher', 'Close everything'], ru: ['Открыть лаунчер', 'Закрыть всё'] }[C.config().lang] || ['Abrir o launcher', 'Fechar tudo'];
    tray.setContextMenu(Menu.buildFromTemplate([{ label: L[0], click: showWindow }, { type: 'separator' }, { label: L[1], click: () => quitAll() }]));
    tray.on('click', showWindow);
    return true;
  } catch (e) { C.log('tray:', e.message); tray = null; return false; }
}
let tucked = false, gameUp = false;
function onGameEvent(g) {
  gameUp = !!g.running;
  if (!win) return;
  const mode = C.config().onGame || 'tray';
  if (g.running && !tucked) {
    tucked = true;
    if (mode === 'tray' && makeTray()) { win.setSkipTaskbar(true); win.hide(); }
    else if (mode !== 'none') win.minimize();
  } else if (!g.running && tucked) {
    tucked = false;
    showWindow();
  }
}
function gameClosed() { send('state', null); }

// close the launcher = close the game, the server and the database
async function quitAll() {
  if (quitting) return;
  quitting = true;
  C.log('launcher closing: game, server and database');
  if (tray) { tray.destroy(); tray = null; }
  // the window stays up with "Closing the server and the database..." and goes when they are down
  const step = (k) => send('quitting', k);
  if (win) { win.setSkipTaskbar(false); if (!win.isVisible()) win.show(); if (win.isMinimized()) win.restore(); }
  step('game');
  try { OV.stop(); } catch { /* none */ }
  try { MB.stopHost(); } catch { /* none */ }
  if (botWin && !botWin.isDestroyed()) botWin.destroy();
  await G.killGame().catch(() => {});
  step('server');
  await S.stopServer().catch((e) => C.log('stop server:', e.message));
  step('db');
  await S.stopDb().catch((e) => C.log('stop db:', e.message));
  step('done');
  await new Promise((r) => setTimeout(r, 600));
  app.exit(0);
}

const api = {
  state,
  async install(client) {
    const r = await guard('install', () => I.install(client, (p) => send('progress', Object.assign({ job: 'install' }, p))));
    firstDisplay();
    return r;
  },
  async play() {
    return guard('start', async () => {
      const cfg = C.config();
      if (cfg.serverMode === 'remote' && cfg.remoteIp) {
        await S.preparePython().catch(() => {});
        G.setServerAddress(cfg.remoteIp, cfg.remotePort || null);
      } else {
        send('progress', { job: 'start', step: 0, n: 2, name: 'server', frac: 0.3 });
        await S.startAll();
        G.setServerAddress('127.0.0.1', S.emuConfig().authPort);
        send('progress', { job: 'start', step: 1, n: 2, name: 'game', frac: 0.6 });
      }
      await G.launch(gameClosed);
    });
  },
  async serverStart() { return guard('start', () => S.startAll()); },
  async serverStop() { return guard('stop', () => S.stopAll()); },
  async checkUpdate() { lastCheck = await U.checkAll(app.getVersion()); return lastCheck; },
  async update() {
    let restart = null;
    await guard('update', async () => {
      const u = lastCheck || await U.checkAll(app.getVersion());
      const list = [];
      if (u.emulator.available) list.push('check', 'download', 'restart');
      if (u.client.available) list.push('client', 'extract', 'tables');
      if (u.launcher.available) list.push('launcher');
      const rep = (name, frac, extra) => send('progress', { job: 'update', step: Math.max(0, list.indexOf(name)), n: list.length || 1, name, frac: frac || 0, extra });
      if (u.emulator.available) await I.update((o) => rep(o.name, o.frac, o.extra));
      if (u.client.available) {
        const wasOn = S.serverRunning();
        await U.updateClient(rep);
        if (wasOn && !S.serverRunning()) await S.startServer();
      }
      if (u.launcher.available) restart = await U.updateLauncher(u.launcher, rep);
      lastCheck = null;
    });
    if (restart) {
      // quit into the new launcher (the server and the database stop with this one)
      setTimeout(async () => {
        quitting = true;
        await S.stopAll().catch(() => {});
        if (restart.run) restart.run();
        else app.relaunch({ execPath: restart.execPath, args: process.argv.slice(1) });
        app.exit(0);
      }, 1200);
      return { restarting: true };
    }
    return { restarting: false };
  },
  async commits() { return I.commits(40); },
  // accounts
  accList: () => A.list(), accGet: (id) => A.get(id), accCreate: async (id, pw, gm) => {
    if (MB.remoteOn()) { await MB.rrequest({ kind: 'create', id, pw }); return { requested: true }; }   // the host accepts it (Membros)
    return A.create(id, pw, gm);
  },
  accPassword: (id, pw) => A.password(id, pw), accGm: (id, on) => A.gm(id, on), accBan: (id, on) => A.ban(id, on),
  accCoin: (id, n) => A.coin(id, n), accDelete: (id) => A.remove(id), charGet: (id, cid) => A.char(id, cid),
  charRename: (id, cid, name) => A.rename(id, cid, name), charDelete: (id, cid) => A.charDelete(id, cid),
  // removing a car or an item: with the game closed (the server keeps the character in memory while it plays)
  carDelete: async (id, cid, car) => { if (await G.clientRunning()) throw new Error('game_open'); return A.carDelete(id, cid, car); },
  itemDelete: async (id, cid, slot, n) => { if (await G.clientRunning()) throw new Error('game_open'); return A.itemDelete(id, cid, slot, n); },
  // drift items that ran out come off their car (odc_inv.take_off_expired) while the character is not in the game:
  // the bots (never online) always, a player's character with the game closed
  invGet: async (id, cid) => A.inv(id, cid, String(id).startsWith('_bot') || !(await G.clientRunning())), icons: (names) => A.icons(names), models: (cars, garage, bgm) => A.models(cars, garage !== false, bgm || 'garage'),
  // a bot ('_bot' accounts) is never in the server's memory: its inventory changes also with the game open (bots menu)
  invDo: async (id, cid, args) => { if (!String(id).startsWith('_bot') && await G.clientRunning()) throw new Error('game_open'); return A.invDo(id, cid, args); },
  // the Auction House: looking needs nothing; buying, registering, taking back and collecting need the game closed
  // a bot's account ('_bot<n>', the bot window's "Mais..."): nobody plays it, so its pages work with the game open too
  auc: async (cmd, id, cid, args) => { if (!['list', 'mine'].includes(cmd) && !String(id).startsWith('_bot') && await G.clientRunning()) throw new Error('game_open'); return A.auc(cmd, id, cid, args || {}); },
  more: async (cmd, id, cid, args) => {
    const view = ['info', 'community', 'ranking', 'crew', 'coupon', 'license', 'skill', 'shop', 'gotcha_info'].includes(cmd);
    if (!view && !String(id).startsWith('_bot') && await G.clientRunning()) throw new Error('game_open');
    args = args || {};
    if (cmd === 'community' || cmd === 'crew') { try { const w = await A.control('who'); args.online = String((w && (w.text || w.reply || w.out)) || w || '').split('\n').slice(1).map((x) => x.trim()).filter(Boolean); } catch (e) { args.online = []; } }
    const r = await A.more(cmd, id, cid, args);
    // the license page: each condition's value from the server (control licprog: its own rules), when it runs
    if (cmd === 'license' && r && r.name) {
      try { r.progress = JSON.parse(String(await A.control('licprog ' + r.name))); } catch { r.progress = null; }
    }
    return r;
  },
  // the bots menu (helper/odc_bots.py): looking needs nothing; moving a car needs the game closed
  bots: async function bots(cmd, id, cid, args) {
    args = args || {};
    if (cmd === 'live') {           // the player in the game: the server swaps (control port "bottrade", game/bottrade.py)
      const what = String(args.what || '');
      const nums = (args.nums || []).map((x) => parseInt(x, 10));
      if (!['carto', 'carfrom', 'itemto', 'itemfrom'].includes(what) || nums.some((x) => !Number.isFinite(x) || x < 0)
          || !/^[^\s]+$/.test(String(args.name || ''))) throw new Error('bad_cmd');
      const text = await A.control(['bottrade', what, args.name, ...nums].join(' '));
      const [name, other] = String(text).split('\t');
      return { name, to: other };
    }
    if (cmd === 'status') {         // what a party bot does now (botctl status): its window greys it while busy
      const bot = parseInt(args.bot, 10);
      if (!Number.isFinite(bot) || bot < 0 || !(await G.clientRunning())) return { status: '' };
      try { return { status: String(await A.control('botctl status ' + bot) || '') }; } catch { return { status: '' }; }
    }
    // the bot's driver stats and the Simular window (botctl stats / stats_add / stats_reset / map / sim / farm / mode / goto)
    const nm = String(args.name || ''), bot = parseInt(args.bot, 10);
    const okName = /^[^\s]+$/.test(nm), okBot = Number.isFinite(bot) && bot >= 0;
    if (cmd === 'licMain') {          // the bot window's list and info: each bot's mounted licenses (botctl licmain)
      const ids = (Array.isArray(args.bots) ? args.bots : []).map((x) => parseInt(x, 10)).filter((x) => Number.isFinite(x) && x >= 0).slice(0, 300);
      if (!ids.length) return { lic: {} };
      return { lic: JSON.parse(String(await A.control('botctl licmain ' + ids.join(',')))) };
    }
    if (cmd === 'speednow') {         // the bot window's live mph: m/s now, or null (not drawn anywhere)
      if (!okBot) throw new Error('bad_cmd');
      const text = String(await A.control('botctl speednow ' + bot)).trim();
      return { speed: text === 'none' ? null : Number(text) };
    }
    if (cmd === 'stats') {
      if (!okBot) throw new Error('bad_cmd');
      const text = await A.control('botctl stats ' + bot);
      const out = { stats: [] };
      for (const l of String(text).split('\n')) {
        const f = l.split('\t');
        if (['speed', 'curve', 'focus', 'rhythm'].includes(f[0])) out.stats.push({ key: f[0], v: +f[1], lvl: +f[2], xp: +f[3], need: +f[4] });
        else if (f[0] === 'parts') out.parts = { launcher: f[1] === '1', drifter: f[2] === '1' };
        else if (f[0] === 'car') out.car = { total: f.slice(1, 5).map(Number), base: f.slice(5, 9).map(Number) };   // speed, accel, crash, boost
        else if (f[0] === 'power') (out.powers = out.powers || []).push({ key: f[1], stat: f[2], pts: +f[3], on: f[4] === '1', name: f[5] || '', what: f[6] || '', need: f[7] || '', stats: (f[8] || f[2] || '').split(',') });   // botstats.POWERS
        else if (f[0] === 'xp') out.xp = { level: +f[1], exp: +f[2], lo: +f[3], hi: +f[4] };   // the level's EXP bar
        else if (f[0] === 'boost') out.boost = { lasts: +f[1], refill: +f[2], drifts: +(f[3] || 6) };   // the nitro: lasts s, fills alone in s, long drifts to fill
        // the estimates (botctl perf_line): top, acceleration, start, booster top (m/s, m/s^2), damage per m/s of a hit,
        // the least hit speed, critical chance and x
        else if (f[0] === 'perf') out.perf = { top: +f[1], acc: +f[2], start: +f[3], boostTop: +f[4], k: +f[5], floor: +f[6], crit: +f[7], critX: +f[8] };
        else if (f[0]) out[f[0]] = +f[1];
      }
      return out;
    }
    if (cmd === 'statsAdd') {
      const adds = (args.adds || []).map((x) => parseInt(x, 10));
      if (!okBot || adds.length !== 4 || adds.some((x) => !Number.isFinite(x) || x < 0 || x > 300)) throw new Error('bad_cmd');
      await A.control(['botctl stats_add', bot, ...adds].join(' '));
      return bots('stats', id, cid, { bot });
    }
    if (cmd === 'statsReset') {
      const payer = String(args.payer || ''), share = parseInt(args.share, 10) || 0;
      if (!okBot || !['p', 'b', 'both'].includes(payer) || !okName || share < 0) throw new Error('bad_cmd');
      await A.control(['botctl stats_reset', bot, payer, share, nm].join(' '));
      return bots('stats', id, cid, { bot });
    }
    if (cmd === 'keep') {             // the bot window's "Ativado": the bots kept in the character's party
      if (!okName) throw new Error('bad_cmd');
      let line = 'botctl keep ' + nm;
      if (Array.isArray(args.names)) {
        const ns = args.names.map(String);
        if (ns.length > 3 || ns.some((n) => !/^[^\s,]{1,32}$/.test(n))) throw new Error('bad_cmd');
        line += ' ' + (ns.length ? ns.join(',') : '-');
      }
      return { names: String(await A.control(line)).split('\n').filter(Boolean) };
    }
    if (cmd === 'mito') {             // the bot window's Trocar: n Mito from the player to the bot (n < 0: back)
      const n = parseInt(args.n, 10);
      if (!okBot || !okName || !Number.isFinite(n) || Math.abs(n) > 2e9) throw new Error('bad_cmd');
      const [p, b] = String(await A.control(['botctl mito', bot, nm, n].join(' '))).split('\t').map(Number);
      return { player: p, bot: b };
    }
    if (cmd === 'map') {
      const n = parseInt(args.city, 10);
      if (!(n >= 0 && n <= 4)) throw new Error('bad_cmd');      // 0: the lobby (the Driver Dome: botlobby)
      return { text: String(await A.control('botctl map ' + n)) };
    }
    if (cmd === 'world') {          // the Mapa page: every player and bot now (botctl world); server off: offline
      try { return JSON.parse(String(await A.control('botctl world'))); } catch (e) { return { offline: true, why: e.message }; }
    }
    if (cmd === 'rooms') {          // Farm > Corrida: the Battle Zone rooms this bot may open and their rewards (botctl rooms)
      if (!okBot) throw new Error('bad_cmd');
      return JSON.parse(String(await A.control('botctl rooms ' + bot + (okName ? ' ' + nm : ''))));
    }
    if (cmd === 'jobs') {
      // with the player's name: + each job's lock for his bots ('' open, no_sticker, station_locked; 2026-12-13)
      const text = await A.control('botctl jobs' + (okName ? ' ' + nm : ''));
      return { jobs: String(text).split('\n').filter(Boolean).map((l) => { const [idx, city, station, title, gold, lim, rew, pts, lock] = l.split('\t');
        return { idx: Number(idx), city: Number(city), station, title, gold: Number(gold), lock: lock || '',
          limits: String(lim || '').split(',').filter(Boolean).map(Number),
          rewards: String(rew || '').split(',').filter(Boolean).map((x) => x.split(':').map(Number)),
          posts: String(pts || '').split(';').filter(Boolean).map((x) => x.split(',').map(Number)) }; }) };
    }
    if (cmd === 'sim') {
      if (!okName) throw new Error('bad_cmd');
      // the game closed too: the kept bots on their own (botoff)
      try { return JSON.parse(String(await A.control('botctl sim ' + nm))); } catch (e) { return { offline: true, why: e.message }; }
    }
    if (cmd === 'order') {
      const what = String(args.what || ''), arg = String(args.arg == null ? '' : args.arg);
      if (!okName || !okBot) throw new Error('bad_cmd');
      if (what === 'farm' && !/^(ta \d+|(race|raceteam)( [1-4])?( [A-Za-z0-9_]{1,20})?|(rush|huv)( [1-4])?|stop)$/.test(arg)) throw new Error('bad_cmd');
      if (what === 'mode' && !['follow', 'stay'].includes(arg)) throw new Error('bad_cmd');
      if (what === 'goto' && !/^-?\d+(\.\d+)? -?\d+(\.\d+)?( [1-4])?$/.test(arg)) throw new Error('bad_cmd');
      if (what === 'swap' && !/^\d+$/.test(arg)) throw new Error('bad_cmd');
      // the Simular's Lobby tab (game/botlobby.py)
      if (what === 'lobby' && !/^(go|free|cars|car \d+|goto -?\d+(\.\d+)? -?\d+(\.\d+)?|shop (auction|dealership|battle_zone|garage|parts_shop|crew_center))$/.test(arg)) throw new Error('bad_cmd');
      if (!['farm', 'mode', 'goto', 'swap', 'join', 'leave', 'lobby'].includes(what)) throw new Error('bad_cmd');
      return { text: String(await A.control(['botctl', what, nm, bot].concat(arg ? [arg] : []).join(' '))) };
    }
    if (cmd === 'party') {            // the player's bot party now (botctl party): [{cid, name, mode, status}]
      if (!okName) throw new Error('bad_cmd');
      let text = '';
      try { text = String(await A.control('botctl party ' + nm)); } catch { return { bots: [] }; }
      return { bots: text.split('\n').filter((l) => l && l[0] !== '#').map((l) => { const f = l.split('\t');
        return { cid: Number(f[0]), name: f[1], mode: f[7], status: f[8] || '' }; }) };
    }
    // "Criar bot" (game/botmake.py; user 2026-12-08): up to 5 bots a runner, level 1, an OMD character, a starter car
    if (cmd === 'newInfo') {
      if (!okName) throw new Error('bad_cmd');
      return JSON.parse(String(await A.control('botctl newinfo ' + nm)));
    }
    if (cmd === 'remove') {         // "Remover": a friend bot stops being a friend; a bot the runner made is deleted
      if (!okName || !okBot) throw new Error('bad_cmd');
      return { done: String(await A.control(['botctl remove', nm, bot].join(' '))) };
    }
    if (cmd === 'randName') return { name: String(await A.control('botctl randname')) };
    if (cmd === 'create') {
      const bn = String(args.botName || ''), av = parseInt(args.avatar, 10), car = parseInt(args.car, 10);
      const col = args.color == null ? null : Number(args.color);
      if (!okName || !/^[A-Za-z0-9_]{3,12}$/.test(bn) || !(av >= 1 && av <= 8) || !(car > 0)) throw new Error('bad_cmd');
      if (col != null && !(Number.isInteger(col) && col > 0 && col <= 0xffffffff)) throw new Error('bad_cmd');
      return { cid: Number(await A.control(['botctl new', nm, bn, av, car].concat(col != null ? [col >>> 0] : []).join(' '))) };
    }
    if ((cmd === 'car' || cmd === 'item') && await G.clientRunning()) throw new Error('game_open');
    return A.bots(cmd, id, cid, args);
  },
  // the character's side, OMD / ROO (the server: control 'faction', as the game keeps it; user 2026-12-07)
  charSide: async (name, side) => {
    if (!/^[^\s]{1,16}$/.test(String(name)) || !['omd', 'roo'].includes(side)) throw new Error('bad_cmd');
    return String(await A.control(`faction ${name} ${side}`));
  },
  charMito: (id, cid, n) => A.mito(id, cid, n), charLevel: (name, lv) => A.level(name, lv),
  giveCar: (name, car) => A.giveCar(name, car), giveItem: (name, item, n) => A.giveItem(name, item, n),
  catalog: () => A.catalog(), gmRun: (line) => A.gmRun(line), notices: () => noticeLog.slice(-20),
  // settings
  video: () => V.readVideo(), videoSave: (v) => V.writeVideo(v), videoRestore: () => V.restoreVideo(),
  saveConfig: (patch) => C.saveConfig(patch),
  serverRules: () => S.readRules(),
  setServerRule: (k, on) => S.setRule(k, on),
  // export an account (all its characters) or one character to a .json file; import one back
  async accExport(id, cid, name) {
    const data = await A.exportData(id, cid);
    const base = cid ? `${name || 'corredor'}.opendc-corredor.json` : `${id}.opendc-conta.json`;
    const r = await dialog.showSaveDialog(win, { defaultPath: path.join(app.getPath('documents'), base), filters: [{ name: 'openDC', extensions: ['json'] }] });
    if (r.canceled || !r.filePath) return null;
    fs.writeFileSync(r.filePath, JSON.stringify(data, null, 1));
    C.log('accounts: exported', cid ? `character ${name} of ${id}` : `account ${id}`, 'to', r.filePath);
    return r.filePath;
  },
  async accImportOpen() {
    const r = await dialog.showOpenDialog(win, { properties: ['openFile'], filters: [{ name: 'openDC', extensions: ['json'] }] });
    if (r.canceled || !r.filePaths.length) return null;
    let data;
    try { data = JSON.parse(fs.readFileSync(r.filePaths[0], 'utf8')); } catch { throw new Error('bad_file'); }
    const info = await A.importCheck(data);
    pendingImport = data;
    pendingImportLabel = path.basename(r.filePaths[0]); pendingImportNames = info.names || [];
    return Object.assign({ file: path.basename(r.filePaths[0]) }, info);
  },
  // ---- Membros (backend/members.js) ----
  // host: the computers, their requests, who plays; "Outro IP": this computer's place there and its requests
  async membersView() {
    if (MB.remoteOn()) return { remote: MB.remoteState(), requests: await MB.rrequests() };
    return MB.hostView();
  },
  async hostLostOk() {
    if (win && !win.isDestroyed()) win.setAlwaysOnTop(false);
    await G.killGame().catch((e) => C.log('host lost: closing the game:', e.message));
    showWindow();
    return true;
  },
  async memberHello() { await MB.hello(); return MB.remoteState(); },
  memberSet: (id, state) => { if (MB.remoteOn()) throw new Error('not_host'); return MB.setDevice(String(id), String(state)); },
  // an import request: its check here (taken names, the account), then accepted with the host's answers
  async memberImportCheck(rid) {
    const r = MB.requestData(rid);
    if (!r) throw new Error('no_request');
    return Object.assign({ file: r.label, opts: r.opts || {} }, await A.importCheck(r.data));
  },
  async memberAnswer(rid, yes, opts) {
    if (MB.remoteOn()) throw new Error('not_host');
    const r = await MB.answer(rid, !!yes, opts || null);
    C.bus.emit('state');
    return r;
  },
  // this computer's own accounts (its database) while it plays on another one: one of them sent to the host as a copy
  async localAccList() {
    if (!I.installed()) return [];
    return A.localList();
  },
  async localImportOpen(id) {
    if (!MB.remoteOn()) throw new Error('not_remote');
    const data = await A.localExport(String(id));
    const info = await A.importCheck(data);            // on the host: its taken names, the account there
    pendingImport = data;
    pendingImportLabel = String(id); pendingImportNames = info.names || [];
    return Object.assign({ file: String(id) }, info);
  },
  async accImport(opts) {
    if (!pendingImport) throw new Error('bad_file');
    if (MB.remoteOn()) {          // "Outro IP": a request; the host imports the copy when he accepts it (Membros)
      const data = pendingImport;
      const label = pendingImportLabel || '';
      pendingImport = null;
      await MB.rrequest({ kind: 'import', data, opts: opts || {}, label, names: pendingImportNames });
      C.log('members: import asked of the host:', label);
      return { requested: true };
    }
    const r = await A.importData(pendingImport, opts || {});
    pendingImport = null;
    C.log('accounts: imported', JSON.stringify(r));
    return r;
  },
  // Proton (Linux): the one in use, the ones found, download GE-Proton, import a folder / archive
  laa: (action) => G.laa(['status', 'apply', 'remove', 'restore'].includes(action) ? action : 'status'),
  verifyFiles: () => VF.verify(),
  repairFiles: () => guard('repair', () => VF.repair((p) => send('progress', Object.assign({ job: 'repair' }, p)))),
  modsList: () => M.list(),
  modPreview: (id) => M.preview(id),
  modEnable: (id) => guard('mod', () => M.enable(id)),
  modDisable: (id) => guard('mod', () => M.disable(id)),
  modUpdate: (id) => guard('mod', () => M.update(id)),
  botsGet: () => {
    const g = M.botsGet();
    if (MB.remoteOn()) g.values = Object.assign({}, g.values, { enabled: MB.remoteState().bots ? 1 : 0 });    // the host's bots
    return g;
  },
  botsSave: (v) => guard('mod', () => M.botsSave(v)),
  protonState: () => G.protonState(),
  protonReleases: () => G.geReleases(),
  async protonDownload(tag) {
    return guard('proton', async () => {
      const pr = await G.downloadGEProton((got, total) => send('progress', { job: 'proton', step: 0, n: 1, name: 'proton', frac: total ? got / total : 0, extra: { got, total } }), tag);
      G.useProton(pr);
    });
  },
  async protonImport(kind) {
    const r = await dialog.showOpenDialog(win, kind === 'dir'
      ? { properties: ['openDirectory'] }
      : { properties: ['openFile'], filters: [{ name: 'Proton', extensions: ['gz', 'xz', 'zst', 'zip', 'tar'] }] });
    if (r.canceled || !r.filePaths.length) return null;
    return guard('proton', async () => { const pr = await G.importProton(r.filePaths[0]); G.useProton(pr); return pr; });
  },
  protonUse: (pr) => G.useProton(pr),
  protonRemove: (pr) => G.removeProton(pr),
  async pickRoot() {
    const r = await dialog.showOpenDialog(win, { properties: ['openDirectory', 'createDirectory'] });
    return r.canceled ? null : r.filePaths[0];
  },
  adopt: (dir) => { const r = I.adoptFolder(dir); firstDisplay(); return r; },
  openPath: (which) => {
    const p = C.P();
    const map = { root: p.root, client: p.client, emu: p.emu, logs: p.logs, mods: p.mods, backups: p.backups };
    const target = map[which] || p.root;
    fs.mkdirSync(target, { recursive: true });
    return shell.openPath(target);
  },
  readLog(which) {
    const p = C.P();
    const f = { launcher: path.join(p.logs, 'launcher.log'), server: path.join(p.logs, 'server.out'), db: path.join(p.logs, 'postgres.log'),
      game: path.join(p.client, 'DriftCityLauncher.log') }[which];
    try { return fs.readFileSync(f, 'utf8').split(/\r?\n/).slice(-400).join('\n'); } catch { return ''; }
  },
  // the openDC servers on the local network (other launchers answer; plain emulators by their login port)
  async lanScan() { return LAN.scan(); },
  async testRemote(ip) { return C.portBusy(11105, ip) || C.portBusy(11005, ip); },
  backup: () => S.backupDb(),
  refreshTables: () => S.clientTables(true),
  // the window's minimize button: while the game runs, to the tray (opening the launcher again also brings it back);
  // otherwise (or with no tray) minimized as usual
  // the bot's window over the game (Simular): 'mini' shrinks it to a small bar (W x H in page pixels), 'full' brings back
  // its size; it moves by its header (user 2026-12-07: "faz que essa janela seja minimizada e pode mudar de posicoes")
  botWin: (what, w, h) => {
    if (!botWin || botWin.isDestroyed()) return false;
    const z = botWin.webContents.getZoomFactor() || 1;
    if (what === 'mini') {
      if (!botWin.fullSize) botWin.fullSize = botWin.getContentSize();
      botWin.setContentSize(Math.floor(Math.max(200, Math.min(800, Number(w) || 360)) * z), Math.floor(Math.max(40, Math.min(400, Number(h) || 80)) * z));
    } else if (what === 'full' && botWin.fullSize) {
      botWin.setContentSize(botWin.fullSize[0], botWin.fullSize[1]);
      botWin.fullSize = null;
      const [x, y] = botWin.getPosition(), [cw, ch] = botWin.getSize();                  // keep it on its screen
      const wa = screen.getDisplayMatching({ x, y, width: cw, height: ch }).workArea;
      botWin.setPosition(Math.max(wa.x, Math.min(wa.x + wa.width - cw, x)), Math.max(wa.y, Math.min(wa.y + wa.height - ch, y)));
    }
    return true;
  },
  minimize: () => { if (!win) return; if (gameUp && makeTray()) { win.setSkipTaskbar(true); win.hide(); } else win.minimize(); },
  close: () => quitAll(),
  openUrl: (u) => (/^https:\/\//.test(u) ? shell.openExternal(u) : null),
};

// server notices for the launcher's notification cards: asked on the control port once a minute while the server runs
// (the next rush time, Real Match open or closed, the season events that are on); a card when one of them changes
const noticeLog = [];
const noticeSeen = { rush: 0, rm: null, ev: null, sale: null };
function notice(kind, data) {
  const n = Object.assign({ kind, at: Date.now() }, data);
  noticeLog.push(n); if (noticeLog.length > 40) noticeLog.shift();
  C.log('notice', kind, JSON.stringify(data));
  send('notice', n);
}
async function pollNotices() {
  if (!S.serverRunning || !S.serverRunning()) { noticeSeen.rm = null; noticeSeen.ev = null; noticeSeen.sale = null; return; }
  const ask = async (line) => { try { const r = await S.control(line); return r.ok ? r.text : ''; } catch { return ''; } };
  const rush = await ask('getrushtime');                  // "next rush Sat 21:00:00, HUV 11003; 0 running"
  const m = /next rush \w+ (\d+):(\d+):(\d+)/.exec(rush);
  if (m) {
    const now = new Date(), at = new Date(now);
    at.setHours(+m[1], +m[2], +m[3], 0);
    if (at < now - 60000) at.setDate(at.getDate() + 1);
    const left = (at - now) / 60000;
    if (left > 0 && left <= 2.5 && noticeSeen.rush !== +at) { noticeSeen.rush = +at; notice('rush', { min: Math.max(1, Math.round(left)) }); }
  }
  if (/[1-9]\d* running/.test(rush) && noticeSeen.rush !== 'run' + new Date().getHours()) { noticeSeen.rush = 'run' + new Date().getHours(); notice('rushNow', {}); }
  const rm = await ask('realmatch status');              // "Real Match open (...); opened: ..."
  if (rm) {
    const open = /^Real Match open/.test(rm);
    if (noticeSeen.rm === false && open) notice('realmatch', {});
    noticeSeen.rm = open;
  }
  const ev = await ask('event');                         // "  christmas (Christmas): auto 12-01..01-07 -> ON"
  if (ev) {
    const on = [...ev.matchAll(/^\s*(\w+) \(([^)]*)\):.*-> ON\s*$/gm)].map((x) => x[2]);
    if (noticeSeen.ev) for (const e of on) if (!noticeSeen.ev.includes(e)) notice('event', { name: e });
    if (noticeSeen.ev === null && on.length) notice('eventsOn', { names: on.join(', ') });
    noticeSeen.ev = on;
  }
  // the players' auction listings sold (to a bot or a player; user: notify the launcher when someone bought); the first
  // answer after the server starts only sets the mark
  const sales = await ask('auctionsales ' + (noticeSeen.sale || 0));   // "last N" + "id\tkind\tseller\titem\tprice\tbuyer"
  const last = /last (\d+)/.exec(sales);
  if (last) {
    if (noticeSeen.sale !== null) {
      for (const line of sales.split('\n').slice(1)) {
        const [id, kind, seller, item, price, buyer] = line.split('\t');
        if (+id > noticeSeen.sale) notice('sold', { seller, item, price: Number(price).toLocaleString(), buyer, what: kind });
      }
    }
    noticeSeen.sale = +last[1];
  }
}
setInterval(() => { pollNotices().catch(() => {}); }, 60000);
C.bus.on('state', () => { setTimeout(() => pollNotices().catch(() => {}), 5000); });

for (const [name, fn] of Object.entries(api)) {
  ipcMain.handle(name, async (_e, ...args) => {
    try { return { ok: true, value: await fn(...args) }; }
    catch (e) { C.log('error in', name + ':', e.message); return { ok: false, error: e.message }; }
  });
}

// the window is designed at 1100 x 680; on small screens or with Windows display scaling (125%, 150%)
// that may not fit, so the whole window is zoomed down to fit the work area instead of being cut off
function fitZoom() {
  const wa = screen.getPrimaryDisplay().workAreaSize;
  return Math.min(1, (wa.width - 24) / 1100, (wa.height - 24) / 680);
}
// A bot's window over the game (user 2026-12-06: the overlay's bot opens only its window, not the launcher): the same
// page (ui/index.html#bot?name=..&bot=..) in a small window of its own, on top of the game; its × closes only it.
let botWin = null;
function openBotWindow(name, botCid, view) {
  const hash = `bot?name=${encodeURIComponent(name)}&bot=${Number(botCid) || 0}${view === 'inv' ? '&view=inv' : ''}`;
  const zoom = fitZoom();
  const [bw, bh] = view === 'inv' ? [1060, 650] : [980, 620];      // the inventory's own size, else the bots dialog's
  if (botWin && !botWin.isDestroyed()) {
    botWin.fullSize = null;
    botWin.setContentSize(Math.floor(bw * zoom), Math.floor(bh * zoom));
    botWin.loadFile(path.join(__dirname, 'ui', 'index.html'), { hash });
    botWin.once('ready-to-show', () => { botWin.setAlwaysOnTop(true, 'screen-saver'); botWin.show(); botWin.focus(); });
    return;
  }
  // where the player left it last time (moved by its header), if that is still on a screen
  const pos = C.config().botWinPos;
  const at = Array.isArray(pos) && screen.getAllDisplays().some((d) => pos[0] >= d.workArea.x && pos[1] >= d.workArea.y
    && pos[0] < d.workArea.x + d.workArea.width - 80 && pos[1] < d.workArea.y + d.workArea.height - 40) ? { x: pos[0], y: pos[1] } : {};
  botWin = new BrowserWindow({
    ...at, width: Math.floor(bw * zoom), height: Math.floor(bh * zoom), useContentSize: true, resizable: false, frame: false, backgroundColor: '#11151B',
    show: false, minimizable: false, maximizable: false, alwaysOnTop: true, title: 'openDC Bots', icon: path.join(__dirname, 'ui', 'assets', 'icon.png'),
    webPreferences: { zoomFactor: zoom, preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  botWin.setAlwaysOnTop(true, 'screen-saver');
  // on top (over the game) only while in use: another window clicked, it goes behind (user 2026-12-09: "a janela do
  // bot, da para deixar ela por atras das outras janelas"); opened again from the overlay it comes back on top
  botWin.on('blur', () => { if (botWin && !botWin.isDestroyed()) botWin.setAlwaysOnTop(false); });
  botWin.on('focus', () => { if (botWin && !botWin.isDestroyed()) botWin.setAlwaysOnTop(true, 'screen-saver'); });
  botWin.loadFile(path.join(__dirname, 'ui', 'index.html'), { hash });
  botWin.once('ready-to-show', () => { botWin.show(); botWin.focus(); });
  botWin.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  botWin.on('closed', () => { botWin = null; });
  botWin.on('moved', () => { if (botWin && !botWin.isDestroyed()) C.saveConfig({ botWinPos: botWin.getPosition() }); });
}

function createWindow() {
  const zoom = fitZoom();
  C.log(`window: zoom ${zoom.toFixed(2)} (work area ${JSON.stringify(screen.getPrimaryDisplay().workAreaSize)}, scale ${screen.getPrimaryDisplay().scaleFactor})`);
  Menu.setApplicationMenu(null);   // no Ctrl+/- zoom, no menu accelerators
  win = new BrowserWindow({
    width: Math.floor(1100 * zoom), height: Math.floor(680 * zoom), useContentSize: true, resizable: false, frame: false, backgroundColor: '#07090C', show: false,
    title: 'openDC Launcher', icon: path.join(__dirname, 'ui', 'assets', 'icon.png'),
    webPreferences: { zoomFactor: zoom, preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.loadFile(path.join(__dirname, 'ui', 'index.html'));
  win.once('ready-to-show', () => win.show());
  win.webContents.setWindowOpenHandler(({ url }) => { if (/^https:\/\//.test(url)) shell.openExternal(url); return { action: 'deny' }; });
  win.on('close', (e) => { if (!quitting) { e.preventDefault(); quitAll(); } });
  C.bus.on('game', onGameEvent);
  G.adopt(gameClosed).catch(() => {});
}

app.on('second-instance', showWindow);
app.whenReady().then(async () => {
  C.initConfig(app.getPath('userData'));
  if (!C.config().lang) {
    // first start: the system's language when the launcher has it (pt / ru), otherwise English
    const sys = String((app.getPreferredSystemLanguages && app.getPreferredSystemLanguages()[0]) || app.getLocale() || '').toLowerCase();
    const lang = sys.startsWith('pt') ? 'pt' : sys.startsWith('ru') ? 'ru' : 'en';
    C.saveConfig({ lang });
    C.log(`language: ${lang} (system: ${sys || 'unknown'})`);
  }
  C.setSevenZip(res('bin', '7zz'));
  A.setHelper(res('helper', 'odc_helper.py'));
  M.setPaths(res('helper', 'odc_mods.py'), path.join(__dirname, 'mods'));
  // other computers on the network can find this one's server (Settings > Server > Find servers): answered by the
  // Membros relay (helper/odc_relay.py, the server's Python: let in by the firewall), else by this launcher itself
  const lanInfo = () => {
    const cfg = C.config(), e = S.emuConfig();
    // a launcher set to play on another computer has no server to offer; one whose server is off says so (the list
    // shows it greyed: "turn the server on there")
    if (cfg.serverMode === 'remote' || !I.installed()) return null;
    return { odc: 1, name: os.hostname(), client: cfg.client || '', port: e ? e.authPort : 0, version: app.getVersion(), running: !!(e && S.serverRunning()) };
  };
  // Membros: other computers' launchers play here (host), or this one plays on another computer ("Outro IP")
  MB.startHost({
    relay: () => (I.installed() && fs.existsSync(C.P().pyExe) ? { python: C.P().pyExe, script: res('helper', 'odc_relay.py') } : null),
    lan: lanInfo,
    onRelay: (ok) => { if (ok) LAN.stopResponder(); else LAN.startResponder(lanInfo); },
    enabled: () => C.config().serverMode !== 'remote' && I.installed(),
    info: () => { let bots = false; try { bots = M.botsGet().values.enabled === 1; } catch { bots = false; }
      return { host: os.hostname(), client: C.config().client, bots, version: app.getVersion(), server: S.serverRunning() }; },
    helper: (cmd, args) => A.localHelper(cmd, args),
    control: async (line) => (S.serverRunning() ? S.control(line) : { ok: false, text: 'server_off' }),
    create: (id, pw) => A.localHelper('create', { id, password: pw, gm: false }),
    importData: (data, opts) => A.localHelper('import', Object.assign({ data }, opts)),
  });
  MB.startRemote(app.getVersion());
  // a computer asking to join, a request: a card on the host (and the Membros badge)
  C.bus.on('memberNotice', (n) => notice(n.kind, { name: n.name, id: n.id || '', ip: n.ip || '' }));
  // the host closed its server / the connection was lost while playing there: the launcher comes over the game with
  // the notice; its OK closes the game (hostLostOk)
  C.bus.on('hostLost', (d) => {
    const game = G.gameRunning() || G.gameLaunching();
    if (game && win && !win.isDestroyed()) { showWindow(); win.setAlwaysOnTop(true, 'screen-saver'); win.focus(); }
    send('hostLost', Object.assign({ game }, d));
  });
  firstDisplay();
  await M.refresh().catch(() => {});        // a mod of an older rev: noted (Mods offers the update)
  createWindow();
  // the bots tab over the game (backend/overlay.js): a bot clicked there opens its window here
  OV.init({ helper: res('helper', 'odc_overlay.py'), ipcMain,
    mainFocused: () => !!((win && win.isFocused()) || (botWin && !botWin.isDestroyed() && botWin.isFocused())),
    onPick: (name, botCid, view) => openBotWindow(name, botCid, view) });
});
app.on('window-all-closed', () => {});
