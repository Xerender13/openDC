'use strict';
// The bots tab over the game (Windows; user 2026-12-06): while the game is open, the bots are on (Mods > Bots) and a
// character of the player is in the game, a small arrow sits on the game window's left side; it opens a list of the
// party's bots, and a bot opens its window in the launcher (the bots menu, live: the swaps go through the server's
// control port, "bottrade", because the server holds the player's character while it plays).
// Where the game window is: helper/odc_overlay.py (Win32, a JSON line when it moves); the party: "who" and
// "bottrade party NAME" on the control port every 2 s.
const path = require('path');
const { BrowserWindow, screen } = require('electron');
const C = require('./core');
const S = require('./server');
const MB = require('./members');
// "Outro IP" (members.js): the party, the orders and the bots' state come from the host's server
const ctl = (line) => (MB.remoteOn() ? MB.rcontrol(line) : S.control(line));
const running = () => (MB.remoteOn() ? MB.active() : S.serverRunning());

// the open list's own size before the page reports it (ov:size): ui/overlay.html #panel 300 px + border, rows 58 + 6
const TAB = { w: 34, h: 96 }, PANEL = { w: 302, row: 64, head: 54 };
let ow = null, tracker = null, rect = null, poll = null, opts = null;
const st = { name: null, party: [], open: false, off: null, off0: 0, h: 0, size: null, formation: 'padrao' };
const FORMATIONS = ['padrao', 'fila', 'lado', 'escolta', 'diagonal'];
// the tab's height on the game's left side (0 top .. 1 bottom): dragged up / down, kept in the launcher's settings
const off = () => (st.off != null ? st.off : (typeof C.config().ovOff === 'number' ? C.config().ovOff : 0.3));

// on while the bots are on and their "arrow over the game" setting is not off (Mods > Bots > gear: bots.overlay)
// the systems with a game-window tracker (helper/odc_overlay.py): Windows (Win32) and Linux (X11 / XWayland)
const OVERLAY_OS = process.platform === 'win32' || process.platform === 'linux';

function botsOn() {
  if (MB.remoteOn()) return MB.remoteState().bots && String((C.config().bots || {}).overlay == null ? '1' : C.config().bots.overlay) !== '0';
  try {
    const ini = C.iniRead(S.emuIni());
    return String(ini['bots.enabled'] || '0').trim() === '1' && String(ini['bots.overlay'] == null ? '1' : ini['bots.overlay']).trim() !== '0';
  } catch { return false; }
}

function place() {
  if (!ow || ow.isDestroyed()) return;
  const show = rect && !rect.none && !rect.min && st.name && (rect.fg || ow.isFocused() || (opts.mainFocused && opts.mainFocused()));
  // why it is shown or not, once a change (launcher.log; user 2026-12-28 21:35: found and the runner known, still not seen)
  const why = show ? `shown at ${rect.x},${rect.y} ${rect.w}x${rect.h}` : !rect || rect.none ? 'hidden: no game window'
    : rect.min ? 'hidden: the game is minimized' : !st.name ? 'hidden: no runner' : 'hidden: the game is not in front';
  if (why !== place.last) { place.last = why; C.log('overlay:', why); }
  if (!show) { if (ow.isVisible()) ow.hide(); return; }
  let r = { x: rect.x, y: rect.y, width: rect.w, height: rect.h };
  if (process.platform === 'win32' && screen.screenToDipRect) r = screen.screenToDipRect(null, r);
  else if (process.platform === 'linux') {   // X11 root pixels (odc_overlay.py main_x11) -> Electron's DIP
    const k = (screen.getPrimaryDisplay().scaleFactor) || 1;
    r = { x: r.x / k, y: r.y / k, width: r.width / k, height: r.height / k };
  }
  const n = Math.max(1, st.party.length);
  // open: the page says how much room the list and its menus take (ov:size), else the list alone
  // never narrower than the list itself (user 2026-12-06 17:06: the open list stayed at the tab's width, cut)
  const w = st.open ? Math.min(r.width, Math.max(PANEL.w, (st.size && st.size.w) || 0)) : TAB.w;
  const h = st.open ? Math.min(r.height - 20, Math.max(PANEL.head + n * PANEL.row + 12, (st.size && st.size.h) || 0)) : TAB.h;
  st.h = r.height;
  const top = r.y + Math.max(0, Math.min(1, off())) * Math.max(0, r.height - TAB.h);     // the tab's spot
  const y = Math.max(r.y + 10, Math.min(top, r.y + r.height - h - 10));                 // the list: still on the game
  const want = { x: Math.round(r.x), y: Math.round(y), width: Math.round(w), height: Math.round(h) };
  ow.setBounds(want);
  const got = ow.getBounds();
  if (got.width !== want.width || got.height !== want.height) ow.setSize(want.width, want.height);   // Windows refused it once
  if (!ow.isVisible()) ow.showInactive();
  ow.setAlwaysOnTop(true, 'screen-saver');
}

function push() { if (ow && !ow.isDestroyed()) ow.webContents.send('ov:state', { name: st.name, party: st.party, open: st.open, formation: st.formation,
  maxH: st.h ? Math.max(200, st.h - 40) : 0, lang: C.config().lang || 'pt' }); }

let refreshing = false;
// why the tab is (not) shown, logged when it changes (launcher.log; user 2026-12-28 21:22: no tab on the Linux one)
let lastWhy = '';
function why(w) { if (w !== lastWhy) { lastWhy = w; C.log('overlay:', w); } }
async function refreshParty() {
  if (!running() || !botsOn()) {
    why(!running() ? (MB.remoteOn() ? `host not ready (${MB.remoteState().status})` : 'server off') : 'bots off');
    st.name = null; st.party = []; push(); place(); return;
  }
  if (refreshing) return;               // one at a time (the poll runs every second; a slow answer piled them up)
  refreshing = true;
  try {
    // a failed answer (null) keeps what is shown: an empty one made the list blink "Nenhum bot na sua party"
    const ask = async (line) => { try { const r = await ctl(line); return r.ok ? r.text : null; } catch { return null; } };
    const w = await ask('who');
    if (w == null) { st.langSent = null; return; }     // the server gone (a restart forgets botctl lang)
    // this computer's runner: with members on the network, the first one played from here (who: its address; the
    // host answers a member with its own runners only)
    const here = MB.remoteOn() ? null : MB.myAddresses();
    const who = MB.parseWho(w);
    const name = (who.find((p) => !here || here.has(p.ip)) || {}).name
      || (who.length ? null : w.split('\n').slice(1).map((x) => x.trim().split(/\s+/)[0]).filter(Boolean)[0] || null);
    // built aside and set at the end: a push() while this waited (the tab clicked) showed an empty party until the
    // next poll (user 2026-12-06)
    const party = [], nitro = {};
    let formation = st.formation;
    if (name) {
      const text = await ask('botctl party ' + name);
      if (text == null) return;
      for (const l of text.split('\n')) {
        if (l.startsWith('#formation\t')) {
          // the server's party forgets it (a restart, a new party): the one chosen last (launcher config) again
          const mine = C.config().ovFormation;
          formation = l.split('\t')[1];
          if (FORMATIONS.includes(mine) && mine !== formation) { await ask(`botctl formation ${name} ${mine}`); formation = mine; }
          continue;
        }
        const [cid, bname, level, avatar, side, car, grade, mode, status, ng, ns, nl, nr, nmph] = l.split('\t');
        // its booster (the small bar under the level): kept apart from the party, so its change every second does
        // not draw the whole list again (ov:nitro; the page moves the bars itself between two polls)
        // + its speed now in mph (null: not drawn anywhere), shown beside the bar (user 2026-12-13 19:18)
        if (cid && ng != null && ng !== '') nitro[cid] = [Number(ng) || 0, ns || 'ready', Number(nl) || 3.5, Number(nr) || 70,
          nmph == null || nmph === '' || nmph === 'none' ? null : Number(nmph)];
        if (cid && bname) {
          party.push({ cid: Number(cid), name: bname, level: Number(level) || 1, avatar: Number(avatar) || 1, side: side === 'roo' ? 'roo' : 'omd',
            car: car || '', grade: Number(grade) || 1, mode: ['stay', 'farm'].includes(mode) ? mode : 'follow', status: status || '' });
        }
      }
    }
    why(name ? 'runner ' + name : 'no runner of this computer in the game');
    // his bots' chat lines in the launcher's language (botctl lang; user 2026-12-29 11:03), again after a change
    const lang = C.config().lang || 'pt';
    if (name && /^[^\s]+$/.test(name) && st.langSent !== name + ' ' + lang) {
      if (await ask(`botctl lang ${name} ${lang}`) != null) st.langSent = name + ' ' + lang;
    }
    const changed = name !== st.name || formation !== st.formation || JSON.stringify(party) !== JSON.stringify(st.party);
    st.name = name; st.party = party; st.formation = formation;
    if (changed) push();                // the page draws again only when something changed
    if (ow && !ow.isDestroyed()) ow.webContents.send('ov:nitro', nitro);
    place();
  } finally { refreshing = false; }
}

function startTracker() {
  if (tracker || !OVERLAY_OS) return;
  const p = C.P();
  const cp = require('child_process');
  tracker = cp.spawn(p.pyExe, ['-I', opts.helper], { windowsHide: true, stdio: [process.platform === 'linux' ? 'pipe' : 'ignore', 'pipe', 'ignore'],
    env: Object.assign({}, process.env, { ODC_LAUNCHER_PID: String(process.pid) }) });   // its own windows count as in front (Linux)
  let buf = '';
  tracker.stdout.on('data', (d) => {
    buf += d;
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      let j = null;
      try { j = JSON.parse(line); } catch { /* not ours */ }
      if (j && j.debug) {
        C.log('overlay:', line);
        // made override-redirect while it was shown: it counts at the next map
        if (j.debug === 'tab unmanaged' && ow && !ow.isDestroyed() && ow.isVisible()) { ow.hide(); place(); }
        continue;
      }       // the tracker's own report (no game window: what it saw)
      if (j) { if (!!j.none !== !!(rect && rect.none) || !rect) C.log('overlay: game window', j.none ? 'not found' + (j.os ? ' (' + j.os + ')' : '') : 'found'); rect = j; place(); }
    }
  });
  tracker.on('exit', () => { tracker = null; rect = null; place(); });
  // Linux: the tab's X window made override-redirect by the tracker, so a fullscreen game does not cover it (user
  // 2026-12-28 21:51); sent while the tab is not shown yet (the window manager reads it when the window is mapped)
  if (process.platform === 'linux' && tracker.stdin && ow && !ow.isDestroyed()) {
    try {
      const h = ow.getNativeWindowHandle();
      const xid = h.length >= 8 ? Number(h.readBigUInt64LE(0)) : h.readUInt32LE(0);
      if (ow.isVisible()) ow.hide();
      tracker.stdin.write(JSON.stringify({ unmanage: xid }) + '\n');
    } catch (e) { C.log('overlay: tab window id:', e.message); }
  }
}

function makeWindow() {
  if (ow && !ow.isDestroyed()) return;
  ow = new BrowserWindow({
    width: TAB.w, height: TAB.h, frame: false, transparent: true, resizable: true, thickFrame: false,   // resizable: our setBounds must always take (no edges to drag: thickFrame off)
    movable: false, minimizable: false,
    maximizable: false, skipTaskbar: true, alwaysOnTop: true, show: false, hasShadow: false, focusable: true,
    webPreferences: { preload: path.join(__dirname, '..', 'overlay_preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  ow.loadFile(path.join(__dirname, '..', 'ui', 'overlay.html'));
  ow.webContents.on('did-finish-load', push);
  ow.on('blur', () => setTimeout(place, 50));
}

// the game opened / closed (core bus 'game')
function onGame(g) {
  if (g.running && OVERLAY_OS) {
    makeWindow(); startTracker();
    if (!poll) {
      // every 2 s; every second with bots in the party (their steps in the slot, their booster bars)
      let k = 0;
      poll = setInterval(() => { k++; if (k % 2 === 0 || st.party.length) refreshParty().catch(() => {}); }, 1000);
      refreshParty().catch(() => {});
    }
  } else {
    if (poll) { clearInterval(poll); poll = null; }
    if (tracker) { try { tracker.kill(); } catch { /* gone */ } tracker = null; }
    rect = null; st.open = false;
    if (ow && !ow.isDestroyed()) ow.hide();
  }
}

function init(o) {
  opts = o;   // { helper: path of odc_overlay.py, ipcMain, onPick(name, botCid), mainFocused() }
  o.ipcMain.on('ov:toggle', () => { st.open = !st.open; if (!st.open) st.size = null; push(); place(); });
  // dragging the tab: the pointer's move (screen DIP) since the press
  o.ipcMain.on('ov:dragStart', () => { st.off0 = off(); });
  o.ipcMain.on('ov:drag', (_e, dy) => {
    if (!st.h) return;
    st.off = Math.max(0, Math.min(1, st.off0 + Number(dy || 0) / Math.max(1, st.h - TAB.h)));
    place();
  });
  o.ipcMain.on('ov:dragEnd', () => { if (st.off != null) C.saveConfig({ ovOff: Math.round(st.off * 1000) / 1000 }); });
  o.ipcMain.on('ov:pick', (_e, cid) => { st.open = false; push(); place(); if (st.name) o.onPick(st.name, Number(cid)); });
  o.ipcMain.on('ov:inv', (_e, cid) => { if (st.name) o.onPick(st.name, Number(cid), 'inv'); });
  o.ipcMain.on('ov:size', (_e, sz) => { st.size = sz && sz.w ? { w: Math.ceil(sz.w), h: Math.ceil(sz.h) } : null; place(); });
  // the menu of a bot (botctl on the control port): its garage, quick car change, stay / follow, leave the party
  const BOT = /^\d+$/;
  // the deliveries his bots can farm (botctl jobs NAME: TableIdx, city, station, title, gold s, ..., lock), read each
  // time the farm panel opens: only those his story opened (the delivery sticker, the stations reached; 2026-12-13
  // 20:11 "no script tambem e para limitar a cidade"), so the other cities and stations do not show
  o.ipcMain.handle('ov:jobs', async () => {
    let jobs = [];
    try {
      const r = await ctl('botctl jobs' + (st.name && /^[^\s]+$/.test(st.name) ? ' ' + st.name : ''));
      jobs = r.ok ? r.text.split('\n').filter(Boolean).map((l) => { const f = l.split('\t');
        return { idx: Number(f[0]), city: Number(f[1]), station: f[2], title: f[3], gold: Number(f[4]), lock: f[8] || '' }; }) : [];
    } catch { jobs = []; }
    const open = jobs.filter((j) => !j.lock);
    return { ok: true, value: open, locked: jobs.length > 0 && !open.length ? (jobs.some((j) => j.lock === 'no_sticker') ? 'no_sticker' : 'station_locked') : '' };
  });
  // Farm > Corrida: the Battle Zone rooms this bot may open (the section rule: its level and car V) and their rewards
  // (botctl rooms BOTCID NAME; user 2026-12-28 19:02)
  o.ipcMain.handle('ov:rooms', async (_e, cid) => {
    if (!BOT.test(String(cid))) return { ok: false };
    try {
      const r = await ctl(`botctl rooms ${cid}` + (st.name && /^[^\s]+$/.test(st.name) ? ' ' + st.name : ''));
      return r.ok ? { ok: true, value: JSON.parse(r.text) } : { ok: false };
    } catch { return { ok: false }; }
  });
  o.ipcMain.handle('ov:formation', async (_e, key) => {
    if (!st.name || !FORMATIONS.includes(key)) return { ok: false, text: 'bad' };
    let r;
    try { r = await ctl(`botctl formation ${st.name} ${key}`); } catch (e) { r = { ok: false, text: e.message }; }
    if (r.ok) { st.formation = key; C.saveConfig({ ovFormation: key }); push(); }
    return r;
  });
  o.ipcMain.handle('ov:bot', async (_e, what, cid, arg) => {
    if (!st.name || !BOT.test(String(cid)) || !['garage', 'swap', 'mode', 'leave', 'farm'].includes(what)) return { ok: false, text: 'bad' };
    if (what === 'farm' && !/^(ta \d+|(race|raceteam)( [A-Za-z0-9_]{1,20})?|rush|huv|stop)$/.test(String(arg))) return { ok: false, text: 'bad' };
    if (what === 'swap' && !BOT.test(String(arg))) return { ok: false, text: 'bad' };
    if (what === 'mode' && !['follow', 'stay'].includes(arg)) return { ok: false, text: 'bad' };
    const line = ['botctl', what, st.name, String(cid)].concat(arg != null && what !== 'garage' && what !== 'leave' ? [String(arg)] : []).join(' ');
    let r;
    try { r = await ctl(line); } catch (e) { r = { ok: false, text: e.message }; }
    if (what !== 'garage') refreshParty().catch(() => {});
    return r;
  });
  C.bus.on('game', onGame);
}

function stop() { onGame({ running: false }); if (ow && !ow.isDestroyed()) ow.destroy(); ow = null; }

module.exports = { init, stop };
