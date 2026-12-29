'use strict';
/* The bot window's "Simular" (user 2026-12-07, laid out as the design "Simulate"): the city map with the player, his
   party bots and the city's other bots live (botctl sim, polled every second), and orders for the party bots
   (botctl farm / mode / goto). Selected bot white, the other party bots blue, rush / HUV red, other bots grey.
   Works only with the player in the game: the bots are drawn where the player's game draws them.
   The polls never show the launcher's loading screen (preload.js QUIET). The map is a canvas; the side is redrawn
   only when what it shows changed (so a click or a select is never lost under a redraw). */
(function () {
  const X = {
    pt: {
      smTitle: 'Mapa', smSub: '{c} · escolha um bot e mande fazer algo', smBack: 'Voltar para a janela do bot', smYou: 'Você',
      smOffline: 'Não consegui ler os bots: o servidor está ligado?', smElsewhere: 'Você está em {c}: os bots aparecem no mapa dessa cidade.',
      smParty: 'Bots da party', smNone: 'Nenhum bot na party.', smSend: 'Mandar {n} para ({c})', smThe3: 'os 3', smJob: 'Entrega',
      smDelivery: 'Delivery', smRace: 'Corrida', smRush: 'Rush', smHuv: 'Chase HUV', smOmd: 'Só para bots OMD (os Roo ficam de fora)',
      smRaceAsk: 'Corrida:', smRaceSolo: 'Individual', smRaceTeam: 'Equipe', smRaceBack: 'Voltar',
      smRooms: 'Salas que {n} pode abrir (nível {l}, V{g})', smRoomsLoading: 'Lendo as salas…', smRoomsNone: 'Nenhuma sala da Battle Zone aceita o nível e o V do carro dele.',
      smRoomsErr: 'Não deu para ler as salas (servidor desligado?).', smRoomRule: 'V{a}–{b} · nível {c}–{d}', smRoomLvMax: 'V{a}–{b} · nível {c}+',
      smYouIn: 'você entra', smYouOut: 'você não entra', smRoomsPick: 'Ele sorteia uma destas a cada corrida.', smRoomsPickYou: 'Ele sorteia uma das que você também entra.',
      smRoomAny: 'Sortear', smRoomAnyD: 'Ele escolhe uma das salas abaixo a cada corrida.', smRoomPickHint: 'Clique em uma sala para ele abrir sempre ela.',
      smRewCap: 'Recompensas', smRewFirst: '1º de 8: +{e} exp, +{m} Mito',
      smRoomsRew: 'EXP e Mito pela colocação, a EXP vezes o multiplicador da sala. Você ganha a metade do que ele ganhar. Depois do resultado: uma carta bônus (item ou Mito).',
      smRaceTeamTip: 'Bot na mesma crew que você: crew x crew. Senão: party x party (4x4) e seus bots livres (seguindo ou parados) vão junto.',
      smAll: 'Selecionar os 3', smAllOn: 'Os 3 selecionados (clique para só um)', smFollow: 'Voltar a seguir o corredor',
      smStopSoft: 'Parar {n} (termina o que está fazendo e volta a seguir)', smStopNow: 'Parar {n} agora',
      smFollowing: 'Seguindo você', smStaying: 'Parado', smNoStreet: 'Clique em cima de uma rua.', smZoomIn: 'Aproximar', smZoomOut: 'Afastar',
      smLegSel: 'Selecionado', smLegBots: 'Bots', smLegOthers: 'Outros', smLegRed: 'Rush', smLegJob: 'Entrega',
      medal0: 'Ouro', medal1: 'Prata', medal2: 'Bronze', medal3: 'Sem medalha', smUpTo: 'até {s} s', smOver: 'acima de {s} s', smRew: '+{e} exp · +{m} Mito',
      smHuvSub: '{n} HUVs · {k} no chase', smHuvDone: 'Chase acabou: {c}/{n} HUVs pegos', smHuvRun: '{c}/{n} pegos · {k} caçando',
      smHuvCaught: 'pego', smHuvLeft: 'solto', smDropGot: 'ganhou', smNitro: 'Nitro', smNitroOn: 'em uso', smNitroCharge: 'recarregando', smNitroRefill: 'enchendo', smNitroReady: 'pronto', smLegHuv: 'HUV', smHuvGo: 'indo até {p}', smHuvWait: 'esperando', smHuvGone: 'fugiu', smRunTitle: 'Entregas', smCarV: 'carro V{g}', smLap: 'Volta {n}', smRunning: 'correndo',
      smBackHome: 'voltando', smStopAfter: 'para depois desta', smNoParts: 'Sem peças de boost', smLaunch: 'Launcher na largada', smDrift: 'Drifter {n}% por curva',
      smSent: '✓ {n}: {w}', smPick: 'Selecione um bot primeiro.', smMin: 'Minimizar', smMax: 'Abrir o Mapa', smDrag: 'Arraste para mover',
      smOff: 'Jogo fechado: seus bots ativados trabalham sozinhos e ficam com tudo o que ganham.', smKept: 'Bots ativados',
      smNoKept: 'Nenhum bot ativado. Na janela do bot, marque "Ativado na party" (até 3).', smOtherCity: 'Em {c}', smFollowOff: 'Parar todos (voltam a rodar na cidade)',
      smLobby: 'Lobby', smLobbySub: 'Lobby · escolha um bot, mande ir ao lobby, a uma loja ou trocar de carro', smLobbySec: '{n} no lobby',
      smToLobby: 'Ir para o lobby', smShops: 'Lojas (ou clique numa loja no mapa)', smCarSec: 'Trocar de carro (na garagem)', smCarGo: 'Trocar',
      smCarNone: 'Sem outro carro', smFree: 'Liberar (sai do lobby)', smFreeOn: 'Liberar (volta para você)', smClickShop: 'Clique no chão do lobby ou numa loja.', smGarWait: 'O bot vai até a garagem e sai com o carro escolhido.',
      smExit: 'Saída', smNeo: 'Neo City', smLobbyN: '{n} bots no lobby', smInLobby: 'No lobby', smOne: 'Selecione só um bot para trocar de carro.',
      shop_auction: 'Leilão', shop_dealership: 'Concessionária', shop_battle_zone: 'Battle Zone', shop_garage: 'Garagem', shop_parts_shop: 'Peças', shop_crew_center: 'Crew Center',
      smLobbyDid: { lobby: 'indo para o lobby', shop: 'indo para a loja', car: 'indo trocar de carro', goto: 'indo para o lugar', free: 'liberado', follow: 'liberado' },
      smErr: { other_runner: 'Esse bot está na party do seu outro corredor, que está no jogo agora: mande nele por esse corredor.', city_locked: 'Seus bots só ficam na cidade da sua missão principal (e no lobby): mande nessa cidade.', no_floor: 'Fora do chão do lobby: clique mais perto das vagas e das lojas.', in_lobby: 'Está no lobby: clique em "Liberar" antes.', no_shop: 'Loja desconhecida.', not_held: 'Não estava no lobby.', car_current: 'Esse já é o carro em uso.', no_car: 'Carro não encontrado.', busy: 'Ocupado agora (termine o que está fazendo).', not_party: 'Não é um bot da party.', no_sticker: 'Delivery ainda bloqueado para os bots: pegue o sticker de delivery (Rookie Mission 5/5 da Station 1 de Moon Palace).', station_locked: 'Station ainda bloqueada: chegue nela pelas missões principais para os bots fazerem delivery aqui.' },
    },
    en: {
      smTitle: 'Map', smSub: '{c} · pick a bot and send it to do something', smBack: 'Back to the bot window', smYou: 'You',
      smOffline: 'Could not read the bots: is the server on?', smElsewhere: 'You are in {c}: the bots show on that city\'s map.',
      smParty: 'Party bots', smNone: 'No bot in the party.', smSend: 'Send {n} to ({c})', smThe3: 'the 3', smJob: 'Delivery',
      smDelivery: 'Delivery', smRace: 'Race', smRush: 'Rush', smHuv: 'Chase HUV', smOmd: 'OMD bots only (the Roo stay out)',
      smRaceAsk: 'Race:', smRaceSolo: 'Individual', smRaceTeam: 'Team', smRaceBack: 'Back',
      smRooms: 'Rooms {n} can open (level {l}, V{g})', smRoomsLoading: 'Reading the rooms…', smRoomsNone: 'No Battle Zone room takes its level and car V.',
      smRoomsErr: 'Could not read the rooms (server off?).', smRoomRule: 'V{a}–{b} · level {c}–{d}', smRoomLvMax: 'V{a}–{b} · level {c}+',
      smYouIn: 'you can join', smYouOut: 'you cannot join', smRoomsPick: 'It draws one of these for each race.', smRoomsPickYou: 'It draws one of those you can join too.',
      smRoomAny: 'Draw', smRoomAnyD: 'It picks one of the rooms below for each race.', smRoomPickHint: 'Click a room to have it always open that one.',
      smRewCap: 'Rewards', smRewFirst: '1st of 8: +{e} EXP, +{m} Mito',
      smRoomsRew: 'EXP and Mito by placing, the EXP times the room\'s multiplier. You get half of what it gets. After the result: a bonus card (an item or Mito).',
      smRaceTeamTip: 'A bot in your crew: crew vs crew. Otherwise: party vs party (4v4), your free bots (following or staying) go with it.',
      smAll: 'Select all 3', smAllOn: 'All 3 selected (click for one)', smFollow: 'Back to following the driver',
      smStopSoft: 'Stop {n} (ends what it is doing and follows again)', smStopNow: 'Stop {n} now',
      smFollowing: 'Following you', smStaying: 'Staying', smNoStreet: 'Click on a street.', smZoomIn: 'Zoom in', smZoomOut: 'Zoom out',
      smLegSel: 'Selected', smLegBots: 'Bots', smLegOthers: 'Others', smLegRed: 'Rush', smLegJob: 'Delivery',
      medal0: 'Gold', medal1: 'Silver', medal2: 'Bronze', medal3: 'No medal', smUpTo: 'up to {s} s', smOver: 'over {s} s', smRew: '+{e} exp · +{m} Mito',
      smHuvSub: '{n} HUVs · {k} in the chase', smHuvDone: 'Chase over: {c}/{n} HUVs caught', smHuvRun: '{c}/{n} caught · {k} hunting',
      smHuvCaught: 'caught', smHuvLeft: 'loose', smDropGot: 'got', smNitro: 'Nitro', smNitroOn: 'on', smNitroCharge: 'recharging', smNitroRefill: 'filling', smNitroReady: 'ready', smLegHuv: 'HUV', smHuvGo: 'going to {p}', smHuvWait: 'waiting', smHuvGone: 'got away', smRunTitle: 'Deliveries', smCarV: 'car V{g}', smLap: 'Lap {n}', smRunning: 'running',
      smBackHome: 'coming back', smStopAfter: 'stops after this one', smNoParts: 'No boost parts', smLaunch: 'Launcher at the start', smDrift: 'Drifter {n}% per corner',
      smSent: '✓ {n}: {w}', smPick: 'Select a bot first.', smMin: 'Minimize', smMax: 'Open the Map window', smDrag: 'Drag to move',
      smOff: 'Game closed: your kept bots work on their own and keep all they earn.', smKept: 'Kept bots',
      smNoKept: 'No kept bot. In the bot window, tick "Kept in the party" (up to 3).', smOtherCity: 'In {c}', smFollowOff: 'Stop them all (back to driving in the city)',
      smLobby: 'Lobby', smLobbySub: 'Lobby · pick a bot, send it to the lobby, a shop or to change car', smLobbySec: '{n} in the lobby',
      smToLobby: 'Go to the lobby', smShops: 'Shops (or click a shop on the map)', smCarSec: 'Change car (at the garage)', smCarGo: 'Change',
      smCarNone: 'No other car', smFree: 'Let go (leaves the lobby)', smFreeOn: 'Let go (back to you)', smClickShop: 'Click the lobby floor or a shop.', smGarWait: 'The bot drives to the garage and comes out with the chosen car.',
      smExit: 'Exit', smNeo: 'Neo City', smLobbyN: '{n} bots in the lobby', smInLobby: 'In the lobby', smOne: 'Select one bot to change car.',
      shop_auction: 'Auction', shop_dealership: 'Dealership', shop_battle_zone: 'Battle Zone', shop_garage: 'Garage', shop_parts_shop: 'Parts', shop_crew_center: 'Crew Center',
      smLobbyDid: { lobby: 'going to the lobby', shop: 'going to the shop', car: 'going to change car', goto: 'going there', free: 'let go', follow: 'let go' },
      smErr: { other_runner: 'That bot is in the party of your other character, who is in the game now: give it orders from that character.', city_locked: 'Your bots stay only in your main mission\'s city (and the lobby): send them there.', no_floor: 'Off the lobby floor: click nearer the bays and shops.', in_lobby: 'In the lobby: click "Let go" first.', no_shop: 'Unknown shop.', not_held: 'Was not in the lobby.', car_current: 'That is already the car in use.', no_car: 'Car not found.', busy: 'Busy now.', not_party: 'Not a party bot.', no_sticker: 'Deliveries still locked for the bots: get the delivery sticker (Rookie Mission 5/5, Moon Palace Station 1).', station_locked: 'Station still locked: reach it in the main missions for the bots to deliver here.' },
    },
  };
  // Russian (user 2026-12-29: "uma versao para outras duas linguas, ingles e russo")
  X.ru = Object.assign({}, X.en, {
   "smTitle": "Карта",
   "smSub": "{c} · выберите бота и дайте ему задание",
   "smBack": "Назад к окну бота",
   "smYou": "Вы",
   "smOffline": "Не удалось прочитать ботов: сервер включён?",
   "smElsewhere": "Вы в {c}: боты показаны на карте этого города.",
   "smParty": "Боты группы",
   "smNone": "В группе нет ботов.",
   "smSend": "Отправить {n} в ({c})",
   "smThe3": "всех 3",
   "smJob": "Доставка",
   "smDelivery": "Доставка",
   "smRace": "Гонка",
   "smRush": "Rush",
   "smHuv": "Погоня HUV",
   "smOmd": "Только боты OMD (Roo не участвуют)",
   "smRaceAsk": "Гонка:",
   "smRaceSolo": "Одиночная",
   "smRaceTeam": "Командная",
   "smRaceBack": "Назад",
   "smRooms": "Комнаты, которые может открыть {n} (уровень {l}, V{g})",
   "smRoomsLoading": "Читаем комнаты…",
   "smRoomsNone": "Ни одна комната Battle Zone не подходит под его уровень и V машины.",
   "smRoomsErr": "Не удалось прочитать комнаты (сервер выключен?).",
   "smRoomRule": "V{a}–{b} · уровень {c}–{d}",
   "smRoomLvMax": "V{a}–{b} · уровень {c}+",
   "smYouIn": "вы можете войти",
   "smYouOut": "вы не можете войти",
   "smRoomsPick": "Для каждой гонки он выбирает одну из них.",
   "smRoomsPickYou": "Он выбирает одну из тех, куда можете войти и вы.",
   "smRoomAny": "Случайно",
   "smRoomAnyD": "Для каждой гонки он выбирает одну из комнат ниже.",
   "smRoomPickHint": "Нажмите на комнату, чтобы он всегда открывал её.",
   "smRewCap": "Награды",
   "smRewFirst": "1-й из 8: +{e} опыта, +{m} Mito",
   "smRoomsRew": "Опыт и Mito за место, опыт умножается на множитель комнаты. Вы получаете половину того, что получает он. После результата: бонусная карта (предмет или Mito).",
   "smRaceTeamTip": "Бот в вашей команде: команда против команды. Иначе: группа против группы (4 на 4), ваши свободные боты (следующие или стоящие) идут с ним.",
   "smAll": "Выбрать всех 3",
   "smAllOn": "Выбраны все 3 (нажмите, чтобы выбрать одного)",
   "smFollow": "Снова следовать за игроком",
   "smStopSoft": "Остановить {n} (закончит дело и снова пойдёт за вами)",
   "smStopNow": "Остановить {n} сейчас",
   "smFollowing": "Следует за вами",
   "smStaying": "Стоит",
   "smNoStreet": "Нажмите на улицу.",
   "smZoomIn": "Приблизить",
   "smZoomOut": "Отдалить",
   "smLegSel": "Выбран",
   "smLegBots": "Боты",
   "smLegOthers": "Другие",
   "smLegRed": "Rush",
   "smLegJob": "Доставка",
   "medal0": "Золото",
   "medal1": "Серебро",
   "medal2": "Бронза",
   "medal3": "Без медали",
   "smUpTo": "до {s} с",
   "smOver": "больше {s} с",
   "smRew": "+{e} опыта · +{m} Mito",
   "smHuvSub": "{n} HUV · {k} в погоне",
   "smHuvDone": "Погоня окончена: поймано {c}/{n} HUV",
   "smHuvRun": "поймано {c}/{n} · {k} в погоне",
   "smHuvCaught": "пойман",
   "smHuvLeft": "на свободе",
   "smDropGot": "получено",
   "smNitro": "Нитро",
   "smNitroOn": "включено",
   "smNitroCharge": "заряжается",
   "smNitroRefill": "наполняется",
   "smNitroReady": "готово",
   "smLegHuv": "HUV",
   "smHuvGo": "едет к {p}",
   "smHuvWait": "ждёт",
   "smHuvGone": "ушёл",
   "smRunTitle": "Доставки",
   "smCarV": "машина V{g}",
   "smLap": "Круг {n}",
   "smRunning": "в пути",
   "smBackHome": "возвращается",
   "smStopAfter": "остановится после этой",
   "smNoParts": "Нет деталей ускорения",
   "smLaunch": "Launcher на старте",
   "smDrift": "Drifter {n}% на поворот",
   "smSent": "✓ {n}: {w}",
   "smPick": "Сначала выберите бота.",
   "smMin": "Свернуть",
   "smMax": "Открыть окно карты",
   "smDrag": "Перетащите, чтобы переместить",
   "smOff": "Игра закрыта: ваши закреплённые боты работают сами и оставляют себе всё заработанное.",
   "smKept": "Закреплённые боты",
   "smNoKept": "Нет закреплённых ботов. В окне бота отметьте «Закреплён в группе» (до 3).",
   "smOtherCity": "В {c}",
   "smFollowOff": "Остановить всех (снова ездят по городу)",
   "smLobby": "Лобби",
   "smLobbySub": "Лобби · выберите бота, отправьте его в лобби, в магазин или сменить машину",
   "smLobbySec": "{n} в лобби",
   "smToLobby": "В лобби",
   "smShops": "Магазины (или нажмите на магазин на карте)",
   "smCarSec": "Сменить машину (в гараже)",
   "smCarGo": "Сменить",
   "smCarNone": "Других машин нет",
   "smFree": "Отпустить (уходит из лобби)",
   "smFreeOn": "Отпустить (вернётся к вам)",
   "smClickShop": "Нажмите на пол лобби или на магазин.",
   "smGarWait": "Бот едет в гараж и выезжает на выбранной машине.",
   "smExit": "Выход",
   "smNeo": "Neo City",
   "smLobbyN": "{n} ботов в лобби",
   "smInLobby": "В лобби",
   "smOne": "Выберите одного бота, чтобы сменить машину.",
   "shop_auction": "Аукцион",
   "shop_dealership": "Автосалон",
   "shop_battle_zone": "Battle Zone",
   "shop_garage": "Гараж",
   "shop_parts_shop": "Детали",
   "shop_crew_center": "Центр команд"
  });
  for (const l of Object.keys(window.TX)) Object.assign(window.TX[l], X[l] || X.en);

  const CITY = { 0: 'Lobby', 1: 'Moon Palace', 2: 'Koinonia', 3: 'Cras', 4: 'Oros' };
  // the lobby's shops (botlobby.SHOPS keys): an icon and a colour each (user 2026-12-10: "com icones de cada loja")
  const SHOP = { auction: ['🔨', '#C792EA'], dealership: ['🚗', '#4FA3FF'], battle_zone: ['🏁', '#E5484D'], garage: ['🔧', '#FFB020'],
    parts_shop: ['⚙️', '#3DDC84'], crew_center: ['👥', '#5EC8D8'] };
  const lerr = (e) => { const m = ((e && e.message) || String(e)).replace(/^Error invoking remote method '\w+': (Error: )?/, '').replace(/^Error: /, '');
    return T.smErr[m] || errText(e); };
  const COL = { sel: '#FFFFFF', bot: '#4FA3FF', red: '#E5484D', other: '#6B7380', racer: '#A3ABB8', you: '#FFD23F', job: '#FF8A2B', huv: '#E5484D' };
  const TRI = 'M10 0L-7 -7L-3 0L-7 7Z';
  const fmt = (n) => Number(n || 0).toLocaleString('pt-BR');
  const maps = {};
  const loadMap = async (n) => {
    if (maps[n]) return maps[n];
    const r = await window.odc.bots('map', 0, 0, { city: n });
    const m = { b: [0, 0, 1, 1], lanes: [], st: [], rush: [], shops: [], exits: [], neo: [] };
    for (const l of String(r.text || '').split('\n')) {
      const f = l.split(' ');
      if (f[0] === 'B') m.b = f.slice(1, 5).map(Number);
      else if (f[0] === 'L') m.lanes.push(f.slice(1).map((p) => p.split(',').map(Number)));
      else if (f[0] === 'S') m.st.push([+f[1], +f[2], f.slice(3).join(' ')]);
      else if (f[0] === 'R') m.rush.push([+f[1], +f[2]]);
      else if (f[0] === 'H') m.shops.push([+f[2], +f[3], f[1]]);         // the lobby (map 0): a shop, a way out, Neo City
      else if (f[0] === 'X') m.exits.push([+f[1], +f[2]]);
      else if (f[0] === 'N') m.neo.push([+f[1], +f[2]]);
    }
    maps[n] = m;
    return m;
  };
  const triSvg = (fill, size) => `<svg width="${size}" height="${size}" viewBox="-8 -8 16 16" aria-hidden="true"><path d="M7 0L-5 -5L-2 0L-5 5Z" fill="${fill}"></path></svg>`;

  window.openBotSim = async function openBotSim(name, firstBot, back) {
    const botwin = document.body.classList.contains('botwin');
    let city = 1, sim = null, sel = firstBot || 0, selAll = false, msg = '', jobs = null, job = null, cityPicked = false, huvClosed = false, raceAsk = false, roomsOf = {}, roomPick = {};
    let view = null, fitS = 1, map = null, z = 1, lastSide = '';
    const goals = {};            // bot cid -> [x, y] where it was sent (the dashed line)
    const seen = {};             // the player's last positions: his heading from the way he moves
    const id = (window.botSimId = (window.botSimId || 0) + 1);
    const alive = () => window.botSimId === id && document.querySelector('.dlg.bsim');

    modal(`<div class="dlg bsim" role="dialog" aria-label="${esc(T.smTitle)}">
      <div class="bs-head"><button class="bs-back" id="bsBack" aria-label="${esc(T.smBack)}">‹</button>
        <h2>${esc(T.smTitle)}</h2><span class="muted" id="bsSub"></span><span class="grow"></span>
        ${''/* minimize: taken out again (user 2026-12-07 15:49: "melhor so deixar o botao de fechar a janela") */}
        <button class="winx" id="bsX" aria-label="${esc(T.close)}">✕</button></div>
      <div class="bs-mini" id="bsMini" title="${esc(T.smDrag)}"></div>
      <div class="bs-body">
        <div class="bs-mapw" id="bsMapW"><canvas id="bsMap"></canvas>
          <div class="bs-tabs" role="tablist" aria-label="Cidade">${[0, 1, 2, 3, 4].map((n) => `<button role="tab" data-city="${n}">${esc(CITY[n])}</button>`).join('')}</div>
          <div class="bs-zoom"><button id="bsZin" aria-label="${esc(T.smZoomIn)}">+</button><span id="bsZt">1×</span><button id="bsZout" aria-label="${esc(T.smZoomOut)}">−</button></div>
          <div class="bs-note small" id="bsNote" role="status"></div>
          <div class="bs-drops" id="bsDrops" aria-live="polite"></div>
          <div class="bs-legend">
            <span>${triSvg(COL.sel, 12)}${esc(T.smLegSel)}</span><span>${triSvg(COL.bot, 12)}${esc(T.smLegBots)}</span>
            <span>${triSvg(COL.other, 12)}${esc(T.smLegOthers)}</span><span><i class="dot" style="background:${COL.red}"></i>${esc(T.smLegRed)}</span><span>${triSvg(COL.huv, 12)}${esc(T.smLegHuv)}</span>
            <span><i class="bar"></i>${esc(T.smLegJob)}</span></div>
        </div>
        <div class="bs-side" id="bsSide"></div>
      </div></div>`);
    const cv = $('#bsMap'), ctx = cv.getContext('2d');
    // minimized (the bot's window over the game only): the window becomes the header and one line per bot; both move
    // by dragging (the header is the window's drag area)
    let mini = false;
    const miniRows = () => bots().map((b) => `<div class="bs-mrow">${triSvg(fillOf(b), 12)}<b>${esc(b.name)}</b><span style="color:${taskColor(b)}">${esc(task(b))}</span></div>`).join('')
      || `<div class="bs-mrow muted">${esc(sim ? T.smNone : T.smOffline)}</div>`;
    const setMini = async (on) => {
      mini = on;
      document.querySelector('.dlg.bsim').classList.toggle('mini', on);
      $('#bsMin').textContent = on ? '▢' : '—';
      $('#bsMin').setAttribute('aria-label', on ? T.smMax : T.smMin); $('#bsMin').title = on ? T.smMax : T.smMin;
      if (on) { $('#bsMini').innerHTML = miniRows(); await window.odc.botWin('mini', 380, 58 + 26 * Math.max(1, bots().length)); }
      else { await window.odc.botWin('full'); view = null; setTimeout(() => { view = null; draw(); side(true); }, 60); }
    };
    if ($('#bsMin')) $('#bsMin').onclick = () => setMini(!mini);
    $('#bsX').onclick = () => { window.botSimId++; closeModal(); };
    $('#bsBack').onclick = () => { window.botSimId++; if (mini) window.odc.botWin('full'); if (back) back(); else closeModal(); };

    const bots = () => (sim && sim.bots) || [];
    const off = () => !!(sim && sim.off);           // the game closed: the kept bots on their own (botoff)
    const inCity = (b) => (city === 0 ? b.at === 'lobby' : b.at !== 'lobby' && (!off() || b.city === city));
    const lobby = () => city === 0;
    const lastCar = {};          // bot cid -> its car as the last poll had it
    const cars = {};             // bot cid -> its cars (botctl lobby ... cars): [[carid, type, name, grade, inUse]]
    let carPick = null;
    const chosen = () => (selAll ? bots().map((b) => b.cid) : [sel]);
    // Corrida: the Battle Zone rooms each chosen bot may open and their rewards (botctl rooms; user 2026-12-28 19:02)
    const loadRooms = async (cid) => {
      roomsOf[cid] = null;
      let d;
      try { d = await window.odc.bots('rooms', 0, 0, { name, bot: cid }); } catch { d = 'err'; }
      if (!alive()) return;
      roomsOf[cid] = d && d.rooms ? d : 'err';
      side(true);
    };
    const roomsHtml = () => {
      const bs = bots();
      const one = (cid) => {
        const b = bs.find((x) => x.cid === cid), r = roomsOf[cid];
        const fill = (s, x) => s.replace('{a}', x.v[0]).replace('{b}', x.v[1]).replace('{c}', x.lv[0]).replace('{d}', x.lv[1]);
        const head = `<div class="bs-rcap">${esc(r && r !== 'err' ? t('smRooms', { n: b ? b.name : '?', l: r.level, g: r.grade }) : (b ? b.name : '?'))}</div>`;
        if (r == null) return head + `<div class="small" role="status">${esc(T.smRoomsLoading)}</div>`;
        if (r === 'err') return head + `<div class="small">${esc(T.smRoomsErr)}</div>`;
        if (!r.rooms.length) return head + `<div class="small bs-lock">${esc(T.smRoomsNone)}</div>`;
        const cur = r.rooms.some((x) => x.key === roomPick[cid]) ? roomPick[cid] : '';
        const opt = (key, inner, cls) => `<li><button class="bs-ropt${cls ? ' ' + cls : ''}${cur === key ? ' on' : ''}" data-room="${esc(key)}" data-rbot="${cid}" role="radio" aria-checked="${cur === key}">${inner}</button></li>`;
        return head + `<ul class="bs-rlist" role="radiogroup" aria-label="${esc(b ? b.name : '')}">`
          + opt('', `<b>${esc(T.smRoomAny)}</b><span class="tiny">${esc(r.rooms.some((x) => !x.pick) ? T.smRoomsPickYou : T.smRoomAnyD)}</span>`, 'any')
          + r.rooms.map((x) => opt(x.key, `<b>${esc(x.name)}</b><span class="bs-rx">x${esc(x.x)}</span>`
          + `<span class="tiny">${esc(fill(x.lv[1] >= 999 ? T.smRoomLvMax : T.smRoomRule, x))}${x.you == null ? '' : ` · <b class="${x.you ? 'bs-yin' : 'bs-yout'}">${esc(x.you ? T.smYouIn : T.smYouOut)}</b>`}</span>`
          + `<span class="tiny">${esc(t('smRewFirst', { e: x.exp, m: x.mito }))}</span>`, x.pick ? '' : 'off')).join('') + '</ul>'
          + `<div class="tiny muted">${esc(T.smRoomPickHint)}</div>`;
      };
      return `<div class="bs-rooms">${chosen().map(one).join('')}<div class="bs-rcap">${esc(T.smRewCap)}</div><div class="tiny muted">${esc(T.smRoomsRew)}</div></div>`;
    };
    const fillOf = (b) => (selAll || b.cid === sel ? COL.sel : COL.bot);     // red is for the HUVs (user 2026-12-09 16:29)

    // ---- the map: canvas in device pixels; view = world -> screen (y up in the world, down on screen)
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
    const tri = (x, y, rot, k, fill) => {
      const dpr = window.devicePixelRatio || 1;
      ctx.save(); ctx.translate(sx(x), sy(y)); ctx.rotate(-rot); ctx.scale(k * dpr, k * dpr);
      ctx.fillStyle = fill; ctx.strokeStyle = '#0A0D11'; ctx.lineWidth = 1.5 / k; ctx.lineJoin = 'round';
      ctx.fill(new Path2D(TRI)); ctx.stroke(new Path2D(TRI)); ctx.restore();
    };
    const label = (x, y, text, color, dy) => {
      const dpr = window.devicePixelRatio || 1;
      ctx.font = `600 ${10 * dpr}px Inter, sans-serif`;
      const w = ctx.measureText(text).width + 10 * dpr, X0 = sx(x) + 11 * dpr, Y0 = sy(y) + (dy || -8) * dpr;
      ctx.fillStyle = 'rgba(10,13,17,.85)'; ctx.fillRect(X0, Y0 - 7 * dpr, w, 14 * dpr);
      ctx.fillStyle = color; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillText(text, X0 + 5 * dpr, Y0);
    };
    // smooth: every bot is drawn eased toward where the last poll put it (polls every POLL ms)
    const shown = {};             // key -> [x, y, rot] drawn now
    const ease = (key, x, y, rot) => {
      const p = shown[key];
      if (!p || Math.hypot(p[0] - x, p[1] - y) > 60) { shown[key] = [x, y, rot]; return shown[key]; }
      const k = 0.25;
      let dr = rot - p[2]; while (dr > Math.PI) dr -= 2 * Math.PI; while (dr < -Math.PI) dr += 2 * Math.PI;
      shown[key] = [p[0] + (x - p[0]) * k, p[1] + (y - p[1]) * k, p[2] + dr * k];
      return shown[key];
    };
    // the nitro's flame behind a bot's triangle (user 2026-12-10 07:00): flickering orange puffs and a glow
    const flame = (x, y, rot) => {
      const dpr = window.devicePixelRatio || 1, ms = Date.now();
      const bx = -Math.cos(rot), by = Math.sin(rot);          // backwards on the screen (y is flipped)
      ctx.save();
      ctx.globalCompositeOperation = 'lighter';
      for (let k = 0; k < 5; k++) {
        const ph = ((ms / 90) + k * 1.7) % 5, d = (10 + k * 6 + ph * 1.5) * dpr, r = (6 - k * 0.8 + Math.sin(ms / 60 + k) * 1.2) * dpr;
        ctx.globalAlpha = 0.55 - k * 0.09;
        ctx.fillStyle = k < 2 ? '#FFE08A' : k < 4 ? '#FF9A2B' : '#FF4D2E';
        ctx.beginPath(); ctx.arc(sx(x) + bx * d, sy(y) + by * d, Math.max(1.5 * dpr, r), 0, Math.PI * 2); ctx.fill();
      }
      ctx.globalAlpha = 0.22 + 0.12 * Math.sin(ms / 110);
      ctx.fillStyle = '#FF9A2B';
      ctx.beginPath(); ctx.arc(sx(x), sy(y), 17 * dpr, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    };
    // an icon on the lobby's map: a dark disc with a coloured ring, the glyph in it, its name under it
    const badge = (x, y, glyph, color, text, dpr, big) => {
      const r = (big ? 15 : 12) * dpr, X0 = sx(x), Y0 = sy(y);
      ctx.fillStyle = 'rgba(10,13,17,.92)'; ctx.strokeStyle = color; ctx.lineWidth = 2.2 * dpr;
      ctx.beginPath(); ctx.arc(X0, Y0, r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.font = `${(big ? 15 : 12) * dpr}px "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = '#fff'; ctx.fillText(glyph, X0, Y0 + dpr);
      ctx.font = `700 ${10 * dpr}px Inter, sans-serif`;
      const w = ctx.measureText(text).width + 10 * dpr;
      ctx.fillStyle = 'rgba(10,13,17,.85)'; ctx.fillRect(X0 - w / 2, Y0 + r + 3 * dpr, w, 14 * dpr);
      ctx.fillStyle = color; ctx.fillText(text, X0, Y0 + r + 10 * dpr);
    };
    // the lobby: the client's own lobby minimap (gameui "_parking.dds", loaded from the client like the item icons;
    // it covers x, y -400..400 m, north up: botlobby.MINIMAP_HALF) with its shops and entrances already on it (user
    // 2026-12-10: "o minimap e do mapa do cliente do lobby. Nao precisa fazer as ruas que o bots andam"); over it
    // Neo City's ramp, the Dome's bots, the party / kept bots and the player
    let lobbyImg = null, lobbyAsk = false;
    const lobbyPic = () => {
      if (lobbyImg || lobbyAsk || typeof loadIcons !== 'function') return;
      lobbyAsk = true;
      loadIcons(['tex:_parking.dds']).then(() => {
        const u = ICONS.get('tex:_parking.dds');
        if (!u) return;
        const im = new Image(); im.onload = () => { lobbyImg = im; }; im.src = u;
      });
    };
    const drawLobby = (dpr) => {
      lobbyPic();
      if (lobbyImg) ctx.drawImage(lobbyImg, sx(-400), sy(400), 800 * view.s, 800 * view.s);
      for (const [x, y] of map.neo) badge(x, y, '🌃', '#B57BFF', T.smNeo, dpr);
      ((sim && sim.lobby) || []).forEach(([x0, y0, r0], k) => { const [x, y, rot] = ease('l' + k, x0, y0, r0); tri(x, y, rot, 0.75, '#2B3340'); });
      if (sim && !sim.off && sim.area === 'dome' && sim.player) {
        const [x, y, rot] = ease('you', sim.player[0], sim.player[1], seen.rot || 0);
        tri(x, y, rot, 1.15, COL.you); label(x, y, T.smYou, COL.you, 6);
      }
      ctx.setLineDash([7 * dpr, 6 * dpr]); ctx.strokeStyle = 'rgba(20,24,30,.75)'; ctx.lineWidth = 2 * dpr;
      for (const b of bots()) {                     // where it was sent on the floor: a dashed line, a ring
        const g = goals[b.cid];
        if (!g || b.x == null || b.at !== 'lobby' || !/lugar|there/.test(b.status || '')) continue;
        ctx.beginPath(); ctx.moveTo(sx(b.x), sy(b.y)); ctx.lineTo(sx(g[0]), sy(g[1])); ctx.stroke();
        ctx.beginPath(); ctx.arc(sx(g[0]), sy(g[1]), 7 * dpr, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.setLineDash([]);
      bots().forEach((b, i) => {
        if (b.x == null || !b.shown || b.at !== 'lobby') return;
        const [x, y, rot] = ease('b' + b.cid, b.x, b.y, b.rot);
        tri(x, y, rot, 1.05, fillOf(b)); label(x, y, b.name, fillOf(b), -22 + i * 14);
      });
    };
    const draw = () => {
      if (mini) return;
      if (!view) fit();
      ctx.fillStyle = '#0A0D11'; ctx.fillRect(0, 0, cv.width, cv.height);
      if (!map || !view) return;
      const dpr = window.devicePixelRatio || 1;
      ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      const roads = new Path2D();
      for (const ln of map.lanes) ln.forEach(([x, y], i) => (i ? roads.lineTo(sx(x), sy(y)) : roads.moveTo(sx(x), sy(y))));
      ctx.strokeStyle = '#1C232C'; ctx.lineWidth = 7 * dpr; ctx.stroke(roads);
      ctx.strokeStyle = '#4A5564'; ctx.lineWidth = 2.2 * dpr; ctx.stroke(roads);
      if (lobby()) { drawLobby(dpr); return; }
      const here = sim && (sim.off || sim.city === city);
      // the delivery the selected bot drives: its posts in order, orange
      const sb = bots().find((b) => b.cid === sel);
      const jr = here && sb && sb.farm && sb.farm.kind === 'ta' && jobs ? jobs.find((j) => j.idx === sb.farm.jobIdx) : null;
      if (jr && jr.posts.length > 1) {
        ctx.strokeStyle = COL.job; ctx.globalAlpha = 0.9; ctx.lineWidth = 3 * dpr; ctx.beginPath();
        jr.posts.forEach(([x, y], i) => (i ? ctx.lineTo(sx(x), sy(y)) : ctx.moveTo(sx(x), sy(y)))); ctx.stroke(); ctx.globalAlpha = 1;
        ctx.font = `700 ${11 * dpr}px Inter, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        jr.posts.slice(1).forEach(([x, y], k) => {
          ctx.beginPath(); ctx.arc(sx(x), sy(y), 10 * dpr, 0, Math.PI * 2); ctx.fillStyle = COL.job; ctx.fill();
          ctx.strokeStyle = '#0A0D11'; ctx.lineWidth = 2 * dpr; ctx.stroke(); ctx.fillStyle = '#120A02'; ctx.fillText(String(k + 1), sx(x), sy(y));
        });
      }
      // stations and the Rush Time Point
      for (const [x, y, nm] of map.st) {
        ctx.fillStyle = '#1F3A5C'; ctx.strokeStyle = '#4FA3FF'; ctx.lineWidth = 2 * dpr;
        ctx.beginPath(); ctx.roundRect(sx(x) - 9 * dpr, sy(y) - 9 * dpr, 18 * dpr, 18 * dpr, 4 * dpr); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#fff'; ctx.font = `700 ${10 * dpr}px Inter, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('S', sx(x), sy(y));
        label(x, y, nm, '#B4D6FF', 16);
      }
      for (const [x, y] of map.rush) {
        ctx.fillStyle = COL.red; ctx.strokeStyle = '#FF9A9A'; ctx.lineWidth = 2 * dpr;
        ctx.beginPath(); ctx.arc(sx(x), sy(y), 10 * dpr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#fff'; ctx.font = `700 ${10 * dpr}px Inter, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText('R', sx(x), sy(y));
        label(x, y, 'Rush', '#FF9A9A', 16);
      }
      if (!here) return;
      sim.others.forEach(([x0, y0, r0, racer, n], k) => {
        if (sim.off && n !== city) return;
        const [x, y, rot] = ease('o' + k, x0, y0, r0); tri(x, y, rot, 0.75, racer ? COL.racer : COL.other);
      });
      // where the bots were sent: a dashed white line
      ctx.setLineDash([7 * dpr, 6 * dpr]); ctx.strokeStyle = 'rgba(255,255,255,.6)'; ctx.lineWidth = 2 * dpr;
      for (const b of bots()) {
        const g = goals[b.cid];
        if (!g || b.x == null || !(b.farm && b.farm.kind === 'goto' && b.farm.leg === 'drive')) continue;
        ctx.beginPath(); ctx.moveTo(sx(b.x), sy(b.y)); ctx.lineTo(sx(g[0]), sy(g[1])); ctx.stroke();
      }
      ctx.setLineDash([]);
      // the bots' own Chase HUV (bothuv): where their HUVs wait (a dashed line from the bot), the HUVs with their HP
      const bars = [];             // the life bars drawn (screen x, y): one close to another goes above it
      const drawn = new Set();     // the chases drawn: their bots all carry the same HUVs (one bar each, user 16:42)
      for (const b of bots()) {
        const f = b.farm;
        if (!f || f.kind !== 'huv' || !inCity(b)) continue;
        const ck = f.chase != null ? 'c' + f.chase : 'b' + b.cid;
        const again = drawn.has(ck);
        drawn.add(ck);
        if (f.spawn && f.leg === 'to_spawn') {
          const [px, py, pn] = f.spawn;
          if (b.x != null) {
            ctx.setLineDash([7 * dpr, 6 * dpr]); ctx.strokeStyle = 'rgba(229,72,77,.6)'; ctx.lineWidth = 2 * dpr;
            ctx.beginPath(); ctx.moveTo(sx(b.x), sy(b.y)); ctx.lineTo(sx(px), sy(py)); ctx.stroke(); ctx.setLineDash([]);
          }
          if (again) continue;
          const pulse = 14 + 5 * Math.sin(Date.now() / 220);
          ctx.strokeStyle = COL.huv; ctx.lineWidth = 2 * dpr; ctx.beginPath(); ctx.arc(sx(px), sy(py), pulse * dpr, 0, Math.PI * 2); ctx.stroke();
          label(px, py, pn, '#FF9A9A', 30);
        }
        if (again) continue;
        (f.huvs || []).forEach((h, k) => {
          const [x0, y0, r0, hp, hpMax, nm, state] = h;
          const [x, y, rot] = ease('h' + ck + '_' + k, x0, y0, r0);
          const caught = state === 'caught';
          tri(x, y, rot, 1.0, caught ? '#5A5F68' : COL.huv);
          // the life bar above it, its HP in the middle
          const W = 46 * dpr, H = 12 * dpr, X0 = sx(x) - W / 2, pct = hpMax ? Math.max(0, Math.min(1, hp / hpMax)) : 0;
          let Y0 = sy(y) - 26 * dpr;
          while (bars.some(([bx, by]) => Math.abs(bx - X0) < W && Math.abs(by - Y0) < H + 2 * dpr)) Y0 -= H + 3 * dpr;
          bars.push([X0, Y0]);
          ctx.fillStyle = 'rgba(10,13,17,.9)'; ctx.beginPath(); ctx.roundRect(X0 - dpr, Y0 - dpr, W + 2 * dpr, H + 2 * dpr, 3 * dpr); ctx.fill();
          ctx.fillStyle = '#3A1F2C'; ctx.beginPath(); ctx.roundRect(X0, Y0, W, H, 2 * dpr); ctx.fill();
          if (pct > 0) {
            ctx.fillStyle = pct > 0.5 ? '#3DDC84' : pct > 0.25 ? '#FFC53D' : '#E5484D';
            ctx.beginPath(); ctx.roundRect(X0, Y0, W * pct, H, 2 * dpr); ctx.fill();
          }
          ctx.font = `700 ${9 * dpr}px Inter, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.lineWidth = 2.5 * dpr; ctx.strokeStyle = 'rgba(10,13,17,.9)'; ctx.strokeText(fmt(hp), sx(x), Y0 + H / 2 + 0.5 * dpr);
          ctx.fillStyle = '#FFFFFF'; ctx.fillText(fmt(hp), sx(x), Y0 + H / 2 + 0.5 * dpr);
          const near = (f.huvs || []).slice(0, k).some((o) => Math.hypot(o[0] - x0, o[1] - y0) * view.s < 30 * dpr);
          if (!near) label(x, y, caught ? nm + ' · ' + T.smHuvCaught : nm, caught ? '#8B93A1' : '#FF9A9A', 8);
        });
      }
      if (sim.player) {
        const [x, y, rot] = ease('you', sim.player[0], sim.player[1], seen.rot || 0);
        tri(x, y, rot, 1.15, COL.you); label(x, y, T.smYou, COL.you, 6);
      }
      bots().forEach((b, i) => {
        if (b.x == null || !b.shown || !inCity(b)) return;
        const [x, y, rot] = ease('b' + b.cid, b.x, b.y, b.rot);
        if (b.farm && b.farm.nitro && b.farm.nitro[1] === 'on') flame(x, y, rot);    // on its nitro: a flame behind it
        tri(x, y, rot, 1.05, fillOf(b)); label(x, y, b.name, fillOf(b), -22 + i * 14);
      });
    };

    // ---- the side: bots, orders, the job, the HUV chase and the deliveries running
    const task = (b) => (b.status && window.botStatusText ? window.botStatusText(b.status, L) : b.status) || (b.mode === 'stay' ? T.smStaying : T.smFollowing);
    const taskColor = (b) => (b.farm && b.farm.stop ? '#FFB020' : b.mode === 'farm' || b.farm ? '#3DDC84' : b.mode === 'lobby' ? '#C9A7FF' : '#8C95A3');
    const cityJobs = () => (jobs || []).filter((j) => j.city === city);
    const rowsHtml = (bs) => `<div class="muted small">${esc(off() ? T.smKept : T.smParty)}</div>
        ${bs.length ? bs.map((b) => `<div class="bs-row">
            <button class="bs-bot${selAll || b.cid === sel ? ' on' : ''}" data-focus="${b.cid}">${triSvg(fillOf(b), 16)}
              <span class="bs-bt"><b>${esc(b.name)}${b.car ? `<span class="muted tiny"> · ${esc(b.car)}</span>` : ''}</b><span style="color:${taskColor(b)}">${esc(task(b))}</span>
              ${b.farm || b.nitro ? `<span class="bs-nbw"><span class="bs-nitro" data-nitro="${b.cid}"><i></i><em></em></span><em class="bs-mph" data-mph="${b.cid}"></em></span>` : ''}</span></button>
            <button class="bs-stop${b.farm && b.farm.stop ? ' armed' : ''}" data-stop="${b.cid}" ${b.mode === 'farm' || b.farm ? '' : 'disabled'}
              aria-label="${esc(t(b.farm && b.farm.stop ? 'smStopNow' : 'smStopSoft', { n: b.name }))}" title="${esc(t(b.farm && b.farm.stop ? 'smStopNow' : 'smStopSoft', { n: b.name }))}">
              <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"></rect></svg></button></div>`).join('')
          : `<div class="muted small">${esc(off() ? T.smNoKept : sim ? T.smNone : T.smOffline)}</div>`}`;
    // the Lobby tab (botlobby): to the lobby, to a shop, change car at the garage, let go
    const lobbyHtml = () => {
      const bs = bots(), selB = bs.find((b) => b.cid === sel), cs = selB && cars[selB.cid];
      const other = (cs || []).filter((c) => !c[4]);
      if (carPick == null || !other.some((c) => c[0] === carPick)) carPick = other.length ? other[0][0] : null;
      const nIn = ((sim && sim.lobby) || []).length + bs.filter((b) => b.at === 'lobby' && b.shown).length;
      const held = chosen().some((c) => (bs.find((b) => b.cid === c) || {}).held);
      return `${rowsHtml(bs)}
        <div class="bs-sec">${esc(t('smSend', { n: selAll ? T.smThe3 : selB ? selB.name : '—', c: T.smLobby }))}</div>
        <button class="bs-follow" data-l="go">${esc(T.smToLobby)}</button>
        <div class="muted small">${esc(T.smShops)}</div>
        <div class="bs-shops">${Object.keys(SHOP).map((k) => `<button data-shop="${k}" style="--sc:${SHOP[k][1]}"><span class="ic">${SHOP[k][0]}</span>${esc(T['shop_' + k])}</button>`).join('')}</div>
        <div class="muted small">${esc(T.smCarSec)}</div>
        <div class="inl bs-carrow"><select id="bsCar" ${other.length && !selAll ? '' : 'disabled'}>${other.length ? other.map((c) => `<option value="${c[0]}" ${c[0] === carPick ? 'selected' : ''}>${esc(c[2] + ' V' + c[3])}</option>`).join('') : `<option>${esc(cs ? T.smCarNone : '…')}</option>`}</select>
          <button data-l="car" ${carPick != null && !selAll ? '' : 'disabled'}>${esc(T.smCarGo)}</button></div>
        <button class="bs-follow" data-l="free" ${held ? '' : 'disabled'}>${esc(off() ? T.smFree : T.smFreeOn)}</button>
        <div class="muted small">${esc(t('smLobbyN', { n: nIn }))}</div>
        <div class="small" role="status">${esc(msg)}</div>`;
    };
    // the bot's garage window (the launcher's own, as "Garagem do bot"; user 2026-12-10: "da garagem, abre aquela janela
    // de garagem que ja tem"): the car chosen there is the one the bot comes out of the garage with (lobby car)
    const openBotGarage = async (cid) => {
      const b = bots().find((x) => x.cid === cid);
      if (!b || !b.account || !window.Garage) return;
      let inv;
      try { inv = await window.odc.invGet(b.account, cid); } catch (e) { msg = lerr(e); side(true); return; }
      window.Garage.open({ inv, T, onUse: async (car) => {
        try { await window.odc.bots('order', 0, 0, { name, bot: cid, what: 'lobby', arg: 'car ' + car.id }); } catch (e) { throw new Error(lerr(e)); }
        msg = t('smSent', { n: b.name, w: T.smGarWait }); delete cars[cid]; side(true);
      }, onSell: async () => { throw new Error(T.smGarWait); } });
    };
    const loadCars = async (cid) => {
      if (!cid) return;
      try {
        const r = await window.odc.bots('order', 0, 0, { name, bot: cid, what: 'lobby', arg: 'cars' });
        cars[cid] = String(r.text || '').split('\n').filter(Boolean).map((l) => { const f = l.split('\t'); return [+f[0], +f[1], f[2], +f[3], f[4] === '1']; });
      } catch { cars[cid] = []; }
      if (alive() && lobby()) side(true);
    };
    const lorder = async (cids, arg) => {
      if (!cids.length || !cids[0]) { msg = T.smPick; side(true); return; }
      const out = [];
      for (const c of cids) {
        const b = bots().find((x) => x.cid === c);
        try {
          const r = await window.odc.bots('order', 0, 0, { name, bot: c, what: 'lobby', arg });
          out.push(t('smSent', { n: b ? b.name : c, w: T.smLobbyDid[r.text] || r.text }));
        } catch (e) { out.push((b ? b.name : c) + ': ' + lerr(e)); }
      }
      msg = out.join(' · ');
      if (arg.startsWith('car ')) delete cars[cids[0]];
      side(true); poll(true);
    };
    const sideHtml = () => {
      const bs = bots(), selB = bs.find((b) => b.cid === sel);
      const cj = cityJobs();
      if (!job || !cj.some((j) => j.idx === job)) job = cj.length ? (cj.find((j) => !j.lock) || cj[0]).idx : null;
      const jobLock = ((jobs || []).find((j) => j.idx === job) || {}).lock || '';   // his story: not yet (2026-12-13)
      const J = cj.find((j) => j.idx === job);
      const omdOk = chosen().some((c) => (bs.find((b) => b.cid === c) || {}).omd);
      const medals = J && J.limits.length === 3 ? [0, 1, 2, 3].map((k) => {
        const r = J.rewards[k] || [0, 0], c = ['#FFD23F', '#D6DBE2', '#E0955A', '#8C95A3'][k];
        return `<div class="bs-medal"><span><b style="color:${c}">${esc(T['medal' + k])}</b><span>${esc(k < 3 ? t('smUpTo', { s: J.limits[k] }) : t('smOver', { s: J.limits[2] }))}</span></span>
          <span class="muted">${esc(t('smRew', { e: fmt(r[0]), m: fmt(r[1]) }))}</span></div>`;
      }).join('') : '';
      // the HUV chase (the party's OMD bots), and the deliveries running
      const hb = bs.filter((b) => b.farm && b.farm.kind === 'huv' && ['to_spawn', 'chase', 'done'].includes(b.farm.leg));
      const chasing = hb.filter((b) => b.farm.leg === 'chase' || b.farm.leg === 'to_spawn');
      if (chasing.length) huvClosed = false;
      let huv = '';
      if (hb.length && !huvClosed) {
        const f = (chasing[0] || hb[0]).farm, ended = !chasing.length, n = f.count || 0, c = f.caught || 0;
        const left = Math.ceil(f.left || 0), clock = Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0');
        huv = `<div class="bs-panel red"><div class="inl"><b>Chase HUV</b><span class="muted tiny">${esc(t('smHuvSub', { n, k: chasing.length || hb.length }))}</span><span class="grow"></span>
            ${ended ? `<button class="winx sm" id="bsHuvX" aria-label="${esc(T.close)}">✕</button>` : `<b class="bs-clock${left < 30 ? ' low' : ''}">${clock}</b>`}</div>
          ${f.leg === 'to_spawn' && f.spawn ? `<div class="small" style="color:#FF9A9A">${esc(t('smHuvGo', { p: f.spawn[2] }))}</div>` : ''}
          ${f.huvs && (f.huvs.length || !ended) ? f.huvs.map((h) => {
            const [, , , hp, hpMax, nm, st] = h, pct = hpMax ? Math.max(0, Math.min(100, (100 * hp) / hpMax)) : 0;
            const txt = st === 'caught' ? T.smHuvCaught : st === 'wait' ? T.smHuvWait : `${fmt(hp)}/${fmt(hpMax)}`;
            return `<div class="bs-hbar"><span title="${esc(nm)}">${esc(nm)}</span><div><i style="width:${pct}%"></i></div>
            <span style="color:${st === 'caught' ? '#3DDC84' : '#FF9A9A'}">${esc(txt)}</span></div>`;
          }).join('') : Array.from({ length: n }, (_, k) => `<div class="bs-hbar"><span>HUV ${k + 1}</span><div><i style="width:${k < c ? 0 : 100}%"></i></div>
            <span style="color:${k < c ? '#3DDC84' : '#FF9A9A'}">${esc(k < c ? T.smHuvCaught : T.smHuvGone)}</span></div>`).join('')}
          ${hb.map((b) => `<div class="small"><b style="color:${fillOf(b)}">${esc(b.name)}</b> · ${esc(task(b))}</div>`).join('')}
          <div class="small" style="font-weight:600;color:${ended ? '#3DDC84' : '#B4BCC8'}">${esc(ended ? t('smHuvDone', { c, n }) : t('smHuvRun', { c, n, k: chasing.length }))}</div></div>`;
      }
      const tb = bs.filter((b) => b.farm && b.farm.kind === 'ta');
      const run = tb.length ? `<div class="bs-panel"><b>${esc(T.smRunTitle)}</b>${tb.map((b) => {
        const f = b.farm, jr = (jobs || []).find((j) => j.idx === f.jobIdx), p = b.parts || {};
        const going = f.leg === 'run', pct = going && f.run ? Math.min(100, (100 * f.t) / f.run) : f.leg === 'travel' ? 0 : 100;
        const md = f.medal != null && f.medal >= 0 ? f.medal : null, rw = jr && md != null ? jr.rewards[md] || [0, 0] : null;
        const pp = [p.launcher ? T.smLaunch : '', p.drifter ? t('smDrift', { n: p.drift || 0 }) : ''].filter(Boolean).join(' · ') || T.smNoParts;
        const line = going ? t('smLap', { n: f.lap + 1 }) + ' · ' + T.smRunning
          : md != null ? t('smLap', { n: f.lap }) + ' · ' + T['medal' + md] + (rw ? ' · ' + t('smRew', { e: fmt(rw[0]), m: fmt(rw[1]) }) : '') + (f.leg === 'back' ? ' · ' + T.smBackHome : '')
          : task(b);
        return `<div class="bs-run"><div class="inl"><b style="color:${fillOf(b)}">${esc(b.name)}</b><span class="muted tiny">${esc(t('smCarV', { g: b.grade || '?' }))}</span><span class="grow"></span>
            <b class="bs-time">${esc((going ? f.t : f.ms ? f.ms / 1000 : 0).toFixed(1))} s</b></div>
          <span class="tiny">${esc(f.job)}${jr && jr.limits.length === 3 ? ` · ${esc(T.medal0.toLowerCase())} ${jr.limits[0]} s, ${esc(T.medal1.toLowerCase())} ${jr.limits[1]}, ${esc(T.medal2.toLowerCase())} ${jr.limits[2]}` : ''}</span>
          <span class="tiny" style="color:#9DB8E8">${esc(pp)}</span>
          <div class="bs-prog"><i style="width:${pct.toFixed(1)}%"></i></div>
          <span class="tiny" style="font-weight:600;color:${md != null && !going ? ['#FFD23F', '#D6DBE2', '#E0955A', '#8C95A3'][md] : '#B4BCC8'}">${esc(line)}${f.stop ? ' · ' + esc(T.smStopAfter) : ''}</span></div>`;
      }).join('')}</div>` : '';
      return `${rowsHtml(bs)}
        <div class="bs-sec">${esc(t('smSend', { n: selAll ? T.smThe3 : selB ? selB.name : '—', c: CITY[city] }))}</div>
        <label class="bs-lab">${esc(T.smJob)}<select id="bsJob">${cj.map((j) => `<option value="${j.idx}" ${j.idx === job ? 'selected' : ''}>${esc((j.lock ? '🔒 ' : '') + j.title + ' · ' + j.station)}</option>`).join('')}</select></label>
        ${jobLock ? `<div class="small bs-lock" role="status">🔒 ${esc(T.smErr[jobLock] || jobLock)}</div>` : ''}
        <div class="bs-medals">${medals}</div>
        ${raceAsk ? roomsHtml() : ''}
        <div class="bs-acts">${raceAsk ? `
          <span class="bs-ask">${esc(T.smRaceAsk)}</span><button data-r="race">${esc(T.smRaceSolo)}</button>
          <button data-r="raceteam" title="${esc(T.smRaceTeamTip)}">${esc(T.smRaceTeam)}</button><button data-r="" class="bs-raceback">${esc(T.smRaceBack)}</button>` : `
          <button data-o="ta" ${job == null || jobLock ? 'disabled' : ''}>${esc(T.smDelivery)}</button><button data-o="race">${esc(T.smRace)}</button>
          <button data-o="rush">${esc(T.smRush)}</button><button data-o="huv" ${omdOk ? '' : 'disabled'} title="${esc(T.smOmd)}">${esc(T.smHuv)}</button>`}</div>
        <button class="bs-all${selAll ? ' on' : ''}" id="bsAll" aria-pressed="${selAll}">${esc(selAll ? T.smAllOn : T.smAll)}</button>
        <button class="bs-follow" id="bsFollow">${esc(off() ? T.smFollowOff : T.smFollow)}</button>
        ${huv}${run}
        <div class="small" role="status">${esc(msg)}</div>`;
    };
    let pressing = false;
    $('#bsSide').addEventListener('pointerdown', () => { pressing = true; });
    window.addEventListener('pointerup', function pu() { if (!alive()) { window.removeEventListener('pointerup', pu); return; } setTimeout(() => { pressing = false; }, 0); });
    const side = (force) => {
      const el = $('#bsSide');
      if (!el) return;
      if (lobby() && sel && !(sel in cars) && !selAll) { cars[sel] = null; loadCars(sel); }
      const html = lobby() ? lobbyHtml() : sideHtml();
      if (!force && (html === lastSide || pressing)) return;          // never under a click being made
      if (!force && el.contains(document.activeElement) && document.activeElement.tagName === 'SELECT') return;   // an open list stays open
      lastSide = html; el.innerHTML = html;
      nitroBars();
      $$('#bsSide [data-focus]').forEach((d) => d.onclick = () => {
        sel = Number(d.dataset.focus); selAll = false;
        const b = bots().find((x) => x.cid === sel);
        if (!lobby() && off() && b && b.city && b.city !== city) { cityPicked = true; setCity(b.city); }
        side(true); draw();
      });
      $$('#bsSide [data-stop]').forEach((b) => b.onclick = () => order([Number(b.dataset.stop)], 'farm', 'stop'));
      if (lobby()) {
        $$('#bsSide [data-shop]').forEach((b) => b.onclick = () => {
          lorder(chosen(), 'shop ' + b.dataset.shop);
          if (b.dataset.shop === 'garage' && !selAll) openBotGarage(sel);    // the garage: its garage window too
        });
        $$('#bsSide [data-l]').forEach((b) => b.onclick = () => {
          const l = b.dataset.l;
          if (l === 'car') { if (selAll) { msg = T.smOne; side(true); return; } if (carPick != null) lorder([sel], 'car ' + carPick); return; }
          lorder(chosen(), l);
        });
        const cs = $('#bsCar');
        if (cs) cs.onchange = () => { carPick = Number(cs.value); side(true); };
        return;
      }
      $('#bsAll').onclick = () => { selAll = !selAll; side(true); draw(); };
      $('#bsFollow').onclick = async () => {
        for (const c of chosen()) {
          const b = bots().find((x) => x.cid === c);
          if (b && (b.mode === 'farm' || b.farm)) { await order([c], 'farm', 'stop', true); await order([c], 'farm', 'stop', true); }
          if (!off()) await order([c], 'mode', 'follow', true);
        }
        poll(true);
      };
      const js = $('#bsJob');
      if (js) js.onchange = () => { job = Number(js.value); side(true); draw(); };
      // Corrida: individual or team (user 2026-12-15 16:19: "deixa que eu escolho na janela"); a team race is opened by
      // one bot (the first chosen), the player's other free bots go with it (botfarm.team_helpers)
      $$('#bsSide [data-r]').forEach((b) => b.onclick = () => {
        const r = b.dataset.r;
        raceAsk = false;
        if (!r) return side(true);
        const who = r === 'raceteam' ? chosen().slice(0, 1) : chosen();
        const base = off() ? r + ' ' + city : r;
        return order(who, 'farm', (c) => (roomPick[c] && roomsOf[c] && roomsOf[c] !== 'err' && roomsOf[c].rooms.some((x) => x.key === roomPick[c]) ? base + ' ' + roomPick[c] : base));
      });
      $$('#bsSide [data-room]').forEach((b) => b.onclick = () => { roomPick[Number(b.dataset.rbot)] = b.dataset.room; side(true); });
      $$('#bsSide [data-o]').forEach((b) => b.onclick = () => {
        const o = b.dataset.o;
        if (o === 'race') { raceAsk = true; chosen().forEach((c) => loadRooms(c)); return side(true); }
        if (o === 'ta') return order(chosen(), 'farm', 'ta ' + job);
        if (off()) return order(chosen(), 'farm', o + ' ' + city);                 // alone: in the city on the map
        return order(o === 'huv' ? chosen().slice(0, 1) : chosen(), 'farm', o);      // a chase calls every OMD bot of the party
      });
      if ($('#bsHuvX')) $('#bsHuvX').onclick = () => { huvClosed = true; side(true); };
    };
    const order = async (cids, what, arg, quiet) => {
      if (!cids.length || !cids[0]) { msg = T.smPick; side(true); return; }
      const out = [];
      for (const c of cids) {
        const b = bots().find((x) => x.cid === c);
        try {
          const r = await window.odc.bots('order', 0, 0, { name, bot: c, what, arg: typeof arg === 'function' ? arg(c) : arg });
          out.push(t('smSent', { n: b ? b.name : c, w: r.text }));
        } catch (e) { out.push((b ? b.name : c) + ': ' + errText(e)); }
      }
      if (quiet) return;
      msg = out.join(' · ');
      side(true); poll(true);
    };

    // ---- the map's mouse: a click on a street sends the chosen bots; wheel / + / − zoom (never out past the city); drag
    let drag = null;
    const zoomAt = (k, px, py) => {
      if (!view) return;
      const wx = px / view.s + view.ox, wy = view.oy - py / view.s;
      const s = Math.max(fitS, Math.min(fitS * 6, view.s * k));
      view.s = s; z = s / fitS; view.ox = wx - px / s; view.oy = wy + py / s; clamp(); draw();
    };
    const clamp = () => {
      $('#bsZt').textContent = z.toFixed(1).replace('.0', '') + '×';
      $('#bsZin').disabled = z >= 5.99; $('#bsZout').disabled = z <= 1.001;
      if (!map || z <= 1.001) { const s = view && view.s; fit(); if (s) $('#bsZt').textContent = '1×'; return; }
      const [x0, y0, x1, y1] = map.b, w = cv.width / view.s, h = cv.height / view.s;
      view.ox = Math.max(x0 - w / 2, Math.min(x1 - w / 2, view.ox));
      view.oy = Math.max(y0 + h / 2, Math.min(y1 + h / 2, view.oy));
    };
    $('#bsZin').onclick = () => zoomAt(1.5, cv.width / 2, cv.height / 2);
    $('#bsZout').onclick = () => zoomAt(1 / 1.5, cv.width / 2, cv.height / 2);
    cv.onmousedown = (e) => { drag = { x: e.clientX, y: e.clientY, ox: view && view.ox, oy: view && view.oy, moved: false }; };
    cv.onmousemove = (e) => {
      if (!drag || !view || z <= 1.001) return;
      const dpr = window.devicePixelRatio || 1, dx = (e.clientX - drag.x) * dpr, dy = (e.clientY - drag.y) * dpr;
      if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
      if (!drag.moved) return;
      cv.style.cursor = 'grabbing';
      view.ox = drag.ox - dx / view.s; view.oy = drag.oy + dy / view.s; clamp(); draw();
    };
    cv.onmouseleave = () => { drag = null; cv.style.cursor = ''; };
    cv.onmouseup = (e) => {
      const d = drag; drag = null; cv.style.cursor = '';
      if (!d || d.moved || !map || !view) return;
      const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      const px = (e.clientX - r.left) * dpr, py = (e.clientY - r.top) * dpr;
      const wx = px / view.s + view.ox, wy = view.oy - py / view.s;
      if (lobby()) {                                  // the lobby: a click on a shop sends the chosen bots there
        let near = null, nd = Infinity;
        for (const [x, y, k] of map.shops) { const dd = Math.hypot(x - wx, y - wy); if (dd < nd) { nd = dd; near = k; } }
        if (near && nd < 40) { lorder(chosen(), 'shop ' + near); return; }        // on the shop's building or its name
        for (const c of chosen()) goals[c] = [wx, wy];                           // anywhere else on its floor: there
        lorder(chosen(), `goto ${wx.toFixed(1)} ${wy.toFixed(1)}`); return;
      }
      let best = Infinity, bx = 0, by = 0;
      for (const ln of map.lanes) {
        for (let i = 1; i < ln.length; i++) {
          const [ax, ay] = ln[i - 1], [cx, cy] = ln[i], dx = cx - ax, dy = cy - ay, L = dx * dx + dy * dy || 1;
          const k = Math.max(0, Math.min(1, ((wx - ax) * dx + (wy - ay) * dy) / L)), qx = ax + k * dx, qy = ay + k * dy;
          const dd = Math.hypot(qx - wx, qy - wy);
          if (dd < best) { best = dd; bx = qx; by = qy; }
        }
      }
      if (best * view.s > 12 * dpr) { msg = T.smNoStreet; side(true); return; }
      if (!sim || (!sim.off && sim.city !== city)) { msg = sim && sim.city ? t('smElsewhere', { c: CITY[sim.city] }) : T.smOffline; side(true); return; }
      for (const c of chosen()) goals[c] = [bx, by];
      order(chosen(), 'goto', `${bx.toFixed(1)} ${by.toFixed(1)}` + (sim.off ? ' ' + city : ''));
    };
    cv.onwheel = (e) => {
      e.preventDefault();
      const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      zoomAt(e.deltaY < 0 ? 1.25 : 0.8, (e.clientX - r.left) * dpr, (e.clientY - r.top) * dpr);
    };
    window.addEventListener('resize', function rs() { if (!alive()) { window.removeEventListener('resize', rs); return; } view = null; draw(); });

    const setCity = async (n) => {
      city = n; view = null;
      $$('[data-city]').forEach((b) => { const on = Number(b.dataset.city) === n; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
      $('#bsSub').textContent = n === 0 ? T.smLobbySub : t('smSub', { c: CITY[n] });
      const lg = document.querySelector('.dlg.bsim .bs-legend');
      if (lg) lg.style.display = n === 0 ? 'none' : '';          // the lobby's icons say it all
      try { map = await loadMap(n); } catch (e) { map = null; msg = errText(e); }
      fit(); clamp(); draw(); side(true);
    };
    $$('[data-city]').forEach((b) => b.onclick = () => { cityPicked = true; setCity(Number(b.dataset.city)); });

    let polling = false;
    const poll = async (once) => {
      if (!alive()) return;
      if (!polling || once) {
        polling = true;
        try { sim = await window.odc.bots('sim', 0, 0, { name }); } catch { sim = null; }
        polling = false;
        if (sim && sim.offline) sim = null;
        if (sim && sim.player) {                     // the player's heading: from how he moved since the last poll
          const [x, y] = sim.player;
          if (seen.x != null && Math.hypot(x - seen.x, y - seen.y) > 0.5) seen.rot = Math.atan2(y - seen.y, x - seen.x);
          seen.x = x; seen.y = y;
        }
        if (sim && sim.city && !cityPicked && sim.city !== city) { cityPicked = true; await setCity(sim.city); }
        if (sim && !sim.off && sim.area === 'dome' && !cityPicked && city !== 0) { cityPicked = true; await setCity(0); }
        if (sim && sim.off && !cityPicked) {        // the game closed: the city of the selected bot
          const b = sim.bots.find((x) => x.cid === sel) || sim.bots.find((x) => x.city);
          cityPicked = true;
          if (b && b.at === 'lobby') await setCity(0);
          else if (b && b.city && b.city !== city) await setCity(b.city);
        }
        if (sim && sim.bots.length && !sim.bots.some((b) => b.cid === sel)) sel = sim.bots[0].cid;
        for (const b of (sim && sim.bots) || []) {   // its car changed (out of the garage): the car list again
          if (lastCar[b.cid] && b.car && lastCar[b.cid] !== b.car) delete cars[b.cid];
          lastCar[b.cid] = b.car;
        }
        if (!alive()) return;
        drops();
        nitroBars();
        $('#bsNote').textContent = !sim ? T.smOffline : sim.off ? T.smOff : lobby() ? '' : sim.city && sim.city !== city ? t('smElsewhere', { c: CITY[sim.city] }) : '';
        if (mini) { const m = $('#bsMini'); if (m) m.innerHTML = miniRows(); } else if (Date.now() - sideAt > 500 || once) { sideAt = Date.now(); side(false); }
      }
      if (!once) setTimeout(() => poll(false), POLL);
    };
    let sideAt = 0;
    const POLL = 250;
    // the bots' drops from their HUV hits (bothuv.drop), in the map's corner as the game's own at the minimap: the
    // item's icon, the bot's name and the item (user 2026-12-09 16:29)
    let dropsHtml = '', iconAsk = new Set();
    // the nitro bar under each party bot's slot (farming or not, as the overlay's, 2026-12-13): its gauge, orange
    // while on, blue while it recharges
    function nitroBars() {
      for (const el of document.querySelectorAll('.bs-nitro[data-nitro]')) {
        const b = bots().find((o) => o.cid === +el.dataset.nitro);
        const n = b && ((b.farm && b.farm.nitro) || b.nitro);      // farming: its way's; else the party's (as the overlay)
        if (!n) { el.style.visibility = 'hidden'; continue; }
        el.style.visibility = '';
        const [g, st] = n;
        el.className = 'bs-nitro ' + st;
        el.querySelector('i').style.width = (100 * g).toFixed(1) + '%';
        el.querySelector('em').textContent = `${T.smNitro} · ${{ on: T.smNitroOn, charge: T.smNitroCharge, refill: T.smNitroRefill, ready: T.smNitroReady }[st] || ''}`;
      }
      // its speed in front of the bar, only while on an event (botctl sim 'mph': the overlay's, user 2026-12-14 07:16)
      for (const el of document.querySelectorAll('.bs-mph[data-mph]')) {
        const b = bots().find((o) => o.cid === +el.dataset.mph);
        el.textContent = b && b.mph != null ? Math.round(b.mph) + ' mph' : '';
      }
    }
    function drops() {
      const el = $('#bsDrops');
      if (!el) return;
      const list = [];
      for (const b of bots()) for (const d of ((b.farm && b.farm.drops) || [])) list.push([d[0], b.name, d[1], d[2]]);
      list.sort((a, b) => a[0] - b[0]);
      const want = list.map((d) => 'item:' + String(d[2]).toLowerCase()).filter((k) => !ICONS.get(k) && !iconAsk.has(k));
      if (want.length && typeof loadIcons === 'function') { want.forEach((k) => iconAsk.add(k)); loadIcons(want).then(() => { dropsHtml = ''; drops(); }); }
      const html = list.slice(0, 5).map(([age, bot, id, nm]) => {
        const src = ICONS.get('item:' + String(id).toLowerCase());
        return `<div class="bs-drop${age > 6 ? ' out' : ''}">${src ? `<img src="${src}" alt="">` : '<span class="ph">?</span>'}
          <div><b>${esc(bot)}</b> <span class="muted">${esc(T.smDropGot)}</span><br><span class="nm">${esc(nm)}</span></div></div>`;
      }).join('');
      if (html !== dropsHtml) { dropsHtml = html; el.innerHTML = html; }
    }
    (function frame() { if (!alive()) return; draw(); requestAnimationFrame(frame); })();
    try { jobs = (await window.odc.bots('jobs', 0, 0, { name })).jobs; } catch { jobs = []; }
    await setCity(1);
    poll(false);
  };
})();
