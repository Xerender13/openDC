'use strict';
// Mods: optional changes to the game tables, applied to the client and the server together, with a backup of the
// original files so turning a mod off puts everything back. The table work is helper/odc_mods.py (portable Python).
//
//   rice_shop: Enhanced Rice's car list (V, required level, prices per V, coupons, dealership order) on the openDC
//              cars that both have (2016 client). Its reference tables are in app/mods/rice_shop/.
//
// Backups: runtime/mods/<id>/backup/{client,server}/<file>. An openDC update brings the server tables back from
// GitHub and a client update brings a new Init.agt: afterUpdate() keeps the new files as the new originals and
// applies the mod again.
const fs = require('fs');
const path = require('path');
const C = require('./core');
const S = require('./server');
const G = require('./game');
const { P, log } = C;

// rev: raised when a mod changes what it writes; an enabled mod of an older rev is applied again at start (refresh)
//   rice_shop 2: a dealership car is bought at its V tab (server rows below it get Capacity 0)
//   rice_shop 3: every openDC car with a model is in the dealership and sold
//   rice_shop 4: the special cars only openDC has priced like Rice's (mods/rice_shop/especiais.tsv)
//   rice_shop 5: the cars openDC hides (Support 0: only the wheels show) stay hidden
//   rice_shop 6: openDC's V9 cars priced like Rice's; the whole dealership in order (V, price; specials last by kind)
//   rice_shop 7: openDC's coupon book kept, coupon cars at its V; gotcha restriction (Req Cond) off, small cars kept
// version: shown in Mods (user 2026-12-07: "ambos mods tem versoes e tem como verificar se tem algum update"); a new rev
// shows "update available" and an Update button (update()); no longer applied by itself at start
const MODS = [{ id: 'rice_shop', clients: ['2016'], rev: 7, version: '1.0' }];
const revOf = (id) => ((C.config().modsRev || {})[id]) || 1;
function setRev(id) { const m = MODS.find((x) => x.id === id); C.saveConfig({ modsRev: Object.assign({}, C.config().modsRev || {}, { [id]: m.rev }) }); }
let helperPath = null;
let refsRoot = null;
function setPaths(helper, mods) { helperPath = helper; refsRoot = mods; }

const enabled = (id) => !!((C.config().mods || {})[id]);
function setEnabled(id, on) { C.saveConfig({ mods: Object.assign({}, C.config().mods || {}, { [id]: on }) }); }

function serverInit() {
  const p = P();
  const cand = [path.join(p.emu, 'server_data_2016', 'Init'), path.join(p.emu, 'server_data', 'Init')];
  return C.config().client === '2016' ? cand[0] : cand[1];
}
const backupDir = (id) => path.join(P().rt, 'mods', id, 'backup');

async function helper(req) {
  const p = P();
  if (!fs.existsSync(p.pyExe)) throw new Error('install the game first');
  const r = await C.run(p.pyExe, ['-I', helperPath], { input: JSON.stringify(req) });
  let out;
  try { out = JSON.parse(r.out); } catch { throw new Error((r.err || r.out || 'mods helper failed').trim().split('\n').pop()); }
  if (!out.ok) throw new Error(out.error || 'mods helper failed');
  return out;
}

const request = (id, extra) => Object.assign({ cmd: id, client: P().client, server_init: serverInit(), refs: path.join(refsRoot, id) }, extra || {});

// which side a file is on, and its backup path
function sideOf(file) {
  const p = P();
  return file.startsWith(p.client + path.sep) ? 'client' : 'server';
}
function backupPath(id, file) {
  const p = P();
  const side = sideOf(file);
  const rel = path.relative(side === 'client' ? p.client : serverInit(), file);
  return path.join(backupDir(id), side, rel);
}

// copy the current files as the originals (only the sides asked; never over an existing backup unless fresh = true)
async function backup(id, sides, fresh) {
  const { files } = await helper(Object.assign(request(id), { cmd: 'targets' }));
  for (const f of files) {
    if (!sides.includes(sideOf(f))) continue;
    const b = backupPath(id, f);
    if (fs.existsSync(b) && !fresh) continue;
    fs.mkdirSync(path.dirname(b), { recursive: true });
    fs.copyFileSync(f, b);
  }
}

function restore(id) { const n = restoreFiles(id); C.rmrf(backupDir(id)); return n; }

function restoreFiles(id) {
  const root = backupDir(id);
  const p = P();
  let n = 0;
  for (const side of ['client', 'server']) {
    const base = path.join(root, side);
    if (!fs.existsSync(base)) continue;
    const walk = (dir) => {
      for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, e.name);
        if (e.isDirectory()) { walk(full); continue; }
        const dest = path.join(side === 'client' ? p.client : serverInit(), path.relative(base, full));
        fs.mkdirSync(path.dirname(dest), { recursive: true });
        fs.copyFileSync(full, dest + '.tmp');
        fs.renameSync(dest + '.tmp', dest);
        n++;
      }
    };
    walk(base);
  }
  return n;
}

// stop the server while the tables change (it reads them at start), and start it again after
async function withServerOff(fn) {
  if (await G.clientRunning()) throw new Error('close the game first');
  const wasOn = S.serverRunning();
  if (wasOn) await S.stopServer();
  try { return await fn(); } finally { if (wasOn) await S.startServer().catch((e) => log('mods: server start:', e.message)); }
}


async function preview(id) {
  return helper(request(id, { test: true }));
}

async function enable(id) {
  if (id === 'bots') return botsSet(true);
  const m = MODS.find((x) => x.id === id);
  if (!m) throw new Error('unknown mod');
  if (!m.clients.includes(C.config().client)) throw new Error('mod_client');
  return withServerOff(async () => {
    await backup(id, ['client', 'server'], false);
    const r = await helper(request(id));
    setEnabled(id, true);
    setRev(id);
    setVer(id, m.version);
    log(`mods: ${id} on`, JSON.stringify(r.client), `(${r.written.length} files)`);
    return r;
  });
}

async function disable(id) {
  if (id === 'bots') return botsSet(false);
  return withServerOff(async () => {
    const n = restore(id);
    setEnabled(id, false);
    log(`mods: ${id} off, ${n} files restored`);
    return { restored: n };
  });
}

// after an openDC update (side 'server') or a client update (side 'client'): the new files are the new originals
async function afterUpdate(side) {
  if (side === 'server' && botsPacked() && C.config().botsFiles) {     // the bots' files again over the new openDC
    try { botsInstall(true); log('bots: files in again after the openDC update'); } catch (e) { log('bots: after the update:', e.message); }
  }
  for (const m of MODS) {
    if (!enabled(m.id) || !m.clients.includes(C.config().client)) continue;
    try {
      await backup(m.id, [side], true);
      const r = await helper(request(m.id));
      log(`mods: ${m.id} applied again after the ${side} update`, JSON.stringify(r[side === 'client' ? 'client' : 'server']));
    } catch (e) { log(`mods: ${m.id} after the ${side} update:`, e.message); }
  }
}

// at start: an enabled mod of an older rev is only noted; Mods shows "update available" and the Update button (update())
async function refresh() {
  // the bots on: this launcher's bot files (maybe newer) into the server before it starts
  if (botsPacked() && C.config().botsFiles && fs.existsSync(path.join(P().emu, 'dcemu'))) {
    try { botsInstall(); } catch (e) { log('bots: files at start:', e.message); }
  }
  for (const m of MODS) {
    if (enabled(m.id) && m.clients.includes(C.config().client) && revOf(m.id) < m.rev) {
      log(`mods: ${m.id}: update ${m.version} (rev ${m.rev}) available, applied rev ${revOf(m.id)}`);
    }
  }
}

// ---------- bots: the simulated drivers (emulator.ini [bots]; the emulator's game/bots*.py) ----------
// Not a table mod: on / off is [bots] enabled, the gear edits the other [bots] keys. The values are kept in the
// launcher's config and written into emulator.ini before every server start (server.applyBots). Turning them on makes
// the bot characters first (python -m tools.bots create: only the missing ones; the server may run). BOT_KEYS: the
// keys and their defaults (the emulator's own, dcemu/__main__.py).
const BOT_KEYS = {
  enabled: 0, chat: 1, answer: 180, chatter_min: 120, chatter_max: 300, suggest: 300, race: 1, race_exp: 100, race_mito: 1000,
  race_minutes: 5, auction: 1, auction_stock: 100, auction_min: 30, auction_max: 60, auction_cars: 20, auction_drift: 12,
  drift_coin: 1500, city: 1, dome_bots: 50, dome_driving: 70, dome_leave: 5, dome_come: 60, city_driving: 75,
  neo_bots: 20, neo_chance: 35, mission_min: 120, mission_max: 480, zone: 1, zone_rooms_min: 3, zone_rooms: 6,
  zone_every_min: 45, zone_every_max: 120, zone_open: 180, zone_join_min: 10, zone_join_max: 30, zone_team: 25,
  zone_crew: 20, zone_race_min: 120, zone_race_max: 300, shop_cars: 1, overlay: 1, zone_fill: 1, zone_fill_min: 3, zone_fill_max: 10, zone_players: 1, city_racers: 50,
};

function botsGet() {
  const ini = fs.existsSync(S.emuIni()) ? C.iniRead(S.emuIni()) : {};
  const mine = C.config().bots || {};
  const out = {};
  for (const [k, d] of Object.entries(BOT_KEYS)) {
    const v = k in mine ? mine[k] : ini['bots.' + k];
    const n = parseInt(v, 10);
    out[k] = Number.isFinite(n) ? n : d;
  }
  return { values: out, defaults: BOT_KEYS, supported: C.config().client === '2016' };
}

// save (only known keys, whole numbers 0..100000), write emulator.ini and restart the server so they count; with the
// game open the server is not restarted (that would disconnect it): they count from its next start
async function botsSave(vals) {
  const clean = {};
  for (const [k, v] of Object.entries(vals || {})) {
    if (!(k in BOT_KEYS)) continue;
    const n = parseInt(v, 10);
    if (Number.isFinite(n)) clean[k] = Math.max(0, Math.min(100000, n));
  }
  C.saveConfig({ bots: Object.assign({}, C.config().bots || {}, clean) });
  S.applyBots();
  log('bots: settings', JSON.stringify(clean));
  if (await G.clientRunning()) return { restarted: false, later: S.serverRunning() };
  if (!S.serverRunning()) return { restarted: false, later: false };
  await S.stopServer();
  await S.startServer();
  return { restarted: true };
}

// ---- the bots' files come with the launcher (app/mods/bots: manifest.json, files/, ini_bots.txt; user 2026-12-28: "o mod
// vem com o launcher porem sem ativado, quando ativa ele entra no servidor, quando desativa sai do servidor"). On: the
// files go into Emulator/ (the ones they replace kept in runtime/mods/bots/backup/), the ini gets a [bots] section if it
// has none. Off: the replaced files back, the added ones removed. The bot characters stay in the database (as on
// Windows: they come back as they were when it is on again). After an openDC update the files go in again.
const botsDir = () => path.join(refsRoot, 'bots');
const botsBackup = () => path.join(P().rt, 'mods', 'bots', 'backup');
function botsManifest() {
  try { return JSON.parse(fs.readFileSync(path.join(botsDir(), 'manifest.json'), 'utf8')); } catch { return null; }
}
const botsPacked = () => !!botsManifest();
const botsIn = () => fs.existsSync(path.join(P().emu, 'dcemu', 'native', 'game', 'botfarm.py'));

// a copy that can be written over later: the launcher's own files are read-only (the AppImage; user 2026-12-28 22:37
// "EACCES: permission denied, copyfile ... -> Emulator/dcemu/__main__.py": an earlier copy kept the 0444 mode)
function put(src, dst) {
  try { if (fs.existsSync(dst)) fs.chmodSync(dst, 0o644); } catch { /* not ours to change: the copy says so */ }
  fs.copyFileSync(src, dst);
  try { fs.chmodSync(dst, 0o644); } catch { /* Windows: no modes */ }
}

// fresh: after an openDC update the files there are openDC's new ones (the backups made again from them); else a file
// already backed up or added by the bots is the bots' own (an older launcher's) and is only written over
function botsInstall(fresh) {
  const m = botsManifest();
  if (!m) return 0;
  const p = P();
  const mine = new Set(C.config().botsAdded || []);
  const added = [];
  for (const rel of m.files) {
    const dst = path.join(p.emu, rel);
    const src = path.join(botsDir(), 'files', rel);
    const bak = path.join(botsBackup(), rel);
    if (fs.existsSync(dst)) {
      const ours = !fresh && (fs.existsSync(bak) || mine.has(rel));
      if (!ours && !fs.readFileSync(dst).equals(fs.readFileSync(src))) {    // openDC's own file: kept to put back
        fs.mkdirSync(path.dirname(bak), { recursive: true });
        put(dst, bak);
      }
      if (!ours && fresh && (m.new || []).includes(rel)) added.push(rel);
    } else added.push(rel);
    fs.mkdirSync(path.dirname(dst), { recursive: true });
    put(src, dst);
  }
  const prev = C.config().botsAdded || [];
  C.saveConfig({ botsFiles: true, botsAdded: Array.from(new Set(prev.concat(added))) });
  const ini = S.emuIni();
  if (fs.existsSync(ini) && !/^\[bots\]\s*$/m.test(fs.readFileSync(ini, 'utf8'))) {
    fs.appendFileSync(ini, '\n' + fs.readFileSync(path.join(botsDir(), 'ini_bots.txt'), 'utf8'));
  }
  log(`bots: ${m.files.length} files into the server (${added.length} new)`);
  return m.files.length;
}

function botsUninstall() {
  const m = botsManifest();
  if (!m) return 0;
  const p = P();
  let n = 0;
  for (const rel of m.files) {
    const dst = path.join(p.emu, rel);
    const bak = path.join(botsBackup(), rel);
    if (fs.existsSync(bak)) { put(bak, dst); fs.rmSync(bak, { force: true }); n++; }
    else if ((C.config().botsAdded || []).includes(rel) || (m.new || []).includes(rel)) { fs.rmSync(dst, { force: true }); n++; }
  }
  C.saveConfig({ botsFiles: false, botsAdded: [] });
  log(`bots: ${n} files out of the server`);
  return n;
}

async function botsSet(on) {
  if (C.config().client !== '2016') throw new Error('mod_client');
  if (await G.clientRunning()) throw new Error('close the game first');
  let made = null;
  if (!on && botsPacked()) {                       // off: [bots] enabled = 0, then the files out (server stopped)
    C.saveConfig({ bots: Object.assign({}, C.config().bots || {}, { enabled: 0 }) });
    S.applyBots();
    await withServerOff(async () => botsUninstall());
    return { restarted: S.serverRunning(), made: null };
  }
  if (on && botsPacked()) await withServerOff(async () => botsInstall());
  if (on) {
    const p = P();
    const r = await C.run(p.pyExe, ['-m', 'tools.bots', 'create'], { cwd: p.emu });
    if (r.code !== 0) throw new Error('bots: ' + (r.err || r.out || '').trim().split('\n').pop());
    made = (r.out || '').trim().split('\n').pop();
    log('bots: create:', made);
    const bd = botsData();
    C.saveConfig({ botsRev: bd.rev, botsVer: bd.version });
  }
  const res = await botsSave({ enabled: on ? 1 : 0 });
  return Object.assign(res, { made });
}

// the bots mod's version and rev: the emulator's dcemu/data/bots.json ("version", "rev"); the rev applied (bots made
// from it) is the launcher's config botsRev
function botsData() {
  try {
    const own = path.join(P().emu, 'dcemu', 'data', 'bots.json');
    const packed = path.join(botsDir(), 'files', 'dcemu', 'data', 'bots.json');
    const d = JSON.parse(fs.readFileSync(fs.existsSync(own) ? own : packed, 'utf8'));
    return { version: String(d.version || '0.1 beta'), rev: Number(d.rev) || 1 };
  } catch { return { version: '0.1 beta', rev: 1 }; }
}
const verOf = (id) => ((C.config().modsVer || {})[id]) || null;
function setVer(id, v) { C.saveConfig({ modsVer: Object.assign({}, C.config().modsVer || {}, { [id]: v }) }); }

function list() {
  const cl = C.config().client;
  const out = MODS.map((m) => {
    const on = enabled(m.id);
    const update = on && revOf(m.id) < m.rev;
    return { id: m.id, enabled: on, supported: m.clients.includes(cl), version: m.version,
      installed: on ? (verOf(m.id) || (update ? 'rev ' + revOf(m.id) : m.version)) : null, update };
  });
  const bd = botsData();
  const bon = botsGet().values.enabled === 1 && (!botsPacked() || botsIn());
  const brev = C.config().botsRev || 0;
  out.unshift({ id: 'bots', enabled: bon, supported: cl === '2016', settings: true, version: bd.version,
    installed: bon ? (C.config().botsVer || (brev >= bd.rev ? bd.version : '—')) : null, update: bon && brev < bd.rev });
  return out;
}

// the Update button: rice_shop applied again on its original files (the server restarts); bots: the missing bots and
// crews made (the server may run)
async function update(id) {
  if (id === 'bots') {
    const p = P();
    if (botsPacked() && C.config().botsFiles) await withServerOff(async () => botsInstall());   // this launcher's files
    const r = await C.run(p.pyExe, ['-m', 'tools.bots', 'create'], { cwd: p.emu });
    if (r.code !== 0) throw new Error('bots: ' + (r.err || r.out || '').trim().split('\n').pop());
    const made = (r.out || '').trim().split('\n').pop();
    const bd = botsData();
    C.saveConfig({ botsRev: bd.rev, botsVer: bd.version });
    log('bots: updated to', bd.version, 'rev', bd.rev, made);
    return { made, version: bd.version };
  }
  const m = MODS.find((x) => x.id === id);
  if (!m || !enabled(id)) throw new Error('unknown mod');
  return withServerOff(async () => {
    restoreFiles(id);
    const r = await helper(request(id));
    setRev(id);
    setVer(id, m.version);
    log(`mods: ${id} updated to ${m.version} (rev ${m.rev})`, JSON.stringify(r.server));
    return { version: m.version };
  });
}

module.exports = { setPaths, list, preview, enable, disable, update, afterUpdate, refresh, botsGet, botsSave, botsSet, botsInstall, botsUninstall };
