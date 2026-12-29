"""The traffic a racing bot hits flies off (user 2026-12-10 07:29 / 07:42: "os que corre, se estiver algum trafico na
frente dele e bater, o trafico vai sair voando e cair", the idea from the HUVs and the rush). EXPERIMENTAL, not yet
seen in game.

When a player hits a traffic car his client sends what the area relays to the others (area.relay_near), measured in
the 2026-12-09 logs (player serial 4):
  0x220 JumpFreeTrafficVehicle (payload 0x50): the hit;
  0x223 MoveFreeTrafficVehicle (payload 0x34): then, every ~13 ms while it moves (every 0.5 s once it lies still);
both: u16 traffic car id, u16 the hitter's serial, u32 (18 / 27 in the logs: taken as the car's model), f32 x, y, z,
f32 yaw (it spins: 0.168 -> 0.409 rad in 0.24 s), f32 vx, vy, vz (m/s, of the last push), f32 0, u32 tick of the
last push, u32 tick now, u32 tick of the hit; 0x220 then 7 f32 (zeros at the hit, e.g. -1.516 -8.35 later: not
known, sent as zeros).
Here the server is the hitter's client: a bot drawn to the player (botcity) that races (a farm bot, a world racer)
at more than MIN_SPEED and comes within HIT_RANGE of a traffic car of the player's area (city_traffic.AreaTraffic,
its position now extrapolated along its lane) knocks it off: the car leaves the traffic (AreaTraffic.wreck, placed
elsewhere after WRECK_S s and not sent as 0x2bd meanwhile); the server flies it (thrown ahead and up from the bot's
velocity, spinning, gravity, sliding on landing) and sends 0x220 then 0x223 every tick to the player for FLY_S s.
"""
import math
import random
import struct
import time

from .. import context

HIT_RANGE = 3.0         # m between the bot and the traffic car (a lane is ~3.5 m wide: not the next lane's)
MIN_SPEED = 12.0        # m/s
WRECK_S = 15.0          # s the car stays out of the traffic
FLY_S = 4.0             # s its flight / slide is sent
GRAVITY = 9.8
FRICTION = 6.0          # m/s2 sliding on the ground

rnd = random.Random()


class Flying:
    __slots__ = ('car', 'serial', 'x', 'y', 'z', 'ground', 'yaw', 'spin', 'vx', 'vy', 'vz', 'hit_tick', 'since',
                 'last')

    def __init__(self, car, serial, x, y, z, yaw, vx, vy, vz, spin, hit_tick):
        self.car, self.serial = car, serial
        self.x, self.y, self.z, self.ground, self.yaw = x, y, z, z, yaw
        self.vx, self.vy, self.vz, self.spin = vx, vy, vz, spin
        self.hit_tick, self.since, self.last = hit_tick, time.monotonic(), time.monotonic()


def _tick():
    from .. import tick                             # the server tick (the traffic's 0x2bd time)
    return tick() & 0xffffffff


def car_now(at, car):
    """(x, y, z, yaw) of a traffic car now: its last step's position, on along its lane at its speed."""
    from ..tcs import UNIT
    dt = max(0.0, min(1.5, time.monotonic() - getattr(at, 'stepped_at', time.monotonic())))
    v = max(0.0, car.v + 0.5 * car.a * dt) if car.a > -50 else 0.0
    pos = min(car.pos + v * dt / UNIT, car.lane.end)
    x, y = car.lane.at(pos)[:2]
    x2, y2 = car.lane.at(min(pos + 0.05, car.lane.end))[:2]
    yaw = math.atan2(y2 - y, x2 - x) if (x2, y2) != (x, y) else 0.0
    return x, y, yaw


def frame(fl, now_tick, kind):
    from ...wire import Frame
    head = struct.pack('<HHI4f4f3I', fl.car.id, fl.serial, int(fl.car.model) & 0xffffffff, fl.x, fl.y, fl.z, fl.yaw,
                       fl.vx, fl.vy, fl.vz, 0.0, now_tick, now_tick, fl.hit_tick)
    if kind == 0x220:
        head += bytes(28)
    return Frame(kind, head)


def check(session, v, area, racers):
    """racers: [(serial, x, y, vx, vy, z)] of the racing bots drawn this tick. -> the traffic cars hit now."""
    tc = getattr(context, 'city_traffic', None)
    at = getattr(tc, 'areas', {}).get(area) if tc else None
    if at is None or not hasattr(at, 'wreck'):
        return []
    flying = v.__dict__.setdefault('flying', [])
    hit = []
    for serial, bx, by, bvx, bvy, ground_z in racers:
        sp = math.hypot(bvx, bvy)
        if sp < MIN_SPEED:
            continue
        for car, cx, cy in at.xy:
            if car.wreck is not None or abs(cx - bx) > 40 or abs(cy - by) > 40:
                continue
            x, y, yaw = car_now(at, car)
            if (x - bx) ** 2 + (y - by) ** 2 > HIT_RANGE * HIT_RANGE:
                continue
            if (x - bx) * bvx + (y - by) * bvy < -sp:          # it is behind the bot: not hit by it
                continue
            k = 0.85 + 0.15 * rnd.random()             # thrown ahead and up, a little aside
            side = (rnd.random() - 0.5) * 0.6
            vx = bvx * k - bvy * side
            vy = bvy * k + bvx * side
            vz = 4.0 + sp * 0.18
            now_tick = _tick()
            fl = Flying(car, serial, x, y, ground_z, yaw, vx, vy, vz, (rnd.random() - 0.5) * 8.0, now_tick)
            at.wreck(car, time.monotonic() + WRECK_S)
            flying.append(fl)
            session.to_client(frame(fl, now_tick, 0x220))
            hit.append(car.id)
            break
    return hit


def fly(session, v, dt):
    """The flying / sliding traffic cars on, sent as 0x223; done after FLY_S s."""
    flying = v.__dict__.get('flying')
    if not flying:
        return
    now = time.monotonic()
    now_tick = None
    for fl in list(flying):
        if now - fl.since > FLY_S or fl.serial not in v.shown:
            # done, or its hitter's car is gone from the client (0x226): a 0x223 naming a removed car crashed the
            # client (user 2026-12-16 08:04: 0x226 for 0x772f, then nine 0x223 with it, the client silent at once)
            flying.remove(fl)
            continue
        step = max(0.0, min(0.5, now - fl.last))
        fl.last = now
        if fl.z > fl.ground or fl.vz > 0:              # in the air
            fl.vz -= GRAVITY * step
            fl.z += fl.vz * step
            fl.yaw += fl.spin * step
            if fl.z <= fl.ground:                       # lands: bounces a little, slides
                fl.z = fl.ground
                fl.vz = -fl.vz * 0.25 if fl.vz < -3 else 0.0
                fl.spin *= 0.5
        else:
            sp = math.hypot(fl.vx, fl.vy)
            if sp > 0:
                k = max(0.0, sp - FRICTION * step) / sp
                fl.vx, fl.vy = fl.vx * k, fl.vy * k
            fl.yaw += fl.spin * step
            fl.spin *= max(0.0, 1 - 2 * step)
        fl.x += fl.vx * step
        fl.y += fl.vy * step
        if now_tick is None:
            now_tick = _tick()
        session.to_client(frame(fl, now_tick, 0x223))
