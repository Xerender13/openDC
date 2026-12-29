"""Bots step 4: a bot challenges the player to a race (Rice Battle.cs OpenChallenge / BotChatter "race"), local only.

In the general chat a bot calls "Quem encara uma corrida comigo? (responda bora)" (botchat.channel_tick). The player's
answer (bora / sim ... in All, within [bots] answer s) opens a battle zone room with no player in it yet:

- the section: the first that takes the player's level and car grade (section_rule as car_allowed checks it):
  Newbie (PvP channel 11, room type 0x80), else Pro (12) with the highest EXP tier the player may enter (room type
  0x80 | tier bit, rooms.PRO_TIERS), else Free (5);
- the track: one with AI support (rooms.ai_tracks: PVPTrackInfo "AI" = 1; all Moon Palace in our tables), map flag
  0x48 (*our reading*: 0x40 the Moon Palace tab as in the Mission Battle's 0x2048, 0x08 light traffic);
- the racers: the bot that called and up to two more bots near its level, each an rooms.AiMember under the bot's
  name and level (the room window shows them so; in the race the client names an AI from its AICarParam row, the
  driving profile picked near the bot's level) with the bot's car when the client has it as a player car;
- the room's name "Desafio de <bot>", capacity = the bots + 1, no password.

The player opens that section of the battle zone and joins it from the list; the first player in a room without one
becomes its master (rooms.join), so the player's client drives the AIs and presses Start. A finish pays the race's
usual result plus the challenge bonus once ([bots] race_exp / race_mito, 100 / 1000; added in rooms.result, so the
result screen shows it). The bot then says in the general chat who won. Nobody in the room after [bots] race_minutes
(5): the room closes and the bot says so.
"""
import asyncio
import random
import struct

from .. import context
from . import bots

rnd = random.Random()
ROOM_TYPE = 0x80                 # individual race (0x1cc type 0x80 / 0x20080 as recorded 2026-10-16)
MAP_FLAG = 0x48
NEWBIE, FREE = 11, 5


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def fits(rule, level, grade):
    if not rule:
        return False
    _, low, high, _, min_level, max_level = rule
    return low <= grade <= high and min_level <= level <= max_level


def pick_section(session):
    """(PvP channel, room type, section name) for the player, or None."""
    from . import rooms
    p = session.state['player']
    level = p.char.level
    grade = p.car.shown_grade() if p.car else 1
    if fits(rooms.section_rule(NEWBIE, ROOM_TYPE, session), level, grade):
        return NEWBIE, ROOM_TYPE, rooms.section_rule(NEWBIE, ROOM_TYPE, session)[0]
    for bit in sorted(rooms.PRO_TIERS, reverse=True):
        rule = rooms.section_rule(rooms.PRO_CHANNEL, ROOM_TYPE | bit, session)
        if fits(rule, level, grade):
            return rooms.PRO_CHANNEL, ROOM_TYPE | bit, rule[0]
    rule = rooms.section_rule(FREE, ROOM_TYPE, session)
    if rule and rule[1] <= grade <= rule[2]:
        return FREE, ROOM_TYPE, rule[0]
    return None


def challenge_of(session):
    """The open challenge room of this player, or None."""
    from . import rooms
    cid = session.state['player'].char.cid
    return next((r for r in rooms.rooms.values() if getattr(r, 'challenger', None) == cid), None)


def bot_ai(room, name, level, car):
    """An AiMember with the bot's name, level and (if the client has it) car."""
    from . import rooms
    picked = rooms.pick_ai(level, {m.ai_idx for m in room.ais})
    if not picked:
        return None
    (idx, _, _), car_type = picked
    v = context.data.vehicles.get(int(car or 0), {})
    if v.get('Desc') == 'PlayerCar' and v.get('Support', '1') == '1':
        car_type = int(car)
    room.ai_keys += 1
    ai = rooms.AiMember(room.ai_keys, (idx, name, max(1, int(level))), car_type, 0)
    return ai


async def open_challenge(session, bot, others=()):
    """bot / others: (cid, name, level). -> (room, section name) or (None, why) as a chat line."""
    from . import rooms
    from .botchat import profile
    if challenge_of(session):
        return None, 'Voce ja tem um desafio aberto na Battle Zone. Vai la!'
    if rooms.room_of(session):
        return None, 'Voce ta numa sala agora. Sai dela e me chama de novo!'
    if not context.battle_ai:
        return None, 'Hoje nao da: a Battle Zone ta sem corredores IA.'
    sec = pick_section(session)
    tracks = sorted(rooms.ai_tracks())
    if not sec or not tracks:
        return None, 'Ih, nao achei pista boa agora. Fica pra proxima!'
    channel, room_type, sec_name = sec
    racers = [bot] + list(others)[:2]
    room = rooms.Room(channel, room_type, rnd.choice(tracks), MAP_FLAG, len(racers) + 1, f'Desafio de {bot[1]}'[:29], '')
    from .botcity import bot_cars
    try:
        cars = await bot_cars()                     # the bot's own car (bots.shop_cars: a dealership car)
    except Exception:
        cars = {}
    for i, (cid, name, level) in enumerate(racers):
        ai = bot_ai(room, name, level, (cars.get(cid) or (0, 0, 0))[2] or profile(name).get('car'))
        if ai:
            room.members.append(ai)
            room.seats[i + 1] = ai.serial
    if not room.ais:
        return None, 'Ih, deu ruim aqui. Fica pra proxima!'
    p = session.state['player']
    room.challenger = p.char.cid
    room.challenge_bot = bot[1]
    room.challenge_bonus = (int(setting('race_exp', 100)), int(setting('race_mito', 1000)))
    room.on_result = lambda r, tp, f: told_result(session, r)
    rooms.rooms[room.id] = room
    session.log.note(f'bot challenge: room {room.id} {room.name!r} in {sec_name} (PvP channel {channel}, type '
                     f'{room_type:#x}), map {room.map_id}, AIs ' + ', '.join(a.name for a in room.ais))
    rooms.lists_changed(channel)
    asyncio.ensure_future(expire(session, room))
    return room, sec_name


async def expire(session, room):
    from . import rooms
    from .botchat import say
    await asyncio.sleep(60 * max(1, int(setting('race_minutes', 5))))
    if rooms.rooms.get(room.id) is room and not room.humans:
        del rooms.rooms[room.id]
        rooms.lists_changed(room.channel)
        session.log.note(f'bot challenge: room {room.id} closed (nobody came)')
        say(session, 'channel', room.challenge_bot, f'Cansei de esperar, {session.state["player"].char.name}. Fechei a sala.')


def bonus(room, m, end_type, exp, money):
    """rooms.result: the challenge bonus for the challenger's first finish -> (exp, money)."""
    from . import rooms
    b = getattr(room, 'challenge_bonus', None)
    if not b or end_type != rooms.FINISHED or m.player.char.cid != getattr(room, 'challenger', None):
        return exp, money
    room.challenge_bonus = None
    m.session.log.note(f'bot challenge bonus: +{b[0]} exp, +{b[1]} Mito')
    return exp + b[0], money + b[1]


LINES = {
    'win': ["GG, {p}! Voce e rapido mesmo.", "Perdi pra voce, {p}. Revanche depois!", "Boa corrida, {p}! Mereceu."],
    'lose': ["Ganhei! Treina mais e me chama, {p}.", "Essa foi minha, {p}. GG!", "Quase, {p}! Mas hoje nao."],
    'retired': ["Ue, {p}, desistiu? Fica pra proxima.", "Abandonou a corrida, {p}? kkk"],
}


def told_result(session, room):
    """rooms.result's hook: the bot says who won in the general chat."""
    from . import rooms
    from .botchat import say_later
    m = room.member(session)
    if not m or not m.end:
        return
    end_type, _, _, rank = m.end
    kind = 'retired' if end_type != rooms.FINISHED else 'win' if rank == 1 else 'lose'
    say_later(session, 3.0, 'channel', room.challenge_bot,
              rnd.choice(LINES[kind]).replace('{p}', session.state['player'].char.name))
