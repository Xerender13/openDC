'use strict';
/* Mods > Bots: the bots' card texts and the settings window (the gear). The values are emulator.ini [bots]
   (backend/mods.js botsGet / botsSave); saving restarts the server (not while the game is open). */
(function () {
  // [key, kind ('on' = 0/1, 'n' = number), unit, min, max]
  const GROUPS = [
    ['g_general', [['chat', 'on'], ['city', 'on'], ['zone', 'on'], ['auction', 'on'], ['race', 'on'], ['shop_cars', 'on'], ['overlay', 'on']]],
    ['g_dome', [['dome_bots', 'n', '', 0, 124], ['dome_driving', 'n', '%', 0, 100], ['dome_leave', 'n', '‰', 0, 100],
      ['dome_come', 'n', '%', 0, 100], ['city_driving', 'n', '%', 0, 100], ['city_racers', 'n', '%', 0, 100]]],
    ['g_neo', [['neo_bots', 'n', '', 0, 124], ['neo_chance', 'n', '%', 0, 100], ['mission_min', 'n', 's', 10, 7200],
      ['mission_max', 'n', 's', 10, 7200]]],
    ['g_zone', [['zone_players', 'on'], ['zone_fill', 'on'], ['zone_fill_min', 'n', 's', 1, 600], ['zone_fill_max', 'n', 's', 1, 600],
      ['zone_rooms_min', 'n', '', 0, 20], ['zone_rooms', 'n', '', 0, 20], ['zone_every_min', 'n', 's', 10, 3600],
      ['zone_every_max', 'n', 's', 10, 3600], ['zone_open', 'n', 's', 30, 3600], ['zone_join_min', 'n', 's', 2, 600],
      ['zone_join_max', 'n', 's', 2, 600], ['zone_team', 'n', '%', 0, 100], ['zone_crew', 'n', '%', 0, 100],
      ['zone_race_min', 'n', 's', 30, 3600], ['zone_race_max', 'n', 's', 30, 3600]]],
    ['g_chat', [['chatter_min', 'n', 's', 30, 3600], ['chatter_max', 'n', 's', 30, 3600], ['answer', 'n', 's', 30, 3600],
      ['race_minutes', 'n', 'min', 1, 120], ['race_exp', 'n', '', 0, 100000], ['race_mito', 'n', '', 0, 100000]]],
    ['g_auction', [['auction_stock', 'n', '', 0, 500], ['auction_cars', 'n', '', 0, 200], ['auction_drift', 'n', '', 0, 200],
      ['auction_min', 'n', 'min', 1, 1440], ['auction_max', 'n', 'min', 1, 1440], ['drift_coin', 'n', '', 0, 100000]]],
  ];
  // pairs that must stay in order (min <= max)
  const PAIRS = [['zone_fill_min', 'zone_fill_max'], ['zone_rooms_min', 'zone_rooms'], ['zone_every_min', 'zone_every_max'], ['zone_join_min', 'zone_join_max'],
    ['zone_race_min', 'zone_race_max'], ['chatter_min', 'chatter_max'], ['auction_min', 'auction_max'], ['mission_min', 'mission_max']];

  const X = {
    pt: {
      mod_bots: 'Bots', mod_botsD: 'Pilotos simulados do Rice aprimorado: andam no Driver Dome, nas cidades e na base do Neo City, conversam no chat, entram na sua party e na sua crew, abrem salas na Battle Zone, vendem e compram no leilão. Ligar cria os bots que faltam no banco; desligar só os esconde. O servidor reinicia.',
      botsCfg: 'Configurar os bots', botsOn: '✓ Bots ligados (servidor reiniciado)', botsOff: '✓ Bots desligados (servidor reiniciado)',
      botsWorkingOn: 'Criando os bots e ligando… (o servidor reinicia)', botsWorkingOff: 'Desligando… (o servidor reinicia)',
      botsTitle: 'Configurar os bots', botsSub: 'Valem quando o servidor reinicia. Salvar reinicia o servidor, menos com o jogo aberto.',
      botsSave: 'Salvar', botsDefaults: 'Valores padrão', botsSaved: '✓ Salvo, servidor reiniciado', botsLater: '✓ Salvo: vale quando o servidor reiniciar (o jogo está aberto)',
      botsSavedOff: '✓ Salvo: vale quando o servidor ligar', botsPair: '«{a}» não pode ser maior que «{b}».',
      g_general: 'O que os bots fazem', g_dome: 'Driver Dome e cidades', g_neo: 'Base do Neo City', g_zone: 'Salas na Battle Zone', g_chat: 'Chat e desafios', g_auction: 'Leilão',
      b_overlay: 'Seta dos bots da party sobre o jogo (lado esquerdo)', b_zone_players: 'Na sala, o bot aparece como jogador (nome, crew, carro)', b_city_racers: 'Bots da cidade que correm na velocidade do carro', b_zone_fill: 'Bots entram na sua sala aberta', b_zone_fill_min: 'Entram na sua sala a cada (mín.)', b_zone_fill_max: 'Entram na sua sala a cada (máx.)', b_chat: 'Conversam no chat (All, party, crew)', b_city: 'Aparecem no Dome, nas cidades e no Neo City', b_zone: 'Abrem e entram em salas na Battle Zone', b_auction: 'Vendem e compram no leilão',
      b_race: 'Desafiam você para corridas pelo chat', b_shop_cars: 'Usam os carros da concessionária (um diferente por bot)',
      b_dome_bots: 'Bots no Driver Dome (máximo)', b_dome_driving: 'Andando (o resto estacionado)', b_dome_leave: 'Chance de sair do Dome a cada ponto do caminho',
      b_dome_come: 'Chance de um bot da cidade vir para o Dome quando tem vaga', b_city_driving: 'Andando nas cidades (o resto estacionado)',
      b_neo_bots: 'Bots na base do Neo City (máximo)', b_neo_chance: 'Chance de um bot acima do nível 40 descer para a base', b_mission_min: 'Missão: duração mínima', b_mission_max: 'Missão: duração máxima',
      b_zone_rooms_min: 'Salas esperando: mínimo', b_zone_rooms: 'Salas esperando: máximo', b_zone_every_min: 'Nova sala a cada: mínimo', b_zone_every_max: 'Nova sala a cada: máximo',
      b_zone_open: 'Tempo de espera por jogadores', b_zone_join_min: 'Bot entra na sala a cada: mínimo', b_zone_join_max: 'Bot entra na sala a cada: máximo',
      b_zone_team: 'Salas de equipe', b_zone_crew: 'Salas de crew contra crew', b_zone_race_min: 'Corrida sem você: duração mínima', b_zone_race_max: 'Corrida sem você: duração máxima',
      b_chatter_min: 'Fala no chat a cada: mínimo', b_chatter_max: 'Fala no chat a cada: máximo', b_answer: 'Tempo para responder um convite', b_race_minutes: 'Sala do desafio fica aberta',
      b_race_exp: 'Bônus de EXP do desafio', b_race_mito: 'Bônus de Mito do desafio',
      b_auction_stock: 'Anúncios de itens', b_auction_cars: 'Anúncios de carros', b_auction_drift: 'Anúncios de itens do drift', b_auction_min: 'Anúncio dura: mínimo', b_auction_max: 'Anúncio dura: máximo',
      b_drift_coin: 'Preço em G Coin de referência dos itens do drift',
      edBots: 'Bots', edBotsOff: 'Ligue o mod Bots (em Mods) para usar.', bmTitle: 'Bots de {n}', bmFriends: 'Amigos', bmAll: 'Todos os bots (GM)', bmNone: 'Nenhum bot na sua lista de amigos ainda. No jogo, adicione um bot como amigo (na lista ele aparece como [bot] Nome).',
      bmLevel: 'Nível {n}', bmCars: '{n} carro(s)', bmCrew: 'Crew', bmNoCrew: 'sem crew', bmCar: 'Carro atual', bmInv: 'Inventário do bot', bmGar: 'Garagem do bot', bmBusy: 'Ocupado no jogo: {s}. Volta a ficar ativo quando ele terminar.',
      bmMyCars: 'Seus carros ({n})', bmBotCars: 'Carros de {n}', bmGive: 'Dar', bmTake: 'Pegar', bmCurrent: 'em uso', bmPick: 'Escolha um bot na lista.',
      bmGiveQ: 'Dar o carro {c} para {b}?\n\nAs peças precisam estar fora do carro. Os itens do drift presos a ele somem, como num carro vendido no leilão.',
      bmTakeQ: 'Pegar o carro {c} de {b}?\n\nAs peças precisam estar fora do carro. Os itens do drift presos a ele somem, como num carro vendido no leilão.',
      bmGave: '✓ {c} agora é de {b}', bmTook: '✓ {c} agora é seu', bmGameOpen: 'Feche o jogo para trocar carros e mexer no inventário de um bot.',
      bmEditNote: 'Inventário e garagem do bot funcionam como os seus (peças, venda, carro em uso).',
      bmMyItems: 'Seus itens ({n})', bmBotItems: 'Itens de {n}', bmNoItems: 'Nenhum item solto (as peças no carro não entram).',
      bmHowMany: 'Quantos {n}? (tem {m})', bmGiveItemQ: 'Dar {c} para {b}?', bmTakeItemQ: 'Pegar {c} de {b}?',
      mrMore: 'Mais', mrParty: 'Party', mrJoin: 'Chamar para a party agora', mrLeave: 'Tirar da party', mrKeepOn: 'Ativar na party (entra quando você entrar)', mrKeepOff: 'Desativar da party',
      mrCity: 'Na cidade', mrFollow: 'Seguir você', mrStay: 'Ficar parado aqui', mrNeedGame: 'Entre no jogo', mrNeedParty: 'Chame para a party primeiro',
      mrWork: 'Trabalho', mrTa: 'Delivery…', mrRace: 'Corrida na Battle Zone', mrRush: 'Esperar o rush', mrHuv: 'Chase HUV', mrOmd: 'Só OMD', mrInSim: 'no Mapa',
      mrStop: 'Parar o que está fazendo', mrStopD: '2× para na hora', mrCars: 'Carros', mrSwap: 'Trocar o carro dele', mrOneCar: 'Só tem um carro',
      mrGiveCar: 'Doar um carro seu para {n}…', mrTakeCar: 'Pegar um carro de {n}…', mrItems: 'Itens', mrTrade: 'Trocar itens e Mito', mrMore2: 'Mais',
      mrNoReset: 'Sem pontos de nível', mrDone: '✓ {n}: feito', mrSwapped: '✓ {n} trocou de carro',
      kept: 'Ativado na party', keptTag: 'PARTY', keptN: '{n}/3 ativados', keptFull: 'Já tem 3 ativados',
      keptD: 'Ativado: este bot entra na sua party assim que você entra no jogo (até 3). Fica salvo no corredor e vai junto quando você exporta o corredor.',
      keptOn: '✓ {n} ativado: entra na party quando você entrar no jogo', keptOff: '{n} desativado da party',
      stTitle: 'Status do bot', stSub: 'do piloto, não do carro · 0 a 300', stFree: 'Pontos livres: {n}', stOk: 'Confirmar pontos', stUndo: 'Desfazer', stReset: 'Redefinir pontos',
      stt_speed: 'treina: TA, corrida, HUV', stt_curve: 'treina: TA, corrida', stt_focus: 'treina: rush, HUV', stt_rhythm: 'treina: TA, corrida, rush',
      stPlusL: 'Adicionar um ponto em {s}', stNoPart: 'não tem no carro', stCost: 'Custo', stWho: 'Quem paga?', stBal: 'saldo {m} Mito',
      stPayNone: 'Nenhum dos dois tem Mito suficiente para essa divisão', stPayNoP: '{n} não tem Mito suficiente', stPayNoB: '{n} não tem Mito suficiente (saldo {m})',
      stSplit: 'Divisão: {n} paga {p} · {b} paga {q}',
      trTitle: 'Troca com {n}', trTip: 'Clique num espaço vazio para escolher o item', trGive: 'você dá', trAsk: 'você pede', trReady: 'PRONTO', trWait: 'ESPERANDO',
      trHintP: 'Espaço vazio: abre o seu inventário. Item colocado: clique para tirar.', trHintB: 'Espaço vazio: abre o inventário do bot, para pedir o item.',
      trLock: 'Pronto (travar a minha parte)', trInvP: 'Seu inventário', trInvB: 'Inventário de {n}', trPickD: 'Escolha um item: ele vai para o espaço {n} e esta janela fecha.',
      trNothing: 'Nada mais para colocar.', trQty: 'Quantidade', trQtyL: 'Quantos {n}', trQtyHave: 'tem {m}', trQtyMax: 'Máx', trQtyOk: 'Colocar', trQtyOk2: 'Mudar', trQtyOut: 'Tirar', trQtyEdit: 'Quantos vão na troca?', trOut: 'Tirar {n} da troca', trEmpty: 'Espaço vazio {n}: abrir o inventário', trDone: '✓ Troca feita', trCar: 'Carro (vai para a garagem)',
      st_speed: 'Velocidade', st_curve: 'Curva', st_focus: 'Foco', st_rhythm: 'Ritmo',
      std_speed: 'Como ele pilota: quanto da velocidade final e da aceleração do carro ele aproveita (85% → 100%), nunca além do carro.',
      std_curve: 'Faz as curvas mais rápido (até +90%), freia mais em cima e chega melhor nas corridas.',
      std_focus: 'Mira no HUV e no rush: mais chance de pegar o HUV (até +35%).',
      std_rhythm: 'Mantém o ritmo do evento: menos pausa entre um e outro.',
      stTrain: 'XP {x} / {n} até o próximo ponto', stLvl: 'nível +{n}', stLevelPts: '+4 pontos a cada nível · o farm dá XP nos status do evento',
      stParts: 'Peças do carro', stLauncher: 'usa na largada do delivery e do rush', stDrifter: '{n}% por curva (Ritmo {r})', stNone: 'sem',
      stSaved: '✓ Pontos distribuídos', stResetT: 'Redefinir pontos de {b}', stResetD: 'Devolve os {n} pontos que vieram dos níveis para Pontos livres. Os pontos ganhos treinando no farm continuam.',
      stPayP: 'Jogador ({n})', stPayB: 'Bot ({n})', stPayBoth: 'Os dois juntos', stShare: '{n} paga {p} · {b} paga {q}', stHave: '{n}: {m} Mito',
      stResetGo: 'Redefinir por {c} Mito', stResetDone: '✓ Pontos redefinidos', stOff: 'Ligue o servidor para ver o status.',
      nbOpen: 'Criar bot', nbOpenN: '+ Criar bot ({n}/{m})', nbFull: 'Você já criou {m} bots com este corredor', nbTitle: 'Criar um bot',
      nbSub: 'Ele começa como um corredor novo: nível 1, licença Rookie, lado OMD, e já vem como seu amigo.',
      nbChar: 'Personagem (OMD)', nbName: 'Nome', nbNameHint: '3 a 12 letras, números ou _', nbDice: 'Nome aleatório', nbCar: 'Carro inicial', nbColor: 'Cor',
      nbGo: 'Criar', nbDone: '✓ {n} criado', nbTag: 'SEU', nbOff: 'Ligue o servidor para criar um bot.', nbAva: 'Personagem {n}',
      pfTitle: 'Desempenho (estimado)', pfD: 'A conta que o servidor usa para o bot andar e bater (carro no V + peças, status do piloto e poderes); não é a física do jogo, é como o bot corre.',
      pfTop: 'Máxima', pfNitro: 'Com nitro', pf060: '0–60 mph', pfToTop: 'Até a máxima', pfStart: 'Largada', pfNo60: 'não chega',
      pfDmg: 'Dano por batida', pfDmgL: '{a} na máxima · {b} a 60 mph', pfCrit: 'crítico {c}% ×{x}',
      licTitle: 'Licenças', licOwn: 'Ganha jogando: as condições do próprio jogo (License.xlt); os bônus valem nas recompensas dele.',
      licFixed: 'Bot do mundo: licenças fixas pelo nível e pelo estilo (seus melhores status).', licMounted: 'Equipadas',
      licHeld: 'Tem', licNext: 'Mais perto de ganhar', licNone: 'Nenhuma ainda',
      pfNow: 'Agora', pfNowDmg: 'batida agora: {d}', pfAway: 'fora do mapa agora',
      boostLine: 'Nitro: dura {d} s · enche com ~{n} drifts longos', boostD: 'Igual ao do corredor: a barra cheia dura {d} s; enche fazendo drift nas curvas (um drift longo enche 1/6, um curto um pouco; drifts em sequência fazem combo e enchem mais; com mais Curva, enche mais rápido), passando de raspão no trânsito, na contramão e rampando no caminhão-rampa (enche tudo); sozinha, bem devagar (cheia em ~{m} min). Depois de gastar, só usa de novo com a barra cheia. O poder Nitro extra dura 50% mais; o Booster do carro deixa o nitro mais rápido. Nas curvas, com o nitro ligado, faz a curva ao dobro da velocidade.', carStats: 'Status do carro', carSt: ['Velocidade', 'Aceleração', 'Dano', 'Booster'], carStD: 'V do carro + peças, aprimoramentos, sets, itens de drift e pontos de nível (como o jogo mostra). Velocidade e Aceleração acima do V: até +20% / +50%; Dano: batida no HUV e chance no rush; Booster: dura mais e recarrega mais rápido.',
      pwTitle: 'Bônus do piloto', pwSub: 'Cada status libera um bônus em 100, 200 e 300 pontos', pwCount: '{n} de {m} aprendidos', pwCombos: 'Combos', pwCombosSub: 'Juntando dois status (ou os quatro)', pwOn: 'aprendido', pwOff: 'ainda não aprendido', pwHow: 'Como conseguir: chegar em {n}', pwOnL: 'Este bot já tem', pwOffL: 'Ainda não aprendeu: treine ou dê pontos nesse status',
      xpL: 'EXP para o próximo nível', xpLeft: '{a} / {b} EXP · faltam {c}', xpMax: 'Nível máximo',
      rmBtn: 'Remover', rmBtnMade: 'Excluir', rmTitle: 'Remover {n} dos amigos', rmTitleMade: 'Excluir {n}',
      rmText: '{n} deixa de ser seu amigo, sai da sua party e do Ativado. Para ter ele de novo, adicione como amigo no jogo (seu corredor precisa ter o nível dele ou mais).',
      rmTextMade: 'Você criou {n}: ele é excluído de vez, com os carros, itens e Mito dele, e o nome fica livre. Libera uma vaga no Criar bot.',
      rmGo: 'Remover', rmGoMade: 'Excluir de vez', rmDone: '✓ {n} removido dos amigos', rmDoneMade: '✓ {n} excluído', rmOff: 'Ligue o servidor para remover um bot.',
      bmTrade: 'Trocar', bmTradeD: 'Carros e itens entre você e o bot', bmSim: 'Mapa', bmSimD: 'Mapa ao vivo e ordens', bmSimOff: 'Entre no jogo para abrir o mapa.', bmSimOffD: 'Jogo fechado: seus bots ativados trabalham sozinhos e ficam com tudo o que ganham.',
    },
    en: {
      mod_bots: 'Bots', mod_botsD: 'Enhanced Rice style simulated drivers: they drive in the Driver Dome, the cities and the Neo City base, talk in the chat, join your party and your crew, open Battle Zone rooms, sell and buy in the auction. Turning them on makes the missing bots in the database; turning them off only hides them. The server restarts.',
      botsCfg: 'Bot settings', botsOn: '✓ Bots on (server restarted)', botsOff: '✓ Bots off (server restarted)',
      botsWorkingOn: 'Making the bots and turning them on… (the server restarts)', botsWorkingOff: 'Turning off… (the server restarts)',
      botsTitle: 'Bot settings', botsSub: 'They count from the server\'s next start. Saving restarts the server, except while the game is open.',
      botsSave: 'Save', botsDefaults: 'Defaults', botsSaved: '✓ Saved, server restarted', botsLater: '✓ Saved: counts when the server restarts (the game is open)',
      botsSavedOff: '✓ Saved: counts when the server starts', botsPair: '“{a}” cannot be more than “{b}”.',
      g_general: 'What the bots do', g_dome: 'Driver Dome and cities', g_neo: 'Neo City base', g_zone: 'Battle Zone rooms', g_chat: 'Chat and challenges', g_auction: 'Auction',
      b_overlay: 'The party bots\' arrow over the game (left side)', b_zone_players: 'In a room a bot looks like a player (name, crew, car)', b_city_racers: 'City bots driving at their car\'s speed', b_zone_fill: 'Bots come into your open room', b_zone_fill_min: 'Come into your room every (min.)', b_zone_fill_max: 'Come into your room every (max.)', b_chat: 'Talk in the chat (All, party, crew)', b_city: 'Show in the Dome, the cities and Neo City', b_zone: 'Open and join Battle Zone rooms', b_auction: 'Sell and buy in the auction',
      b_race: 'Challenge you to races in the chat', b_shop_cars: 'Drive the dealership\'s cars (a different one per bot)',
      b_dome_bots: 'Bots in the Driver Dome (most)', b_dome_driving: 'Driving (the rest parked)', b_dome_leave: 'Chance to leave the Dome at each point of the way',
      b_dome_come: 'Chance a city bot comes to the Dome when there is room', b_city_driving: 'Driving in the cities (the rest parked)',
      b_neo_bots: 'Bots in the Neo City base (most)', b_neo_chance: 'Chance a bot above level 40 goes down to the base', b_mission_min: 'Mission: shortest', b_mission_max: 'Mission: longest',
      b_zone_rooms_min: 'Rooms waiting: fewest', b_zone_rooms: 'Rooms waiting: most', b_zone_every_min: 'A new room every: shortest', b_zone_every_max: 'A new room every: longest',
      b_zone_open: 'Wait for players', b_zone_join_min: 'A bot joins a room every: shortest', b_zone_join_max: 'A bot joins a room every: longest',
      b_zone_team: 'Team rooms', b_zone_crew: 'Crew vs crew rooms', b_zone_race_min: 'Race without you: shortest', b_zone_race_max: 'Race without you: longest',
      b_chatter_min: 'Talks in the chat every: shortest', b_chatter_max: 'Talks in the chat every: longest', b_answer: 'Time to answer an invitation', b_race_minutes: 'Challenge room stays open',
      b_race_exp: 'Challenge EXP bonus', b_race_mito: 'Challenge Mito bonus',
      b_auction_stock: 'Item listings', b_auction_cars: 'Car listings', b_auction_drift: 'Drift item listings', b_auction_min: 'A listing lasts: shortest', b_auction_max: 'A listing lasts: longest',
      b_drift_coin: 'G Coin reference price of drift items',
      edBots: 'Bots', edBotsOff: 'Turn on the Bots mod (in Mods) to use this.', bmTitle: '{n}\'s bots', bmFriends: 'Friends', bmAll: 'All bots (GM)', bmNone: 'No bot on your friend list yet. In the game, add a bot as a friend (it shows as [bot] Name in the list).',
      bmLevel: 'Level {n}', bmCars: '{n} car(s)', bmCrew: 'Crew', bmNoCrew: 'no crew', bmCar: 'Current car', bmInv: 'Bot inventory', bmGar: 'Bot garage', bmBusy: 'Busy in the game: {s}. Active again when it is done.',
      bmMyCars: 'Your cars ({n})', bmBotCars: '{n}\'s cars', bmGive: 'Give', bmTake: 'Take', bmCurrent: 'in use', bmPick: 'Pick a bot in the list.',
      bmGiveQ: 'Give the car {c} to {b}?\n\nIts parts must be off the car. Drift items bound to it are lost, as with a car sold in the auction.',
      bmTakeQ: 'Take the car {c} from {b}?\n\nIts parts must be off the car. Drift items bound to it are lost, as with a car sold in the auction.',
      bmGave: '✓ {c} now belongs to {b}', bmTook: '✓ {c} is yours now', bmGameOpen: 'Close the game to swap cars and change a bot\'s inventory.',
      bmEditNote: 'The bot\'s inventory and garage work like yours (parts, selling, the car in use).',
      bmMyItems: 'Your items ({n})', bmBotItems: '{n}\'s items', bmNoItems: 'No loose item (parts on a car are left out).',
      bmHowMany: 'How many {n}? (there are {m})', bmGiveItemQ: 'Give {c} to {b}?', bmTakeItemQ: 'Take {c} from {b}?',
      mrMore: 'More', mrParty: 'Party', mrJoin: 'Call into the party now', mrLeave: 'Take out of the party', mrKeepOn: 'Keep in the party (joins when you enter)', mrKeepOff: 'No longer keep in the party',
      mrCity: 'In the city', mrFollow: 'Follow you', mrStay: 'Stay here', mrNeedGame: 'Enter the game', mrNeedParty: 'Call it into the party first',
      mrWork: 'Work', mrTa: 'Delivery…', mrRace: 'Battle Zone race', mrRush: 'Wait for the rush', mrHuv: 'Chase HUV', mrOmd: 'OMD only', mrInSim: 'in the Map',
      mrStop: 'Stop what it is doing', mrStopD: '2× stops at once', mrCars: 'Cars', mrSwap: 'Change its car', mrOneCar: 'It has one car',
      mrGiveCar: 'Give {n} a car of yours…', mrTakeCar: 'Take a car from {n}…', mrItems: 'Items', mrTrade: 'Trade items and Mito', mrMore2: 'More',
      mrNoReset: 'No level points', mrDone: '✓ {n}: done', mrSwapped: '✓ {n} changed car',
      kept: 'Kept in the party', keptTag: 'PARTY', keptN: '{n}/3 kept', keptFull: '3 already kept',
      keptD: 'Kept: this bot joins your party as soon as you enter the game (up to 3). Saved with the character and carried by its export.',
      keptOn: '✓ {n} kept: joins the party when you enter the game', keptOff: '{n} no longer kept in the party',
      stTitle: 'Bot stats', stSub: 'the driver\'s, not the car\'s · 0 to 300', stFree: 'Free points: {n}', stOk: 'Confirm points', stUndo: 'Undo', stReset: 'Reset points',
      stt_speed: 'trains: TA, race, HUV', stt_curve: 'trains: TA, race', stt_focus: 'trains: rush, HUV', stt_rhythm: 'trains: TA, race, rush',
      stPlusL: 'Add a point to {s}', stNoPart: 'not on the car', stCost: 'Cost', stWho: 'Who pays?', stBal: 'balance {m} Mito',
      stPayNone: 'Neither has enough Mito for this split', stPayNoP: '{n} does not have enough Mito', stPayNoB: '{n} does not have enough Mito (balance {m})',
      stSplit: 'Split: {n} pays {p} · {b} pays {q}',
      trTitle: 'Trade with {n}', trTip: 'Click an empty slot to pick the item', trGive: 'you give', trAsk: 'you ask', trReady: 'READY', trWait: 'WAITING',
      trHintP: 'Empty slot: opens your inventory. Item placed: click to take it out.', trHintB: 'Empty slot: opens the bot\'s inventory, to ask for the item.',
      trLock: 'Ready (lock my side)', trInvP: 'Your inventory', trInvB: '{n}\'s inventory', trPickD: 'Pick an item: it goes to slot {n} and this window closes.',
      trNothing: 'Nothing more to put.', trQty: 'Amount', trQtyL: 'How many {n}', trQtyHave: 'there are {m}', trQtyMax: 'Max', trQtyOk: 'Put', trQtyOk2: 'Change', trQtyOut: 'Take out', trQtyEdit: 'How many go in the trade?', trOut: 'Take {n} out of the trade', trEmpty: 'Empty slot {n}: open the inventory', trDone: '✓ Trade done', trCar: 'Car (goes to the garage)',
      st_speed: 'Speed', st_curve: 'Cornering', st_focus: 'Focus', st_rhythm: 'Rhythm',
      std_speed: 'How he drives: how much of the car\'s top speed and acceleration he uses (85% → 100%), never beyond the car.',
      std_curve: 'Takes corners faster (up to +90%), brakes later and places better in races.',
      std_focus: 'Aims at the HUV and the rush: better HUV catch chance (up to +35%) and more rush points.',
      std_rhythm: 'Shorter pauses between jobs; with a Drifter Booster, more chance to use it in corners.',
      stTrain: 'XP {x} / {n} to the next point', stLvl: 'level +{n}', stLevelPts: '+4 points each level · the farm gives XP to the event\'s stats',
      stParts: 'Car parts', stLauncher: 'used at the start of a delivery and a rush', stDrifter: '{n}% per corner (Rhythm {r})', stNone: 'none',
      stSaved: '✓ Points assigned', stResetT: 'Reset {b}\'s points', stResetD: 'Gives the {n} points that came from levels back as free points. Points earned training in the farm stay.',
      stPayP: 'Player ({n})', stPayB: 'Bot ({n})', stPayBoth: 'Both together', stShare: '{n} pays {p} · {b} pays {q}', stHave: '{n}: {m} Mito',
      stResetGo: 'Reset for {c} Mito', stResetDone: '✓ Points reset', stOff: 'Start the server to see the stats.',
      nbOpen: 'Make a bot', nbOpenN: '+ Make a bot ({n}/{m})', nbFull: 'You already made {m} bots with this runner', nbTitle: 'Make a bot',
      nbSub: 'It starts as a new runner: level 1, Rookie license, OMD side, and it is your friend right away.',
      nbChar: 'Character (OMD)', nbName: 'Name', nbNameHint: '3 to 12 letters, digits or _', nbDice: 'Random name', nbCar: 'Starter car', nbColor: 'Colour',
      nbGo: 'Make', nbDone: '✓ {n} made', nbTag: 'YOURS', nbOff: 'Start the server to make a bot.', nbAva: 'Character {n}',
      pfTitle: 'Performance (estimated)', pfD: 'The sums the server uses for the bot to drive and hit (the car at its V + parts, the driver\'s stats and powers); not the game\'s physics: how the bot races.',
      pfTop: 'Top', pfNitro: 'With nitro', pf060: '0–60 mph', pfToTop: 'To the top', pfStart: 'Start', pfNo60: 'never',
      pfDmg: 'Damage per hit', pfDmgL: '{a} at the top · {b} at 60 mph', pfCrit: 'critical {c}% ×{x}',
      licTitle: 'Licenses', licOwn: 'Earned by playing: the game\'s own conditions (License.xlt); their bonuses apply to its rewards.',
      licFixed: 'World bot: fixed licenses by its level and style (its best stats).', licMounted: 'Mounted',
      licHeld: 'Holds', licNext: 'Closest to earn', licNone: 'None yet',
      pfNow: 'Now', pfNowDmg: 'a hit now: {d}', pfAway: 'off the map now',
      boostLine: 'Nitro: lasts {d} s · fills with ~{n} long drifts', boostD: 'As the player\'s: full, it lasts {d} s; drifting through curves fills it (a long drift 1/6, a short one a little; drifts in a row make a combo and fill more; more Curva fills faster), so do near misses of the traffic, the wrong way and a ramp truck (all of it); on its own very slowly (full in ~{m} min). Used up, it is used again only when full. Nitro extra lasts 50% longer; the car\'s Boost makes the nitro faster. In a curve with the nitro on it takes the curve at twice the speed.', carStats: 'Car stats', carSt: ['Speed', 'Accel', 'Crash', 'Boost'], carStD: 'The car\'s V + parts, enhancement, sets, drift items and level points (as the game shows them). Speed and Accel above the V: up to +20% / +50%; Crash: HUV hits and the rush chance; Boost: lasts longer, recharges faster.',
      pwTitle: 'Driver bonuses', pwSub: 'Each stat unlocks a bonus at 100, 200 and 300 points', pwCount: '{n} of {m} learned', pwCombos: 'Combos', pwCombosSub: 'Two stats together (or all four)', pwOn: 'learned', pwOff: 'not learned yet', pwHow: 'How to get it: reach {n}', pwOnL: 'This bot has it', pwOffL: 'Not learned yet: train or give points to that stat',
      xpL: 'EXP to the next level', xpLeft: '{a} / {b} EXP · {c} to go', xpMax: 'Top level',
      rmBtn: 'Remove', rmBtnMade: 'Delete', rmTitle: 'Remove {n} from friends', rmTitleMade: 'Delete {n}',
      rmText: '{n} stops being your friend and leaves your party and the kept list. To have it back, add it as a friend in the game (your runner needs its level or more).',
      rmTextMade: 'You made {n}: it is deleted for good, with its cars, items and Mito, and the name is free again. Frees a Make a bot slot.',
      rmGo: 'Remove', rmGoMade: 'Delete for good', rmDone: '✓ {n} removed from friends', rmDoneMade: '✓ {n} deleted', rmOff: 'Start the server to remove a bot.',
      bmTrade: 'Trade', bmTradeD: 'Cars and items between you and the bot', bmSim: 'Map', bmSimD: 'Live map and orders', bmSimOff: 'Enter the game to open the map.', bmSimOffD: 'Game closed: your kept bots work on their own and keep all they earn.',
    },
  };
  // Russian (user 2026-12-29: the whole bots window; it was English but for the Mods page's names)
  X.ru = Object.assign({}, X.en, {
   "mod_botsD": "Симулированные водители в стиле Enhanced Rice: ездят в Driver Dome, по городам и по базе Neo City, общаются в чате, вступают в вашу группу и команду, открывают комнаты Battle Zone, продают и покупают на аукционе. При включении в базе создаются недостающие боты; выключение их только скрывает. Сервер перезапускается.",
   "botsWorkingOn": "Создаём ботов и включаем их… (сервер перезапускается)",
   "botsWorkingOff": "Выключаем… (сервер перезапускается)",
   "botsSub": "Действуют со следующего запуска сервера. Сохранение перезапускает сервер, кроме времени, когда открыта игра.",
   "botsSaved": "✓ Сохранено, сервер перезапущен",
   "botsLater": "✓ Сохранено: подействует после перезапуска сервера (игра открыта)",
   "botsSavedOff": "✓ Сохранено: подействует при запуске сервера",
   "botsPair": "«{a}» не может быть больше, чем «{b}».",
   "g_general": "Что делают боты",
   "g_dome": "Driver Dome и города",
   "g_neo": "База Neo City",
   "g_zone": "Комнаты Battle Zone",
   "g_chat": "Чат и вызовы",
   "g_auction": "Аукцион",
   "b_overlay": "Стрелка ботов группы поверх игры (слева)",
   "b_zone_players": "В комнате бот выглядит как игрок (имя, команда, машина)",
   "b_city_racers": "Боты в городе едут со скоростью своей машины",
   "b_zone_fill": "Боты заходят в вашу открытую комнату",
   "b_zone_fill_min": "Заходят в вашу комнату каждые (мин.)",
   "b_zone_fill_max": "Заходят в вашу комнату каждые (макс.)",
   "b_chat": "Общаются в чате (Все, группа, команда)",
   "b_city": "Появляются в Dome, в городах и в Neo City",
   "b_zone": "Открывают комнаты Battle Zone и входят в них",
   "b_auction": "Продают и покупают на аукционе",
   "b_race": "Вызывают вас на гонки в чате",
   "b_shop_cars": "Ездят на машинах из автосалона (у каждого бота своя)",
   "b_dome_bots": "Боты в Driver Dome (максимум)",
   "b_dome_driving": "Едут (остальные припаркованы)",
   "b_dome_leave": "Шанс уйти из Dome на каждой точке пути",
   "b_dome_come": "Шанс, что бот из города приедет в Dome, если есть место",
   "b_city_driving": "Едут по городам (остальные припаркованы)",
   "b_neo_bots": "Боты на базе Neo City (максимум)",
   "b_neo_chance": "Шанс, что бот выше 40 уровня спустится на базу",
   "b_mission_min": "Миссия: минимум",
   "b_mission_max": "Миссия: максимум",
   "b_zone_rooms_min": "Ожидающих комнат: минимум",
   "b_zone_rooms": "Ожидающих комнат: максимум",
   "b_zone_every_min": "Новая комната каждые: минимум",
   "b_zone_every_max": "Новая комната каждые: максимум",
   "b_zone_open": "Ждать игроков",
   "b_zone_join_min": "Бот входит в комнату каждые: минимум",
   "b_zone_join_max": "Бот входит в комнату каждые: максимум",
   "b_zone_team": "Командные комнаты",
   "b_zone_crew": "Комнаты команда против команды",
   "b_zone_race_min": "Гонка без вас: минимум",
   "b_zone_race_max": "Гонка без вас: максимум",
   "b_chatter_min": "Пишет в чат каждые: минимум",
   "b_chatter_max": "Пишет в чат каждые: максимум",
   "b_answer": "Время ответа на приглашение",
   "b_race_minutes": "Комната вызова открыта",
   "b_race_exp": "Бонус опыта за вызов",
   "b_race_mito": "Бонус Mito за вызов",
   "b_auction_stock": "Лоты предметов",
   "b_auction_cars": "Лоты машин",
   "b_auction_drift": "Лоты дрифт-предметов",
   "b_auction_min": "Лот длится: минимум",
   "b_auction_max": "Лот длится: максимум",
   "b_drift_coin": "Базовая цена дрифт-предметов в G Coin",
   "edBots": "Боты",
   "edBotsOff": "Включите мод Боты (в разделе Моды), чтобы пользоваться этим.",
   "bmTitle": "Боты {n}",
   "bmFriends": "Друзья",
   "bmAll": "Все боты (GM)",
   "bmNone": "В списке друзей пока нет ботов. В игре добавьте бота в друзья (в списке он показан как [bot] Имя).",
   "bmLevel": "Уровень {n}",
   "bmCars": "Машин: {n}",
   "bmCrew": "Команда",
   "bmNoCrew": "без команды",
   "bmCar": "Текущая машина",
   "bmInv": "Инвентарь бота",
   "bmGar": "Гараж бота",
   "bmBusy": "Занят в игре: {s}. Снова доступен, когда закончит.",
   "bmMyCars": "Ваши машины ({n})",
   "bmBotCars": "Машины {n}",
   "bmGive": "Отдать",
   "bmTake": "Забрать",
   "bmCurrent": "используется",
   "bmPick": "Выберите бота в списке.",
   "bmGiveQ": "Отдать машину {c} боту {b}?\n\nДетали должны быть сняты с машины. Привязанные к ней дрифт-предметы пропадут, как при продаже машины на аукционе.",
   "bmTakeQ": "Забрать машину {c} у {b}?\n\nДетали должны быть сняты с машины. Привязанные к ней дрифт-предметы пропадут, как при продаже машины на аукционе.",
   "bmGave": "✓ {c} теперь принадлежит {b}",
   "bmTook": "✓ {c} теперь ваша",
   "bmGameOpen": "Закройте игру, чтобы менять машины и инвентарь бота.",
   "bmEditNote": "Инвентарь и гараж бота работают как ваши (детали, продажа, текущая машина).",
   "bmMyItems": "Ваши предметы ({n})",
   "bmBotItems": "Предметы {n}",
   "bmNoItems": "Нет свободных предметов (детали на машине не показаны).",
   "bmHowMany": "Сколько {n}? (есть {m})",
   "bmGiveItemQ": "Отдать {c} боту {b}?",
   "bmTakeItemQ": "Забрать {c} у {b}?",
   "mrMore": "Ещё",
   "mrParty": "Группа",
   "mrJoin": "Позвать в группу сейчас",
   "mrLeave": "Убрать из группы",
   "mrKeepOn": "Закрепить в группе (входит, когда вы заходите)",
   "mrKeepOff": "Больше не закреплять в группе",
   "mrCity": "В городе",
   "mrFollow": "Следовать за вами",
   "mrStay": "Стоять здесь",
   "mrNeedGame": "Войдите в игру",
   "mrNeedParty": "Сначала позовите его в группу",
   "mrWork": "Работа",
   "mrTa": "Доставка…",
   "mrRace": "Гонка Battle Zone",
   "mrRush": "Ждать Rush",
   "mrHuv": "Погоня HUV",
   "mrOmd": "Только OMD",
   "mrInSim": "на карте",
   "mrStop": "Прекратить текущее",
   "mrStopD": "2× — остановить сразу",
   "mrCars": "Машины",
   "mrSwap": "Сменить его машину",
   "mrOneCar": "У него одна машина",
   "mrGiveCar": "Отдать {n} свою машину…",
   "mrTakeCar": "Забрать машину у {n}…",
   "mrItems": "Предметы",
   "mrTrade": "Обмен предметами и Mito",
   "mrMore2": "Ещё",
   "mrNoReset": "Нет очков уровня",
   "mrDone": "✓ {n}: готово",
   "mrSwapped": "✓ {n} сменил машину",
   "kept": "Закреплён в группе",
   "keptTag": "ГРУППА",
   "keptN": "закреплено {n}/3",
   "keptFull": "Уже закреплено 3",
   "keptD": "Закреплён: этот бот входит в вашу группу, как только вы заходите в игру (до 3). Сохраняется с персонажем и переносится его экспортом.",
   "keptOn": "✓ {n} закреплён: войдёт в группу, когда вы зайдёте в игру",
   "keptOff": "{n} больше не закреплён в группе",
   "stTitle": "Параметры бота",
   "stSub": "водителя, а не машины · от 0 до 300",
   "stFree": "Свободных очков: {n}",
   "stOk": "Подтвердить очки",
   "stUndo": "Отменить",
   "stReset": "Сбросить очки",
   "stt_speed": "тренируется: TA, гонка, HUV",
   "stt_curve": "тренируется: TA, гонка",
   "stt_focus": "тренируется: Rush, HUV",
   "stt_rhythm": "тренируется: TA, гонка, Rush",
   "stPlusL": "Добавить очко в {s}",
   "stNoPart": "нет на машине",
   "stCost": "Стоимость",
   "stWho": "Кто платит?",
   "stBal": "баланс {m} Mito",
   "stPayNone": "Ни у кого нет столько Mito для такого деления",
   "stPayNoP": "У {n} недостаточно Mito",
   "stPayNoB": "У {n} недостаточно Mito (баланс {m})",
   "stSplit": "Деление: {n} платит {p} · {b} платит {q}",
   "trTitle": "Обмен с {n}",
   "trTip": "Нажмите на пустую ячейку, чтобы выбрать предмет",
   "trGive": "вы отдаёте",
   "trAsk": "вы просите",
   "trReady": "ГОТОВ",
   "trWait": "ЖДЁТ",
   "trHintP": "Пустая ячейка: открывает ваш инвентарь. Предмет на месте: нажмите, чтобы убрать.",
   "trHintB": "Пустая ячейка: открывает инвентарь бота, чтобы попросить предмет.",
   "trLock": "Готово (закрыть свою сторону)",
   "trInvP": "Ваш инвентарь",
   "trInvB": "Инвентарь {n}",
   "trPickD": "Выберите предмет: он попадёт в ячейку {n}, и это окно закроется.",
   "trNothing": "Больше нечего положить.",
   "trQty": "Количество",
   "trQtyL": "Сколько {n}",
   "trQtyHave": "есть {m}",
   "trQtyMax": "Макс.",
   "trQtyOk": "Положить",
   "trQtyOk2": "Изменить",
   "trQtyOut": "Убрать",
   "trQtyEdit": "Сколько идёт в обмен?",
   "trOut": "Убрать {n} из обмена",
   "trEmpty": "Пустая ячейка {n}: открыть инвентарь",
   "trDone": "✓ Обмен выполнен",
   "trCar": "Машина (уходит в гараж)",
   "st_speed": "Скорость",
   "st_curve": "Повороты",
   "st_focus": "Фокус",
   "st_rhythm": "Ритм",
   "std_speed": "Как он водит: насколько использует максимальную скорость и разгон машины (85% → 100%), никогда выше машины.",
   "std_curve": "Проходит повороты быстрее (до +90%), тормозит позже и занимает места выше в гонках.",
   "std_focus": "Целится в HUV и Rush: выше шанс поймать HUV (до +35%) и больше очков Rush.",
   "std_rhythm": "Короче паузы между заданиями; с Drifter Booster чаще использует его в поворотах.",
   "stTrain": "Опыт {x} / {n} до следующего очка",
   "stLvl": "уровень +{n}",
   "stLevelPts": "+4 очка за каждый уровень · фарм даёт опыт параметрам своего занятия",
   "stParts": "Детали машины",
   "stLauncher": "используется на старте доставки и Rush",
   "stDrifter": "{n}% на поворот (Ритм {r})",
   "stNone": "нет",
   "stSaved": "✓ Очки распределены",
   "stResetT": "Сбросить очки {b}",
   "stResetD": "Возвращает {n} очков, полученных за уровни, как свободные. Очки, заработанные тренировкой в фарме, остаются.",
   "stPayP": "Игрок ({n})",
   "stPayB": "Бот ({n})",
   "stPayBoth": "Оба вместе",
   "stShare": "{n} платит {p} · {b} платит {q}",
   "stHave": "{n}: {m} Mito",
   "stResetGo": "Сбросить за {c} Mito",
   "stResetDone": "✓ Очки сброшены",
   "stOff": "Запустите сервер, чтобы увидеть параметры.",
   "nbOpen": "Создать бота",
   "nbOpenN": "+ Создать бота ({n}/{m})",
   "nbFull": "Вы уже создали {m} ботов этим персонажем",
   "nbTitle": "Создать бота",
   "nbSub": "Он начинает как новый персонаж: уровень 1, лицензия Rookie, сторона OMD, и сразу становится вашим другом.",
   "nbChar": "Персонаж (OMD)",
   "nbName": "Имя",
   "nbNameHint": "от 3 до 12 букв, цифр или _",
   "nbDice": "Случайное имя",
   "nbCar": "Стартовая машина",
   "nbColor": "Цвет",
   "nbGo": "Создать",
   "nbDone": "✓ {n} создан",
   "nbTag": "ВАШ",
   "nbOff": "Запустите сервер, чтобы создать бота.",
   "nbAva": "Персонаж {n}",
   "pfTitle": "Характеристики (оценка)",
   "pfD": "Расчёты, которые сервер использует, чтобы бот ехал и наносил удары (машина в своём V + детали, параметры и бонусы водителя); не физика игры: как гоняет бот.",
   "pfTop": "Максимум",
   "pfNitro": "С нитро",
   "pf060": "0–60 миль/ч",
   "pfToTop": "До максимума",
   "pfStart": "Старт",
   "pfNo60": "никогда",
   "pfDmg": "Урон за удар",
   "pfDmgL": "{a} на максимуме · {b} на 60 миль/ч",
   "pfCrit": "крит {c}% ×{x}",
   "licTitle": "Лицензии",
   "licOwn": "Получены в игре: собственные условия игры (License.xlt); их бонусы действуют на награды.",
   "licFixed": "Бот мира: постоянные лицензии по его уровню и стилю (его лучшие параметры).",
   "licMounted": "Надета",
   "licHeld": "Есть",
   "licNext": "Ближе всего к получению",
   "licNone": "Пока нет",
   "pfNow": "Сейчас",
   "pfNowDmg": "удар сейчас: {d}",
   "pfAway": "сейчас не на карте",
   "boostLine": "Нитро: длится {d} с · заполняется примерно за {n} длинных дрифтов",
   "boostD": "Как у игрока: полное длится {d} с; дрифт в поворотах заполняет его (длинный дрифт 1/6, короткий немного; дрифты подряд дают комбо и заполняют больше; чем выше Повороты, тем быстрее), а также опасные обгоны, встречная полоса и грузовик-трамплин (всё сразу); само по себе очень медленно (полное примерно за {m} мин). Израсходованное используется снова только когда полное. Nitro extra длится на 50% дольше; Boost машины делает нитро быстрее. В повороте с включённым нитро он проходит поворот вдвое быстрее.",
   "carStats": "Параметры машины",
   "carStD": "V машины + детали, улучшения, наборы, дрифт-предметы и очки уровня (как их показывает игра). Скорость и Разгон выше V: до +20% / +50%; Crash: удары по HUV и шанс в Rush; Boost: дольше длится, быстрее заряжается.",
   "pwTitle": "Бонусы водителя",
   "pwSub": "Каждый параметр открывает бонус на 100, 200 и 300 очках",
   "pwCount": "изучено {n} из {m}",
   "pwCombos": "Комбо",
   "pwCombosSub": "Два параметра вместе (или все четыре)",
   "pwOn": "изучено",
   "pwOff": "ещё не изучено",
   "pwHow": "Как получить: достигнуть {n}",
   "pwOnL": "У этого бота есть",
   "pwOffL": "Ещё не изучено: тренируйте этот параметр или дайте ему очки",
   "xpL": "Опыт до следующего уровня",
   "xpLeft": "{a} / {b} опыта · осталось {c}",
   "xpMax": "Максимальный уровень",
   "rmBtn": "Убрать",
   "rmBtnMade": "Удалить",
   "rmTitle": "Убрать {n} из друзей",
   "rmTitleMade": "Удалить {n}",
   "rmText": "{n} перестаёт быть вашим другом и уходит из группы и из списка закреплённых. Чтобы вернуть, добавьте его в друзья в игре (ваш персонаж должен быть его уровня или выше).",
   "rmTextMade": "{n} создан вами: он будет удалён навсегда, вместе с машинами, предметами и Mito, а имя снова станет свободным. Освобождает место для «Создать бота».",
   "rmGo": "Убрать",
   "rmGoMade": "Удалить навсегда",
   "rmDone": "✓ {n} убран из друзей",
   "rmDoneMade": "✓ {n} удалён",
   "rmOff": "Запустите сервер, чтобы убрать бота.",
   "bmTrade": "Обмен",
   "bmTradeD": "Машины и предметы между вами и ботом",
   "bmSim": "Карта",
   "bmSimD": "Карта в реальном времени и приказы",
   "bmSimOff": "Войдите в игру, чтобы открыть карту.",
   "bmSimOffD": "Игра закрыта: ваши закреплённые боты работают сами и оставляют себе всё заработанное."
  }, {
    mod_bots: 'Боты', botsCfg: 'Настройки ботов', botsTitle: 'Настройки ботов', botsSave: 'Сохранить', botsDefaults: 'По умолчанию',
    botsOn: '✓ Боты включены (сервер перезапущен)', botsOff: '✓ Боты выключены (сервер перезапущен)',
  });
  const ERR = {
    pt: { limit: 'Você já criou 5 bots com este corredor.', bad_name: 'Nome inválido: 3 a 12 letras, números ou _.', name_taken: 'Esse nome já está em uso.', bad_avatar: 'Escolha um personagem.', bad_car: 'Escolha um carro inicial.', bad_color: 'Escolha uma das cores do carro.', no_name: 'Não achei um nome livre, tente de novo.',
      not_online: 'Esse corredor não está no jogo agora.', auc_item: 'Esse item não pode ser dado (está no carro, no leilão ou é preso ao personagem).', no_item: 'Item não encontrado.', garage_full: 'Garagem cheia.', car_current: 'Esse é o carro que você está usando: troque de carro antes.', bot_last_car: 'É o único carro do bot.', car_parts: 'Tire as peças do carro antes.',
      not_friend: 'Esse bot não é seu amigo.', no_points: 'Sem pontos livres.', max: 'Esse status já está no máximo (300).', nothing: 'Não há pontos de nível para redefinir.',
      no_mito_player: 'Você não tem Mito suficiente.', no_mito_bot: 'O bot não tem Mito suficiente.', not_bot: 'Bot não encontrado.', party_full: 'No máximo 3 bots na party.', no_char: 'Corredor não encontrado.', server_off: 'O servidor está desligado.', not_party: 'Esse bot não está na sua party.', real_party: 'Você está numa party com jogadores.', in_party: 'Já está na party.', not_online: 'Entre no jogo primeiro.', busy: 'O bot está ocupado.', no_way: 'Não há rua até esse ponto.', not_omd: 'Chase HUV é só para OMD.', no_bot: 'Bot não encontrado.', not_gm: 'Só um GM vê todos os bots.', game_open: 'Feche o jogo para trocar carros e mexer no inventário de um bot.' },
    en: { limit: 'You already made 5 bots with this runner.', bad_name: 'Bad name: 3 to 12 letters, digits or _.', name_taken: 'That name is taken.', bad_avatar: 'Pick a character.', bad_car: 'Pick a starter car.', bad_color: 'Pick one of the car colours.', no_name: 'No free name found, try again.',
      not_online: 'That runner is not in the game now.', auc_item: 'That item cannot be given (on a car, in the auction or bound).', no_item: 'Item not found.', garage_full: 'The garage is full.', car_current: 'That is the car you are using: switch cars first.', bot_last_car: 'It is the bot\'s only car.', car_parts: 'Take the parts off the car first.',
      not_friend: 'That bot is not your friend.', no_points: 'No free points.', max: 'That stat is already at the top (300).', nothing: 'No level points to reset.',
      no_mito_player: 'You do not have enough Mito.', no_mito_bot: 'The bot does not have enough Mito.', not_bot: 'Bot not found.', party_full: 'At most 3 bots in the party.', no_char: 'Character not found.', server_off: 'The server is off.', not_party: 'That bot is not in your party.', real_party: 'You are in a party with players.', in_party: 'Already in the party.', not_online: 'Enter the game first.', busy: 'The bot is busy.', no_way: 'No road to that point.', not_omd: 'Chase HUV is OMD only.', no_bot: 'Bot not found.', not_gm: 'Only a GM sees every bot.', game_open: 'Close the game to swap cars and change a bot\'s inventory.' },
    ru: {
   "limit": "Вы уже создали 5 ботов этим персонажем.",
   "bad_name": "Неверное имя: от 3 до 12 букв, цифр или _.",
   "name_taken": "Это имя уже занято.",
   "bad_avatar": "Выберите персонажа.",
   "bad_car": "Выберите стартовую машину.",
   "bad_color": "Выберите один из цветов машины.",
   "no_name": "Свободное имя не найдено, попробуйте ещё раз.",
   "not_online": "Сначала войдите в игру.",
   "auc_item": "Этот предмет нельзя отдать (на машине, на аукционе или привязан).",
   "no_item": "Предмет не найден.",
   "garage_full": "Гараж полон.",
   "car_current": "Это машина, на которой вы едете: сначала смените машину.",
   "bot_last_car": "Это единственная машина бота.",
   "car_parts": "Сначала снимите детали с машины.",
   "not_friend": "Этот бот не ваш друг.",
   "no_points": "Нет свободных очков.",
   "max": "Этот параметр уже на максимуме (300).",
   "nothing": "Нет очков уровня для сброса.",
   "no_mito_player": "У вас недостаточно Mito.",
   "no_mito_bot": "У бота недостаточно Mito.",
   "not_bot": "Бот не найден.",
   "party_full": "В группе не больше 3 ботов.",
   "no_char": "Персонаж не найден.",
   "server_off": "Сервер выключен.",
   "not_party": "Этого бота нет в вашей группе.",
   "real_party": "Вы в группе с игроками.",
   "in_party": "Уже в группе.",
   "busy": "Бот занят.",
   "no_way": "Нет дороги до этой точки.",
   "not_omd": "Погоня HUV только для OMD.",
   "no_bot": "Бот не найден.",
   "not_gm": "Всех ботов видит только GM.",
   "game_open": "Закройте игру, чтобы менять машины и инвентарь бота."
  }
  };
  for (const l of Object.keys(window.TX)) {
    Object.assign(window.TX[l], X[l] || X.en);
    window.TX[l].err = Object.assign({}, ERR[l] || ERR.en, window.TX[l].err || {});
  }

  const unitText = (u) => (u === 's' ? 's' : u === 'min' ? 'min' : u);

  // ---- the bots menu (the account window's "Bots"): the character's bot friends, GMs every bot ----
  window.openBots = async function openBots(accId, chars, firstCid, back, gm, botCid) {
    let made = 0, nb = null, rmOpen = false;          // "Criar bot": the bots this runner made; nb = the open dialog's state
    let cid = firstCid, tab = 'friends', list = [], sel = null, mine = null, theirs = null, myInv = null, botInv = null, msg = '';
    // the driver stats (botctl stats): pend = points being given, not confirmed yet
    let stats = null, statsMsg = '', pend = [0, 0, 0, 0], showTrade = false, resetOpen = false, payer = 'p', share = 25000;
    const KEYS = ['speed', 'curve', 'focus', 'rhythm'];
    // "Ativado": the bots kept in the character's party (botctl keep; saved with the character, at most 3)
    let kept = null, licOf = {};
    const loadKept = async () => { try { kept = (await window.odc.bots('keep', accId, cid, { name: ch().name })).names; } catch { kept = null; } };
    const isKept = (b) => !!kept && kept.some((n) => n.toLowerCase() === b.name.toLowerCase());
    const loadStats = async () => {
      stats = null; statsMsg = ''; pend = [0, 0, 0, 0]; resetOpen = false;
      if (!sel) return;
      try { stats = await window.odc.bots('stats', accId, cid, { bot: sel.cid }); } catch (e) { statsMsg = /server_off/.test(String(e && e.message)) ? T.stOff : errText(e); }
    };
    const ICON = { speed: 'M5 18a8 8 0 1 1 14 0M12 14l4-5', curve: 'M4 20c0-9 7-16 16-16M16 4h4v4',
      focus: 'M12 3v4M12 17v4M3 12h4M17 12h4M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8', rhythm: 'M3 12h4l3-7l4 14l3-7h4' };
    const fmt = (n) => Number(n || 0).toLocaleString('pt-BR');
    // the powers' names and what they do in the launcher's language (the server sends them in Portuguese:
    // botstats.POWERS; user 2026-12-29 11:50: "Até os nomes do bonus"), the stats in "Velocidade 200 + Curva 200" too
    const PW_TX = {
      en: {
        goodstart: ['Good start', 'Starts rolling in deliveries and the rush (35% of top speed)'],
        launch: ['Perfect start', 'Speed 100 + Rhythm 100: starts rolling at 60% of top speed, like the Launcher'],
        draft: ['Slipstream', '+10% speed on long straights'], nitro: ['Extra nitro', 'The booster lasts 50% longer'],
        drift: ['Drift', 'Drifts in every corner'], perfectdrift: ['Perfect drift', 'Takes corners 15% faster'],
        line: ['Racing line', 'Deliveries 5% faster'], nose: ['HUV sense', 'HUV calls in half the time (3-10 s)'],
        ghost: ['Friendly ghost', 'No hit on the HUV for 15 s: appears right behind it'],
        ghostplus: ['Ghost plus', 'Appears behind the HUV in 7 s and has Critical hit (20% of hits x2)'],
        nopause: ['No break', 'Goes straight to the next delivery, no break'], combo: ['Combo', '+10% EXP and Mito on everything it earns'],
        tireless: ['Tireless', '+20% training XP'],
        cornerking: ['Corner king', 'Comes out of corners accelerating hard: +20% acceleration'],
        legend: ['Track legend', 'Deliveries 8% faster (instead of Racing line) and stronger in races'],
        charge: ['Charge', 'Attacks the HUV with +20% speed: hits harder'],
        predator: ['Predator', 'Never loses the HUV (appears behind it in 3 s) and hits hard even when slow'],
        shortcut: ['Shortcut', 'In its own chase, catches the HUVs 20% faster'],
        trap: ['Corner them', '+15% chance to catch the HUV in its own chase and +10 chance in the Rush'],
        lucky: ['Big luck', '+50% chance of an item dropping on HUV hits'],
        marathon: ['Marathoner', 'After each chase it goes straight for the next HUV'],
        double: ['Double lap', '15% chance that a delivery lap pays double'],
        elite: ['Elite training', '+30% training XP in deliveries and races'],
        ace: ['Ace driver', '+10% on everything: corners, HUV damage, chase and Rush chances, EXP and Mito (within the car\'s limit)'],
      },
      ru: {
        goodstart: ['Хороший старт', 'Стартует с ходу в доставке и в Rush (35% макс. скорости)'],
        launch: ['Идеальный старт', 'Скорость 100 + Ритм 100: стартует на 60% макс. скорости, как Launcher'],
        draft: ['Слипстрим', '+10% скорости на длинных прямых'], nitro: ['Больше нитро', 'Бустер работает на 50% дольше'],
        drift: ['Дрифт', 'Дрифтует в каждом повороте'], perfectdrift: ['Идеальный дрифт', 'Проходит повороты на 15% быстрее'],
        line: ['Идеальная траектория', 'Доставка на 5% быстрее'], nose: ['Нюх на HUV', 'Вызов HUV вдвое быстрее (3-10 с)'],
        ghost: ['Добрый призрак', 'Без удара по HUV 15 с: появляется прямо за ним'],
        ghostplus: ['Призрак плюс', 'Появляется за HUV через 7 с и наносит критический удар (20% ударов x2)'],
        nopause: ['Без паузы', 'Сразу едет на следующую доставку, без паузы'], combo: ['Комбо', '+10% опыта и Mito со всего заработка'],
        tireless: ['Неутомимый', '+20% опыта тренировки'],
        cornerking: ['Король поворотов', 'Выходит из поворотов с сильным разгоном: +20% ускорения'],
        legend: ['Легенда трассы', 'Доставка на 8% быстрее (вместо Идеальной траектории) и сильнее в гонках'],
        charge: ['Натиск', 'Атакует HUV с +20% скорости: бьёт сильнее'],
        predator: ['Хищник', 'Никогда не теряет HUV (появляется за ним через 3 с) и бьёт сильно даже на малой скорости'],
        shortcut: ['Срезка', 'В своей погоне ловит HUV на 20% быстрее'],
        trap: ['Загнать в угол', '+15% шанс поймать HUV в своей погоне и +10 к шансу в Rush'],
        lucky: ['Большая удача', '+50% шанс выпадения предмета при ударах по HUV'],
        marathon: ['Марафонец', 'После каждой погони сразу берётся за следующий HUV'],
        double: ['Двойной круг', '15% шанс, что круг доставки оплатится вдвое'],
        elite: ['Элитная тренировка', '+30% опыта тренировки в доставке и гонках'],
        ace: ['Ас за рулём', '+10% ко всему: повороты, урон по HUV, шансы в погоне и Rush, опыт и Mito (в пределах машины)'],
      },
    };
    const PW_STAT = { Velocidade: 'st_speed', Curva: 'st_curve', Foco: 'st_focus', Ritmo: 'st_rhythm' };
    const pwLoc = (w) => {
      const tx = (PW_TX[L] || {})[w.key];
      const need = String(w.need || '').replace(/Velocidade|Curva|Foco|Ritmo/g, (x) => T[PW_STAT[x]] || x);
      return Object.assign({}, w, { name: tx ? tx[0] : w.name, what: tx ? tx[1] : w.what, need });
    };
    // the powers' icons (botstats.POWERS keys; user 2026-12-09: "faz uns icone para cada um")
    const PW_ICON = {
      goodstart: 'M5 21V4 M5 4h11l-2 4 2 4H5',
      launch: 'M5 19l3-3 M14 4c3 0 6 3 6 6l-7 7-6-6z M9 15l-3-1 M10 18l1 3 M15 9h.01',
      draft: 'M3 8h11a3 3 0 1 0-3-3 M3 12h16 M3 16h11a3 3 0 1 1-3 3',
      nitro: 'M12 3c2 4 6 6 6 11a6 6 0 0 1-12 0c0-3 2-4 3-6 1 2 2 3 3 3 0-3-1-5 0-8z',
      drift: 'M4 19c0-8 5-13 13-13 M14 3l3 3-3 3',
      perfectdrift: 'M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6-5.3-3-5.3 3 1.2-6L3.4 9.3l6-.7z',
      line: 'M4 19c4 0 4-14 8-14s4 14 8 14 M4 19h.01 M20 19h.01',
      nose: 'M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0 M9 12a3 3 0 1 0 6 0a3 3 0 1 0-6 0 M12 12l6-5',
      ghost: 'M6 20V10a6 6 0 0 1 12 0v10l-2-2-2 2-2-2-2 2-2-2z M10 10h.01 M14 10h.01',
      ghostplus: 'M5 20V11a6 6 0 0 1 10-4.5 M15 20l-2-2-2 2-2-2-2 2-2-2 M9 11h.01 M18 4v6 M15 7h6 M15 14v6',
      nopause: 'M4 6l7 6-7 6z M13 6l7 6-7 6z',
      combo: 'M9 15l6-6 M7 11l-2 2a3 3 0 0 0 4 4l2-2 M13 7l2-2a3 3 0 0 1 4 4l-2 2',
      tireless: 'M3 8h15v8H3z M21 11v2 M6 10v4 M9 10v4 M12 10v4 M15 10v4',
      cornerking: 'M3 18h18 M4 18l2-9 4 4 2-7 2 7 4-4 2 9',
      legend: 'M8 21h8 M12 17v4 M7 4h10v5a5 5 0 0 1-10 0z M7 6H4a3 3 0 0 0 3 4 M17 6h3a3 3 0 0 1-3 4',
      charge: 'M13 3L5 14h6l-1 7 8-11h-6z',
      predator: 'M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z M9 11l2 2 4-4',
      shortcut: 'M5 19V9a4 4 0 0 1 4-4h10 M15 1l4 4-4 4 M5 19h.01',
      trap: 'M4 12a8 8 0 1 0 16 0a8 8 0 1 0-16 0 M12 4v4 M12 16v4 M4 12h4 M16 12h4',
      lucky: 'M12 12c-2-4-7-4-7 0s5 4 7 0z M12 12c2-4 7-4 7 0s-5 4-7 0z M12 12c-4-2-4-7 0-7s4 5 0 7z M12 12c-4 2-4 7 0 7 M12 19l2 3',
      marathon: 'M12 3v4 M12 17v4 M3 12h4 M17 12h4 M6 6l2.5 2.5 M15.5 15.5L18 18 M6 18l2.5-2.5 M15.5 8.5L18 6 M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
      double: 'M4 7h11l3 3v7H4z M8 7V4h9l3 3v7h-2 M8 12h6',
      elite: 'M6 9a6 6 0 1 0 12 0 6 6 0 1 0-12 0 M9 14l-2 7 5-3 5 3-2-7',
      ace: 'M12 2l3 6 6 .9-4.5 4.4 1 6.2L12 16.6 6.5 19.5l1-6.2L3 8.9 9 8z M12 7v6',
    };
    const PW_COL = { speed: '#FF8A2B', curve: '#2BC8FF', focus: '#B07CFF', rhythm: '#3DDC84' };
    const statsHtml = () => {
      if (!stats) return `<div class="bm-stats"><div class="st-head"><h3>${esc(T.stTitle)}</h3></div><div class="muted small">${esc(statsMsg || T.loading)}</div></div>`;
      const left = (stats.free || 0) - pend.reduce((a, b) => a + b, 0);
      const ritmo = stats.stats[3].v + pend[3];
      const pt = stats.parts || {};
      return `<div class="bm-stats">
        <div class="st-head"><h3>${esc(T.stTitle)}</h3><span class="muted small">${esc(T.stSub)}</span><span class="grow"></span>
          <span class="st-free${left ? ' on' : ''}">${esc(t('stFree', { n: left }))}</span></div>
        ${stats.stats.map((x, i) => {
          const v = x.v + pend[i], need = x.need;
          return `<div class="st-row">
            <div class="st-ic" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FF9A45" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${ICON[x.key]}"></path></svg></div>
            <div class="st-name"><b>${esc(T['st_' + x.key])}</b><span>${esc(T['std_' + x.key])}</span></div>
            <div class="st-mid">
              <div class="st-line"><b class="st-v">${v}</b><span class="muted small">/ 300</span><span class="st-add">${pend[i] ? '+' + pend[i] : ''}</span>
                <span class="grow"></span><span class="muted tiny">${esc(T['stt_' + x.key])}</span></div>
              <div class="st-bar" role="meter" aria-valuemin="0" aria-valuemax="300" aria-valuenow="${v}" aria-label="${esc(T['st_' + x.key])}"><i style="width:${(v / 3).toFixed(1)}%"></i></div>
              <div class="st-line"><div class="st-xpbar"><i style="width:${need ? Math.min(100, (100 * x.xp) / need).toFixed(1) : 100}%"></i></div>
                <span class="st-xpt">${esc(t('stTrain', { x: fmt(x.xp), n: fmt(need) }))}</span></div>
            </div>
            <button class="st-plus" data-sp="${i}" ${left > 0 && v < 300 ? '' : 'disabled'} aria-label="${esc(t('stPlusL', { s: T['st_' + x.key] }))}">+</button>
          </div>`;
        }).join('')}
        <div class="st-parts"><b>${esc(T.stParts)}</b><span class="muted small">${esc(theirs ? (theirs.cars.find((c) => c.current) || {}).name || '' : '')}</span>
          <span class="st-chip${pt.launcher ? '' : ' off'}"><b>Launcher Booster</b>${esc(pt.launcher ? T.stLauncher : T.stNoPart)}</span>
          <span class="st-chip${pt.drifter ? '' : ' off'}"><b>Drifter Booster</b>${esc(pt.drifter ? t('stDrifter', { n: stats.drift || 0, r: ritmo }) : T.stNoPart)}</span></div>
        ${stats.car ? `<div class="st-parts st-car" title="${esc(T.carStD)}"><b>${esc(T.carStats)}</b>${stats.car.total.map((v, i) => `<span class="st-chip"><b>${esc(T.carSt[i])}</b>${fmt(v)}${v > stats.car.base[i] ? ` <span class="st-up">+${fmt(v - stats.car.base[i])}</span>` : ''}</span>`).join('')}</div>` : ''}
        ${stats.boost ? `<div class="st-parts st-boost" title="${esc(t('boostD', { d: stats.boost.lasts.toLocaleString('pt-BR', { maximumFractionDigits: 1 }), m: Math.round(stats.boost.refill / 60) }))}"><span class="st-chip"><b>⚡</b>${esc(t('boostLine', { d: stats.boost.lasts.toLocaleString('pt-BR', { maximumFractionDigits: 1 }), n: stats.boost.drifts }))}</span></div>` : ''}
        ${stats.perf ? (() => {
          // the estimates (user 2026-12-13 19:18: "mostrar esse status na janela do bot"): botctl perf_line (the live mph
          // was taken off on 2026-12-14: "nao precisa mostrar nessa janela")
          const p = stats.perf, mph = (v) => Math.round(v * 2.23694), kmh = (v) => Math.round(v * 3.6);
          const sec = (x) => x.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' s';
          const M60 = 26.82, t60 = p.top > M60 ? Math.max(0, (M60 - p.start) / p.acc) : null;
          const tTop = Math.max(0, (0.99 * p.top - p.start) / p.acc), dmg = (v) => Math.round(p.k * Math.max(p.floor, v));
          const chip = (b, v) => `<span class="st-chip"><b>${esc(b)}</b>${esc(v)}</span>`;
          return `<div class="st-parts st-perf" title="${esc(T.pfD)}"><b>${esc(T.pfTitle)}</b>
            ${chip(T.pfTop, mph(p.top) + ' mph · ' + kmh(p.top) + ' km/h')}${chip(T.pfNitro, mph(p.boostTop) + ' mph')}
            ${chip(T.pf060, t60 == null ? T.pfNo60 : sec(t60))}${chip(T.pfToTop, sec(tTop))}${p.start > 0 ? chip(T.pfStart, mph(p.start) + ' mph') : ''}
            ${chip(T.pfDmg, t('pfDmgL', { a: dmg(p.top), b: dmg(M60) }) + (p.crit > 0 ? ' · ' + t('pfCrit', { c: Math.round(p.crit * 100), x: p.critX }) : ''))}</div>`;
        })() : ''}
        ${stats.powers ? (() => {
          const powers = stats.powers.map(pwLoc);
          // one bonus tile: its icon (a combo's in its stats' colours), grey until learned; the black tooltip says
          // what it does and how to get it
          const tile = (w) => `<div class="pw${w.on ? ' on' : ''} pw-${esc(w.stat)}${w.stats.length > 1 ? ' pw-combo' : ''}" tabindex="0" role="img"
            style="${w.stats.length > 1 ? `--c1:${PW_COL[w.stats[0]]};--c2:${PW_COL[w.stats[w.stats.length - 1]]}` : ''}"
            aria-label="${esc(w.name + ' · ' + (w.on ? T.pwOn : T.pwOff) + ' · ' + w.what + ' · ' + t('pwHow', { n: w.need }))}"${Tip.attr({ name: w.name, desc: w.what, lines: [{ t: t('pwHow', { n: w.need }), c: 'pw-how' }, { t: w.on ? '✓ ' + T.pwOnL : T.pwOffL, c: w.on ? 'pw-yes' : 'pw-no' }] })}>
            <span class="pw-ic${w.key === 'ace' ? ' gold' : ''}"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${PW_ICON[w.key] || PW_ICON.drift}"></path></svg></span>
            <span class="pw-t"><b>${esc(w.name)}</b><span>${esc(w.need)}</span></span></div>`;
          const solo = powers.filter((w) => w.stats.length === 1), combos = powers.filter((w) => w.stats.length > 1);
          const head = (title, list) => `<div class="st-bonus-h"><b>${esc(title)}</b><span class="muted small">${esc(t('pwCount', { n: list.filter((w) => w.on).length, m: list.length }))}</span></div>`;
          return `<div class="st-bonus">${head(T.pwTitle, solo)}<span class="muted tiny">${esc(T.pwSub)}</span>
            <div class="st-bonus-grid">${solo.map(tile).join('')}</div>
            ${combos.length ? `${head(T.pwCombos, combos)}<span class="muted tiny">${esc(T.pwCombosSub)}</span><div class="st-bonus-grid">${combos.map(tile).join('')}</div>` : ''}</div>`;
        })() : ''}
        <div class="st-foot"><span class="muted small">${esc(T.stLevelPts)}</span><span class="grow"></span>
          <button class="btn st-red" id="stReset" ${stats.stats.some((x) => x.lvl > 0) ? '' : 'disabled'}>${esc(T.stReset)}</button>
          <button class="btn" id="stUndo" ${pend.some(Boolean) ? '' : 'disabled'}>${esc(T.stUndo)}</button>
          <button class="btn pri" id="stOk" ${pend.some(Boolean) ? '' : 'disabled'}>${esc(T.stOk)}</button></div>
      </div>`;
    };
    // "Mais" (user 2026-12-07: "na janela do bot, ter opcao mais com todas funcionalidades para tal bot"): everything
    // for this bot in one menu; what needs the game says so, the rest works with the game closed
    let moreOpen = false, moreSub = null, partyNow = null;
    const moreHtml = () => {
      if (!moreOpen || !sel) return '';
      const inGame = live(), mineP = (partyNow || []).find((b) => b.cid === sel.cid), inParty = !!mineP;
      const roo = theirs && theirs.side === 'roo';
      const it = (act, label, opts = {}) => `<button role="menuitem" class="mr-it${opts.red ? ' red' : ''}${opts.on ? ' on' : ''}" data-mr="${act}" ${opts.off ? `aria-disabled="true" title="${esc(opts.off)}"` : ''}>
        <span>${esc(label)}</span>${opts.note ? `<small>${esc(opts.note)}</small>` : ''}${opts.sub ? '<i>›</i>' : ''}</button>`;
      const sec = (title, body) => body ? `<div class="mr-sec">${esc(title)}</div>${body}` : '';
      const needGame = inGame ? (inParty ? '' : T.mrNeedParty) : T.mrNeedGame;
      const cars = theirs ? theirs.cars : [];
      const main = sec(T.mrParty, (inGame && !inParty ? it('join', T.mrJoin) : '') + (inGame && inParty ? it('leave', T.mrLeave, { red: true }) : '')
          + (kept ? it('keep', isKept(sel) ? T.mrKeepOff : T.mrKeepOn, { on: isKept(sel), off: !isKept(sel) && kept.length >= 3 ? T.keptFull : '' }) : ''))
        + sec(T.mrCity, it('follow', T.mrFollow, { on: mineP && mineP.mode === 'follow', off: needGame }) + it('stay', T.mrStay, { on: mineP && mineP.mode === 'stay', off: needGame }))
        + sec(T.mrWork, it('ta', T.mrTa, { note: T.mrInSim }) + it('race', T.mrRace, { note: inGame && inParty ? '' : T.mrInSim })
          + it('rush', T.mrRush, { note: inGame && inParty ? '' : T.mrInSim }) + it('huv', T.mrHuv, { off: roo ? T.mrOmd : '', note: inGame && inParty ? '' : T.mrInSim })
          + it('stop', T.mrStop, { note: T.mrStopD }))
        + sec(T.mrCars, it('swap', T.mrSwap, { sub: true, on: moreSub === 'cars', off: cars.length < 2 ? T.mrOneCar : '' })
          + it('givecar', t('mrGiveCar', { n: sel.name })) + it('takecar', t('mrTakeCar', { n: sel.name }), { off: cars.length < 2 ? T.mrOneCar : '' }))
        + sec(T.mrItems, it('inv', T.invOpen) + it('trade', T.mrTrade))
        + sec(T.mrMore2, it('reset', T.stReset, { off: stats && stats.stats.some((x) => x.lvl > 0) ? '' : T.mrNoReset }) + it('sim', T.bmSim));
      const sub = moreSub === 'cars' ? `<div class="mr-sub" role="menu" aria-label="${esc(T.mrSwap)}">${cars.map((c) => `<button role="menuitem" class="mr-it${c.current ? ' on' : ''}" data-car="${c.id}" ${c.current ? 'aria-disabled="true"' : ''}>
          <span>${esc(c.name)} V${c.grade}</span>${c.current ? `<small>${esc(T.garGiveInUse)}</small>` : ''}</button>`).join('')}</div>` : '';
      return `<div class="mr-wrap" id="mrWrap"><div class="mr-menu" role="menu" aria-label="${esc(T.mrMore)}">${main}</div>${sub}</div>`;
    };
    const resetHtml = () => {
      if (!resetOpen || !stats) return '';
      const cost = stats.cost || 50000, lvlSum = stats.stats.reduce((a, x) => a + x.lvl, 0);
      const pm = mine ? Number(mine.mito || 0) : 0, bm = theirs ? Number(theirs.mito || 0) : 0;
      const sp = payer === 'p' ? cost : payer === 'b' ? 0 : share, sb = cost - sp, okP = pm >= sp, okB = bm >= sb;
      const msgR = !okP && !okB ? T.stPayNone : !okP ? t('stPayNoP', { n: ch().name }) : !okB ? t('stPayNoB', { n: sel.name, m: fmt(bm) }) : t('stShare', { p: fmt(sp), b: sel.name, q: fmt(sb), n: ch().name });
      const opt = (k, label, bal) => `<button role="radio" aria-checked="${payer === k}" class="st-payer${payer === k ? ' on' : ''}" data-pay="${k}"><span class="dot"></span><b>${esc(label)}</b><span class="grow"></span><span class="muted small">${esc(t('stBal', { m: fmt(bal) }))}</span></button>`;
      return `<div class="st-over"><div class="st-dlg" role="dialog" aria-label="${esc(t('stResetT', { b: sel.name }))}">
        <div class="inl"><h3>${esc(t('stResetT', { b: sel.name }))}</h3><span class="grow"></span><button class="winx" id="stResetX" aria-label="${esc(T.close)}">✕</button></div>
        <span class="small">${esc(t('stResetD', { n: lvlSum }))}</span>
        <div class="st-cost"><span class="muted">${esc(T.stCost)}</span><span class="grow"></span><b>${esc(fmt(cost))} Mito</b></div>
        <span class="muted small">${esc(T.stWho)}</span>
        <div role="radiogroup" class="st-payers">${opt('p', t('stPayP', { n: ch().name }), pm)}${opt('b', t('stPayB', { n: sel.name }), bm)}${opt('both', T.stPayBoth, pm + bm)}</div>
        ${payer === 'both' ? `<label class="small">${esc(t('stSplit', { n: ch().name, p: fmt(share), b: sel.name, q: fmt(cost - share) }))}
          <input type="range" id="stShare" min="0" max="${cost}" step="1000" value="${share}"></label>` : ''}
        <span class="small" style="font-weight:600;color:${okP && okB ? '#3DDC84' : '#FF8A8A'}">${esc(msgR)}</span>
        <div class="inl"><span class="grow"></span><button class="btn" id="stResetNo">${esc(T.cancel)}</button>
          <button class="btn st-redfill" id="stResetGo" ${okP && okB ? '' : 'disabled'}>${esc(t('stResetGo', { c: fmt(cost) }))}</button></div>
      </div></div>`;
    };
    // "Criar bot" (user 2026-12-08): an OMD character (portraits 1-8), a name (the die: a free random one from the
    // server), one of the four starter cars; the server makes it (botctl new: game/botmake.py), at most 5 a runner
    const DIE = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="3"></rect><circle cx="9" cy="9" r="1.2" fill="currentColor"></circle><circle cx="15" cy="15" r="1.2" fill="currentColor"></circle><circle cx="15" cy="9" r="1.2" fill="currentColor"></circle><circle cx="9" cy="15" r="1.2" fill="currentColor"></circle></svg>';
    // the starter car's colours (botmake.colors: VehicleList "Default_Color IDs"), RGB from VehicleColor.nxt
    const NB_RGB = { 1: [180, 180, 180], 8: [233, 245, 245], 16: [88, 102, 108], 23: [31, 36, 39] };
    const nbCarOf = () => (nb ? nb.info.cars.find((c) => c.type === nb.car) || nb.info.cars[0] : null);
    const nbColors = () => ((nbCarOf() || {}).colors || []);
    // the selected car drawn in 3D (Garage.preview: the launcher's own model view) in the chosen colour
    const nbShow = async () => {
      const host = document.getElementById('nbCar3d');
      if (!nb || !host || !window.Garage) return;
      if (typeof CATALOG === 'undefined' || !CATALOG) { try { CATALOG = await window.odc.catalog(); } catch { return; } }
      const c = (CATALOG.cars || []).find((x) => x.type === nb.car);
      if (!c || !nb) return;
      const car = Object.assign({}, c, { color: nb.color });
      if (nb.pv && nb.pv.alive && nb.pvHost === host) { nb.pv.set(car); return; }
      if (nb.pv) nb.pv.dispose();
      nb.pvHost = host;
      nb.pv = window.Garage.preview(host, car, { yaw: -0.7 });
    };
    const nbClose = () => { if (nb && nb.pv) nb.pv.dispose(); nb = null; };
    const newHtml = () => {
      if (!nb) return '';
      const okName = /^[A-Za-z0-9_]{3,12}$/.test(nb.name || '');
      const ava = (n) => { const k = 'face:omd' + n, src = ICONS.get(k);
        return `<button class="nb-ava${nb.avatar === n ? ' on' : ''}" data-nbava="${n}" aria-pressed="${nb.avatar === n}" aria-label="${esc(t('nbAva', { n }))}">
          ${src ? `<img src="${src}" alt="">` : `<span>${n}</span>`}</button>`; };
      return `<div class="st-over"><div class="st-dlg nb-dlg" role="dialog" aria-label="${esc(T.nbTitle)}">
        <div class="inl"><h3>${esc(T.nbTitle)}</h3><span class="grow"></span><button class="winx" id="nbX" aria-label="${esc(T.close)}">✕</button></div>
        <span class="small">${esc(T.nbSub)}</span>
        <div class="nb-sec"><span class="muted small">${esc(T.nbChar)}</span><div class="nb-avas">${nb.info.avatars.map(ava).join('')}</div></div>
        <div class="nb-sec"><label class="small muted" for="nbName">${esc(T.nbName)}</label>
          <div class="inl"><input id="nbName" class="grow" maxlength="12" autocomplete="off" spellcheck="false" value="${esc(nb.name || '')}">
            <button class="btn nb-dice" id="nbDice" title="${esc(T.nbDice)}" aria-label="${esc(T.nbDice)}">${DIE}</button></div>
          <span class="tiny ${okName || !nb.name ? 'muted' : 'bad'}">${esc(T.nbNameHint)}</span></div>
        <div class="nb-sec"><span class="muted small">${esc(T.nbCar)}</span><div class="nb-cars" role="radiogroup" aria-label="${esc(T.nbCar)}">
          ${nb.info.cars.map((c) => `<button role="radio" aria-checked="${nb.car === c.type}" class="nb-car${nb.car === c.type ? ' on' : ''}" data-nbcar="${c.type}"><span class="dot"></span><b>${esc(c.name)}</b><span class="muted tiny">V1</span></button>`).join('')}</div>
          <div class="nb-show"><div class="nb-3d" id="nbCar3d"></div>
            <div class="nb-colors" role="radiogroup" aria-label="${esc(T.nbColor)}"><span class="muted small">${esc(T.nbColor)}</span>
              ${nbColors().map((c) => `<button role="radio" aria-checked="${nb.color === c.value}" class="nb-col${nb.color === c.value ? ' on' : ''}" data-nbcol="${c.value}" title="${esc(c.name)}" aria-label="${esc(c.name)}" style="--sw:rgb(${(NB_RGB[c.id] || [128, 128, 128]).join(',')})"><i></i><span>${esc(c.name)}</span></button>`).join('')}</div></div></div>
        <div class="inl"><span class="small bad grow">${esc(nb.msg || '')}</span><button class="btn" id="nbNo">${esc(T.cancel)}</button>
          <button class="btn pri" id="nbGo" ${okName && nb.avatar && nb.car && !nb.busy ? '' : 'disabled'}>${esc(T.nbGo)}</button></div>
      </div></div>`;
    };
    // "Remover" (user 2026-12-08): a friend bot leaves the friends; a bot this runner made is deleted (botctl remove)
    const rmHtml = () => {
      if (!rmOpen || !sel) return '';
      const m = !!sel.made;
      return `<div class="st-over"><div class="st-dlg" role="dialog" aria-label="${esc(t(m ? 'rmTitleMade' : 'rmTitle', { n: sel.name }))}">
        <div class="inl"><h3>${esc(t(m ? 'rmTitleMade' : 'rmTitle', { n: sel.name }))}</h3><span class="grow"></span><button class="winx" id="rmX" aria-label="${esc(T.close)}">✕</button></div>
        <span class="small">${esc(t(m ? 'rmTextMade' : 'rmText', { n: sel.name }))}</span>
        <div class="inl"><span class="grow"></span><button class="btn" id="rmNo">${esc(T.cancel)}</button>
          <button class="btn st-redfill" id="rmGo">${esc(m ? T.rmGoMade : T.rmGo)}</button></div>
      </div></div>`;
    };
    // the level's EXP bar under the Mito, as the client's bottom bar (user 2026-12-08): "Lv n", the share done in %
    const xpHtml = () => {
      const x = stats && stats.xp;
      if (!x) return '';
      const span = x.hi - x.lo, done = Math.max(0, x.exp - x.lo), pct = span > 0 ? Math.min(100, (100 * done) / span) : 100;
      const pctS = pct.toFixed(2).replace('.', ',') + '%';
      return `<div class="bm-xp" title="${esc(span > 0 ? t('xpLeft', { a: fmt(done), b: fmt(span), c: fmt(Math.max(0, span - done)) }) : T.xpMax)}">
        <span class="bm-xp-lv">Lv ${x.level}</span>
        <div class="bm-xp-bar" role="meter" aria-label="${esc(T.xpL)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct.toFixed(2)}"><i style="width:${pct.toFixed(2)}%"></i><b>${pctS}</b></div></div>
        <span class="muted tiny">${esc(span > 0 ? t('xpLeft', { a: fmt(done), b: fmt(span), c: fmt(Math.max(0, span - done)) }) : T.xpMax)}</span>`;
    };
    const live = () => !!(typeof ST !== 'undefined' && ST && ST.game);
    const ch = () => chars.find((c) => c.cid === cid) || chars[0];
    const loadList = async () => {
      try { const r = await window.odc.bots(tab === 'all' ? 'all' : 'friends', accId, cid, { bot: botCid || 0 }); list = r.bots || []; if (tab !== 'all') made = r.made || 0; } catch (e) { list = []; msg = errText(e); }
      if (sel) sel = list.find((b) => b.cid === sel.cid) || null;
      if (!sel && botCid) sel = list.find((b) => b.cid === botCid) || null;
      if (!sel && list.length) sel = list[0];
      await loadKept();
      await loadLic();
    };
    // each bot's mounted licenses (botctl licmain: botlic), for its slot in the list and its info (user 2026-12-14 07:05:
    // "deixa a licenca no slot do bot e na info do bot com nome e a icone da licenca")
    const loadLic = async () => {
      try { licOf = (await window.odc.bots('licMain', accId, cid, { bots: list.map((b) => b.cid) })).lic || {}; } catch { licOf = {}; }
    };
    const licPic = (x, cls) => { const k = x && x[2] ? 'item:' + String(x[2]).toLowerCase() : ''; return k && ICONS.get(k) ? `<img class="${cls}" src="${ICONS.get(k)}" alt="">` : ''; };
    const loadCars = async () => {
      mine = null; theirs = null; myInv = null; botInv = null;
      try { mine = await window.odc.charGet(accId, cid); } catch { /* toast */ }
      try { myInv = await window.odc.invGet(accId, cid); } catch { /* toast */ }
      if (sel) {
        try { theirs = await window.odc.charGet(sel.account, sel.cid); } catch (e) { msg = errText(e); }
        try { botInv = await window.odc.invGet(sel.account, sel.cid); } catch { /* toast */ }
      }
      await loadStats();
    };
    const faceKey = (c) => `face:${c.side || 'omd'}${[1, 5, 2, 6, 3, 7, 4, 8][Math.max(0, c.avatar || 0) % 8]}`;
    const row = (k, v, inp) => `<tr><th>${esc(k)}</th><td>${inp || `<span class="ed-val">${esc(v)}</span>`}</td></tr>`;
    const loose = (inv) => (inv ? inv.items.filter((x) => !x.car && !x.auction) : []);
    const itemRow = (x, act) => `<div class="bm-car"><span class="grow">${esc(x.name || x.id)}${x.count > 1 ? ` <span class="muted">×${x.count}</span>` : ''}</span>
      <button class="btn sm" data-i${act}="${x.inv}" data-name="${esc(x.name || x.id)}" data-count="${x.count}">${esc(act === 'give' ? T.bmGive : T.bmTake)}</button></div>`;
    const carRow = (c, act) => `<div class="bm-car"><span class="grow">${esc(c.name)} <span class="muted">V${c.grade}</span>${c.current ? ` <em class="muted small">${esc(T.bmCurrent)}</em>` : ''}</span>
      <button class="btn sm" data-${act}="${c.id}" data-name="${esc(c.name)}" ${c.current && act === 'give' ? 'disabled' : ''}>${esc(act === 'give' ? T.bmGive : T.bmTake)}</button></div>`;
    const draw = () => {
      modal(`<div class="dlg bm" role="dialog" aria-label="${esc(t('bmTitle', { n: ch().name }))}">
        <div class="inl"><h2>${esc(t('bmTitle', { n: ch().name }))}</h2>
          ${chars.length > 1 ? chars.map((c) => `<button class="chip${c.cid === cid ? ' on' : ''}" data-ch="${c.cid}">${esc(c.name)}</button>`).join('') : ''}
          <span class="grow"></span><button class="winx" id="bmX" aria-label="${esc(T.close)}">✕</button></div>
        <div class="inl"><button class="chip${tab === 'friends' ? ' on' : ''}" data-tab="friends">${esc(T.bmFriends)}</button>
          ${gm ? `<button class="chip${tab === 'all' ? ' on' : ''}" data-tab="all">${esc(T.bmAll)}</button>` : ''}
          <span class="muted small grow" style="text-align:right">${esc(msg)}</span>
          <button class="btn sm bm-new" id="bmNew" ${made >= 5 ? `disabled title="${esc(t('nbFull', { m: 5 }))}"` : ''}>${esc(t('nbOpenN', { n: made, m: 5 }))}</button></div>
        <div class="bm-body">
          <div class="bm-left"><div class="bm-list" role="listbox" aria-label="${esc(T.edBots)}">${list.length ? list.map((b) => `<button class="bm-row${sel && sel.cid === b.cid ? ' on' : ''}" role="option" data-bot="${b.cid}">
              <b>${esc(b.name)}${b.made ? ` <span class="bm-kept bm-made">${esc(T.nbTag)}</span>` : ''}${isKept(b) ? ` <span class="bm-kept">${esc(T.keptTag)}</span>` : ''}</b><span class="muted small">${esc(t('bmLevel', { n: b.level }))} · ${esc(b.teamName || T.bmNoCrew)}</span>
              <span class="small">${esc(b.carName)} V${b.grade} · ${esc(t('bmCars', { n: b.cars }))}</span>
              ${(licOf[b.cid] || [])[0] ? `<span class="bm-lic">${licPic(licOf[b.cid][0], 'bm-lic-ic')}<span>${esc(licOf[b.cid][0][1])}</span></span>` : ''}</button>`).join('')
              : `<div class="empty">${esc(tab === 'all' ? T.loading : T.bmNone)}</div>`}</div>
            ${''/* the runner's "Mais" for the bot chosen (user 2026-12-07: "abaixo vai ter um botao de mais, que vai ser o mesmo
               do corredor, com raking, drift shop, coupon e etc."): the list scrolls past 5 bots */}
            <button class="ed-big bm-runmore" id="bmRunMore" ${sel ? '' : 'disabled'}>${esc(T.edMore)}<small>${esc(sel ? sel.name : '')}</small></button></div>
          <div class="bm-side">${sel ? `
            <div class="bm-top">
              <div class="bm-who"><div class="ed-ava" aria-hidden="true">${theirs && ICONS.get(faceKey(theirs)) ? `<img src="${ICONS.get(faceKey(theirs))}" alt="">` : '<svg viewBox="0 0 64 64"><circle cx="32" cy="24" r="12"/><path d="M10 60c2-14 11-20 22-20s20 6 22 20z"/></svg>'}</div>
                <div class="bm-whot"><b>${esc(sel.name)}</b>
                  <span class="muted">${esc(t('bmLevel', { n: theirs ? theirs.level : sel.level }))} · ${esc(String((theirs && theirs.side) || 'omd').toUpperCase())} · ${esc((theirs && theirs.team) || T.bmNoCrew)}</span>
                  ${kept ? `<label class="bm-keep" title="${esc(T.keptD)}"><input type="checkbox" id="bmKeep" ${isKept(sel) ? 'checked' : ''}
                    ${!isKept(sel) && kept.length >= 3 ? 'disabled' : ''}><span>${esc(T.kept)}</span><span class="muted tiny">${esc(!isKept(sel) && kept.length >= 3 ? T.keptFull : t('keptN', { n: kept.length }))}</span></label>` : ''}
                  <span class="muted small">${gm && theirs ? `Mito <input type="number" id="bmMito" min="0" value="${theirs.mito}">` : esc(theirs ? fmt(theirs.mito) + ' Mito · ' + (theirs.cars.find((c) => c.current) || {}).name : '')}</span>
                  ${(licOf[sel.cid] || []).length ? `<span class="bm-lics" aria-label="${esc(T.licMounted)}">${licOf[sel.cid].map((x) => `<span class="bm-lic">${licPic(x, 'bm-lic-ic')}<span>${esc(x[1])}</span></span>`).join('')}</span>` : ''}
                  ${xpHtml()}</div>
                ${tab === 'friends' ? `<button class="btn sm bm-rm" id="bmRm">${esc(sel.made ? T.rmBtnMade : T.rmBtn)}</button>` : ''}
                ${''/* the "⋯ Mais" menu here was taken out (user 2026-12-07 16:47: "não necessita"); the runner's "Mais..." is
                   under the list, the party / follow / car change are in the game's bot menu (overlay) */}</div>
              <div class="bm-acts">
                <button class="btn" id="bmInv">${esc(T.invOpen)}</button>
                <button class="btn" id="bmGar" ${theirs && theirs.cars.length ? '' : 'disabled'}>${esc(T.garOpen)}</button>
                <button class="bm-trade" id="bmTrade"><svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M4 8h13l-3-3M20 16H7l3 3"></path></svg>${esc(T.bmTrade)}</button>
                <button class="bm-sim" id="bmSim" title="${esc(live() ? T.bmSimD : T.bmSimOffD)}"><svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 6l6-2l6 2l6-2v14l-6 2l-6-2l-6 2zM9 4v14M15 6v14"></path></svg>${esc(T.bmSim)}</button>
              </div>
            </div>
            ${statsHtml()}` : `<div class="empty">${esc(T.bmPick)}</div>`}</div>
        </div>${sel ? moreHtml() + resetHtml() + rmHtml() : ''}${newHtml()}</div>`);
      $('#bmX').onclick = () => { closeModal(); if (back) back(); };
      applyBusy();
      $$('[data-ch]').forEach((b) => b.onclick = async () => { cid = Number(b.dataset.ch); msg = ''; await loadList(); await loadCars(); draw(); });
      $$('[data-tab]').forEach((b) => b.onclick = async () => { tab = b.dataset.tab; msg = ''; sel = null; await loadList(); await loadCars(); draw(); });
      $$('[data-bot]').forEach((b) => b.onclick = async () => { sel = list.find((x) => x.cid === Number(b.dataset.bot)); msg = ''; await loadCars(); draw(); });
      if ($('#bmNew')) $('#bmNew').onclick = async () => {
        let info;
        try { info = await window.odc.bots('newInfo', accId, cid, { name: ch().name }); }
        catch (e) { toast(/server_off/.test(String(e && e.message)) ? T.nbOff : errText(e)); return; }
        made = info.made;
        if (made >= info.max) { toast(t('nbFull', { m: info.max })); draw(); return; }
        const first = info.cars[0] || {};
        nb = { info, name: info.name || '', avatar: info.avatars[0], car: first.type, color: ((first.colors || [])[0] || {}).value, msg: '' };
        draw();
        const keys = info.avatars.map((n) => 'face:omd' + n);
        if (keys.some((k) => !ICONS.get(k))) loadIcons(keys).then((n) => { if (n && nb && document.querySelector('.nb-dlg')) draw(); });
      };
      if (nb) {
        const close = () => { nbClose(); draw(); };
        $('#nbX').onclick = close; $('#nbNo').onclick = close;
        // picks change the marks in place (no redraw), so the 3D car stays and only takes the new model / colour
        const mark = (sel, attr, val) => $$(sel).forEach((x) => { const on = x.dataset[attr] === String(val); x.classList.toggle('on', on); x.setAttribute(x.getAttribute('role') === 'radio' ? 'aria-checked' : 'aria-pressed', String(on)); });
        $$('[data-nbava]').forEach((b) => b.onclick = () => { nb.avatar = Number(b.dataset.nbava); mark('[data-nbava]', 'nbava', nb.avatar); });
        $$('[data-nbcar]').forEach((b) => b.onclick = () => {
          nb.car = Number(b.dataset.nbcar); mark('[data-nbcar]', 'nbcar', nb.car);
          if (!nbColors().some((c) => c.value === nb.color)) nb.color = (nbColors()[0] || {}).value;
          mark('[data-nbcol]', 'nbcol', nb.color); nbShow();
        });
        $$('[data-nbcol]').forEach((b) => b.onclick = () => { nb.color = Number(b.dataset.nbcol); mark('[data-nbcol]', 'nbcol', nb.color); nbShow(); });
        nbShow();
        const inp = $('#nbName');
        inp.oninput = () => { nb.name = inp.value; nb.msg = '';
          const ok = /^[A-Za-z0-9_]{3,12}$/.test(nb.name); const go = $('#nbGo'); if (go) go.disabled = !(ok && nb.avatar && nb.car);
          const h = inp.closest('.nb-sec').querySelector('.tiny'); if (h) h.className = 'tiny ' + (ok || !nb.name ? 'muted' : 'bad'); };
        $('#nbDice').onclick = async () => {
          try { nb.name = (await window.odc.bots('randName', accId, cid, {})).name; nb.msg = ''; } catch (e) { nb.msg = errText(e); }
          const i2 = $('#nbName'); if (i2) { i2.value = nb.name; i2.oninput(); i2.focus(); }
        };
        $('#nbGo').onclick = async () => {
          nb.busy = true; draw();
          try {
            const r = await window.odc.bots('create', accId, cid, { name: ch().name, botName: nb.name, avatar: nb.avatar, car: nb.car, color: nb.color });
            toast(t('nbDone', { n: nb.name }), true);
            nbClose(); tab = 'friends'; botCid = r.cid; sel = null;
            await loadList(); await loadCars(); draw(); return;
          } catch (e) { nb.busy = false; nb.msg = errText(e); }
          draw();
        };
      }
      if (!sel) return;
      if ($('#bmRm')) $('#bmRm').onclick = () => { rmOpen = true; draw(); };
      if (rmOpen) {
        const close = () => { rmOpen = false; draw(); };
        $('#rmX').onclick = close; $('#rmNo').onclick = close;
        $('#rmGo').onclick = async () => {
          const who = sel, m = !!sel.made;
          try { await window.odc.bots('remove', accId, cid, { name: ch().name, bot: who.cid }); }
          catch (e) { toast(/server_off/.test(String(e && e.message)) ? T.rmOff : errText(e)); return; }
          toast(t(m ? 'rmDoneMade' : 'rmDone', { n: who.name }), true);
          rmOpen = false; sel = null; botCid = 0;
          await loadList(); await loadCars(); draw();
        };
      }
      const keepScroll = () => { const sd = document.querySelector('.dlg.bm .bm-side'); const y = sd ? sd.scrollTop : 0; draw(); const s2 = document.querySelector('.dlg.bm .bm-side'); if (s2) s2.scrollTop = y; };
      $$('[data-sp]').forEach((b) => b.onclick = () => { pend[+b.dataset.sp] += 1; keepScroll(); });
      $$('[data-sm]').forEach((b) => b.onclick = () => { pend[+b.dataset.sm] = Math.max(0, pend[+b.dataset.sm] - 1); keepScroll(); });
      if ($('#stUndo')) $('#stUndo').onclick = () => { pend = [0, 0, 0, 0]; keepScroll(); };
      if ($('#stOk')) $('#stOk').onclick = async () => {
        try { stats = await window.odc.bots('statsAdd', accId, cid, { bot: sel.cid, adds: pend }); pend = [0, 0, 0, 0]; toast(T.stSaved, true); }
        catch (e) { toast(errText(e)); }
        keepScroll();
      };
      if ($('#stReset')) $('#stReset').onclick = () => { resetOpen = true; keepScroll(); };
      ['#stResetX', '#stResetNo'].forEach((k) => { if ($(k)) $(k).onclick = () => { resetOpen = false; keepScroll(); }; });
      $$('[data-pay]').forEach((b) => b.onclick = () => { payer = b.dataset.pay; keepScroll(); });
      if ($('#stShare')) $('#stShare').onchange = (e) => { share = Number(e.target.value); keepScroll(); const r = $('#stShare'); if (r) r.focus(); };
      if ($('#stResetGo')) $('#stResetGo').onclick = async () => {
        try {
          stats = await window.odc.bots('statsReset', accId, cid, { bot: sel.cid, payer, share: payer === 'both' ? share : 0, name: ch().name });
          pend = [0, 0, 0, 0]; resetOpen = false; toast(T.stResetDone, true);
          try { mine = await window.odc.charGet(accId, cid); theirs = await window.odc.charGet(sel.account, sel.cid); } catch { /* shown next time */ }
        } catch (e) { toast(errText(e)); }
        keepScroll();
      };
      $('#bmTrade').onclick = () => openTrade();
      if ($('#bmRunMore')) $('#bmRunMore').onclick = () => {
        if (!sel) return;
        const bc = [{ cid: sel.cid, name: sel.name, level: sel.level, mito: theirs ? theirs.mito : 0 }];
        openMore(sel.account, bc, sel.cid, () => openBots(accId, chars, cid, back, gm, sel.cid), gm);
      };
      if ($('#bmMore')) $('#bmMore').onclick = async () => {
        moreOpen = !moreOpen; moreSub = null;
        if (moreOpen) { try { partyNow = live() ? (await window.odc.bots('party', accId, cid, { name: ch().name })).bots : []; } catch { partyNow = []; } }
        keepScroll();
      };
      if ($('#mrWrap')) {
        const wrap = $('#mrWrap');
        const closeMore = () => { moreOpen = false; moreSub = null; keepScroll(); };
        const order = async (what, arg) => {
          try { await window.odc.bots('order', accId, cid, { name: ch().name, bot: sel.cid, what, arg: arg == null ? '' : String(arg) }); toast(t('mrDone', { n: sel.name }), true); }
          catch (e) { toast(errText(e)); }
        };
        const sim = () => { closeMore(); if (window.openBotSim) window.openBotSim(ch().name, sel.cid, () => openBots(accId, chars, cid, back, gm, sel.cid)); };
        wrap.querySelectorAll('[data-mr]').forEach((b) => b.onclick = async () => {
          if (b.getAttribute('aria-disabled') === 'true') return;
          const a = b.dataset.mr, inParty = (partyNow || []).some((x) => x.cid === sel.cid) && live();
          if (a === 'swap') { moreSub = moreSub === 'cars' ? null : 'cars'; keepScroll(); return; }
          moreOpen = false; moreSub = null;
          if (a === 'join') await order('join');
          else if (a === 'leave') await order('leave');
          else if (a === 'keep') { const k = $('#bmKeep'); if (k) { k.checked = !k.checked; k.onchange({ target: k }); } return; }
          else if (a === 'follow' || a === 'stay') await order('mode', a);
          else if (a === 'ta') return sim();
          else if (a === 'race' || a === 'rush' || a === 'huv') { if (!inParty) return sim(); await order('farm', a); }
          else if (a === 'stop') await order('farm', 'stop');
          else if (a === 'givecar') return openGarage(accId, cid, { label: t('garGiveBack', { n: sel.name }), targets: async () => [{ cid: sel.cid, name: sel.name }],
            onGive: async (car) => { await window.botCarMove(accId, cid, ch().name, sel.cid, car.id, 'give'); await loadCars(); draw(); } });
          else if (a === 'takecar') { const g = $('#bmGar'); if (g) g.onclick(); return; }
          else if (a === 'inv') { const g = $('#bmInv'); if (g) g.onclick(); return; }
          else if (a === 'trade') return openTrade();
          else if (a === 'reset') resetOpen = true;
          else if (a === 'sim') return sim();
          await loadCars(); keepScroll();
        });
        wrap.querySelectorAll('[data-car]').forEach((b) => b.onclick = async () => {
          if (b.getAttribute('aria-disabled') === 'true') return;
          const car = Number(b.dataset.car), inParty = (partyNow || []).some((x) => x.cid === sel.cid) && live();
          moreOpen = false; moreSub = null;
          try {
            if (inParty) await window.odc.bots('order', accId, cid, { name: ch().name, bot: sel.cid, what: 'swap', arg: String(car) });
            else await window.odc.invDo(sel.account, sel.cid, { act: 'use_car', car });
            toast(t('mrSwapped', { n: sel.name }), true);
          } catch (e) { toast(errText(e)); }
          await loadCars(); keepScroll();
        });
      }
      if ($('#bmKeep')) $('#bmKeep').onchange = async (e) => {
        const on = e.target.checked;
        const names = on ? [...kept, sel.name] : kept.filter((n) => n.toLowerCase() !== sel.name.toLowerCase());
        try { kept = (await window.odc.bots('keep', accId, cid, { name: ch().name, names })).names; toast(on ? t('keptOn', { n: sel.name }) : t('keptOff', { n: sel.name }), true); }
        catch (e2) { toast(errText(e2)); }
        keepScroll();
      };
      if ($('#bmSim')) $('#bmSim').onclick = () => { if (window.openBotSim) window.openBotSim(ch().name, sel.cid, () => openBots(accId, chars, cid, back, gm, sel.cid)); };
      $('#bmInv').onclick = () => openInventory(sel.account, sel.cid, sel.name, () => openBots(accId, chars, cid, back, gm, sel.cid));
      if ($('#bmGar')) $('#bmGar').onclick = () => openGarage(sel.account, sel.cid, {        // its garage: a car back to the player
        label: t('garGiveBack', { n: ch().name }), targets: async () => [{ cid, name: ch().name }],
        onGive: async (car) => { await window.botCarMove(accId, cid, ch().name, sel.cid, car.id, 'take'); await loadCars(); draw(); } });
      if (theirs && !ICONS.get(faceKey(theirs))) loadIcons([faceKey(theirs)]).then((n) => { if (n && document.querySelector('.dlg.bm')) draw(); });
      {                                 // the licenses' pictures (once each: loadIcons marks the missing ones)
        // (the "Licencas" section of the stats was taken off: user 2026-12-14 07:09 "pode tirar essa secao de licenca")
        const keys = Object.values(licOf).flat().map((x) => x[2])
          .filter(Boolean).map((ic) => 'item:' + String(ic).toLowerCase()).filter((k) => !ICONS.has(k));
        if (keys.length) loadIcons([...new Set(keys)]).then((n) => { if (n && document.querySelector('.dlg.bm')) draw(); });
      }
      const mito = $('#bmMito');
      if (mito) {
        mito.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); mito.blur(); } };
        mito.onchange = async () => {
          const v = Number(mito.value);
          if (!(v >= 0) || v === theirs.mito) return;
          try { await window.odc.charMito(sel.account, sel.cid, v); toast(T.saved, true); } catch (e) { msg = errText(e); }
          await loadCars(); draw();
        };
      }
      // ---- Trocar (the design's trade window): 8 slots a side, an empty slot opens that side's inventory, Mito, ready
      const openTrade = () => {
        const tr = { mine: Array(8).fill(null), theirs: Array(8).fill(null), mitoP: 0, mitoB: 0, ready: false, pick: null, busy: false };
        // the items with the inventory's pictures and its black tooltip (user 2026-12-07: "podia ficar as imagens e os
        // icones e tela preta com informacoes do itens igual do inventario")
        const ikey = (x) => 'item:' + String(x.id || '').toLowerCase();
        const itemIcon = (x) => [ikey(x), 'car:' + String(x.id || '').toLowerCase(), ...(x.alt || [])];
        const itemTip = (x) => ({ name: x.name || x.id, desc: x.desc, icon: itemIcon(x).find((k) => ICONS.get(k)) || '',
          lines: [x.grade ? `${x.grade}${x.level ? ' · ' + t('tipLevel', { n: x.level }) : ''}${x.value ? ' · +' + x.value : ''}` : '',
            x.stack > 1 ? t('tipStack', { n: x.stack }) : '', x.sell ? t('tipSell', { m: Number(x.sell).toLocaleString() }) : '', x.id] });
        const carTip = (c) => ({ name: `${c.name} V${c.grade}`, icon: 'logo:' + c.model, lines: [T.trCar] });
        const pool = (key) => {
          const inv = key === 'mine' ? myInv : botInv;
          return [...loose(inv).map((x) => ({ id: 'i' + x.inv, kind: 'item', inv: x.inv, name: x.name || x.id, count: x.count, keys: itemIcon(x), tip: itemTip(x) })),
            ...((inv && inv.cars) || []).filter((c) => !c.current && !c.auction).map((c) => ({ id: 'c' + c.id, kind: 'car', car: c.id, name: c.name + ' V' + c.grade, count: 1,
              keys: ['logo:' + c.model], tip: carTip(c) }))];
        };
        const picOf = (it) => it.keys.map((k) => ICONS.get(k)).find(Boolean) || '';
        const cell = (it, attrs) => `<button class="tr-slot on" ${attrs}${Tip.attr(it.tip)}>${picOf(it) ? `<img src="${picOf(it)}" alt="">` : `<span class="nm">${esc(it.name)}</span>`}
          ${it.count > 1 ? `<span class="cnt">×${it.count}</span>` : ''}<span class="lbl">${esc(it.name)}</span>`;
        const slotHtml = (key, it, i) => it
          ? cell(it, `data-tx="${key}:${i}" aria-label="${esc(t('trOut', { n: it.name }))}"`) + '<span class="x">✕</span></button>'
          : `<button class="tr-slot" data-tp="${key}:${i}" aria-label="${esc(t('trEmpty', { n: i + 1 }))}"><span class="plus">+</span></button>`;
        loadIcons([...pool('mine'), ...pool('theirs')].flatMap((x) => x.keys)).then((n) => { if (n && document.querySelector('.dlg.trade')) drawT(); });
        const side = (key) => `<div class="tr-side">
            <div class="inl"><b>${esc(key === 'mine' ? ch().name : sel.name)}</b><span class="muted small">${esc(key === 'mine' ? T.trGive : T.trAsk)}</span><span class="grow"></span>
              <span class="tr-ready${tr.ready ? ' on' : ''}">${esc(tr.ready ? T.trReady : T.trWait)}</span></div>
            <div class="tr-grid">${tr[key].map((it, i) => slotHtml(key, it, i)).join('')}</div>
            <label class="tr-mito">Mito <input type="number" min="0" max="${key === 'mine' ? (mine ? mine.mito : 0) : (theirs ? theirs.mito : 0)}" value="${key === 'mine' ? tr.mitoP : tr.mitoB}" data-tm="${key}"></label>
            <span class="muted small">${esc(key === 'mine' ? T.trHintP : T.trHintB)} · ${esc(t('stBal', { m: fmt(key === 'mine' ? (mine && mine.mito) : (theirs && theirs.mito)) }))}</span></div>`;
        const pickHtml = () => {
          if (!tr.pick) return '';
          const used = tr[tr.pick.key].filter((x, i) => x && i !== tr.pick.slot).map((x) => x.id);
          const items = pool(tr.pick.key).filter((x) => !used.includes(x.id));
          // a stack (user 2026-12-07: "tem alguns item que é quantidade, ae dá para ajustar essa quantidade"): how many
          const q = tr.pick.item && pool(tr.pick.key).find((x) => x.id === tr.pick.item);
          const qty = q ? `<div class="tr-qty" role="group" aria-label="${esc(t('trQtyL', { n: q.name }))}">
              <span class="grow"><b>${esc(q.name)}</b><br><span class="muted small">${esc(t('trQtyHave', { m: q.count }))}</span></span>
              <button class="btn sm" id="trQm" aria-label="−1">−</button>
              <input type="number" id="trQ" min="1" max="${q.count}" value="${tr.pick.qty}" aria-label="${esc(T.trQty)}">
              <button class="btn sm" id="trQp" aria-label="+1">+</button>
              <button class="btn sm" id="trQmax">${esc(T.trQtyMax)}</button>
              ${tr.pick.edit ? `<button class="btn sm st-red" id="trQout">${esc(T.trQtyOut)}</button>` : ''}
              <button class="btn sm pri" id="trQok">${esc(tr.pick.edit ? T.trQtyOk2 : T.trQtyOk)}</button></div>` : '';
          return `<div class="st-over"><div class="tr-pick" role="dialog" aria-label="${esc(tr.pick.key === 'mine' ? T.trInvP : t('trInvB', { n: sel.name }))}">
            <div class="inl"><h3>${esc(tr.pick.key === 'mine' ? T.trInvP : t('trInvB', { n: sel.name }))}</h3><span class="grow"></span><button class="winx" id="trPickX" aria-label="${esc(T.close)}">✕</button></div>
            <span class="muted small">${esc(tr.pick.edit ? T.trQtyEdit : t('trPickD', { n: tr.pick.slot + 1 }))}</span>
            ${tr.pick.edit ? '' : `<div class="tr-grid tr-scroll">${items.map((x) => cell(x, `data-ti="${esc(x.id)}" aria-pressed="${x.id === tr.pick.item}"`) + '</button>').join('')}</div>
            ${items.length ? '' : `<span class="muted">${esc(T.trNothing)}</span>`}`}${qty}</div></div>`;
        };
        const drawT = () => {
          const any = tr.mine.some(Boolean) || tr.theirs.some(Boolean) || tr.mitoP > 0 || tr.mitoB > 0;
          modal(`<div class="dlg trade" role="dialog" aria-label="${esc(t('trTitle', { n: sel.name }))}">
            <div class="tr-head"><button class="winx" id="trBack" aria-label="${esc(T.smBack || 'Voltar')}">‹</button><h2>${esc(t('trTitle', { n: sel.name }))}</h2><span class="grow"></span>
              <span class="muted small">${esc(T.trTip)}</span></div>
            <div class="tr-body">${side('mine')}${side('theirs')}</div>
            <div class="tr-foot"><label class="inl"><input type="checkbox" id="trReady" ${tr.ready ? 'checked' : ''}>${esc(T.trLock)}</label><span class="grow"></span>
              <button class="btn" id="trNo">${esc(T.cancel)}</button><button class="btn pri" id="trGo" ${tr.ready && any && !tr.busy ? '' : 'disabled'}>${esc(T.bmTrade)}</button></div>
            ${pickHtml()}</div>`);
          const backT = () => draw();
          Tip.hide();
          $('#trBack').onclick = backT; $('#trNo').onclick = backT;
          $('#trReady').onchange = (e) => { tr.ready = e.target.checked; drawT(); };
          $$('[data-tp]').forEach((b) => b.onclick = () => { const [key, i] = b.dataset.tp.split(':'); tr.pick = { key, slot: Number(i) }; drawT(); });
          $$('[data-tx]').forEach((b) => b.onclick = () => {
            const [key, i] = b.dataset.tx.split(':'), it = tr[key][Number(i)];
            if (it && it.kind === 'item' && (it.max || it.count) > 1) { tr.pick = { key, slot: Number(i), item: it.id, qty: it.count, edit: true }; drawT(); return; }
            tr[key][Number(i)] = null; tr.ready = false; drawT();
          });
          $$('[data-tm]').forEach((inp) => inp.onchange = () => { const v = Math.max(0, Math.min(Number(inp.max) || 0, parseInt(inp.value, 10) || 0));
            if (inp.dataset.tm === 'mine') tr.mitoP = v; else tr.mitoB = v; tr.ready = false; drawT(); });
          if ($('#trPickX')) $('#trPickX').onclick = () => { tr.pick = null; drawT(); };
          $$('[data-ti]').forEach((b) => b.onclick = () => {
            const it = pool(tr.pick.key).find((x) => x.id === b.dataset.ti);
            if (it && it.kind === 'item' && it.count > 1) { tr.pick.item = it.id; tr.pick.qty = it.count; drawT(); const q = $('#trQ'); if (q) q.select(); return; }
            if (it) { tr[tr.pick.key][tr.pick.slot] = Object.assign({}, it, { max: it.count }); tr.ready = false; }
            tr.pick = null; drawT();
          });
          if ($('#trQ')) {
            const max = Number($('#trQ').max) || 1;
            const setQ = (v) => { tr.pick.qty = Math.max(1, Math.min(max, Number(v) || 1)); $('#trQ').value = tr.pick.qty; };
            $('#trQ').oninput = (e) => { tr.pick.qty = Math.max(1, Math.min(max, parseInt(e.target.value, 10) || 1)); };
            $('#trQ').onchange = (e) => setQ(parseInt(e.target.value, 10));
            $('#trQ').onkeydown = (e) => { if (e.key === 'Enter') $('#trQok').click(); };
            $('#trQm').onclick = () => setQ(tr.pick.qty - 1);
            $('#trQp').onclick = () => setQ(tr.pick.qty + 1);
            $('#trQmax').onclick = () => setQ(max);
            $('#trQok').onclick = () => {
              const it = pool(tr.pick.key).find((x) => x.id === tr.pick.item);
              if (it) { tr[tr.pick.key][tr.pick.slot] = Object.assign({}, it, { count: tr.pick.qty, max: it.count }); tr.ready = false; }
              tr.pick = null; drawT();
            };
            if ($('#trQout')) $('#trQout').onclick = () => { tr[tr.pick.key][tr.pick.slot] = null; tr.ready = false; tr.pick = null; drawT(); };
          }
          $('#trGo').onclick = async () => {
            tr.busy = true; drawT();
            const done = [], fail = [];
            const run = async (dir, it) => {
              try {
                if (it.kind === 'car') {
                  if (live()) await window.odc.bots('live', accId, cid, { what: dir === 'give' ? 'carto' : 'carfrom', name: ch().name, nums: [it.car, sel.cid] });
                  else await window.odc.bots('car', accId, cid, { bot: sel.cid, car: it.car, dir });
                } else if (live()) await window.odc.bots('live', accId, cid, { what: dir === 'give' ? 'itemto' : 'itemfrom', name: ch().name, nums: [it.inv, it.count, sel.cid] });
                else await window.odc.bots('item', accId, cid, { bot: sel.cid, inv: it.inv, count: it.count, dir });
                done.push(it.name);
              } catch (e) { fail.push(it.name + ': ' + errText(e)); }
            };
            for (const it of tr.mine.filter(Boolean)) await run('give', it);
            for (const it of tr.theirs.filter(Boolean)) await run('take', it);
            const net = tr.mitoP - tr.mitoB;
            if (net) { try { await window.odc.bots('mito', accId, cid, { bot: sel.cid, name: ch().name, n: net }); done.push(fmt(Math.abs(net)) + ' Mito'); } catch (e) { fail.push('Mito: ' + errText(e)); } }
            if (fail.length) toast(fail.join(' · ')); else toast(T.trDone, true);
            await loadList(); await loadCars(); draw();
          };
        };
        drawT();
      };
      const move = async (dir, car, name) => {
        if (!confirm(t(dir === 'give' ? 'bmGiveQ' : 'bmTakeQ', { c: name, b: sel.name }))) return;
        try {
          const r = live()
            ? await window.odc.bots('live', accId, cid, { what: dir === 'give' ? 'carto' : 'carfrom', name: ch().name, nums: [car, sel.cid] })
            : await window.odc.bots('car', accId, cid, { bot: sel.cid, car, dir });
          toast(t(dir === 'give' ? 'bmGave' : 'bmTook', { c: name || r.name, b: sel.name }), true);
        } catch (e) { msg = (T.err && T.err[((e && e.message) || '').replace(/^Error invoking remote method '\w+': (Error: )?/, '')]) || errText(e); }
        await loadList(); await loadCars(); draw();
      };
      $$('[data-give]').forEach((b) => b.onclick = () => move('give', Number(b.dataset.give), b.dataset.name));
      const moveItem = async (dir, inv, name, have) => {
        let count = 1;
        if (have > 1) {
          const a = prompt(t('bmHowMany', { n: name, m: have }), String(have));
          if (a === null) return;
          count = Math.max(1, Math.min(have, parseInt(a, 10) || 1));
        } else if (!confirm(t(dir === 'give' ? 'bmGiveItemQ' : 'bmTakeItemQ', { c: name, b: sel.name }))) return;
        try {
          if (live()) await window.odc.bots('live', accId, cid, { what: dir === 'give' ? 'itemto' : 'itemfrom', name: ch().name, nums: [inv, count, sel.cid] });
          else await window.odc.bots('item', accId, cid, { bot: sel.cid, inv, count, dir });
          toast(t(dir === 'give' ? 'bmGave' : 'bmTook', { c: (count > 1 ? count + '× ' : '') + name, b: sel.name }), true);
        } catch (e) { msg = (T.err && T.err[((e && e.message) || '').replace(/^Error invoking remote method '\w+': (Error: )?/, '')]) || errText(e); }
        await loadCars(); draw();
      };
      $$('[data-igive]').forEach((b) => b.onclick = () => moveItem('give', Number(b.dataset.igive), b.dataset.name, Number(b.dataset.count)));
      $$('[data-itake]').forEach((b) => b.onclick = () => moveItem('take', Number(b.dataset.itake), b.dataset.name, Number(b.dataset.count)));
      $$('[data-take]').forEach((b) => b.onclick = () => move('take', Number(b.dataset.take), b.dataset.name));
    };
    // a party bot busy in the game (changing car, farming, coming back: botctl status) is greyed here until it is free
    // (user 2026-12-06: "na janela, se o bot estiver fazendo algo, ele fica inativo")
    let busyText = '';
    const applyBusy = () => {
      const side = document.querySelector('.dlg.bm .bm-side');
      if (!side) return;
      let bar = side.querySelector('.bm-busy');
      if (busyText && !bar) { bar = document.createElement('div'); bar.className = 'bm-busy'; bar.setAttribute('role', 'status'); side.prepend(bar); }
      if (bar) { if (busyText) bar.textContent = t('bmBusy', { s: window.botStatusText ? window.botStatusText(busyText, L) : busyText }); else bar.remove(); }
      side.querySelectorAll('#bmInv, #bmGar, #bmTrade, [data-give], [data-take], [data-igive], [data-itake]').forEach((b) => {
        if (busyText) { b.dataset.was = b.disabled ? '1' : ''; b.disabled = true; } else if (b.dataset.was !== undefined) { b.disabled = b.dataset.was === '1'; delete b.dataset.was; }
      });
    };
    const pollId = (window.bmPollId = (window.bmPollId || 0) + 1);
    const pollBusy = async () => {
      if (!document.querySelector('.dlg.bm') || window.bmPollId !== pollId) return;   // closed / drawn again: stop
      let s = '';
      if (sel && ST && ST.game) { try { s = (await window.odc.bots('status', accId, cid, { bot: sel.cid })).status || ''; } catch { s = ''; } }
      if (s !== busyText) { busyText = s; applyBusy(); }
      setTimeout(pollBusy, 3000);
    };
    await loadList(); await loadCars(); draw();
    pollBusy();
  };

  // the bots window of the player's character NAME (the overlay over the game), on the bot BOT -> found
  window.openBotByName = async function openBotByName(name, bot, back) {
    try {
      const accs = await window.odc.accList();
      for (const a of accs) {
        const acc = await window.odc.accGet(a.id);
        const c = (acc.chars || []).find((x) => x.name.toLowerCase() === String(name).toLowerCase());
        if (c) { await window.openBots(a.id, acc.chars, c.cid, back || null, acc.gm, bot); return true; }
      }
    } catch (e) { toast(errText(e)); }
    return false;
  };
  // the bot's inventory alone (the overlay's "Inventário": index.html#bot?..&view=inv) -> found
  window.openBotInvByName = async function openBotInvByName(name, bot, back) {
    try {
      const accs = await window.odc.accList();
      for (const a of accs) {
        const acc = await window.odc.accGet(a.id);
        const c = (acc.chars || []).find((x) => x.name.toLowerCase() === String(name).toLowerCase());
        if (!c) continue;
        const rows = (await window.odc.bots('friends', a.id, c.cid, { bot })).bots || [];
        const b = rows.find((x) => x.cid === bot);
        if (!b) return false;
        await openInventory(b.account, b.cid, b.name, back);
        return true;
      }
    } catch (e) { toast(errText(e)); }
    return false;
  };
  if (window.odc && window.odc.on) window.odc.on('openBot', ({ name, bot }) => window.openBotByName(name, bot));

  window.botsSettings = async function botsSettings() {
    let got;
    try { got = await window.odc.botsGet(); } catch (e) { toast(errText(e)); return; }
    const v = got.values;
    const row = ([k, kind, unit, min, max]) => kind === 'on'
      ? `<div class="set"><div class="l"><label for="bk_${k}"><b>${esc(T['b_' + k] || k)}</b></label><span class="code">[bots] ${k}</span></div>
          <input type="checkbox" id="bk_${k}" data-k="${k}" ${v[k] ? 'checked' : ''}></div>`
      : `<div class="set"><div class="l"><label for="bk_${k}"><b>${esc(T['b_' + k] || k)}</b></label><span class="code">[bots] ${k}</span></div>
          <span class="inl" style="gap:6px;flex-grow:0"><input type="number" id="bk_${k}" data-k="${k}" min="${min}" max="${max}" value="${esc(v[k])}" style="width:96px">
          <span class="muted small" style="width:28px">${esc(unitText(unit))}</span></span></div>`;
    modal(`<div class="dlg bots" role="dialog" aria-label="${esc(T.botsTitle)}"><h2>${esc(T.botsTitle)}</h2>
      <div class="muted small">${esc(T.botsSub)}</div>
      <div class="bscroll">${GROUPS.map(([g, keys]) => `<h3>${esc(T[g])}</h3>${keys.map(row).join('')}`).join('')}</div>
      <div class="small bad" id="bkErr" role="alert"></div>
      <div class="foot"><button class="btn" id="bkDef">${esc(T.botsDefaults)}</button><span class="grow"></span>
        <button class="btn" id="bkNo">${esc(T.cancel)}</button><button class="btn pri" id="bkGo">${esc(T.botsSave)}</button></div></div>`);
    $('#bkNo').onclick = closeModal;
    $('#bkDef').onclick = () => {
      for (const [k, d] of Object.entries(got.defaults)) {
        const el = $('#bk_' + k); if (!el) continue;
        if (el.type === 'checkbox') el.checked = !!d; else el.value = d;
      }
    };
    $('#bkGo').onclick = async () => {
      const out = {};
      const err = $('#bkErr'); err.textContent = '';
      for (const el of $$('[data-k]')) {
        const k = el.dataset.k;
        if (el.type === 'checkbox') { out[k] = el.checked ? 1 : 0; continue; }
        let n = parseInt(el.value, 10);
        if (!Number.isFinite(n)) n = got.values[k];
        n = Math.max(+el.min, Math.min(+el.max, n));
        el.value = n; out[k] = n;
      }
      for (const [a, b] of PAIRS) {
        if (out[a] > out[b]) { err.textContent = t('botsPair', { a: T['b_' + a], b: T['b_' + b] }); $('#bk_' + a).focus(); return; }
      }
      const go = $('#bkGo'); go.disabled = true;
      try {
        const r = await window.odc.botsSave(out);
        closeModal();
        toast(r.restarted ? T.botsSaved : r.later ? T.botsLater : T.botsSavedOff, true);
      } catch (e) { err.textContent = errText(e); go.disabled = false; }
    };
  };
})();

// a car between a player and a bot (the garage's give, the bot window): in the game through the server, else the helper
window.botCarMove = async function botCarMove(accId, cid, name, bot, car, dir) {
  const inGame = !!(typeof ST !== 'undefined' && ST && ST.game);
  try {
    return inGame
      ? await window.odc.bots('live', accId, cid, { what: dir === 'give' ? 'carto' : 'carfrom', name, nums: [car, bot] })
      : await window.odc.bots('car', accId, cid, { bot, car, dir });
  } catch (e) {
    const m = ((e && e.message) || '').replace(/^Error invoking remote method '\w+': (Error: )?/, '');
    throw new Error((T.err && T.err[m]) || errText(e));
  }
};
// the player's garage (account editor): give the chosen car to one of his bot friends
window.botGive = function botGive(accId, cid, name) {
  return {
    label: T.garGiveBot,
    targets: async () => ((await window.odc.bots('friends', accId, cid, { bot: 0 })).bots || [])
      .map((b) => ({ cid: b.cid, name: b.name, note: b.level ? 'Lv ' + b.level : '' })),
    onGive: (car, to) => window.botCarMove(accId, cid, name, to.cid, car.id, 'give'),
  };
};

// the bot window's live mph (botSpeedLoop, botctl speednow) was taken off (user 2026-12-14 06:57: "nao precisa mostrar
// nessa janela quanto velocidade que ele ta no momento"); the overlay keeps its mph while a bot is on an event
