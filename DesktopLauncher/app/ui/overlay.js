'use strict';
/* the bots tab over the game (backend/overlay.js; the design "openDC — Bots sobre o jogo"): the arrow, the party's bots
   with their car and what they are doing, and each bot's menu (quick car change, inventory, follow / stay, open, leave) */
(function () {
  const TX = {
    pt: { title: 'Bots da party', none: 'Nenhum bot na sua party. Chame um bot pelo chat ou pela lista de amigos.', level: 'Nível {n}',
      open: 'Abrir as opções de', close: 'Fechar', swap: 'Troca de carro rápida', inv: 'Inventário', follow: 'Seguir', openWin: 'Abrir',
      leave: 'Sair da party', garage: 'Garagem de {n}', inUse: 'em uso', loading: 'Carregando…', stay: 'PARADO',
      fFollow: 'Seguir o corredor', fFollowD: 'Vai atrás de você.', fStay: 'Ficar parado', fStayD: 'Fica onde está. Ao voltar, faz a rota até você.',
      fFarm: 'Farmar  ›', fFarmD: 'Joga sozinho: Mito e XP para ele, metade para você.',
      farmCap: 'FARMAR', ta: 'Time attack (delivery)', race: 'Corrida', rush: 'Rush', huv: 'Chase HUV (só OMD)', soon: 'em breve', onlyOmd: 'só OMD',
      raceNote: 'Entra em salas da Battle Zone e corre sem parar. Prêmio pela colocação.',
      raceSolo: 'Individual', raceTeam: 'Equipe',
      roomsCap: 'Salas que {n} pode abrir', roomsLoading: 'Lendo as salas…', roomsNone: 'Nenhuma sala da Battle Zone aceita o nível e o V do carro dele.',
      roomsErr: 'Não deu para ler as salas (servidor desligado?).', roomRule: 'V{a}–{b} · nível {c}–{d}', roomLvMax: 'V{a}–{b} · nível {c}+',
      youIn: 'você entra', youOut: 'você não entra', roomsPick: 'Ele sorteia uma destas a cada corrida.', roomsPickYou: 'Ele sorteia uma das que você também entra.',
      rewCap: 'Recompensas', rewPlace: 'EXP e Mito pela colocação; a EXP vezes o multiplicador da sala.', rewFirst: '1º de 8: +{e} exp, +{m} Mito',
      roomAny: 'Sortear', roomAnyD: 'Ele escolhe uma das salas abaixo a cada corrida.', roomHint: 'Clique em uma sala para ele abrir sempre ela.',
      rewHalf: 'Você ganha a metade do que ele ganhar.', rewCard: 'Depois do resultado: uma carta bônus (item ou Mito).',
      raceTeamNote: 'Na sua crew: crew x crew. Senão: party x party (4x4), seus bots livres vão junto. Começa quando todos chegarem.',
      rushNote: 'Espera o próximo rush da tabela e caça o HUV. Quem derrubar leva o Mito da cidade.',
      huvNote: 'Chama todos os bots OMD da party: vão sozinhos atrás dos HUVs e repetem sem parar.',
      city: 'Cidade', station: 'Station', job: 'Entrega', gold: 'ouro em {s} s', start: 'Começar',
      taNote: 'Repete sem parar, com o carro do bot.', stop: 'Parar de farmar (termina o que está fazendo; clique de novo para parar na hora)', loadingJobs: 'Lendo as entregas…', noJobs: 'Nenhuma entrega encontrada.', no_sticker: 'Delivery ainda bloqueado para os bots: pegue o sticker de delivery (Rookie Mission 5/5, Station 1 de Moon Palace).', station_locked: 'Nenhuma station liberada para os bots ainda.',
      formation: 'Formação', formCap: 'FORMAÇÃO PARADOS',
      forms: { padrao: ['Padrão', 'Dois atrás lado a lado, um atrás deles'], fila: ['Em fila', 'Um atrás do outro'],
        lado: ['Lado a lado', 'Na mesma linha que você'], escolta: ['Escolta', 'Um de cada lado, um atrás'],
        diagonal: ['Diagonal', 'Escalonados para um lado'] },
      err: { not_omd: 'Chase HUV é só para bots OMD.', busy: 'Ele já está ocupado.', car_current: 'Esse carro já está em uso.', no_car: 'Esse carro não está mais na garagem.',
        not_party: 'Esse bot não está mais na sua party.', not_online: 'Você não está no jogo.', bad: 'Não deu certo.',
        no_job: 'Essa entrega não existe aqui.', no_way: 'O bot não acha caminho para essa entrega.' },
      steps: {} },
    en: { title: 'Party bots', none: 'No bot in your party. Call a bot in the chat or from your friend list.', level: 'Level {n}',
      open: 'Open the options of', close: 'Close', swap: 'Quick car change', inv: 'Inventory', follow: 'Follow', openWin: 'Open',
      leave: 'Leave the party', garage: '{n}\'s garage', inUse: 'in use', loading: 'Loading…', stay: 'STAYING',
      fFollow: 'Follow the runner', fFollowD: 'Comes after you.', fStay: 'Stay', fStayD: 'Stays where it is. Called back, it drives to you.',
      fFarm: 'Farm  ›', fFarmD: 'Plays on its own: Mito and EXP for it, half for you.',
      farmCap: 'FARM', ta: 'Time attack (delivery)', race: 'Race', rush: 'Rush', huv: 'Chase HUV (OMD only)', soon: 'soon', onlyOmd: 'OMD only',
      raceNote: 'Joins Battle Zone rooms and races without end. Prize by placing.',
      raceSolo: 'Individual', raceTeam: 'Team',
      roomsCap: 'Rooms {n} can open', roomsLoading: 'Reading the rooms…', roomsNone: 'No Battle Zone room takes its level and car V.',
      roomsErr: 'Could not read the rooms (server off?).', roomRule: 'V{a}–{b} · level {c}–{d}', roomLvMax: 'V{a}–{b} · level {c}+',
      youIn: 'you can join', youOut: 'you cannot join', roomsPick: 'It draws one of these for each race.', roomsPickYou: 'It draws one of those you can join too.',
      rewCap: 'Rewards', rewPlace: 'EXP and Mito by placing; the EXP times the room\'s multiplier.', rewFirst: '1st of 8: +{e} EXP, +{m} Mito',
      roomAny: 'Draw', roomAnyD: 'It picks one of the rooms below for each race.', roomHint: 'Click a room to have it always open that one.',
      rewHalf: 'You get half of what it gets.', rewCard: 'After the result: a bonus card (an item or Mito).',
      raceTeamNote: 'In your crew: crew vs crew. Otherwise: party vs party (4v4), your free bots go along. Starts when all are in.',
      rushNote: 'Waits for the next rush of the schedule and hunts the HUV. Whoever downs it gets the city\'s Mito.',
      huvNote: 'Calls every OMD bot of the party: they go after the HUVs on their own and repeat without end.',
      city: 'City', station: 'Station', job: 'Delivery', gold: 'gold in {s} s', start: 'Start',
      taNote: 'Repeats without end, with the bot\'s car.', stop: 'Stop farming (it ends what it is doing; click again to stop at once)', loadingJobs: 'Reading the deliveries…', noJobs: 'No delivery found.', no_sticker: 'Deliveries still locked for the bots: get the delivery sticker (Rookie Mission 5/5, Moon Palace Station 1).', station_locked: 'No station open for the bots yet.',
      formation: 'Formation', formCap: 'FORMATION WHEN STOPPED',
      forms: { padrao: ['Standard', 'Two side by side behind, one behind them'], fila: ['Line', 'One behind the other'],
        lado: ['Abreast', 'In line with you'], escolta: ['Escort', 'One on each side, one behind'],
        diagonal: ['Echelon', 'Staggered to one side'] },
      err: { not_omd: 'Chase HUV is for OMD bots only.', busy: 'It is already busy.', car_current: 'That car is already in use.', no_car: 'That car is no longer in the garage.',
        not_party: 'That bot is no longer in your party.', not_online: 'You are not in the game.', bad: 'That did not work.',
        no_job: 'That delivery does not exist here.', no_way: 'The bot finds no way for that delivery.' },
      steps: { 'Indo para a station': 'Going to the station', 'Entrando na station': 'Going into the station', 'Indo para a garagem': 'Going to the garage',
        'Selecionando o carro': 'Picking the car', 'Trocando de carro': 'Changing car', 'Voltando para a cidade': 'Back to the city', 'Indo até você': 'Coming to you' } },
  };
  TX.ru = Object.assign({}, TX.en, {
   "title": "Боты группы",
   "none": "В вашей группе нет ботов. Позовите бота в чате или из списка друзей.",
   "level": "Уровень {n}",
   "open": "Открыть параметры",
   "close": "Закрыть",
   "swap": "Быстрая смена машины",
   "inv": "Инвентарь",
   "follow": "Следовать",
   "openWin": "Открыть",
   "leave": "Выйти из группы",
   "garage": "Гараж {n}",
   "inUse": "используется",
   "loading": "Загрузка…",
   "stay": "СТОИТ",
   "fFollow": "Следовать за игроком",
   "fFollowD": "Едет за вами.",
   "fStay": "Стоять",
   "fStayD": "Остаётся на месте. Если позвать, поедет к вам.",
   "fFarm": "Фарм  ›",
   "fFarmD": "Играет сам: Mito и опыт ему, половина вам.",
   "farmCap": "ФАРМ",
   "ta": "Time attack (доставка)",
   "race": "Гонка",
   "rush": "Rush",
   "huv": "Погоня HUV (только OMD)",
   "soon": "скоро",
   "onlyOmd": "только OMD",
   "raceNote": "Входит в комнаты Battle Zone и гоняет без конца. Приз за место.",
   "raceSolo": "Одиночная",
   "raceTeam": "Командная",
   "roomsCap": "Комнаты, которые может открыть {n}",
   "roomsLoading": "Читаем комнаты…",
   "roomsNone": "Ни одна комната Battle Zone не подходит под его уровень и V машины.",
   "roomsErr": "Не удалось прочитать комнаты (сервер выключен?).",
   "roomRule": "V{a}–{b} · уровень {c}–{d}",
   "roomLvMax": "V{a}–{b} · уровень {c}+",
   "youIn": "вы можете войти",
   "youOut": "вы не можете войти",
   "roomsPick": "Для каждой гонки он выбирает одну из них.",
   "roomsPickYou": "Он выбирает одну из тех, куда можете войти и вы.",
   "rewCap": "Награды",
   "rewPlace": "Опыт и Mito за место; опыт умножается на множитель комнаты.",
   "rewFirst": "1-й из 8: +{e} опыта, +{m} Mito",
   "roomAny": "Случайно",
   "roomAnyD": "Для каждой гонки он выбирает одну из комнат ниже.",
   "roomHint": "Нажмите на комнату, чтобы он всегда открывал её.",
   "rewHalf": "Вы получаете половину того, что получает он.",
   "rewCard": "После результата: бонусная карта (предмет или Mito).",
   "raceTeamNote": "В вашей команде: команда против команды. Иначе: группа против группы (4 на 4), ваши свободные боты идут с ним. Начинается, когда все на месте.",
   "rushNote": "Ждёт следующего Rush по расписанию и охотится на HUV. Кто его собьёт, получает Mito города.",
   "huvNote": "Зовёт всех ботов OMD из группы: они сами гоняются за HUV и повторяют без конца.",
   "city": "Город",
   "station": "Станция",
   "job": "Доставка",
   "gold": "золото за {s} с",
   "start": "Начать",
   "taNote": "Повторяет без конца, на машине бота.",
   "stop": "Прекратить фарм (закончит текущее; нажмите ещё раз, чтобы остановить сразу)",
   "loadingJobs": "Читаем доставки…",
   "noJobs": "Доставки не найдены.",
   "no_sticker": "Доставки для ботов ещё закрыты: получите наклейку доставки (Rookie Mission 5/5, Moon Palace Station 1).",
   "station_locked": "Для ботов пока не открыта ни одна станция.",
   "formation": "Построение",
   "formCap": "ПОСТРОЕНИЕ ПРИ ОСТАНОВКЕ",
   "forms": {
    "padrao": [
     "Стандарт",
     "Двое рядом сзади, один за ними"
    ],
    "fila": [
     "Колонна",
     "Друг за другом"
    ],
    "lado": [
     "Шеренга",
     "В ряд с вами"
    ],
    "escolta": [
     "Эскорт",
     "По одному с каждой стороны, один сзади"
    ],
    "diagonal": [
     "Уступ",
     "Лесенкой в одну сторону"
    ]
   },
   "err": {
    "not_omd": "Погоня HUV только для ботов OMD.",
    "busy": "Он уже занят.",
    "car_current": "Эта машина уже используется.",
    "no_car": "Этой машины больше нет в гараже.",
    "not_party": "Этого бота больше нет в вашей группе.",
    "not_online": "Вы не в игре.",
    "bad": "Не получилось.",
    "no_job": "Здесь нет такой доставки.",
    "no_way": "Бот не находит дорогу к этой доставке."
   },
   "steps": {
    "Indo para a station": "Едет на станцию",
    "Entrando na station": "Заезжает на станцию",
    "Indo para a garagem": "Едет в гараж",
    "Selecionando o carro": "Выбирает машину",
    "Trocando de carro": "Меняет машину",
    "Voltando para a cidade": "Возвращается в город",
    "Indo até você": "Едет к вам"
   }
  });   // (user 2026-12-29)
  const $ = (q) => document.querySelector(q);
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ARROW = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
  const SIL = '<svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="24" r="12"/><path d="M10 60c2-14 11-20 22-20s20 6 22 20z"/></svg>';
  let last = null, wasOpen = false;
  const ui = { menu: null, sub: null, garage: null, msg: '', form: false, farm: false, jobs: null, pick: { kind: 'ta', city: 0, station: '', job: -1 } };
  const CITY_NAMES = { 1: 'Moon Palace', 2: 'Koinonia', 3: 'Cras', 4: 'Oros' };
  // botcity.FORMATIONS: (metres behind, metres to the left) of bots 1-3
  const FORMS = { padrao: [[7, -3], [7, 3], [14, 0]], fila: [[7, 0], [14, 0], [21, 0]], lado: [[0, -4.5], [0, 4.5], [0, -9]],
    escolta: [[0, -5], [0, 5], [9, 0]], diagonal: [[6, -4], [12, -8], [18, -12]] };
  const formPic = (k) => `<svg width="56" height="44" viewBox="0 0 56 44" aria-hidden="true"><path d="M28 4l4 7h-8z" fill="#FF9A45"/>${
    FORMS[k].map(([b, sd]) => `<circle cx="${28 - sd * 2.2}" cy="${9 + b * 1.6}" r="3.2" fill="#E8ECF2"/>`).join('')}</svg>`;
  $('#form').onclick = () => { ui.form = !ui.form; ui.menu = null; ui.sub = null; ui.msg = ''; draw(); };   // the bot whose menu is open, 'cars' | 'follow'

  // ---- the tab: a click opens the list, a drag moves it up / down the game's left side
  const tab = $('#tab');
  let press = null;
  tab.addEventListener('pointerdown', (e) => { if (e.button !== 0) return; press = { y: e.screenY, moved: false }; tab.setPointerCapture(e.pointerId); window.ov.dragStart(); });
  tab.addEventListener('pointermove', (e) => {
    if (!press) return;
    const dy = e.screenY - press.y;
    if (!press.moved && Math.abs(dy) < 5) return;
    press.moved = true; tab.classList.add('drag');
    window.ov.drag(dy);
  });
  tab.addEventListener('pointerup', () => { if (!press) return; const moved = press.moved; press = null; tab.classList.remove('drag'); if (moved) window.ov.dragEnd(); else window.ov.toggle(); });
  tab.addEventListener('pointercancel', () => { if (press && press.moved) window.ov.dragEnd(); press = null; tab.classList.remove('drag'); });
  tab.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); window.ov.toggle(); } });
  tab.onclick = (e) => e.preventDefault();
  $('#close').onclick = () => { closeMenu(); window.ov.toggle(); };
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !document.body.classList.contains('open')) return;
    if (ui.sub) { ui.sub = null; draw(); } else if (ui.menu || ui.form) closeMenu(); else window.ov.toggle();
  });
  // a click on the empty part of the window closes the menus
  document.addEventListener('pointerdown', (e) => { if ((ui.menu || ui.form) && [document.body, document.documentElement, $('#wrap')].includes(e.target)) closeMenu(); });

  // ---- the faces (face:omdN / face:rooN, the game's DDS picture cut by its uv), once each
  const FACES = new Map();
  const faceKey = (b) => `face:${b.side || 'omd'}${[1, 5, 2, 6, 3, 7, 4, 8][Math.max(0, b.avatar || 0) % 8]}`;
  async function loadFaces(keys) {
    const need = keys.filter((k) => !FACES.has(k));
    if (!need.length) return;
    need.forEach((k) => FACES.set(k, ''));
    let got = {};
    try { got = await window.ov.icons(need); } catch { return; }
    for (const [k, e] of Object.entries(got)) {
      try {
        const img = window.DDS.decode(Uint8Array.from(atob(e.dds), (c) => c.charCodeAt(0)));
        const full = document.createElement('canvas'); full.width = img.w; full.height = img.h;
        full.getContext('2d').putImageData(new ImageData(img.data, img.w, img.h), 0, 0);
        const [u0, v0, u1, v1] = e.uv;
        const sx = Math.round(u0 * img.w), sy = Math.round(v0 * img.h);
        const sw = Math.max(1, Math.round((u1 - u0) * img.w)), sh = Math.max(1, Math.round((v1 - v0) * img.h));
        const cv = document.createElement('canvas'); cv.width = sw; cv.height = sh;
        cv.getContext('2d').drawImage(full, sx, sy, sw, sh, 0, 0, sw, sh);
        FACES.set(k, cv.toDataURL());
      } catch { /* stays the silhouette */ }
    }
    if (last) draw();
  }

  function closeMenu() { ui.menu = null; ui.sub = null; ui.garage = null; ui.msg = ''; ui.form = false; ui.farm = false; draw(); }
  const T = () => TX[(last && last.lang) || 'pt'] || TX.pt;
  const stepText = (s) => (window.botStatusText ? window.botStatusText(s, (last && last.lang) || 'pt') : T().steps[s] || s);
  const busy = (b) => b.status && b.status !== 'Parado';
  const errText = (r) => T().err[String((r && r.text) || '').split(/\s/)[0]] || T().err.bad;

  async function botDo(what, cid, arg) {
    const r = await window.ov.bot(what, cid, arg);
    if (!r || !r.ok) { ui.msg = errText(r); draw(); return null; }
    return r;
  }
  async function loadRooms(cid) {              // Farm > Corrida: the rooms this bot may open (botctl rooms; 2026-12-28)
    ui.rooms = { cid, data: null };
    let d = null;
    try { d = await window.ov.rooms(cid); } catch { d = null; }
    if (!ui.rooms || ui.rooms.cid !== cid) return;
    ui.rooms.data = d || 'err';
    ui.farmDirty = true;
    draw();
  }
  const roomPick = {};                          // bot cid -> the section key picked ('' = drawn)
  function roomOf(cid, r) {
    const d = r || (ui.rooms && ui.rooms.cid === cid ? ui.rooms.data : null);
    return d && d !== 'err' && d.rooms.some((x) => x.key === roomPick[cid]) ? roomPick[cid] : '';
  }
  function roomsHtml(t, bot) {
    const r = ui.rooms && ui.rooms.cid === bot.cid ? ui.rooms.data : null;
    let body;
    if (r == null) body = `<div class="rnote" role="status">${esc(t.roomsLoading)}</div>`;
    else if (r === 'err') body = `<div class="rnote">${esc(t.roomsErr)}</div>`;
    else if (!r.rooms.length) body = `<div class="rnote">${esc(t.roomsNone)}</div>`;
    else {
      const fill = (s, x) => s.replace('{a}', x.v[0]).replace('{b}', x.v[1]).replace('{c}', x.lv[0]).replace('{d}', x.lv[1]);
      const cur = roomOf(bot.cid, r);
      const opt = (key, inner, cls) => `<li><button class="ropt${cls ? ' ' + cls : ''}${cur === key ? ' on' : ''}" data-room="${esc(key)}" role="radio" aria-checked="${cur === key}">${inner}</button></li>`;
      body = `<ul class="rlist" role="radiogroup" aria-label="${esc(t.roomsCap.replace('{n}', bot.name))}">`
        + opt('', `<span class="rn">${esc(t.roomAny)}</span><span class="rr">${esc(r.rooms.some((x) => !x.pick) ? t.roomsPickYou : t.roomAnyD)}</span>`, 'any')
        + r.rooms.map((x) => opt(x.key, `<span class="rn">${esc(x.name)}</span><span class="rx">x${esc(x.x)}</span>`
        + `<span class="rr">${esc(fill(x.lv[1] >= 999 ? t.roomLvMax : t.roomRule, x))}${x.you == null ? '' : ` · <b class="${x.you ? 'yin' : 'yout'}">${esc(x.you ? t.youIn : t.youOut)}</b>`}</span>`
        + `<span class="rr">${esc(t.rewFirst.replace('{e}', x.exp).replace('{m}', x.mito))}</span>`, x.pick ? '' : 'off')).join('') + '</ul>'
        + `<div class="rnote">${esc(t.roomHint)}</div>`;
    }
    return `<div class="rooms"><div class="rcap">${esc(t.roomsCap.replace('{n}', bot.name))}</div>${body}`
      + `<div class="rcap">${esc(t.rewCap)}</div><div class="rnote">${esc(t.rewPlace)} ${esc(t.rewHalf)} ${esc(t.rewCard)}</div></div>`;
  }
  async function loadJobs() {                   // each time the panel opens: what his story opened may have grown
    ui.jobs = null; ui.jobsLock = '';
    try { const r = await window.ov.jobs(); ui.jobs = r.list || []; ui.jobsLock = r.locked || ''; } catch { ui.jobs = []; }
    ui.farmDirty = true;
    draw();
  }
  async function openCars(cid) {
    ui.sub = 'cars'; ui.garage = null; ui.msg = ''; draw();
    const r = await botDo('garage', cid);
    if (!r || ui.menu !== cid) return;
    ui.garage = r.text.split('\n').filter(Boolean).map((l) => { const [id, , name, grade, cur] = l.split('\t'); return { id: Number(id), name, grade: Number(grade) || 1, cur: cur === '1' }; });
    draw();
  }

  // the booster under the level (user 2026-12-13 "a barra minuscula de booster abaixo dos niveis dos bots,
  // sincroniza do cliente e do simular"): the server's gauge (botctl party: botfarm.nitro, the Simular's own) every
  // second, moved on here between two reads: on, it empties in `lasts` s; else it fills in `refill` s
  const nitro = {};            // cid -> {g, st, lasts, refill, at}
  const NB = (b) => `<span class="nbw"><span class="nb" data-nb="${b.cid}" role="img" aria-label="Booster"><i></i></span><em class="mph" data-mph="${b.cid}"></em></span>`;
  window.ov.onNitro && window.ov.onNitro((d) => {
    const now = performance.now();
    for (const [cid, [g, st, lasts, refill, mph]] of Object.entries(d || {})) nitro[cid] = { g, st, lasts, refill, mph, at: now };
  });
  function nitroNow(n, now) {
    const dt = (now - n.at) / 1000;
    if (n.st === 'on') {
      const g = n.g - dt / Math.max(0.1, n.lasts);
      return g > 0 ? [g, 'on'] : [Math.min(1, (-g) * n.lasts / Math.max(0.1, n.refill)), 'charge'];
    }
    const g = Math.min(1, n.g + dt / Math.max(0.1, n.refill));
    return g >= 0.995 ? [1, 'ready'] : [g, n.st === 'ready' ? 'refill' : n.st];
  }
  (function bars() {
    const now = performance.now();
    for (const el of document.querySelectorAll('.nb[data-nb]')) {
      const n = nitro[el.dataset.nb];
      if (!n) { el.style.visibility = 'hidden'; continue; }
      const [g, st] = nitroNow(n, now);
      el.style.visibility = '';
      if (el.className !== 'nb ' + st) el.className = 'nb ' + st;
      el.firstChild.style.width = (100 * g).toFixed(1) + '%';
      el.setAttribute('aria-label', 'Booster ' + Math.round(100 * g) + '%');
    }
    for (const el of document.querySelectorAll('.mph[data-mph]')) {     // its speed now, every second (the server's)
      const n = nitro[el.dataset.mph], txt = n && n.mph != null ? Math.round(n.mph) + ' mph' : '';
      if (el.textContent !== txt) el.textContent = txt;
    }
    requestAnimationFrame(bars);
  })();

  function rowHtml(b, t) {
    const face = FACES.get(faceKey(b));
    const pic = `<span class="face" aria-hidden="true">${face ? `<img src="${face}" alt="">` : SIL}</span>`;
    if (b.mode === 'farm') {                    // farming: what it does, and only a stop button
      return `<div class="bot" data-row="${b.cid}">${pic}<span class="info" role="status"><span class="top"><b>${esc(b.name)}</b></span>
        <span class="sub farm"><i class="live" aria-hidden="true"></i>${esc(stepText(b.status || ''))}</span>${NB(b)}</span>
        <button class="more stop" data-stop="${b.cid}" aria-label="${esc(t.stop)}: ${esc(b.name)}" title="${esc(t.stop)}"><svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/></svg></button></div>`;
    }
    if (busy(b)) {
      return `<div class="bot" data-row="${b.cid}">${pic}<span class="info busy" role="status"><b>${esc(b.name)}</b>
        <span class="sub">${esc(stepText(b.status))}<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span></span></span></div>`;
    }
    const tag = b.mode === 'stay' ? `<span class="tag">${esc(t.stay)}</span>` : '';
    const car = b.car ? ` · ${esc(b.car)} V${b.grade}` : '';
    return `<div class="bot${ui.menu === b.cid ? ' on' : ''}" data-row="${b.cid}">${pic}<span class="info">
      <span class="top"><b>${esc(b.name)}</b>${tag}</span><span class="sub">${esc(t.level.replace('{n}', b.level))}${car}</span>${NB(b)}</span>
      <button class="more" data-more="${b.cid}" aria-haspopup="menu" aria-expanded="${ui.menu === b.cid}" aria-label="${esc(t.open)} ${esc(b.name)}">${ARROW}</button></div>`;
  }

  function draw() {
    const s = last;
    if (!s) return;
    const t = T();
    const focusKey = document.activeElement && document.activeElement.dataset ? Object.entries(document.activeElement.dataset)[0] : null;
    document.body.classList.toggle('open', !!s.open);
    $('#title').textContent = t.title;
    $('#close').setAttribute('aria-label', t.close);
    $('#count').textContent = s.party.length ? String(s.party.length) : '';
    tab.setAttribute('aria-label', `${t.title} (${s.party.length})`);
    const bot = s.party.find((b) => b.cid === ui.menu);
    if (ui.menu && (!bot || busy(bot))) { ui.menu = null; ui.sub = null; ui.farm = false; }       // gone, or busy now
    $('#list').innerHTML = s.party.length ? s.party.map((b) => rowHtml(b, t)).join('') : `<div class="none">${esc(t.none)}</div>`;
    document.querySelectorAll('[data-stop]').forEach((el) => {
      el.onclick = async () => { await botDo('farm', Number(el.dataset.stop), 'stop'); };
    });
    document.querySelectorAll('[data-more]').forEach((el) => {
      el.onclick = () => { const cid = Number(el.dataset.more); if (ui.menu === cid) closeMenu(); else { ui.menu = cid; ui.sub = null; ui.msg = ''; ui.form = false; draw(); } };
    });
    // the menu, beside the bot's row
    const menu = $('#menu'), sub = $('#sub');
    const row = ui.menu && document.querySelector(`[data-row="${ui.menu}"]`);
    if (!row || !s.open) { menu.hidden = true; sub.hidden = true; }
    else {
      const top = row.getBoundingClientRect().top;
      menu.hidden = false; menu.style.top = Math.max(0, top - 6) + 'px';
      const items = [['1', t.swap + '  ›', 'swap', ui.sub === 'cars'], ['2', t.inv, 'inv'], ['3', t.follow + '  ›', 'follow', ui.sub === 'follow'],
        ['4', t.openWin, 'open'], ['5', t.leave, 'leave']];
      menu.innerHTML = items.map(([k, l, a, on]) => `<button class="mi${on ? ' on' : ''}${a === 'leave' ? ' red' : ''}" role="menuitem" data-act="${a}"><span class="k">${k}</span><span class="l">${esc(l)}</span></button>`).join('')
        + (ui.msg && !ui.sub ? `<div class="msg" role="alert">${esc(ui.msg)}</div>` : '');
      menu.querySelectorAll('[data-act]').forEach((el) => { el.onclick = () => act(el.dataset.act, bot); });
      if (!ui.sub) sub.hidden = true;
      else {
        sub.hidden = false; sub.style.top = Math.max(0, top - 6 + (ui.sub === 'follow' ? 84 : 0)) + 'px';
        if (ui.sub === 'cars') {
          sub.innerHTML = `<div class="cap">${esc(t.garage.replace('{n}', bot.name).toUpperCase())}</div>`
            + (ui.garage ? ui.garage.map((c) => `<button class="mi" role="menuitem" data-car="${c.id}" ${c.cur ? 'aria-disabled="true"' : ''}>
              <span class="l">${esc(c.name)} <span class="r">V${c.grade}</span></span>${c.cur ? `<span class="r">${esc(t.inUse)}</span>` : ''}</button>`).join('')
              : `<div class="cap" role="status">${esc(t.loading)}</div>`)
            + (ui.msg ? `<div class="msg" role="alert">${esc(ui.msg)}</div>` : '');
          sub.querySelectorAll('[data-car]').forEach((el) => {
            el.onclick = async () => {
              if (el.getAttribute('aria-disabled') === 'true') return;
              const cid = bot.cid;
              if (await botDo('swap', cid, Number(el.dataset.car))) closeMenu();
            };
          });
        } else {
          const opt = (k, l, d, cur, off) => `<button class="mi two${cur ? ' cur' : ''}" role="menuitemradio" aria-checked="${!!cur}" data-mode="${k}" ${off ? 'aria-disabled="true"' : ''}><b>${esc(l)}</b><small>${esc(d)}</small></button>`;
          sub.innerHTML = opt('follow', t.fFollow, t.fFollowD, bot.mode === 'follow') + opt('stay', t.fStay, t.fStayD, bot.mode === 'stay')
            + opt('farm', t.fFarm, t.fFarmD, ui.farm) + (ui.msg && !ui.farm ? `<div class="msg" role="alert">${esc(ui.msg)}</div>` : '');
          sub.querySelectorAll('[data-mode]').forEach((el) => {
            el.onclick = async () => {
              const m = el.dataset.mode;
              if (m === 'farm') { ui.farm = !ui.farm; ui.msg = ''; if (ui.farm) { ui.rooms = null; loadJobs(); } draw(); return; }
              if (await botDo('mode', bot.cid, m)) closeMenu();
            };
          });
        }
      }
    }
    // the farm panel (Seguir > Farmar): the kinds, and for the time attack the city, the station and the delivery
    const fp = $('#farm');
    if (!ui.farm || !bot || ui.sub !== 'follow' || sub.hidden) fp.hidden = true;
    else if (fp.hidden || !fp.contains(document.activeElement) || ui.farmDirty) {   // (not under an open dropdown)
      ui.farmDirty = false;
      fp.hidden = false;
      fp.style.top = sub.style.top;
      const jobs = ui.jobs || [];
      const cities = [...new Set(jobs.map((j) => j.city))].sort();
      if (!cities.includes(ui.pick.city)) ui.pick.city = cities[0] || 0;
      const stations = [...new Set(jobs.filter((j) => j.city === ui.pick.city).map((j) => j.station))];
      if (!stations.includes(ui.pick.station)) ui.pick.station = stations[0] || '';
      const list = jobs.filter((j) => j.city === ui.pick.city && j.station === ui.pick.station);
      if (!list.some((j) => j.idx === ui.pick.job)) ui.pick.job = list.length ? list[0].idx : -1;
      if (ui.pick.kind === 'race' && (!ui.rooms || ui.rooms.cid !== bot.cid)) loadRooms(bot.cid);
      const roo = bot.side === 'roo';
      if (roo && ui.pick.kind === 'huv') ui.pick.kind = 'ta';
      const kind = (k) => {
        const off = k === 'huv' && roo, cur = ui.pick.kind === k;
        return `<button class="mi${cur ? ' on' : ''}" data-kind="${k}" role="radio" aria-checked="${cur}" ${off ? 'aria-disabled="true"' : ''}><span class="l">${esc(t[k])}</span>${off ? `<span class="r">${esc(t.onlyOmd)}</span>` : ''}</button>`;
      };
      const sel = (id, label, opts) => `<label class="fl">${esc(label)}<select id="${id}">${opts}</select></label>`;
      const other = ui.pick.kind !== 'ta';
      const keepScroll = fp.scrollTop;
      fp.innerHTML = `<div class="cap">${esc(t.farmCap)}</div><div role="radiogroup">${kind('ta')}${kind('race')}${kind('rush')}${kind('huv')}</div><div class="fsep"></div>`
        + (other ? (ui.pick.kind === 'race'      // individual or team (user 2026-12-16 06:13: "no script tambem")
          ? `<div class="fseg" role="radiogroup">${['solo', 'team'].map((m) => `<button class="fs${(ui.pick.team ? 'team' : 'solo') === m ? ' on' : ''}" data-race="${m}" role="radio" aria-checked="${(ui.pick.team ? 'team' : 'solo') === m}">${esc(m === 'team' ? t.raceTeam : t.raceSolo)}</button>`).join('')}</div>`
            + `<small class="fnote">${esc(ui.pick.team ? t.raceTeamNote : t.raceNote)}</small>` + roomsHtml(t, bot) : `<small class="fnote">${esc(t[ui.pick.kind + 'Note'])}</small>`)
          + `<button class="go" id="fGo">${esc(t.start)}</button>` : ui.jobs == null ? `<div class="cap" role="status">${esc(t.loadingJobs)}</div>` : !jobs.length ? `<div class="msg">${esc(ui.jobsLock ? t[ui.jobsLock] : t.noJobs)}</div>` :
          sel('fCity', t.city, cities.map((c) => `<option value="${c}" ${c === ui.pick.city ? 'selected' : ''}>${esc(CITY_NAMES[c] || 'Cidade ' + c)}</option>`).join(''))
          + sel('fStation', t.station, stations.map((x) => `<option ${x === ui.pick.station ? 'selected' : ''}>${esc(x)}</option>`).join(''))
          + sel('fJob', t.job, list.map((j) => `<option value="${j.idx}" ${j.idx === ui.pick.job ? 'selected' : ''}>${esc(j.title)} (${esc(t.gold.replace('{s}', j.gold))})</option>`).join(''))
          + `<small class="fnote">${esc(t.taNote)}</small><button class="go" id="fGo">${esc(t.start)}</button>`)
        + (ui.msg ? `<div class="msg" role="alert">${esc(ui.msg)}</div>` : '');
      fp.scrollTop = keepScroll;
      const on = (id, f) => { const el = $('#' + id); if (el) el.onchange = () => { f(el.value); ui.farmDirty = true; draw(); }; };
      on('fCity', (v) => { ui.pick.city = Number(v); });
      on('fStation', (v) => { ui.pick.station = v; });
      on('fJob', (v) => { ui.pick.job = Number(v); });
      const go = $('#fGo');
      fp.querySelectorAll('[data-room]').forEach((el) => {
        el.onclick = () => { roomPick[bot.cid] = el.dataset.room; ui.farmDirty = true; draw(); };
      });
      fp.querySelectorAll('[data-race]').forEach((el) => {
        el.onclick = () => { ui.pick.team = el.dataset.race === 'team'; ui.msg = ''; ui.farmDirty = true; draw(); };
      });
      fp.querySelectorAll('[data-kind]').forEach((el) => {
        el.onclick = () => { if (el.getAttribute('aria-disabled') === 'true') return; ui.pick.kind = el.dataset.kind; ui.msg = ''; ui.farmDirty = true; draw(); };
      });
      if (go) go.onclick = async () => {
        let arg = other ? (ui.pick.kind === 'race' && ui.pick.team ? 'raceteam' : ui.pick.kind) : ui.pick.job >= 0 ? 'ta ' + ui.pick.job : null;
        if (other && ui.pick.kind === 'race' && roomOf(bot.cid)) arg += ' ' + roomOf(bot.cid);
        if (arg && await botDo('farm', bot.cid, arg)) closeMenu();
      };
    }
    // the formation menu (the head's button): where the party's bots stop around the player
    const fm = $('#fmenu');
    $('#form').setAttribute('aria-label', t.formation);
    $('#form').setAttribute('aria-expanded', String(!!ui.form));
    $('#form').hidden = !s.party.length;
    if (!ui.form || !s.open || !s.party.length) fm.hidden = true;
    else {
      fm.hidden = false;
      fm.innerHTML = `<div class="cap">${esc(t.formCap)}</div>` + Object.keys(FORMS).map((k) => `<button class="fo${s.formation === k ? ' cur' : ''}" role="menuitemradio" aria-checked="${s.formation === k}" data-form="${k}">
        ${formPic(k)}<span><b>${esc(t.forms[k][0])}</b><small>${esc(t.forms[k][1])}</small></span></button>`).join('')
        + (ui.msg ? `<div class="msg" role="alert">${esc(ui.msg)}</div>` : '');
      fm.querySelectorAll('[data-form]').forEach((el) => {
        el.onclick = async () => {
          const r = await window.ov.formation(el.dataset.form);
          if (!r || !r.ok) { ui.msg = errText(r); draw(); return; }
          closeMenu();
        };
      });
    }
    // keep the focus where it was (the list is drawn again every second or two)
    if (focusKey) { const f = document.querySelector(`[data-${focusKey[0]}="${focusKey[1]}"]`); if (f) f.focus(); }
    else if (s.open && !wasOpen) { const f = document.querySelector('.more') || $('#close'); f.focus(); }
    wasOpen = !!s.open;
    // a menu that would go below the game window moves up (user 2026-12-06 18:48: the farm panel's Start was cut)
    if (s.open && s.maxH) {
      for (const el of [menu, sub, fp, fm]) {
        if (el.hidden) continue;
        if (el === fp) el.style.maxHeight = s.maxH + 'px';    // taller than the game: it scrolls (user 2026-12-28 19:06)
        const r = el.getBoundingClientRect();
        if (r.bottom > s.maxH) el.style.top = Math.max(0, r.top - (r.bottom - s.maxH)) + 'px';
      }
    }
    // the room the open list and its menus take: the window's size (backend/overlay.js)
    if (s.open) {
      let w = 0, h = 0;
      for (const el of [$('#panel'), menu, sub, fm, fp]) {
        if (el.hidden) continue;
        const r = el.getBoundingClientRect();
        w = Math.max(w, r.right); h = Math.max(h, r.bottom);
      }
      window.ov.size(w + 2, h + 2);         // every time: the backend may have lost it (a close / reopen)
    }
    loadFaces(s.party.map(faceKey));
  }

  async function act(a, bot) {
    if (!bot) return;
    if (a === 'swap') { if (ui.sub === 'cars') { ui.sub = null; draw(); } else openCars(bot.cid); return; }
    if (a === 'follow') { ui.sub = ui.sub === 'follow' ? null : 'follow'; ui.msg = ''; draw(); return; }
    if (a === 'inv') { closeMenu(); window.ov.inv(bot.cid); return; }
    if (a === 'open') { closeMenu(); window.ov.pick(bot.cid); return; }
    if (a === 'leave') { if (await botDo('leave', bot.cid)) closeMenu(); }
  }

  window.ov.onState((s) => { last = s; draw(); });
})();
