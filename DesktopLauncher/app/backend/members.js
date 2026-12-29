'use strict';
// Members (user 2026-12-28 20:45): launchers on other computers that play on this computer's server ("Outro IP").
//
// The host (this launcher with its own server) answers on MEMBER_PORT (TCP, HTTP + JSON, the local network): a launcher
// in "Outro IP" mode says hello every few seconds; a computer seen for the first time waits until the host lets it in
// (Membros tab: once, remembered; it can be blocked later). A let-in computer then uses the host's database and server
// the way the host's own launcher does (accounts.js helper / control): it sees the accounts, works its runners' cars and
// items, the bots window, the Mapa and the bots tab over its game. Creating an account and importing one (a copy of an
// account of its own computer) are requests: they wait in the host's Membros tab for Accept / Refuse.
// Each computer has an id and a secret key (made once, in its launcher config); the host keeps the key's SHA-256.
const http = require('http');
const crypto = require('crypto');
const os = require('os');
const C = require('./core');

const MEMBER_PORT = 11098;
// the launcher itself listens on the loopback only; helper/odc_relay.py (the server's python.exe, which the Windows
// firewall already lets in for the game) opens MEMBER_PORT and the LAN search's UDP port on the network and hands the
// requests over with X-ODC-Peer (user 2026-12-28 21:11: the notebook's launcher got nothing from the Linux one)
const INNER_PORT = 11096;
const DISCOVERY_PORT = 11097;
const ONLINE_MS = 20000;                 // seen within: shown "online"
const HELLO_MS = 5000;                   // the remote's hello
const MAX_BODY = 32 * 1024 * 1024;       // an import's export file (with its bots)

// what a let-in computer may run on the host: the helper's reads, the cars and items of the runners (garage, inventory,
// auction, Mais), the bots window (bots_*), an import's check, an export (a copy for its own computer)
const HELPER_OK = new Set(['accounts', 'account', 'char', 'inv', 'inv_do', 'car_delete', 'item_delete', 'import_check', 'export',
  'catalog']);      // catalog: the game's cars and items (read only; Criar bot's 3D car, the give panels)
const HELPER_PREFIX = ['auc_', 'more_', 'bots_'];
// on the control port: the bots (botctl, the swaps of bottrade) and its own runners online (who)
const CONTROL_OK = ['botctl', 'bottrade', 'who'];
// botctl commands that are not for a member: deleting bots belongs to the host (Criar bot is ok; the bots' points too:
// stats_add / stats_reset, user 2026-12-28 21:44 "o membro pode atribuir ponto para os bots")
const BOTCTL_NO = new Set(['remove']);

const ip4 = (a) => String(a || '').replace(/^::ffff:/, '');
const sha = (s) => crypto.createHash('sha256').update(String(s)).digest('hex');
const sameKey = (a, b) => { const x = Buffer.from(String(a)), y = Buffer.from(String(b)); return x.length === y.length && crypto.timingSafeEqual(x, y); };

// ---------------------------------------------------------------- host ----------------------------------------------
let server = null, H = null;              // H: { helper(cmd, args), control(line), enabled(), info(), create(id, pw), importData(data, opts) }
const requests = [];                     // { rid, device, kind, at, state: pending|done|refused|error, ... } (memory only)
let ridNext = 1;

function devices() { return Object.assign({}, C.config().members || {}); }
function saveDevice(id, patch) {
  const all = devices();
  all[id] = Object.assign({}, all[id] || {}, patch);
  C.saveConfig({ members: all });
  return all[id];
}

function myAddresses() {
  const out = new Set(['127.0.0.1']);
  for (const list of Object.values(os.networkInterfaces())) for (const a of list || []) if (a.family === 'IPv4' || a.family === 4) out.add(a.address);
  return out;
}

// "N online\n  NAME (account X, level L, IP)" -> [{name, account, level, ip}]
function parseWho(text) {
  return String(text || '').split('\n').slice(1).map((l) => {
    const m = /^\s*(\S+) \(account (.*?), level (\d+), ([0-9.:a-f]+)\)\s*$/i.exec(l);
    return m ? { name: m[1], account: m[2], level: Number(m[3]), ip: ip4(m[4]) } : null;
  }).filter(Boolean);
}

function reply(res, code, obj) {
  const body = Buffer.from(JSON.stringify(obj));
  res.writeHead(code, { 'Content-Type': 'application/json', 'Content-Length': body.length });
  res.end(body);
}

function allowedHelper(cmd) { return HELPER_OK.has(cmd) || HELPER_PREFIX.some((p) => String(cmd).startsWith(p)); }
function allowedControl(line) {
  const w = String(line || '').trim().split(/\s+/);
  if (!w[0] || /[\r\n]/.test(line) || !CONTROL_OK.includes(w[0])) return false;
  if (w[0] === 'botctl' && BOTCTL_NO.has(String(w[1] || '').toLowerCase())) return false;
  return true;
}

async function handle(req, body) {
  const from = ip4(req.socket.remoteAddress);
  const peer = req.headers['x-odc-peer'];
  const ip = from === '127.0.0.1' && peer ? ip4(peer) : from;     // through the relay: the caller's address
  const id = String(body.device || ''), key = String(body.key || '');
  if (!/^[a-f0-9]{32}$/.test(id) || !/^[a-f0-9]{64}$/.test(key)) return [400, { error: 'bad_device' }];
  if (!H || !H.enabled()) return [503, { error: 'no_server' }];
  let d = devices()[id];
  const now = Date.now();
  if (!d) {                                // first time: waits for the host
    d = saveDevice(id, { name: String(body.name || 'PC').slice(0, 40), os: String(body.os || '').slice(0, 40), key: sha(key),
      state: 'pending', first: now, last: now, ip });
    C.log(`members: new computer ${d.name} (${ip}) asks to join`);
    C.bus.emit('state');
    C.bus.emit('memberNotice', { kind: 'member', name: d.name, ip });
  } else if (!sameKey(d.key, sha(key))) return [403, { error: 'bad_key' }];
  const seen = { last: now, ip, name: String(body.name || d.name).slice(0, 40), os: String(body.os || d.os || '').slice(0, 40),
    version: String(body.version || '').slice(0, 20) };
  if (now - (d.last || 0) > 15000 || d.ip !== ip || d.name !== seen.name) d = saveDevice(id, seen);
  else Object.assign(C.config().members[id], seen);       // in memory; written at the next save
  if (body.op === 'hello') return [200, Object.assign({ state: d.state }, d.state === 'ok' ? H.info() : {})];
  if (d.state === 'blocked') return [403, { error: 'blocked' }];
  if (d.state !== 'ok') return [403, { error: 'pending' }];
  if (body.op === 'helper') {
    if (!allowedHelper(body.cmd)) return [403, { error: 'remote_denied' }];
    try { return [200, { ok: true, value: await H.helper(String(body.cmd), body.args || {}) }]; }
    catch (e) { return [200, { ok: false, error: e.message }]; }
  }
  if (body.op === 'control') {
    const line = String(body.line || '');
    if (!allowedControl(line)) return [403, { error: 'remote_denied' }];
    try {
      const r = await H.control(line);
      if (r.ok && /^who\b/.test(line.trim())) {          // only its own runners in the game (by its address)
        const mine = parseWho(r.text).filter((p) => p.ip === ip);
        r.text = `${mine.length} online` + mine.map((p) => `\n  ${p.name} (account ${p.account}, level ${p.level}, ${p.ip})`).join('');
      }
      return [200, r];
    } catch (e) { return [200, { ok: false, text: e.message }]; }
  }
  if (body.op === 'request') {
    const kind = String(body.kind || '');
    if (!['create', 'import'].includes(kind)) return [400, { error: 'bad_request' }];
    const r = { rid: ridNext++, device: id, kind, at: now, state: 'pending' };
    if (kind === 'create') {
      if (!/^[A-Za-z0-9_.-]{1,32}$/.test(String(body.id || '')) || !/^\S{1,63}$/.test(String(body.pw || ''))) return [400, { error: 'bad_id' }];
      Object.assign(r, { id: String(body.id), pw: String(body.pw) });
    } else {
      if (!body.data || typeof body.data !== 'object') return [400, { error: 'bad_file' }];
      Object.assign(r, { data: body.data, opts: body.opts || {}, label: String(body.label || '').slice(0, 80), names: (body.names || []).slice(0, 10).map(String) });
    }
    requests.push(r);
    while (requests.length > 50) requests.shift();
    C.log(`members: ${d.name} asks: ${kind} ${kind === 'create' ? r.id : r.label}`);
    C.bus.emit('state');
    C.bus.emit('memberNotice', { kind: kind === 'create' ? 'memberNew' : 'memberImp', name: d.name, id: kind === 'create' ? r.id : r.label });
    return [200, { rid: r.rid }];
  }
  if (body.op === 'requests') return [200, { list: requests.filter((r) => r.device === id).map(publicReq) }];
  return [400, { error: 'bad_op' }];
}

function publicReq(r) {
  return { rid: r.rid, device: r.device, kind: r.kind, at: r.at, state: r.state, id: r.id || '', label: r.label || '', names: r.names || [], error: r.error || '' };
}

let direct = null, relay = null, relayTries = 0;
function onRequest(req, res) {
    const local = ip4(req.socket.remoteAddress) === '127.0.0.1';
    if (req.method === 'POST' && req.url === '/lan' && local) {           // the relay's UDP "ODC?": this launcher's answer
      let info = null;
      try { info = H && H.lan ? H.lan() : null; } catch { info = null; }
      reply(res, 200, info);
      req.resume();
      return;
    }
    if (req.method !== 'POST' || req.url !== '/odc') { reply(res, 404, { error: 'not_found' }); return; }
    const chunks = [];
    let size = 0;
    req.on('data', (c) => { size += c.length; if (size > MAX_BODY) { reply(res, 413, { error: 'too_big' }); req.destroy(); } else chunks.push(c); });
    req.on('end', async () => {
      if (res.writableEnded) return;
      let body;
      try { body = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { reply(res, 400, { error: 'bad_json' }); return; }
      try { const [code, obj] = await handle(req, body); reply(res, code, obj); }
      catch (e) { reply(res, 500, { error: e.message }); }
    });
}

// no relay (no Python yet, or it could not open its ports): this launcher opens MEMBER_PORT itself, and the LAN answer
// goes back to backend/lan.js's own responder
function directListen() {
  if (direct) return;
  direct = http.createServer(onRequest);
  direct.on('error', (e) => { C.log('members: port', MEMBER_PORT, e.message); direct = null; });
  direct.listen(MEMBER_PORT, '0.0.0.0', () => C.log('members: listening on', MEMBER_PORT, '(launcher)'));
  if (H && H.onRelay) H.onRelay(false);
}
function startRelay() {
  const r = H && H.relay ? H.relay() : null;          // { python, script } once openDC is installed
  if (!r || relay) { if (!r) directListen(); return; }
  const cp = require('child_process');
  let up = false;
  try {
    relay = cp.spawn(r.python, ['-I', r.script, String(MEMBER_PORT), String(DISCOVERY_PORT), String(INNER_PORT)],
      { stdio: ['pipe', 'ignore', 'pipe'], windowsHide: true });
  } catch (e) { C.log('members: relay:', e.message); relay = null; directListen(); return; }
  relay.stderr.on('data', (d) => {
    for (const l of String(d).split('\n').filter(Boolean)) {
      C.log('members:', l.trim());
      if (/^relay: listening/.test(l)) { up = true; relayTries = 0; if (H.onRelay) H.onRelay(true); }
    }
  });
  relay.on('error', (e) => { C.log('members: relay:', e.message); });
  relay.on('exit', (code) => {
    relay = null;
    if (stopping) return;
    C.log('members: relay ended', code);
    if (!up || ++relayTries > 3) { directListen(); return; }
    setTimeout(startRelay, 5000);                     // it ran, then stopped: again (a few times)
  });
}
let stopping = false;
function stopHost() {
  stopping = true;
  if (relay) { try { relay.stdin.end(); relay.kill(); } catch { /* gone */ } relay = null; }
}

function startHost(handlers) {
  H = handlers;
  if (server) return;
  server = http.createServer(onRequest);
  server.on('error', (e) => { C.log('members: port', INNER_PORT, e.message); server = null; directListen(); });
  server.listen(INNER_PORT, '127.0.0.1', () => { C.log('members: inner port', INNER_PORT); startRelay(); });
}

// the Membros tab (host): computers, their requests, the players in the game now (and from which computer)
async function hostView() {
  const all = devices(), now = Date.now();
  const list = Object.entries(all).map(([id, d]) => ({ id, name: d.name, os: d.os || '', ip: d.ip || '', state: d.state, last: d.last || 0,
    online: now - (d.last || 0) < ONLINE_MS, version: d.version || '' })).sort((a, b) => (b.online - a.online) || (b.last - a.last));
  let players = [];
  try { const r = await H.control('who'); if (r.ok) players = parseWho(r.text); } catch { players = []; }
  const mine = myAddresses();
  for (const p of players) {
    if (mine.has(p.ip)) p.from = 'host';
    else { const dv = list.find((x) => x.ip === p.ip); p.from = dv ? dv.name : ''; }
  }
  return { host: os.hostname(), port: MEMBER_PORT, listening: !!(direct || relay), devices: list, players,
    requests: requests.slice().reverse().map((r) => Object.assign(publicReq(r), { deviceName: (all[r.device] || {}).name || '?' })) };
}
function pendingCount() {
  return Object.values(devices()).filter((d) => d.state === 'pending').length + requests.filter((r) => r.state === 'pending').length;
}
function setDevice(id, state) {
  if (!devices()[id]) throw new Error('no_member');
  if (state === 'forget') { const all = devices(); delete all[id]; C.saveConfig({ members: all }); return true; }
  if (!['ok', 'blocked', 'pending'].includes(state)) throw new Error('bad_cmd');
  saveDevice(id, { state });
  C.log(`members: ${devices()[id].name} -> ${state}`);
  return true;
}
// a request answered: create the account / import the copy (here, with the host's own helper), or refuse it
async function answer(rid, yes, opts) {
  const r = requests.find((x) => x.rid === Number(rid));
  if (!r || r.state !== 'pending') throw new Error('no_request');
  if (!yes) { r.state = 'refused'; delete r.pw; delete r.data; return publicReq(r); }
  try {
    if (r.kind === 'create') await H.create(r.id, r.pw);
    else await H.importData(r.data, Object.assign({}, r.opts, opts || {}));
    r.state = 'done';
    delete r.pw; delete r.data;
  } catch (e) { r.state = 'error'; r.error = e.message; throw e; }
  return publicReq(r);
}
function requestData(rid) { const r = requests.find((x) => x.rid === Number(rid)); return r && r.kind === 'import' ? r : null; }

// ---------------------------------------------------------------- remote --------------------------------------------
// this launcher in "Outro IP" mode: its hello loop and its calls to the host
const R = { status: 'off', host: '', info: {}, ip: '', error: '' };
let helloT = null, helloBusy = false;

function device() {
  let { deviceId, deviceKey } = C.config();
  if (!/^[a-f0-9]{32}$/.test(String(deviceId || '')) || !/^[a-f0-9]{64}$/.test(String(deviceKey || ''))) {
    deviceId = crypto.randomBytes(16).toString('hex'); deviceKey = crypto.randomBytes(32).toString('hex');
    C.saveConfig({ deviceId, deviceKey });
  }
  return { device: deviceId, key: deviceKey };
}
const remoteOn = () => C.config().serverMode === 'remote' && !!C.config().remoteIp;
const active = () => remoteOn() && R.status === 'ok';

function post(ip, body, ms) {
  return new Promise((resolve, reject) => {
    const data = Buffer.from(JSON.stringify(Object.assign({ name: os.hostname(), os: process.platform, version: post.version || '' }, device(), body)));
    const req = http.request({ host: ip, port: MEMBER_PORT, path: '/odc', method: 'POST', timeout: ms || 15000,
      headers: { 'Content-Type': 'application/json', 'Content-Length': data.length } }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        let j;
        try { j = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { reject(new Error('host_bad')); return; }
        if (res.statusCode !== 200) { reject(new Error(j.error || 'host_' + res.statusCode)); return; }
        resolve(j);
      });
    });
    req.on('timeout', () => req.destroy(new Error('host_timeout')));
    req.on('error', (e) => reject(new Error(/timeout/.test(e.message) ? 'host_timeout' : 'host_unreachable')));
    req.end(data);
  });
}

// the host gone while this computer played there (user 2026-12-28 21:01: "quando o host fecha o servidor, quem tiver
// conectado recebe notificacao que o host fechou ou conexao perdida; aperta ok e o cliente fecha e volta para o
// launcher"): 'closed' (its server stopped: it answers, server off) at once; 'lost' (no answer) after LOST_AFTER hellos
const LOST_AFTER = 2;
let misses = 0, lostSaid = false;
function lost(why) {
  if (lostSaid) return;
  lostSaid = true;
  C.log(`members: host ${R.host || R.ip}: ${why}`);
  C.bus.emit('hostLost', { why, host: R.host || R.ip });
}

async function hello() {
  if (helloBusy) return;
  if (!remoteOn()) { if (R.status !== 'off') { Object.assign(R, { status: 'off', host: '', info: {}, error: '' }); C.bus.emit('state'); } return; }
  helloBusy = true;
  const before = R.status;
  const ip = C.config().remoteIp;
  try {
    const j = await post(ip, { op: 'hello' }, 4000);
    misses = 0;
    // let in, but its server is off (stopped in its launcher): 'no_server'
    Object.assign(R, { status: j.state === 'ok' && j.server === false ? 'no_server' : j.state, host: j.host || R.host, info: j, ip, error: '' });
  } catch (e) {
    misses++;
    const st = e.message === 'blocked' ? 'blocked' : e.message === 'no_server' ? 'no_server' : 'unreachable';
    // one missed hello keeps the state (a slow answer); the second one makes it "no answer"
    const net = e.message === 'host_timeout' || e.message === 'host_unreachable';
    if (!net || misses >= LOST_AFTER || R.status !== 'ok') Object.assign(R, { status: st, ip, error: e.message });
  } finally { helloBusy = false; }
  if (R.status === 'ok') lostSaid = false;
  else if (before === 'ok') lost(R.status === 'no_server' ? 'closed' : 'lost');
  if (R.status !== before) { C.log(`members: host ${ip}: ${R.status}`); C.bus.emit('state'); }
}
function startRemote(version) {
  post.version = version || '';
  if (helloT) return;
  hello().catch(() => {});
  helloT = setInterval(() => { hello().catch(() => {}); }, HELLO_MS);
}

async function rcall(body, ms) {
  if (!remoteOn()) throw new Error('not_remote');
  if (R.status !== 'ok') { await hello().catch(() => {}); if (R.status !== 'ok') throw new Error('host_' + R.status); }
  return post(C.config().remoteIp, body, ms);
}
async function rhelper(cmd, args) {
  const j = await rcall({ op: 'helper', cmd, args }, 60000);
  if (!j.ok) throw new Error(j.error);
  return j.value;
}
async function rcontrol(line) { return rcall({ op: 'control', line }); }
async function rrequest(body) { return rcall(Object.assign({ op: 'request' }, body), 120000); }
async function rrequests() { try { return (await rcall({ op: 'requests' })).list || []; } catch { return []; } }

function remoteState() { return { status: R.status, host: R.host, ip: R.ip || C.config().remoteIp || '', bots: !!(R.info && R.info.bots), error: R.error }; }

module.exports = {
  MEMBER_PORT, startHost, stopHost, hostView, pendingCount, setDevice, answer, requestData, parseWho, myAddresses,
  startRemote, remoteOn, active, remoteState, hello, rhelper, rcontrol, rrequest, rrequests, allowedHelper, allowedControl,
};
