"""Bot licenses (user 2026-12-14, roadmap: "colocar licencas nos bots, onde mostra o que cada um e bom ... o bot que
cria comeca do rookie e vai conseguindo ao seguir o que pede para desbloquear outras licencas, e as licencas faz efeito
nos bots"; the answers: the game's own conditions, the made bots evolve and the others keep fixed ones, the game's own
bonuses, shown in the launcher's bot window, the game's license window and the party chat).

The player's made bots (botmake.made_cids) have licenses as a player has (licenses.py, the same tables by the bot's cid:
SKID_PLAYMODE_TB GC_* counters, LIC_<id> held, LICSLOTS mounted; botmake gives Rookie at creation). Their activities count
the conditions a player's do: a delivery (GC_QuickService, the medal, the job's GC_Quick* / GC_QuickG*), a race in the
Battle Zone (GC_BattlePersonal, GC_BattleTrack<City>), a HUV chase cleared (GC_ChasingClear, _<city>; helping the
player's: GC_PartyChasingClear too), a Rush Time (GC_RushtimeClear, GC_LuckyDriver won). A license is gained when its
License.xlt conditions are met (licenses.value on a stand-in player: no quests, no guild); it is mounted at once while a
slot is free, else in place of a lower Grade one (the race ladder Rookie..No.9 keeps slot 1), and a party bot says it
in the party chat. Their mounted licenses' effects raise their rewards as a player's (licenses.bonus by activity).

The world's bots keep fixed licenses (world_licenses), not stored: what they are good at, by their level and their two
best stats: the race ladder by level in slot 1, then Curva / Velocidade -> Ind. Battle, Foco -> HUV Hunter, Ritmo ->
Delivery (the city grades of their home city), each grade by level.
"""
import struct
from types import SimpleNamespace

from .. import context

LADDER = (7000, 7001, 7002, 7003, 7004, 7005, 7006, 7007, 7010)         # Rookie, Class E .. AAA, No.9
LADDER_LEVEL = (0, 8, 15, 25, 35, 45, 55, 65, 75)                       # the world bots' rung by level
STYLE = {                                                             # a world bot's best stats -> licenses by level
    'curve': ((20, 7015), (40, 7016), (60, 7017)),                    # Ind. Battle Semi Pro / Pro / Master
    'speed': ((25, 7012), (45, 7013), (65, 7014)),                    # Team Battle Semi Pro / Pro / Master
    'focus': ((15, 7035), (30, 7036), (45, 7037), (60, 7038)),        # HUV Hunter C / B / A / Master
    'rhythm': ((10, 7019), (20, 7020), (30, 7021), (40, 7022)),       # Moon Palace Grade C / B / A / Master
}
CITY_GRADES = {1: (7019, 7020, 7021, 7022), 2: (7023, 7024, 7025, 7026), 3: (7027, 7028, 7029, 7030),
               4: (7031, 7032, 7033, 7034)}

_players = {}           # made bot cid -> its stand-in player (licenses state on .lic)


def evolves(cid):
    from .botmake import made_cids
    return int(cid) in made_cids


async def player(cid):
    """A made bot's stand-in player for licenses.py (char: cid, name, guild 0; no quests), its state loaded once."""
    from . import licenses
    p = _players.get(cid)
    if p is None:
        db = context.db
        r = await db.row("SELECT CNAME, NLEVEL FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
        if not r:
            return None
        p = SimpleNamespace(char=SimpleNamespace(cid=int(cid), name=str(r[0]).strip(), guild=0, level=int(r[1] or 1),
                                                 city=1), quests=[])
        await licenses.load(p)
        _players[cid] = p
    return p


def _grade(lid):
    from . import licenses
    return (licenses.tables().licenses.get(lid) or {}).get('reward', 0)


async def _mount(p, lid):
    """Mount a new license: a free slot, else in place of the lowest Grade one (slot 1 keeps the race ladder)."""
    from . import licenses
    st = p.lic
    slots = licenses.mounted(st)
    if lid in slots:
        return
    if lid in LADDER:                               # the race ladder: slot 1, a higher rung only
        if slots[0] in LADDER and LADDER.index(slots[0]) >= LADDER.index(lid):
            return
        i = 0
    else:
        free = [k for k in range(1, licenses.SLOTS) if not slots[k]]
        if free:
            i = free[0]
        else:
            k = min(range(1, licenses.SLOTS), key=lambda k: _grade(slots[k]))
            i = k if _grade(slots[k]) < _grade(lid) else None
    if i is None:
        return
    slots[i] = lid
    st['slots'] = slots
    db = context.db
    await db.update_or_insert(licenses.SLOTS_SQL[0], (*slots, db.server_id, p.char.cid),
                              licenses.SLOTS_SQL[1], (db.server_id, p.char.cid, p.char.name, *slots))


async def check(p):
    """Gain every license whose conditions are met -> the ids gained (as licenses.check, without a session)."""
    from . import licenses
    st, t, gained = p.lic, licenses.tables(), []
    changed = True
    while changed:
        changed = False
        for lid, lic in t.licenses.items():
            if not lic['support'] or lid in st['held'] or not lic['conds']:
                continue
            met = [licenses.value(p, n) >= target for n, target in lic['conds']]
            if (any(met) if lic['any'] else all(met)):
                st['held'][lid] = True
                await licenses._add(p.char.cid, p.char.name, f'LIC_{lid}', 1)
                gained.append(lid)
                changed = True
    for lid in sorted(gained, key=_grade):
        await _mount(p, lid)
    if gained:
        st['version'] += 1
    return gained


async def count(cid, names, session=None):
    """Count conditions for a made bot (names without "GC_" taken as given), then gain; a party bot tells the party.
    -> the license names gained."""
    if not names or not evolves(cid):
        return []
    from . import licenses
    p = await player(cid)
    if p is None:
        return []
    for name in names:
        if not name.startswith(('GC_', 'GCM_')):
            name = 'GC_' + name
        p.lic['gc'][name] = p.lic['gc'].get(name, 0) + 1
        await licenses._add(p.char.cid, p.char.name, name, 1)
    got = [licenses.tables().licenses[i]['name'] for i in await check(p)]
    line = (f'bot licenses: {p.char.name} counts ' + ', '.join(n if n.startswith('GC') else 'GC_' + n for n in names)
            + (f'; gained {got}' if got else ''))       # (so a log shows they score: user 2026-12-16 06:14)
    print(line, flush=True)                         # server.out: kept when the game's log is gone (a crash)
    try:
        if session is not None:
            session.log.note(line)
    except Exception:
        pass
    if got and session is not None:
        try:
            from .botchat import say
            say(session, 'party', p.char.name, 'Ganhei a licença ' + ', '.join(got) + '!')
        except Exception:
            pass
    return got


def delivery_names(row, medal):
    """GC names of a delivery (jobs.count_delivery's): medal 1 gold, 2 silver, 3 bronze, else none."""
    from . import licenses
    names = ['QuickService'] + ({1: ['QuickGold'], 2: ['QuickSiver'], 3: ['QuickBronze']}.get(medal, []))
    num = row[0][2:] if row and str(row[0]).startswith('a_') and str(row[0])[2:].isdigit() else None
    if num and medal in (1, 2, 3):
        for gc in licenses.tables().gc_id:
            if gc.startswith('GC_Quick') and gc.endswith('_' + num[-3:]) and (medal == 1 or not gc.startswith('GC_QuickG')):
                names.append(gc)
    return names


def city_names(base, city, idx=0):
    from .licenses import CITY_SUFFIX
    sfx = CITY_SUFFIX.get(city)
    return [base] + ([f'{base}_{sfx[idx]}' if idx == 1 else f'{base}{sfx[idx]}'] if sfx else [])


async def room_race(room):
    """A race over in a room (rooms, after the result): the player's made bots that raced in it as AIs (his party
    bots in his room, user 2026-12-15 16:19: "se os meus bots estiver correndo comigo, tambem conta para eles ... de
    tipo de sala") count a battle of the room's kind and a race on its track's city. A farm room's own bots count
    through botfarm.race_reward (room.farm_hooks)."""
    from . import rooms
    from .licenses import city_of_track
    hooks = getattr(room, 'farm_hooks', {}) or {}
    raced = [a for a in room.ais if getattr(a, 'bot_cid', None) and evolves(a.bot_cid) and a.bot_cid not in hooks]
    if not raced or rooms.mission_room(room):     # (room.racers holds the players only: every AI in it raced)
        return
    try:
        city = city_of_track(room.map_id)
    except Exception:
        city = None
    names = ['BattleTeam' if rooms.team_room(room.type) else 'BattlePersonal'] + city_names('BattleTrack', city)[1:]
    for a in raced:
        owner = getattr(a, 'party_of', None)
        sess = next((m.session for m in room.humans if m.session is not None and m.session.state.get('player')
                     and m.session.state['player'].char.cid == owner), None)
        await count(a.bot_cid, names, sess)


async def bonus(cid, activity=None, city=None):
    """(exp %, Mito %) of a made bot's mounted licenses for an activity (licenses.bonus); (0, 0) for the others."""
    if not evolves(cid):
        return 0, 0
    from . import licenses
    p = await player(cid)
    return licenses.bonus(p, activity, city) if p is not None else (0, 0)


def world_licenses(cid, level=None, city=1):
    """A world bot's fixed licenses: (held ids, 3 mounted ids) by its level and its two best stats."""
    from . import botstats, botworld
    lv = int(level or botworld.W.level.get(cid, 1) or 1)
    rung = max(i for i, need in enumerate(LADDER_LEVEL) if lv >= need)
    held = list(LADDER[:rung + 1])
    mount = [LADDER[rung], 0, 0]
    try:
        v = botstats.get(cid, lv)['v']
        best = sorted(range(len(botstats.STATS)), key=lambda i: -v[i])[:2]
        styles = [botstats.STATS[i] for i in best]
    except Exception:
        styles = ['curve', 'focus']
    k = 1
    for s in styles:
        steps = STYLE[s] if s != 'rhythm' else tuple(zip((10, 20, 30, 40), CITY_GRADES.get(city, CITY_GRADES[1])))
        got = [lid for need, lid in steps if lv >= need]
        if got:
            held += got
            mount[k] = got[-1]
            k += 1
    return sorted(set(held)), mount


async def licenses_of(cid, level=None):
    """(held ids, mounted ids, {condition name: value}) of any bot: a made bot's own, else its fixed ones."""
    if evolves(cid):
        from . import licenses
        p = await player(cid)
        if p is not None:
            t = licenses.tables()
            return sorted(p.lic['held']), licenses.mounted(p.lic), {n: licenses.value(p, n) for n in t.gc_id}
    if level is None:
        from . import botworld
        if cid not in botworld.W.level:             # not in the world now: its level in the database
            from .bots import bot_row
            r = await bot_row(cid=cid)
            level = r[3] if r else None
    held, mount = world_licenses(cid, level)
    return held, mount, {}


def status_frames(act, serial, name, held, mount, values):
    """0x29b LicenseStatusAck and 0x29c LCondStatusAck for a bot (licenses.license_status's layout)."""
    from ...wire import Frame
    from .records import wstr
    from . import licenses
    t = licenses.tables()
    a = Frame(0x29b, struct.pack('<III', act, serial, len(held)) + wstr(name, 42)
              + struct.pack(f'<{licenses.SLOTS}H', *mount) + b''.join(struct.pack('<HHH', i, 0, 0) for i in held))
    entries = [(i, int(values.get(n, 0))) for i, n in sorted(t.gc_name.items())]
    b = Frame(0x29c, struct.pack('<IIHHI', act, serial, len(entries), 0, len(entries))
              + b''.join(struct.pack('<HI', i, max(0, min(v, 0xffffffff))) for i, v in entries))
    return a, b
