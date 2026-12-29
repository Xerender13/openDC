"""Bots step 7: the bots' rooms in the Battle Zone (Rice Battle.cs: OpenChallenge, BotsJoinRooms, MySide / SeatFor /
TeamSides, the races of bots alone), local only. User 2026-12-06: "os bots cria salas e chama outros para entrar (e os
bots vai no battle zone e entra na sala ate quando comecar, comecou eles some entre 2 a 5 minutos dps volta). Tem a
corrida de team ou corrida de crew ... se eu entrar, meu time vai ser so minha crew, e do time inimigo apenas so um
crew. ... o bot da party entra comigo mas nao entra na sala que ele nao tem requisitos (nivel, V, vagas)".

Bot rooms ([bots] zone = 1; Battle Zone AIs on: [battlezone] ai = 1):
- Every zone_every_min..max s (45-120) while fewer than room_limit() rooms wait (zone_rooms_min..zone_rooms, 3-6,
  drawn again every 5-15 min), a bot opens a room in a section it
  fits (its level and its car's grade: Newbie, a Pro tier, Free; section_rule as rooms.car_allowed) on a track with AI
  support: an individual race (type 0x80 | tier), a team race (zone_team %, type | 1: teams are the seats' parity, as
  rooms.change_team) or a crew race (zone_crew %: team race, the even seats one bot crew, the odd seats another).
  It says so in the general chat. Its bots are rooms.AiMembers under their names (botrace.bot_ai).
- Other bots that fit the section join one at a time every zone_join_min..max s (10-30), one seat kept free while no
  player is in it; in a crew room only that side's crew.
- A bot in a room drives to the Dome's Battle Zone door and goes in (botcity: not seen while it is in a room or
  racing). Nobody came in zone_open s (180): the bots race alone: the room closes and they are gone for
  zone_race_min..max s (120-300, the race), then they come back out of the Battle Zone; the winner may say so.
- A player joins from the list (the first player becomes the master and presses Start, as botrace's rooms). Team
  rooms: the player takes the side with more room (a bot of another side makes way). Crew rooms: only a player with a
  crew; his side is his crew's: the side of his crew if it is one of the two, else the challenged side (odd seats),
  whose bots leave; then only his crew's bots join his side, and the other side stays one crew.
  The player leaves before a race: the room stays open for the bots; after a race it closes and its bots come back.

A player's own room (user 2026-12-06: "os slot do bot e o mesmo do jogador, com seu nome, crew e seu carro. Eles entra
a cada 3 a 10 segundo na sala se estiver aberto"): while it waits and has no password, a free bot that fits its section
comes in every zone_fill_min..max s (3-10; [bots] zone_fill = 1), a team race's side with fewer racers.
Bots look like players in a waiting room ([bots] zone_players = 1, Rice BattleBotsAsPlayers): rooms.AiMember.dress_player
(the bot's own serial bots.serial_of, its XiPlayerInfo from bots.player_info_bot); at the start they leave and join again
as AIs (rooms.Room.reset_ais -> redress), after the race as players again (0x12e LeaveArea, at the latest 90 s).

Party bots (every normal battle room the player creates or joins): each bot of his party (bots.party_of) joins him as
an AI racer on his side when it may: the section's level and car grade (rooms.section_rule), a free seat, and in a crew
room only the player's crew; else it says why in the party chat. They leave the room with him.
"""
import asyncio
import random
import struct
import time

from .. import context
from . import bots

rnd = random.Random()
TICK = 1.0                      # the loop's step (bots join a player's room every zone_fill_min..max s: 3-10)
busy = {}                       # bot cid -> ('room', room id) | ('racing', until: time.monotonic())
_task = None
_next_open = 0.0
_limit = (0, 0.0)                # (rooms waiting at most now, until when: a new number every 5-15 min)


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def on():
    return bots.enabled() and bool(int(setting('zone', 1))) and bool(getattr(context, 'battle_ai', False))


def state_of(cid):
    """'room' (waiting in a Battle Zone room), 'racing' or None (free) for a bot."""
    b = busy.get(cid)
    if not b:
        return None
    if b[0] == 'racing':
        if time.monotonic() >= b[1]:
            busy.pop(cid, None)
            return None
        return 'racing'
    from . import rooms
    r = rooms.rooms.get(b[1])
    if r is None or not any(getattr(a, 'bot_cid', None) == cid for a in r.ais):
        busy.pop(cid, None)
        return None
    return 'room' if r.state == rooms.WAIT else 'racing'


# ---- the bots ----------------------------------------------------------------------------------------------------

async def roster():
    """[(cid, name, level, grade, crew id, car type)] of all bots."""
    db = context.db
    rows = await db.rows("SELECT a.CID, a.CNAME, a.NLEVEL, k.NUPGRADE, a.TEAMID, k.CARTYPE FROM SKID_CHARACTER_TB a"
                         " LEFT JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                         " WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'", (db.server_id,))
    return [(int(r[0]), str(r[1]), int(r[2] or 1), int(r[3] or 1), int(r[4] or -1), int(r[5] or 0)) for r in rows]


def party_cids():
    return {b[0] for p in bots._parties.values() for b in p.bots}


def free(b):
    """Not in a room or race, not a party bot, not a player's kept bot (out of the game: it works only on his orders,
    botworld.W.home)."""
    from .botworld import W
    return state_of(b[0]) is None and b[0] not in party_cids() and b[0] not in W.home


def fits(room, level, grade, x=None):
    from . import rooms
    from .botrace import fits as rule_fits
    return rule_fits(rooms.section_rule(room.channel, room.type, x), level, grade)


def sections_for(level, grade):
    """[(PvP channel, room type, section name)] a bot of this level and car grade may open."""
    from . import rooms
    from .botrace import NEWBIE, FREE, ROOM_TYPE, fits as rule_fits
    out = []
    rule = rooms.section_rule(NEWBIE, ROOM_TYPE)
    if rule_fits(rule, level, grade):
        out.append((NEWBIE, ROOM_TYPE, rule[0]))
    for bit in rooms.PRO_TIERS:
        rule = rooms.section_rule(rooms.PRO_CHANNEL, ROOM_TYPE | bit)
        if rule_fits(rule, level, grade):
            out.append((rooms.PRO_CHANNEL, ROOM_TYPE | bit, rule[0]))
    # Free (channel 5) has no button in the 2011 / 2016 Battle Zone (Beginner 11, Pro 12, DCGP 13, Mission 6): a room
    # there is never seen (user 2026-12-16 06:13: "Tinha tentado para David criar a sala mas nao acho a sala": both his
    # rooms opened in Free). Only when no other section takes the bot.
    rule = rooms.section_rule(FREE, ROOM_TYPE)
    if not out and rule and rule[1] <= grade <= rule[2]:
        out.append((FREE, ROOM_TYPE, rule[0]))
    return out


def section_key(name):
    """A section name as one botctl word ('Pro 4X' -> 'Pro_4X')."""
    return str(name).replace(' ', '_')


def section_of_key(key):
    return str(key).replace('_', ' ') if key else None


def rooms_info(level, grade, player=None):
    """The rooms a bot of this level and car grade may open (sections_for, the Battle Zone rule: rooms.section_rule)
    for the launcher's and the overlay's Farm > Race (user 2026-12-28 19:02: "quais salas que o bot pode criar ...
    e que tipo de recompensas"): [{name, x (the section's exp multiplier), v [V low, high], lv [level min, max],
    you (the player may race in it too; None without a player), exp / mito (1st of 8, as botfarm.race_reward), key (the
    name as one word for botctl farm ... race KEY: spaces as _)}].
    player: (level, grade, session or None). open_farm_room draws one of them; with the player in the game one he
    fits when there is one (pick)."""
    from . import rooms
    from .botrace import fits as rule_fits
    out = []
    for channel, room_type, name in sections_for(level, grade):
        rule = rooms.section_rule(channel, room_type)
        you = None
        if player is not None:
            you = rule_fits(rooms.section_rule(channel, room_type, player[2]), player[0], player[1])
        try:
            exp, mito = context.data.pvp_reward(1, 8, float(rule[3]), grade)
        except Exception:
            exp, mito = 0, 0
        out.append(dict(name=name, key=section_key(name), x=rule[3], v=[rule[1], rule[2]], lv=[rule[4], rule[5]],
                        you=you, exp=exp, mito=mito))
    if player is not None and any(r['you'] for r in out):
        for r in out:
            r['pick'] = bool(r['you'])
    else:
        for r in out:
            r['pick'] = True
    return out


def team(room):
    return bool(room.type & 1)


def side_of(room, serial):
    return room.seats.index(serial) & 1 if serial in room.seats else None


def open_seat(room, parity=None):
    from . import rooms
    seats = [i for i, v in enumerate(room.seats) if v == rooms.OPEN]
    if parity is not None:
        seats = [i for i in seats if i & 1 == parity]
    return seats[0] if seats else None


async def look_of(cid):
    """The bot's XiPlayerInfo for its slot in a waiting room (bots.player_info_bot: name, crew, looks), or None when
    [bots] zone_players = 0 (the slot then shows an AI racer)."""
    if not int(setting('zone_players', 1)):
        return None
    try:
        got = await bots.player_info_bot(bots.serial_of(cid))
    except Exception:
        return None
    return got[0] if got else None


async def add_bot(room, b, parity=None):
    """Seat bot b (a roster row) in the room: shown as a player (its name, crew and car: user 2026-12-06, as Rice's
    BattleBotsAsPlayers), an AI racer in the race (rooms.Room.redress). -> the AiMember or None."""
    from . import rooms
    from .botrace import bot_ai
    from .botchat import profile
    look = await look_of(b[0])
    if rooms.rooms.get(room.id) is not room or room.state != rooms.WAIT:
        return None
    seat = open_seat(room, parity if team(room) else None)
    if seat is None:
        return None
    ai = bot_ai(room, b[1], b[2], b[5] or profile(b[1]).get('car'))
    if not ai:
        return None
    ai.bot_cid = b[0]
    colour, tint = car_colour(b[0])
    if colour is not None:
        ai.paint(colour, tint)
    if look:
        ai.dress_player(look)
    room.seats[seat] = ai.serial
    room.members.append(ai)
    busy[b[0]] = ('room', room.id)
    z = getattr(room, 'bot_zone', None)
    if z and z.get('rename') and seat & 1:        # the first rival in a crew farm room: "my crew" x "the rival"
        room.name, z['rename'] = z['rename'], None
    # a bot shown as a player needs its ready (0x1e5) like a player: without it the master's Start stayed off (user
    # 2026-12-06: "como bot nao da pronto, nao da para comecar")
    room.cast(ai.joined_frame(room), rooms.ready_frame(ai))
    rooms.lists_changed(room.channel)
    return ai


def car_colour(cid):
    """(colour, tint) of a bot's car as the city shows it: its paint (botcity.bot_paint), else its car's own colour
    (botworld W.info), else (None, tint). The room's slots were all white (user 2026-12-06)."""
    from .botcity import bot_paint
    from . import botworld
    paint, tint = bot_paint(cid)
    if paint is None:
        info = botworld.W.info.get(cid)
        paint = info[2] if info else None
    return paint, tint if tint else 0x82cccccc


def remove_bot(room, ai):
    from . import rooms
    busy.pop(getattr(ai, 'bot_cid', None), None)
    rooms.remove_ai(room, ai.serial)


def say_all(name, text):
    """A bot's line in the general chat of every player in a game channel (not in a room)."""
    from .botchat import say
    from .login import sessions
    from .rooms import room_of
    for s in list(sessions.values()):
        if s.state.get('player') and s.state.get('channel') and not room_of(s):
            say(s, 'channel', name, text)


def say_room(room, name, text, delay=0.8):
    from .botchat import say_later
    for m in room.humans:
        say_later(m.session, delay, 'room', name, text)


# ---- opening, filling and closing the bots' rooms ----------------------------------------------------------------

KIND_NAMES = {'solo': 'corrida', 'team': 'corrida de equipe', 'crew': 'corrida de crew'}
TITLES = {'solo': ['Racha do {h}', 'Bora correr - {h}', 'Sala do {h}', '{h} chama!', 'Corrida rapida'],
          'team': ['Equipe vs equipe', 'Time do {h}', 'Corrida de equipe', '{h}: times!']}
CALLS = {'solo': ['Abri uma sala na Battle Zone ({s}): "{t}". Bora correr!',
                  'Sala aberta na Battle Zone, {s}: "{t}". Quem vem?',
                  'Tem sala minha na Battle Zone ({s}). Chega ai!'],
         'team': ['Corrida de equipe na Battle Zone ({s}): "{t}". Escolhe teu lado!',
                  'Abri sala de equipe na Battle Zone ({s}). Bora montar os times!'],
         'crew': ['{a} desafia {b} na Battle Zone ({s})! Sala "{t}".',
                  'Corrida de crew: {a} x {b} na Battle Zone ({s}). Tem crew? Chega!']}


async def open_room(log=None, host_cid=None):
    """A bot opens a room (host_cid: that bot, botshop's race; a solo or team race). -> the room or None."""
    from . import rooms, crews
    from .botrace import MAP_FLAG
    tracks = sorted(rooms.ai_tracks())
    if not tracks:
        return None
    roster_ = await roster()
    pool = [b for b in roster_ if free(b)]
    rnd.shuffle(pool)
    r = rnd.random() * 100
    kind = 'crew' if r < int(setting('zone_crew', 20)) else \
        'team' if r < int(setting('zone_crew', 20)) + int(setting('zone_team', 25)) else 'solo'
    hosts = pool
    if host_cid is not None:
        hosts = [b for b in pool if b[0] == host_cid]
        if kind == 'crew':
            kind = 'solo'
    for host in hosts:
        secs = sections_for(host[2], host[3])
        if not secs:
            continue
        channel, room_type, sec_name = rnd.choice(secs)
        sides = None
        if kind == 'crew':
            if host[4] <= 0:
                continue
            def members(tid):
                rule = rooms.section_rule(channel, room_type | 1)
                from .botrace import fits as rule_fits
                return [b for b in pool if b[4] == tid and rule_fits(rule, b[2], b[3])]
            mine = members(host[4])
            others = {b[4] for b in pool if b[4] > 0 and b[4] != host[4]}
            rivals = [tid for tid in others if len(members(tid)) >= 2]
            if len(mine) < 2 or not rivals:
                continue
            ta, tb = await crews.team(host[4]), await crews.team(rnd.choice(rivals))
            if not ta or not tb:
                continue
            sides = {0: (ta['tid'], ta['name']), 1: (tb['tid'], tb['name'])}
        is_team = kind != 'solo'
        cap = rnd.choice((4, 6, 8)) if is_team else rnd.choice((4, 5, 6, 8))
        title = (f"{sides[0][1]} x {sides[1][1]}" if sides else
                 rnd.choice(TITLES['team' if is_team else 'solo']).replace('{h}', host[1]))[:29]
        room = rooms.Room(channel, room_type | (1 if is_team else 0), rnd.choice(tracks), MAP_FLAG, cap, title, '')
        room.bot_zone = dict(kind=kind, host=host[1], sides=sides, section=sec_name,
                             open_until=time.monotonic() + int(setting('zone_open', 180)), next_join=0.0)
        room.seat_for = lambda s, room=room: seat_for(room, s)
        room.join_check = lambda s, room=room: join_check(room, s)
        room.keep_empty = lambda room=room: room.state == rooms.WAIT and not getattr(room, 'raced', False)
        # its bot keeps the crown when a player joins (user 2026-12-28 22:05: "quando entra no battle zone, ele entra como
        # dono da sala sendo que ele nem criou"; rooms.join gave a bots' room to its first player): the race starts as
        # in a farm room, the players' Ready then READY_START s (tick: bot_room_start)
        room.bot_zone['hostcid'] = host[0]
        room.bot_host = host[0]
        rooms.rooms[room.id] = room
        if not await add_bot(room, host, 0):
            del rooms.rooms[room.id]
            continue
        show_host(room)
        first = [b for b in pool if b is not host and fits(room, b[2], b[3])
                 and (not sides or b[4] in (sides[0][0], sides[1][0]))]
        for b in rnd.sample(first, min(len(first), rnd.randint(0, 2))):
            if len(room.members) < room.capacity - 1:
                await add_bot(room, b, side_for_bot(room, b))
        text = rnd.choice(CALLS[kind]).replace('{s}', sec_name).replace('{t}', title)
        if sides:
            text = text.replace('{a}', sides[0][1]).replace('{b}', sides[1][1])
        say_all(host[1], text)
        if log:
            log(f'bot zone: {host[1]!r} opens room {room.id} {title!r} ({kind}, {sec_name}, PvP channel {channel}, '
                f'type {room.type:#x}, map {room.map_id}, {room.capacity} seats): ' + ', '.join(a.name for a in room.ais))
        return room
    return None


async def race_for(cid, log=None):
    """botshop: a Dome bot at the Battle Zone's door to race: into a waiting bot room it fits (a seat kept free while
    no player is in it; a crew room's side of its crew), else a room of its own. -> the room or None."""
    from . import rooms
    if not on():
        return None
    roster_ = await cached_roster(time.monotonic())
    b = next((x for x in roster_ if x[0] == cid), None)
    if b is None or not free(b):
        return None
    waiting = [r for r in list(rooms.rooms.values()) if getattr(r, 'bot_zone', None) and not r.bot_zone.get('farm')
               and r.state == rooms.WAIT]
    rnd.shuffle(waiting)
    for room in waiting:
        z = room.bot_zone
        if not fits(room, b[2], b[3]) or z['sides'] and b[4] not in (z['sides'][0][0], z['sides'][1][0]):
            continue
        if sum(1 for v in room.seats if v == rooms.OPEN) <= (0 if room.humans else 1):
            continue
        if await add_bot(room, b, side_for_bot(room, b)):
            if log:
                log(f'bot zone: {b[1]!r} drove to the Battle Zone and joins room {room.id}')
            return room
    return await open_room(log, host_cid=cid)


FARM_OPEN = 60                  # s: a party bot's farm room waits this long, then it starts (user 2026-12-06 20:55)
READY_START = 5                 # s: ... or this long once every player in it is ready (user 2026-12-15 17:48)
# A team farm room (botfarm 'raceteam', user 2026-12-15 16:19): the bot in the player's crew opens crew x crew (sides:
# its crew / a rival crew with a free bot that fits; titled "Crew X desafia!", renamed "X x Y" when the first rival is
# seated: the lobby's room list shows it; whether the room's own screen follows was not checked), otherwise party x party
# (kind 'party', 8 seats: side 0 the bot and the player's free bots, botfarm.team_helpers, and the player; strangers
# fill side 1 only). room.farm_hooks {bot cid: on_result(rank, racers)}: every farm bot in the room gets its result.


def host_ai(room):
    """The farm room's bot (its host), or the bot that opened a bot room (hostcid), or None."""
    cid = room.bot_zone.get('farm') or room.bot_zone.get('hostcid')
    return next((a for a in room.ais if getattr(a, 'bot_cid', None) == cid), None)


READY_AFTER = (3.0, 15.0)        # s: after a farm room's race each bot presses Ready again within this
STRANGER_LEAVES = 0.25          # ... or, a bot that is not the player's, leaves the room (this chance)


def back_unready(room):
    """A farm room's race is over (user 2026-12-26 19:27: "queria vir sem pronto para todos os bots e cada um aperta
    pronto para continuar na sala ou saia da sala (quem nao sai e os meus bots)"): the room's crown back to its bot,
    nobody ready; each bot presses Ready (or a stranger leaves) READY_AFTER s later (tick: ready_up). The players press
    Ready themselves (READY_START then)."""
    from . import rooms
    show_host(room)
    t = time.monotonic()
    due = {}
    for m in room.members:
        if m.serial == room.master:
            continue
        if m.ready:
            m.ready = False
            room.cast(rooms.ready_frame(m))
        if m.session is None:                       # by its character (its serial changes when it is shown as a player)
            due[getattr(m, 'bot_cid', None) or m.serial] = t + READY_AFTER[0] + rnd.random() * (READY_AFTER[1] - READY_AFTER[0])
    room.bot_zone['ready_due'] = due


def mine(room, ai):
    """A bot of the room's player: the farm's own (its host, a team race's helpers) or in a party of an online player."""
    cid = getattr(ai, 'bot_cid', None)
    if cid is None:
        return False
    from . import botfarm, botworld
    return cid in botfarm.farms or cid in botworld.party_cids()


def ready_up(room, t):
    """The bots of a farm room after its race (back_unready): Ready, or a stranger leaves."""
    from . import rooms
    z = room.bot_zone
    due = z.get('ready_due')
    if not due or room.state != rooms.WAIT:
        return
    if getattr(room, 'redress_due', None):
        # the player still on the result / cards screen (no 0x12e LeaveArea yet): a bot leaving now drops out of his
        # result (user 2026-12-27 07:47: "os bots sai no meio do resultados, antes mesmo voltar para sala")
        z['ready_hold'] = True
        return
    if z.pop('ready_hold', False):                  # back on the room's screen: their READY_AFTER from now
        for k in due:
            due[k] = t + READY_AFTER[0] + rnd.random() * (READY_AFTER[1] - READY_AFTER[0])
        return
    for key, at in list(due.items()):
        if t < at:
            continue
        del due[key]
        ai = next((a for a in room.ais if (getattr(a, 'bot_cid', None) or a.serial) == key), None)
        if ai is None or ai.ready:
            continue
        if not mine(room, ai) and rnd.random() < STRANGER_LEAVES:
            say_room(room, ai.name, rnd.choice(['Valeu pela corrida, fui!', 'Vou nessa, gg!', 'Boa corrida, ate a proxima!']), 0)
            remove_bot(room, ai)
            continue
        ai.ready = True
        room.cast(rooms.ready_frame(ai))


def show_host(room):
    """The farm room's bot is its host (the crown, user 2026-12-06 21:28: "ele nao virou o host da sala"); a player who
    joins does not take it (rooms.join: room.bot_host). Only for the race the player is the master (his client drives the
    AIs and starts it: farm_start), then the bot again."""
    ai = host_ai(room)
    if ai is not None and room.master != ai.serial:
        room.master = ai.serial
        room.cast(room.master_frame())


async def player_crew(owner, session=None):
    """The player's crew id (online: his character; else the database), -1 without one."""
    p = session.state.get('player') if session is not None else None
    if p is not None:
        return int(p.char.team_id or -1)
    db = context.db
    r = await db.row("SELECT TEAMID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, owner))
    return int(r[0] or -1) if r else -1


async def rival_crew(pool, mine, channel, room_type):
    """A crew (crews.team dict) other than mine with a free bot that fits the team section, or None."""
    from . import rooms, crews
    from .botrace import fits as rule_fits
    rule = rooms.section_rule(channel, room_type | 1)
    tids = sorted({b[4] for b in pool if b[4] > 0 and b[4] != mine and rule_fits(rule, b[2], b[3])})
    rnd.shuffle(tids)
    for tid in tids[:6]:
        t = await crews.team(tid)
        if t:
            return t
    return None


async def open_farm_room(cid, on_result=None, log=None, session=None, team_race=False, owner=None, section=None):
    """A party bot farming races (botfarm 'race', user 2026-12-06 20:55: "da para entrar com o bot para correr junto.
    A sala fica aberta ate 1 min e depois comeca"): it opens an individual race in a section it fits, says so in the
    general chat, other bots come in as into any bot room (fill), the player may join. After FARM_OPEN s it starts:
    with a player inside the server presses Start for him (farm_start); alone, the bots race alone (race_alone).
    on_result(rank, racers) after a race with a player (rooms.Room.on_result). -> the room or None (no section / track)."""
    from . import rooms
    from .botrace import MAP_FLAG
    if not on():
        return None
    tracks = sorted(rooms.ai_tracks())
    host = next((b for b in await roster() if b[0] == cid), None)
    if not tracks or host is None:
        return None
    secs = sections_for(host[2], host[3])
    if not secs:
        return None
    picked = [x for x in secs if section and x[2].lower() == str(section).lower()]
    if picked:                                      # the room the player picked for it (user 2026-12-28 20:13)
        secs = picked
    elif session is not None and session.state.get('player'):      # a section the player can race in too, if any
        from .botrace import fits as rule_fits
        p = session.state['player']
        grade = p.car.shown_grade() if p.car else 1
        mine = [x for x in secs if rule_fits(rooms.section_rule(x[0], x[1], session), p.char.level, grade)]
        secs = mine or secs
    channel, room_type, sec_name = rnd.choice(secs)
    kind, sides, rename = 'solo', None, None
    cap = rnd.choice((4, 5, 6, 8))
    title = rnd.choice(TITLES['solo']).replace('{h}', host[1])[:29]
    if team_race:
        # a team race (user 2026-12-15 16:19): the bot in the player's crew opens crew vs crew (renamed "my crew" x
        # "the rival" when the first rival comes in); otherwise party vs party, 4 x 4, the player's free bots with it
        from . import crews
        mine = await player_crew(owner, session) if owner is not None else -1
        rival = None
        if host[4] > 0 and host[4] == mine:
            ours = await crews.team(mine)
            rival = await rival_crew([b for b in await roster() if free(b)], mine, channel, room_type) if ours else None
        cap = 8
        if rival:
            kind, sides = 'crew', {0: (ours['tid'], ours['name']), 1: (rival['tid'], rival['name'])}
            rename = f"{ours['name']} x {rival['name']}"[:29]
            title = f"Crew {ours['name']} desafia!"[:29]
        else:
            kind = 'party'
            title = rnd.choice([f'Party do {host[1]} 4x4', f'{host[1]}: party x party', f'Equipe do {host[1]}'])[:29]
    room = rooms.Room(channel, room_type | (1 if team_race else 0), rnd.choice(tracks), MAP_FLAG, cap, title, '')
    room.bot_zone = dict(kind=kind, host=host[1], sides=sides, section=sec_name, farm=cid, rename=rename,
                         open_until=time.monotonic() + FARM_OPEN, next_join=time.monotonic() + 5, was_racing=False)
    room.farm_hooks = {}
    room.seat_for = lambda s, room=room: seat_for(room, s)
    room.join_check = lambda s, room=room: join_check(room, s)
    room.keep_empty = lambda room=room: room.state == rooms.WAIT and not getattr(room, 'raced', False)
    if on_result:
        room.farm_hooks[cid] = on_result

    def hook(room, points, frame):
        # each farm bot in the room (its host, a team race's helpers: botfarm.team_helpers): its rank, the racers
        racers = len([m for m in room.members if m.serial in room.racers and m.player]) + len(room.ais)
        for bcid, cb in list(getattr(room, 'farm_hooks', {}).items()):
            ai = next((a for a in room.ais if getattr(a, 'bot_cid', None) == bcid), None)
            if ai is None:
                continue
            end = getattr(ai, 'end', None)
            cb(end[3] if end and end[0] == rooms.FINISHED and end[3] else
               getattr(room, 'places', {}).get(ai.serial, racers), racers)
        back_unready(room)
    room.on_result = hook
    room.bot_host = cid
    rooms.rooms[room.id] = room
    if not await add_bot(room, host):
        rooms.rooms.pop(room.id, None)
        return None
    show_host(room)
    what = {'crew': 'corrida de crew', 'party': 'corrida de equipe, party x party'}.get(kind, '')
    say_all(host[1], f'Sala {room.id} aberta na Battle Zone ({sec_name}{", " + what if what else ""}): "{title}". '
                     f'Comeca em {FARM_OPEN} s, bora!')
    if log:
        log(f'bot zone: party bot {host[1]!r} (farm) opens room {room.id} {title!r} ({kind}, {sec_name}, map '
            f'{room.map_id}, {cap} seats), starts in {FARM_OPEN} s')
    return room


async def farm_start(room, log=None):
    """A farm room's time is up with a player in it: everyone ready and the race started as if the master pressed Start
    (rooms.start_request with the room's track)."""
    from . import rooms
    from .. import tick
    from types import SimpleNamespace
    master = room.humans[0] if room.humans else None
    if master is None or master.session is None:
        return
    room.master = master.serial                     # for the race: his client drives the AIs (show_host after it)
    room.cast(room.master_frame())
    for m in room.members:
        if not m.ready:
            m.ready = True
            room.cast(rooms.ready_frame(m))
    if log:
        log(f'bot zone: farm room {room.id}: {FARM_OPEN} s are up, the race starts')
    say_room(room, room.bot_zone['host'], rnd.choice(['Bora! Comecando!', 'Deu o tempo, vamos correr!', 'Valendo!']), 0)
    await rooms.start_request(master.session, SimpleNamespace(payload=struct.pack('<iii', room.map_id, room.map_flag,
                                                                                   tick() & 0x7fffffff)))


async def bot_room_start(room, t, log=None):
    """A bots' room (open_room) with players in it: its bot keeps the crown (show_host); once every player pressed Ready
    (since the last race) it starts READY_START s later as the farm rooms do (farm_start: the player is the master for
    the race, the bot again after it). Its bot gone: the crown to the first player and the room is his as before.
    -> True when the race was started."""
    from . import rooms
    z = room.bot_zone
    if host_ai(room) is None:
        if room.by_serial(room.master) is None:
            room.master = room.humans[0].serial
            room.cast(room.master_frame())
        return False
    show_host(room)
    if all(getattr(m, 'pressed_ready', 0) > z.get('race_end', 0) for m in room.humans):
        if z.get('start_at') is None:
            z['start_at'] = t + READY_START
            say_room(room, z['host'], f'Todo mundo pronto! Comeca em {int(READY_START)} s.', 0)
        elif t >= z['start_at']:
            z['start_at'] = None
            z.pop('asked_ready', None)
            await farm_start(room, log)
            return True
    else:
        z['start_at'] = None
        if not z.get('asked_ready'):
            z['asked_ready'] = True
            say_room(room, z['host'], 'Aperta pronto quando quiser correr!', 0)
    return False


def side_for_bot(room, b):
    """The seat parity for bot b: its crew's side in a crew room; in a team room the player's side for his party /
    crew, else the side with fewer racers."""
    z = getattr(room, 'bot_zone', None)
    if not team(room):
        return None
    if z and z['sides']:
        return next((p for p, (tid, _) in z['sides'].items() if tid == b[4]), None)
    counts = [sum(1 for v in room.seats[i::2] if v not in (0, 0xffffffff)) for i in (0, 1)]
    return 0 if counts[0] <= counts[1] else 1


async def fill(room, roster_):
    """One bot (or two) more in a waiting room, now and then."""
    from . import rooms
    z = room.bot_zone
    t = time.monotonic()
    if room.state != rooms.WAIT or t < z['next_join']:
        return
    lo, hi = (('zone_fill_min', 3), ('zone_fill_max', 10)) if room.humans else (('zone_join_min', 10), ('zone_join_max', 30))
    lo, hi = int(setting(*lo)), int(setting(*hi))
    z['next_join'] = t + lo + rnd.random() * max(0, hi - lo)
    keep = 0 if room.humans else 1
    inside = {getattr(a, 'bot_cid', None) for a in room.ais}
    for _ in range(rnd.choices((1, 2, 3, 4), weights=(60, 20, 12, 8))[0] if room.humans else rnd.randint(1, 2)):
        if sum(1 for v in room.seats if v == rooms.OPEN) <= keep:
            return
        cands = [b for b in roster_ if free(b) and b[0] not in inside and fits(room, b[2], b[3])]
        if z.get('kind') == 'party':                # party x party: the player's side is his party's
            if open_seat(room, 1) is None:
                return
            b = rnd.choice(cands) if cands else None
            if b is None or not await add_bot(room, b, 1):
                return
            inside.add(b[0])
            continue
        if z['sides']:
            want = [p for p in (0, 1) if open_seat(room, p) is not None]
            cands = [b for b in cands if any(z['sides'][p][0] == b[4] for p in want)]
        if not cands:
            return
        b = rnd.choice(cands)
        ai = await add_bot(room, b, side_for_bot(room, b))
        if not ai:
            return
        inside.add(b[0])
        if room.humans:
            say_room(room, b[1], rnd.choice(['Opa, posso correr tambem?', 'Entrei! Bora?', 'Cheguei pra correr!',
                                             'Essa sala ta boa, to dentro.']))


_roster = (0.0, None)


async def cached_roster(t):
    """roster(), read again at most every 10 s (the loop runs every second)."""
    global _roster
    if _roster[1] is None or t - _roster[0] > 10:
        _roster = (t, await roster())
    return _roster[1]


async def fill_player_room(room, roster_):
    """One bot more in a player's open room: a free bot that fits its section (level, car grade), on the side with
    fewer racers in a team race; it says hello in the room."""
    from . import rooms
    if not any(v == rooms.OPEN for v in room.seats):
        return
    host = next((m for m in room.humans if m.serial == room.master), None) or (room.humans[0] if room.humans else None)
    inside = {getattr(a, 'bot_cid', None) for a in room.ais}
    cands = [b for b in roster_ if free(b) and b[0] not in inside
             and fits(room, b[2], b[3], host.session if host else None)]
    if not cands:
        return
    # one at a time, or a few at once now and then (user 2026-12-06: "as vezes pode entrar 2 ou 3 ou 4 de uma vez")
    n = rnd.choices((1, 2, 3, 4), weights=(60, 20, 12, 8))[0]
    for b in rnd.sample(cands, min(n, len(cands))):
        if not any(v == rooms.OPEN for v in room.seats):
            return
        ai = await add_bot(room, b, side_for_bot(room, b))
        if ai and room.humans:
            say_room(room, b[1], rnd.choice(['Opa, posso correr tambem?', 'Entrei! Bora?', 'Cheguei pra correr!',
                                             'Essa sala ta boa, to dentro.', 'E ai, bora uma?']))


alone_places = {}       # bot cid -> (place, racers) of its last race alone (race_alone; botfarm takes it)


def race_alone(room, log=None):
    """Nobody came: the room closes and its bots race alone (gone zone_race_min..max s)."""
    from . import rooms
    racers = [(a.bot_cid, a.name, a.level) for a in room.ais if getattr(a, 'bot_cid', None)]
    rooms.rooms.pop(room.id, None)
    rooms.lists_changed(room.channel)
    lo, hi = int(setting('zone_race_min', 120)), int(setting('zone_race_max', 300))
    secs = lo + rnd.random() * max(0, hi - lo)
    if len(racers) < 2 and not room.bot_zone.get('farm'):     # (a party bot's farm room races even alone)
        for cid, _, _ in racers:
            busy.pop(cid, None)
        if log:
            log(f'bot zone: room {room.id} closed (nobody came, {len(racers)} bot)')
        return
    until = time.monotonic() + secs
    for cid, _, _ in racers:
        busy[cid] = ('racing', until)
    room.state = rooms.RACING                       # still in the room list, as a game in progress, until it is over
    rooms.shown_racing[room.id] = (room, until)
    rooms.lists_changed(room.channel)
    # who wins: each bot's car and stats (botfarm.race_score: Velocidade, Curva, Ritmo; user 2026-12-26 20:16), the
    # same order the party's bots in it get their places from (alone_places), so the winner said here is theirs too
    from .botfarm import race_score
    order = sorted(racers, key=lambda r: -race_score(r[0]))
    for i, r in enumerate(order):
        alone_places[r[0]] = (i + 1, len(order))
    if log:
        log(f'bot zone: room {room.id}: nobody came, {len(racers)} bots race alone for {secs:.0f} s; '
            f'{order[0][1]!r} wins')

    async def done():
        await asyncio.sleep(secs)
        if rooms.shown_racing.pop(room.id, None):
            rooms.lists_changed(room.channel)
        if rnd.random() < 0.6:
            rest = ', '.join(r[1] for r in order[1:4])
            say_all(order[0][1], rnd.choice([f'Ganhei a corrida na Battle Zone! {rest} vieram atras.',
                                             f'Vitoria na Battle Zone! GG {rest}.',
                                             'Voltei da Battle Zone com o primeiro lugar!']))
    asyncio.ensure_future(done())


def room_limit(t=None):
    """How many bot rooms may wait for players now: zone_rooms_min..zone_rooms (3-6; user 2026-12-06 "mais ou menos 6
    salas, intercalando de 6 - 3"), drawn again every 5-15 min."""
    global _limit
    t = time.monotonic() if t is None else t
    if t >= _limit[1]:
        hi = int(setting('zone_rooms', 6))
        lo = min(hi, int(setting('zone_rooms_min', 3)))
        _limit = (rnd.randint(lo, hi), t + 300 + rnd.random() * 600)
    return _limit[0]


async def tick(log=None):
    global _next_open
    from . import rooms
    if not on():
        return
    t = time.monotonic()
    mine = [r for r in list(rooms.rooms.values()) if getattr(r, 'bot_zone', None)]
    roster_ = None
    # a player's own room (user 2026-12-06): while it is open (waiting, no password) bots come in one at a time
    for room in list(rooms.rooms.values()):
        if getattr(room, 'bot_zone', None) or room.state != rooms.WAIT or room.password or not room.humans \
                or not normal_room(room) or not int(setting('zone_fill', 1)):
            continue
        if not hasattr(room, 'fill_next'):
            room.fill_next = t + int(setting('zone_fill_min', 3)) + rnd.random() * max(
                0, int(setting('zone_fill_max', 10)) - int(setting('zone_fill_min', 3)))
            continue
        if t < room.fill_next:
            continue
        lo = int(setting('zone_fill_min', 3))
        room.fill_next = t + lo + rnd.random() * max(0, int(setting('zone_fill_max', 10)) - lo)
        if roster_ is None:
            roster_ = await cached_roster(t)
        await fill_player_room(room, roster_)
    for room in mine:
        z = room.bot_zone
        if z.get('hostcid') and not z.get('farm'):
            if room.state != rooms.WAIT:
                z['was_racing'] = True
                continue
            if z.get('was_racing'):
                z['was_racing'], z['race_end'], z['start_at'] = False, t, None
            if room.humans and await bot_room_start(room, t, log):
                continue
        if z.get('farm'):                           # a party bot's farm room: FARM_OPEN s, then it starts
            if room.state != rooms.WAIT:
                z['was_racing'] = True
                continue
            if z['was_racing']:                     # a race with the player is over: the next one in FARM_OPEN s
                z['was_racing'], z['open_until'] = False, t + FARM_OPEN
                z['race_end'] = t
            if z.get('waiting'):                    # a team race: the countdown waits for the party's bots (user
                from .botfarm import arrived        # 2026-12-15 17:32), TEAM_WAIT_MAX at most
                z['waiting'] = {c for c in z['waiting'] if not arrived(c)}
                if z['waiting'] and t < z.get('wait_max', 0):
                    z['open_until'] = t + FARM_OPEN
                else:
                    z['waiting'] = set()
                    z['open_until'] = t + FARM_OPEN
                    say_room(room, z['host'], 'Todo mundo aqui! Comeca em 1 minuto.', 0)
            show_host(room)
            ready_up(room, t)
            if room.humans and not z.get('waiting') and \
                    all(getattr(m, 'pressed_ready', 0) > z.get('race_end', 0) for m in room.humans):
                # everyone in it pressed Ready (user 2026-12-15 17:48: "na hora que eu apertar pronto, isso vira 5
                # segundos"), since the last race: not the ready a result gives the room's master (user 2026-12-16
                # 10:06: the next race loaded 5 s after the race, the client still on its cards screen, and crashed)
                if z['open_until'] > t + READY_START:
                    z['open_until'] = t + READY_START
                    say_room(room, z['host'], f'Todo mundo pronto! Comeca em {int(READY_START)} s.', 0)
            if room.humans and t >= z['open_until']:
                if not all(getattr(m, 'pressed_ready', 0) > z.get('race_end', 0) for m in room.humans):
                    # with a player in it the race waits for his Ready (user 2026-12-27 07:47: "mesmo eu nao dei
                    # pronto, a corrida comecou denovo"); READY_START after it (above)
                    z['open_until'] = t + 1
                    if not z.get('asked_ready'):
                        z['asked_ready'] = True
                        say_room(room, z['host'], 'Aperta pronto quando quiser correr!', 0)
                    continue
                z['open_until'] = t + FARM_OPEN     # (once: start_request may refuse)
                z.pop('asked_ready', None)
                await farm_start(room, log)
                continue
        if room.state != rooms.WAIT:
            continue
        if not room.humans and t >= room.bot_zone['open_until']:
            race_alone(room, log)
            continue
        if roster_ is None:
            roster_ = await cached_roster(t)
        await fill(room, roster_)
    open_now = [r for r in mine if rooms.rooms.get(r.id) is r and r.state == rooms.WAIT and not r.humans
                and not r.bot_zone.get('farm')]
    if t >= _next_open and len(open_now) < room_limit(t):
        lo = int(setting('zone_every_min', 45))
        _next_open = t + lo + rnd.random() * max(0, int(setting('zone_every_max', 120)) - lo)
        await open_room(log)


async def loop(log):
    while True:
        await asyncio.sleep(TICK)
        try:
            await tick(log)
        except Exception as e:                       # never let the bots break the server
            log(f'bot zone: {e!r}')


def start(log):
    global _task, _next_open
    if _task is None or _task.done():
        _next_open = time.monotonic() + 30
        _task = asyncio.ensure_future(loop(log))


# ---- a player in a bot room: seats, crews ------------------------------------------------------------------------

def join_check(room, session):
    from .. import admin
    z = room.bot_zone
    p = session.state['player']
    if z['kind'] == 'crew' and p.char.team_id <= 0:
        admin.message(session, 'Corrida de crew: so para quem tem crew.')
        return False
    return True


def seat_for(room, session):
    """rooms.join: the player's seat. Team rooms: the side with more room; crew rooms: his crew's side."""
    from . import rooms
    z = room.bot_zone
    if not team(room):
        return open_seat(room)
    p = session.state['player']
    if z['sides']:
        tid = p.char.team_id
        side = next((s for s, (t, _) in z['sides'].items() if t == tid), None)
        if side is None:                                 # his crew takes the challenged side: its bots leave
            side = 1
            for ai in [a for a in room.ais if side_of(room, a.serial) == 1]:
                remove_bot(room, ai)
            z['sides'][1] = (tid, p.char.team_name)
            session.log.note(f'bot zone: room {room.id}: {p.char.team_name!r} takes the side of the challenged crew')
    elif z.get('kind') == 'party':                       # party x party: with his bots
        side = 0
    else:
        free_ = [len([i for i in range(side, room.capacity, 2) if room.seats[i] == rooms.OPEN]) for side in (0, 1)]
        side = 0 if free_[0] >= free_[1] else 1
    seat = open_seat(room, side)
    if seat is None:                                     # a bot of that side makes way
        ai = next((a for a in room.ais if side_of(room, a.serial) == side), None)
        if ai:
            other = open_seat(room, 1 - side)
            if other is not None and not z['sides']:
                i = room.seats.index(ai.serial)
                room.seats[other], room.seats[i] = ai.serial, rooms.OPEN
            else:
                remove_bot(room, ai)
        seat = open_seat(room, side)
    return seat if seat is not None else open_seat(room)


# ---- party bots in the player's room -----------------------------------------------------------------------------

def normal_room(room):
    from . import rooms
    return (not rooms.mission_room(room) and not getattr(room, 'lap', None) and not rooms.is_real_match(room.type)
            and getattr(room, 'cbattle', None) is None and getattr(room, 'fixed_map', None) is None
            and not getattr(room, 'challenger', None))


def party_join(session, room):
    """rooms.join / room_create: the player's party bots come along when they may."""
    if not bots.enabled() or not getattr(context, 'battle_ai', False):
        return
    party = bots.party_of(session)
    if not party or not party.bots or not normal_room(room):
        return
    from . import botfarm
    inside = {getattr(a, 'bot_cid', None) for a in room.ais}
    # a bot farming on its own (botfarm: its own race room, the rush, HUVs) does not come along; the one that opened
    # this room is in it already
    come = [b for b in party.bots if b[0] not in inside and not botfarm.busy(b[0])]
    if come:
        asyncio.ensure_future(_party_join(session, room, come))


async def _party_join(session, room, members):
    from . import rooms
    from .botchat import say_later
    p = session.state['player']
    me = room.member(session)
    if not me:
        return
    rows = {b[0]: b for b in await roster()}
    z = getattr(room, 'bot_zone', None)
    parity = side_of(room, me.serial) if team(room) else None
    rule = rooms.section_rule(room.channel, room.type, session)
    delay = 1.0
    for cid, name, _, level, grade in members:
        b = rows.get(cid, (cid, name, level, grade, -1, 0))
        if rooms.rooms.get(room.id) is not room or room.state != rooms.WAIT or not room.member(session):
            return
        why = None
        if z and z['sides'] and b[4] != p.char.team_id:
            why = 'Essa e corrida de crew: so a crew de voces corre. Fico de fora!'
        elif not fits(room, b[2], b[3], session):
            lv = f'nivel {rule[4]}-{rule[5]}' if rule and rule[5] < 1000 else f'nivel {rule[4]}+' if rule else ''
            why = (f'Nao posso entrar: essa sala e {rule[0]} ({lv}, V{rule[1]}-V{rule[2]}) e eu sou nivel {b[2]} '
                   f'com carro V{b[3]}.' if rule else 'Nao posso entrar nessa sala.')
        elif open_seat(room, parity) is None:
            why = 'Sala cheia, fico de fora dessa.'
        if why:
            say_later(session, delay, 'party', name, why)
            session.log.note(f'bot zone: party bot {name!r} stays out of room {room.id}: {why}')
        else:
            await asyncio.sleep(delay)
            if rooms.rooms.get(room.id) is room and room.state == rooms.WAIT and room.member(session):
                ai = await add_bot(room, b, parity)
                if ai:
                    ai.party_of = p.char.cid
                    session.log.note(f'bot zone: party bot {name!r} joins room {room.id}')
        delay += 0.8 + rnd.random()


def on_leave(session, room):
    """rooms.leave: the player's party bots leave with him; a bot room he leaves before a race stays open."""
    p = session.state.get('player')
    cid = p.char.cid if p else None
    for ai in [a for a in room.ais if getattr(a, 'party_of', None) == cid]:
        remove_bot(room, ai)
    z = getattr(room, 'bot_zone', None)
    if z and not room.humans:
        room.master = 0
        z['open_until'] = max(z['open_until'], time.monotonic() + 60)
    if not room.humans and not (getattr(room, 'keep_empty', None) and room.keep_empty()):
        for ai in room.ais:
            busy.pop(getattr(ai, 'bot_cid', None), None)
