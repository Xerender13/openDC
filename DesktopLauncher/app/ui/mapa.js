'use strict';
/* The Mapa page (user 2026-12-13, the design "Mapa" of the launcher's screens: below Patch notes in the menu): the
   lobby and the four cities with every player and every bot now (botctl world, polled), on the Simular's own map
   (botctl map N: the roads, the stations and the Rush Time Point; the lobby: the client's minimap "_parking.dds").
   All bots are the same dark triangle (no "my bots" here); the players blue with their names, "Você" yellow when the
   one game this computer runs is the only one in. Zoom: + / −, the wheel, a drag once zoomed in (as the Simular).
   No "Ao vivo" badge (user 2026-12-13 18:24: "tira a barra de ao vivo").
   (The "Bots party" button, which opened the bots window's Mapa, was taken off on 2026-12-15.) */
(function () {
  const X = {
    pt: { navMap: 'Mapa', mpSub: 'Onde estão os jogadores e os bots agora', mpSim: 'Bots party', mpSimTip: 'Abre a janela dos bots no Mapa',
      mpSimOff: 'Ligue os bots em Mods para usar', mpNoPlayer: 'Nenhum corredor com bots ativados: ative bots na janela dos bots de um corredor.', mpNoAcc: 'Não achei a conta de {n}.',
      mpYou: 'Você', mpPlayers: 'Jogadores', mpBots: 'Bots', mpOffline: 'Servidor desligado: ligue o servidor para ver o mapa.',
      mpCount: '{p} {pl} · {b} bots em {c}', mpP1: 'jogador', mpPN: 'jogadores', mpZoomIn: 'Aproximar', mpZoomOut: 'Afastar', mpCity: 'Cidade',
      mpRushRun: 'Em andamento · termina em {t}', mpRushStart: 'Começa em {t}',
      mpRushNext: 'Próximo Rush em {t}', mpRushNone: 'Sem horário de Rush ainda', mpInZone: '{n} na zona' },
    en: { navMap: 'Map', mpSub: 'Where the players and the bots are now', mpSim: 'Party bots', mpSimTip: 'Opens the bots window on its Map',
      mpSimOff: 'Turn the bots on in Mods to use it', mpNoPlayer: 'No racer has bots turned on: turn some on in a racer\'s bots window.', mpNoAcc: 'Could not find the account of {n}.',
      mpYou: 'You', mpPlayers: 'Players', mpBots: 'Bots', mpOffline: 'Server off: start the server to see the map.',
      mpCount: '{p} {pl} · {b} bots in {c}', mpP1: 'player', mpPN: 'players', mpZoomIn: 'Zoom in', mpZoomOut: 'Zoom out', mpCity: 'City',
      mpRushRun: 'Running · ends in {t}', mpRushStart: 'Starts in {t}',
      mpRushNext: 'Next Rush in {t}', mpRushNone: 'No Rush time yet', mpInZone: '{n} in the zone' },
  };
  // Russian (user 2026-12-29: "uma versao para outras duas linguas, ingles e russo")
  X.ru = Object.assign({}, X.en, {
   "navMap": "Карта",
   "mpSub": "Где сейчас игроки и боты",
   "mpSim": "Боты группы",
   "mpSimTip": "Открывает окно ботов на карте",
   "mpSimOff": "Включите ботов в разделе Моды",
   "mpNoPlayer": "Ни у одного персонажа не включены боты: включите их в окне ботов персонажа.",
   "mpNoAcc": "Не найден аккаунт {n}.",
   "mpYou": "Вы",
   "mpPlayers": "Игроки",
   "mpBots": "Боты",
   "mpOffline": "Сервер выключен: запустите сервер, чтобы увидеть карту.",
   "mpCount": "{p} {pl} · {b} ботов в {c}",
   "mpP1": "игрок",
   "mpPN": "игроков",
   "mpZoomIn": "Приблизить",
   "mpZoomOut": "Отдалить",
   "mpCity": "Город",
   "mpRushRun": "Идёт · закончится через {t}",
   "mpRushStart": "Начнётся через {t}",
   "mpRushNext": "Следующий Rush через {t}",
   "mpRushNone": "Время Rush пока неизвестно",
   "mpInZone": "{n} в зоне"
  });
  for (const l of Object.keys(window.TX)) Object.assign(window.TX[l], X[l] || X.en);

  const CITY = { 0: 'Lobby', 1: 'Moon Palace', 2: 'Koinonia', 3: 'Cras', 4: 'Oros' };
  const COL = { you: '#FFD23F', player: '#4FA3FF', bot: '#2B3340', botEdge: '#5A6472' };
  const TRI = 'M10 0L-7 -7L-3 0L-7 7Z';
  const POLL = 500;
  const maps = {};
  const loadMap = async (n) => {
    if (maps[n]) return maps[n];
    const r = await window.odc.bots('map', 0, 0, { city: n });
    const m = { b: [0, 0, 1, 1], lanes: [], st: [], rush: [] };
    for (const l of String(r.text || '').split('\n')) {
      const f = l.split(' ');
      if (f[0] === 'B') m.b = f.slice(1, 5).map(Number);
      else if (f[0] === 'L') m.lanes.push(f.slice(1).map((p) => p.split(',').map(Number)));
      else if (f[0] === 'S') m.st.push([+f[1], +f[2], f.slice(3).join(' ')]);
      else if (f[0] === 'R') m.rush.push([+f[1], +f[2]]);
    }
    maps[n] = m;
    return m;
  };
  const triSvg = (fill, edge, size) => `<svg width="${size}" height="${size}" viewBox="-9 -9 18 18" aria-hidden="true"><path d="${TRI}" fill="${fill}" stroke="${edge}" stroke-width="1.6" stroke-linejoin="round"></path></svg>`;

  let city = 1, cityPicked = false, world = null, worldAt = 0, id = 0;
  let lobbyImg = null, lobbyAsk = false;

  window.pageMap = function pageMap(m) {
    const me = ++id;
    const alive = () => me === id && page === 'map' && document.getElementById('mpMap');
    m.innerHTML = `<div class="page mp-page">
      <div class="mp-head"><h1>${esc(T.navMap)}</h1><span class="muted" style="font-size:13px">${esc(T.mpSub)}</span><span class="grow"></span></div>
      <div class="mp-tabs" role="tablist" aria-label="${esc(T.mpCity)}">${[0, 1, 2, 3, 4].map((n) => `<button role="tab" class="mp-tab" data-mcity="${n}">${esc(CITY[n])}<b id="mpN${n}">0</b></button>`).join('')}
        <span class="grow"></span><span class="muted small" id="mpCount"></span></div>
      <div class="mp-mapw"><canvas id="mpMap"></canvas>
        <div class="mp-zoom"><button id="mpZin" aria-label="${esc(T.mpZoomIn)}">+</button><span id="mpZt">1×</span><button id="mpZout" aria-label="${esc(T.mpZoomOut)}">−</button></div>
        <div class="mp-note small" id="mpNote" role="status"></div>
        <div class="mp-tip" id="mpTip" role="tooltip" hidden></div>
        <div class="mp-legend"><span>${triSvg(COL.you, '#0A0D11', 13)}${esc(T.mpYou)}</span><span>${triSvg(COL.player, '#0A0D11', 13)}${esc(T.mpPlayers)}</span>
          <span>${triSvg(COL.bot, COL.botEdge, 13)}${esc(T.mpBots)}</span></div>
      </div></div>`;
    const cv = $('#mpMap'), ctx = cv.getContext('2d');
    let map = null, view = null, fitS = 1, z = 1;

    // (the "Bots party" button was taken off: user 2026-12-15 16:55 "Tira esse botao do mapa")

    // ---- the map: as the Simular's (world -> screen, y up in the world)
    const fit = () => {
      const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      cv.width = Math.max(1, Math.round(r.width * dpr)); cv.height = Math.max(1, Math.round(r.height * dpr));
      if (!map) return;
      const [x0, y0, x1, y1] = map.b, pad = 24 * dpr;
      fitS = Math.min((cv.width - 2 * pad) / Math.max(1, x1 - x0), (cv.height - 2 * pad) / Math.max(1, y1 - y0));
      z = 1;
      view = { s: fitS, ox: (x0 + x1) / 2 - cv.width / 2 / fitS, oy: (y0 + y1) / 2 + cv.height / 2 / fitS };
    };
    const sx = (x) => (x - view.ox) * view.s, sy = (y) => (view.oy - y) * view.s;
    const tri = (x, y, rot, k, fill, edge) => {
      const dpr = window.devicePixelRatio || 1;
      ctx.save(); ctx.translate(sx(x), sy(y)); ctx.rotate(-rot); ctx.scale(k * dpr, k * dpr);
      ctx.fillStyle = fill; ctx.strokeStyle = edge; ctx.lineWidth = 1.5 / k; ctx.lineJoin = 'round';
      ctx.fill(new Path2D(TRI)); ctx.stroke(new Path2D(TRI)); ctx.restore();
    };
    const label = (x, y, text, color, dy) => {
      const dpr = window.devicePixelRatio || 1;
      ctx.font = `600 ${10 * dpr}px Inter, sans-serif`;
      const w = ctx.measureText(text).width + 10 * dpr, X0 = sx(x) + 11 * dpr, Y0 = sy(y) + (dy || -8) * dpr;
      ctx.fillStyle = 'rgba(10,13,17,.85)'; ctx.fillRect(X0, Y0 - 7 * dpr, w, 14 * dpr);
      ctx.fillStyle = color; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillText(text, X0 + 5 * dpr, Y0);
    };
    const shown = {};
    const ease = (key, x, y, rot) => {
      const p = shown[key];
      if (!p || Math.hypot(p[0] - x, p[1] - y) > 60) { shown[key] = [x, y, rot]; return shown[key]; }
      const k = 0.2;
      let dr = rot - p[2]; while (dr > Math.PI) dr -= 2 * Math.PI; while (dr < -Math.PI) dr += 2 * Math.PI;
      shown[key] = [p[0] + (x - p[0]) * k, p[1] + (y - p[1]) * k, p[2] + dr * k];
      return shown[key];
    };
    const lobbyPic = () => {
      if (lobbyImg || lobbyAsk || typeof loadIcons !== 'function') return;
      lobbyAsk = true;
      loadIcons(['tex:_parking.dds']).then(() => {
        const u = ICONS.get('tex:_parking.dds');
        if (!u) return;
        const im = new Image(); im.onload = () => { lobbyImg = im; }; im.src = u;
      });
    };
    // "Você": the player of the one game this computer runs, when he is the only one in (the launcher does not know
    // which character a game logged in with)
    const you = () => { const ps = (world && world.players) || []; return ST && ST.clients === 1 && ps.length === 1 ? ps[0] : null; };
    const draw = () => {
      if (!view) fit();
      ctx.fillStyle = '#0A0D11'; ctx.fillRect(0, 0, cv.width, cv.height);
      if (!map || !view) return;
      const dpr = window.devicePixelRatio || 1;
      ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      if (city === 0) {
        lobbyPic();
        if (lobbyImg) ctx.drawImage(lobbyImg, sx(-400), sy(400), 800 * view.s, 800 * view.s);
      } else {
        const roads = new Path2D();
        for (const ln of map.lanes) ln.forEach(([x, y], i) => (i ? roads.lineTo(sx(x), sy(y)) : roads.moveTo(sx(x), sy(y))));
        ctx.strokeStyle = '#1C232C'; ctx.lineWidth = 7 * dpr; ctx.stroke(roads);
        ctx.strokeStyle = '#4A5564'; ctx.lineWidth = 2.2 * dpr; ctx.stroke(roads);
        for (const [x, y, nm] of map.st) {
          ctx.fillStyle = '#1F3A5C'; ctx.strokeStyle = '#4FA3FF'; ctx.lineWidth = 2 * dpr;
          ctx.beginPath(); ctx.roundRect(sx(x) - 9 * dpr, sy(y) - 9 * dpr, 18 * dpr, 18 * dpr, 4 * dpr); ctx.fill(); ctx.stroke();
          ctx.fillStyle = '#fff'; ctx.font = `700 ${10 * dpr}px Inter, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('S', sx(x), sy(y));
          label(x, y, nm, '#B4D6FF', 16);
        }
        for (const [x, y] of map.rush) {
          ctx.fillStyle = '#E5484D'; ctx.strokeStyle = '#FF9A9A'; ctx.lineWidth = 2 * dpr;
          ctx.beginPath(); ctx.arc(sx(x), sy(y), 10 * dpr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          ctx.fillStyle = '#fff'; ctx.font = `700 ${10 * dpr}px Inter, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('R', sx(x), sy(y));
          label(x, y, 'Rush', '#FF9A9A', 16);
        }
      }
      if (!world || world.offline) return;
      world.bots.forEach(([n, x0, y0, r0, cid], k) => {
        if (n !== city) return;
        const [x, y, rot] = ease('b' + (cid || k), x0, y0, r0); tri(x, y, rot, 0.8, COL.bot, COL.botEdge);
      });
      const yo = you();
      world.players.forEach((p) => {
        if (p.city !== city) return;
        const mine = p === yo, c = mine ? COL.you : COL.player;
        const [x, y, rot] = ease('p' + p.name, p.x, p.y, p.rot);
        tri(x, y, rot, 1.15, c, '#0A0D11'); label(x, y, mine ? T.mpYou : p.name, c, 6);
      });
    };
    const counts = () => {
      const ps = (world && !world.offline && world.players) || [], bs = (world && !world.offline && world.bots) || [];
      for (let n = 0; n <= 4; n++) { const el = $('#mpN' + n); if (el) el.textContent = ps.filter((p) => p.city === n).length + bs.filter((b) => b[0] === n).length; }
      const np = ps.filter((p) => p.city === city).length, nb = bs.filter((b) => b[0] === city).length;
      $('#mpCount').textContent = world && !world.offline ? t('mpCount', { p: np, pl: np === 1 ? T.mpP1 : T.mpPN, b: nb, c: CITY[city] }) : '';
      $('#mpNote').textContent = world && world.offline ? T.mpOffline : '';
    };

    // ---- zoom (+ / −, the wheel) and the drag, as the Simular's: never out past the whole city
    let drag = null;
    const clamp = () => {
      $('#mpZt').textContent = z.toFixed(1).replace('.0', '') + '×';
      $('#mpZin').disabled = z >= 5.99; $('#mpZout').disabled = z <= 1.001;
      if (!map || z <= 1.001) { fit(); $('#mpZt').textContent = '1×'; return; }
      const [x0, y0, x1, y1] = map.b, w = cv.width / view.s, h = cv.height / view.s;
      view.ox = Math.max(x0 - w / 2, Math.min(x1 - w / 2, view.ox));
      view.oy = Math.max(y0 + h / 2, Math.min(y1 + h / 2, view.oy));
    };
    const zoomAt = (k, px, py) => {
      if (!view) return;
      const wx = px / view.s + view.ox, wy = view.oy - py / view.s;
      const s = Math.max(fitS, Math.min(fitS * 6, view.s * k));
      view.s = s; z = s / fitS; view.ox = wx - px / s; view.oy = wy + py / s; clamp(); draw();
    };
    $('#mpZin').onclick = () => zoomAt(1.5, cv.width / 2, cv.height / 2);
    $('#mpZout').onclick = () => zoomAt(1 / 1.5, cv.width / 2, cv.height / 2);
    cv.onwheel = (e) => {
      e.preventDefault();
      const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      zoomAt(e.deltaY < 0 ? 1.25 : 0.8, (e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr);
    };
    cv.onmousedown = (e) => { drag = { x: e.clientX, y: e.clientY, ox: view && view.ox, oy: view && view.oy }; };
    cv.onmousemove = (e) => {
      if (!drag || !view || z <= 1.001) return;
      const dpr = window.devicePixelRatio || 1;
      drag.moved = true;
      cv.style.cursor = 'grabbing';
      view.ox = drag.ox - (e.clientX - drag.x) * dpr / view.s; view.oy = drag.oy + (e.clientY - drag.y) * dpr / view.s; clamp(); draw();
    };
    cv.onmouseup = cv.onmouseleave = () => { drag = null; cv.style.cursor = ''; };
    window.addEventListener('resize', function rs() { if (!alive()) { window.removeEventListener('resize', rs); return; } view = null; clamp(); });

    // ---- the hover (user 2026-12-13): a driver: his name, his car and its V; the Rush: its time, live
    let hover = null, mouse = null;            // hover: ['bot', cid] | ['player', name] | ['rush']; mouse: [px, py] css
    const clock = (sec) => {
      sec = Math.max(0, Math.round(sec));
      const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), x = sec % 60;
      return (h ? h + ':' + String(m).padStart(2, '0') : String(m)) + ':' + String(x).padStart(2, '0');
    };
    const rushText = () => {
      const r = world && world.rush && world.rush[city];
      if (!r) return T.mpRushNone;
      const left = (r.left || 0) - (performance.now() - worldAt) / 1000;
      const zone = r.n ? ' · ' + t('mpInZone', { n: r.n }) : '';
      if (r.state === 'running') return t('mpRushRun', { t: clock(left) }) + zone;
      if (r.state === 'starting') return t('mpRushStart', { t: clock(left) }) + zone;
      return t('mpRushNext', { t: clock(left) });
    };
    const drv = (name, car, v) => `<b>${esc(name || '?')}</b>${car ? `<span>${esc(car)}${v ? ' · V' + v : ''}</span>` : ''}`;
    const tip = () => {
      const el = $('#mpTip');
      if (!el) return;
      if (!hover || !mouse || !world || world.offline) { el.hidden = true; return; }
      let html = '';
      if (hover[0] === 'rush') html = `<b>Rush</b><span class="rush">${esc(rushText())}</span>`;
      else if (hover[0] === 'bot') { const b = world.bots.find((x) => x[4] === hover[1]); if (b) html = drv(b[5], b[6], b[7]); }
      else { const p = world.players.find((x) => x.name === hover[1]); if (p) html = drv(p.name, p.car, p.v); }
      if (!html) { el.hidden = true; return; }
      if (el.innerHTML !== html) el.innerHTML = html;
      el.hidden = false;
      const box = cv.getBoundingClientRect();
      const left = Math.min(mouse[0] + 14, box.width - el.offsetWidth - 6), top = mouse[1] + 16 + el.offsetHeight > box.height ? mouse[1] - el.offsetHeight - 10 : mouse[1] + 16;
      el.style.left = Math.max(6, left) + 'px'; el.style.top = Math.max(6, top) + 'px';
    };
    const pick = (px, py) => {                  // px, py: device pixels on the canvas
      if (!view || !world || world.offline) return null;
      const dpr = window.devicePixelRatio || 1, r2 = (14 * dpr) ** 2;
      let best = null, bd = r2;
      const near = (x, y, what) => { const d = (sx(x) - px) ** 2 + (sy(y) - py) ** 2; if (d < bd) { bd = d; best = what; } };
      for (const b of world.bots) if (b[0] === city) { const e = shown['b' + (b[4] || 0)]; near(e ? e[0] : b[1], e ? e[1] : b[2], ['bot', b[4]]); }
      for (const p of world.players) if (p.city === city) { const e = shown['p' + p.name]; near(e ? e[0] : p.x, e ? e[1] : p.y, ['player', p.name]); }
      if (map && city !== 0) for (const [x, y] of map.rush) near(x, y, ['rush']);
      return best;
    };
    cv.addEventListener('mousemove', (e) => {
      const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      mouse = [e.clientX - r.left, e.clientY - r.top];
      hover = drag && drag.moved ? null : pick(mouse[0] * dpr, mouse[1] * dpr);
      cv.style.cursor = drag ? cv.style.cursor : hover ? 'pointer' : '';
      tip();
    });
    cv.addEventListener('mouseleave', () => { hover = null; mouse = null; tip(); });

    const setCity = async (n) => {
      city = n; view = null;
      $$('[data-mcity]').forEach((b) => { const on = Number(b.dataset.mcity) === n; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
      try { map = await loadMap(n); } catch { map = null; }
      if (!alive()) return;
      fit(); clamp(); counts(); draw();
    };
    $$('[data-mcity]').forEach((b) => b.onclick = () => { cityPicked = true; setCity(Number(b.dataset.mcity)); });

    const poll = async () => {
      if (!alive()) return;
      try { world = await window.odc.bots('world', 0, 0, {}); } catch (e) { world = { offline: true, why: errText(e) }; }
      worldAt = performance.now();
      if (!alive()) return;
      const yo = you();                             // first look: the city of the player in the game
      if (!cityPicked && yo && yo.city !== city) { cityPicked = true; await setCity(yo.city); }
      counts();
      setTimeout(poll, POLL);
    };
    // every frame the hover is looked for again under a still mouse too: a driver that drives away takes its box with
    // it (user 2026-12-13 18:25: "a caixa preta some quando tira acima de algo no mapa")
    (function frame() {
      if (!alive()) return;
      try { draw(); } catch (e) { console.error('mapa draw', e); }     // the loop goes on whatever one frame did
      if (mouse) {
        const dpr = window.devicePixelRatio || 1;
        hover = drag && drag.moved ? null : pick(mouse[0] * dpr, mouse[1] * dpr);
        tip();
      }
      requestAnimationFrame(frame);
    })();
    setCity(city).then(poll);
  };
})();
