"""The launcher's Simular with the game closed (user 2026-12-07: "Podemos fazer o simular funcionar sem o jogo aberto";
earlier: "Como eu nao estou no cliente. Apenas eles que vao ganhar").

The player's bots are the ones he kept in his party ("Ativado", bots.kept_party). With him out of the game they are
bots of the world (botworld: in a city, the Dome, Neo City's base or on a mission); the Simular shows them where the
world has them, every city's bots with them. An order makes a farm of its own (botfarm.Farm, `off` set, no session,
owner = the player): the bot is taken out of the world (botworld.take), does the job and is drawn in its city as the
world's delivery bots are (botfarm.world_positions). It earns it all (exp, Mito, stats training); the player nothing
(he is not there). Stop: the first ends what it is doing, the second at once; then it is a city driver again where it
stopped (release()).

When the player comes into the game, his kept bots join his party (bots.auto_party) and their farms become his party's
(adopt()); when he leaves, his party's farms go on here (botfarm.tick: to_off()).

  botctl sim NAME                   JSON as botctl.sim_json, plus off: true, each bot's city; others: [x, y, rot, racer, city]
  botctl farm NAME BOT ta IDX | race CITY [SECTION] | raceteam CITY [SECTION] | rush CITY | huv CITY | stop
  botctl goto NAME BOT X Y CITY
"""
import asyncio
import json
import time

from .. import context
from . import bots

CITY_NAMES = {1: 'Moon Palace', 2: 'Koinonia', 3: 'Cras', 4: 'Oros'}


kept_cids = {}          # player cid -> his kept bots' cids, as owner_of read them last (bothuv.recruit)


async def owner_of(name):
    """(player cid, [bot rows]) of the player NAME and his kept bots, or (None, [])."""
    db = context.db
    r = await db.row("SELECT CID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE<>'D'", (db.server_id, name))
    if not r:
        return None, []
    rows = []
    for nm in await bots.kept_party(int(r[0])):
        b = await bots.bot_row(name=nm)
        if b is not None:
            rows.append(b[:5])
    kept_cids[int(r[0])] = [b[0] for b in rows]
    return int(r[0]), rows


async def world_on():
    """The bots' world runs with nobody in the game too (it starts with the first player otherwise)."""
    from . import botworld, botfarm
    if not await botworld.ensure(lambda text: print(text, flush=True)):
        return False
    botworld.start(lambda text: print(text, flush=True))
    botfarm.ensure_loop()
    global _home_task
    if _home_task is None or _home_task.done():
        _home_task = asyncio.ensure_future(home_loop())
    return True


# ---- a player's kept bots stay in his mission's city or the lobby ---------------------------------------------------
# User 2026-12-15 17:00: "Os meus bots ficam na mesma cidade que estou fazendo a missao, no caso eu estou no station 2
# do moon palace, entao eles so podem ficar em moon palace ou no lobby." With the player out of the game his kept bots
# are bots of the world: botworld.W.home {bot: city} keeps them there (leave_dome sends them to it; no Neo City base,
# no mission, no other city: moved to one of its stations), out of the world's deliveries (botfarm.world_pick) and of
# the Battle Zone rooms (botzone.free); his orders in another city are refused (city_locked).

HOME_EVERY = 30.0
_home_task = None


async def homes():
    """{bot cid: (owner cid, mission city)} of the kept bots of the players out of the game."""
    from . import botfarm
    db = context.db
    await db.execute(bots.PARTY_SQL)
    rows = await db.rows("SELECT p.CID, c.CID FROM SKID_BOTPARTY_TB p JOIN SKID_CHARACTER_TB c ON c.SERVERID=p.SERVERID"
                         " AND c.UCNAME=UPPER(p.BOTNAME) AND c.STATE='P' WHERE p.SERVERID=%s", (db.server_id,))
    online = bots.online_owners()                  # (a party stays in bots._parties after its player left)
    cities, out = {}, {}
    for owner, cid in ((int(r[0]), int(r[1])) for r in rows):
        if owner in online:
            continue
        if owner not in cities:
            cities[owner] = botfarm.story_city(await botfarm.unlocks(owner))
        out[cid] = (owner, cities[owner])
    return out


def keep_home(home, log=None):
    """botworld.W.home = home; a kept bot in the Neo City base, on a mission or in another city moves to one of its
    city's stations (not drawn there: nobody is in the game to see it jump)."""
    from . import botworld
    w = botworld.W
    w.home = {cid: n for cid, (_, n) in home.items()}
    from . import botfarm
    for cid, n in w.home.items():
        place = w.where.get(cid)
        if place is None and cid not in botfarm.farms and cid in w.info:
            # nowhere: it was with the player in the game (taken out of the world) when he left
            if botworld.city_of(n) is not None and botworld.city_of(n).spawn:
                botworld.place_city(cid, n, True, botworld.station_exit(n))
                if log:
                    log(f'bot world: kept bot {cid:#x} back into city {n} (its player left the game)')
            continue
        if place in ('neo', 'mission') or isinstance(place, tuple) and place[0] == 'city' and place[1] != n:
            if botworld.city_of(n) is None or not botworld.city_of(n).spawn:
                continue
            botworld.take(cid)
            w.came.pop(cid, None)
            botworld.place_city(cid, n, True, botworld.station_exit(n))
            if log:
                log(f'bot world: kept bot {cid:#x} back to city {n} (its player\'s mission city), from {place}')


async def home_loop():
    while True:
        try:
            keep_home(await homes(), lambda text: print(text, flush=True))
        except Exception as e:
            print(f'bot homes: {e!r}', flush=True)
        await asyncio.sleep(HOME_EVERY)


def where_text(cid):
    from . import botworld
    w = botworld.W.where.get(cid)
    if isinstance(w, tuple) and w[0] == 'city':
        return f'Rodando em {CITY_NAMES.get(w[1], w[1])}'
    if isinstance(w, tuple) and w[0] == 'farm':
        return f'Fazendo entregas em {CITY_NAMES.get(w[1], w[1])}'
    return {'dome': 'No lobby', 'neo': 'Na base de Neo City', 'mission': 'Numa missão em Neo City'}.get(w, 'Fora da cidade')


async def sim(name):
    from . import botworld, botfarm, botstats, botlobby
    from .botctl import farm_info, _omd, _mph_on_event
    owner, rows = await owner_of(name)
    if owner is None:
        return False, 'no_char'
    await world_on()
    mine = {b[0] for b in rows}
    out = {'off': True, 'city': None, 'player': None, 'bots': [], 'others': []}
    db = context.db
    for b in rows:
        cid = b[0]
        if cid not in _omd:
            try:
                r = await db.row("SELECT GUILDTYPE FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
                _omd[cid] = r is not None and int(r[0] or 0) != 1
            except Exception:
                _omd[cid] = True
        try:
            pt = botstats.parts(cid)
            parts = {'launcher': bool(pt.get('launcher')), 'drifter': bool(pt.get('drifter')), 'drift': round(botstats.drift_chance(cid) * 100)}
        except Exception:
            parts = {}
        p = botworld.W.pos.get(cid)
        f = botfarm.farms.get(cid)
        seen = p is not None and isinstance(p[0], tuple) and p[0][0] == 'city'
        lobby = p is not None and p[0] == 'dome'           # in the Driver Dome: the Simular's Lobby tab (botlobby)
        held = botlobby.is_held(cid)
        out['bots'].append({'cid': cid, 'name': b[1], 'level': b[3], 'grade': b[4], 'omd': _omd[cid],
                            'farm': farm_info(cid) if f is not None and getattr(f, 'off', False) else None, 'parts': parts,
                            'mph': _mph_on_event(cid),      # after its nitro bar, only on an event (botctl, the overlay's)
                            'city': p[0][1] if seen else (f.n if f is not None else None),
                            'x': round(p[1], 1) if seen or lobby else None, 'y': round(p[2], 1) if seen or lobby else None,
                            'rot': round(p[4], 3) if seen or lobby else 0.0, 'shown': seen or lobby,
                            'at': 'lobby' if lobby else 'city', 'held': held, **(await botlobby.bot_extra(cid)),
                            'mode': 'farm' if f is not None and getattr(f, 'off', False) else 'lobby' if held else 'world',
                            'status': botfarm.status(cid) if f is not None and getattr(f, 'off', False)
                            else botlobby.status(cid) if held else where_text(cid)})
    for cid, (place, x, y, z, rot, vx, vy, still) in list(botworld.W.pos.items()):
        if isinstance(place, tuple) and place[0] == 'city' and cid not in mine:
            out['others'].append([round(x, 1), round(y, 1), round(rot, 3), int(botworld.racer(cid)), place[1]])
    out['lobby'] = botlobby.lobby_others(mine)
    return True, json.dumps(out, separators=(',', ':'))


def start_farm(owner, cid, kind, n, job=-1, target=None):
    """A farm of the player's bot with him out of the game: out of the world, then the job in city n."""
    from . import botworld, botfarm
    pos = botworld.take(cid)                        # (n, (x, y, z, rot)) where it was drawn, or None
    f = botfarm.Farm(cid, owner, None, job, n)
    f.off, f.world = True, False
    f.kind = kind
    f.pos = pos[1] if pos and pos[0] == n else None
    botfarm.farms[cid] = f
    now = time.monotonic()
    if kind == 'ta':
        f.until = now + botfarm.TRAVEL[0] + botfarm.rnd.random() * (botfarm.TRAVEL[1] - botfarm.TRAVEL[0])
        if f.pos:                                   # in the job's city: it drives to the job's station, seen
            got = botfarm.job_places(botfarm.job_row(job))
            path = botfarm.route(n, [f.pos[:3], got[1][0]]) if got else None
            if path:
                f.samples = botfarm.drive(path, cid, 1.0)       # going there: no nitro
                f.until = f.t0 + f.samples[-1][0]
    elif kind == 'goto':
        botfarm.drive_to(f, now, target)
    else:
        botfarm.drive_to(f, now, target)
    botworld.W.where[cid] = ('farm', n)
    botfarm.ensure_loop()
    return f


def release(f):
    """The farm over: a city driver again where it stopped (or at the job's station)."""
    from . import botworld, botfarm
    from .botcity import lane_spot
    botfarm.farms.pop(f.cid, None)
    if f.kind == 'race':                                # out of its room too (as botfarm.stop)
        try:
            botfarm.leave_room(f)
        except Exception:
            pass
    from . import botlobby
    if f.kind == 'race' and f.info.get('in_dome') and botlobby.out_of_zone(f.cid, f.owner):
        return          # a race from the lobby: out of the Battle Zone's door, then by the lobby's way out to its city
    if f.info.get('lobby_online'):                      # held in the lobby's world for its race: not any more
        botlobby.free(f.cid, False)
    if f.info.get('in_dome') and botworld.W.where.get(f.cid) == 'dome':     # it never left the lobby's world
        return
    n = f.n if f.n else botworld.W.home.get(f.cid, 1)   # no city (a race from the lobby): its player's mission city,
    city = botworld.city_of(n)                          # not a random one (user 2026-12-22 19:28: "indo para o Cras")
    if city is None:
        botworld.place_city(f.cid, botworld.out_city() if hasattr(botworld, 'out_city') else 1, True)
        return
    if not f.n:
        botworld.place_city(f.cid, n, True, botworld.station_exit(n))
        return
    x, y = (f.last[0], f.last[1]) if f.last else (0.0, 0.0)
    spot = lane_spot(city, x, y, 0, 60, [], 0) or lane_spot(city, x, y, 0, 1e7, [], 0)
    botworld.place_city(f.cid, f.n, True, spot)


def adopt(session, party):
    """The player came into the game: his bots' farms are his party's now (drawn for him, his half of the rewards)."""
    from . import botfarm, botworld
    p = session.state['player']
    for b in party.bots:
        f = botfarm.farms.get(b[0])
        if f is not None and getattr(f, 'off', False) and f.owner == p.char.cid:
            f.off, f.session = False, session
            party.modes[b[0]] = ('farm', None)
            if f.info.get('in_dome') and botworld.W.where.get(b[0]) == 'dome':
                # a race of the lobby's world: held there for him now as a race asked in the lobby (drawn by the world,
                # out of the Battle Zone and back to him when stopped; user 2026-12-27 23:21)
                from . import botlobby
                botlobby.hold(b[0], f.owner)
                f.info['lobby_online'] = True


def to_off(f):
    """The player left the game while his bot farmed: it goes on alone (it earns it all)."""
    from . import botworld
    f.off, f.session = True, None
    from . import botlobby
    botlobby.free(f.cid, False)     # held in the lobby's world for its race (to_lobby_world): out of it now (user
    botworld.take(f.cid)            # 2026-12-27 08:34: Procura_noob stayed "No lobby", unseen and never called again)
    botworld.W.where[f.cid] = ('farm', f.n)


async def control(name, args):
    """botctl sim / farm / goto for a player out of the game. -> (done, reply)."""
    from . import botfarm
    what = args[0].lower()
    if what == 'sim':
        return await sim(name)
    owner, rows = await owner_of(name)
    if owner is None:
        return False, 'no_char'
    if not await world_on():
        return False, 'no_world'
    try:
        bot = int(args[2])
    except (IndexError, ValueError):
        return False, 'usage'
    if not any(b[0] == bot for b in rows):
        return False, 'not_party'
    f = botfarm.farms.get(bot)
    if f is not None and f.world:                   # the world took it for its deliveries (before botworld.W.home):
        botfarm.farms.pop(bot, None)                # his bot works on his orders
        f = None
    if f is not None and not f.off and f.owner not in bots.online_owners():
        f.off = True                                # begun with the game open, he has left it since: his to order
    mine = f is not None and getattr(f, 'off', False)
    if f is not None and not mine:
        return False, 'busy'
    from . import botlobby
    if botlobby.is_held(bot) and what in ('farm', 'goto'):
        if len(args) >= 4 and args[3] == 'stop':
            if not mine:                            # its race from the lobby goes on to the stop below (user
                return True, 'stopped'              # 2026-12-26 19:27: "nao consigo parar o meu bot de correr")
        else:
            botlobby.free(bot, False)                   # an order lets it go from the lobby (user 2026-12-15 17:00: the
                                                    # bots in the lobby "nao estao querendo fazer o que eu peco")
    if what == 'farm' and len(args) >= 4 and args[3] == 'stop':
        if not mine:
            return True, 'stopped'
        if not f.stop_after and botfarm.in_event(f):
            f.stop_after = True
            return True, 'finishing'
        release(f)
        return True, 'stopped'
    if mine:
        return False, 'busy'
    from . import botworld
    home = botfarm.story_city(await botfarm.unlocks(owner))     # his mission's city: the only one for his bots
    here = botworld.W.pos.get(bot)
    at = here[0][1] if here and isinstance(here[0], tuple) and here[0][0] == 'city' else None
    if what == 'farm' and len(args) == 5 and args[3] == 'ta' and args[4].isdigit():
        row = botfarm.job_row(int(args[4]))
        got = botfarm.job_places(row) if row else None
        if not got or botfarm.route(got[0], got[1]) is None:
            return False, 'no_job'
        lock = botfarm.job_lock(await botfarm.unlocks(owner), int(args[4]))
        if lock:                                    # not open in the player's story yet (2026-12-13)
            return False, lock
        if got[0] != home:
            return False, 'city_locked'
        botfarm.parts_soon(bot)
        start_farm(owner, bot, 'ta', got[0], int(args[4]))
        return True, 'farm'
    section = None                                  # race / raceteam [CITY] [SECTION]: the room picked (botzone)
    if what == 'farm' and len(args) in (5, 6) and args[3] in ('race', 'raceteam') and not args[-1].isdigit():
        from .botzone import section_of_key
        section = section_of_key(args[-1])
        args = args[:-1]
    if what == 'farm' and len(args) in (4, 5) and args[3] in ('race', 'raceteam', 'rush', 'huv'):
        kind, team = ('race', True) if args[3] == 'raceteam' else (args[3], False)
        n = int(args[4]) if len(args) == 5 and args[4].isdigit() else at or home
        if n != home:
            return False, 'city_locked'
        if kind == 'huv' and not await _is_omd(bot):
            return False, 'not_omd'
        pos = here[1:4] + (here[4],) if at == n else None
        if kind == 'race':
            target = botfarm.nearest(list(getattr(context.data, 'stations', {}).get(n, {}).values()), pos)
        elif kind == 'rush':
            target = botfarm.nearest(botfarm.icon_points(n, 'Rush Time Point'), pos)
        else:
            sts = list(getattr(context.data, 'stations', {}).get(n, {}).values())
            target = botfarm.rnd.choice(sts) if sts else None
        botfarm.parts_soon(bot)
        if kind == 'race' and botworld.W.where.get(bot) == 'dome':
            # in the lobby (the Driver Dome): it stays in the world and drives to the Battle Zone's door itself
            # (botcity.zone_dome, once its room is open); the countdown waits for it (user 2026-12-15 17:32: "ela
            # simplesmente sumiu e depois informou que criou a sala")
            f = botfarm.Farm(bot, owner, None, -1, n)
            f.off, f.world, f.kind = True, False, 'race'
            f.info['in_dome'] = True
            f.leg, f.t0, f.until = 'drive', time.monotonic(), time.monotonic()
            botfarm.farms[bot] = f
            botfarm.ensure_loop()
        else:
            f = start_farm(owner, bot, kind, n, target=target[:3] if target else None)
        if team:
            f.info['team'] = True
        if section:
            f.info['section'] = section
        return True, 'farm'
    if what == 'goto' and len(args) == 6:
        try:
            x, y, n = float(args[3]), float(args[4]), int(args[5])
        except ValueError:
            return False, 'usage'
        if at != n:
            return False, 'not_here'
        path = botfarm.route(n, [here[1:4], (x, y, here[3])])
        if not path:
            return False, 'no_way'
        f = start_farm(owner, bot, 'goto', n, target=(x, y, here[3]))
        if not f.samples:
            release(f)
            return False, 'no_way'
        return True, 'goto'
    if what == 'mode':
        return False, 'not_online'
    return False, 'usage'


async def _is_omd(cid):
    db = context.db
    r = await db.row("SELECT GUILDTYPE FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
    return r is not None and int(r[0] or 0) != 1
