"""Bots step 6: bots driving in the city and the Driver Dome (from the Enhanced Rice CityBots.cs), local only, 2016
client only (its XiCarMove layout), off with the bots or with emulator.ini [bots] city = 0.

What the player's client gets, on its area connection, as other players' cars (area.py): 0x221 MoveVehicleExt
(XiCarMove 0x3a + XiCarState 0x32 + u32 IP + u16 port, both 0); a bot going out of view gets 0x226 RemoveVehicle with
its last XiCarMove (away_frame), 0x23e
ResponseCar to the client's 0x23d RequestCar for a bot serial (area.request_car asks bot_move_for). The bot's
XiCarMove is the player's own last move with (2016 offsets, Rice BotMove): u16 serial @0 (the bot's
serial: bots.serial_of, the one of the party window), u16 car age @2 ([bots] car_age 0 as Rice's BotCarAge; with the
player's own 1 the parked bots copied the player's steering and nitro, user 2026-12-05), u16 0 @4 (a player's car, not
an object), u16 car type @6 (the bot's current car), u32 colour @8 and tint @0xc (bot_paint: a drift shop RGB paint
and window tint per bot), u32 time @0x14 (bot_clock:
the player's move time run on by the real time), position @0x18 (x, y, z, rotation), velocity @0x28 (4 floats); its XiCarState @0x3a: the
commands part (@0..@0x27) zero for the parked and driving bots (with the player's "driving straight" state the
driving ones fired nitro, smoke and brake lights with the player, user 2026-12-05), a party bot's the player's own of
the moment it replays (gliding: the player's driving-straight one); the health part (@0x28..) the player's (Rice: with the whole state zero, the parked bots
turned their wheels and fired nitro with the player's car, user 2026-12-05). The
client then asks the bot's name, crew and face with 0x321 (misc.player_info_req -> bots.player_info_bot) and its
nameplate license comes with it (0x326: Rookie 7000; without a license the minimap logged "idx error -7000", Rice).
Rotation = the world angle atan2(dy, dx) of the direction (Rice's CityBotHeadingMode 0).

Where: botworld.py keeps every bot in one place for the whole run (the Driver Dome, a city, Neo City) and moves them
(a loop every 0.1 s); this module's loop per area connection draws the bots of the player's area within VIEW 300 m,
and the player's party bots.
- Driver Dome (area 0): drivers (Rice DomeMove): point to point along the Rice project's Driver Dome points
  (dcemu/data/dome_points.json: 1115 places its author drove through, in that order; x, y, z, rotation) at 15-35.7 m/s
  (slower in the turns, braking behind the player), now and then another way; at each point 12 % off to a shop
  (auction, dealership, battle zone, garage, parts shop, crew center): into one of its red pads (DOME_PADS), 3 s
  there, then 5-15 s standing in it; [bots] dome_leave / 1000 out by one of Rice's 4 ways out (botworld: to a city or
  Neo City). Parked ones at random points, 10 m apart, turned one way or the other along the drive.
- A city with lanes (areas 4+, Moon Palace / Koinonia / Cras / Oros: city_traffic's .tcs lanes): drivers at 30-60
  km/h (a lane's end: straight across the intersection to one of its out lanes, at random, or the next lane of its
  route to a station; a dead end: on again on a lane near where it is), parked ones on a lane along its direction.
  Taipei (path traffic) and the Undercity / Neo City: none.
- The bot party (bots.party_of) follows the player in every area (as Rice; user 2026-12-05): moving, bot n replays the
  player's own move (position, rotation, velocity and its XiCarState: steering, smoke, lights) of n x 1 s ago, a line on the player's path (it waits where it is
  while that point is still within n x 4 m of the player); stopped, they drive (20 m/s) to the formation: 7 m behind,
  3 m left and right, and 14 m behind. Between the two they glide at 20 m/s. They are left out of the parked and
  driving bots. A bot behind its point catches up at the player's speed + 35 m/s (60 m away: put there).
A bot that is in the party is never shown twice (botworld leaves party bots out of what it draws).

Drift shop looks on the bots' cars: bot_visuals (in their XiPlayerInfo, bots.player_info_bot).

Not done (Rice has them): bots chasing HUVs with the party, the Rush and the Undercity, what they do in the shops,
bots learning new Driver Dome points, crews' parts of a city, their stickers.
"""
import asyncio
import json
import math
import os
import random
import struct
import time

from ...handlers import on_open
from ...wire import Frame
from .. import context
from . import bots

TICK = 0.1                       # seconds: the client sends its own moves ~10 a second; 0.25 was choppy
VIEW = 300.0                    # metres (area.MOVE_RANGE)
MOVE, STATE = 0x3a, 0x32        # 2016 XiCarMove, XiCarState
BOOST_BITS = 0x06               # XiCarState byte 0: the booster (0x02; 0x04 with it: 0x17 seen) *(read from the log)*
STATE_HP = 0x28                 # XiCarState: commands / effects before, the car's health from here (Rice)
POS = 0x18
DOME_AREA = 0
# the party bots as their owners' views draw them (step): cid -> (area, x, y, z, rot, vx, vy, monotonic time, owner's
# area session id); the other players in that area are sent them too. Dropped SHARED_KEEP s after the last update.
SHARED = {}
SHARED_KEEP = 1.0
FOLLOW = ((7.0, -3.0), (7.0, 3.0), (14.0, 0.0))     # stopped: (metres behind, metres to the left) of party bots 1-3
# the stopped party's formations (user 2026-12-06: the overlay's formation button; botctl formation)
FORMATIONS = {
    'padrao': FOLLOW,                                               # two side by side behind, one behind them
    'fila': ((7.0, 0.0), (14.0, 0.0), (21.0, 0.0)),                 # in a line behind
    'lado': ((0.0, -4.5), (0.0, 4.5), (0.0, -9.0)),                 # abreast with the player
    'escolta': ((0.0, -5.0), (0.0, 5.0), (9.0, 0.0)),               # one on each side, one behind
    'diagonal': ((6.0, -4.0), (12.0, -8.0), (18.0, -12.0)),         # staggered back to one side
}
DELAY = 1.0                     # moving: bot n replays the player's own move of n x DELAY seconds ago (user, Rice)
MIN_GAP = 4.0                   # ... once that point is n x MIN_GAP metres from the player (else it waits)
GLIDE = 20.0                    # m/s: between the replay and the formation spot (moving: the player's speed + 15)
SNAP = 60.0                     # metres: farther, a party bot is put on its spot at once
REPLAY_KEEP = 5.0               # seconds of the player's moves kept
UNIT = 100 / 3.6                # metres per lane position unit (tcs.UNIT)
rnd = random.Random()
_dome = None
_neo = None


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def on():
    from ..version import is_2016
    return bots.enabled() and bool(setting('city', 1)) and is_2016()


def dome_points():
    global _dome
    if _dome is None:
        try:
            with open(os.path.join(os.path.dirname(bots.__file__), '..', '..', 'data', 'dome_points.json'),
                      encoding='utf-8') as f:
                _dome = [p for p in json.load(f) if len(p) >= 4]
        except (OSError, ValueError):
            _dome = []
    return _dome


def heading(dx, dy):
    return math.atan2(dy, dx)


class Driver:
    __slots__ = ('lane', 'pos', 'speed', 'gap', 'route', 'trip', 'vmax', 'acc', 'wait', 'leg', 'cruise')

    def __init__(self, lane, pos, speed):
        self.lane, self.pos, self.speed, self.gap = lane, pos, speed, None
        self.route = []             # lane ids to take next (botworld: on its way to a station), else random turns
        self.trip = None            # (lane, pos, (x, y)) of the station it drives to (botworld.start_trip)
        self.vmax, self.acc = speed, 4.0
        self.wait = None            # at the station: going in at this time
        self.leg = None             # off the lane into the station's area (botworld.station_leg), then the wait
        self.cruise = None          # the speed it cruises at when the way is free (botworld.keep_distance)


def lane_len(lane):
    """A lane's drivable length in position units: its points' (the .tcs end can be up to one unit past them)."""
    return min(lane.end, (len(lane.points) - 1) * (lane.delta or 1.0))


def lane_at(lane, pos):
    """(x, y, z, direction) at a lane position (its points are delta apart, x y z)."""
    pts = lane.points
    f = max(pos, 0.0) / (lane.delta or 1.0)
    k = max(0, min(int(f), len(pts) - 2))
    f = min(max(f - k, 0.0), 1.0)
    a, b = pts[k], pts[k + 1]
    z = (a[2] + (b[2] - a[2]) * f) if len(a) > 2 and len(b) > 2 else 0.0
    return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, z, heading(b[0] - a[0], b[1] - a[1])


def lane_spot(city, x0, y0, lo, hi, used, gap=12.0):
    """A random point on a forward lane lo..hi metres from (x0, y0), gap metres from the used ones -> (lane, pos)."""
    for _ in range(400):
        lane = city.random_lane(rnd) if hasattr(city, 'random_lane') else rnd.choice(city.spawn)   # by length
        if len(lane.points) < 2:
            continue
        pos = rnd.random() * lane_len(lane)
        x, y, _, _ = lane_at(lane, pos)
        d2 = (x - x0) ** 2 + (y - y0) ** 2
        if lo * lo <= d2 <= hi * hi and all((x - u[0]) ** 2 + (y - u[1]) ** 2 > gap * gap for u in used):
            used.append((x, y))
            return lane, pos
    return None


# ---- the Driver Dome: bots driving the Rice project's points, to the shops, the Battle Zone and out to the city ----
# Rice CityBots.cs DomeShops / DomeExits (markers of the client's parkinglot_a.nif and the ways out to the city)
DOME_SHOPS = (('auction', 0.2, -129.2), ('dealership', -12.9, 117.1), ('battle zone', 107.6, 59.6),
              ('garage', -89.7, -44.5), ('parts shop', -89.1, 48.0), ('crew center', 94.5, -54.9))
DOME_EXITS = ((-316.1, -0.5), (311.2, -1.0), (-161.7, 274.5), (162.4, -187.2))
# The shops' red door pads (user 2026-12-06: the bots must stop inside the red areas): the client's
# World/parkinglot.agt parkinglot_fx.nif, NiTriStrips "auction", "autoshop", "battle", "garage", "parts" (texture
# cylinder_red.dds; world = node translation + rotation x vertex) and "teamcenter" (a 6.5 m circle). The Rice points
# above are those nodes' origins, at a pad's edge or corner. Per pad: centre x, y and the heading of a car standing in
# it facing the door (the pad's short side, towards the building: the middle of the shop's pads). Auction: 6 pads 9.3
# x 4.7 m round a hexagon; garage: 3 pads 15 x 4.7 m (one per row of Accel / Speed / Crash bays); parts, dealership,
# Battle Zone: 2 pads 8-9.6 x 4.7 m on both sides of the building.
DOME_PADS = {
    'auction': ((-14.5, -124.4, 1.06), (0.0, -129.5, 1.57), (14.5, -124.3, 2.08), (14.4, -103.8, -2.10),
                (-0.1, -98.8, -1.57), (-14.5, -104.0, -1.05)),
    'dealership': ((12.3, 103.7, 1.58), (-12.5, 117.2, -1.57)),
    'battle zone': ((82.6, 46.9, 0.53), (108.9, 62.1, -2.61)),
    'garage': ((-117.9, -42.9, -1.05), (-111.2, -76.7, 0.52), (-86.0, -50.9, -2.62)),
    'parts shop': ((-87.7, 50.5, 2.62), (-105.8, 60.8, -0.52)),
    'crew center': ((94.5, -54.9, None),),
}
# The Neo City base ("Base ROAD", the Dome's floor B1; area 1 for the 2016 client: the user drove down the Dome's ramp
# at (2, -355, -14) at 07:56 on 2026-12-06 and came out at (81, -44) in area 1): its red pads from parkinglot.agt
# b1_parkinglot_fx.nif (same reading as DOME_PADS; its "teamcenter" circle at (101.4, -58.9) is the time tunnel up to
# the Dome: the user left by it at 07:57:44 and came out at (-241, -139) in area 0). Its ways out: the two gates of
# b1_parkinglot_a.nif "area_neo" at x = -300 and +300 (to Neo City's missions) and the time tunnel.
NEO_PADS = {
    'auction': ((-14.4, -110.3, -1.05), (0.0, -105.5, -1.57), (14.4, -110.3, -2.10), (14.4, -130.9, 2.10),
                (0.0, -135.8, 1.57), (-14.5, -131.0, 1.05)),
    'dealership': ((-11.3, 126.6, -1.57), (13.0, 113.2, 1.57)),
    'battle zone': ((102.6, 87.2, -1.57), (127.9, 73.0, -2.61), (127.9, 44.0, 2.61), (77.3, 44.0, 0.53),
                    (77.3, 73.2, -0.53), (102.6, 29.3, 1.57)),
    'garage': ((-84.7, -50.5, -2.62), (-116.4, -42.5, -1.05), (-109.7, -76.1, 0.52)),
    'parts shop': ((-91.5, 46.2, 2.36), (-113.2, 67.9, -0.79)),
}
# ways out per map: (kind, x, y). The Dome: Rice's 4 ways to the city and the ramp down to the base (B1); the base:
# its 2 mission gates and the time tunnel
DOME_WAYS = tuple(('city', x, y) for x, y in DOME_EXITS) + (('neo', 2.0, -340.0),)
NEO_WAYS = (('mission', -300.0, 0.0), ('mission', 300.0, 0.0), ('tunnel', 101.4, -58.9))
DOME_TUNNEL = (-241.0, -139.0)  # where the time tunnel from the base comes out in the Dome
NEO_SPAWN = (81.0, -44.0)       # where the ramp from the Dome comes out in the base
LINE_UP = 9.0                   # metres before a pad (on the open side) where a bot lines up with its door
PAD_STOP = 1.0                  # metres from a pad's centre where it stops
SHOP_CHANCE, EXIT_CHANCE = 0.12, 0.03       # at each point of the way: off to a shop / out to the city (Rice)
SHOP_WAIT, SHOP_STAY, EXIT_STAY = 3.0, (5.0, 15.0), (60.0, 300.0)


class DomeMap:
    """A floor the bots drive like the Driver Dome: its points, shops' pads and ways out."""
    def __init__(self, name, points, pads, ways):
        self.name, self.points, self.pads, self.ways = name, points, pads, ways


_maps = {}


def dome_map():
    if 'dome' not in _maps:
        _maps['dome'] = DomeMap('dome', dome_points(), DOME_PADS, DOME_WAYS)
    return _maps['dome']


def neo_points():
    global _neo
    if _neo is None:
        try:
            with open(os.path.join(os.path.dirname(bots.__file__), '..', '..', 'data', 'neo_dome_points.json'),
                      encoding='utf-8') as f:
                _neo = [p for p in json.load(f) if len(p) >= 4]
        except (OSError, ValueError):
            _neo = []
    return _neo


def neo_map():
    """The Neo City base: Rice's neo_dome_points.default.json (1409 places its author drove through)."""
    if 'neo' not in _maps:
        _maps['neo'] = DomeMap('neo', neo_points(), NEO_PADS, NEO_WAYS)
    return _maps['neo']


class DomeDriver:
    __slots__ = ('target', 'step', 'x', 'y', 'z', 'dir', 'speed', 'max', 'place', 'go', 'inside_until', 'arrive_at',
                 'at_shop', 'recent', 'lined', 'zone', 'map', 'level', 'hold', 'cid', 'errand', 'errand_on')

    def __init__(self, k, pts, mp=None, level=1):
        self.map = mp or dome_map()
        self.level = level
        self.target, self.step = k, rnd.choice((1, -1))
        p = pts[k]
        self.x, self.y, self.z = p[0], p[1], p[2]
        nxt = pts[min(len(pts) - 1, k + 1)] if self.step > 0 else pts[max(0, k - 1)]
        self.dir = heading(nxt[0] - p[0], nxt[1] - p[1]) if nxt is not p else p[3]
        self.speed, self.max = 0.0, 15 + rnd.random() * 20.7          # 15 .. 35.7 m/s (80 mph)
        self.place = None                   # (name, x, y, is exit) it is going to
        self.go = False                     # near it: straight to the door
        self.inside_until = None            # in the shop (seen at its door) / out in the city (not seen) until
        self.arrive_at = None
        self.at_shop = False
        self.recent = []
        self.lined = False                  # lined up with its pad's door (the last straight bit)
        self.zone = False                   # inside the Battle Zone for a room / a race (botzone.py)
        self.hold = False                   # held in the Dome by the Simular's lobby orders (botlobby): never leaves
        self.cid = None                     # the bot (botworld): its shop plans (botshop)
        self.errand = None                  # the botshop plan it drives to its shop for
        self.errand_on = False              # ... done (it is in the shop)


def _toward(d, pts, gx, gy):
    """The next point of the way that brings d nearer to (gx, gy); -1 = near (straight there); -2 = no way."""
    cur = pts[d.target]
    cd = (cur[0] - gx) ** 2 + (cur[1] - gy) ** 2
    if cd < 30 * 30:
        return -1
    best, bs = -2, cd
    for k, q in enumerate(pts):
        if k == d.target or k in d.recent or (q[0] - cur[0]) ** 2 + (q[1] - cur[1]) ** 2 > 40 * 40:
            continue
        sd = (q[0] - gx) ** 2 + (q[1] - gy) ** 2
        if sd < bs:
            best, bs = k, sd
    if best == -2 and cd < 90 * 90:         # no point nearer: straight on from the nearest one (the ways out at
        return -1                           # (-316, 0) and (311, -1) are 66 and 48 m from the Dome's points)
    return best


def neo_chance():
    """How likely a Dome bot above level 40 takes the ramp down to Neo City's base: [bots] neo_chance %, doubled
    while the base has fewer than half its neo_bots (botworld)."""
    base = int(setting('neo_chance', 35)) / 100
    try:
        from . import botworld
        if len(botworld.W.neo) < int(setting('neo_bots', 20)) / 2:
            base *= 2
    except Exception:
        pass
    return min(0.9, base)


def _next_point(d, pts):
    cur = pts[d.target]
    if d.place is None:
        r = rnd.random()
        leave = int(setting('dome_leave', 5)) / 1000     # botworld: out for good (to a city / Neo City), so rarer
        mp = d.map
        if d.hold:                          # botlobby: no way out, no shop of its own (only the ones it is sent to)
            pass
        elif r < leave:
            if mp.name == 'dome':           # the base (B1) only above level 40 (neo_chance %), else the city
                kind = 'neo' if d.level > 40 and rnd.random() < neo_chance() else 'city'
            else:                           # the base: a mission (70 %) or the time tunnel up to the Dome
                kind = 'tunnel' if rnd.random() < 0.3 else 'mission'
            k, x, y = rnd.choice([w for w in mp.ways if w[0] == kind] or mp.ways)
            d.place = (k, x, y, True, None)
        elif r < leave + SHOP_CHANCE and d.errand is None:
            # only to do something there (botshop; user 2026-12-11: "eles vao na loja somente fazer isso, nao apenas
            # verificar e sair"): no shop at random any more
            from . import botshop
            got = botshop.take(d)
            if got is not None:
                x, y, hd = rnd.choice(mp.pads[got[0]])
                d.place, d.errand, d.errand_on = (got[0], x, y, False, hd), got, False
    if d.place is not None:
        k = _toward(d, pts, d.place[1], d.place[2])
        if k == -1:
            d.go = True
            return d.target
        if k >= 0:
            return k
        d.place = None                      # no known way there
    n = d.target + d.step
    wander = rnd.random() < 0.25
    if not wander and 0 <= n < len(pts) and n not in d.recent:
        q = pts[n]
        if (q[0] - cur[0]) ** 2 + (q[1] - cur[1]) ** 2 < 35 * 35:
            return n
    fx, fy = math.cos(d.dir), math.sin(d.dir)
    best, bd = -1, float('inf')
    for k, q in enumerate(pts):
        if k == d.target or k in d.recent:
            continue
        dx, dy = q[0] - cur[0], q[1] - cur[1]
        dd = dx * dx + dy * dy
        if dd > 40 * 40 or dd < 1:
            continue
        ahead = (dx * fx + dy * fy) / math.sqrt(dd)
        if ahead < -0.2:
            continue                        # no reversing
        score = ((1600 - dd) + rnd.random() * 400 if wander else dd) * (1 if ahead > 0.5 else 3)
        if score < bd:
            best, bd = k, score
    if best >= 0:
        return best
    d.step = -d.step
    n = d.target + d.step
    if 0 <= n < len(pts) and (pts[n][0] - cur[0]) ** 2 + (pts[n][1] - cur[1]) ** 2 < 40 * 40:
        return n
    d.recent.clear()                        # boxed in: the nearest point (never a jump across the Dome)
    near = [k for k in range(len(pts)) if k != d.target]
    return min(near, key=lambda k: (pts[k][0] - cur[0]) ** 2 + (pts[k][1] - cur[1]) ** 2)


def _nearest(pts, x, y, fx, fy):
    best, bd = 0, float('inf')
    for k, q in enumerate(pts):
        qx, qy = q[0] - x, q[1] - y
        qd = qx * qx + qy * qy
        if qd > 1 and qx * fx + qy * fy < 0:
            qd *= 6
        if qd < bd:
            best, bd = k, qd
    return best


def zone_dome(d, zs, now):
    """A Dome bot in a Battle Zone room (zs 'room': it drives to the Battle Zone's door and goes in) or racing ('racing':
    gone at once); free again (zs None) after that: it comes back out of the Battle Zone's door."""
    if zs is None:
        if d.zone:
            d.zone = False
            d.inside_until = now                    # out again (dome_move: back the way it came)
        return
    if d.inside_until is not None and (d.zone or not d.at_shop or d.place is None or d.place[0] == 'battle zone'):
        d.zone, d.at_shop = True, False             # inside (or out in the city): stays there, not seen
        d.inside_until = now + 3600
        if d.place is None or d.place[0] != 'battle zone':
            x, y, hd = rnd.choice(d.map.pads['battle zone'])
            d.x, d.y, d.dir = x, y, hd
            d.place = ('battle zone', x, y, False, hd)
        return
    if zs == 'racing':                              # gone now (it was on its way)
        x, y, hd = rnd.choice(d.map.pads['battle zone'])
        d.x, d.y, d.dir, d.speed = x, y, hd, 0.0
        d.place, d.go, d.lined = ('battle zone', x, y, False, hd), False, False
        d.zone, d.at_shop, d.inside_until = True, False, now + 3600
        return
    if d.inside_until is None and (d.place is None or d.place[0] != 'battle zone'):   # to the Battle Zone's door
        x, y, hd = rnd.choice(d.map.pads['battle zone'])
        d.place, d.go, d.lined, d.arrive_at = ('battle zone', x, y, False, hd), False, False, None
    d.zone = True


def _party_farm(cid):
    """A player's bot on its race (botfarm: the host of its room or a team race's helper)."""
    try:
        from .botfarm import farms
        f = farms.get(cid)
        return f is not None and f.kind == 'race' and not f.world
    except Exception:
        return False


def dome_move(d, pts, dt, px, py, now):
    """One step of a bot driving in the Driver Dome (Rice DomeMove) -> (x, y, z, rotation, speed) or None (out in
    the city: not seen)."""
    if d.inside_until is not None:
        if now < d.inside_until:
            return (d.x, d.y, d.z, d.dir, 0.0) if d.at_shop else None
        d.inside_until = None
        was_exit = d.place is not None and d.place[3]
        if was_exit:                        # back into the Dome by one of the ways in, facing its middle
            d.x, d.y = rnd.choice(d.map.ways)[1:3]
        cx, cy = -d.x, -d.y
        cl = math.hypot(cx, cy) or 1.0
        cx, cy = cx / cl, cy / cl
        hd = d.place[4] if d.place is not None else None
        ox, oy = d.x, d.y
        if not was_exit and hd is not None:     # out of a pad: back the way it came (a U-turn), not through the shop
            cx, cy = -math.cos(hd), -math.sin(hd)
            ox, oy = d.x + cx * LINE_UP, d.y + cy * LINE_UP
        if was_exit:
            d.dir = math.atan2(cy, cx)
            d.x, d.y, d.speed = d.x + cx * 3, d.y + cy * 3, 6.0
        else:
            d.speed = 0.0
        d.place, d.go, d.arrive_at, d.at_shop, d.lined = None, False, None, False, False
        d.errand, d.errand_on = None, False         # out of its shop: that plan is done (botshop)
        d.target, d.recent = _nearest(pts, ox, oy, cx, cy), []
    direct = d.go and d.place is not None
    pad = direct and not d.place[3]
    if direct:
        gx, gy, gz = d.place[1], d.place[2], d.z
        hd = d.place[4]
        if pad and hd is not None and not d.lined:      # first to the line-up point before the door
            lx, ly = gx - math.cos(hd) * LINE_UP, gy - math.sin(hd) * LINE_UP
            if math.hypot(lx - d.x, ly - d.y) < 3.0:
                d.lined = True
            else:
                gx, gy = lx, ly
    else:
        gx, gy, gz = pts[d.target][0], pts[d.target][1], pts[d.target][2]
    dx, dy = gx - d.x, gy - d.y
    dist = math.hypot(dx, dy)
    if direct and dist < (PAD_STOP if pad else 4) and (d.lined or not pad or d.place[4] is None):
        d.speed = max(0.0, d.speed - 14 * dt)       # in the pad (at the door): stops, waits, goes in
        if d.speed < 0.5:
            d.speed = 0.0
            if pad and d.place[4] is not None:      # straight in its door
                d.dir += max(-1.5 * dt, min(1.5 * dt, math.remainder(d.place[4] - d.dir, 2 * math.pi)))
            if d.arrive_at is None:
                d.arrive_at = now
            exit_ = d.place[3]
            if d.zone and not exit_ and _party_farm(d.cid):
                # a player's bot for its room: parked at the door in sight until the race starts (zone_dome takes it
                # in then; user 2026-12-22 19:22: "so some quando comecar a correr")
                return d.x, d.y, d.z, d.dir, d.speed
            if now - d.arrive_at >= (0.5 if exit_ else SHOP_WAIT):
                lo, hi = EXIT_STAY if exit_ else SHOP_STAY
                d.inside_until = now + lo + rnd.random() * (hi - lo)
                d.at_shop = not exit_ and not d.zone        # into the Battle Zone for a room: not seen
                if d.zone:
                    return None
                if exit_:
                    return None
        return d.x, d.y, d.z, d.dir, d.speed
    if not direct and (dist < 3.5 or dist > 60):
        if dist > 60:
            d.x, d.y, d.z = gx, gy, gz
        d.recent.append(d.target)
        del d.recent[:-60]
        d.target = _next_point(d, pts)
        if d.go and d.place is not None:
            return d.x, d.y, d.z, d.dir, d.speed    # straight on from the next step (line-up point, pad)
        else:
            gx, gy, gz = pts[d.target][0], pts[d.target][1], pts[d.target][2]
        dx, dy = gx - d.x, gy - d.y
        dist = math.hypot(dx, dy)
    want = math.atan2(dy, dx)
    turn = math.remainder(want - d.dir, 2 * math.pi)
    rate = 2.6 * dt
    d.dir += max(-rate, min(rate, turn))
    desired = d.max
    if direct and dist < 16:
        last = not pad or d.lined or d.place[4] is None
        desired = min(desired, max(1.2 if last else 6.0, dist * 0.7))
    if abs(turn) > 1.2:
        desired = min(desired, 8.0)
    elif abs(turn) > 0.6:
        desired = min(desired, 15.0)
    elif abs(turn) > 0.3:
        desired = min(desired, 24.0)
    fx, fy = math.cos(d.dir), math.sin(d.dir)
    ax, ay = px - d.x, py - d.y
    a = ax * fx + ay * fy
    if 0 < a < 14 and abs(-ax * fy + ay * fx) < 3:    # the player just ahead: brakes
        desired = min(desired, 2.0)
    acc = 6.0 if desired > d.speed else 14.0
    d.speed = desired if abs(desired - d.speed) <= acc * dt else d.speed + math.copysign(acc * dt, desired - d.speed)
    d.x += fx * d.speed * dt
    d.y += fy * d.speed * dt
    d.z += (gz - d.z) * 0.3
    return d.x, d.y, d.z, d.dir, d.speed


class View:
    """The bots one player's client sees (one area connection)."""
    def __init__(self):
        self.area = None
        self.trail = []             # [(x, y, z, rotation)] of the player's path, newest last, ~0.5 m apart
        self.shown = set()          # bot serials the client has a car for
        self.cruise = None          # the player's XiCarState while driving straight
        self.cruise_since = None
        self.last_sent = {}         # serial -> monotonic time of the last move sent (parked: once a second)
        self.info = {}              # cid -> (serial, car type, colour)
        self.moves = {}             # serial -> the XiCarMove last sent (0x23d RequestCar)
        self.last_move = {}         # serial -> the XiCarMove last sent, kept when the bot goes out of view
        self.hist = []              # [(monotonic time, the player's move)] of the last REPLAY_KEEP s
        self.follow = {}            # party bot cid -> (x, y, z, rotation) last sent
        self.yaw = {}               # party bot cid -> heading shown (a driving errand / farm: turned at YAW_RATE, turn())
        self.pursuit = {}           # party bot cid -> botassist.Pursuer: helping in the player's HUV chase
        self.assist_t = None        # the last tick of that (its dt)
        self.shown_car = {}         # party bot cid -> (car type, colour, (paint, tint)) drawn (kept while it changes car)
        self.errands = {}           # party bot cid -> CarErrand (changing car: to the garage / a station and back)
        self.clock = None           # (player's move time, monotonic time) the bots' time runs from
        self.clock_move = None


PAINTS = (0xf2f2f2, 0x101010, 0xc0c4c8, 0x5a5f66, 0xd01818, 0x8a0f1a, 0x1840c8, 0x0a1f5c, 0x18a0e0, 0x0f8a3a,
          0x7fd000, 0xffd000, 0xff7a00, 0x8a2be2, 0xff4fa0, 0x00c8b4, 0x6b4a2a, 0xd8c08a)


def bot_paint(cid, generated=False):
    """(colour, window tint) of a bot's car, fixed per bot: a drift shop RGB paint (0x83RRGGBB, player.apply_paints:
    the 2011 / 2016 car model's RGB base colour) from PAINTS, a bit lighter or darker; 45 % a dark window tint
    (0x82RRGGBB, the glass layer), else none. User 2026-12-05: "Pintura tambem"."""
    if not generated:                   # the paint / tint drift items on its car in the database (botlooks), if any
        from .botlooks import paint_of, done
        got = paint_of(cid)
        if got and got[0]:
            return got[0], got[1]
        if int(cid) in done():          # its paint taken off in the launcher: the car's own colour
            return None, got[1] if got else 0
    r = random.Random(int(cid) * 104729 + 7)
    base = r.choice(PAINTS)
    k = 0.85 + r.random() * 0.3
    rgb = 0
    for sh in (16, 8, 0):
        rgb |= min(255, int(((base >> sh) & 0xff) * k)) << sh
    tint = 0x82000000 | (r.randrange(0x10, 0x50) * 0x010101) if r.random() < 0.45 else 0
    return 0x83000000 | rgb, tint


# Visual items with no model in the 2016 client (Data/vehicles.agt, effects.agt, game.agt: no <item id>.nif): on a
# car they draw nothing, and a bumper / hood of that kind takes the car's own one off (user 2026-12-06: PesoMorto's
# car, type 1, without its front bumper: pc_0000c_b03_c "Kicker bumper 2"). 80 rows of VisualItem.xlt: every bumper /
# hood "_c" variant (b02_c, b03_c, i02_c, i03_c), the boost flames SB / MB, the aero / booster wings and 3 spoilers.
NO_MODEL = ('i_d_flame_', 'i_g_aerowing_', 'i_g_boosterwing_')
NO_MODEL_IDS = frozenset(('pc_0028s_sp01', 'pc_0054s_sp01', 'pc_0089s_sp01'))


def has_model(vis):
    i = (vis.item_id or '').strip()
    return not (i.lower().endswith('_c') and vis.category in (4, 5)) and not i.startswith(NO_MODEL) \
        and i not in NO_MODEL_IDS


UNSAFE_LOOKS = {(7, 27)}       # (category, number) never on a bot's car (safe_looks)


def safe_looks(block):
    """A bot's XiVisualItem without the looks the 2016 client crashed on: spoiler 27 (user 2026-12-27 23:21: crash
    "carmodel fail 5009" right on the 0x329 of SaboFrancis, car 270, spoiler 27, 1 s after the one of SpeedFreak_R, car
    99, spoiler 27: the only two of the log's 27 bot infos with it). -> the block."""
    if block is None:
        return None
    from .misc import VISUAL_OFFSETS
    out = bytearray(block)
    for cat, number in UNSAFE_LOOKS:
        off = VISUAL_OFFSETS[cat]
        if struct.unpack_from('<h', out, off)[0] == number:
            struct.pack_into('<h', out, off, 0)
    return bytes(out)


def bot_visuals(cid, car_type, level):
    """XiVisualItem (0x36, misc.visual_item's layout) of a bot's car: drift shop looks fixed per bot (seeded by its cid;
    user 2026-12-05 "coloca as pecas do drift shop neles, do seu gosto"); each item fits the car type (VisualItem
    "Exist") or every car. Wheels (8) always; neon (2) from level 11, with a bright colour (u32 @0xa); a decal (11) 60 %,
    with an ARGB colour (u32 @6); a spoiler (7) 70 %; air ducts (52) 35 %; bumper (4) and hood (5) 40 %, booster flame
    (10) 30 %, roof item (47) 8 %. Aero sets (6) are left out: their rows fit no car type in the table. Items without a
    model in the client are never used (has_model)."""
    from .misc import VISUAL_2011, VISUAL_OFFSETS, DECAL_COLOUR, NEON_COLOUR
    r = random.Random(int(cid) * 7919 + 13)
    t = context.data
    by_cat = getattr(t, '_bot_visual_cats', None)
    if by_cat is None:
        by_cat = {}
        for vis in t.visuals.values():
            if vis.index > 0 and has_model(vis):
                by_cat.setdefault(vis.category, []).append(vis)
        t._bot_visual_cats = by_cat
    out = bytearray(VISUAL_2011)

    def put(cat, chance):
        if r.random() >= chance:
            return False
        fits = [vis for vis in by_cat.get(cat, ()) if (not vis.cars or car_type in vis.cars)
                and (cat, vis.index) not in UNSAFE_LOOKS]
        fits = [vis for vis in fits if vis.cars] or fits if cat in (4, 5, 7, 10, 52) else fits
        if cat in (4, 5, 10, 52) and not any(vis.cars for vis in fits):
            return False                          # car parts: only ones made for this car
        if not fits:
            return False
        struct.pack_into('<h', out, VISUAL_OFFSETS[cat], r.choice(fits).index)
        return True

    put(8, 1.0)
    if level > 10 and put(2, 1.0):
        struct.pack_into('<I', out, NEON_COLOUR, r.choice((0x00ffff, 0xff00ff, 0x00ff40, 0xffff00, 0xff4000, 0x4060ff,
                                                           0xffffff, 0xff2080)))
    if put(11, 0.6):
        struct.pack_into('<I', out, DECAL_COLOUR, 0xff000000 | r.randrange(0x202020, 0xffffff))
    put(7, 0.7)
    put(52, 0.35)
    put(4, 0.4)
    put(5, 0.4)
    put(10, 0.3)
    put(47, 0.08)
    return bytes(out)


def view_of(session):
    return session.state.setdefault('botcity', View())


def game_session(car):
    from .login import sessions
    return next((s for s in list(sessions.values()) if s.state.get('player') and s.state.get('serial') == car.serial
                 and getattr(s, 'service', '') != 'area'), None)


async def bot_cars():
    """{cid: (name, level, car type, colour, car id in use)} of all bots."""
    db = context.db
    rows = await db.rows("SELECT a.CID, a.CNAME, a.NLEVEL, k.CARTYPE, k.COLOR, a.CURCAR FROM SKID_CHARACTER_TB a"
                         " LEFT JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                         " WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'", (db.server_id,))
    return {int(r[0]): (str(r[1]), int(r[2] or 1), int(r[3] or 0), int(r[4] or 0), int(r[5] or 0)) for r in rows if r[3]}


def car_age():
    """XiCarMove @2 of the bots' cars, and the age in their player info: Rice's BotCarAge 0. With the player's own (1)
    the parked bots turned their wheels and fired nitro with the player's car (user, 2026-12-05)."""
    return int(setting('car_age', 0)) & 0xffff


def brake_of(cid):
    from . import botroad
    try:
        from .botstats import brake_mult
        return botroad.BRAKE * brake_mult(cid)
    except Exception:
        return botroad.BRAKE


def turn_of(cid):
    """A party bot's corner speed on its own way: its Curva (botstats)."""
    from . import botroad
    try:
        from .botstats import turn_mult
        return botroad.TURN_SPEED * turn_mult(cid)
    except Exception:
        return botroad.TURN_SPEED


YAW_RATE = 2.4                  # rad/s: how fast a party bot driving its own way turns (turn())
UTURN = 1.2                     # rad: off its way by more than this, it slows to UTURN_SPEED while it turns
UTURN_SPEED = 7.0


def turn(v, cid, rot, dt=TICK):
    """The heading to show for a party bot driving its own way (errand, farm): its way's heading reached at YAW_RATE,
    never at once (user 2026-12-06 20:50: "estao indo de re para ir trocar de carro" - the way back to the station
    starts with a U-turn, the heading went 28 -> -151 degrees in one frame, and the client keeps turning a remote car
    only by the yaw rate @0x34 (0 here): the car went on facing the player's way). -> (heading, yaw rate, off by)."""
    cur = v.yaw.get(cid)
    if cur is None:
        cur = v.follow[cid][3] if cid in v.follow else rot
    diff = (rot - cur + math.pi) % (2 * math.pi) - math.pi
    step = max(-YAW_RATE * dt, min(YAW_RATE * dt, diff))
    shown = (cur + step + math.pi) % (2 * math.pi) - math.pi
    v.yaw[cid] = shown
    return shown, step / dt, abs(diff - step)


def bot_move(v, template, cid, x, y, z, rot, vel=(0.0, 0.0), moving=False, t=None, state=None):
    """A bot's 0x221 body (XiCarMove + XiCarState) from the player's last move; state: the commands part to use (a
    party bot replaying the player's move: its state then)."""
    serial, car_type, colour = v.info[cid]
    shown = v.shown_car.get(cid)                     # a party bot changing car: the old one until it is back
    if shown:
        car_type, colour, (paint, tint) = shown
    else:
        paint, tint = bot_paint(cid)
    colour = colour if paint is None else paint      # no paint item (taken off in the launcher): the car's own colour
    m = bytearray(template[:MOVE + STATE].ljust(MOVE + STATE, b'\0'))
    struct.pack_into('<HH', m, 0, serial, car_age())
    struct.pack_into('<HHI', m, 4, 0, car_type, colour & 0xffffffff)
    struct.pack_into('<I', m, 0xc, tint)
    if t is not None:
        struct.pack_into('<I', m, 0x14, t & 0xffffffff)
    struct.pack_into('<4f', m, POS, x, y, z, rot)
    struct.pack_into('<4f', m, 0x28, vel[0], vel[1], 0.0, vel[2] if len(vel) > 2 else 0.0)   # @0x34: the yaw rate
    # XiCarState: the commands / effects part (@0..@0x27: steering, nitro, brake, smoke) zero, or the player's own
    # driving-straight state for a moving bot; the rest (@0x28..: the car's health) the player's (Rice WithIdle /
    # StateHp). With the whole state zero the parked bots turned their wheels and fired nitro with the player's car
    # (user, 2026-12-05)
    tail = bytes(template[MOVE + STATE_HP:MOVE + STATE]).ljust(STATE - STATE_HP, b'\0')
    head = state[:STATE_HP] if state else v.cruise[:STATE_HP] if moving and v.cruise else bytes(STATE_HP)
    if not state and head[:1]:
        head = bytes([head[0] & ~BOOST_BITS & 0xff]) + head[1:]
    m[MOVE:MOVE + STATE] = head + tail
    return bytes(m)


def note_player(v, move):
    """The player's own move: its path and its driving-straight state."""
    x, y, z, rot = struct.unpack_from('<4f', move, POS)
    vx, vy = struct.unpack_from('<2f', move, 0x28)
    if not v.trail or (x - v.trail[-1][0]) ** 2 + (y - v.trail[-1][1]) ** 2 > 0.25:
        if v.trail and (x - v.trail[-1][0]) ** 2 + (y - v.trail[-1][1]) ** 2 > 60 ** 2:
            v.trail.clear()                         # a jump (gate, teleport): a new path
        v.trail.append((x, y, z, rot))
        del v.trail[:-1500]
    speed = math.hypot(vx, vy)
    slip = abs(math.remainder(rot - math.atan2(vy, vx), 2 * math.pi)) if speed > 0.1 else 9
    if speed >= 8 and slip < 0.06:
        t = time.monotonic()
        if v.cruise_since is None:
            v.cruise_since = t
        elif t - v.cruise_since > 1.5 and not move[MOVE] & BOOST_BITS:
            # not while the player boosts: XiCarState byte 0 = 0x11 driving, 0x13 / 0x17 with the booster (log
            # 2026-12-06 16:20, the player's first boost). Captured then, every gliding party bot fired it for good
            # (user 2026-12-06 16:27: "os bots ficam soltando nitro")
            v.cruise = bytes(move[MOVE:MOVE + STATE])
    else:
        v.cruise_since = None
    return x, y, z, rot, vx, vy


def behind(trail, dist, side):
    """The point dist metres back along the player's path, side metres to its left -> (x, y, z, rotation)."""
    x, y, z, rot = trail[-1]
    left = dist
    for k in range(len(trail) - 1, 0, -1):
        ax, ay, az, _ = trail[k]
        bx, by, bz, _ = trail[k - 1]
        seg = math.hypot(ax - bx, ay - by)
        if seg >= left and seg > 1e-4:
            f = left / seg
            x, y, z = ax + (bx - ax) * f, ay + (by - ay) * f, az + (bz - az) * f
            rot = heading(ax - bx, ay - by)
            break
        left -= seg
        x, y, z = bx, by, bz
        if seg > 1e-4:
            rot = heading(ax - bx, ay - by)
    else:
        # the path is shorter: back from its start along the player's heading
        r = trail[-1][3] if len(trail) < 2 else rot
        x, y = x - math.cos(r) * left, y - math.sin(r) * left
        rot = r
    return x - math.sin(rot) * side, y + math.cos(rot) * side, z, rot


def drive(v, d, city, dt, x0, y0):
    """One step of a driving bot -> (x, y, z, rotation). Between a lane's last point and its out lane's first point (an
    intersection, ~15-28 m in Moon Palace's .tcs) the bot drives straight across (d.gap)."""
    left = d.speed * dt                             # metres to drive this step
    for _ in range(8):
        if d.gap is not None:                       # crossing to the next lane
            (ax, ay, az), (bx, by, bz), done, total = d.gap
            if done + left < total:
                done += left
                d.gap = ((ax, ay, az), (bx, by, bz), done, total)
                f = done / total
                x, y, z, rot = ax + (bx - ax) * f, ay + (by - ay) * f, az + (bz - az) * f, heading(bx - ax, by - ay)
                break
            left -= total - done
            d.gap, d.pos = None, 0.0
            continue
        end = lane_len(d.lane)
        if d.pos + left / UNIT < end:
            d.pos += left / UNIT
            x, y, z, rot = lane_at(d.lane, d.pos)
            break
        left -= (end - d.pos) * UNIT
        nid = d.route.pop(0) if d.route else rnd.choice(d.lane.outs) if d.lane.outs else None
        nxt = city.lanes.get(nid) if nid is not None else None
        if nxt is None or len(nxt.points) < 2:      # a dead end: on again on a lane near where it is (Rice
            hx, hy = lane_at(d.lane, end)[:2]       # CityWholeCity: not back near the player)
            got = lane_spot(city, hx, hy, 0, 60, [], 0) or lane_spot(city, hx, hy, 0, 300, [], 0) \
                or lane_spot(city, hx, hy, 0, 1e7, [], 0)
            if got:
                d.lane, d.pos = got
            x, y, z, rot = lane_at(d.lane, d.pos)
            break
        a = lane_at(d.lane, end)[:3]
        b = tuple(nxt.points[0][:3]) if len(nxt.points[0]) > 2 else (*nxt.points[0][:2], a[2])
        total = math.hypot(b[0] - a[0], b[1] - a[1])
        d.lane, d.pos = nxt, 0.0
        if total > 0.5:
            d.gap = (a, b, 0.0, total)
    else:
        x, y, z, rot = lane_at(d.lane, d.pos)
    return x, y, z, rot


def replay(hist, at):
    """The player's position, rotation, velocity and XiCarState at monotonic time `at` (between two kept moves) ->
    (x, y, z, rot, vx, vy, state), or None (not that far back yet)."""
    if not hist or hist[0][0] > at:
        return None
    for k in range(len(hist) - 1, -1, -1):
        if hist[k][0] <= at:
            t0, m0 = hist[k]
            x, y, z, rot = struct.unpack_from('<4f', m0, POS)
            vx, vy = struct.unpack_from('<2f', m0, 0x28)
            if k + 1 < len(hist):
                t1, m1 = hist[k + 1]
                x1, y1, z1, _ = struct.unpack_from('<4f', m1, POS)
                f = (at - t0) / (t1 - t0) if t1 > t0 else 0.0
                if math.hypot(x1 - x, y1 - y) < 30:                  # not across a jump
                    x, y, z = x + (x1 - x) * f, y + (y1 - y) * f, z + (z1 - z) * f
            return x, y, z, rot, vx, vy, bytes(m0[MOVE:MOVE + STATE])
    return None


def glide(cur, target, speed=GLIDE):
    """One step from cur toward target at speed m/s -> (x, y, z, rotation); more than SNAP metres away: there."""
    dx, dy = target[0] - cur[0], target[1] - cur[1]
    d = math.hypot(dx, dy)
    step = speed * TICK
    if d <= step or d > SNAP:
        return tuple(target[:4])
    f = step / d
    return cur[0] + dx * f, cur[1] + dy * f, cur[2] + (target[2] - cur[2]) * f, heading(dx, dy)


def bot_clock(v, move):
    """XiCarMove @0x14 for the bots: the player's move time, then on by the real time (Rice nowTime = the last move's
    time + the time since it came). The player's own time as sampled every 0.25 s jumped by 0.15-0.35 s between two
    bot moves: the client's cars went to and fro (user's video, 2026-12-05)."""
    t = struct.unpack_from('<I', move, 0x14)[0]
    now = time.monotonic()
    if move is not v.clock_move:                    # a new move of the player: its time, when it was seen
        v.clock_move = move
        if v.clock is None or abs(((t - v.clock[0]) - (now - v.clock[1]) * 1000)) > 400:
            v.clock = (t, now)                      # (re)sync only when ours drifted more than 0.4 s
    base, at = v.clock
    return (base + int((now - at) * 1000)) & 0xffffffff


# ---- the bots' own Chase HUV in the game (user 2026-12-09 17:22: "Queria que no jogo tambem ter o huv, os sirene acima
# dos bots atras do huv e destruindo"). EXPERIMENTAL, not yet seen in game:
#  - the HUVs of the bots' chases (bothuv.chases) in the player's city go to his client as cars of the chase's first bot
#    (its serial), car sort HUV_SORT + n, and XiCarMove +4 = that number, +6 = the HUV's id (10001 B-Punch Z, ...): the
#    layout a client's own chase HUVs have when the server relays them to the others (area.py; the rush's escorts). The
#    client's 0x221 handler (0x51d900) and 0x23e ResponseCar (0x51e970) take a move with a HUV id at +6 only in an
#    area >= 3 (the EnterAreaAck area, [game + 0x3d520], written by 0x233's handler 0x51caa0: the cities are 4+); a
#    car it does not know it asks for with 0x23d (answered from v.huv_moves, bot_move_for). A caught HUV stays at 0
#    HP GONE_AFTER s, then goes with 0x226 RemoveVehicle. Whether the client draws a HUV model from this (and an
#    explosion) is what the user's test will tell.
#  - the siren: a bot after its HUVs (legs to_spawn / chase) drives with the XiCarState command part the player's own
#    car had in his last HUV chase (Rice CityBots sirenState: copied from the player's move with the siren on), kept in
#    bot_siren.bin next to bot_stats.json; none before the player's first chase.
HUV_SORT = 0x7000
SIREN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'bot_siren.bin')
_siren = []


def siren_state():
    if not _siren:
        try:
            with open(SIREN_FILE, 'rb') as f:
                got = f.read()
            _siren.append(got if len(got) >= STATE_HP else None)
        except OSError:
            _siren.append(None)
    return _siren[0]


def note_siren(move):
    """The player's move in his own HUV chase: its command part is the siren state (once a chase, saved)."""
    head = bytes(move[MOVE:MOVE + STATE_HP])
    if len(head) < STATE_HP or not any(head):
        return
    head = bytes([head[0] & ~BOOST_BITS & 0xff]) + head[1:]
    if siren_state() == head:
        return
    _siren[:] = [head]
    try:
        with open(SIREN_FILE, 'wb') as f:
            f.write(head)
    except OSError:
        pass


def with_nitro(v, state, nitro):
    """The command part of a bot's XiCarState: state (the siren) or the player's driving-straight one, with the booster
    bits while it is on its nitro (user 2026-12-09 17:40: "os bots nao solta o nitro"; byte 0: 0x11 driving, 0x13 /
    0x17 with the booster). None: the bot's own (bot_move)."""
    if not nitro:
        return state
    head = state or (v.cruise[:STATE_HP] if getattr(v, 'cruise', None) else None) or bytes([0x11]) + bytes(STATE_HP - 1)
    return bytes([head[0] | BOOST_BITS]) + bytes(head[1:STATE_HP])


def huv_moves(v, template, n, x0, y0, t):
    """{(serial, sort): XiCarMove + XiCarState} of the bots' chase HUVs in city n near the player."""
    from . import bothuv
    out = {}
    now = time.monotonic()
    for k, ch in enumerate(list(bothuv.chases)):
        if ch.n != n or ch.over:
            continue
        lead = next((c for c in ch.members if c in v.info), None)
        if lead is None:
            continue
        serial = v.info[lead][0]
        for j, h in enumerate(ch.hv):
            if h.state not in ('wait', 'flee', 'caught'):
                continue
            p = bothuv.huv_pos(h, now)
            if not p or (p[0] - x0) ** 2 + (p[1] - y0) ** 2 > VIEW * VIEW:
                continue
            sort = HUV_SORT + (k % 32) * 8 + j
            m = bytearray(template[:MOVE + STATE].ljust(MOVE + STATE, b'\0'))
            struct.pack_into('<HHHHI', m, 0, serial, sort, sort, int(h.row.get('id', 0) or 0) & 0xffff, 0)
            struct.pack_into('<I', m, 0xc, 0)
            if t is not None:
                struct.pack_into('<I', m, 0x14, t & 0xffffffff)
            sp = 0.0 if h.state == 'caught' else p[4]
            struct.pack_into('<4f', m, POS, p[0], p[1], p[2], p[3])
            struct.pack_into('<4f', m, 0x28, math.cos(p[3]) * sp, math.sin(p[3]) * sp, 0.0, 0.0)
            # driving (byte 0 0x11) or still; the nitro after a hit (bothuv: boost_until)
            nitro = h.state == 'flee' and now < h.boost_until
            m[MOVE:MOVE + STATE_HP] = with_nitro(v, None, True) if nitro else \
                (bytes([0x11]) + bytes(STATE_HP - 1) if sp > 0.5 else bytes(STATE_HP))
            out[(serial, sort)] = bytes(m)
    return out


def away_frame(last):
    """A bot going out of view: 0x226 RemoveVehicle with its last XiCarMove (serial, car type, colour: what area.py
    sends for a real car). From 2026-12-05 to 12-06 a bot was put 20 km off instead (one last 0x221), but the minimap
    drew those cars on its edge (user 2026-12-06 07:43: "tem uns bots fora do lobby"). The two crashes blamed on 0x226
    were not it: at 22:48 the client's GameLog ends with "AeroSet Load Failed: pc_0000c_b03_c.nif" (PesoMorto's
    bumper without a model, has_model), and at 22:34 the 0x226s came after the player had left the area (clear sends
    none since); Rice sends 0x226 for its bots too."""
    return Frame(0x226, bytes(last[:MOVE].ljust(MOVE, b'\0')))


def clear(session, v):
    """The player left the area (0x234) or went to another one: its client dropped that area's cars itself, so the
    bots are only forgotten. A 0x226 for each of them right after the 0x234 crashed the client (user, 2026-12-05
    22:34: ten 0x226 at 22:34:23.568, the client silent from 22:34:23.577 and gone at 22:34:44)."""
    v.shown.clear()
    v.last_sent.clear()
    v.last_move.clear()
    getattr(v, 'huv_shown', {}).clear()


def bot_move_for(session, serial, sort=None):
    """area.request_car: the bot's XiCarMove for a 0x23d of its serial (or of one of its chase HUVs: sort), or None."""
    v = session.state.get('botcity')
    car = session.state.get('car')
    if not v or not car or not car.move:
        return None
    if sort is not None and sort >= HUV_SORT:
        m = getattr(v, 'huv_moves', {}).get((serial, sort))
        if m is not None:
            session.log.note(f'bots: the client asked for chase HUV car {serial}/{sort}')
        return m
    return v.moves.get(serial)


# ---- a party bot changing car (user 2026-12-06): its car changed in the launcher (its garage, a swap) while the
# player plays. It says so in the party chat; in the Driver Dome / the Neo City base it drives to the garage's red pad,
# goes in (5-10 s) and comes out with the new car; in a city it drives to the nearest station by the lanes (botworld's
# trip: top speed), waits 3 s, goes in for 5-20 s, comes out at the same station with the new car and drives back to
# the player by the lanes; anywhere else it is gone 5-20 s. Then it follows the player again (glides to its spot).
ERRAND_MAX_GO = 120.0           # s: not at the station by then, it goes in where it is (a lost way)
ERRAND_MAX_BACK = 75.0          # s: not back by the player by then, it takes its place in the formation
STATION_NEAR = 30.0             # m: this close to the station's point (any lane), it drives in (it passed it by)
BACK_REPLAN = 2.5               # s: a city errand's way back to the player is planned again (he moves)
BACK_NEAR = 45.0                # m: this close it follows the player again (the replay / formation)
BACK_REACH = 30.0               # m: the way back ends at the first road point this close to the player
FLOOR_NEAR = 20.0               # m: the same on the Driver Dome's / the base's floor


class CarErrand:
    def __init__(self, new_type, where):
        self.new_type, self.where = new_type, where
        self.phase = 'go'           # go -> inside -> back -> done
        self.d = None               # DomeDriver / Driver
        self.until = 0.0
        self.station = None         # (lane, pos) of the city station
        self.pos = None             # (x, y, z, rotation) last drawn
        self.reroute = 0.0
        self.swap = True            # False: only coming back to the player (it was told to stay, then to follow)
        self.go_since = None        # when it set off for the station (ERRAND_MAX_GO)
        self.run = None             # botroad.PathRun (a city errand)
        self.st = None              # the station's point (x, y)
        self.wait_until = None      # in the station's area: going in then
        self.inside_at = None
        self.back_at = None


def errand_status(e, now):
    """The overlay's line for a party bot on an errand (botctl party)."""
    if e.phase == 'inside':
        if e.inside_at is None:
            e.inside_at = now
        if e.where == 'city':
            total = max(1.0, e.until - e.inside_at)
            return 'Indo para a garagem' if now - e.inside_at < total * 0.4 else 'Selecionando o carro'
        return 'Selecionando o carro' if e.where in ('dome', 'neo') else 'Trocando de carro'
    if e.phase == 'go':
        if e.where == 'city':
            return 'Entrando na station' if e.wait_until is not None else 'Indo para a station'
        return 'Indo para a garagem'
    if e.phase == 'back':
        if e.back_at is None:
            e.back_at = now
        if e.swap and e.where == 'city' and now - e.back_at < 3:
            return 'Voltando para a cidade'
        return 'Indo até você'
    return ''


def errand_step(v, cid, e, now, x0, y0, z0, city):
    """One step of a car errand -> (x, y, z, rotation, speed) to draw, or None (inside / gone)."""
    from . import botworld
    if e.where in ('dome', 'neo'):
        mp = dome_map() if e.where == 'dome' else neo_map()
        pts = mp.points
        if e.d is None:
            px, py, pz, prot = e.pos
            d = DomeDriver(_nearest(pts, px, py, math.cos(prot), math.sin(prot)), pts, mp)
            d.x, d.y, d.z, d.dir, d.speed = px, py, pz, prot, 10.0
            x, y, hd = rnd.choice(mp.pads.get('garage') or next(iter(mp.pads.values())))
            d.place = ('garage', x, y, False, hd)
            e.d = d
        d = e.d
        if e.phase == 'go':
            got = dome_move(d, pts, TICK, 99999, 99999, now)
            if d.inside_until is not None:                      # at the garage's door: in it now
                e.phase, e.until = 'inside', now + 5 + rnd.random() * 5
                d.at_shop = False
                return None
            return got
        if e.phase == 'inside':
            if now < e.until:
                return None
            v.shown_car.pop(cid, None)                          # out with the new car
            e.phase = 'back'
            return d.x, d.y, d.z, d.dir, 0.0
        # back to the player over the floor's driving points (it glided straight there and, farther than SNAP, was
        # put by him at once: user 2026-12-06 18:04 "para voltar, teleportam")
        return errand_back(e, cid, now, x0, y0, z0, botroad_floor(mp), FLOOR_NEAR)
    if city is not None and e.where == 'city':
        return errand_city(v, cid, e, now, x0, y0, z0, city)
    # anywhere else: gone 5-20 s, then back by the player
    if e.phase == 'go':
        e.phase, e.until = 'inside', now + 5 + rnd.random() * 15
        return None
    if e.phase == 'inside':
        if now < e.until:
            return None
        v.shown_car.pop(cid, None)
        e.phase = 'done'
    return None


def errand_city(v, cid, e, now, x0, y0, z0, city):
    """A party bot's errand in a city over botroad's free road graph (lane changes, lanes against their direction):
    go -> the nearest station's point (stopping there), 3 s, inside 5-20 s, out at the same point, back: a new path to
    the player every BACK_REPLAN s without stopping (it drives on toward where the player was, then after him), done
    within BACK_NEAR m. -> (x, y, z, rotation, speed) or None (inside / gone)."""
    from . import botworld, botroad
    g = botroad.graph(city)
    vmax, acc = botworld.top_speed(cid)
    if e.phase == 'go':
        if e.run is None:
            n = city_n(city)
            icons = getattr(context.data, 'stations', {}).get(n, {}) if getattr(context, 'data', None) else {}
            px, py, pz = e.pos[0], e.pos[1], e.pos[2]
            spots = sorted(((sx, sy) for sx, sy, *_ in icons.values()), key=lambda q: (q[0] - px) ** 2 + (q[1] - py) ** 2)
            path = None
            for sx, sy in spots[:3]:
                path = g.find(px, py, pz, sx, sy, e.pos[3]) or g.find(px, py, pz, sx, sy)
                if path:
                    e.st = (sx, sy)
                    break
            if not path:
                e.where = 'away'                    # no station / no way: gone a while (below)
                return errand_step(v, cid, e, now, x0, y0, z0, None)
            e.run, e.go_since = botroad.PathRun(path, vmax, acc, 10.0, stop_at_end=True, turn=turn_of(cid), brake=brake_of(cid)), now
        if e.wait_until is not None:                # in the station's area: 3 s, then in
            if now >= e.wait_until:
                e.phase, e.until = 'inside', now + 5 + rnd.random() * 15
                return None
            x, y, z, rot = e.run.position()
            return x, y, z, rot, 0.0
        if now - e.go_since > ERRAND_MAX_GO:        # never got there: in from here
            e.phase, e.until = 'inside', now + 5 + rnd.random() * 10
            return None
        x, y, z, rot, sp, done = e.run.step(TICK)
        if done:
            e.wait_until = now + botworld.STATION_WAIT
        return x, y, z, rot, sp
    if e.phase == 'inside':
        if now < e.until:
            return None
        v.shown_car.pop(cid, None)                  # out of the same station, with the new car
        e.phase, e.run, e.reroute = 'back', None, 0.0
        if e.st:
            e.pos = (e.st[0], e.st[1], e.pos[2], e.pos[3])
    return errand_back(e, cid, now, x0, y0, z0, g, BACK_NEAR)


def botroad_floor(mp):
    from . import botroad
    return botroad.floor_graph(mp)


def errand_back(e, cid, now, x0, y0, z0, g, near):
    """Back to the player over a road / floor graph: a new path to where he is every BACK_REPLAN s (and at once at the
    end of one) without stopping; it ends on whatever lane gets within BACK_REACH m of him first (it keeps its own
    lane beside him: user 2026-12-06 18:04); within `near` m it follows him again. -> (x, y, z, rot, speed) or None."""
    from . import botworld, botroad
    if e.back_at is None:
        e.back_at = now
    if now - e.back_at > ERRAND_MAX_BACK:
        e.phase = 'done'                            # still not by the player: it takes its place in the formation
        return None
    cx, cy, cz = (e.pos[0], e.pos[1], e.pos[2])
    if math.hypot(x0 - cx, y0 - cy) < near:
        e.phase = 'done'
        return None
    if e.run is None or now >= e.reroute:
        e.reroute = now + BACK_REPLAN
        rot = e.run.rot if e.run else e.pos[3]
        path = g.find(cx, cy, cz, x0, y0, rot, BACK_REACH, False) or g.find(cx, cy, cz, x0, y0, None, BACK_REACH, False)
        if not path:                                # no way at all: it takes its formation place (never off-road)
            e.phase = 'done'
            return None
        vmax, acc = botworld.top_speed(cid)
        e.run = botroad.PathRun(path, vmax, acc, e.run.speed if e.run else 0.0, turn=turn_of(cid), brake=brake_of(cid))
        e.run.rot = e.pos[3]
    x, y, z, rot, sp, done = e.run.step(TICK)
    if done:
        e.reroute = 0.0                             # where the player was: after him now
    return x, y, z, rot, sp


def errand_trip(e, cid, city):
    """A lane near the bot and a way from it to a station (botworld.start_trip: the 3 nearest; then any station), a few
    lanes tried (a lane near the bot may lead nowhere: one-way streets, 2026-12-06 16:46 the bot found no way and the
    errand failed). -> True with e.d on its way, e.station set."""
    from . import botworld
    n = city_n(city)
    px, py = e.pos[:2]
    for k in range(8):
        got = lane_spot(city, px, py, 0, 60 if k < 4 else 250, [], 0)
        if not got:
            continue
        d = Driver(got[0], got[1], 10.0)
        d.trip = None
        ok = botworld.start_trip(cid, n, d)
        if not ok:
            for lane, tpos, xy in sorted((st for st in botworld.stations(n).values() if st),
                                         key=lambda st: (st[2][0] - px) ** 2 + (st[2][1] - py) ** 2)[3:]:
                r = botworld.route(city, d.lane, d.pos, lane, tpos)
                if r is not None:
                    d.route, d.trip = r, (lane, tpos, xy)
                    d.vmax, d.acc = botworld.top_speed(cid)
                    ok = True
                    break
        if ok:
            e.d, e.station = d, (d.trip[0], d.trip[1])
            return True
    return False


def bots_name(party, cid):
    return next((b[1] for b in party.bots if b[0] == cid), 'Bot') if party else 'Bot'


def city_n(city):
    from . import botworld
    return next((n for n in botworld.CITIES if botworld.city_of(n) is city), None)


async def step(session, v, car):
    """Draw this player's area of the bots' world (botworld: one simulation for the whole run; user 2026-12-06: the bots
    were made again whenever the player entered the Dome or came back from a shop) and its party bots."""
    from ..city_traffic import area_city
    from . import botworld
    move = car.move
    x0, y0, z0, rot0, vx, vy = note_player(v, move)
    if not await botworld.ensure(session.log.note):
        return
    botworld.start(session.log.note)
    botworld.W.players[id(session)] = (car.area, x0, y0)
    v.info = botworld.W.info
    gs = game_session(car)
    party = bots.party_of(gs) if gs else None
    party_cids = [b[0] for b in party.bots] if party else []
    if car.area != v.area:                          # another area: what the client had is gone
        clear(session, v)
        v.area = car.area
        v.errands.clear()                           # an errand ends with the area: the new car straight away
        v.shown_car.clear()
    n = area_city(car.area) if car.area >= 4 else None
    here = 'dome' if car.area == DOME_AREA else 'neo' if car.area == botworld.neo_area() else \
        ('city', n) if n in botworld.CITIES else None
    t = bot_clock(v, move)
    now = time.monotonic()
    out = {}
    moving = math.hypot(vx, vy) > 0.5
    v.hist.append((now, move))
    while v.hist and now - v.hist[0][0] > REPLAY_KEEP:
        v.hist.pop(0)
    city_obj = botworld.city_of(n) if here and here != 'dome' and here != 'neo' else None
    modes = getattr(party, 'modes', {}) if party else {}
    status = getattr(party, 'status', {}) if party else {}
    from . import botassist                         # the player's HUV chase: the Chase HUV bots go after its HUVs
    huvs = botassist.live_huvs(car, now) if botassist.chasing(gs) is not None and city_obj is not None else {}
    if botassist.chasing(gs) is not None and moving:     # the player's own chase: his siren state (huv_moves)
        note_siren(move)
    adt = min(0.5, now - v.assist_t) if v.assist_t is not None else TICK
    v.assist_t = now if huvs else None
    if not huvs:
        v.pursuit.clear()
    for i, cid in enumerate(party_cids[:len(FOLLOW)]):
        if cid not in v.info:
            continue
        look = (v.info[cid][1], v.info[cid][2], bot_paint(cid))
        drawn = v.shown_car.setdefault(cid, look)
        from . import botlobby                      # the Simular's lobby (botlobby): held, drawn by the world
        if cid in botlobby.released:                # let go: back to the player (from where it is, if in his area)
            p = botlobby.released.pop(cid)
            v.errands.pop(cid, None)
            if p is not None and p[0] == here:
                v.follow[cid] = (p[1], p[2], p[3], p[4])
                modes[cid] = ('return', car.area)
            else:
                v.follow.pop(cid, None)
                modes[cid] = ('return', -1)
        if botlobby.is_held(cid):
            from .botfarm import busy as _farming, status as _farm_status
            status[cid] = _farm_status(cid) if _farming(cid) else botlobby.status(cid)   # its race, not "No lobby"
            v.shown_car[cid] = look                 # its car changed in the lobby's garage: no errand for it
            if getattr(party, 'swap_req', None):
                party.swap_req.discard(cid)
            v.errands.pop(cid, None)
            v.follow.pop(cid, None)
            v.yaw.pop(cid, None)
            continue
        e = v.errands.get(cid)
        mode = modes.get(cid)
        from . import botfarm
        follower = (not botfarm.busy(cid) and not mode and e is None and drawn == look
                    and not (getattr(party, 'swap_req', None) and cid in party.swap_req))
        if huvs and (botassist.wants(cid) or follower and botassist.engages(v, cid, huvs, v.follow.get(cid))):
            if follower:                                    # following the player: off after the HUV near it
                status[cid] = 'Atacando HUV'
                if cid not in v.pursuit:
                    session.log.note(f'bots: party bot {cid} leaves the player for a HUV')
            start = v.follow.get(cid) or (x0, y0, z0, rot0)
            x, y, z, rot, bvx, bvy, yr, hn = botassist.step(v, gs, cid, start, huvs, now, adt)
            v.follow[cid] = (x, y, z, rot)
            v.yaw[cid] = rot
            f = botfarm.farms.get(cid)
            if f is not None:
                f.info['assist_at'], f.info['assist_pos'] = now, (x, y, z, rot)
            # the siren on (the player's own from his chase: note_siren), the nitro while it charges at the HUV
            state = with_nitro(v, siren_state(), math.hypot(bvx, bvy) > botworld.top_speed(cid)[0] * 1.05)
            out[cid] = bot_move(v, move, cid, x, y, z, rot, (bvx, bvy, yr), True, t, state)
            v.errands.pop(cid, None)
            continue
        if botfarm.busy(cid):                               # farming on its own (botfarm): drawn where it drives
            got = botfarm.position(cid, n) if city_obj is not None else None
            if got:
                x, y, z, rot, sp = got
                h = botfarm.heading(cid)
                if h is None or abs(math.remainder(rot - h, 2 * math.pi)) < 0.02:
                    rot, yr, _ = turn(v, cid, rot)
                    h = rot
                else:                                       # drifting (Curva 100+): the body sideways, its own turn rate
                    prev = v.yaw.get(cid, rot)
                    yr = math.remainder(rot - prev, 2 * math.pi) / TICK
                    v.yaw[cid] = rot
                v.follow[cid] = (x, y, z, rot)
                fm = botfarm.farms.get(cid)
                siren = siren_state() if fm is not None and fm.kind == 'huv' and fm.leg in ('to_spawn', 'chase') else None
                state = with_nitro(v, siren, botfarm.boosting(cid, now))
                out[cid] = bot_move(v, move, cid, x, y, z, rot, (math.cos(h) * sp, math.sin(h) * sp, yr), bool(state), t,
                                    state)
            else:
                v.yaw.pop(cid, None)
            v.errands.pop(cid, None)
            continue
        if mode and mode[1] is None:                        # botctl mode: the area the player is in now
            mode = modes[cid] = (mode[0], car.area) + tuple(mode[2:])
        swap = bool(getattr(party, 'swap_req', None)) and cid in party.swap_req   # botctl swap (even the same model)
        if mode and mode[0] == 'return':                    # told to follow again after staying: back by itself
            del modes[cid]
            if len(mode) > 3:                               # back from a farm: from where it drove (city mode[2])
                if mode[2] == n and city_obj is not None:
                    v.follow[cid] = mode[3]
                else:
                    v.follow.pop(cid, None)
                    mode = (mode[0], -1)
            if mode[1] != car.area:                         # it stayed in another area: it is here with the player
                v.follow.pop(cid, None)
            elif e is None and cid in v.follow:
                e = v.errands[cid] = CarErrand(look, here if here in ('dome', 'neo') else 'city' if city_obj else 'away')
                e.pos, e.phase, e.swap = v.follow[cid], 'back', False
                if e.where == 'away':
                    del v.errands[cid]
                    e = None
            mode = None
        if mode and mode[0] == 'stay' and e is None and drawn[0] == look[0] and not swap:   # staying where it is
            status[cid] = 'Parado'
            if mode[1] != car.area or cid not in v.follow:
                continue                                    # it stayed in another area (or nowhere yet)
            x, y, z, rot = v.follow[cid]
            out[cid] = bot_move(v, move, cid, x, y, z, rot, (0.0, 0.0), False, t)
            continue
        if mode and mode[0] == 'stay' and mode[1] != car.area and e is None:
            v.shown_car[cid] = drawn = look                 # staying in another area: changed there
            party.swap_req.discard(cid)
            swap = False
        if e is None and (drawn[0] != look[0] or swap) and cid in v.follow:   # its car changed: off to change it
            if swap:
                party.swap_req.discard(cid)
            e = v.errands[cid] = CarErrand(look, here if here in ('dome', 'neo') else 'city' if city_obj else 'away')
            e.pos = v.follow[cid]
            if gs:
                from .botchat import say
                say(gs, 'party', bots_name(party, cid), rnd.choice(['Vou trocar de carro, ja volto!', 'Peraí, vou pegar o carro novo!',
                                                                    'Ja volto, vou trocar de carro.']))
            session.log.note(f'bots: party bot {cid} goes to change car ({drawn} -> {e.new_type}, {e.where})')
        elif e is None and drawn != look:                   # only its paint / colour: at once
            v.shown_car[cid] = look
            if swap:
                party.swap_req.discard(cid)
        if e is not None:
            try:
                got = errand_step(v, cid, e, now, x0, y0, z0, city_obj)
            except Exception as ex:                 # one bot's errand never takes the others away
                session.log.note(f'bots: party bot {cid} errand failed: {ex!r}')
                e.phase, got = 'done', None
            status[cid] = errand_status(e, now)
            if e.phase == 'done':
                del v.errands[cid]
                status.pop(cid, None)
                modes.pop(cid, None)                        # back by the player: it follows again
                v.shown_car[cid] = look
                if gs and e.swap:
                    from .botchat import say
                    say(gs, 'party', bots_name(party, cid), rnd.choice(['Voltei com o carro novo!', 'Pronto, carro novo!']))
            if got is not None:
                x, y, z, rot, sp = got
                e.pos = (x, y, z, rot)                      # its way's own heading (the next path starts from it)
                rot, yr, off = turn(v, cid, rot)
                if off > UTURN and e.run is not None and e.run.speed > UTURN_SPEED:
                    e.run.speed = UTURN_SPEED               # a U-turn: slowly, turning round on the spot
                    sp = min(sp, UTURN_SPEED)
                v.follow[cid] = (x, y, z, rot)
                out[cid] = bot_move(v, move, cid, x, y, z, rot, (math.cos(rot) * sp, math.sin(rot) * sp, yr), False, t)
            else:
                v.yaw.pop(cid, None)
            continue
        status.pop(cid, None)
        v.yaw.pop(cid, None)
        back, side = FORMATIONS.get(getattr(party, 'formation', 'padrao'), FOLLOW)[i]
        slot = behind(v.trail, back, side)                  # the formation spot
        cur = v.follow.get(cid)
        rep = replay(v.hist, now - DELAY * (i + 1)) if moving else None
        if rep is not None and math.hypot(rep[0] - x0, rep[1] - y0) < MIN_GAP * (i + 1):
            rep = None                                      # its replay point is still on the player: wait
        if rep is not None:                                 # moving: the player's own move DELAY x (i + 1) s ago
            x, y, z, rot, bvx, bvy, bstate = rep
            catch = GLIDE + math.hypot(vx, vy) + 15.0       # catches up with its replay point (it moves with the player)
            if cur and math.hypot(x - cur[0], y - cur[1]) > catch * TICK:     # coming from the formation: glide
                x, y, z, rot = glide(cur, (x, y, z, rot), catch)
                bstate = None
            # the player's own state then too (steering, drift smoke, lights: Rice PartyBotsCopyMyState)
            out[cid] = bot_move(v, move, cid, x, y, z, rot, (bvx, bvy), True, t, bstate)
        else:                                               # stopped (or waiting): to the formation spot
            target = slot if not moving or cur is None else cur
            x, y, z, rot = glide(cur, target) if cur else target
            still = (x, y) == tuple(target[:2])
            out[cid] = bot_move(v, move, cid, x, y, z, rot, (0.0, 0.0) if still else
                                (math.cos(rot) * GLIDE, math.sin(rot) * GLIDE) if cur else (0.0, 0.0), not still, t)
        v.follow[cid] = (x, y, z, rot)
    for cid in list(v.follow):
        if cid not in party_cids:
            del v.follow[cid]
    for cid in list(v.errands) + list(v.shown_car):      # out of the party: its errand ends there
        if cid not in party_cids:
            v.errands.pop(cid, None)
            v.shown_car.pop(cid, None)
    # this player's party bots for the other players in his area (user 2026-12-28 21:24: "nao esta aparecendo os bots do
    # outro jogador (party)": each player's party is drawn by his own view only); theirs here the same way
    for cid in party_cids:
        if cid in out and cid in v.follow:
            fx, fy, fz, frot = v.follow[cid]
            bvx, bvy = struct.unpack_from('<2f', out[cid], 0x28)
            SHARED[cid] = (car.area, fx, fy, fz, frot, bvx, bvy, now, id(session))
    for cid, (area, x, y, z, rot, bvx, bvy, at, owner) in list(SHARED.items()):
        if now - at > SHARED_KEEP:
            SHARED.pop(cid, None)
        elif owner != id(session) and area == car.area and cid not in out and cid in v.info:
            out[cid] = bot_move(v, move, cid, x, y, z, rot, (bvx, bvy), bvx * bvx + bvy * bvy > 0.25, t)
    parked = set()
    if here is not None:
        for cid, (place, x, y, z, rot, bvx, bvy, still) in botworld.W.pos.items():
            if place != here or cid in out or cid not in v.info:
                continue
            if (x - x0) ** 2 + (y - y0) ** 2 > VIEW * VIEW:
                continue
            # moving=False: no commands. With the player's "driving straight" state they fired nitro, smoke and brake
            # lights with the player's car (it was taken again and again: 159 different ones in one evening)
            out[cid] = bot_move(v, move, cid, x, y, z, rot, (bvx, bvy), False, t)
            if still:
                parked.add(cid)
    v.moves = {}
    seen = set()
    for cid, m in out.items():
        serial = v.info[cid][0]
        x, y = struct.unpack_from('<2f', m, POS)
        if (x - x0) ** 2 + (y - y0) ** 2 > VIEW * VIEW and cid not in party_cids:
            continue                                # (a party bot always: user 2026-12-06 "na party ele sempre aparece")
        seen.add(serial)
        v.moves[serial] = m[:MOVE]
        v.last_move[serial] = m[:MOVE]
        if cid in parked and serial in v.shown and now - v.last_sent.get(serial, 0) < 1.0:
            continue
        # a moving bot whose place did not change since the last send (its driver - botworld's tick, a farm's 0.1 s
        # sample - had not moved it yet): not sent again. With a newer time and its speed the client took it for a car
        # that stood still there and pulled it back from where it had driven it on (user 2026-12-09: "cada segundo
        # eles dao um pulo para tras", every bot; log: the same place again every ~1.5 s, 93 ms after the last)
        vx, vy = struct.unpack_from('<2f', m, 0x28)
        last_xy = v.__dict__.setdefault('sent_xy', {})
        if serial in v.shown and vx * vx + vy * vy > 0.25 and last_xy.get(serial) == (x, y) \
                and now - v.last_sent.get(serial, 0) < 1.0:
            continue
        last_xy[serial] = (x, y)
        v.last_sent[serial] = now
        session.to_client(Frame(0x221, m + bytes(6)))
    for serial in v.shown - seen:
        last = v.last_move.get(serial)
        if last:
            session.to_client(away_frame(last))
    v.shown = seen
    if city_obj is not None and setting('traffic_hits', 1):    # racing bots knock the traffic off (bottraffic)
        try:
            from . import bottraffic, botfarm as bf
            racers = []
            for cid, m in out.items():
                if cid in bf.farms or (cid in botworld.W.city.get(n, {}) and botworld.racer(cid)):
                    bx, by, bz = struct.unpack_from('<3f', m, POS)
                    bvx, bvy = struct.unpack_from('<2f', m, 0x28)
                    racers.append((v.info[cid][0], bx, by, bvx, bvy, bz))
            for car_id in bottraffic.check(session, v, car.area, racers):
                session.log.note(f'bots: a racing bot knocked traffic car {car_id} off')
            bottraffic.fly(session, v, TICK)
        except Exception as e:
            session.log.note(f'bots: traffic hit: {e!r}')
    hm = huv_moves(v, move, n, x0, y0, t) if city_obj is not None and setting('huv_in_game', 1) else {}
    shown_h = v.__dict__.setdefault('huv_shown', {})
    for key, m in hm.items():
        if key not in shown_h:
            session.log.note(f'bots: chase HUV {key[1] - HUV_SORT} (type {struct.unpack_from("<H", m, 6)[0]}) shown as '
                             f'car {key[0]}/{key[1]}')
        shown_h[key] = m[:MOVE]
        session.to_client(Frame(0x221, m + bytes(6)))
    for key in [k for k in shown_h if k not in hm]:
        session.to_client(away_frame(shown_h.pop(key)))
    v.huv_moves = {k: m[:MOVE] for k, m in hm.items()}


@on_open('native:area')
async def botcity_loop(session):
    """The bots this area connection's client sees."""
    try:
        while True:
            await asyncio.sleep(TICK)
            car = session.state.get('car')
            if not on() or car is None or car.area is None or not car.move or 'agent' in session.state:
                v = session.state.get('botcity')
                if v and v.shown:
                    clear(session, v)
                    v.area = None
                continue
            if car.area >= 100:                     # the Undercity / Neo City: no bots
                continue
            v = view_of(session)
            try:
                await step(session, v, car)
            except Exception as e:                  # never let the bots break the area connection
                session.log.note(f'bots in the city: {e!r}')
                await asyncio.sleep(5)
    finally:
        from . import botworld
        botworld.W.players.pop(id(session), None)
