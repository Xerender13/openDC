"""The launcher's Simular, its "Lobby" tab (user 2026-12-10: "No simular, faz o lobby. Com icones de cada loja, do bot,
saida e neo city, agora da para ver os bots dentro do lobby, pedir para ir para lobby, ir nas lojas e trocar de carro").

The lobby is the Driver Dome (area 0, botcity.dome_map: Rice's points, the shops' red pads, the ways out to the city and
the ramp down to Neo City's base). A bot told to go there becomes a bot of the world (botworld) that is *held*: it
never leaves the Dome by itself (botcity._next_point) and goes in at a station even with the Dome full. Its orders:

  botctl lobby NAME BOT go               to the lobby: from a city by its nearest station (botworld.start_trip), from
                                         the Neo City base / a mission up the time tunnel, from the player's side
                                         (he is in the Dome) where it is
  botctl lobby NAME BOT shop KEY         to a shop's red pad (SHOPS keys), in, out again; first to the lobby if not there
  botctl lobby NAME BOT car CARID        to the garage, and out of it with that car (SKID_CHARACTER_TB CURCAR: bots are
                                         never online)
  botctl lobby NAME BOT goto X Y         to that spot of the Dome's floor (within FLOOR_NEAR of its driving points; user
                                         2026-12-10: "no lobby do mapa, eu posso clicar e o bot ir no lugar"), and
                                         it stays there until the next order
  botctl lobby NAME BOT free             not held any more: with the player in the game it comes back to him
                                         (botcity: party mode 'return'); else a bot of the world again, in the Dome
  botctl lobby NAME BOT cars             its cars: carid, car type, name, grade, 1 for the car in use (TAB)

A held party bot of a player in the game is drawn by the world (botworld.tick keeps it, botcity.step skips it as a
follower) and shown in the Simular from botworld.W.pos. Orders wait in a queue (todo): shop after shop, then the car.
"""
import asyncio
import math
import time

from .. import context
from . import bots

SHOPS = {'auction': 'auction', 'dealership': 'dealership', 'battle_zone': 'battle zone', 'garage': 'garage',
         'parts_shop': 'parts shop', 'crew_center': 'crew center'}
SHOP_PT = {'auction': 'o Leilão', 'dealership': 'a Concessionária', 'battle zone': 'a Battle Zone',
           'garage': 'a Garagem', 'parts shop': 'a Loja de peças', 'crew center': 'o Crew Center'}
IN_PT = {'auction': 'No Leilão', 'dealership': 'Na Concessionária', 'battle zone': 'Na Battle Zone',
         'garage': 'Na Garagem', 'parts shop': 'Na Loja de peças', 'crew center': 'No Crew Center'}
CAR_STAY = (8.0, 14.0)          # s in the garage choosing the car
FLOOR_NEAR = 25.0               # m: a goto spot this close to one of the Dome's driving points (else not its floor)
PARKED = 1e9                    # s: a bot at its goto spot stays there (inside_until far away) until the next order


class Hold:
    __slots__ = ('cid', 'owner', 'todo', 'doing', 'inside', 'since', 'tries', 'parked', 'leaving', 'free_at', 'to_exit')

    def __init__(self, cid, owner):
        self.cid, self.owner = cid, owner
        self.todo = []              # [('shop', name) | ('car', carid)] still to do
        self.doing = None           # the order being done
        self.inside = False         # in its shop now (seen at its pad)
        self.since = time.monotonic()
        self.tries = 0
        self.parked = False         # standing at its goto spot
        self.leaving = False        # stopped in its race from the lobby: out of the Battle Zone, then let go (leave)
        self.free_at = None         # ... this long after it came out
        self.to_exit = None         # ... then, the player not in the lobby: since when it drives to a way out to the city


held = {}           # bot cid -> Hold
released = {}       # bot cid -> botworld.W.pos entry when it was let go (botcity.step: the party's 'return')


def W():
    from . import botworld
    return botworld.W


def is_held(cid):
    return cid in held


def where(cid):
    """'lobby' (in the Dome), 'going' (on its way there), or None."""
    w = W().where.get(cid)
    if w == 'dome':
        return 'lobby'
    return 'going' if cid in held else None


def status(cid):
    """The Simular's / the overlay's line for a held bot."""
    h = held.get(cid)
    if h is None:
        return ''
    w = W().where.get(cid)
    if w != 'dome':
        if isinstance(w, tuple) and w[0] == 'city':
            d = W().city.get(w[1], {}).get(cid)
            if d is not None and not isinstance(d, tuple) and getattr(d, 'wait', None) is not None:
                return 'Entrando no lobby'
            return 'Indo para o lobby (station)'
        return 'Indo para o lobby'
    if h.leaving:
        return 'Saindo da Battle Zone' if h.free_at is None else \
            'Indo para a saida do lobby' if h.to_exit is not None else 'Voltando para voce'
    if h.parked:
        return 'Parado no lugar que voce mandou'
    if h.doing is not None:
        kind, arg = h.doing[0], h.doing[1]         # ('spot', x, y) has three
        if kind == 'spot':
            return 'Indo para o lugar que voce mandou'
        if kind == 'car':
            return 'Trocando de carro' if h.inside else 'Indo para a garagem trocar de carro'
        return IN_PT.get(arg, 'Na loja') if h.inside else 'Indo para ' + SHOP_PT.get(arg, 'a loja')
    return 'No lobby'


def _pad(mp, name):
    from .botcity import rnd
    pads = mp.pads.get(name) or mp.pads.get('garage') or next(iter(mp.pads.values()))
    x, y, hd = rnd.choice(pads)
    return (name, x, y, False, hd)


def _driver_at(cid, x, y, z, rot):
    """A held Dome driver at (x, y) (the player's side / a parked spot)."""
    from .botcity import DomeDriver, dome_map, _nearest
    mp = dome_map()
    pts = mp.points
    d = DomeDriver(_nearest(pts, x, y, math.cos(rot), math.sin(rot)), pts, mp, W().level.get(cid, 1))
    d.x, d.y, d.z, d.dir, d.speed = x, y, z, rot, 0.0
    d.hold, d.cid = True, cid
    return d


def bring(cid, here=None, pos=None):
    """Into the world on its way to the lobby. here: the player's place ('dome' | ('city', n) | 'neo' | None) and pos
    (x, y, z, rot) where the party bot is drawn for him (None: a world bot already, where the world has it)."""
    from . import botworld
    from .botcity import lane_spot, DOME_TUNNEL
    w = botworld.W
    if pos is None:
        return
    botworld.take(cid)
    if here == 'dome' and w.info.get(cid):
        w.where[cid] = 'dome'
        w.dome[cid] = _driver_at(cid, *pos)
        return
    if isinstance(here, tuple) and here[0] == 'city':
        city = botworld.city_of(here[1])
        spot = lane_spot(city, pos[0], pos[1], 0, 40, [], 0) if city is not None else None
        if spot:
            botworld.place_city(cid, here[1], True, spot)
            return
    botworld.enter_dome(cid, DOME_TUNNEL if here == 'neo' else None)


def hold(cid, owner):
    h = held.get(cid)
    if h is None:
        h = held[cid] = Hold(cid, owner)
    W().hold.add(cid)
    d = W().dome.get(cid)
    if d is not None and not isinstance(d, tuple):
        d.hold = True
    released.pop(cid, None)
    return h


def free(cid, online):
    """Not held any more. online: the owner is in the game (his party's bot comes back to him: botcity.step)."""
    from . import botworld
    h = held.pop(cid, None)
    W().hold.discard(cid)
    d = W().dome.get(cid)
    if d is not None and not isinstance(d, tuple):
        d.hold = False
    if h is None:
        return False
    if online:
        released[cid] = W().pos.get(cid)
        botworld.take(cid)
    return True


LEAVE_DRIVE = (0.0, 0.0)    # s in the lobby after coming out of the Battle Zone (leave), then let go: none (user
                            # 2026-12-28 17:39: "pode tirar esse de cacar um rumo e so fazer trajeto para o corredor")


def leave(cid):
    """A race from the lobby stopped (botfarm.stop; user 2026-12-27 08:14: "eles volta para cidade. Primeiro, eles
    volta do lobby no battel zone ae eles caca um rumo"): it comes out of the Battle Zone's door into the lobby (the
    world: botcity.zone_dome lets it out once it is in no room), drives a while (LEAVE_DRIVE), then it is let go
    (free: with the player in the game back to him, else a bot of the world). -> False if it is not in the lobby."""
    h = held.get(cid)
    if h is None or W().where.get(cid) != 'dome':
        return False
    h.todo, h.doing, h.inside, h.parked = [], None, False, False
    h.leaving, h.free_at = True, None
    return True


EXIT_MAX = 90.0                 # s at most on its way to the lobby's way out (leave_step), then let go anyway


def owner_place(owner):
    """Where the bot's player is: 'dome' (the lobby), ('city', n), 'away' (in the game elsewhere), None (not in it);
    and his (x, y) there or None."""
    from .login import sessions
    from .botcity import DOME_AREA
    from ..city_traffic import area_city
    from . import botworld
    s = next((s for s in list(sessions.values())
              if s.state.get('player') and s.state['player'].char.cid == owner), None)
    if s is None:
        return None, None
    try:
        from .botctl import _area_sessions
        cars = [(a, a.state['car']) for a in _area_sessions(s)]
    except Exception:
        cars = []
    for a, c in cars:
        area = getattr(c, 'area', None)
        at = botworld.W.players.get(id(a))
        xy = (at[1], at[2]) if at and at[0] == area else None
        if area == DOME_AREA:
            return 'dome', xy
        if area is not None and area >= 4 and area_city(area) in botworld.CITIES:
            return ('city', area_city(area)), xy
    return 'away', None


def owner_area(owner):
    """'dome' when the bot's player is in the lobby, 'away' / ('city', n) when he is in the game elsewhere, None when
    he is not in it."""
    return owner_place(owner)[0]


def city_entry(n, xy=None):
    """A station of city n (the nearest to xy) as a drawn position (('city', n), x, y, z, rot), or None."""
    from . import botworld
    from .botcity import lane_at
    st = [s for s in botworld.stations(n).values() if s]
    if not st:
        return None
    lane, pos, sxy = min(st, key=lambda s: (s[2][0] - xy[0]) ** 2 + (s[2][1] - xy[1]) ** 2) if xy else st[0]
    x, y, z, rot = lane_at(lane, pos)
    return (('city', n), x, y, z, rot)


def leave_step(cid, h, d, now):
    """After its drive in the lobby (leave): with the player in the lobby it goes back to him there; else it drives to
    the nearest way out to the city first (user 2026-12-27 08:17: "se eles voltar para cidade, eles vao para saida do
    lobby para entrar na cidade") and is let go there (with the player in the game: back to him in his city, botcity
    'return'; else botworld.leave_dome takes it to a city)."""
    where = owner_area(h.owner)
    if where == 'dome':
        free(cid, True)
        return
    if h.to_exit is None:
        from .botcity import DOME_EXITS
        x, y = min(DOME_EXITS, key=lambda p: (p[0] - d.x) ** 2 + (p[1] - d.y) ** 2)
        d.place = ('city', x, y, True, None)
        d.go, d.lined, d.arrive_at, d.inside_until = False, False, None, None
        h.to_exit = now
        return
    if d.inside_until is not None or now - h.to_exit >= EXIT_MAX:     # at the way out (or no way there): gone
        out_to_player(cid, h.owner)


def out_of_zone(cid, owner):
    """A race from the lobby stopped with the game closed (botoff.release; user 2026-12-27 08:34: "pedir para eles sai
    da corrida. Mas nao apareceu no battel zone do lobby, e nem na cidade"): the bot comes out of the Battle Zone's door
    into the lobby (a held Dome driver at its pad, just out), then leaves as after a stop (leave: a drive in the lobby,
    the way out, botworld.leave_dome to its player's mission city). -> False when it cannot (not a bot of the world)."""
    from . import botworld
    from .botcity import dome_map, rnd
    w = botworld.W
    if not w.info.get(cid):
        return False
    mp = dome_map()
    pads = mp.pads.get('battle zone')
    if not pads or not mp.points:
        return False
    x, y, hd = rnd.choice(pads)
    near = min(mp.points, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)
    botworld.take(cid)
    rot = hd if hd is not None else 0.0
    d = _driver_at(cid, x, y, near[2], rot)
    w.where[cid], w.dome[cid] = 'dome', d
    hold(cid, owner)
    leave(cid)
    return True


def out_to_player(cid, owner):
    """Let go at the lobby's way out. The player in a city: it comes into his city by its station nearest him and
    drives to him from there (botcity: 'return' from a position of his area; user 2026-12-27 19:09: "Na cidade, eles
    tambem teleporta"); elsewhere in the game: back to him (botcity); not in the game: a bot of the world (False)."""
    where, xy = owner_place(owner)
    if where is None:
        free(cid, False)
        return False
    free(cid, True)
    if isinstance(where, tuple):
        at = city_entry(where[1], xy)
        if at is not None:
            released[cid] = at
    return True


def at_way_out(cid):
    """botworld: a held bot at the lobby's way out (leave_step) is let go there. -> True when botworld is to take it
    out to a city itself (its player not in the game), False when it went back to its player (free, online)."""
    h = held.get(cid)
    if h is None or h.to_exit is None:
        return False                                # a held bot never leaves by itself
    return not out_to_player(cid, h.owner)


def tick(now):
    """botworld.tick, every TICK: the held bots on their way and their orders."""
    from . import botworld
    from .botcity import dome_map, DOME_TUNNEL
    w = botworld.W
    for cid, h in list(held.items()):
        place = w.where.get(cid)
        if place == 'dome':
            d = w.dome.get(cid)
            if d is None:
                continue
            if isinstance(d, tuple):                    # parked: it drives off
                d = w.dome[cid] = _driver_at(cid, *d)
            d.hold = True
            if h.leaving:                               # stopped in its race (leave): out of the door, a while in the
                if h.to_exit is None and (d.zone or d.inside_until is not None):    # lobby, then let go
                    continue
                if h.free_at is None:
                    h.free_at = now + LEAVE_DRIVE[0] + (LEAVE_DRIVE[1] - LEAVE_DRIVE[0]) * botworld.rnd.random()
                elif now >= h.free_at:
                    leave_step(cid, h, d, now)
                continue
            if d.zone:
                continue
            if h.parked and h.todo:                     # at its spot: off to the next order
                d.inside_until, h.parked = now, False
            if h.doing is None and h.todo and d.place is None and d.inside_until is None:
                h.doing, h.inside, h.tries = h.todo.pop(0), False, 0
            if h.doing is None:
                continue
            name = 'garage' if h.doing[0] == 'car' else 'spot' if h.doing[0] == 'spot' else h.doing[1]
            if h.doing[0] == 'spot' and d.inside_until is not None and d.at_shop:   # there: it stays
                d.inside_until = now + PARKED
                h.doing, h.inside, h.parked = None, False, True
                continue
            if d.inside_until is not None and d.at_shop:
                if not h.inside and h.doing[0] == 'car':
                    d.inside_until = now + CAR_STAY[0] + (CAR_STAY[1] - CAR_STAY[0]) * botworld.rnd.random()
                h.inside = True
            elif h.inside and d.inside_until is None:   # out of its shop: that order done
                if h.doing[0] == 'car':
                    try:
                        asyncio.get_running_loop().create_task(swap_car(cid, h.doing[1]))
                    except RuntimeError:
                        pass
                h.doing, h.inside = None, False
            elif d.place is None or d.place[0] != name:  # on its way: its shop's pad (again, if the way was lost)
                if d.inside_until is None:
                    d.place = ('spot', h.doing[1], h.doing[2], False, None) if name == 'spot' else _pad(dome_map(), name)
                    d.go, d.lined, d.arrive_at = False, False, None
                    h.tries += 1
                    if h.tries > 20:                    # no way there: given up
                        h.doing = None
        elif isinstance(place, tuple) and place[0] == 'city':
            n = place[1]
            d = w.city[n].get(cid)
            if d is None:
                continue
            if isinstance(d, tuple):
                from .botcity import lane_spot
                city = botworld.city_of(n)
                spot = lane_spot(city, d[0], d[1], 0, 40, [], 0) if city is not None else None
                if not spot:
                    del w.city[n][cid]
                    botworld.enter_dome(cid)
                    continue
                botworld.place_city(cid, n, True, spot)
                d = w.city[n][cid]
            if not getattr(d, 'trip', None) and not botworld.start_trip(cid, n, d):
                del w.city[n][cid]                      # no way to a station: in by the lobby's way in
                botworld.enter_dome(cid)
        elif place == 'neo':
            w.neo.pop(cid, None)
            botworld.enter_dome(cid, DOME_TUNNEL)
        elif place == 'mission':
            w.mission.pop(cid, None)
            botworld.enter_dome(cid, DOME_TUNNEL)


async def swap_car(cid, carid):
    """The held bot's car in use becomes carid (out of the garage with it)."""
    from . import botworld
    db = context.db
    r = await db.row("SELECT CARTYPE, COLOR, NUPGRADE FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s",
                     (db.server_id, cid, carid))
    if not r:
        return False
    # the change and a read back on one connection (user 2026-12-10 11:33: David came out of the garage, the log said
    # car 2, and the launcher still showed his old car in use: the read back says what the table holds now)
    def change(cur):
        cur.execute("UPDATE SKID_CHARACTER_TB SET CURCAR=%s WHERE SERVERID=%s AND CID=%s", (carid, db.server_id, cid))
        n = cur.rowcount
        cur.execute("SELECT CURCAR FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
        got = cur.fetchone()
        return n, int(got[0]) if got and got[0] is not None else None
    changed, now_cur = await db.transaction(change)
    print(f'bot lobby: bot {cid} CURCAR -> {carid}: {changed} row(s) changed, the table holds {now_cur}', flush=True)
    if now_cur != carid:
        return False
    w = botworld.W
    w.car_id[cid] = carid                           # known: no party errand for it (botworld.car_in_use)
    w.info[cid] = (bots.serial_of(cid), int(r[0]), int(r[1] or 0))
    w.grade[cid] = max(1, int(r[2] or 1))
    try:
        from .botfarm import parts_soon
        parts_soon(cid)
    except Exception:
        pass
    print(f'bot lobby: bot {cid} came out of the garage with its car {carid} (type {int(r[0])})', flush=True)
    return True


async def control(session, owner, rows, bot, args, here=None, pos=None):
    """botctl lobby NAME BOT what [arg] -> (done, reply). session: the owner's game session (None: out of the game);
    here / pos: where the party bot is drawn for him (botctl)."""
    from . import botfarm, botworld
    what = args[0] if args else ''
    if what == 'cars':
        from .botctl import garage
        return True, '\n'.join('\t'.join(str(int(x) if isinstance(x, bool) else x) for x in c) for c in await garage(bot))
    if what == 'free':
        return True, 'free' if free(bot, session is not None) else 'not_held'
    if what not in ('go', 'shop', 'car', 'goto'):
        return False, 'usage'
    if botfarm.busy(bot):
        return False, 'busy'
    order = None
    if what == 'shop':
        key = args[1] if len(args) > 1 else ''
        if key not in SHOPS:
            return False, 'no_shop'
        order = ('shop', SHOPS[key])
    if what == 'car':
        if len(args) < 2 or not args[1].isdigit():
            return False, 'usage'
        from .botctl import garage
        car = next((c for c in await garage(bot) if c[0] == int(args[1])), None)
        if car is None:
            return False, 'no_car'
        if car[4]:
            return False, 'car_current'
        order = ('car', int(args[1]))
    if what == 'goto':
        try:
            x, y = float(args[1]), float(args[2])
        except (IndexError, ValueError):
            return False, 'usage'
        from .botcity import dome_map
        if not any((p[0] - x) ** 2 + (p[1] - y) ** 2 < FLOOR_NEAR ** 2 for p in dome_map().points):
            return False, 'no_floor'
        order = ('spot', x, y)
    was = bot in held
    if not was:
        if session is not None:                     # the party bot next to the player: into the world there
            bring(bot, here, pos)
        elif botworld.W.where.get(bot) is None:
            botworld.enter_dome(bot)
    h = hold(bot, owner)
    if order is not None:
        if order[0] == 'car':
            h.todo = [o for o in h.todo if o[0] != 'car' and o != ('shop', 'garage')]
            if h.doing == ('shop', 'garage') or h.doing is not None and h.doing[0] == 'car':
                h.doing, order = order, None            # already on its way to (or in) the garage: this car there
        if order is not None and order[0] == 'spot':                      # a new spot replaces the old one (and the way to it)
            h.todo = [o for o in h.todo if o[0] != 'spot']
            if h.doing is not None and h.doing[0] == 'spot':
                h.doing = None
                d = W().dome.get(bot)
                if d is not None and not isinstance(d, tuple) and d.place is not None and d.place[0] == 'spot':
                    d.place, d.go = None, False
        if order is not None:
            h.todo.append(order)
    if session is not None:
        from .botchat import say
        name = next((b[1] for b in rows if b[0] == bot), 'Bot')
        if order is None and what == 'car':
            say(session, 'party', name, 'Vou sair da garagem com esse carro!')
        elif order is None:
            say(session, 'party', name, 'To indo para o lobby!' if where(bot) != 'lobby' else 'Ja to no lobby!')
        elif order[0] == 'car':
            say(session, 'party', name, 'Vou na garagem trocar de carro!')
        elif order[0] == 'spot':
            say(session, 'party', name, 'Beleza, to indo ai!')
        else:
            say(session, 'party', name, 'Vou dar uma passada n' + SHOP_PT.get(order[1], 'a loja') + '!')
        session.log.note(f'botctl: bot {bot} lobby {" ".join(args)}')
    return True, what if what in ('car', 'goto', 'shop') else 'lobby'


_accounts = {}      # bot cid -> its account (MEMBERID '_bot<n>'): the Mapa opens its garage window with it


async def bot_extra(cid):
    """{'car': 'Name V3', 'account': '_bot12'} of a bot for the Mapa (its car in use as the world has it)."""
    out = {}
    try:
        from .botctl import _car_name
        info = W().info.get(cid)
        if info and info[1]:
            out['car'] = f'{_car_name(info[1])} V{W().grade.get(cid, 1)}'
        if cid not in _accounts:
            db = context.db
            r = await db.row("SELECT MEMBERID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
            _accounts[cid] = str(r[0]) if r else ''
        out['account'] = _accounts[cid]
    except Exception:
        pass
    return out


def lobby_others(mine):
    """[x, y, rot] of the world's bots in the Dome (not the player's)."""
    return [[round(p[1], 1), round(p[2], 1), round(p[4], 3)] for cid, p in list(W().pos.items())
            if p[0] == 'dome' and cid not in mine]


MINIMAP_HALF = 400.0     # m: the client's lobby minimap (gameui "_parking.dds", 1024 x 1024) covers x, y -400..400
                        # (its centre the Dome's (0, 0), north up: 1.28 px a metre; matched to the shops' pads and
                        # the ways out, 2026-12-10)


def map_lines():
    """botctl map 0: the Driver Dome for the Mapa (the launcher draws the client's own lobby minimap under it; user
    2026-12-10: "o minimap e do mapa do cliente do lobby. Nao precisa fazer as ruas que o bots andam").
      'B x0 y0 x1 y1'            bounds: the minimap's square
      'H key x y'                a shop (its pads' middle; keys as SHOPS)
      'X x y'                    a way out to the city
      'N x y'                    the ramp down to Neo City's base"""
    from .botcity import dome_map, DOME_EXITS, DOME_WAYS
    mp = dome_map()
    h = MINIMAP_HALF
    lines = [f'B {-h:.0f} {-h:.0f} {h:.0f} {h:.0f}']
    keys = {v: k for k, v in SHOPS.items()}
    for name, pads in mp.pads.items():
        x = sum(p[0] for p in pads) / len(pads)
        y = sum(p[1] for p in pads) / len(pads)
        lines.append(f'H {keys.get(name, name.replace(" ", "_"))} {x:.1f} {y:.1f}')
    for x, y in DOME_EXITS:
        lines.append(f'X {x:.1f} {y:.1f}')
    for k, x, y in DOME_WAYS:
        if k == 'neo':
            lines.append(f'N {x:.1f} {y:.1f}')
    return True, '\n'.join(lines)
