'use strict';
/* Membros (user 2026-12-28 20:45; backend/members.js): on the host, the other computers whose launcher plays on this
   server (let in once, blocked, forgotten), their requests (a new account, the copy of an account of theirs: Accept /
   Refuse) and the runners in the game now with the computer they play on. On a launcher in "Outro IP" mode: its place
   on the host (waiting / let in / blocked / no answer) and its requests. */
(function () {
  const X = {
    pt: {
      navMem: 'Membros', mbTitle: 'Membros', mbSub: 'Outros computadores que jogam no seu servidor',
      mbHost: 'Este servidor', mbHostD: 'Nos outros computadores: Configurações > Servidor > Outro IP, com um destes endereços.',
      mbNoListen: 'A porta {p} não abriu: outro programa usa ela? Os outros launchers não conseguem falar com este.',
      mbReq: 'Pedidos', mbNoReq: 'Nenhum pedido.', mbReqCreate: 'quer criar a conta {id}', mbReqImport: 'quer importar a conta {id}',
      mbReqImportC: 'quer importar {id}', mbReqRunners: 'corredores: {n}',
      mbAccept: 'Aceitar', mbRefuse: 'Recusar', mbStDone: 'aceito', mbStRefused: 'recusado', mbStError: 'erro: {e}', mbStPending: 'esperando o host',
      mbDev: 'Computadores', mbNoDev: 'Nenhum computador ainda. Quando um launcher em "Outro IP" apontar para este, ele aparece aqui pedindo para entrar.',
      mbOnline: 'online', mbSeen: 'visto {t}', mbWaiting: 'pedindo para entrar', mbOk: 'liberado', mbBlocked: 'bloqueado',
      mbLet: 'Liberar', mbBlock: 'Bloquear', mbForget: 'Esquecer', mbForgetQ: 'Esquecer {n}? Se ele voltar, pede para entrar de novo.',
      mbPlayers: 'No jogo agora', mbNoPlayers: 'Ninguém no jogo.', mbThisPc: 'este computador', mbLv: 'nível {n}', mbAcc: 'conta {a}',
      mbRemote: 'Você joga no servidor de outro computador', mbRemoteD: 'Configurações > Servidor > Outro IP: {ip}',
      mbRsOk: 'Liberado por {h}: contas, garagem, itens, bots, Mapa e a aba dos bots usam o servidor dele.',
      mbRsPending: 'Esperando {h} liberar este computador: no launcher dele, aba Membros > Liberar.',
      mbRsBlocked: '{h} bloqueou este computador.',
      mbRsNoServer: 'O launcher de {ip} respondeu, mas o servidor dele não está pronto (desligado ou em "Outro IP").',
      mbRsUnreach: 'Sem resposta do launcher em {ip}. Ele está aberto? No Windows dele, o firewall precisa deixar o "openDC Launcher" na rede privada (porta {p}).',
      mbRsOff: 'Este launcher usa o próprio servidor (Local).',
      mbMyReq: 'Meus pedidos', mbAgo: 'há {n} min', mbNow: 'agora',
      mbImpTitle: 'Importar a conta de {d}', mbImpGo: 'Importar',
      accHost: 'Contas do servidor de {h}', accLocal: 'Contas deste computador', accLocalD: 'Ficam aqui; "Enviar ao servidor" manda uma cópia para {h} (ele aceita na aba Membros).',
      accSend: 'Enviar ao servidor', accNoLocal: 'Nenhuma conta neste computador.', accLocalOff: 'Este computador não tem o openDC instalado: sem contas locais.',
      accRemoteWait: 'O host ainda não liberou este computador: veja a aba Membros.', reqSent: 'Pedido enviado: {h} precisa aceitar na aba Membros.',
      remoteDenied: 'Só o host pode mudar isso.',
      nkMember: 'Membros', n_member: '{name} quer entrar no servidor', n_memberB: 'Abra a aba Membros para liberar ({ip}).',
      n_memberNew: '{name} pede uma conta nova', n_memberNewB: 'Conta {id}: aceite ou recuse na aba Membros.',
      n_memberImp: '{name} quer importar uma conta', n_memberImpB: '{id}: aceite ou recuse na aba Membros.',
      hlClosed: '{h} fechou o servidor', hlLost: 'Conexão perdida com {h}', hlClosedD: 'O host desligou o servidor em que você estava jogando.',
      hlLostD: 'O launcher de {h} parou de responder (fechado, sem rede ou desligado).', hlGame: 'O jogo vai fechar e você volta para o launcher.', hlOk: 'OK',
      stConnTo: 'Conectado a {h}', stDbOf: 'Banco de {h}', stCliAt: 'Cliente {c} · {ip}', stNoAnswer: 'sem resposta',
    },
    en: {
      navMem: 'Members', mbTitle: 'Members', mbSub: 'Other computers that play on your server',
      mbHost: 'This server', mbHostD: 'On the other computers: Settings > Server > Other IP, with one of these addresses.',
      mbNoListen: 'Port {p} did not open: is another program using it? The other launchers cannot talk to this one.',
      mbReq: 'Requests', mbNoReq: 'No request.', mbReqCreate: 'wants to create the account {id}', mbReqImport: 'wants to import the account {id}',
      mbReqImportC: 'wants to import {id}', mbReqRunners: 'runners: {n}',
      mbAccept: 'Accept', mbRefuse: 'Refuse', mbStDone: 'accepted', mbStRefused: 'refused', mbStError: 'error: {e}', mbStPending: 'waiting for the host',
      mbDev: 'Computers', mbNoDev: 'No computer yet. When a launcher in "Other IP" points to this one, it shows up here asking to join.',
      mbOnline: 'online', mbSeen: 'seen {t}', mbWaiting: 'asking to join', mbOk: 'let in', mbBlocked: 'blocked',
      mbLet: 'Let in', mbBlock: 'Block', mbForget: 'Forget', mbForgetQ: 'Forget {n}? If it comes back, it asks to join again.',
      mbPlayers: 'In the game now', mbNoPlayers: 'Nobody in the game.', mbThisPc: 'this computer', mbLv: 'level {n}', mbAcc: 'account {a}',
      mbRemote: 'You play on another computer\'s server', mbRemoteD: 'Settings > Server > Other IP: {ip}',
      mbRsOk: 'Let in by {h}: accounts, garage, items, bots, Map and the bots tab use its server.',
      mbRsPending: 'Waiting for {h} to let this computer in: in its launcher, Members > Let in.',
      mbRsBlocked: '{h} blocked this computer.',
      mbRsNoServer: 'The launcher at {ip} answered, but its server is not ready (off, or in "Other IP").',
      mbRsUnreach: 'No answer from the launcher at {ip}. Is it open? On its Windows, the firewall must let "openDC Launcher" in on the private network (port {p}).',
      mbRsOff: 'This launcher uses its own server (Local).',
      mbMyReq: 'My requests', mbAgo: '{n} min ago', mbNow: 'now',
      mbImpTitle: 'Import the account of {d}', mbImpGo: 'Import',
      accHost: 'Accounts of {h}\'s server', accLocal: 'Accounts of this computer', accLocalD: 'They stay here; "Send to the server" sends a copy to {h} (accepted in its Members tab).',
      accSend: 'Send to the server', accNoLocal: 'No account on this computer.', accLocalOff: 'openDC is not installed on this computer: no local accounts.',
      accRemoteWait: 'The host has not let this computer in yet: see the Members tab.', reqSent: 'Request sent: {h} must accept it in the Members tab.',
      remoteDenied: 'Only the host can change that.',
      nkMember: 'Members', n_member: '{name} wants to join the server', n_memberB: 'Open the Members tab to let it in ({ip}).',
      n_memberNew: '{name} asks for a new account', n_memberNewB: 'Account {id}: accept or refuse it in the Members tab.',
      n_memberImp: '{name} wants to import an account', n_memberImpB: '{id}: accept or refuse it in the Members tab.',
      hlClosed: '{h} closed the server', hlLost: 'Connection to {h} lost', hlClosedD: 'The host turned off the server you were playing on.',
      hlLostD: 'The launcher at {h} stopped answering (closed, off the network or turned off).', hlGame: 'The game will close and you go back to the launcher.', hlOk: 'OK',
      stConnTo: 'Connected to {h}', stDbOf: '{h}\'s database', stCliAt: 'Client {c} · {ip}', stNoAnswer: 'no answer',
    },
  };
  // Russian (user 2026-12-29)
  X.ru = Object.assign({}, X.en, {
   "navMem": "Участники",
   "mbTitle": "Участники",
   "mbSub": "Другие компьютеры, которые играют на вашем сервере",
   "mbHost": "Этот сервер",
   "mbHostD": "На других компьютерах: Настройки > Сервер > Другой IP, с одним из этих адресов.",
   "mbNoListen": "Порт {p} не открылся: его занимает другая программа? Другие лаунчеры не смогут связаться с этим.",
   "mbReq": "Запросы",
   "mbNoReq": "Запросов нет.",
   "mbReqCreate": "хочет создать аккаунт {id}",
   "mbReqImport": "хочет импортировать аккаунт {id}",
   "mbReqImportC": "хочет импортировать {id}",
   "mbReqRunners": "персонажи: {n}",
   "mbAccept": "Принять",
   "mbRefuse": "Отклонить",
   "mbStDone": "принято",
   "mbStRefused": "отклонено",
   "mbStError": "ошибка: {e}",
   "mbStPending": "ждёт хоста",
   "mbDev": "Компьютеры",
   "mbNoDev": "Пока нет компьютеров. Когда лаунчер в режиме «Другой IP» укажет на этот, он появится здесь с просьбой войти.",
   "mbOnline": "в сети",
   "mbSeen": "был {t}",
   "mbWaiting": "просит войти",
   "mbOk": "разрешён",
   "mbBlocked": "заблокирован",
   "mbLet": "Разрешить",
   "mbBlock": "Заблокировать",
   "mbForget": "Забыть",
   "mbForgetQ": "Забыть {n}? Если он вернётся, то снова попросит войти.",
   "mbPlayers": "Сейчас в игре",
   "mbNoPlayers": "В игре никого.",
   "mbThisPc": "этот компьютер",
   "mbLv": "уровень {n}",
   "mbAcc": "аккаунт {a}",
   "mbRemote": "Вы играете на сервере другого компьютера",
   "mbRemoteD": "Настройки > Сервер > Другой IP: {ip}",
   "mbRsOk": "{h} разрешил вход: аккаунты, гараж, предметы, боты, карта и вкладка ботов используют его сервер.",
   "mbRsPending": "Ждём, пока {h} разрешит этому компьютеру войти: в его лаунчере Участники > Разрешить.",
   "mbRsBlocked": "{h} заблокировал этот компьютер.",
   "mbRsNoServer": "Лаунчер на {ip} ответил, но его сервер не готов (выключен или в режиме «Другой IP»).",
   "mbRsUnreach": "Нет ответа от лаунчера на {ip}. Он открыт? В его Windows брандмауэр должен пропускать «openDC Launcher» в частной сети (порт {p}).",
   "mbRsOff": "Этот лаунчер использует свой сервер (Локальный).",
   "mbMyReq": "Мои запросы",
   "mbAgo": "{n} мин назад",
   "mbNow": "сейчас",
   "mbImpTitle": "Импорт аккаунта с {d}",
   "mbImpGo": "Импортировать",
   "accHost": "Аккаунты сервера {h}",
   "accLocal": "Аккаунты этого компьютера",
   "accLocalD": "Они остаются здесь; «Отправить на сервер» отправляет копию на {h} (он принимает её во вкладке Участники).",
   "accSend": "Отправить на сервер",
   "accNoLocal": "На этом компьютере нет аккаунтов.",
   "accLocalOff": "На этом компьютере не установлен openDC: локальных аккаунтов нет.",
   "accRemoteWait": "Хост ещё не разрешил этому компьютеру войти: смотрите вкладку Участники.",
   "reqSent": "Запрос отправлен: {h} должен принять его во вкладке Участники.",
   "remoteDenied": "Это может изменить только хост.",
   "nkMember": "Участники",
   "n_member": "{name} хочет войти на сервер",
   "n_memberB": "Откройте вкладку Участники, чтобы разрешить ({ip}).",
   "n_memberNew": "{name} просит новый аккаунт",
   "n_memberNewB": "Аккаунт {id}: примите или отклоните во вкладке Участники.",
   "n_memberImp": "{name} хочет импортировать аккаунт",
   "n_memberImpB": "{id}: примите или отклоните во вкладке Участники.",
   "hlClosed": "{h} закрыл сервер",
   "hlLost": "Связь с {h} потеряна",
   "hlClosedD": "Хост выключил сервер, на котором вы играли.",
   "hlLostD": "Лаунчер на {h} перестал отвечать (закрыт, нет сети или выключен).",
   "hlGame": "Игра закроется, и вы вернётесь в лаунчер.",
   "hlOk": "OK",
   "stConnTo": "Подключено к {h}",
   "stDbOf": "База данных {h}",
   "stCliAt": "Клиент {c} · {ip}",
   "stNoAnswer": "нет ответа"
  });
  for (const l of Object.keys(window.TX)) {
    Object.assign(window.TX[l], X[l] || X.en);
    window.TX[l].err = Object.assign({}, window.TX[l].err || {}, { remote_denied: (X[l] || X.en).remoteDenied,
      host_pending: (X[l] || X.en).accRemoteWait, host_unreachable: (X[l] || X.en).mbRsUnreach.replace(/\{ip\}|\{p\}/g, ''),
      not_remote: 'not_remote', no_request: '—' });
  }
  // the menu's labels again: the launcher may have set its language before this file (and mapa.js) added their words
  // (user 2026-12-28 22:19: "navMap", "navMem" in the menu)
  try { if (typeof T !== 'undefined' && T) document.querySelectorAll('[data-t]').forEach((el) => { el.textContent = t(el.dataset.t); }); } catch { /* not yet */ }
  const PORT = 11098;
  const OSN = { win32: 'Windows', linux: 'Linux', darwin: 'macOS' };
  const ago = (ms) => { const n = Math.round((Date.now() - ms) / 60000); return n < 1 ? T.mbNow : t('mbAgo', { n }); };
  const hostName = () => (ST && ST.members && ST.members.remote && ST.members.remote.host) || (ST && ST.cfg && ST.cfg.remoteIp) || 'host';
  window.isRemote = () => !!(ST && ST.cfg && ST.cfg.serverMode === 'remote' && ST.cfg.remoteIp);
  window.remoteOk = () => !!(window.isRemote() && ST.members && ST.members.remote && ST.members.remote.status === 'ok');
  window.remoteHost = hostName;

  let pollT = null, lastHtml = '';
  window.pageMembers = function pageMembers(m) {
    m.innerHTML = `<div class="page"><div class="h1row"><h1>${esc(T.mbTitle)}</h1><span class="muted" style="font-size:13px">${esc(window.isRemote() ? T.mbRemote : T.mbSub)}</span></div>
      <div class="scroll mb-body" id="mbBody" aria-live="polite">${esc(T.loading)}</div></div>`;
    lastHtml = '';
    clearInterval(pollT);
    const tick = async () => {
      if (page !== 'members' || !$('#mbBody')) { clearInterval(pollT); pollT = null; return; }
      let v;
      try { v = await window.odc.membersView(); } catch (e) { $('#mbBody').textContent = errText(e); return; }
      const html = v.remote ? remoteHtml(v) : hostHtml(v);
      if (html === lastHtml || (document.activeElement && $('#mbBody').contains(document.activeElement) && document.activeElement.tagName === 'INPUT')) return;
      lastHtml = html;
      $('#mbBody').innerHTML = html;
      bind(v);
    };
    tick();
    pollT = setInterval(tick, 3000);
  };

  function sec(title, body) { return `<section class="mb-sec"><h2 class="mb-h">${esc(title)}</h2>${body}</section>`; }
  function reqLine(r) {
    const what = r.kind === 'create' ? t('mbReqCreate', { id: r.id }) : t(r.label && /\.json$/.test(r.label) ? 'mbReqImportC' : 'mbReqImport', { id: r.label });
    return `${esc(what)}${r.names && r.names.length ? ` <span class="muted small">· ${esc(t('mbReqRunners', { n: r.names.join(', ') }))}</span>` : ''}`;
  }
  function stateTxt(r) {
    return r.state === 'pending' ? T.mbStPending : r.state === 'done' ? T.mbStDone : r.state === 'refused' ? T.mbStRefused : t('mbStError', { e: errText(new Error(r.error)) });
  }
  function hostHtml(v) {
    const addrs = (ST && ST.lanIps) || [];
    const host = sec(T.mbHost, `<div class="mb-card"><b>${esc(v.host)}</b>${addrs.length ? ` <span class="mb-ips">${addrs.map((a) => `<code>${esc(a)}</code>`).join(' ')}</span>` : ''}
      <div class="muted small">${esc(T.mbHostD)}</div>${v.listening ? '' : `<div class="bad small">${esc(t('mbNoListen', { p: v.port }))}</div>`}</div>`);
    const pend = v.requests.filter((r) => r.state === 'pending'), old = v.requests.filter((r) => r.state !== 'pending').slice(0, 8);
    const reqs = sec(T.mbReq, pend.length || old.length ? `<ul class="mb-list">${pend.map((r) => `<li class="mb-row pend"><span class="grow"><b>${esc(r.deviceName)}</b> ${reqLine(r)}
        <span class="muted small">· ${esc(ago(r.at))}</span></span><button class="btn pri sm" data-acc="${r.rid}" data-kind="${r.kind}">${esc(T.mbAccept)}</button>
        <button class="btn sm" data-ref="${r.rid}">${esc(T.mbRefuse)}</button></li>`).join('')}
      ${old.map((r) => `<li class="mb-row"><span class="grow"><b>${esc(r.deviceName)}</b> ${reqLine(r)}</span><span class="mb-st ${r.state}">${esc(stateTxt(r))}</span></li>`).join('')}</ul>`
      : `<div class="muted small">${esc(T.mbNoReq)}</div>`);
    const devs = sec(T.mbDev, v.devices.length ? `<ul class="mb-list">${v.devices.map((d) => `<li class="mb-row">
        <span class="dot${d.online ? ' on' : ''}" aria-hidden="true"></span>
        <span class="grow"><b>${esc(d.name)}</b> <span class="muted small">${esc([OSN[d.os] || d.os, d.ip, d.online ? T.mbOnline : t('mbSeen', { t: ago(d.last) })].filter(Boolean).join(' · '))}</span></span>
        <span class="mb-st ${d.state}">${esc(d.state === 'ok' ? T.mbOk : d.state === 'blocked' ? T.mbBlocked : T.mbWaiting)}</span>
        ${d.state !== 'ok' ? `<button class="btn pri sm" data-dev="${esc(d.id)}" data-st="ok">${esc(T.mbLet)}</button>` : ''}
        ${d.state !== 'blocked' ? `<button class="btn sm" data-dev="${esc(d.id)}" data-st="blocked">${esc(T.mbBlock)}</button>` : ''}
        <button class="linkbtn red" data-dev="${esc(d.id)}" data-st="forget" data-name="${esc(d.name)}">${esc(T.mbForget)}</button></li>`).join('')}</ul>`
      : `<div class="muted small">${esc(T.mbNoDev)}</div>`);
    const players = sec(T.mbPlayers, v.players.length ? `<ul class="mb-list">${v.players.map((p) => `<li class="mb-row"><span class="grow"><b>${esc(p.name)}</b>
        <span class="muted small">${esc([t('mbAcc', { a: p.account }), t('mbLv', { n: p.level })].join(' · '))}</span></span>
        <span class="muted small">${esc(p.from === 'host' ? T.mbThisPc : p.from ? `${p.from} · ${p.ip}` : p.ip)}</span></li>`).join('')}</ul>`
      : `<div class="muted small">${esc(T.mbNoPlayers)}</div>`);
    return host + reqs + devs + players;
  }
  function remoteHtml(v) {
    const r = v.remote, h = r.host || r.ip;
    const st = { ok: t('mbRsOk', { h }), pending: t('mbRsPending', { h }), blocked: t('mbRsBlocked', { h }), no_server: t('mbRsNoServer', { ip: r.ip }),
      unreachable: t('mbRsUnreach', { ip: r.ip, p: PORT }), off: T.mbRsOff }[r.status] || t('mbRsUnreach', { ip: r.ip, p: PORT });
    const card = sec(T.mbRemote, `<div class="mb-card"><div class="inl"><span class="dot${r.status === 'ok' ? ' on' : r.status === 'pending' ? ' wait' : ''}" aria-hidden="true"></span>
      <b>${esc(h)}</b><span class="muted small">${esc(t('mbRemoteD', { ip: r.ip }))}</span></div><div class="small" style="margin-top:6px">${esc(st)}</div></div>`);
    const reqs = sec(T.mbMyReq, v.requests.length ? `<ul class="mb-list">${v.requests.slice().reverse().map((q) => `<li class="mb-row"><span class="grow">${reqLine(q)}
      <span class="muted small">· ${esc(ago(q.at))}</span></span><span class="mb-st ${q.state}">${esc(stateTxt(q))}</span></li>`).join('')}</ul>`
      : `<div class="muted small">${esc(T.mbNoReq)}</div>`);
    return card + reqs;
  }
  function bind(v) {
    $$('#mbBody [data-dev]').forEach((b) => b.onclick = async () => {
      if (b.dataset.st === 'forget' && !confirm(t('mbForgetQ', { n: b.dataset.name }))) return;
      try { await call('memberSet', b.dataset.dev, b.dataset.st); } catch { return; }
      lastHtml = ''; render();
    });
    $$('#mbBody [data-ref]').forEach((b) => b.onclick = async () => {
      try { await call('memberAnswer', Number(b.dataset.ref), false); } catch { return; }
      lastHtml = ''; render();
    });
    $$('#mbBody [data-acc]').forEach((b) => b.onclick = async () => {
      const rid = Number(b.dataset.acc);
      if (b.dataset.kind === 'create') {
        try { await call('memberAnswer', rid, true); toast(T.mbStDone, true); } catch { /* toast */ }
        lastHtml = ''; render(); return;
      }
      let info;
      try { info = await call('memberImportCheck', rid); } catch { return; }
      const r = v.requests.find((x) => x.rid === rid);
      window.openImport(info, { title: t('mbImpTitle', { d: r ? r.deviceName : '' }), go: T.mbImpGo,
        run: async (opts) => { await window.odc.memberAnswer(rid, true, opts); lastHtml = ''; render(); } });
    });
  }

  // the host gone (members.js 'hostLost'): a notice; OK closes the game (main hostLostOk) and stays in the launcher
  window.odc.on('hostLost', (d) => {
    const h = d.host || '?', closed = d.why === 'closed';
    modal(`<div class="dlg" role="alertdialog" aria-label="${esc(t(closed ? 'hlClosed' : 'hlLost', { h }))}"><h2>${esc(t(closed ? 'hlClosed' : 'hlLost', { h }))}</h2>
      <div style="font-size:14px;line-height:1.5">${esc(closed ? T.hlClosedD : t('hlLostD', { h }))}${d.game ? '<br>' + esc(T.hlGame) : ''}</div>
      <div class="foot"><button class="btn pri" id="hlOk">${esc(T.hlOk)}</button></div></div>`);
    $('#hlOk').focus();
    $('#hlOk').onclick = async () => { closeModal(); if (d.game) { try { await window.odc.hostLostOk(); } catch { /* closed */ } } refresh(); };
  });

  // the menu's badge: computers asking to join and requests waiting (host)
  const badge = () => {
    const a = document.querySelector('#nav a[data-page="members"]');
    if (!a || !ST) return;
    let el = a.querySelector('.mb-badge');
    const n = ST.members && !ST.members.remote ? ST.members.pending || 0 : 0;
    if (!n) { if (el) el.remove(); return; }
    if (!el) { el = document.createElement('em'); el.className = 'mb-badge'; a.appendChild(el); }
    el.textContent = String(n);
    el.setAttribute('aria-label', String(n));
  };
  setInterval(badge, 1000);
})();
