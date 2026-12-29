'use strict';
/* The bots' status lines come from the server in Portuguese (botfarm.status, botlobby.status, botcity's errands,
   botoff.where_text: "Corrida · sala 3 (Pro 4X) · começa em 0:42"). Shown here in the launcher's language
   (user 2026-12-29 10:49: "Tudo onde não foi traduzido no launcher"): each " · " part is matched on its own.
   Names inside (rooms' sections, cities, delivery jobs, HUV spots) come from the game tables and stay as they are. */
(function () {
  // [regex on one part, en, ru]: a string, or a function of the match
  const R = [
    [/^Ajudando na corrida de equipe$/, 'Helping in a team race', 'Помогает в командной гонке'],
    [/^Terminando, depois volta$/, 'Finishing, then coming back', 'Заканчивает, потом вернётся'],
    [/^Entrega junto com você$/, 'Delivering with you', 'Доставляет вместе с вами'],
    [/^Indo fazer (.+)$/, (m) => `Going to do ${m[1]}`, (m) => `Едет на ${m[1]}`],
    [/^volta (\d+)$/, (m) => `lap ${m[1]}`, (m) => `круг ${m[1]}`],
    [/^(ouro|prata|bronze|sem medalha) (.+)$/, (m) => `${{ ouro: 'gold', prata: 'silver', bronze: 'bronze', 'sem medalha': 'no medal' }[m[1]]} ${m[2]}`,
      (m) => `${{ ouro: 'золото', prata: 'серебро', bronze: 'бронза', 'sem medalha': 'без медали' }[m[1]]} ${m[2]}`],
    [/^Corrida de equipe$/, 'Team race', 'Командная гонка'],
    [/^Corrida$/, 'Race', 'Гонка'],
    [/^indo para a Battle Zone$/, 'going to the Battle Zone', 'едет в Battle Zone'],
    [/^sala (\S+) \((.*)\)$/, (m) => `room ${m[1]} (${m[2]})`, (m) => `комната ${m[1]} (${m[2]})`],
    [/^esperando a party \((.+)\)$/, (m) => `waiting for the party (${m[1]})`, (m) => `ждёт группу (${m[1]})`],
    [/^começa em (.+)$/, (m) => `starts in ${m[1]}`, (m) => `начало через ${m[1]}`],
    [/^correndo$/, 'racing', 'в гонке'],
    [/^correndo (.+)$/, (m) => `racing ${m[1]}`, (m) => `в гонке ${m[1]}`],
    [/^abrindo sala$/, 'opening a room', 'открывает комнату'],
    [/^na sala$/, 'in the room', 'в комнате'],
    [/^(\S+)º de (\S+)$/, (m) => `${m[1]} of ${m[2]}`, (m) => `${m[1]}-й из ${m[2]}`],
    [/^(\d+) corridas$/, (m) => `${m[1]} race(s)`, (m) => `гонок: ${m[1]}`],
    [/^indo para o ponto do rush$/, 'going to the Rush point', 'едет к точке Rush'],
    [/^caçando o HUV (.+)$/, (m) => `hunting the HUV ${m[1]}`, (m) => `охотится на HUV ${m[1]}`],
    [/^ganhou!$/, 'won!', 'победил!'],
    [/^não ganhou$/, "didn't win", 'не победил'],
    [/^esperando na zona \((.+)\)$/, (m) => `waiting in the zone (${m[1]})`, (m) => `ждёт в зоне (${m[1]})`],
    [/^próxima às (.+)$/, (m) => `next at ${m[1]}`, (m) => `следующий в ${m[1]}`],
    [/^sem horário de rush$/, 'no Rush time set', 'нет времени Rush'],
    [/^Indo para o ponto marcado$/, 'Going to the marked spot', 'Едет к отмеченной точке'],
    [/^Parado no ponto marcado$/, 'Stopped at the marked spot', 'Стоит на отмеченной точке'],
    [/^ajudando no seu chase \((\d+) batidas\)$/, (m) => `helping in your chase (${m[1]} hits)`, (m) => `помогает в вашей погоне (ударов: ${m[1]})`],
    [/^procurando HUV$/, 'looking for a HUV', 'ищет HUV'],
    [/^chamado! indo até (.+)$/, (m) => `called! going to ${m[1]}`, (m) => `вызов! едет к ${m[1]}`],
    [/^(\d+)\/(\d+) pegos$/, (m) => `${m[1]}/${m[2]} caught`, (m) => `поймано ${m[1]}/${m[2]}`],
    [/^falta (.+)$/, (m) => `${m[1]} left`, (m) => `осталось ${m[1]}`],
    [/^(\d+) HUVs pegos$/, (m) => `${m[1]} HUVs caught`, (m) => `поймано HUV: ${m[1]}`],
    // the lobby (botlobby.status)
    [/^Entrando no lobby$/, 'Going into the lobby', 'Заходит в лобби'],
    [/^Indo para o lobby \(station\)$/, 'Going to the lobby (station)', 'Едет в лобби (станция)'],
    [/^Indo para o lobby$/, 'Going to the lobby', 'Едет в лобби'],
    [/^Saindo da Battle Zone$/, 'Leaving the Battle Zone', 'Покидает Battle Zone'],
    [/^Indo para a saida do lobby$/, 'Going to the lobby exit', 'Едет к выходу из лобби'],
    [/^Voltando para voce$/, 'Coming back to you', 'Возвращается к вам'],
    [/^Parado no lugar que voce mandou$/, 'Stopped where you sent it', 'Стоит там, куда вы отправили'],
    [/^Indo para o lugar que voce mandou$/, 'Going where you sent it', 'Едет туда, куда вы отправили'],
    [/^Indo para a garagem trocar de carro$/, 'Going to the garage to change car', 'Едет в гараж сменить машину'],
    [/^No lobby$/, 'In the lobby', 'В лобби'],
    [/^(No|Na) (Leilão|Concessionária|Battle Zone|Garagem|Loja de peças|Crew Center)$/, (m) => `At the ${SHOP.en[m[2]]}`, (m) => `${SHOP.ruIn[m[2]]}`],
    [/^Indo para (o|a) (Leilão|Concessionária|Battle Zone|Garagem|Loja de peças|Crew Center|loja)$/, (m) => `Going to the ${SHOP.en[m[2]]}`,
      (m) => `Едет ${SHOP.ruTo[m[2]]}`],
    [/^Na loja$/, 'In the shop', 'В магазине'],
    // the city (botcity: errands, HUV help, staying)
    [/^Atacando HUV$/, 'Attacking a HUV', 'Атакует HUV'],
    [/^Parado$/, 'Stopped', 'Стоит'],
    [/^Indo para a station$/, 'Going to the station', 'Едет на станцию'],
    [/^Entrando na station$/, 'Going into the station', 'Заезжает на станцию'],
    [/^Indo para a garagem$/, 'Going to the garage', 'Едет в гараж'],
    [/^Selecionando o carro$/, 'Choosing the car', 'Выбирает машину'],
    [/^Trocando de carro$/, 'Changing car', 'Меняет машину'],
    [/^Voltando para a cidade$/, 'Coming back to the city', 'Возвращается в город'],
    [/^Indo até você$/, 'Coming to you', 'Едет к вам'],
    // kept bots (botoff.where_text)
    [/^Rodando em (.+)$/, (m) => `Driving around ${m[1]}`, (m) => `Катается по ${m[1]}`],
    [/^Fazendo entregas em (.+)$/, (m) => `Doing deliveries in ${m[1]}`, (m) => `Делает доставки в ${m[1]}`],
    [/^Na base de Neo City$/, 'At the Neo City base', 'На базе Neo City'],
    [/^Numa missão em Neo City$/, 'On a mission in Neo City', 'На миссии в Neo City'],
    [/^Fora da cidade$/, 'Out of the city', 'Вне города'],
  ];
  const SHOP = {
    en: { 'Leilão': 'Auction', 'Concessionária': 'Dealership', 'Battle Zone': 'Battle Zone', 'Garagem': 'Garage', 'Loja de peças': 'Parts Shop',
      'Crew Center': 'Crew Center', loja: 'shop' },
    ruIn: { 'Leilão': 'На аукционе', 'Concessionária': 'В автосалоне', 'Battle Zone': 'В Battle Zone', 'Garagem': 'В гараже',
      'Loja de peças': 'В магазине деталей', 'Crew Center': 'В Crew Center' },
    ruTo: { 'Leilão': 'на аукцион', 'Concessionária': 'в автосалон', 'Battle Zone': 'в Battle Zone', 'Garagem': 'в гараж',
      'Loja de peças': 'в магазин деталей', 'Crew Center': 'в Crew Center', loja: 'в магазин' },
  };
  function part(p, lang) {
    for (const [re, en, ru] of R) {
      const m = re.exec(p);
      if (!m) continue;
      const v = lang === 'ru' ? ru : en;
      return typeof v === 'function' ? v(m) : v;
    }
    return p;
  }
  // a status line in lang ('pt' / unknown: as the server wrote it)
  window.botStatusText = function (s, lang) {
    if (!s || !lang || lang === 'pt') return s || '';
    return String(s).split(' · ').map((p) => part(p, lang)).join(' · ');
  };
})();
