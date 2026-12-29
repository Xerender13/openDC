"""Bots: the roads of a city as one free graph, for a party bot's car errand (user 2026-12-06: "eles pode trocar de
faixa, e pegar faixa invertida se precisar"; then 17:52: "nao quero que ele pega contra mao ... ele pode trocar de
faixa do contramao e voltar para atras, mas jamais andar na contra mao"; coming back "ele nao para, continua correndo
para o ultimo ponto onde eu estava, ate perceber que estou em movimento, vai atras de mim").

The lanes of the city's .tcs (city_traffic.City: Lane.points ~28 m apart) give the nodes; edges, one way: along each
lane in its direction only and a lane's last point to its out lanes' first points; both ways: any two points of
different lanes within LINK metres and CLIMB metres of height (a lane change; onto the lane of the other direction it
is a U-turn, then on in that lane's direction). A* over it from a point (the first node ahead of the car) to a point
-> the waypoints to drive (the start, the nodes, the end).

PathRun drives such waypoints at a car's top speed and acceleration (botworld.top_speed), slower before a sharp
corner (TURN_SPEED), braking to a stop at the end only when told (the station); a new path can take over without
stopping (keep the speed).
"""
import heapq
import random
import itertools
import math

LINK = 16.0                 # m: points of two lanes this close are joined (a lane change / the opposite lane)
LANE_CHANGE = 40.0          # m: what a lane change costs on top of its length
CLIMB = 3.0                 # m: ... at this height difference at most (not onto a bridge above)
CELL = 40.0                 # m: the nearest-point grid
BRAKE = 8.0                 # m/s^2
TURN_SPEED = 45 / 3.6       # m/s: a corner of more than 0.5 rad
SMOOTH = 4.0                # m: waypoints this close to a straight line between their neighbours are dropped
LOOK = 160.0                # m: curves this far ahead are braked for
CURVE = 60.0                # m: the turn of a curve is summed over this length
BOOST_STRAIGHT = 120.0      # m: a straight this long gets the booster (PathRun.boost: the farm's time attack)
NITRO_CURVE = 2.0           # x a curve's speed with the nitro on (user 2026-12-10)
# The player's booster (user 2026-12-10 07:20, log 20261210-071249, cars 80 and 32): full, it lasts ~3.5 s; 14 s after
# it was used up it had refilled 0.3 s (on its own: full in ~160 s); "6 drifts longos para encher a minha barra, mas tem
# o drift curto que enche bem um pouco". A long drift (~90 degrees) fills 1/6 of it: DRIFT_FILL of the gauge a radian.
DRIFT_FILL = 1.0 / 6 / (math.pi / 2)
DRIFT_MIN = 12.0            # m/s: slower, a turn is no drift
NITRO_START = 1.0           # used up, it is used again only full (user 2026-12-10 07:57; 0.3 before)
COMBO_GAP, COMBO_STEP = 4.0, 0.25   # s between drifts of a combo; each drift of it fills +25 % more (up to +100 %)
TRICK_EVERY = 100.0         # m driven fast (over DRIFT_MIN) between two rolls of the city's other nitro sources:
TRICKS = (('raspao', 0.06, 1 / 10),         # a near miss of a traffic car: 1/10 of the gauge
          ('contramao', 0.03, 1 / 8),       # a stretch on the wrong way
          ('rampa', 0.004, 1.0))            # a ramp truck: all of it
_graphs = {}


class Graph:
    def __init__(self, city=None, points=None, link=None):
        """city: its lanes (one way); points: a free floor (the Driver Dome's / the Neo City base's driving points,
        botcity.dome_map: ~7.5 m apart), every two within `link` m joined both ways."""
        self.pts = []           # (x, y, z)
        self.adj = []           # [(j, metres)]
        if points is not None:
            for p in points:
                self.pts.append((p[0], p[1], p[2] if len(p) > 2 else 0.0))
                self.adj.append([])
            self.index()
            self.near_links(link or 12.0, lambda d: d, any_lane=True)
            return
        first, last = {}, {}
        self.lane_of = []
        for lane in city.lanes.values():
            if len(lane.points) < 2:
                continue
            ids = []
            for p in lane.points:
                ids.append(len(self.pts))
                self.pts.append((p[0], p[1], p[2] if len(p) > 2 else 0.0))
                self.adj.append([])
                self.lane_of.append(lane.id)
            for a, b in zip(ids, ids[1:]):
                self.join(a, b, both=False)             # in the lane's direction only
            first[lane.id], last[lane.id] = ids[0], ids[-1]
        for lane in city.lanes.values():
            if lane.id not in last:
                continue
            for nid in lane.outs:
                if nid in first:
                    self.join(last[lane.id], first[nid], both=False)
        self.index()
        # a lane change costs LANE_CHANGE m more than driving on: a bot keeps its lane unless the way needs another
        # (user 2026-12-06 18:04: they changed lanes after the player's every lane change)
        self.near_links(LINK, lambda d: d * 1.5 + LANE_CHANGE, any_lane=False)

    def index(self):
        self.grid = {}
        for i, (x, y, _) in enumerate(self.pts):
            self.grid.setdefault((int(x // CELL), int(y // CELL)), []).append(i)

    def near_links(self, link, cost, any_lane):
        for (cx, cy), cell in self.grid.items():
            near = [j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in self.grid.get((cx + dx, cy + dy), ())]
            for i in cell:
                xi, yi, zi = self.pts[i]
                for j in near:
                    if j <= i or (not any_lane and self.lane_of[i] == self.lane_of[j]):
                        continue
                    xj, yj, zj = self.pts[j]
                    d = math.hypot(xj - xi, yj - yi)
                    if d < link and abs(zj - zi) < CLIMB:
                        self.join(i, j, cost(d))

    def join(self, a, b, cost=None, both=True):
        if cost is None:
            cost = math.dist(self.pts[a][:2], self.pts[b][:2])
        self.adj[a].append((b, cost))
        if both:
            self.adj[b].append((a, cost))

    def nearest(self, x, y):
        """The nearest point: rings of grid cells outwards, the best of all rings so far (until 2026-12-13 each ring
        forgot the ones before: a point of the next ring won over a nearer one in the car's own cell, e.g. Moon Palace
        Station 2's deliveries started 71 m back up the lane instead of 22 m away and turned round at the station)."""
        cx, cy = int(x // CELL), int(y // CELL)
        best, bd = None, float('inf')
        for r in range(0, 40):
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    for i in self.grid.get((cx + dx, cy + dy), ()):
                        d = (self.pts[i][0] - x) ** 2 + (self.pts[i][1] - y) ** 2
                        if d < bd:
                            best, bd = i, d
            if best is not None and math.sqrt(bd) <= r * CELL:
                return best
            if best is not None and r >= 2:
                return best
        return None

    def ahead(self, x, y, rot):
        """The nearest point within 40 m in front of a car at (x, y) heading rot (so it does not drive back to the
        point it just passed), else the nearest."""
        fx, fy = math.cos(rot), math.sin(rot)
        cx, cy = int(x // CELL), int(y // CELL)
        best, bd = None, float('inf')
        same, sd = None, float('inf')       # ... on a lane going the car's way (not the other direction's lane beside it)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self.grid.get((cx + dx, cy + dy), ()):
                    px, py = self.pts[i][0] - x, self.pts[i][1] - y
                    d = px * px + py * py
                    if d < 1600 and px * fx + py * fy > 0:
                        if d < bd:
                            best, bd = i, d
                        ld = self.lane_dir(i)
                        if ld is not None and ld[0] * fx + ld[1] * fy > 0.3 and d < sd:
                            same, sd = i, d
        if same is not None:
            return same
        return best if best is not None else self.nearest(x, y)

    def lane_dir(self, i):
        """The unit direction of point i's lane there (to its next point on the lane, or from its previous one), or None
        (a free floor's points have no lane)."""
        lane = getattr(self, 'lane_of', None)
        if lane is None:
            return None
        x, y, _ = self.pts[i]
        for j in (i + 1, i - 1):
            if 0 <= j < len(self.pts) and lane[j] == lane[i]:
                dx, dy = self.pts[j][0] - x, self.pts[j][1] - y
                if j < i:
                    dx, dy = -dx, -dy
                d = math.hypot(dx, dy)
                if d > 0.1:
                    return dx / d, dy / d
        return None

    def near(self, x, y, r):
        cx, cy, k = int(x // CELL), int(y // CELL), int(r // CELL) + 1
        return [i for dx in range(-k, k + 1) for dy in range(-k, k + 1) for i in self.grid.get((cx + dx, cy + dy), ())
                if (self.pts[i][0] - x) ** 2 + (self.pts[i][1] - y) ** 2 <= r * r]

    def passing(self, tx, ty, reach, before=False):
        """The points whose lane's piece before them (from the lane's previous point) passes within reach m of (tx, ty):
        a delivery post beside the road is passed on the bot's own lane (botfarm.route), not by changing onto the lane
        nearest to it. before: the point the piece starts at instead (a last post: stop before it, not go past and back).
        Only for a city's lanes."""
        if not hasattr(self, 'lane_of'):
            return set()
        out = set()
        for i in self.near(tx, ty, reach + 40.0):
            xi, yi, _ = self.pts[i]
            for j, _c in self.adj[i]:
                if self.lane_of[j] != self.lane_of[i] and j != i + 1:
                    continue                            # a lane change, not the lane's own way
                xj, yj, _ = self.pts[j]
                dx, dy = xj - xi, yj - yi
                L = dx * dx + dy * dy
                u = max(0.0, min(1.0, ((tx - xi) * dx + (ty - yi) * dy) / L)) if L else 0.0
                if math.hypot(xi + dx * u - tx, yi + dy * u - ty) <= reach:
                    out.add(i if before else j)
        return out

    def find(self, sx, sy, sz, tx, ty, rot=None, reach=0.0, exact=True):
        """Waypoints [(x, y, z)] from (sx, sy) (heading rot: from the first point ahead) to (tx, ty), or None.
        reach > 0: any point within reach m of (tx, ty) will do (the first the way gets to: a bot coming back to the
        player keeps its own lane beside him); exact: the last waypoint is (tx, ty) itself (the station's point)."""
        a = self.ahead(sx, sy, rot) if rot is not None else self.nearest(sx, sy)
        goals = set(self.near(tx, ty, reach)) | self.passing(tx, ty, reach, before=exact) if reach > 0 else set()
        b = self.nearest(tx, ty)
        if b is not None:
            goals.add(b)
        if a is None or not goals:
            return None
        tz = self.pts[b][2]
        end = [(tx, ty, tz)] if exact else []
        if a in goals:
            return [(sx, sy, sz), self.pts[a]] + end
        bx, by = tx, ty
        dist, prev, order = {a: 0.0}, {}, itertools.count()
        heap = [(math.hypot(bx - self.pts[a][0], by - self.pts[a][1]), next(order), a)]
        done = set()
        while heap:
            _, _, i = heapq.heappop(heap)
            if i in done:
                continue
            if i in goals:
                path = [i]
                while path[-1] != a:
                    path.append(prev[path[-1]])
                path.reverse()
                return [(sx, sy, sz)] + [self.pts[k] for k in path] + end
            done.add(i)
            for j, c in self.adj[i]:
                nd = dist[i] + c
                if nd < dist.get(j, float('inf')):
                    dist[j], prev[j] = nd, i
                    heapq.heappush(heap, (nd + max(0.0, math.hypot(bx - self.pts[j][0], by - self.pts[j][1]) - reach),
                                          next(order), j))
            if len(done) > 60000:
                break
        return None


def simplify(pts, eps):
    """Douglas-Peucker: the waypoints without those within eps m of the line between their neighbours kept (a lane
    change's hop, the lanes' points on a straight road), so that only the road's real bends count as curves (the
    hops summed 51 rad on a 4 km delivery: the bots crawled; 2026-12-06 19:15)."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a][0], pts[a][1]
        bx, by = pts[b][0], pts[b][1]
        dx, dy = bx - ax, by - ay
        n = math.hypot(dx, dy)
        best, bi = 0.0, None
        for i in range(a + 1, b):
            px, py = pts[i][0] - ax, pts[i][1] - ay
            d = abs(px * dy - py * dx) / n if n > 1e-6 else math.hypot(px, py)
            if d > best:
                best, bi = d, i
        if bi is not None and best > eps:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def curve_speed(turn, vtop, slow):
    """The speed through a curve turning `turn` radians within CURVE m: full under 0.2 rad, `slow` from 1.1 rad (a
    right angle and more), in between linear."""
    if turn <= 0.2:
        return vtop
    if turn >= 1.1:
        return slow
    return vtop - (vtop - slow) * (turn - 0.2) / (1.1 - 0.2)


def graph(city):
    g = _graphs.get(id(city))
    if g is None or g[0] is not city:
        g = _graphs[id(city)] = (city, Graph(city))
    return g[1]


def floor_graph(mp):
    """The graph of a DomeMap's points (the Driver Dome / the Neo City base)."""
    g = _graphs.get(id(mp))
    if g is None or g[0] is not mp:
        g = _graphs[id(mp)] = (mp, Graph(points=mp.points, link=25.0))   # 12 m left 81 pieces; 25 m: one
    return g[1]


class PathRun:
    """Drives waypoints: step(dt) -> (x, y, z, rotation, speed, done)."""

    def __init__(self, pts, vmax, acc, speed=0.0, stop_at_end=False, boost=1.0, turn=TURN_SPEED, brake=BRAKE, boost_time=None,
                 gauge=None, drift_fill=DRIFT_FILL, start_push=0.0):
        # drop waypoints closer than 1 m to the one before (the start on a node)
        out = [pts[0]]
        for p in pts[1:]:
            if math.dist(p[:2], out[-1][:2]) > 1.0:
                out.append(p)
        if len(out) == 1:
            out.append(out[0])
        out = simplify(out, SMOOTH)
        self.pts, self.i, self.s = out, 0, 0.0
        self.vmax, self.acc, self.speed, self.stop = vmax, acc, speed, stop_at_end
        # x (1 + start_push) of the acceleration from a standstill, less as it gets faster, none at top speed: a car pulls
        # hardest in the low gears (botfarm: the party bots, user 2026-12-13 "muito lento no comeco dos pontos")
        self.start_push = start_push
        self.turn = turn            # m/s at a sharp corner (a farming bot drifts them faster)
        self.brake = brake          # m/s^2 (a bot's Curva brakes harder: botstats.brake_mult)
        self.boost = boost          # x top speed on a long straight (BOOST_STRAIGHT m and more to the next corner)
        # (lasts s, recharges in s) of the booster (the car's Boost: botstats.boost_time), None = always on a straight
        self.boost_time = boost_time
        self.gauge = boost_time[0] if boost_time else 0.0
        self.charging = False       # used up: recharges fully before the next use (the game's booster cooldown)
        if boost_time and gauge is not None:        # (fraction, charging) carried over from its last way (botfarm)
            self.gauge, self.charging = boost_time[0] * max(0.0, min(1.0, gauge[0])), bool(gauge[1])
        self.boosting = False       # on the booster in the last step (botfarm.drive: the bot's nitro shown)
        self.drift_fill = drift_fill  # of the gauge a radian of curve fills (botstats.drift_fill)
        self._rot_was = None
        self.clock, self._drift_at, self.combo = 0.0, -99.0, 0     # drifts in a row: a combo (fills more)
        self._run = 0.0             # m driven fast since the last roll of tricks()
        self.rng = random.Random(len(out) * 7919 + int(out[0][0] * 13) + int(out[-1][1] * 7))
        self.events = {}            # tricks() that filled it: name -> count
        self.rot = math.atan2(out[1][1] - out[0][1], out[1][0] - out[0][0]) if len(out) > 1 else 0.0

    def seg(self, i):
        a, b = self.pts[i], self.pts[i + 1]
        return a, b, math.dist(a[:2], b[:2])

    def signed_corner(self, i):
        if i + 2 >= len(self.pts):
            return 0.0
        a, b, c = self.pts[i], self.pts[i + 1], self.pts[i + 2]
        if math.dist(a[:2], b[:2]) < 0.5 or math.dist(b[:2], c[:2]) < 0.5:
            return 0.0
        h1, h2 = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
        return math.remainder(h2 - h1, 2 * math.pi)

    def corner(self, i):
        """The turn (radians) at waypoint i + 1."""
        if i + 2 >= len(self.pts):
            return 0.0
        a, b, c = self.pts[i], self.pts[i + 1], self.pts[i + 2]
        h1, h2 = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
        return abs(math.remainder(h2 - h1, 2 * math.pi))

    def curve_limit(self, to_next, vtop):
        """The speed now that still makes the curves ahead: for each waypoint within LOOK m, the turn summed over the
        CURVE m after it (a road bends over several waypoints ~28 m apart, each under 0.5 rad: one corner seen alone
        let the bots take a 90-degree bend at full speed, user 2026-12-06 19:15), its speed by curve_speed, and the
        braking distance to it."""
        out = vtop
        # the curve it is in counts too: windows from up to two waypoints back (passed: no braking distance left),
        # else it sped up again in the middle of a bend
        for k in range(max(0, self.i - 2), self.i):
            turn, run, j = 0.0, 0.0, k
            while j + 2 < len(self.pts) and run <= CURVE:
                turn += self.signed_corner(j)
                run += self.seg(j + 1)[2]
                j += 1
            if j > self.i:
                out = min(out, curve_speed(abs(turn), vtop, self.turn))
        d, k = to_next, self.i
        while k + 2 < len(self.pts) and d < LOOK:
            turn, run, j = 0.0, 0.0, k
            while j + 2 < len(self.pts) and run <= CURVE:
                turn += self.signed_corner(j)          # signed: a lane change's zig and zag cancel out
                run += self.seg(j + 1)[2]
                j += 1
            v = curve_speed(abs(turn), vtop, self.turn)
            if v < out:
                out = min(out, math.sqrt(v * v + 2 * self.brake * max(0.0, d - 3)))
            k += 1
            d += self.seg(k)[2]
        return out

    def left(self):
        """Metres to the end."""
        out = self.seg(self.i)[2] - self.s if self.i < len(self.pts) - 1 else 0.0
        for k in range(self.i + 1, len(self.pts) - 1):
            out += self.seg(k)[2]
        return out

    def position(self):
        if self.i >= len(self.pts) - 1:
            x, y, z = self.pts[-1]
            return x, y, z, self.rot
        a, b, n = self.seg(self.i)
        f = self.s / n if n > 0 else 1.0
        if n > 0.5:
            self.rot = math.atan2(b[1] - a[1], b[0] - a[0])
        return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, self.rot

    def fill(self, frac):
        """frac of the gauge back."""
        if not self.boost_time:
            return
        last = self.boost_time[0]
        self.gauge = min(last, self.gauge + frac * last)
        if self.gauge >= last * NITRO_START:
            self.charging = False

    def tricks(self, metres):
        """What fills a player's nitro in the city besides drifts (user 2026-12-10: combos, the wrong way, a near miss of
        a traffic car, a ramp truck: all of it): a farming bot's way is planned ahead, not among the traffic of the
        moment, so they come by chance per TRICK_EVERY m driven fast (TRICKS: chance, fill); self.events counts them."""
        self._run += metres
        while self._run >= TRICK_EVERY:
            self._run -= TRICK_EVERY
            for name, chance, frac in TRICKS:
                if self.rng.random() < chance:
                    self.fill(frac)
                    self.events[name] = self.events.get(name, 0) + 1

    def step(self, dt):
        if self.i >= len(self.pts) - 1:
            self.boosting = False
            x, y, z, rot = self.position()
            return x, y, z, rot, (0.0 if self.stop else self.speed), True
        to_corner = self.seg(self.i)[2] - self.s
        # the nitro: whenever its gauge has some (user 2026-12-10 06:55: "O nitro deles pode ser ativado independente de
        # uma reta"); without a gauge (boost_time None) only on a long straight, as before
        boosting = self.boost > 1 and (self.boost_time is not None or to_corner > BOOST_STRAIGHT)
        if self.boost_time:                         # the booster's gauge, as the player's (user 2026-12-10 07:23)
            last, refill = self.boost_time
            if boosting and not self.charging and self.gauge > 0:
                self.gauge = max(0.0, self.gauge - dt)
                self.charging = self.gauge <= 0.0   # used up: again from NITRO_START of the gauge
            else:
                boosting = False
                self.gauge = min(last, self.gauge + dt * last / max(0.1, refill))     # on its own: slowly
                if self.gauge >= last * NITRO_START:
                    self.charging = False
        self.boosting = boosting
        want = self.vmax * (self.boost if boosting else 1.0)
        # in a curve with the nitro on: twice the curve's speed (user 2026-12-10: "nas curvas, com nitro ativo, fica ao
        # dobro da velocidade fazendo a curva"), never above its nitro speed
        want = min(want, self.curve_limit(to_corner, want) * (NITRO_CURVE if boosting else 1.0))
        if self.stop:
            want = min(want, math.sqrt(2 * self.brake * max(0.0, self.left())))
        if want > self.speed:
            acc = self.acc * (1.0 + self.start_push * max(0.0, 1.0 - self.speed / self.vmax)) if self.vmax > 0 else self.acc
            self.speed = min(want, self.speed + acc * dt)
        else:
            self.speed = max(want, self.speed - self.brake * dt)
        go = max(self.speed, 1.0 if self.stop else 0.0) * dt
        while go > 0 and self.i < len(self.pts) - 1:
            n = self.seg(self.i)[2]
            if self.s + go < n:
                self.s += go
                go = 0
            else:
                go -= n - self.s
                self.i, self.s = self.i + 1, 0.0
        x, y, z, rot = self.position()
        self.clock += dt
        if self.boost_time and not self.boosting and self.speed > DRIFT_MIN:   # a drift through a curve fills it
            turned = abs(math.remainder(rot - self._rot_was, 2 * math.pi)) if self._rot_was is not None else 0.0
            if 0.02 < turned < 2.0:                 # (a corner; not the heading flipping round)
                # a combo: drifts one after the other (within COMBO_GAP s) fill more, up to x(1 + 4 x COMBO_STEP)
                if self.clock - self._drift_at > COMBO_GAP:
                    self.combo = 0
                elif self.clock - self._drift_at > 0.5:
                    self.combo = min(4, self.combo + 1)
                self._drift_at = self.clock
                self.fill(turned * self.drift_fill * (1 + COMBO_STEP * self.combo))
            self.tricks(self.speed * dt)
        self._rot_was = rot
        return x, y, z, rot, self.speed, self.i >= len(self.pts) - 1
