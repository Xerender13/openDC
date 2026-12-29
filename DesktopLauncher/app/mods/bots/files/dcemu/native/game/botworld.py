"""Bots step 8: one world for all the bots (user 2026-12-06), local only, 2016 client.

The user's request: the Driver Dome holds at most 50 bots; they leave for a city or (level above 40) Neo City, and city
bots come in when there is room (or may not). A city bot going to the Dome looks for the nearest station, drives
there by the streets at its car's top speed (with its acceleration), waits 3 s in the station's area and goes in. And
the bots are not made again when the player enters the Dome, a shop or a city: one world for the whole run. Then (same
day): Neo City's base with bots driving, going to its shops, out on missions or back up to the Dome by the time tunnel.

Every bot (botcity.bot_cars: all of them, with their car and level) is in one place, kept from the server's start
(made on first use) until it stops:
- 'dome': a botcity.DomeDriver on botcity.dome_map() (Rice DomeMove: the Dome's points, the shops' red pads, the
  Battle Zone) or parked at a point. At most [bots] dome_bots (50) there (the party's bots not counted).
- 'neo': Neo City's base (Base ROAD, the Dome's floor B1: area neo_area 1), a DomeDriver on botcity.neo_map() (Rice's
  neo_dome_points.default.json, the base's red pads, its 2 mission gates and the time tunnel) or parked. Made with up
  to neo_bots (20) bots above level 40, and never more than that.
- ('city', n), n = 1-4 (Moon Palace, Koinonia, Cras, Oros: the cities with .tcs lanes): a Driver on the lanes
  (30-60 km/h, random turns: botcity.drive) or parked on a lane.
- 'mission': out on a Neo City mission (not drawn) until its time is up, then back into the base by a gate.
How they move between places:
- Out of the Dome: a Dome driver at one of its points takes a way out with [bots] dome_leave / 1000 (5: 0.5 %;
  Rice's 3 % came back after 60-300 s, here they stay away): above level 40 with neo_chance (35 %) the ramp down to
  the base (it comes out at NEO_SPAWN, by the time tunnel), else one of Rice's 4 ways to the city: a random city,
  where it starts at a random station, driving (a full base sends it to a city too).
- Out of the base: the same chance; 70 % to a mission (a gate at x = -300 / +300; gone mission_min..max s, 120-480,
  then back by a gate), 30 % up the time tunnel (it comes out at DOME_TUNNEL in the Dome; a full Dome: a mission).
  While the base has fewer than half its neo_bots, the Dome's bots take the ramp down twice as often (neo_chance).
- Into the Dome: every WORLD_CHECK s, while the Dome has room (with the bots already on their way), a city bot may set
  off ([bots] dome_come 60 %, else not this time): to the nearest station of its city (data.stations: the "Station n"
  icons) by the lanes (Dijkstra over the lanes' out lanes, lengths in metres), at its car's top speed (VehicleUpgrade
  Speed for its car and grade -> 140 + 0.9 x Speed km/h: V1 Kicker 169, a V9 one 284; *our scale*) and acceleration
  (2 + Accel / 30 m/s^2), down to 50 km/h for a sharp turn and braking (8 m/s^2) to stop in the station's lane spot.
  There it waits STATION_WAIT 3 s and goes in, if the Dome still has room (else it drives on); it comes into the Dome
  by one of its ways in, as a bot back from the city.
- Parked bots start driving now and then (once in PARK_LEAVE s on average).
Bots in a Battle Zone room or race (botzone.state_of) are not drawn; a Dome bot drives to the Battle Zone first.
The simulation runs every TICK s for every bot, whoever looks; botcity.step only draws the bots of the player's area
within its view.
"""
import asyncio
import heapq
import itertools
import math
import random
import time

from .. import context
from . import bots

TICK = 0.1
WORLD_CHECK = 5.0               # seconds between the "come into the Dome" checks
STATION_WAIT = 3.0              # seconds at the station before going in
STATION_REACH = 25.0            # metres: a station's lane spot farther than this is not its area
STATION_NEAR = 30.0             # m: this close to the station's point (any lane, its block), a bot drives in
LEG_SPEED = 7.0                 # m/s: from the lane into the station's area (its icon's point)
BRAKE = 8.0                     # m/s^2
TURN_SPEED = 50 / 3.6           # m/s: a sharp turn (more than 0.5 rad) at a lane's end
PARK_LEAVE = 600.0
INFO_REFRESH = 10.0             # seconds between reading the bots' cars again (changed in the launcher)              # seconds: a parked bot starts driving once in this long on average
CITIES = (1, 2, 3, 4)
rnd = random.Random()


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


class World:
    def __init__(self):
        self.ready = False
        self.info = {}          # cid -> (serial, car type, colour)
        self.level = {}         # cid -> level
        self.grade = {}         # cid -> car grade
        self.where = {}         # cid -> 'dome' | ('city', n) | 'neo' (the base) | 'mission'
        self.dome = {}          # cid -> DomeDriver | (x, y, z, rotation) parked
        self.neo = {}           # cid -> DomeDriver | parked: in Neo City's base (Base ROAD, area 1)
        self.city = {n: {} for n in CITIES}     # n -> {cid -> Driver | (x, y, z, rotation) parked}
        self.mission = {}       # cid -> until (time.monotonic): on a Neo City mission (not drawn)
        self.came = {}          # cid -> (city n, (lane, pos)): the station it went into the Dome by (leave_dome)
        self.pos = {}           # cid -> (place, x, y, z, rotation, vx, vy, parked) drawn this tick; place None: not seen
        self.players = {}       # area connection id -> (area, x, y)
        self.next_check = 0.0
        self.now = time.monotonic()  # the world's clock (tick's now)
        self.info_at = time.monotonic()
        self.car_id = {}             # cid -> its car id in use (bot_cars), to see the launcher change it
        self.task = None
        self.loading = None
        self.hold = set()            # cids held in the Dome by the Simular's lobby orders (botlobby)
        self.pause = {}              # cid -> world time: standing still until then (botdrift: buying its drift items)
        self.home = {}               # cid -> city: a player's kept bot with him out of the game stays in his mission's
                                     # city or the Dome (botoff.homes, user 2026-12-15)


W = World()


def neo_area():
    """The area of Neo City's base (Base ROAD) for the 2016 client: 1 (the user's drive on 2026-12-06 07:56)."""
    return int(setting('neo_area', 1))


def city_of(n):
    tc = getattr(context, 'city_traffic', None)
    return tc.city(n) if tc else None


def party_cids():
    """The bots of the parties of the players in the game now. A party stays in bots._parties when its player closes
    the game (it is there when he comes back); its bots are the world's again then (user 2026-12-22 19:28: stopped
    from the Mapa with the game closed, they were "Rodando em Moon Palace" but never drawn nor moved: skipped as party
    bots)."""
    online = bots.online_owners()
    return {b[0] for owner, p in bots._parties.items() if owner in online for b in p.bots}


def dome_count():
    party = party_cids()
    return sum(1 for cid in W.dome if cid not in party)


def inbound():
    return sum(1 for n in CITIES for d in W.city[n].values() if getattr(d, 'trip', None))


# ---- making the world ----------------------------------------------------------------------------------------------

async def ensure(log=None):
    """Make the world once: all the bots placed (Dome first, up to dome_bots; the rest in the cities and Neo City)."""
    if W.ready:
        return True
    if W.loading:
        await W.loading
        return W.ready
    W.loading = asyncio.get_running_loop().create_future()
    try:
        from .botcity import bot_cars
        cars = await bot_cars()
        grades = await bot_grades()
        W.info = {cid: (bots.serial_of(cid), c[2], c[3]) for cid, c in cars.items()}
        W.level = {cid: c[1] for cid, c in cars.items()}
        W.grade = grades
        pool = list(cars)
        rnd.shuffle(pool)
        cap = max(0, int(setting('dome_bots', 50)))
        party = party_cids()
        in_dome = [cid for cid in pool if cid not in party][:cap]
        place_dome(in_dome)
        rest = [cid for cid in pool if cid not in in_dome]
        high = [cid for cid in rest if W.level.get(cid, 1) > 40 and cid not in party]
        in_neo = high[:max(0, int(setting('neo_bots', 20)))]
        place_dome(in_neo, neo=True)
        rest = [cid for cid in rest if cid not in in_neo]
        cities = [n for n in CITIES if city_of(n) is not None and city_of(n).spawn]
        for i, cid in enumerate(rest):
            if cities:
                place_city(cid, cities[i % len(cities)], drive=rnd.random() < int(setting('city_driving', 75)) / 100)
            else:
                W.where[cid], W.mission[cid] = 'mission', W.now + rnd.uniform(60, 900)
        W.ready = True
        if log:
            log(f'bot world: {len(W.dome)} in the Driver Dome, '
                + ', '.join(f'{len(W.city[n])} in city {n}' for n in CITIES) + f', {len(W.neo)} in the Neo City base')
    finally:
        W.loading.set_result(True)
        W.loading = None
    return W.ready


async def bot_grades():
    db = context.db
    try:
        rows = await db.rows("SELECT a.CID, k.NUPGRADE FROM SKID_CHARACTER_TB a JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID"
                             " AND k.CID=a.CID AND k.CARID=a.CURCAR WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%'"
                             " AND a.STATE='P'", (db.server_id,))
        return {int(r[0]): int(r[1] or 1) for r in rows}
    except Exception:
        return {}


def place_dome(cids, neo=False):
    """Dome (or Neo City base) bots at the start: dome_driving % driving from a random point, the rest parked 10 m
    apart."""
    from .botcity import DomeDriver, dome_map, neo_map
    mp = neo_map() if neo else dome_map()
    pts, coll, key = mp.points, (W.neo if neo else W.dome), ('neo' if neo else 'dome')
    if not pts:
        return
    share = int(setting('dome_driving', 70)) / 100
    order = list(range(len(pts)))
    rnd.shuffle(order)
    used = []
    for cid in cids:
        W.where[cid] = key
        if rnd.random() < share:
            coll[cid] = DomeDriver(rnd.randrange(len(pts)), pts, mp, W.level.get(cid, 1))
            coll[cid].cid = cid
            continue
        k = next((k for k in order if all((pts[k][0] - u[0]) ** 2 + (pts[k][1] - u[1]) ** 2 > 100 for u in used)), None)
        if k is None:
            coll[cid] = DomeDriver(rnd.randrange(len(pts)), pts, mp, W.level.get(cid, 1))
            coll[cid].cid = cid
            continue
        p = pts[k]
        used.append(p)
        off = (rnd.random() * 2 - 1) * 1.5
        rot = p[3] if rnd.random() < 0.5 else p[3] + math.pi
        coll[cid] = (p[0] + math.sin(p[3]) * off, p[1] - math.cos(p[3]) * off, p[2], rot)


def place_city(cid, n, drive=True, at=None):
    """A bot into city n: driving (from at = (lane, pos), else a random lane spot) or parked on a lane."""
    from .botcity import Driver, lane_spot, lane_at
    city = city_of(n)
    if city is None or not city.spawn:
        W.where[cid], W.mission[cid] = 'mission', W.now + 300
        return
    got = at or lane_spot(city, 0.0, 0.0, 0, 1e7, [], 0)
    if not got:
        return
    W.where[cid] = ('city', n)
    if drive:
        W.city[n][cid] = Driver(got[0], got[1], (30 + rnd.random() * 30) / 3.6)
    else:
        W.city[n][cid] = lane_at(*got)


def come_in(cid, neo, x, y, inward=True, z=0.0):
    """A bot comes onto the Dome / the base at (x, y), facing its middle (or away from (x, y)'s way), driving."""
    from .botcity import DomeDriver, dome_map, neo_map, _nearest
    mp = neo_map() if neo else dome_map()
    pts = mp.points
    d = DomeDriver(0, pts, mp, W.level.get(cid, 1))
    cl = math.hypot(x, y) or 1.0
    cx, cy = -x / cl, -y / cl
    d.x, d.y, d.z = x + cx * 3, y + cy * 3, z
    d.dir, d.speed = math.atan2(cy, cx), 6.0
    d.target, d.recent = _nearest(pts, d.x, d.y, cx, cy), []
    d.hold = not neo and cid in W.hold          # botlobby: it stays in the Dome
    d.cid = cid
    W.where[cid] = 'neo' if neo else 'dome'
    (W.neo if neo else W.dome)[cid] = d


def enter_dome(cid, by=None):
    """Into the Dome: by one of its ways from the city (as a bot back from the city), or by=(x, y)."""
    from .botcity import DOME_EXITS
    x, y = by or rnd.choice(DOME_EXITS)
    come_in(cid, False, x, y)


def leave_dome(cid, kind):
    """A Dome bot out by a way out: down to Neo City's base ('neo', if it has room: neo_bots) or to a city: the city
    and station it came into the Dome by (W.came; user 2026-12-07: "gravar ultimo ponto dele onde entrou no station
    ... quando voltar, ele volta na aquela cidade e aquele station para nao ser tao aleatorio"), else a random city at
    one of its stations."""
    from .botcity import NEO_SPAWN
    W.dome.pop(cid, None)
    home = W.home.get(cid)
    if home is not None and city_of(home) is not None and city_of(home).spawn:     # a player's kept bot: his city
        W.came.pop(cid, None)
        place_city(cid, home, True, station_exit(home))
        return f'city {home} (its player\'s mission city)'
    if kind == 'neo' and len(W.neo) < max(0, int(setting('neo_bots', 20))):
        come_in(cid, True, *NEO_SPAWN)
        return 'the Neo City base'
    came = W.came.pop(cid, None)
    if came and city_of(came[0]) is not None and city_of(came[0]).spawn:
        place_city(cid, came[0], True, came[1])
        return f'city {came[0]} (its station)'
    n = out_city()
    if n is None:
        W.where[cid], W.mission[cid] = 'mission', W.now + 300
        return 'Neo City'
    place_city(cid, n, True, station_exit(n))
    return f'city {n}'


def leave_neo(cid, kind):
    """A base bot out: up the time tunnel to the Dome (if it has room, else a mission) or on a Neo City mission for
    mission_min..max s."""
    from .botcity import DOME_TUNNEL
    W.neo.pop(cid, None)
    if kind == 'tunnel' and dome_count() < max(0, int(setting('dome_bots', 50))):
        enter_dome(cid, DOME_TUNNEL)
        return 'the Driver Dome (time tunnel)'
    lo, hi = int(setting('mission_min', 120)), int(setting('mission_max', 480))
    W.where[cid], W.mission[cid] = 'mission', W.now + lo + rnd.random() * max(0, hi - lo)
    return 'a Neo City mission'


def take(cid):
    """A bot out of the world (botoff: the player's bot farming with him out of the game). -> (city n, (x, y, z, rot))
    where it was drawn in a city, or None."""
    p = W.pos.get(cid)
    got = (p[0][1], (p[1], p[2], p[3], p[4])) if p and isinstance(p[0], tuple) and p[0][0] == 'city' else None
    W.dome.pop(cid, None)
    W.neo.pop(cid, None)
    W.mission.pop(cid, None)
    for n in CITIES:
        W.city[n].pop(cid, None)
    W.pos.pop(cid, None)
    return got


def out_city():
    cities = [n for n in CITIES if city_of(n) is not None and city_of(n).spawn]
    return rnd.choice(cities) if cities else None


def station_exit(n):
    """A random station of city n: its lane spot (lane, pos), or None."""
    st = stations(n)
    if not st:
        return None
    spot = rnd.choice(list(st.values()))
    return spot[:2] if spot else None


# ---- stations and routes -------------------------------------------------------------------------------------------

_stations = {}


def stations(n):
    """{station number: (lane, pos, (x, y)) or None} of city n: the lane spot nearest each "Station n" icon."""
    if n in _stations:
        return _stations[n]
    from .botcity import lane_len, UNIT
    out = {}
    city = city_of(n)
    icons = getattr(context.data, 'stations', {}).get(n, {}) if getattr(context, 'data', None) else {}
    for num, (sx, sy, *_) in icons.items():
        best, bd = None, STATION_REACH ** 2
        for lane in (city.spawn if city else ()):
            pts = lane.points
            for k, p in enumerate(pts):
                dd = (p[0] - sx) ** 2 + (p[1] - sy) ** 2
                if dd < bd:
                    pos = min(k * (lane.delta or 1.0), lane_len(lane))
                    best, bd = (lane, pos, (sx, sy)), dd
        out[num] = best
    _stations[n] = out
    return out


def start_leg(d, now):
    """Stopped on the lane by the station: drive off it to the station's own point (the icon's, where a player gets the
    Station menu; user 2026-12-06: the bots stopped in front of the station, not in its area)."""
    from .botcity import lane_at
    x, y, z, rot = lane_at(d.lane, d.pos)
    sx, sy = d.trip[2][:2]
    dist = math.hypot(sx - x, sy - y)
    d.leg = (x, y, z, sx, sy, now, max(0.5, dist / LEG_SPEED), math.atan2(sy - y, sx - x) if dist > 0.5 else rot)
    d.speed = 0.0


def leg_at(d, now):
    """(x, y, z, rot, speed, done) on the way into the station's area."""
    x0, y0, z, sx, sy, t0, dur, rot = d.leg
    f = min(1.0, (now - t0) / dur)
    return x0 + (sx - x0) * f, y0 + (sy - y0) * f, z, rot, (0.0 if f >= 1 else LEG_SPEED), f >= 1


def route(city, lane, pos, target, tpos):
    """Lane ids after `lane` (the target's last) that lead to `target` (Dijkstra over the out lanes, metres; an
    intersection counts 20 m), or None."""
    from .botcity import lane_len, UNIT
    if lane is target and tpos >= pos:
        return []
    start = (lane.id, True)
    dist, prev, done = {start: 0.0}, {}, set()
    order = itertools.count()
    heap = [(0.0, next(order), start)]
    while heap:
        dd, _, key = heapq.heappop(heap)
        if key in done:
            continue
        done.add(key)
        lid, first = key
        if lid == target.id and not first:
            path = []
            while key != start:
                path.append(key[0])
                key = prev[key]
            return list(reversed(path))
        cur = city.lanes.get(lid)
        if cur is None:
            continue
        length = (lane_len(cur) - (pos if first else 0.0)) * UNIT
        for nid in cur.outs:
            nxt = city.lanes.get(nid)
            nk = (nid, False)
            if nxt is None or len(nxt.points) < 2 or nk in done:
                continue
            nd = dd + max(0.0, length) + 20.0
            if nd < dist.get(nk, float('inf')):
                dist[nk], prev[nk] = nd, key
                heapq.heappush(heap, (nd, next(order), nk))
        if len(done) > 50000:
            break
    return None


def top_speed(cid):
    """(top speed m/s, acceleration m/s^2) of a bot's car (VehicleUpgrade Speed / Accel; our scale)."""
    car = W.info.get(cid, (0, 0, 0))[1]
    up = context.data.upgrade.get((car, W.grade.get(cid, 1))) if getattr(context, 'data', None) else None
    speed, accel = (up['speed'], up['accel']) if up else (60, 60)
    try:                                    # the car: its V and its own Speed / Accel above it (parts, enhancement, ...);
        from .botstats import pilot_speed, pilot_accel, car_speed_mult, car_accel_mult   # the driver's Velocidade:
        ps, pa, ms, ma = pilot_speed(cid), pilot_accel(cid), car_speed_mult(cid), car_accel_mult(cid)  # how much of
    except Exception:                                                                  # it he uses (never more)
        ps = pa = ms = ma = 1.0
    return (140 + 0.9 * speed) / 3.6 * ms * ps, (2 + accel / 30) * ma * pa


def car_in_use(cid, car_id):
    """A bot's car in use changed by other means than botctl swap (the launcher's garage "use this car", a car given /
    taken): a party bot goes to change it as for the quick change (user 2026-12-06 18:18), even for the same model."""
    old = W.car_id.get(cid)
    W.car_id[cid] = car_id
    if old is None or not car_id or old == car_id:
        return
    for party in list(bots._parties.values()):
        if any(b[0] == cid for b in party.bots):
            party.swap_req.add(cid)


def racer(cid):
    """Half of the city's bots (setting city_racers %, 50) drive at their car's own speed, as on a station trip (user
    2026-12-06: "metade dos bots da cidade pode correr assim rapido, mas igual a regra do status do carro"); the
    others cruise at 30-60 km/h. The same bots always (by cid)."""
    return (int(cid) * 2654435761 >> 7) % 100 < int(setting('city_racers', 50))


def racer_speed(city, d, cid, dt):
    """A racer's speed: up to its top speed with its acceleration, slower before a sharp turn (its next lane picked
    now, so the turn is known)."""
    from .botcity import lane_len, UNIT
    if not d.route and d.lane.outs:
        d.route = [rnd.choice(d.lane.outs)]
    vmax, acc = top_speed(cid)
    want = vmax
    left = (lane_len(d.lane) - d.pos) * UNIT
    if turn_ahead(city, d) > 0.5:
        want = min(want, math.sqrt(TURN_SPEED ** 2 + 2 * BRAKE * max(0.0, left - 5)))
    want = min(want, lane_curve_limit(city, d, want))
    if want > d.speed:
        d.speed = min(want, d.speed + acc * dt)
    else:
        d.speed = max(want, d.speed - BRAKE * dt)


def lane_curve_limit(city, d, vtop):
    """The speed that makes the bends of the lane ahead (and of the next one on its route): botroad's curve rule
    over the lane points within botroad.LOOK m (a racer took the curved lanes at full speed, user 2026-12-06 19:15)."""
    from .botcity import lane_at, lane_len, UNIT
    from . import botroad
    x, y, z, _ = lane_at(d.lane, d.pos)
    pts, k0 = [(x, y, z)], int(d.pos / (d.lane.delta or 1.0)) + 1
    pts += [tuple(p[:3]) if len(p) > 2 else (p[0], p[1], z) for p in d.lane.points[k0:k0 + 8]]
    nxt = city.lanes.get(d.route[0]) if d.route else None
    if nxt is not None:
        pts += [tuple(p[:3]) if len(p) > 2 else (p[0], p[1], z) for p in nxt.points[:6]]
    if len(pts) < 3:
        return vtop
    run = botroad.PathRun(pts, vtop, 1.0)
    return run.curve_limit(run.seg(0)[2], vtop)


# ---- the cruising city bots keep their distance (user 2026-12-10 07:29: "corrigir os bots que fica andando, eles agora
# respeita o espaco, se tiver um carro a frente, muda de faixa ou fica atras ate sair, sinal vermelho o bot para e volta
# andar"). The city traffic (city_traffic.AreaTraffic) runs on the same .tcs lanes, so on its lane and the next one a
# bot sees the traffic cars (of the city's running areas), the other city bots and the signals (the area's signal time;
# amber / red: it stops SIGNAL_STOP m before it when it still can), and brakes to stand CAR_GAP m behind / before them;
# it waits there and drives on when the way is free. The racers (racer()) do not: they go through (user: the traffic
# they hit flies off - not done yet).
CAR_GAP = 8.0           # m behind a car ahead
SIGNAL_STOP = 4.0       # m before a red signal
LOOK = 90.0             # m it looks ahead (its lane and the next)
CRUISE_ACC = 3.0        # m/s2 back to its cruise speed


def traffic_areas(n):
    """The running traffic areas of city n (their cars on its lanes)."""
    tc = getattr(context, 'city_traffic', None)
    city = city_of(n)
    if tc is None or city is None:
        return []
    return [at for at in list(getattr(tc, 'areas', {}).values()) if getattr(at, 'city', None) is city
            and hasattr(at, 'lane_cars')]


def bots_on_lanes(n):
    """lane id -> [(position, cid)] of city n's driving bots."""
    out = {}
    for cid, d in W.city[n].items():
        if not isinstance(d, tuple) and getattr(d, 'lane', None) is not None and d.gap is None:
            out.setdefault(d.lane.id, []).append((d.pos, cid))
    return out


def room_ahead(city, d, cid, areas, bots):
    """Metres to where d must stand still at the latest (a car or bot ahead, an amber / red signal), within LOOK m on
    its lane and the next one; None if the way is free."""
    from .botcity import lane_len, UNIT
    best = None
    lane, pos, base = d.lane, d.pos, 0.0
    if d.gap is not None:                           # crossing to the next lane: it looks from that lane's start
        (ax, ay, _), (bx, by, _), done, total = d.gap
        base, pos = total - done, -1.0
    sig_t = areas[0].t if areas else None
    for depth in (0, 1):
        if lane is None or base > LOOK:
            break
        if sig_t is not None:
            for spos, sig in getattr(lane, 'signals', ()):
                if spos > pos and city.light(sig, sig_t) != 'G':
                    dist = base + (spos - pos) * UNIT - SIGNAL_STOP
                    if dist >= d.speed * d.speed / (2 * BRAKE) - 1:     # it can still stop: it does
                        best = dist if best is None else min(best, dist)
                    break
        for at in areas:
            for o in at.lane_cars.get(lane.id, ()):
                if o.pos > pos:
                    dist = base + (o.pos - pos) * UNIT - CAR_GAP
                    best = dist if best is None else min(best, dist)
                    break
        for bpos, bcid in bots.get(lane.id, ()):
            if bcid != cid and bpos > pos:
                dist = base + (bpos - pos) * UNIT - CAR_GAP
                best = dist if best is None else min(best, dist)
        base += (lane_len(lane) - max(pos, 0.0)) * UNIT
        if depth == 0:
            if not d.route and lane.outs and base < LOOK:          # its next turn picked now, to look into it
                d.route = [rnd.choice(lane.outs)]
            lane = city.lanes.get(d.route[0]) if d.route else None
            pos = -1.0
    return best


def keep_distance(city, d, cid, areas, bots, dt):
    """A cruising bot's speed: its cruise speed, braking to stop before what is ahead (room_ahead)."""
    if d.cruise is None:
        d.cruise = d.speed if d.speed > 1.0 else (30 + rnd.random() * 30) / 3.6
    want = d.cruise
    room = room_ahead(city, d, cid, areas, bots)
    if room is not None:
        want = min(want, math.sqrt(2 * BRAKE * 0.6 * max(0.0, room)))
    if want > d.speed:
        d.speed = min(want, d.speed + CRUISE_ACC * dt)
    else:
        d.speed = max(want, d.speed - BRAKE * dt)
    if d.speed < 0.3 and (room is not None and room < 0.5):
        d.speed = 0.0


def start_trip(cid, n, d):
    """A city driver sets off to its city's nearest station (by the lanes). -> True if it has a way there."""
    from .botcity import lane_at
    city = city_of(n)
    x, y = lane_at(d.lane, d.pos)[:2]
    spots = sorted((s for s in stations(n).values() if s), key=lambda s: (s[2][0] - x) ** 2 + (s[2][1] - y) ** 2)
    for lane, tpos, xy in spots[:3]:
        r = route(city, d.lane, d.pos, lane, tpos)
        if r is not None:
            d.route, d.trip = r, (lane, tpos, xy)
            d.vmax, d.acc = top_speed(cid)
            d.leg, d.wait = None, None
            d.gap = None if d.gap and r else d.gap
            return True
    return False


def turn_ahead(city, d):
    """The turn (radians) from d's lane to the next one of its route, or 0."""
    from .botcity import lane_at, lane_len
    if not d.route:
        return 0.0
    nxt = city.lanes.get(d.route[0])
    if nxt is None or len(nxt.points) < 2:
        return 0.0
    a = lane_at(d.lane, lane_len(d.lane))[3]
    b = lane_at(nxt, 0.0)[3]
    return abs(math.remainder(b - a, 2 * math.pi))


def trip_speed(city, d, dt):
    """The speed of a driver on its way to a station: top speed, slower before a sharp turn, braking to stop at it."""
    from .botcity import lane_len, UNIT
    want = d.vmax
    left = (lane_len(d.lane) - d.pos) * UNIT
    if turn_ahead(city, d) > 0.5:
        want = min(want, math.sqrt(TURN_SPEED ** 2 + 2 * BRAKE * max(0.0, left - 5)))
    lane, tpos, _ = d.trip
    if d.lane is lane and not d.route:
        to_go = (tpos - d.pos) * UNIT
        want = min(want, math.sqrt(2 * BRAKE * max(0.0, to_go)))
    if want > d.speed:
        d.speed = min(want, d.speed + d.acc * dt)
    else:
        d.speed = max(want, d.speed - BRAKE * dt)


# ---- the simulation ------------------------------------------------------------------------------------------------

def paused(cid, place, d, now, pos):
    """A bot stopped where it was drawn (botdrift: 10 s before buying its drift items) -> True (pos has it standing)."""
    until = W.pause.get(cid)
    if until is None:
        return False
    if now >= until:
        del W.pause[cid]
        return False
    last = W.pos.get(cid)
    if last is None or last[0] != place:
        return False
    if hasattr(d, 'speed'):
        d.speed = 0.0
    pos[cid] = (place, last[1], last[2], last[3], last[4], 0.0, 0.0, False)
    return True


def tick(now, dt=TICK, log=None):
    """One step for every bot; W.pos what to draw."""
    W.now = now
    from .botcity import dome_map, neo_map, dome_move, zone_dome, drive, lane_at, UNIT, DomeDriver, _nearest, NEO_WAYS
    from . import botzone
    party = party_cids()
    from .botfarm import zone_wait                  # a race from the lobby: to the Battle Zone's door before its room
    zone = {cid: botzone.state_of(cid) or zone_wait(cid) for cid in W.where}
    pos = {}
    for key, coll, mp, area in (('dome', W.dome, dome_map(), 0), ('neo', W.neo, neo_map(), neo_area())):
        pts = mp.points
        if not pts:
            continue
        player = next(((x, y) for a, x, y in W.players.values() if a == area), (99999.0, 99999.0))
        for cid, d in list(coll.items()):
            if isinstance(d, tuple):
                if rnd.random() < dt / PARK_LEAVE and not zone.get(cid):     # a parked bot drives off
                    nd = DomeDriver(_nearest(pts, d[0], d[1], math.cos(d[3]), math.sin(d[3])), pts, mp,
                                    W.level.get(cid, 1))
                    nd.x, nd.y, nd.z, nd.dir = d[0], d[1], d[2], d[3]
                    nd.cid = cid
                    coll[cid] = nd
                else:
                    pos[cid] = (key, d[0], d[1], d[2], d[3], 0.0, 0.0, True)
                continue
            if paused(cid, key, d, now, pos):
                continue
            zone_dome(d, zone.get(cid), now)
            got = dome_move(d, pts, dt, player[0], player[1], now)
            if d.errand is not None and not d.errand_on and d.at_shop and d.inside_until is not None:
                from . import botshop                   # in its shop: what it came for (user 2026-12-11)
                botshop.arrived(cid, d, now, log)
            if got is None:
                if d.place is not None and d.place[3] and not d.zone and d.inside_until is not None:   # a way out
                    from . import botlobby
                    if botlobby.is_held(cid) and not botlobby.at_way_out(cid):
                        continue                        # a player's bot let go there: back to him (botlobby)
                    to = (leave_dome if key == 'dome' else leave_neo)(cid, d.place[0])
                    if log:
                        log(f'bot world: {W.info.get(cid, (0,))[0]:#x} left the '
                            f'{"Driver Dome" if key == "dome" else "Neo City base"} for {to}')
                continue
            x, y, z, rot, sp = got
            pos[cid] = (key, x, y, z, rot, math.cos(rot) * sp, math.sin(rot) * sp, False)
    for n in CITIES:
        city = city_of(n)
        if city is None:
            continue
        areas = traffic_areas(n)
        lane_bots = bots_on_lanes(n)
        for cid, d in list(W.city[n].items()):
            if isinstance(d, tuple):
                if rnd.random() < dt / PARK_LEAVE:                  # a parked bot drives off
                    from .botcity import lane_spot
                    got = lane_spot(city, d[0], d[1], 0, 40, [], 0)
                    if got:
                        place_city(cid, n, True, got)
                        continue
                pos[cid] = (('city', n), d[0], d[1], d[2], d[3], 0.0, 0.0, True)
                continue
            if paused(cid, ('city', n), d, now, pos):
                continue
            trip = getattr(d, 'trip', None)
            if trip and getattr(d, 'leg', None) and d.wait is None:   # off the lane into the station's area
                x, y, z, rot, sp, done = leg_at(d, now)
                if done:
                    d.wait = now + STATION_WAIT
                pos[cid] = (('city', n), x, y, z, rot, math.cos(rot) * sp, math.sin(rot) * sp, False)
                continue
            if trip and d.wait is not None:                     # at the station: 3 s, then in (or on, if full)
                x, y, z, rot = leg_at(d, now)[:4] if getattr(d, 'leg', None) else lane_at(d.lane, d.pos)
                if now >= d.wait:
                    if (dome_count() < max(0, int(setting('dome_bots', 50))) or cid in W.hold) and not zone.get(cid):
                        del W.city[n][cid]
                        W.came[cid] = (n, trip[:2])          # it comes back out there (leave_dome)
                        enter_dome(cid)
                        if log:
                            log(f'bot world: {W.info.get(cid, (0,))[0]:#x} went into the Driver Dome from city {n}')
                        continue
                    d.trip, d.route, d.wait, d.leg = None, [], None, None     # full: back on the lane, on
                    d.speed = (30 + rnd.random() * 30) / 3.6
                pos[cid] = (('city', n), x, y, z, rot, 0.0, 0.0, False)
                continue
            if trip:
                trip_speed(city, d, dt)
                lane, tpos, sxy = trip
                bx, by = lane_at(d.lane, d.pos)[:2]
                if math.hypot(sxy[0] - bx, sxy[1] - by) < STATION_NEAR or \
                        d.lane is lane and not d.route and (d.pos + d.speed * dt / UNIT >= tpos or d.speed < 0.3
                                                            and (tpos - d.pos) * UNIT < 2.0):
                    d.pos = tpos
                    start_leg(d, now)
                    x, y, z, rot = lane_at(d.lane, d.pos)
                    pos[cid] = (('city', n), x, y, z, rot, 0.0, 0.0, False)
                    continue
            if not trip and racer(cid):
                racer_speed(city, d, cid, dt)
            elif not trip and int(setting('city_keep_distance', 1)):
                keep_distance(city, d, cid, areas, lane_bots, dt)
            x, y, z, rot = drive(None, d, city, dt, x0=0.0, y0=0.0)       # (it takes its route's lanes)
            if trip and not d.route and d.lane is not trip[0]:
                if not start_trip(cid, n, d):                   # off its way (a dead end): a new one, or none
                    d.trip, d.route = None, []
            pos[cid] = (('city', n), x, y, z, rot, math.cos(rot) * d.speed, math.sin(rot) * d.speed, False)
    for cid, until in list(W.mission.items()):                  # back from a mission: in by a base gate
        if now >= until:
            del W.mission[cid]
            _, gx, gy = rnd.choice([w for w in NEO_WAYS if w[0] == 'mission'])
            come_in(cid, True, gx, gy)
            if log:
                log(f'bot world: {W.info.get(cid, (0,))[0]:#x} came back from a Neo City mission')
    for cid in party:
        if cid not in W.hold:                                   # a held party bot: drawn by the world (botlobby)
            pos.pop(cid, None)
    from .botcity import _party_farm
    for cid, z in zone.items():
        if z and not (z == 'room' and _party_farm(cid)):
            # a player's race bot stays in sight while its room waits: driving to the Battle Zone's door, parked there
            # (dome_move gives no place once it is in); user 2026-12-26 19:02: "eles nao apareceram indo, sumiram"
            pos.pop(cid, None)
    from . import botfarm                                       # city bots doing deliveries (botfarm.world_pick)
    if int(setting('city_delivery', 6)) > 0:
        botfarm.world_pick(now)
    pos.update(botfarm.world_positions(now))
    W.pos = pos
    if W.hold:
        from . import botlobby                                  # the Simular's lobby orders
        botlobby.tick(now)
    if now >= W.next_check:
        W.next_check = now + WORLD_CHECK
        come(now, log)


def come(now, log=None):
    """City bots set off for the Dome while it has room (dome_come %: or not, this time)."""
    room = max(0, int(setting('dome_bots', 50))) - dome_count() - inbound()
    if room <= 0:
        return
    party = party_cids()
    cands = [(n, cid, d) for n in CITIES for cid, d in W.city[n].items()
             if not isinstance(d, tuple) and not getattr(d, 'trip', None) and cid not in party and cid not in W.hold]
    rnd.shuffle(cands)
    for n, cid, d in cands[:min(room, 2)]:
        if rnd.random() >= int(setting('dome_come', 60)) / 100:
            continue
        if start_trip(cid, n, d) and log:
            st = d.trip[2]
            log(f'bot world: {W.info.get(cid, (0,))[0]:#x} drives to the station at ({st[0]:.0f}, {st[1]:.0f}) of '
                f'city {n} for the Driver Dome ({len(d.route)} lanes, top {d.vmax * 3.6:.0f} km/h)')


async def loop(log):
    last = time.monotonic()
    while True:
        await asyncio.sleep(TICK)
        now = time.monotonic()
        try:
            if W.ready:
                tick(now, min(0.5, now - last), log)
                from . import botshop                   # the bots' shop plans (every botshop.REFRESH s)
                await botshop.refresh(now, log)
                from . import botdrift                  # their 7-day drift items (botdrift)
                await botdrift.tick(now, log)
                from . import botlooks
                await botlooks.refresh_paints()        # the bots' paints from the database (every 30 s)
                if now - W.info_at >= INFO_REFRESH:     # their cars (changed in the launcher: a party bot goes to change)
                    W.info_at = now
                    from .botcity import bot_cars
                    # the grade too: read once at the start, a car changed later kept the old car's grade (the speed
                    # of its V): Hikari99's EX-AERO V9 ran the Pizza in 92-96 s instead of 52 (user 2026-12-07 19:12)
                    W.grade.update(await bot_grades())
                    for cid, c in (await bot_cars()).items():
                        W.info[cid] = (bots.serial_of(cid), c[2], c[3])
                        W.level[cid] = c[1]
                        car_in_use(cid, c[4] if len(c) > 4 else 0)
        except Exception as e:                                  # never let the bots break the server
            log(f'bot world: {e!r}')
            await asyncio.sleep(2)
        last = now


def start(log):
    if W.task is None or W.task.done():
        W.task = asyncio.ensure_future(loop(log))
