"""A bot's own Chase HUV, seen (user 2026-12-09: "Eu queria real, como fosse o pedido chegar nela, ela ir ate o ponto
que aparece os huvs e ir atras deles. Com icone do huv no mapa igual do design do triangulo, com sua barra de vida e hp
no meio"). Before, a call made the bot drive hard to a random far station while the catches were rolled along the
chase time, and a bot that came from outside the city (the Dome, Neo City) had no position: it was not drawn at all.

A HUV call (botfarm.huv_step, every CALL_EVERY s while it looks for HUVs) makes a Chase:
  1. the HUVs (1-4, botfarm.bot_huv: HuvTable rows of the caller's level) wait at a spawn point of the city: a place
     of Init/ChaseSpawn.xlt (the game's own HUV spawn list) found by name among the city's icons (data.chase_spawns;
     else a station), SPAWN_NEAR..SPAWN_FAR m from the caller when there is one;
  2. all together (user 2026-12-09 16:29: "se um chamar e outros bots estiver andando, parado, ele vai ser chamado e
     fazer junto com bot que chamou; e se for 3 fazer mesmo tempo, vai fazer o mesmo chase huv"): the same player's
     other OMD bots in that city join it (recruit): the ones looking for HUVs, and the free ones following / staying /
     driving in the city (a Chase HUV farm for them, info 'joined': after the chase they go back to what they did);
     not the ones on another job (delivery, race, rush);
  3. each drives there on the roads with its booster (leg 'to_spawn', drawn);
  4. within WAKE m of one of them (or WAKE_BY s after the call) the HUVs flee, each to another far place of the city
     at its HuvTable speed (column 5, km/h), on and on; each bot goes after the HUV the fewest bots chase
     (the nearest of those), at its own top speed (CHASE_SPEED 1.0: 1.25 from 16:29 was "muito rapidos", user 16:43;
     the HUVs at their own speed and CONTACT 18 m again, 16:45), on a way to where that HUV will be
     (replanned every REPLAN s); within CONTACT m it rides BEHIND m behind it (on the HUV's own way) and hits it every
     HIT_EVERY s;
  5. a hit lands by its Foco / car (the catch chance botfarm used before, at most 95 %; a miss knocks it off 1 time in
     KNOCK_OFF); its damage is the same as in the player's chase (botassist.damage: 0.8 x the speed x Crash x Foco,
     the powers); a landed hit rolls a drop as a player's hit does (drop(): combo.drop mode 0, to the bot's
     inventory; info 'drops' for the Simular's corner, the party chat with the player in the game); the HUV's HP is
     its HuvTable durability (column 10: 30 at level 5, 2045 at 70); at 0 it is caught and stays on the map at 0 HP
     for GONE_AFTER s;
  6. Fantasma do bem / plus / Predador: after botassist.jump_after s without contact it is put behind its HUV;
  7. the chase ends at botfarm.chase_time (60-150 s, the caller's) or with all caught; the others escape. Every bot of
     the chase gets the exp and Mito of every HUV caught (as a party's chase; botfarm.give).
The map (the launcher's Simular): farm_info 'huvs' [[x, y, rot, hp, hp max, name, state]], 'spawn' [x, y, name],
'drops' [[age s, item id, item name]].
"""
import asyncio
import math
import random
import time

from .. import context

rnd = random.Random()

WAKE = 90.0             # m: the HUVs flee when a bot is this close to them
WAKE_BY = 45.0          # s after the call they flee anyway
CONTACT = 18.0          # m: close enough to hit (25 for 16:29-16:45; the user: "nao precisa disso")
BEHIND = 9.0            # m behind the HUV while hitting it
HIT_EVERY = 1.2         # s, as botassist
KNOCK_OFF = 4           # a miss knocks it off its HUV 1 time in this many
REPLAN = 2.0            # s between two ways after a HUV
CHASE_SPEED = 1.0       # x the bot's top speed after a HUV (1.25 for 16:29-16:43: "muito rapidos", back to its own)
HUV_PACE = 1.0          # x the HUV's HuvTable speed (0.9 for 16:29-16:45; the user: "nao precisa disso")
SPAWN_NEAR, SPAWN_FAR = 250.0, 1200.0
FLEE_MIN = 400.0        # m: a HUV flees to a place at least this far
GONE_AFTER = 3.0        # s a caught HUV stays on the map
HUV_ACC = 5.0           # m/s^2
GAP = 10.0              # m between two waiting HUVs
DROP_SHOWN = 8.0        # s a drop stays in the Simular's corner


class Huv:
    def __init__(self, row):
        self.row = row
        self.name = str(row.get('name', 'HUV')).strip()
        self.hpmax = max(1.0, float(row.get('durability') or 30))
        self.hp = self.hpmax
        self.speed = max(15.0, float(row.get('speed') or 120) / 3.6 * HUV_PACE)
        self.samples = []
        self.t0 = 0.0
        self.off = 0.0                  # s into its first way where it waits (the HUVs one behind the other)
        self.state = 'wait'             # wait, flee, caught, gone
        self.at = 0.0                   # when it was caught
        self.boost_until = 0.0          # on its nitro until (a hit; botcity.huv_moves)


class Chase:
    """One call's HUVs, shared by the bots that go after them."""
    def __init__(self, n, owner, spawn, hv, now):
        self.n, self.owner, self.spawn, self.hv = n, owner, spawn, hv
        self.members = []               # bot cids
        self.called = now
        self.start = None               # when they fled
        self.until = None
        self.over = False
        self.caught, self.exp, self.money = 0, 0, 0
        self.done_at = None             # the last tick advanced


chases = []             # the chases running


def at(samples, t0, now):
    """(x, y, z, rot, speed) on samples [(t, x, y, z, rot, speed, heading)] at now (as botfarm.position)."""
    if not samples:
        return None
    u = max(0.0, (now - t0) / 0.1)
    k = min(len(samples) - 1, int(u))
    _, x, y, z, rot, sp = samples[k][:6]
    if k + 1 < len(samples):
        a = u - k
        _, x2, y2, z2, rot2, sp2 = samples[k + 1][:6]
        x, y, z = x + (x2 - x) * a, y + (y2 - y) * a, z + (z2 - z) * a
        rot += math.remainder(rot2 - rot, 2 * math.pi) * a
        sp += (sp2 - sp) * a
    return x, y, z, rot, sp


def ended(samples, t0, now):
    return not samples or now - t0 >= samples[-1][0] - 0.2


def run(path, vmax, speed=0.0):
    """Samples of a HUV driving path at vmax m/s."""
    from . import botroad
    r = botroad.PathRun(path, vmax, HUV_ACC, speed, stop_at_end=False, boost=1.0, turn=botroad.TURN_SPEED)
    out, t = [], 0.0
    while t < 600:
        x, y, z, rot, sp, done = r.step(0.1)
        t += 0.1
        out.append((t, x, y, z, rot, sp, rot))
        if done:
            break
    return out


def places(n):
    """[(x, y, z, name)] where city n's HUVs come out: ChaseSpawn's places, else its stations."""
    t = context.data
    got = list(getattr(t, 'chase_spawns', {}).get(n, []))
    if not got:
        got = [(*xyz[:3], f'Station {k}') for k, xyz in getattr(t, 'stations', {}).get(n, {}).items()]
    return got


def pick_spawn(n, pos):
    ps = places(n)
    if not ps:
        return None
    if pos is None:
        return rnd.choice(ps)
    d = [(math.hypot(p[0] - pos[0], p[1] - pos[1]), p) for p in ps]
    mid = [p for k, p in d if SPAWN_NEAR <= k <= SPAWN_FAR]
    return rnd.choice(mid) if mid else min(d)[1]


def flee(n, h, start, speed=0.0):
    """A new way for h from start (x, y, z) to a far place of city n -> True if it has one."""
    from . import botfarm
    ps = places(n)
    far = [p for p in ps if math.hypot(p[0] - start[0], p[1] - start[1]) >= FLEE_MIN] or ps
    for p in rnd.sample(far, min(4, len(far))):
        path = botfarm.route(n, [tuple(start[:3]), p[:3]])
        if path and len(path) > 1:
            h.samples = run(path, h.speed, speed)
            return True
    return False


def arrive(f):
    """A bot with no place in the city (it came from the Dome, Neo City, another city): it comes in at a station."""
    if f.pos:
        return
    sts = list(getattr(context.data, 'stations', {}).get(f.n, {}).values()) or [p[:3] for p in places(f.n)]
    if sts:
        x, y, z = rnd.choice(sts)[:3]
        f.pos = (x, y, z, 0.0)


def bot_at(f, now):
    from . import botfarm
    got = botfarm.position(f.cid, f.n, now)
    if got:
        return got
    if f.pos:
        return (*f.pos[:4], 0.0)
    return None


def _here(f, now):
    ch = f.info.get('ch')
    sp = ch.spawn if ch else (0.0, 0.0, 0.0)
    return bot_at(f, now) or (sp[0], sp[1], sp[2], 0.0, 0.0)


def huv_pos(h, now):
    if h.state == 'wait':
        return at(h.samples, now - h.off, now)
    if h.state == 'caught':
        return at(h.samples, h.t0, h.at)
    return at(h.samples, h.t0, now)


def player_joins(f):
    """The call of a party bot with its player in the game in the same city (user 2026-12-09 17:41: "Se eu estiver no
    jogo e os bots aceitar o pedido, eu irei entrar junto com eles no huv. Somente se eu estiver na mesma cidade"):
    a real chase for the player (chase.open_chase: 0xb5, as a party member gets it; his client drives the HUVs, at a
    ChaseSpawn place near him), his bots after them with him (botassist). Not while he is in a chase, a room or an
    instant mission, nor a ROO player without a HUV Call Unit. -> True if it started."""
    s = f.session
    if f.off or s is None or not s.state.get('player') or s.state.get('chase') is not None or s.state.get('instant'):
        return False
    try:
        from . import botfarm, bots
        from .botctl import _area_sessions
        from .chase import open_chase, pick_huv, is_roo, call_units
        from .rooms import room_of
        if room_of(s) is not None:
            return False
        n, _ = botfarm.here(s, f.cid)
        if n is None or n != f.n:
            return False
        p = s.state['player']
        if is_roo(p) and not call_units(p):
            return False
        areas = _area_sessions(s)
        car = areas[0].state.get('car') if areas else None
        pos = getattr(car, 'pos', None)
        spawn = pick_spawn(n, pos)
        r = pick_huv(p.char.level)
        if spawn is None or r is None:
            return False
        open_chase(s, 0, spawn[0], spawn[1], spawn[2], 0.0, r)
        party = bots._parties.get(f.owner)
        name = next((b[1] for b in party.bots if b[0] == f.cid), 'Bot') if party else 'Bot'
        from .botchat import say
        say(s, 'party', name, f'Chegou um chamado de HUV perto de {spawn[3]}! Bora junto!')
        s.log.note(f'bot chase: {name} got a HUV call, the player chases with his bots ({r["name"]} L{r["level"]}, '
                   f'{spawn[3]})')
        return True
    except Exception as e:
        try:
            s.log.note(f'bot chase: the player could not join: {e!r}')
        except Exception:
            pass
        return False


def call(f, now, rows):
    """A HUV call of farm f: with its player in the game in its city, his own chase with his bots (player_joins);
    else the HUVs wait at a spawn point, f and the player's other free OMD bots in the city drive there. -> False if
    the city has no way for it."""
    if player_joins(f):
        return True
    arrive(f)
    here = bot_at(f, now)
    spawn = pick_spawn(f.n, here)
    if spawn is None or here is None:
        return False
    hv = []
    for row in rows:
        h = Huv(row)
        if not flee(f.n, h, spawn[:3]):
            continue
        k = len(hv)                                 # one behind the other on its way out
        h.off = next((s[0] for s in h.samples if math.hypot(s[1] - h.samples[0][1], s[2] - h.samples[0][2]) >= GAP * k),
                     0.0)
        hv.append(h)
    if not hv:
        return False
    ch = Chase(f.n, f.owner, spawn, hv, now)
    chases.append(ch)
    join(f, ch, now)
    f.info['leader'] = True
    recruit(f, ch, now)
    return True


def join(f, ch, now):
    """f goes after ch's HUVs: to the spawn point (or after them, if they flee already)."""
    from . import botfarm
    arrive(f)
    i = f.info
    i.update(ch=ch, count=len(ch.hv), caught=0, tried=0, exp=0, money=0, hits=0, target=None, attached=None,
             replan_at=0.0, contact_at=now, hit_at=0.0, leader=False)
    i['huvs'] = [h.row for h in ch.hv]
    i.pop('call_at', None)
    if f.cid not in ch.members:
        ch.members.append(f.cid)
    here = bot_at(f, now)
    if ch.start is not None:                        # they flee already: after them at once
        f.leg = 'chase'
        f.samples, f.t0 = [(0.0, here[0], here[1], here[2], here[3], here[4], here[3])], now
        return
    path = botfarm.route(f.n, [here[:3], ch.spawn[:3]]) if here else None
    f.samples = botfarm.drive(path, f.cid, 1.0, speed=here[4]) if path else []     # to its HUVs: no nitro yet
    f.t0 = now
    f.until = now + (f.samples[-1][0] if f.samples else 5.0)
    f.leg = 'to_spawn'


def _omd(cid):
    try:
        from .botctl import _omd as known
        return known.get(cid) is True
    except Exception:
        return False


def recruit(f, ch, now):
    """The same player's other OMD bots in city f.n come along: the ones looking for HUVs, and the free ones (following,
    staying, driving in the city) -> [cids joined]."""
    from . import botfarm, bots, botworld
    got = []
    for cid, o in list(botfarm.farms.items()):      # looking for HUVs already
        if o is f or o.owner != f.owner or o.n != f.n or o.kind != 'huv' or o.info.get('ch') is not None:
            continue
        if o.leg in ('to_spawn', 'chase') or o.stop_after:
            continue
        join(o, ch, now)
        got.append(cid)
    if f.off:                                       # the player out of the game: his kept bots driving in the city
        try:
            from . import botoff
            mine = set(botoff.kept_cids.get(f.owner, ()))
        except Exception:
            mine = set()
        for cid in mine:
            if cid in botfarm.farms or not _omd(cid):
                continue
            p = botworld.W.pos.get(cid)
            if not (p and isinstance(p[0], tuple) and p[0] == ('city', f.n)):
                continue
            o = botoff.start_farm(f.owner, cid, 'huv', f.n)
            o.info['joined'] = True
            join(o, ch, now)
            got.append(cid)
    elif f.session is not None and f.session.state.get('player'):
        party = bots._parties.get(f.owner)
        for b in (party.bots if party else []):
            cid = b[0]
            if cid == f.cid or cid in botfarm.farms or not _omd(cid):
                continue
            try:
                n, pos = botfarm.here(f.session, cid)
            except Exception:
                n, pos = None, None
            if n != f.n or not pos:
                continue
            botfarm.start_other(f.session, party, cid, 'huv')
            o = botfarm.farms.get(cid)
            if o is None:
                continue
            o.info['joined'] = True
            join(o, ch, now)
            got.append(cid)
            try:
                from .botchat import say
                say(f.session, 'party', b[1], 'To indo junto no chase!')
            except Exception:
                pass
    return got


def advance(ch, now):
    """The HUVs of ch at now (once a tick, whichever bot comes first)."""
    from . import botfarm
    if ch.done_at == now or ch.over:
        return
    ch.done_at = now
    if ch.start is None:
        near = False
        for cid in ch.members:
            o = botfarm.farms.get(cid)
            b = bot_at(o, now) if o is not None else None
            if b and math.hypot(b[0] - ch.spawn[0], b[1] - ch.spawn[1]) <= WAKE:
                near = True
        if not near and now - ch.called < WAKE_BY:
            return
        for h in ch.hv:                             # they saw them: off they go
            h.state, h.t0 = 'flee', now - h.off
        lead = next((c for c in ch.members if c in botfarm.farms and botfarm.farms[c].info.get('leader')), None)
        ch.start = now
        ch.until = now + botfarm.chase_time(lead if lead is not None else (ch.members[0] if ch.members else 0))
    for h in ch.hv:
        if h.state == 'caught' and now - h.at >= GONE_AFTER:
            h.state = 'gone'
        if h.state == 'flee' and ended(h.samples, h.t0, now):       # on to another place
            p = huv_pos(h, now)
            if p and flee(ch.n, h, p[:3], p[4]):
                h.t0 = now
                for cid in ch.members:              # the bots riding behind it: on its new way
                    o = botfarm.farms.get(cid)
                    if o is not None and o.info.get('attached') == id(h):
                        attach(o, h, now)
    live = [h for h in ch.hv if h.state == 'flee']
    if not live or now >= ch.until or not any(c in botfarm.farms for c in ch.members):
        for h in live:
            h.state = 'gone'                        # got away
        ch.over = True
        if ch in chases:
            chases.remove(ch)


def attach(f, h, now):
    lag = BEHIND / max(5.0, h.speed)
    f.samples, f.t0 = h.samples, h.t0 + lag
    f.info['attached'] = id(h)
    f.info['contact_at'] = now


def _target(f, ch, live, b, now):
    """The HUV the fewest of the chase's bots go after, the nearest of those."""
    from . import botfarm
    load = {id(h): 0 for h in live}
    for cid in ch.members:
        o = botfarm.farms.get(cid)
        if o is not None and o is not f and o.info.get('target') in load:
            load[o.info['target']] += 1

    def key(h):
        p = huv_pos(h, now)
        return (load[id(h)], math.hypot(p[0] - b[0], p[1] - b[1]) if p else 1e9)
    return min(live, key=key)


def step(f, now):
    """One tick of the bot's chase (legs to_spawn / chase) -> True when the chase is over for it."""
    from . import botfarm, botassist
    i = f.info
    ch = i.get('ch')
    if ch is None:
        return True
    advance(ch, now)
    if ch.over:
        b = _here(f, now)
        f.samples, f.t0 = [(0.0, b[0], b[1], b[2], b[3], 0.0, b[3])], now
        i.update(attached=None, count=len(ch.hv), caught=ch.caught, exp=ch.exp, money=ch.money, ch=None)
        if f.cid in ch.members:
            ch.members.remove(f.cid)
        return True
    if f.leg == 'to_spawn':
        if ch.start is None:
            return False
        b = _here(f, now)
        f.leg = 'chase'
        f.samples, f.t0 = [(0.0, b[0], b[1], b[2], b[3], b[4], b[3])], now
        i['replan_at'], i['contact_at'] = 0.0, now
    live = [h for h in ch.hv if h.state == 'flee']
    if not live:
        return False
    b = _here(f, now)
    target = next((h for h in live if id(h) == i.get('target')), None)
    if target is None:
        target = _target(f, ch, live, b, now)
        i['target'], i['attached'] = id(target), None
    tp = huv_pos(target, now)
    if i.get('attached') == id(target):
        if now - i.get('hit_at', 0.0) >= HIT_EVERY:
            i['hit_at'] = now
            i['tried'] = i.get('tried', 0) + 1
            chance = (0.5 + 0.35 * botfarm.strength(f.cid) + botfarm.stat('huv_bonus', f.cid)
                      + botfarm.car_crash(f.cid, 'huv')) * botfarm.ace(f.cid)
            if rnd.random() < min(0.95, chance):
                dmg, crit = botassist.damage(f.cid, tp[4])
                target.hp = max(0.0, target.hp - dmg)
                target.boost_until = now + max(1.5, float(target.row.get('nos_time') or 2.0))  # hit: it fires its nitro
                i['hits'] = i.get('hits', 0) + 1
                i['last_hit'] = (round(dmg, 1), crit)
                botfarm.train(f, {'focus': 3})
                roll_drop(f)
                if target.hp <= 0:
                    target.state, target.at = 'caught', now
                    ch.caught += 1
                    ch.exp += int(target.row.get('exp', 0) or 0)
                    ch.money += int(target.row.get('money', 0) or 0)
                    b = _here(f, now)
                    f.samples, f.t0 = [(0.0, b[0], b[1], b[2], b[3], b[4], b[3])], now
                    i['attached'] = i['target'] = None
                    i['replan_at'], i['contact_at'] = 0.0, now
            elif rnd.randrange(KNOCK_OFF) == 0:     # knocked off: it falls back and comes again
                f.samples, f.t0 = [(0.0, b[0], b[1], b[2], b[3], b[4] * 0.6, b[3])], now
                i['attached'] = None
                i['replan_at'] = now + 1.0
        return False
    if math.hypot(tp[0] - b[0], tp[1] - b[1]) <= CONTACT or now - i.get('contact_at', now) > botassist.jump_after(f.cid):
        attach(f, target, now)                      # on it (or, with the Foco powers, put behind it)
        return False
    if now >= i.get('replan_at', 0.0) or ended(f.samples, f.t0, now):
        d = math.hypot(tp[0] - b[0], tp[1] - b[1])
        ahead = huv_pos(target, now + min(4.0, d / max(10.0, b[4] or 10.0))) or tp
        path = botfarm.route(f.n, [b[:3], ahead[:3]])
        if path and len(path) > 1:
            f.samples = botfarm.drive(path, f.cid, botfarm.BOOST, stop=False, speed=b[4], mult=CHASE_SPEED)
            f.t0 = now
        i['replan_at'] = now + REPLAN
    return False


def roll_drop(f):
    """A landed hit's drop roll, as a player's hit (botassist.bot_drop): in the background."""
    try:
        asyncio.get_running_loop().create_task(drop(f))
    except RuntimeError:
        pass


_names = {}


async def drop(f):
    """combo.drop mode 0 for the bot (the item to its inventory): info 'drops' [wall time, item id, name], and the party
    chat with the player in the game. Combo Sorte grande: another roll half the time."""
    import struct
    try:
        from . import player
        from .combo import drop as roll
        db = context.db
        name = _names.get(f.cid)
        if name is None:
            r = await db.row("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, f.cid))
            name = _names[f.cid] = str(r[0]) if r else ''
        p = await player.load(name) if name else None
        if p is None or p.char.cid != f.cid:
            return
        fr, got = await roll(p, 0)
        if not got:
            from .botstats import has, LUCKY
            if has(f.cid, 'lucky') and rnd.random() < LUCKY:
                fr, got = await roll(p, 0)
        if not got:
            return
        ok, idx, _ = struct.unpack_from('<IiI', fr.payload)
        info = context.data.item_info(idx) if idx >= 0 else None
        if info is None:
            return
        d = f.info.setdefault('drops', [])
        d.append([time.time(), info.item_id, info.name])
        del d[:-6]
        s = f.session
        if s is not None and s.state.get('player'):
            from .botchat import say
            say(s, 'party', name, f'Peguei {info.name} batendo no HUV!')
            s.log.note(f'bot chase: {name} got {info.item_id} from a HUV hit')
    except Exception as e:
        try:
            print(f'bot chase: drop for {f.cid} failed: {e!r}', flush=True)
        except Exception:
            pass


def shift(f, dt):
    """The bot helps the player's chase (botassist): its own timers wait (its chase's HUVs go on)."""
    i = f.info
    for k in ('replan_at', 'contact_at', 'hit_at'):
        if k in i:
            i[k] += dt


def resume(f, now, pos):
    """After helping the player: on from where it got to."""
    i = f.info
    f.samples, f.t0 = ([(0.0, pos[0], pos[1], pos[2], pos[3], 0.0, pos[3])], now) if pos else (f.samples, f.t0)
    i['attached'], i['replan_at'] = None, 0.0


def map_info(f, now):
    """For the Simular: ([[x, y, rot, hp, hp max, name, state]], [x, y, name] of the spawn or None, [[age s, item id,
    name]] of its drops shown)."""
    i = f.info
    ch = i.get('ch')
    out = []
    for h in (ch.hv if ch else []):
        if h.state not in ('wait', 'flee', 'caught'):
            continue
        p = huv_pos(h, now)
        if p:
            out.append([round(p[0], 1), round(p[1], 1), round(p[3], 3), int(math.ceil(h.hp)), int(h.hpmax), h.name,
                        h.state])
    spawn = [round(ch.spawn[0], 1), round(ch.spawn[1], 1), ch.spawn[3]] if ch and f.leg == 'to_spawn' else None
    wall = time.time()
    drops = [[round(wall - t, 1), iid, nm] for t, iid, nm in i.get('drops', []) if wall - t < DROP_SHOWN]
    return out, spawn, drops


def elapsed(f, now):
    ch = f.info.get('ch')
    return now - ch.start if ch and ch.start is not None else 0.0


def left(f, now):
    ch = f.info.get('ch')
    return max(0.0, ch.until - now) if ch and ch.until is not None else 0.0
