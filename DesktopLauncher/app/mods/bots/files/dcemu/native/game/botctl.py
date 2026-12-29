"""Bots: the launcher's arrow over the game (user 2026-12-06, the design "openDC — Bots sobre o jogo"): the party's bots
with their car and what they are doing, and the menu of each one. Local only, control port only (admin `botctl`).

  botctl party NAME                    the party's bots of the character NAME online, one line each:
                                       cid, name, level, avatar, side (omd / roo), car name, car grade, mode (follow /
                                       stay), status (a car errand's step: "Indo para a station", ... ; "Parado"; empty)
                                       separated by TAB (an empty reply: none / not online)
  botctl garage NAME BOTCID            the bot's cars: carid, car type, car name, grade, 1 for the car in use (TAB)
  botctl swap NAME BOTCID CARID        quick car change: the bot's car in use becomes CARID (SKID_CHARACTER_TB CURCAR;
                                       the bot is never online). botworld's W.info at once: botcity sees the new car and
                                       the bot goes to change it (CarErrand: says so in the party chat, the station /
                                       the garage, back to the player)
  botctl mode NAME BOTCID follow|stay  stay: the bot stops where it is (the area it is in); follow: it comes back to
                                       the player by itself (botcity: a CarErrand without a car change)
  botctl leave NAME BOTCID             the bot leaves the party (as the player banishing it: bots.banish, 0xf5)
  botctl formation NAME [KEY]          where the party's bots stop around the player (botcity.FORMATIONS: padrao, fila,
                                       lado, escolta, diagonal) -> the formation now
  botctl farm NAME BOTCID ta JOBIDX    the bot farms deliveries (botfarm: time attack, the job TableIdx again and again)
  botctl farm NAME BOTCID race|rush|huv the other kinds (botfarm; huv: OMD only, every OMD bot of the party goes)
  botctl farm NAME BOTCID race|raceteam [SECTION]   SECTION: the room's section picked (Newbie, Pro_4X, ...; else drawn)
  botctl farm NAME BOTCID raceteam     a team race (botzone.open_farm_room: the bot in the player's crew opens crew x
                                       crew, else party x party 4 x 4 with his free bots: botfarm.team_helpers)
  botctl farm NAME BOTCID stop         it ends what it is doing, then comes back (-> finishing); again: at once (-> stopped)
  botctl jobs                          the deliveries a bot can farm: TableIdx, city, station, title, gold s (TAB)
  botctl lobby NAME BOTCID go|shop KEY|car CARID|goto X Y|free|cars  the Simular's Lobby tab (botlobby.py): to the Driver
                                       Dome, to a shop, to the garage for another car, let go; with the game closed too
  botctl map 0                         the Driver Dome's map (botlobby.map_lines)
  botctl status BOTCID                 what the bot does now ("" free; the launcher's bot window greys it while busy)
The party reply's first line is "#formation<TAB>KEY" when the character has a party; a farming bot's mode is "farm".
  botctl newinfo NAME / randname / new NAME BOTNAME AVATAR CARTYPE / remove NAME BOTCID   the launcher's "Criar bot"
                                       and "Remover" (botmake.py)
Errors: not_online, not_party, busy (a car change already running), car_current, no_car, not_omd, no_job, no_way, in_lobby (held in the Simular's lobby: botlobby), no_shop, no_floor.
"""
from .. import context
from . import bots


def _party(session, bot):
    party = bots.party_of(session) if session else None
    if not party or not any(b[0] == bot for b in party.bots):
        return None
    return party


def _car_name(car_type):
    return (context.data.vehicles.get(car_type) or {}).get('UI Name', f'#{car_type}')


async def party_lines(session):
    party = bots.party_of(session) if session else None
    if not party:
        return ''
    db = context.db
    out = ['#formation\t' + getattr(party, 'formation', 'padrao')]
    for b in party.bots:
        r = await db.row("SELECT a.AVATAR, a.GUILDTYPE, k.CARTYPE, k.NUPGRADE FROM SKID_CHARACTER_TB a"
                         " LEFT JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                         " WHERE a.SERVERID=%s AND a.CID=%s", (db.server_id, b[0]))
        av, side = (int(r[0] or 1), 'roo' if int(r[1] or 0) == 1 else 'omd') if r else (b[2] or 1, 'omd')
        ctype, grade = (int(r[2] or 0), max(1, int(r[3] or 1))) if r and r[2] else (0, 1)
        mode = party.modes.get(b[0])
        from . import botfarm
        # + its booster (the overlay's small bar under the level, user 2026-12-13): the gauge 0-1 and its state as the
        # Simular's (nitro_info: on / charge / refill / ready), how long a full one lasts and fills on its own (s)
        nb = nitro_info(b[0], None) or [1.0, 'ready']
        # its mph only while on an event (a delivery, a race, a rush, a HUV ...): not following or standing (user
        # 2026-12-13 19:34: "somente quando eles estiver fazendo um evento")
        sp = speed_now(b[0]) if botfarm.busy(b[0]) else None
        mph = 'none' if sp is None else round(sp * MPH)
        try:
            from . import botstats
            lasts, refill = botstats.boost_time(b[0])
        except Exception:
            lasts, refill = 3.5, 70.0
        out.append('\t'.join(str(x) for x in (b[0], b[1], b[3], av, side, _car_name(ctype) if ctype else '', grade,
                                              'farm' if botfarm.busy(b[0]) else
                                              'stay' if mode and mode[0] == 'stay' else 'follow',
                                              party.status.get(b[0], ''), nb[0], nb[1], round(lasts, 2), round(refill, 2),
                                              # + its speed now in mph (the overlay, beside the bar; 'none': not drawn)
                                              mph)))
    return '\n'.join(out)


async def garage(bot):
    db = context.db
    cur = await db.row("SELECT CURCAR FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, bot))
    rows = await db.rows("SELECT CARID, CARTYPE, NUPGRADE FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s ORDER BY CARID",
                         (db.server_id, bot))
    cur = int(cur[0]) if cur and cur[0] is not None else -1
    return [(int(c), int(t), _car_name(int(t)), max(1, int(g or 1)), int(c) == cur) for c, t, g in rows]


def _busy(session, bot):
    from .botcity import view_of
    for s in _area_sessions(session):
        if bot in view_of(s).errands:
            return True
    return False


def _coming_back(session, bot):
    """The bot only drives back to the player (a 'back' errand after a farm, no car change): free for a new order."""
    from .botcity import view_of
    for s in _area_sessions(session):
        e = view_of(s).errands.get(bot)
        if e is not None and not (getattr(e, 'phase', None) == 'back' and not getattr(e, 'swap', False)):
            return False
    return True


def _area_sessions(session):
    # every connection (proxy.live): login.sessions holds only the game connections, so this found no area
    # connection (2026-12-06 21:28: a farming bot's way was never drawn, and _busy never saw an errand)
    from ...proxy import live
    serial = session.state.get('serial')
    return [s for s in list(live.values()) if getattr(s, 'service', '') == 'area'
            and s.state.get('car') is not None and getattr(s.state['car'], 'serial', None) == serial]


async def swap(session, party, bot, carid):
    from . import botworld
    if _busy(session, bot):
        return False, 'busy'
    cars = await garage(bot)
    car = next((c for c in cars if c[0] == carid), None)
    if car is None:
        return False, 'no_car'
    if car[4]:
        return False, 'car_current'
    db = context.db
    await db.execute("UPDATE SKID_CHARACTER_TB SET CURCAR=%s WHERE SERVERID=%s AND CID=%s", (carid, db.server_id, bot))
    col = await db.row("SELECT COLOR FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s", (db.server_id, bot, carid))
    old = botworld.W.info.get(bot)
    botworld.W.info[bot] = (bots.serial_of(bot), car[1], int(col[0] or 0) if col else (old[2] if old else 0))
    party.swap_req.add(bot)
    botworld.W.car_id[bot] = carid               # known: the world's refresh does not ask for it again
    session.log.note(f'botctl: quick car change of the bot {bot}: car {carid} ({car[2]} V{car[3]})')
    return True, f'{car[2]}\tV{car[3]}'


def map_lines(n):
    """botctl map N (the launcher's Simular): city N's roads and places, in world coordinates.
      'B x0 y0 x1 y1'            bounds
      'L x,y x,y ...'            a lane (simplified to SIMPLIFY m)
      'S x y name' / 'R x y'     a station / the Rush Time Point"""
    from . import botworld, botfarm
    city = botworld.city_of(n)
    if city is None:
        return False, 'no_city'
    out, xs, ys = [], [], []
    for lane in city.spawn:
        pts = [(p[0], p[1]) for p in lane.points]
        if len(pts) < 2:
            continue
        pts = _simplify(pts, 4.0)
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]
        out.append('L ' + ' '.join(f'{x:.0f},{y:.0f}' for x, y in pts))
    out.insert(0, f'B {min(xs):.0f} {min(ys):.0f} {max(xs):.0f} {max(ys):.0f}')
    t = context.data
    names = getattr(t, 'icon_names', [])
    for i, ic in enumerate(getattr(t, 'icons', [])):
        if botfarm.CITY_OF_MAP.get(ic[0]) != n or i >= len(names):
            continue
        nm = names[i]
        if nm.startswith('Station '):
            out.append(f'S {ic[1]:.0f} {ic[2]:.0f} {nm}')
        elif nm.startswith('Rush Time Point'):
            out.append(f'R {ic[1]:.0f} {ic[2]:.0f}')
    return True, '\n'.join(out)


def _simplify(pts, tol):
    if len(pts) < 3:
        return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]
    dx, dy = bx - ax, by - ay
    ln = (dx * dx + dy * dy) ** 0.5 or 1e-9
    best, bi = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs((pts[i][0] - ax) * dy - (pts[i][1] - ay) * dx) / ln
        if d > best:
            best, bi = d, i
    if best <= tol:
        return [pts[0], pts[-1]]
    return _simplify(pts[:bi + 1], tol)[:-1] + _simplify(pts[bi:], tol)


_omd = {}                       # bot cid -> OMD (GUILDTYPE != 1), read once (the Simular's Chase HUV button)


def farm_info(cid):
    """What a farming bot does, for the Simular's panels: {kind, leg, lap, t, run, medal, ms, job, stop, count, caught,
    left, once}."""
    import time
    from . import botfarm
    f = botfarm.farms.get(cid)
    if f is None:
        return None
    now = time.monotonic()
    row = botfarm.job_row(f.job) if f.kind == 'ta' else None
    i = f.info
    return {'kind': f.kind, 'leg': f.leg, 'lap': f.lap, 't': round(max(0.0, now - f.t0), 1),
            'run': round(f.samples[-1][0], 1) if f.samples else 0.0, 'medal': f.medal, 'ms': f.ms,
            'job': row[4].strip() if row else '', 'jobIdx': f.job, 'stop': bool(f.stop_after) and not f.info.get('helper'), 'once': bool(f.once),
            'count': i.get('count', 0), 'caught': i.get('caught', 0), 'total': i.get('total', 0),
            'left': round(max(0.0, f.until - now), 1), 'rank': i.get('rank'), 'n': i.get('n'), **huv_map(f, now),
            'nitro': nitro_info(f.cid, now)}


def nitro_info(cid, now):
    """[gauge 0-1, 'on' / 'charge' / 'refill' / 'ready'] of a farming bot's nitro (botfarm.nitro): the Simular's bar
    under its slot and its icon's flame on the map (user 2026-12-10 07:00)."""
    try:
        from . import botfarm
        frac, charging, on = botfarm.nitro(cid, now)        # now None: botfarm's clock
    except Exception:
        return None
    state = 'on' if on else 'charge' if charging else 'refill' if frac < 0.995 else 'ready'
    return [round(frac, 3), state]


def huv_map(f, now):
    """The bot's own chase on the Simular's map (bothuv.map_info): huvs [[x, y, rot, hp, hp max, name, state]], spawn
    [x, y, name], drops [[age s, item id, item name]] (its HUV hits' drops, shown in the map's corner)."""
    if f.kind != 'huv':
        return {}
    try:
        from . import bothuv
        huvs, spawn, drops = bothuv.map_info(f, now)
        ch = f.info.get('ch')
        out = {'huvs': huvs, 'spawn': spawn, 'drops': drops, 'hits': f.info.get('hits', 0)}
        if ch is not None:                          # 'chase': the same for its bots (the map draws its HUVs once)
            out.update(chase=id(ch) % 1000000007, count=len(ch.hv), caught=ch.caught, left=round(bothuv.left(f, now), 1),
                       t=round(bothuv.elapsed(f, now), 1))
        return out
    except Exception:
        return {}


async def sim_json(session):
    """botctl sim NAME (the launcher's Simular, polled): where the player, his party bots and the city's other bots are
    now, as JSON: {city, area ('dome' | 'neo' | null), player: [x, y, rot] | null, bots: [{cid, name, x, y, rot,
    status, mode, shown, at ('lobby' | 'city'), held}], others: [[x, y, rot, racer]], lobby: [[x, y, rot]] (the Driver
    Dome's other bots: the Simular's Lobby tab, botlobby)}."""
    import json
    import struct
    from . import botworld, botfarm
    from .botcity import view_of
    from ..city_traffic import area_city
    out = {'city': None, 'player': None, 'bots': [], 'others': []}
    party = bots.party_of(session)
    areas = _area_sessions(session)
    v, n, area = None, None, None
    if areas:
        s = areas[0]
        v = view_of(s)
        car = s.state.get('car')
        area = v.area if v.area is not None else getattr(car, 'area', None)
        n = area_city(area) if isinstance(area, int) else None
        if car is not None and getattr(car, 'pos', None):
            rot = struct.unpack_from('<f', car.move, 0x24)[0] if getattr(car, 'move', None) and len(car.move) >= 0x28 else 0.0
            out['player'] = [round(car.pos[0], 1), round(car.pos[1], 1), round(rot, 3)]
    out['city'] = n
    from . import botlobby
    from .botworld import neo_area
    out['area'] = 'dome' if area == 0 else 'neo' if isinstance(area, int) and area == neo_area() else None
    for b in (party.bots if party else []):
        cid = b[0]
        p = v.follow.get(cid) if v is not None else None
        at = 'lobby' if out['area'] == 'dome' else 'city'
        held = botlobby.is_held(cid)
        if held:                                    # the Simular's lobby: drawn by the world (botlobby)
            w = botworld.W.pos.get(cid)
            at = 'lobby' if w and w[0] == 'dome' else 'city'
            p = (w[1], w[2], w[3], w[4]) if w and (w[0] == 'dome' or n is not None and w[0] == ('city', n)) else None
        f = botfarm.farms.get(cid)
        mode = (party.modes.get(cid) or ('follow',))[0]
        if cid not in _omd:
            try:
                db = context.db
                r = await db.row("SELECT GUILDTYPE FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
                _omd[cid] = r is not None and int(r[0] or 0) != 1
            except Exception:
                _omd[cid] = True
        try:
            from . import botstats
            pt = botstats.parts(cid)
            parts = {'launcher': bool(pt.get('launcher')), 'drifter': bool(pt.get('drifter')),
                     'drift': round(botstats.drift_chance(cid) * 100)}
        except Exception:
            parts = {}
        out['bots'].append({'cid': cid, 'name': b[1], 'level': b[3] if len(b) > 3 else 0, 'grade': b[4] if len(b) > 4 else 0,
                            'omd': _omd[cid], 'farm': farm_info(cid), 'parts': parts, 'nitro': nitro_info(cid, None),
                            # its mph only while on an event, as the overlay's (the Simular's slot, user 2026-12-14 07:16)
                            'mph': _mph_on_event(cid),
                            'x': round(p[0], 1) if p else None, 'y': round(p[1], 1) if p else None,
                            'rot': round(p[3], 3) if p else 0.0, 'mode': 'lobby' if held else mode, 'kind': f.kind if f else '',
                            'status': botlobby.status(cid) if held else botfarm.status(cid) or party.status.get(cid, ''),
                            'at': at, 'held': held, **(await botlobby.bot_extra(cid)),
                            'shown': bool(p) and (held or not f or bool(f.samples))})
    if n is not None:
        mine = {b[0] for b in (party.bots if party else [])}
        for cid, (place, x, y, z, rot, vx, vy, still) in list(botworld.W.pos.items()):
            if place == ('city', n) and cid not in mine:
                out['others'].append([round(x, 1), round(y, 1), round(rot, 3), int(botworld.racer(cid))])
    out['lobby'] = botlobby.lobby_others({b[0] for b in (party.bots if party else [])})
    return json.dumps(out, separators=(',', ':'))


_names = {}                     # bot cid -> name (botctl world's hover), read again every NAMES_EVERY s
_names_at = 0.0
NAMES_EVERY = 60.0


async def bot_names():
    import time
    global _names_at
    if time.monotonic() - _names_at > NAMES_EVERY or not _names:
        db = context.db
        rows = await db.rows("SELECT CID, CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%'"
                             " AND STATE='P'", (db.server_id,))
        _names.clear()
        _names.update({int(r[0]): str(r[1]) for r in rows})
        _names_at = time.monotonic()
    return _names


def rush_info():
    """{city: {state, left s, n, need}} of the Rush Time zones (the Mapa's hover on the Rush, user 2026-12-13 "Rush:
    quanto tempo que falta em tempo real"): running (left: to its end), starting (left: its countdown) or next
    (the timetable: left to the next rush). No time to give (always mode with no timetable hour, or the rush module
    not made yet: no player has been in a city): nothing for that city."""
    import time
    from . import rush
    rt = rush._rt
    if rt is None:
        return {}
    now = time.time()
    out = {}
    for n in (1, 2, 3, 4):
        zones = [r for (c, _), r in list(rt.rushes.items()) if c == n]
        run = [r for r in zones if r.state == rush.RUNNING]
        pend = [r for r in zones if r.state == rush.PENDING]
        if run:
            end = max((r.end or r.start + 600) for r in run)
            out[n] = {'state': 'running', 'left': round(max(0.0, end - now), 1), 'n': sum(r.count() for r in run)}
        elif pend:
            st = min(r.start for r in pend)
            out[n] = {'state': 'starting', 'left': round(max(0.0, st - now), 1), 'n': max(r.count() for r in pend)}
        elif rt.next:                   # (no "waiting for N in the zone": only the time left, user 2026-12-13 18:24)
            out[n] = {'state': 'next', 'left': round(max(0.0, rt.next - now), 1)}
    return out


MPH = 2.23694                   # m/s -> mph
_seen = {}                      # cid -> (x, y, monotonic, m/s): speed_now from the bot's moves when nothing gives it


async def lic_json(cid):
    """'lic BOTCID': JSON {own, held [[id, name, icon]], mounted [[id, name, icon]], next [[id, name, [[cond, value,
    target]], icon]]} (icon: License.xlt LicenseIDName, the launcher's item icon):
    a made bot's own licenses and the closest ones still to win (License.xlt conditions), or a world bot's fixed ones."""
    import json
    from . import botlic, licenses
    t = licenses.tables()
    held, mount, values = await botlic.licenses_of(cid)
    name = lambda i: t.licenses[i]['name'] if i in t.licenses else str(i)
    icon = lambda i: (t.licenses.get(i) or {}).get('icon', '')        # LicenseIDName: its picture (the launcher's item icons)
    nxt = []
    if botlic.evolves(cid):
        for i, L in sorted(t.licenses.items()):
            if i in held or not L['support'] or not L['conds']:
                continue
            conds = [[c, int(values.get(c, 0)), int(n)] for c, n in L['conds']]
            done = sum(min(1.0, v / n) if n else 1.0 for _, v, n in conds) / len(conds)
            if done > 0:
                nxt.append((done, i, conds))
        nxt.sort(key=lambda x: -x[0])
    return json.dumps({'own': botlic.evolves(cid), 'held': [[i, name(i), icon(i)] for i in held],
                       'mounted': [[i, name(i), icon(i)] for i in mount if i],
                       'next': [[i, name(i), c, icon(i)] for _, i, c in nxt[:5]]})


async def licmain_json(cids):
    """'licmain CID,CID,...': JSON {cid: [[id, name, icon], ...]}: each bot's mounted licenses (slot order; botlic)."""
    import json
    from . import botlic, licenses
    t, out = licenses.tables(), {}
    for cid in cids:
        try:
            mount = (await botlic.licenses_of(cid))[1]
        except Exception as e:
            print(f'botctl licmain {cid}: {e!r}', flush=True)
            continue
        out[cid] = [[i, t.licenses[i]['name'], t.licenses[i].get('icon', '')] for i in mount if i in t.licenses]
    return json.dumps(out)


def _mph_on_event(cid):
    """A bot's mph now, rounded, while it is on an event (botfarm.busy), else None (the overlay's rule)."""
    try:
        from . import botfarm
        sp = speed_now(cid) if botfarm.busy(cid) else None
        return None if sp is None else round(sp * MPH)
    except Exception:
        return None


def speed_now(cid):
    """A bot's speed now in m/s (the bot window's and the overlay's live mph, user 2026-12-13), or None when it is
    nowhere drawn (parked away, on a mission, a race): a farm's way (its sample speed), the world's (vx, vy), else from
    how far it moved since the last read (a party bot following its player: botcity view.follow)."""
    import math
    import time
    from . import botfarm, botworld
    now = time.monotonic()
    f = botfarm.farms.get(cid)
    if f is not None and getattr(f, 'samples', None):
        p = botfarm.position(cid, f.n, now)
        if p:
            _seen[cid] = (p[0], p[1], now, p[4])
            return max(0.0, float(p[4]))
    xy = None
    p = botworld.W.pos.get(cid)
    if p and p[0] is not None:
        if p[5] or p[6]:
            sp = math.hypot(p[5], p[6])
            _seen[cid] = (p[1], p[2], now, sp)
            return sp
        if p[7]:                                    # parked
            _seen[cid] = (p[1], p[2], now, 0.0)
            return 0.0
        xy = (p[1], p[2])
    if xy is None:
        try:
            from ...proxy import live
            from .botcity import view_of
            for s in list(live.values()):
                if getattr(s, 'service', '') == 'area' and s.state.get('car') is not None:
                    q = view_of(s).follow.get(cid)
                    if q:
                        xy = (q[0], q[1])
                        break
        except Exception:
            xy = None
    if xy is None:
        return None
    old = _seen.get(cid)
    if old and now - old[2] < 0.2:                  # read again at once: the last one
        return old[3]
    sp = math.hypot(xy[0] - old[0], xy[1] - old[1]) / (now - old[2]) if old and now - old[2] < 5 else 0.0
    _seen[cid] = (xy[0], xy[1], now, sp)
    return sp


def perf_line(cid):
    """'perf' + top m/s, acceleration m/s^2, start m/s (Launcher / Largada perfeita / boa), top with the booster m/s,
    damage per m/s of a hit, the least hit speed m/s, critical chance, critical x (the bot window's estimates, user
    2026-12-13: "velocidade mph, aceleracao ate chegar na velocidade atual, dano (mais ou menos)"): the server's own
    model of the bot (botworld.top_speed, botfarm.drive, botassist.damage), not the game's physics."""
    from . import botworld, botstats, botfarm
    from .botassist import HIT_K, HIT_MIN_SPEED
    vmax, acc = botworld.top_speed(cid)
    if botstats.has(cid, 'cornerking'):
        acc *= botstats.CORNER_KING
    if botstats.parts(cid).get('launcher') or botstats.has(cid, 'launch'):
        v0 = botstats.LAUNCH * vmax
    elif botstats.has(cid, 'goodstart'):
        v0 = botstats.GOOD_START * vmax
    else:
        v0 = 0.0
    boost = botstats.boost_mult(cid, botfarm.BOOST) * (botstats.DRAFT if botstats.has(cid, 'draft') else 1.0)
    k = HIT_K * botstats.crash_mult(cid) * (1.0 + botstats.huv_bonus(cid)) * (botstats.ACE if botstats.has(cid, 'ace') else 1.0)
    floor = botstats.PREDATOR_MIN_SPEED if botstats.has(cid, 'predator') else HIT_MIN_SPEED
    crit = (botstats.CRIT_CHANCE, botstats.CRIT_MULT) if botstats.has(cid, 'ghostplus') else (0.0, 1.0)
    return (f'perf\t{vmax:.2f}\t{acc:.2f}\t{v0:.2f}\t{vmax * boost:.2f}\t{k:.3f}\t{floor:.1f}\t{crit[0]:.2f}'
            f'\t{crit[1]:.1f}')


def world_json(names=None):
    """botctl world (the launcher's Mapa page, polled): every player and every bot now, in the lobby (city 0: the
    Driver Dome) and in the four cities, as JSON: {players: [{name, city, x, y, rot, car, v}], bots: [[city, x, y,
    rot, cid, name, car, v]], rush: {city: rush_info}} (the hover: the driver, his car and its V; the Rush's time).
    The players: their area connections (car.pos, car.area); the bots: the world's (botworld.W.pos) and the parties'
    (botcity's follow positions in their player's city). Somewhere else (a race, a mission, Neo City): not listed."""
    import json
    import struct
    from ...proxy import live
    from . import botworld
    from .botcity import view_of, game_session
    from ..city_traffic import area_city
    out = {'players': [], 'bots': []}
    seen = set()
    names = names or {}

    def who(cid):
        info = botworld.W.info.get(cid)
        return [int(cid), names.get(int(cid), ''), _car_name(info[1]) if info and info[1] else '',
                int(botworld.W.grade.get(cid, 0) or 0)]
    for s in list(live.values()):
        if getattr(s, 'service', '') != 'area':
            continue
        car = s.state.get('car')
        if car is None or not getattr(car, 'pos', None):
            continue
        v = view_of(s)
        area = v.area if v.area is not None else getattr(car, 'area', None)
        if not isinstance(area, int):
            continue
        n = 0 if area == 0 else area_city(area)
        if n is None or not 0 <= n <= 4:
            continue
        g = game_session(car)
        player = g.state.get('player') if g else None
        if player is None or player.char.cid in seen:
            continue
        seen.add(player.char.cid)
        rot = struct.unpack_from('<f', car.move, 0x24)[0] if getattr(car, 'move', None) and len(car.move) >= 0x28 else 0.0
        pc = getattr(player, 'car', None)
        out['players'].append({'name': player.char.name, 'city': n, 'x': round(car.pos[0], 1), 'y': round(car.pos[1], 1),
                               'rot': round(rot, 3), 'car': _car_name(pc.car_type) if pc else '',
                               'v': int(getattr(pc, 'grade', 0) or 0) if pc else 0})
        for cid, p in list(v.follow.items()):          # his party bots, where his game draws them
            if p and cid not in botworld.W.pos:
                out['bots'].append([n, round(p[0], 1), round(p[1], 1), round(p[3], 3), *who(cid)])
    for cid, p in list(botworld.W.pos.items()):
        place = p[0]
        n = 0 if place == 'dome' else place[1] if isinstance(place, tuple) and place[0] == 'city' else None
        if n is None or not 0 <= n <= 4:
            continue
        out['bots'].append([n, round(p[1], 1), round(p[2], 1), round(p[4], 3), *who(cid)])
    out['rush'] = rush_info()
    return json.dumps(out, separators=(',', ':'))


async def stats_cmd(find, what, args):
    """The bot's driver stats (botstats; the launcher's bot window). Work with the player offline too.
      stats BOTCID                               -> botstats.describe lines (after reading its car's parts), then
                                                    xp LEVEL EXP LEVEL_START_EXP NEXT_LEVEL_EXP
      stats_add BOTCID V C F R                   -> the free points given (errors: not_bot, no_points, max)
      stats_reset BOTCID p|b|both SHARE PLAYER   -> RESET_COST Mito, from the player (p), the bot (b) or both (SHARE
                                                    the player's part): the level points back to free
                                                    (errors: no_mito_player, no_mito_bot, nothing)"""
    from . import botstats
    from .items import add_money
    from types import SimpleNamespace
    db = context.db
    bot = int(args[1])
    r = await db.row("SELECT CNAME, NLEVEL, GOLD FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, bot))
    if not r or bot not in await bots.bot_cids():
        return False, 'not_bot'
    botstats.remember_name(bot, str(r[0]))
    botstats.get(bot, int(r[1] or 1))
    if what == 'stats':
        await botstats.refresh_parts(bot, str(r[0]))
        # + the level's EXP bar as the client's (user 2026-12-08: "abaixo do mitos, tem uma barra que informe o xp para
        # subir de nivel"): xp LEVEL EXP LEVEL_START NEXT_LEVEL (LevelServer.tdf, data.exp_bounds)
        e = await db.row("SELECT NEXP FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, bot))
        lv = int(r[1] or 1)
        lo, hi = context.data.exp_bounds(lv) if getattr(context.data, 'level_exp', None) else (0, 0)
        return True, botstats.describe(bot) + f'\nxp\t{lv}\t{int(e[0] or 0) if e else 0}\t{lo}\t{hi}'
    if what == 'stats_add' and len(args) == 6:
        why = botstats.allocate(bot, [int(x) if x.lstrip('-').isdigit() else 0 for x in args[2:6]])
        return (False, why) if why else (True, botstats.describe(bot))
    if what == 'stats_reset' and len(args) >= 4:
        payer, cost = args[2].lower(), botstats.RESET_COST
        share = cost if payer == 'p' else 0 if payer == 'b' else max(0, min(cost, int(args[3]) if args[3].isdigit() else 0))
        if not sum(botstats.get(bot)['lvl']):
            return False, 'nothing'
        pname = args[4] if len(args) > 4 else ''
        session = find(pname) if pname else None
        player = session.state.get('player') if session else None
        if share:
            if player is not None:
                pc = player.char
            else:
                pr = await db.row("SELECT CID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s)", (db.server_id, pname))
                if not pr:
                    return False, 'no_mito_player'
                pc = SimpleNamespace(cid=int(pr[0]), mito=0)
            got = await db.row("SELECT GOLD FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, pc.cid))
            if not got or int(got[0] or 0) < share:
                return False, 'no_mito_player'
        if cost - share and int(r[2] or 0) < cost - share:
            return False, 'no_mito_bot'
        if share:
            if not await add_money(pc, -share):
                return False, 'no_mito_player'
            if player is not None:              # online: the client's Mito follows
                import struct
                from ...wire import Frame
                from .login import send, stat_frames
                send(session, Frame(0x8a, struct.pack('<iiqq', 1, 1, -share, pc.mito) + b'\0\0'))
                for fr in stat_frames(player):
                    send(session, fr)
        if cost - share:
            await add_money(SimpleNamespace(cid=bot, mito=0), -(cost - share))
        back = botstats.reset(bot)
        if session is not None:
            session.log.note(f'botctl: bot {bot} stats reset: {back} points back, Mito {share} player / {cost - share} bot')
        return True, botstats.describe(bot)
    if what == 'mito' and len(args) == 4 and args[3].lstrip('-').isdigit():
        # the launcher's Trocar: N Mito from the player to the bot (N < 0: from the bot to the player)
        n = int(args[3])
        session = find(args[2])
        player = session.state.get('player') if session else None
        if player is not None:
            pc = player.char
        else:
            pr = await db.row("SELECT CID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s)", (db.server_id, args[2]))
            if not pr:
                return False, 'no_mito_player'
            pc = SimpleNamespace(cid=int(pr[0]), mito=0)
        bc = SimpleNamespace(cid=bot, mito=0)
        src, dst = (pc, bc) if n > 0 else (bc, pc)
        if n and not await add_money(src, -abs(n)):
            return False, 'no_mito_player' if n > 0 else 'no_mito_bot'
        if n:
            await add_money(dst, abs(n))
            if player is not None:
                import struct
                from ...wire import Frame
                from .login import send, stat_frames
                send(session, Frame(0x8a, struct.pack('<iiqq', 1, 1, -n, pc.mito) + b'\0\0'))
                for fr in stat_frames(player):
                    send(session, fr)
        return True, f'{pc.mito}\t{bc.mito}'
    return False, 'usage'


async def lobby_cmd(session, name, bot, rest):
    """botctl lobby NAME BOT go | shop KEY | car CARID | free | cars (botlobby), the player in the game or not."""
    from . import botlobby, botoff, botworld
    if session is not None and session.state.get('player'):
        party = _party(session, bot)
        if party is None:
            return False, 'not_party'
        if _busy(session, bot) and not botlobby.is_held(bot):
            return False, 'busy'
        here, pos = None, None
        from .botcity import view_of
        from ..city_traffic import area_city
        areas = _area_sessions(session)
        if areas:
            s = areas[0]
            v = view_of(s)
            car = s.state.get('car')
            area = v.area if v.area is not None else getattr(car, 'area', None)
            cn = area_city(area) if isinstance(area, int) and area >= 4 else None
            here = 'dome' if area == 0 else 'neo' if area == botworld.neo_area() else \
                ('city', cn) if cn in botworld.CITIES else None
            pos = v.follow.get(bot)
            if pos is None and car is not None and getattr(car, 'pos', None):
                pos = (car.pos[0], car.pos[1], car.pos[2] if len(car.pos) > 2 else 0.0, 0.0)
        if not await botoff.world_on():
            return False, 'no_world'
        if pos is None:
            pos = (0.0, 0.0, 0.0, 0.0)
            here = None
        p = session.state['player']
        return await botlobby.control(session, p.char.cid, party.bots, bot, rest, here, pos)
    owner, rows = await botoff.owner_of(name)
    if owner is None:
        return False, 'no_char'
    if not any(b[0] == bot for b in rows):
        return False, 'not_party'
    if not await botoff.world_on():
        return False, 'no_world'
    return await botlobby.control(None, owner, rows, bot, rest)


def runner_with(bot, name):
    """The name of another runner in the game whose party has this bot (he has it first), or None."""
    from .login import sessions
    for s in list(sessions.values()):
        p = s.state.get('player')
        if p is None or p.char.name.lower() == str(name).lower():
            continue
        party = bots.party_of(s)
        if party is not None and any(b[0] == bot for b in party.bots):
            return p.char.name
    return None


async def control(find, args):
    """admin `botctl` -> (done, reply)."""
    usage = ('usage: botctl party NAME | garage NAME BOTCID | swap NAME BOTCID CARID | mode NAME BOTCID follow|stay | '
             'leave NAME BOTCID | formation NAME [KEY] | farm NAME BOTCID ta JOBIDX|stop | jobs [NAME] | status BOTCID | '
             'stats BOTCID | stats_add BOTCID V C F R | stats_reset BOTCID p|b|both PLAYERSHARE PLAYERNAME | '
             'keep NAME [BOT,BOT,BOT|-] | join NAME BOTCID | newinfo NAME | randname | new NAME BOTNAME AVATAR CARTYPE | remove NAME BOTCID | '
             'world | speednow BOTCID | lic BOTCID | licmain CID,CID,... | rooms BOTCID [NAME]')
    what = args[0].lower() if args else ''
    if what == 'jobs':
        from . import botfarm
        from .jobs import MEDALS, _f
        out = []
        open_ = None                                # jobs NAME: + whether NAME's bots may take it ('' / why)
        if len(args) >= 2:
            from .botoff import owner_of
            owner, _ = await owner_of(args[1])
            open_ = await botfarm.unlocks(owner) if owner is not None else None
        for j in botfarm.jobs_list():               # + the medal time limits and each medal's exp:Mito (the Simular)
            row = botfarm.job_row(j[0])
            lim = ','.join(f'{_f(row, m[2]):g}' for m in MEDALS if m[2])
            rew = ','.join(f'{int(_f(row, m[0]))}:{int(_f(row, m[1]))}' for m in MEDALS)
            got = botfarm.job_places(row)
            pts = ';'.join(f'{q[0]:.0f},{q[1]:.0f}' for q in (got[1] if got else []))
            lock = (botfarm.job_lock(open_, j[0]) or '') if open_ is not None else ''
            out.append('\t'.join(str(x) for x in j) + f'\t{lim}\t{rew}\t{pts}\t{lock}')
        return True, '\n'.join(out)
    if what == 'rooms' and len(args) in (2, 3) and args[1].isdigit():
        # Farm > Race (launcher, overlay): the Battle Zone rooms this bot may open and their rewards (botzone.rooms_info);
        # NAME: its runner, in the game -> which of them he may race in too
        from . import botzone
        import json
        bot = int(args[1])
        host = next((b for b in await botzone.roster() if b[0] == bot), None)
        if host is None:
            return False, 'not_bot'
        player = None
        session = find(args[2]) if len(args) == 3 else None
        p = session.state.get('player') if session is not None else None
        if p is not None:
            player = (p.char.level, p.car.shown_grade() if p.car else 1, session)
        return True, json.dumps(dict(level=host[2], grade=host[3], online=p is not None,
                                     rooms=botzone.rooms_info(host[2], host[3], player)))
    if what in ('newinfo', 'randname', 'new', 'remove'):      # the launcher's "Criar bot" (botmake)
        from . import botmake
        return await botmake.control(find, args)
    if what == 'status' and len(args) == 2 and args[1].isdigit():
        from . import botfarm
        bot = int(args[1])
        for party in list(bots._parties.values()):
            if any(b[0] == bot for b in party.bots):
                return True, botfarm.status(bot) or party.status.get(bot, '')
        return True, ''
    if what == 'keep' and len(args) in (2, 3):
        # the launcher's "Ativado": keep NAME -> the kept bots' names (one a line); keep NAME A,B,C (or -) saves them
        # with the character (bots.SKID_BOTPARTY_TB); a player in the game gets the missing ones in his party at once
        db = context.db
        session = find(args[1])
        player = session.state.get('player') if session else None
        if player is not None:
            pcid = player.char.cid
        else:
            r = await db.row("SELECT CID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE<>'D'", (db.server_id, args[1]))
            if not r:
                return False, 'no_char'
            pcid = int(r[0])
        if len(args) == 3:
            names = [] if args[2] == '-' else [n for n in args[2].split(',') if n]
            if len(names) > bots.PARTY_MAX:
                return False, 'party_full'
            found = []
            for n in names:
                b = await bots.bot_row(name=n)
                if b is None:
                    return False, 'not_bot'
                found.append(b[1])
            await bots.keep_party(pcid, found)
            if player is not None:
                await bots.auto_party(session)
        return True, '\n'.join(await bots.kept_party(pcid))
    if what == 'map' and len(args) == 2 and args[1].isdigit():
        if int(args[1]) == 0:                       # the Simular's Lobby tab: the Driver Dome (botlobby)
            from . import botlobby
            return botlobby.map_lines()
        return map_lines(int(args[1]))
    if what == 'world' and len(args) == 1:          # the launcher's Mapa page: everyone, every city
        from . import botoff
        await botoff.world_on()                     # the bots' world running (normally since the start)
        return True, world_json(await bot_names())
    if what == 'lic' and len(args) == 2 and args[1].isdigit():         # the bot window's licenses (botlic)
        return True, await lic_json(int(args[1]))
    if what == 'licmain' and len(args) == 2:        # the bot window's list and info: each bot's mounted licenses
        cids = [int(x) for x in args[1].split(',') if x.isdigit()][:300]
        return True, await licmain_json(cids)
    if what == 'speednow' and len(args) == 2 and args[1].isdigit():    # the bot window's live mph
        sp = speed_now(int(args[1]))
        return True, 'none' if sp is None else f'{sp:.2f}'
    if what in ('stats', 'stats_add', 'stats_reset', 'mito') and len(args) >= 2 and args[1].isdigit():
        ok, text = await stats_cmd(find, what, args)
        if ok and what == 'stats':                  # + the estimates (perf_line)
            try:
                text = text + '\n' + perf_line(int(args[1]))
            except Exception as e:
                print(f'botctl stats perf: {e!r}', flush=True)
        return ok, text
    if len(args) < 2:
        return False, usage
    what, name = args[0].lower(), args[1]
    if what == 'lang':                              # botctl lang NAME pt|en|ru: his bots' chat lines (botlang)
        from . import botlang
        if len(args) != 3 or not botlang.set_lang(name, args[2].lower()):
            return False, 'usage: botctl lang NAME pt|en|ru'
        return True, args[2].lower()
    session = find(name)
    bot_arg = args[2] if len(args) >= 3 else ''
    if what in ('farm', 'goto', 'mode', 'leave', 'swap', 'lobby', 'join') and str(bot_arg).isdigit() \
            and runner_with(int(bot_arg), name):
        # another runner in the game has it in his party: his (user 2026-12-28: "os bots dar prioridade daquele
        # corredor que esteja jogando com cliente")
        return False, 'other_runner'
    if what == 'party':
        return True, await party_lines(session)
    if what == 'lobby' and len(args) >= 4 and args[2].isdigit():
        return await lobby_cmd(session, name, int(args[2]), args[3:])
    if (not session or not session.state.get('player')) and what in ('sim', 'farm', 'goto', 'mode'):
        from . import botoff                    # the Simular with the game closed: the kept bots, on their own
        return await botoff.control(name, args)
    if not session or not session.state.get('player'):
        return False, 'not_online'
    if what == 'sim':
        return True, await sim_json(session)
    if what == 'join' and len(args) == 3 and args[2].isdigit():    # the bot window's Mais: into the party now
        why = await bots.join_one(session, int(args[2]))
        return (False, why) if why else (True, 'joined')
    if what == 'goto' and len(args) == 5:
        from . import botfarm
        party = bots.party_of(session)
        bot = int(args[2]) if args[2].isdigit() else 0
        if party is None or not any(b[0] == bot for b in party.bots):
            return False, 'not_party'
        from . import botlobby
        if botlobby.is_held(bot):
            return False, 'in_lobby'
        if botfarm.busy(bot) and botfarm.farms[bot].kind != 'goto' or _busy(session, bot):
            return False, 'busy'
        botfarm.farms.pop(bot, None)
        try:
            why = botfarm.start_goto(session, party, bot, float(args[3]), float(args[4]))
        except ValueError:
            return False, 'usage'
        return (False, why) if why else (True, 'goto')
    if what == 'formation':
        from .botcity import FORMATIONS
        party = bots.party_of(session)
        if party is None:
            return False, 'not_party'
        if len(args) > 2:
            if args[2] not in FORMATIONS:
                return False, 'usage: botctl formation NAME [' + '|'.join(FORMATIONS) + ']'
            party.formation = args[2]
            session.log.note(f'botctl: party formation {args[2]}')
        return True, party.formation
    try:
        bot = int(args[2])
    except (IndexError, ValueError):
        return False, usage
    party = _party(session, bot)
    if party is None:
        return False, 'not_party'
    if what == 'garage':
        return True, '\n'.join('\t'.join(str(int(x) if isinstance(x, bool) else x) for x in c) for c in await garage(bot))
    from . import botfarm, botlobby
    if botlobby.is_held(bot):                       # in the Simular's lobby: "Seguir" lets it go, the rest waits
        if what == 'mode' and len(args) == 4 and args[3] == 'follow':
            botlobby.free(bot, True)
            from .botchat import say
            say(session, 'party', next(b[1] for b in party.bots if b[0] == bot), 'Saindo do lobby, to indo ai!')
            return True, 'follow'
        if what == 'farm' and len(args) >= 4 and args[3] == 'stop' and not botfarm.busy(bot):
            return True, 'stopped'
        if what == 'farm' and len(args) >= 4 and args[3] == 'stop':
            pass                                    # its race from the lobby: stopped as any farm (below; user
                                                    # 2026-12-26 19:27: "nao consigo parar o meu bot de correr")
        elif what == 'farm':                        # an order lets it go from the lobby (user 2026-12-15 17:00)
            botlobby.free(bot, True)
        elif what in ('swap', 'mode'):
            return False, 'in_lobby'
    if what == 'farm' and len(args) >= 4:
        if args[3] == 'stop':                       # the first time it ends what it is doing; again: at once
            got = botfarm.stop_soft(party, bot)
            from .botchat import say
            say(session, 'party', next(b[1] for b in party.bots if b[0] == bot),
                'Ok, termino isso e volto!' if got == 'finishing' else 'Parei de farmar, to voltando!')
            session.log.note(f'botctl: bot {bot} farm stop: {got}')
            return True, got
        section = None                              # race / raceteam KEY: the room picked (botzone.section_key)
        if args[3] in ('race', 'raceteam') and len(args) == 5 and not args[4].isdigit():
            from .botzone import section_of_key
            section = section_of_key(args[4])
            args = args[:4]
        if args[3] in ('race', 'raceteam', 'rush', 'huv') and len(args) == 4:
            from .botchat import say
            if args[3] == 'huv':                    # Chase HUV: OMD only, and it calls every OMD bot of the party
                db = context.db
                omd = []
                for b in party.bots:
                    r = await db.row("SELECT GUILDTYPE FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, b[0]))
                    if r is not None and int(r[0] or 0) != 1:
                        omd.append(b)
                if not any(b[0] == bot for b in omd):
                    return False, 'not_omd'
                went = [b for b in omd if not botfarm.busy(b[0]) and not _busy(session, b[0])]
                for b in went:
                    botfarm.start_other(session, party, b[0], 'huv')
                if went:
                    say(session, 'party', went[0][1], 'Bora caçar HUV, OMD! ' + ', '.join(b[1] for b in went[1:]) +
                        (' vem comigo!' if len(went) > 1 else ''))
                session.log.note(f'botctl: chase HUV farm: {[b[1] for b in went]}')
                return True, 'farm'
            if _busy(session, bot) or botfarm.busy(bot):
                return False, 'busy'
            team = args[3] == 'raceteam'            # a team race (user 2026-12-15): crew x crew or party x party
            botfarm.start_other(session, party, bot, 'race' if team else args[3], team, section)
            say(session, 'party', next(b[1] for b in party.bots if b[0] == bot),
                {'race': f'Vou correr na Battle Zone{" (" + section + ")" if section else ""}, te mando o premio!', 'rush': 'Vou esperar o rush e caçar o HUV!',
                 'raceteam': f'Vou abrir uma corrida de equipe na Battle Zone{" (" + section + ")" if section else ""}!'}[args[3]])
            session.log.note(f'botctl: bot {bot} farms {args[3]}' + (f' in {section}' if section else ''))
            return True, 'farm'
        if args[3] == 'ta' and len(args) == 5 and args[4].isdigit():
            if _busy(session, bot) or botfarm.busy(bot):
                return False, 'busy'
            lock = botfarm.job_lock(await botfarm.unlocks(session.state['player'].char.cid), int(args[4]))
            if lock:                                # not open in the player's story yet (2026-12-13)
                return False, lock
            why = botfarm.start(session, party, bot, int(args[4]))
            if why:
                return False, why
            from .botchat import say
            row = botfarm.job_row(int(args[4]))
            say(session, 'party', next(b[1] for b in party.bots if b[0] == bot),
                f'Fui fazer {row[4].strip()}! Te mando o que eu ganhar.')
            session.log.note(f'botctl: bot {bot} farms delivery {row[0]}')
            return True, 'farm'
        return False, usage
    if botfarm.busy(bot) and what in ('swap', 'mode'):
        if what == 'mode' and len(args) == 4 and args[3] == 'follow':      # "Seguir o corredor": the farm ends
            botfarm.stop(party, bot)
            return True, 'follow'
        return False, 'busy'
    if what == 'swap' and len(args) == 4 and args[3].isdigit():
        return await swap(session, party, bot, int(args[3]))
    if what == 'mode' and len(args) == 4 and args[3] in ('follow', 'stay'):
        from .botchat import say
        bname = next(b[1] for b in party.bots if b[0] == bot)
        if args[3] == 'stay':
            party.modes[bot] = ('stay', None)            # botcity fills in the area the player is in
            say(session, 'party', bname, 'Beleza, fico esperando aqui.')
        else:
            was = party.modes.get(bot)
            if was and was[0] == 'stay':
                party.modes[bot] = ('return', was[1])
            say(session, 'party', bname, 'To indo ai!')
        session.log.note(f'botctl: the bot {bname!r} {args[3]}')
        return True, args[3]
    if what == 'leave':
        from .botchat import say
        bname = next(b[1] for b in party.bots if b[0] == bot)
        say(session, 'party', bname, 'Falou, ate a proxima!')
        botfarm.stop(None, bot)
        party.modes.pop(bot, None)
        party.status.pop(bot, None)
        await bots.banish(session, bots.serial_of(bot))
        session.log.note(f'botctl: the bot {bname!r} left the party')
        return True, 'left'
    return False, usage
