"""Party bots on a Chase HUV farm join the player's own HUV chase (user 2026-12-08: "coloquei os dois para fazer huv
... os cara estao procurando huv sendo que ja ativei o huv e nao vai atras (a mecanica do chase huv, bater, ir atras,
seguir os huv, pode utilizar do rice aprimorado)").

As Enhanced Rice's CityBots.ChaseReplay / TryHuvHit / SendHuvHit (C#, by the user's own project):
- the HUVs are cars the player's client drives: their 0x21d moves come with the HUV's number @+4 (area.move keeps them
  in car.objects / car.object_at); a HUV is alive while its moves keep coming (KEEP s);
- each bot takes the HUV the fewest bots chase; it drives after it on its own (position, heading and speed of its own,
  steering at most TURN_RATE, up to the car's top speed x CHASE_SPEED), aiming LEAD s ahead of the HUV; farther than
  NEAR m at its full chase speed, closer on its own spot beside / behind the HUV (SPOTS), a little faster than it;
- within CONTACT m it hits: 0xbb ChaseHit to the player (u16 the bot's serial, u16 the HUV's owner = the player, u16 the
  HUV's number, f32 damage, zeros to 0x16, the bot's name, 44 bytes; the client takes the damage off the HUV), at most
  one hit every HIT_EVERY s, damage as the game's own hits: HIT_K x the bot's speed at the hit (m/s) x its car's
  total Crash / 45 (botstats.crash_mult) x (1 + its Foco's huv_bonus);
- no contact for jump_after() s: it is put behind its HUV - only with the powers Fantasma do bem (Foco 200: 15 s) and
  Fantasma plus (Foco 300: 7 s, and 20 % of its hits critical x2) (user 2026-12-09); without them it drives after it.
- each hit also rolls a drop for the bot as a player's 0xbb does (bot_drop: combo.drop mode 0, into its inventory), and
  a HUV the player catches gives its exp and Mito to every bot that hit it (on_catch, from chase.chase_end) (user
  2026-12-09).
Party bots that only follow the player go for a HUV within ENGAGE m too (botcity).
The bot's farm waits meanwhile (botfarm: info['assist_at']); after the chase it looks for HUVs again from there.
"""
import math
import random
import struct
import time

from .. import context

KEEP = 3.0              # s without a HUV move: that HUV is gone
LEAD = 0.6              # s: aim this far ahead of the HUV
CHASE_SPEED = 1.25      # x the car's top speed while chasing (as Rice's PartyChaseSpeed)
TURN_RATE = 3.2         # rad/s at a standstill; less when fast
NEAR = 40.0             # m: closer, it matches its HUV's speed on its spot (farther: full chase speed)
SPOTS = ((3.0, 0.0), (2.0, 2.2), (2.0, -2.2), (3.5, 1.0))     # (m behind, m to the left) of the HUV, one per bot
EASE_BRAKE = 5.0        # m/s2: it slows down this gently near its HUV
CONTACT = 4.5           # m, centre to centre
HIT_EVERY = 1.2         # s
JUMP = 10.0             # s without contact: put behind the HUV (before the powers; now jump_after)
BEHIND = 12.0           # m behind it then

rnd = random.Random()


class Pursuer:
    def __init__(self, x, y, z, rot):
        self.x, self.y, self.z, self.dir, self.speed = x, y, z, rot, 0.0
        self.huv = None
        self.contact = time.monotonic()
        self.hit_at = 0.0
        self.since = time.monotonic()


def live_huvs(car, now=None):
    """{HUV number: (x, y, z, rot, vx, vy)} of the HUVs the player's client drives now."""
    from .botcity import POS
    now = time.monotonic() if now is None else now
    out = {}
    for sort, p in list(getattr(car, 'objects', {}).items()):
        at = getattr(car, 'object_at', {}).get(sort, 0.0)
        if now - at > KEEP or len(p) < 0x30:
            continue
        x, y, z, rot = struct.unpack_from('<4f', p, POS)
        vx, vy = struct.unpack_from('<2f', p, 0x28)
        out[sort] = (x, y, z, rot, vx, vy)
    return out


def chasing(gs):
    """The player's chase (chase.Chase) while it runs."""
    st = getattr(gs, 'state', None)
    return st.get('chase') if isinstance(st, dict) else None


def wants(cid):
    """A party bot on a Chase HUV farm (searching, on its own chase or resting): it helps."""
    from . import botfarm
    f = botfarm.farms.get(cid)
    return f is not None and f.kind == 'huv' and not f.stop_after


ENGAGE = 60.0           # m: a bot following the player leaves it for a HUV this close (as Rice's followers)


def engages(v, cid, huvs, pos):
    """A party bot only following the player: it goes for a HUV within ENGAGE m, then stays on the chase till it ends
    (user 2026-12-08: "eles ataca quando os bot estiver me seguindo ... quando chegar perto do huv, os bots para de me
    seguir e vai atacar o huv")."""
    if cid in v.pursuit:
        return True
    if pos is None:
        return False
    return any(math.hypot(h[0] - pos[0], h[1] - pos[1]) <= ENGAGE for h in huvs.values())


def jump_after(cid):
    """s without a hit before the bot is put behind its HUV: only with the Foco powers (user 2026-12-09): Fantasma do
    bem (Foco 200) 15 s, Fantasma plus (Foco 300) 7 s; without them it never jumps (it drives after it)."""
    try:
        from .botstats import has, GHOST_JUMP, GHOSTPLUS_JUMP, PREDATOR_JUMP
        if has(cid, 'predator'):                    # combo Predador (Velocidade 300 + Foco 300)
            return PREDATOR_JUMP
        if has(cid, 'ghostplus'):
            return GHOSTPLUS_JUMP
        if has(cid, 'ghost'):
            return GHOST_JUMP
    except Exception:
        pass
    return float('inf')


def step(v, gs, cid, start, huvs, now, dt):
    """One tick of a bot chasing the player's HUVs -> (x, y, z, rot, vx, vy, yaw rate, HUV number)."""
    from . import botfarm, botworld
    st = v.pursuit.get(cid)
    if st is None:
        st = v.pursuit[cid] = Pursuer(*start)
    if st.huv not in huvs:                          # the HUV the fewest bots chase
        load = {k: sum(1 for c, o in v.pursuit.items() if c != cid and o.huv == k) for k in huvs}
        st.huv = min(huvs, key=lambda k: (load[k], rnd.random()))
        st.contact = now
    hx, hy, hz, hrot, hvx, hvy = huvs[st.huv]
    if now - st.contact > jump_after(cid):          # lost it: behind the HUV (power Fantasma do bem / plus)
        hs = math.hypot(hvx, hvy)
        bx, by = (hvx / hs, hvy / hs) if hs > 1 else (math.cos(hrot), math.sin(hrot))
        st.x, st.y, st.z, st.dir, st.speed = hx - bx * BEHIND, hy - by * BEHIND, hz, math.atan2(by, bx), max(st.speed, hs)
        st.contact = now
    # Glued to its HUV (user 2026-12-09 17:55: "quando eles comeca chegar perto, pula para atras e abaixa velocidade e
    # volta, fica nesse loop"): the old cycle (CHARGE s 3 m behind it, ATTACK s at it) braked it back at 12 m/s2 every
    # 8.5 s; and far away it went at the HUV's speed + 10 m/s (a waiting HUV: 10-12 m/s from 2 km, log 17:52). Now: far,
    # its whole chase speed; near, on a spot beside / behind the HUV (each bot its own: SPOTS), a little faster than it,
    # braking gently (EASE_BRAKE).
    k = list(v.pursuit).index(cid)
    hs = math.hypot(hvx, hvy)
    fx, fy = (hvx / hs, hvy / hs) if hs > 1 else (math.cos(hrot), math.sin(hrot))
    back, side = SPOTS[k % len(SPOTS)]
    tx = hx + hvx * dt - fx * back - fy * side      # its spot by the HUV (where the HUV is at the step's end)
    ty = hy + hvy * dt - fy * back + fx * side
    dist = math.hypot(tx - st.x, ty - st.y)
    lead = LEAD if dist > NEAR else 0.0             # far: steering for where the HUV will be
    dx, dy = tx + hvx * lead - st.x, ty + hvy * lead - st.y
    vmax = botworld.top_speed(cid)[0] * CHASE_SPEED
    try:                                        # combo Investida: +20 % when close
        from .botstats import has, CHARGE as CHARGE_UP
        if dist < NEAR and has(cid, 'charge'):
            vmax *= CHARGE_UP
    except Exception:
        pass
    want = min(vmax, hs + math.sqrt(2.0 * EASE_BRAKE * max(0.0, dist - 1.0)))   # it can still slow down to it
    ahead = (st.x - tx) * fx + (st.y - ty) * fy
    if dist < NEAR and ahead > 0:                   # past its spot: it lets the HUV come back to it, no U-turn
        dx, dy = fx, fy
        want = max(0.0, hs - min(6.0, ahead))
    acc = botworld.top_speed(cid)[1] * CHASE_SPEED * 2.0
    st.speed += max(-EASE_BRAKE * dt, min(acc * dt, want - st.speed))
    if dist > 0.3:
        diff = math.remainder(math.atan2(dy, dx) - st.dir, 2 * math.pi)
        rate = TURN_RATE / (1.0 + st.speed / 18.0)
        turn = max(-rate * dt, min(rate * dt, diff))
        st.dir = math.remainder(st.dir + turn, 2 * math.pi)
        yaw = turn / dt if dt > 0 else 0.0
    else:
        yaw = 0.0
    st.x += math.cos(st.dir) * st.speed * dt
    st.y += math.sin(st.dir) * st.speed * dt
    st.z += (hz - st.z) * min(1.0, dt * 2)
    if math.hypot(hx - st.x, hy - st.y) <= CONTACT:
        st.contact = now
        if now - st.hit_at >= HIT_EVERY:
            st.hit_at = now
            hit(gs, cid, st.huv, st.speed)
            f = botfarm.farms.get(cid)
            if f is not None:
                f.info['hits'] = f.info.get('hits', 0) + 1
                botfarm.train(f, {'focus': 3})
    return (st.x, st.y, st.z, st.dir, math.cos(st.dir) * st.speed, math.sin(st.dir) * st.speed, yaw, st.huv)


HIT_K = 0.8             # damage per m/s of the hit (the player's own 0xbb, 2026-12-09 logs: 0.8 x 15..47 with Crash 43-46)
HIT_MIN_SPEED = 8.0     # m/s: a hit counts at least this fast


def damage(cid, speed=0.0):
    """(damage, critical) of one hit of the bot at speed m/s: HIT_K x the speed x its car's Crash x its Foco, its powers
    (Predador's least speed, As do volante, Fantasma plus's critical). For the player's chase (hit) and its own
    (bothuv)."""
    try:
        from .botstats import huv_bonus, crash_mult
        bonus, crash = huv_bonus(cid), crash_mult(cid)
    except Exception:
        bonus, crash = 0.0, 1.0
    floor_speed = HIT_MIN_SPEED
    try:                                        # combo Predador: a hit as at 20 m/s at least; As do volante +10 %
        from .botstats import has, PREDATOR_MIN_SPEED, ACE
        if has(cid, 'predator'):
            floor_speed = PREDATOR_MIN_SPEED
        crash *= ACE if has(cid, 'ace') else 1.0
    except Exception:
        pass
    dmg = HIT_K * max(floor_speed, speed) * crash * (1.0 + bonus)
    crit = False
    try:                                        # power Fantasma plus (Foco 300): Golpe critico, 20 % of hits x2
        from .botstats import has, CRIT_CHANCE, CRIT_MULT
        if has(cid, 'ghostplus') and rnd.random() < CRIT_CHANCE:
            dmg, crit = dmg * CRIT_MULT, True
    except Exception:
        pass
    return dmg, crit


def hit(gs, cid, sort, speed=0.0):
    """0xbb ChaseHit from the bot to the player's client (the HUV takes the damage)."""
    from . import bots
    from .login import send
    from ...wire import Frame
    from .records import wstr
    chase = gs.state.get('chase')
    me = gs.state.get('serial', 0)
    row = None
    if chase is not None:
        got = chase.huvs.get((me, sort))
        row = got[0] if got else next((r for r, _ in chase.huvs.values()), None)
    # As the game's own hits (user 2026-12-09: "dano do bot no chase huv esta baixo ... mesmo quantidade de dano no
    # carro e as pecas?"): the player's 0xbb damage is 0.8 x the hit's speed in m/s (logs 2026-12-09, 11 hits: 12.0 to
    # 37.6, all 0.8 x 15..47, car Crash 43-46; client 0x831a60: (1 + bonus) x base + flat (+ a random part)). The bot's:
    # HIT_K x its speed at the hit x its car's total Crash against the player's measured 45 (botstats.crash_mult), x
    # its Foco (botstats.huv_bonus, up to +35 %); its Velocidade drives it faster (botstats.pilot_speed).
    dmg, crit = damage(cid, speed)
    b = next((x for x in getattr(bots.party_of(gs), 'bots', []) if x[0] == cid), None)
    body = struct.pack('<HHHf', bots.serial_of(cid), me, sort, dmg).ljust(0x16, b'\0') + wstr(b[1] if b else '', 44 - 0x16)
    send(gs, Frame(0xbb, body[:44]))
    try:
        gs.log.note(f'bot assist: {b[1] if b else cid} hit HUV {sort} ({dmg:.1f}{", critical" if crit else ""})')
    except Exception:
        pass
    if chase is not None and b is not None:     # kept for the catch's reward (on_catch), and the hit's drop roll
        hits = chase.__dict__.setdefault('bot_hits', {})
        got = hits.setdefault(cid, {'gs': gs, 'name': b[1], 'huvs': {}})
        got['huvs'][(me, sort)] = got['huvs'].get((me, sort), 0) + 1
        try:
            import asyncio
            asyncio.get_running_loop().create_task(bot_drop(gs, cid, b[1]))
        except RuntimeError:
            pass


async def bot_drop(gs, cid, name):
    """A bot's hit rolls a drop as a player's does (chase.chase_hit: combo.drop mode 0, the same table, his level's
    groups and licenses; user 2026-12-09: "se o bot ganhar item quando bate, o sorteio funciona igual para corredor");
    the item goes to the bot's inventory, a line in the party chat."""
    try:
        from . import player
        from .combo import drop
        p = await player.load(name)
        if p is None or p.char.cid != cid:
            return
        f, got = await drop(p, 0)
        if not got:
            from .botstats import has, LUCKY
            if has(cid, 'lucky') and rnd.random() < LUCKY:  # combo Sorte grande: another roll, half the time
                f, got = await drop(p, 0)
        if not got:
            return
        ok, idx, _ = struct.unpack_from('<IiI', f.payload)
        info = context.data.item_info(idx) if idx >= 0 else None
        from .botchat import say
        say(gs, 'party', name, f'Peguei {info.name if info else "um item"} batendo no HUV!')
        gs.log.note(f'bot assist: {name} got {info.item_id if info else idx} from a HUV hit')
    except Exception as e:
        try:
            gs.log.note(f'bot assist: drop for {name} failed: {e!r}')
        except Exception:
            pass


async def on_catch(chase, key, r):
    """A HUV of the chase caught (chase.catch): every party bot that hit it gets its exp and Mito, as the player
    who caught it (the HUV's own, chase.catch's base; user 2026-12-09: "ele bateu e ganhamos, mas ele nao ganhou
    nada (xp e mito)")."""
    from .botfarm import reward_bot
    from .botchat import say
    for cid, got in list(getattr(chase, 'bot_hits', {}).items()):
        if key not in got['huvs']:
            continue
        exp, money = int(r.get('exp') or 0), int(r.get('money') or 0)
        try:
            p = got['gs'].state.get('player')
            city = getattr(getattr(p, 'char', None), 'city', None)
            await reward_bot(cid, exp, money, 'chase', city)
            say(got['gs'], 'party', got['name'], f'Pegamos o HUV! +{money} Mito, +{exp} exp')
            from .botlic import city_names, count     # a HUV caught with the player: a party chase cleared (licenses)
            await count(cid, city_names('ChasingClear', city, 1) + city_names('PartyChasingClear', city, 1), got['gs'])
            got['gs'].log.note(f'bot assist: {got["name"]} shares HUV {key}: +{exp} exp +{money} Mito')
        except Exception as e:
            got['gs'].log.note(f'bot assist: reward for {got["name"]} failed: {e!r}')
