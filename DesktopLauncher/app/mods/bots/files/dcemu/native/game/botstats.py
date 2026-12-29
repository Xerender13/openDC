"""The bots' driver stats (user 2026-12-07: "os status tem que funcionar, que e o ponto principal"): Velocidade, Curva,
Foco, Ritmo, 0..300 each, the driver's and not the car's.

Points
  - a bot starts with 4 x (level - 1) points, spread at random by its personality (bots.json "personality":
    competitivo leans to Velocidade, calado to Foco, amigavel to Ritmo, comerciante to Curva)
  - each level it climbs gives LEVEL_POINTS (4) free points: a party bot's wait for the player (the launcher's bot
    window: + and Confirmar); a bot in no party spends them itself (at random, as at the start)
  - training: farm events give XP to the stats they use (add_xp; botfarm): a stat needs 50 + 20 x its value XP for
    its next point (user: "no primeiro nivel no minimo 50 xp, cada nivel subindo aumenta 20 xp")
  - reset (RESET_COST 50,000 Mito, paid by the player, the bot or both: botctl stats_reset): the points that came from
    levels go back to free; the trained ones stay
Effects (at 300; linear below)
  - Velocidade: how much of its car's top speed (85 % -> 100 %) and acceleration (75 % -> 100 %) the driver uses, never
    above the car (botworld.top_speed, so every way a bot drives; since 2026-12-08 21:00: before, +25 % over the car)
  - Curva: corner speed +40 % (turn_speed: botfarm.drive, the errands)
  - Foco: Chase HUV catch chance +25 points, rush win chance +15 points, a race placing a little better (botfarm)
  - Ritmo: the pauses between laps / events -60 %; the Drifter Booster's chance per curve 10 % -> 70 % (botfarm)
Car parts (the car the bot drives: its own "Car Assist", parts and drift items on it: assists.car_assists over
player.load): qstart (Turbo Start / Launcher) -> a delivery run and a rush start already rolling (LAUNCH of the top
speed); driftbooster -> corners faster by DRIFT_PUSH x the Ritmo chance.
Car stats (user 2026-12-08: "com mais pontos de speed, acell, dano, booster, deixa tambem o carro melhor do bot"): the
car's total Speed / Crash / Accel / Boost as the game shows them for a player (player.Player.stats: the V's own values,
parts with their random bonus and Mittron enhancement, set / dock bonuses, drift items' bonus columns, Aero Mk.2 points,
the level points), read with the parts (refresh_parts):
  - Speed: top speed up to +CAR_SPEED_UP for CAR_FULL points above the V's own (botworld.top_speed)
  - Accel: acceleration up to +CAR_ACCEL_UP for CAR_FULL points above the V's own (reaches the top speed sooner)
  - Crash (dano): a HUV hit's damage x crash_mult = total Crash / CRASH_REF (botassist: 0.8 x the hit's speed, as the
    player's own hits); own chase catch chance and rush win chance up by crash_bonus (botfarm)
  - Boost: the nitro's speed (boost_mult); the gauge as the player's: 3.5 s, filled by drifts (drift_fill) and slowly
    on its own (boost_time, botroad.PathRun)

Kept in bot_stats.json next to bot_looks.txt, by "server id:cid" (the 2011 and 2016 databases are different).
"""
import json
import os
import random
import time

from .. import context

STATS = ('speed', 'curve', 'focus', 'rhythm')
NAMES_PT = ('Velocidade', 'Curva', 'Foco', 'Ritmo')
MAX = 300
LEVEL_POINTS = 4
START_POINTS = 20             # every bot's starting points (user 2026-12-09)
RESET_COST = 50000
# stronger since 2026-12-07 19:11 (user: "Curva mais de 200 e mesmo assim esta com dificuldades para fazer curva"; was
# 0.15, 0.40, 0.25, 15, 0.60, push 0.30): Curva also brakes harder (BRAKE_UP), so it keeps its speed longer into a bend
CURVE_UP, FOCUS_HUV, FOCUS_RUSH, RHYTHM_PAUSE = 0.90, 0.35, 25.0, 0.70
BRAKE_UP = 0.60
DRIFT_CHANCE = (0.10, 0.70)     # Drifter Booster chance per curve at Ritmo 0 / 300
DRIFT_PUSH = 0.40               # a drifted curve is this much faster (on average: x the chance)
LAUNCH = 0.6                    # Launcher: a start at this share of the top speed

# Powers (user 2026-12-09: "Vamos fazer uns poderes para bot. Bonus por atingir tanto de ponto por status"): each driver
# stat unlocks one at 100, 200 and 300 points (key, stat, points, name, what it does). Foco 200 / 300 as the user named
# them ("Fastama do bem": the jump behind its HUV after 15 s without a hit; "Fastama plus": 7 s, and the critical hit);
# Largada perfeita needs Velocidade 100 and Ritmo 100, Velocidade 100 alone gives Largada boa (user 2026-12-09 11:13).
POWERS = (                      # (key, ((stat, points), ...), name, what it does); shown under its first stat
    ('goodstart', (('speed', 100),), 'Largada boa', 'Sai rolando no delivery e no rush (35% da velocidade final)'),
    ('launch', (('speed', 100), ('rhythm', 100)), 'Largada perfeita',
     'Velocidade 100 + Ritmo 100: sai rolando a 60% da velocidade final, como o Launcher'),
    ('draft', (('speed', 200),), 'Vácuo', '+10% de velocidade nas retas longas'),
    ('nitro', (('speed', 300),), 'Nitro extra', 'O booster dura 50% mais'),
    ('drift', (('curve', 100),), 'Drift', 'Faz drift em cada curva'),
    ('perfectdrift', (('curve', 200),), 'Drift perfeito', 'Faz as curvas 15% mais rápido'),
    ('line', (('curve', 300),), 'Linha ideal', 'Delivery 5% mais rápido'),
    ('nose', (('focus', 100),), 'Faro de HUV', 'Chamada de HUV na metade do tempo (3-10 s)'),
    ('ghost', (('focus', 200),), 'Fantasma do bem', 'Sem bater no HUV por 15 s: aparece logo atrás dele'),
    ('ghostplus', (('focus', 300),), 'Fantasma plus', 'Aparece atrás do HUV em 7 s e tem Golpe crítico (20% de batida x2)'),
    ('nopause', (('rhythm', 100),), 'Sem pausa', 'Volta direto para o próximo delivery, sem pausa'),
    ('combo', (('rhythm', 200),), 'Combo', '+10% de EXP e Mito em tudo que ganha'),
    ('tireless', (('rhythm', 300),), 'Incansável', '+20% de XP de treino'),
    # combos: two stats (or all four) together (user 2026-12-09 11:27: the proposal, "e faz icones para eles")
    ('cornerking', (('speed', 200), ('curve', 200)), 'Rei da curva', 'Sai das curvas acelerando forte: +20% de aceleração'),
    ('legend', (('speed', 300), ('curve', 300)), 'Lenda da pista', 'Delivery 8% mais rápido (no lugar da Linha ideal) e mais forte nas corridas'),
    ('charge', (('speed', 200), ('focus', 200)), 'Investida', 'Ataca o HUV com +20% de velocidade: bate mais forte'),
    ('predator', (('speed', 300), ('focus', 300)), 'Predador', 'Nunca perde o HUV (aparece atrás dele em 3 s) e bate forte mesmo devagar'),
    ('shortcut', (('curve', 200), ('focus', 100)), 'Corte de caminho', 'No chase dele, pega os HUVs 20% mais rápido'),
    ('trap', (('curve', 300), ('focus', 200)), 'Encurralar', '+15% de chance de pegar o HUV no chase dele e +10 de chance no Rush'),
    ('lucky', (('rhythm', 200), ('focus', 200)), 'Sorte grande', '+50% de chance de cair item nas batidas no HUV'),
    ('marathon', (('rhythm', 300), ('focus', 300)), 'Maratonista', 'Depois de cada chase já engata o próximo HUV'),
    ('double', (('rhythm', 200), ('speed', 200)), 'Volta dupla', '15% de chance de uma volta de delivery valer em dobro'),
    ('elite', (('rhythm', 200), ('curve', 200)), 'Treino de elite', '+30% de XP de treino no delivery e nas corridas'),
    ('ace', (('speed', 300), ('curve', 300), ('focus', 300), ('rhythm', 300)), 'Ás do volante',
     '+10% em tudo: curvas, dano no HUV, chances no chase e no Rush, EXP e Mito (sem passar do limite do carro)'),
)
CORNER_KING, LEGEND, CHARGE, PREDATOR_JUMP, PREDATOR_MIN_SPEED = 1.20, 0.92, 1.20, 3.0, 20.0
SHORTCUT, TRAP_HUV, TRAP_RUSH, LUCKY, MARATHON_CALL = 0.80, 0.15, 10.0, 0.5, 0.5
DOUBLE_CHANCE, ELITE, ACE = 0.15, 1.30, 1.10
POWER = {k: req for k, req, _, _ in POWERS}
GOOD_START = 0.35               # Largada boa: a start at this share of the top speed (Largada perfeita: LAUNCH)
DRAFT, NITRO, PERFECT_DRIFT, LINE = 1.10, 1.5, 1.15, 0.95
NOSE_CALL = (3.0, 10.0)
GHOST_JUMP, GHOSTPLUS_JUMP = 15.0, 7.0
CRIT_CHANCE, CRIT_MULT = 0.20, 2.0
COMBO, TIRELESS = 1.10, 1.20
PERSONALITY = {'competitivo': (1.6, 1.0, 1.0, 1.0), 'calado': (1.0, 1.0, 1.6, 1.0),
               'amigavel': (1.0, 1.0, 1.0, 1.4), 'comerciante': (1.0, 1.3, 1.0, 1.0)}
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'bot_stats.json')
PARTS_TTL = 300.0

_data = None
_parts = {}                     # cid -> (car id, at, {'launcher': bool, 'drifter': bool})
_car = {}                       # cid -> (the V's own (speed, crash, accel, boost), the car's total)
CAR_SPEED_UP, CAR_ACCEL_UP = 0.20, 0.50
CAR_FULL = 300.0                # points above the V's own for the full Speed / Accel effect
CRASH_FULL = 400.0              # total Crash for the full catch / rush bonus
CRASH_MAX = 6.0                 # a HUV hit's damage at most x this (Crash 270)
CRASH_HUV, CRASH_RUSH = 0.15, 10.0      # catch chance (share) / rush win chance (points) at CRASH_FULL
BOOST_FULL = 400.0              # total Boost for the longest booster / the shortest recharge
BOOST_LASTS, BOOST_REFILL = 3.5, 70.0   # the player's booster: lasts s full, fills on its own in s (user 2026-12-10:
                                        # 3.5 s measured; "1:10 min para recarga passiva", 07:51)
RECHARGE_KINDS = ('booter_b_r',)        # Assist_Client "Booster Recharging Time +20..50%" (a_00191-a_00194: the drift
                                        # booster items, e.g. Mittron Yellow Booster, SuperBooster, si_a02_001)


def need(value):
    """XP for a stat's next point."""
    return 50 + 20 * value


def _key(cid):
    return f'{getattr(context.db, "server_id", 0) if getattr(context, "db", None) else 0}:{int(cid)}'


IMPORT_FILE = os.path.join(os.path.dirname(FILE), 'bot_stats_import.json')   # the launcher's import of a runner
                                                # with his bots (odc_helper.py): their points, taken in at the next load


def _load():
    global _data
    if _data is None:
        try:
            with open(FILE, encoding='utf-8') as f:
                _data = json.load(f)
        except (OSError, ValueError):
            _data = {}
        try:
            with open(IMPORT_FILE, encoding='utf-8') as f:
                got = json.load(f)
        except (OSError, ValueError):
            got = None
        if got:
            _data.update(got)
            save()
            if not os.environ.get('PYTEST_CURRENT_TEST'):
                try:
                    os.remove(IMPORT_FILE)
                except OSError:
                    pass
    return _data


def save():
    if os.environ.get('PYTEST_CURRENT_TEST'):     # tests keep it in memory
        return
    try:
        tmp = FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(_load(), f, separators=(',', ':'))
        os.replace(tmp, FILE)
    except OSError:
        pass


def _personality(cid):
    try:
        from . import bots
        name = _names().get(int(cid))
        if name:
            for b in bots.load()['bots']:
                if b['name'].lower() == name.lower():
                    return b.get('personality', '')
    except Exception:
        pass
    return ''


_name_cache = {}


def _names():
    return _name_cache


def remember_name(cid, name):
    _name_cache[int(cid)] = name


def _spread(points, weights, v, lvl, rnd):
    for _ in range(points):
        free = [i for i in range(4) if v[i] < MAX]
        if not free:
            break
        i = rnd.choices(free, [weights[k] for k in free])[0]
        v[i] += 1
        lvl[i] += 1


def get(cid, level=None):
    """The bot's stats record {v, lvl, xp, free, level, start}; made at first use (points by its level). Every bot has
    START_POINTS more (user 2026-12-09: "Todos os bots ganha 20 ponto de atribuicao, pois esses serao os pontos
    iniciais, ate mesmo os bots que sao criados"; given once to the records from before, 'start'): free for the player's
    bots (party, kept, made: owned), spent at random by a bot of the world."""
    d = _load()
    k = _key(cid)
    s = d.get(k)
    if level is None:
        from . import botworld
        level = botworld.W.level.get(int(cid))
    if s is None:
        level = int(level or 1)
        rnd = random.Random(int(cid) * 7919)
        v, lvl = [0, 0, 0, 0], [0, 0, 0, 0]
        _spread(LEVEL_POINTS * (level - 1), PERSONALITY.get(_personality(cid), (1, 1, 1, 1)), v, lvl, rnd)
        s = d[k] = {'v': v, 'lvl': lvl, 'xp': [0, 0, 0, 0], 'free': 0, 'level': level}
        save()
    if not _owned_ready:                            # whose bot it is not read yet: the points wait (load_owned)
        return s
    if not s.get('start'):                          # the starting points, once
        s['start'] = START_POINTS
        if owned(cid):
            s['free'] += START_POINTS
        else:
            _spread(START_POINTS, PERSONALITY.get(_personality(cid), (1, 1, 1, 1)), s['v'], s['lvl'], random.Random())
        save()
    if level and int(level) > s['level']:
        s['free'] += LEVEL_POINTS * (int(level) - s['level'])
        s['level'] = int(level)
        if not owned(cid):                        # a bot of the world spends them itself (a player's bot keeps
            _spread(s['free'], PERSONALITY.get(_personality(cid), (1, 1, 1, 1)), s['v'], s['lvl'], random.Random())
            s['free'] = 0                         # them for him, in a party or not: user 2026-12-09 16:45)
        save()
    return s


_owned = set()          # the players' bots: made (SKID_BOTMADE_TB) or kept "Ativado" (SKID_BOTPARTY_TB), load_owned
_owned_ready = False    # read: before, get() gives no points (a kept bot leveling with the player away had its level
                        # points spent at random, user 2026-12-09 16:45: "subiu de nivel mas nao ganhou os pontos")


async def load_owned():
    """_owned from the database (at the start, and after a change of the kept / made bots)."""
    global _owned_ready
    db = context.db
    got = set()
    try:
        from . import botmake, bots
        got |= set(await botmake.all_made())
        await db.execute(bots.PARTY_SQL)
        rows = await db.rows("SELECT a.CID FROM SKID_BOTPARTY_TB p JOIN SKID_CHARACTER_TB a ON a.SERVERID=p.SERVERID"
                             " AND a.UCNAME=UPPER(p.BOTNAME) AND a.STATE='P' WHERE p.SERVERID=%s", (db.server_id,))
        got |= {int(r[0]) for r in rows}
    except Exception as e:
        print(f'botstats: owned bots: {e!r}', flush=True)
        if not _owned_ready:
            return
    _owned.clear()
    _owned.update(got)
    _owned_ready = True


def owned(cid):
    """A player's bot: in a party, kept in one or made by him (_owned; botoff.kept_cids, botmake.made_cids)."""
    if in_party(cid) or int(cid) in _owned:
        return True
    try:
        from . import botoff, botmake
        return any(int(cid) in c for c in botoff.kept_cids.values()) or int(cid) in botmake.made_cids
    except Exception:
        return False


def in_party(cid):
    from . import bots
    return any(b[0] == int(cid) for party in bots._parties.values() for b in party.bots)


def value(cid, stat):
    return get(cid)['v'][STATS.index(stat)]


def has(cid, key):
    """The bot has power key (its stats at the power's points)."""
    return all(value(cid, stat) >= pts for stat, pts in POWER[key])


def add_xp(cid, gains):
    """Training: {stat: xp}. -> [names of the stats that went up a point]. Incansável (Ritmo 300): +20 %."""
    s = get(cid)
    up = []
    more = TIRELESS if has(cid, 'tireless') else 1.0
    for stat, amount in gains.items():
        i = STATS.index(stat)
        s['xp'][i] += int(round(amount * more))
        while s['v'][i] < MAX and s['xp'][i] >= need(s['v'][i]):
            s['xp'][i] -= need(s['v'][i])
            s['v'][i] += 1
            up.append(NAMES_PT[i])
        if s['v'][i] >= MAX:
            s['xp'][i] = 0
    save()
    return up


def allocate(cid, adds):
    """The player gives free points: [4]. -> None or why ('no_points', 'max')."""
    s = get(cid)
    adds = [max(0, int(a)) for a in adds]
    if sum(adds) > s['free']:
        return 'no_points'
    if any(s['v'][i] + adds[i] > MAX for i in range(4)):
        return 'max'
    for i in range(4):
        s['v'][i] += adds[i]
        s['lvl'][i] += adds[i]
    s['free'] -= sum(adds)
    save()
    return None


def reset(cid):
    """The level points back to free (the trained ones stay). -> points given back."""
    s = get(cid)
    back = sum(s['lvl'])
    s['v'] = [s['v'][i] - s['lvl'][i] for i in range(4)]
    s['lvl'] = [0, 0, 0, 0]
    s['free'] += back
    save()
    return back


# ---- effects

PILOT_SPEED = 0.85              # share of the car's top speed a Velocidade 0 driver holds (300: all of it)
PILOT_ACCEL = 0.75              # share of the car's acceleration a Velocidade 0 driver uses (300: all of it)


def pilot_speed(cid):
    """Velocidade is how the bot drives, not the car (user 2026-12-08: "nao e para aumentar os pontos do carro, pois o
    status do bot e como ele pilota"): how much of its car's top speed it dares to hold, never above it."""
    return PILOT_SPEED + (1.0 - PILOT_SPEED) * value(cid, 'speed') / MAX


def pilot_accel(cid):
    """... and how much of its car's acceleration it uses (out of corners, at a start)."""
    return PILOT_ACCEL + (1.0 - PILOT_ACCEL) * value(cid, 'speed') / MAX


def drift_chance(cid):
    r = value(cid, 'rhythm') / MAX
    return DRIFT_CHANCE[0] + (DRIFT_CHANCE[1] - DRIFT_CHANCE[0]) * r


def car(cid):
    """(the V's own (speed, crash, accel, boost), the car's total), or None (not read yet)."""
    return _car.get(int(cid))


def _extra(cid, k):
    got = car(cid)
    return max(0.0, got[1][k] - got[0][k]) if got else 0.0


def _total(cid, k):
    got = car(cid)
    if got:
        return max(0.0, got[1][k])
    try:                                        # not read yet: the V's own values
        from . import botworld
        info = botworld.W.info.get(int(cid))
        return float(context.data.car_stats(info[1], botworld.W.grade.get(int(cid), 1))[k]) if info else 0.0
    except Exception:
        return 0.0


def car_speed_mult(cid):
    return 1.0 + CAR_SPEED_UP * min(1.0, _extra(cid, 0) / CAR_FULL)


def car_accel_mult(cid):
    return 1.0 + CAR_ACCEL_UP * min(1.0, _extra(cid, 2) / CAR_FULL)


CRASH_REF = 45.0               # the car Crash of the player's own measured hits (botassist.HIT_K)


def crash_mult(cid):
    """A HUV hit's damage factor by the car's total Crash (V + parts ...) against CRASH_REF (the player's car: x1)."""
    t = _total(cid, 1)
    return min(CRASH_MAX, t / CRASH_REF) if t > 0 else 1.0     # not known yet: as the player's


def crash_bonus(cid):
    """0..1 by the car's total Crash (CRASH_FULL = 1)."""
    return min(1.0, _total(cid, 1) / CRASH_FULL)


def boost_time(cid):
    """(the booster lasts s when full, fills on its own in s) as the player's (user 2026-12-10: 3.5 s, 70 s; drifts
    fill it: drift_fill), with the car's booster assists: overturbo "Booster Time +N sec" adds to how long it lasts,
    booter_b_r "Booster Recharging Time +N%" fills it N % faster; Nitro extra (Velocidade 300): lasts x1.5. The car's
    Boost: its nitro's speed (boost_mult)."""
    p = parts(cid)
    lasts = (BOOST_LASTS + float(p.get('overturbo', 0) or 0)) * (NITRO if has(cid, 'nitro') else 1.0)
    return lasts, BOOST_REFILL / (1.0 + float(p.get('recharge', 0) or 0) / 100.0)


def drift_fill(cid):
    """Of the gauge a radian of drift fills: a long drift 1/6 (botroad.DRIFT_FILL), more with Curva (it drifts more:
    up to +50 % at 300)."""
    from .botroad import DRIFT_FILL
    return DRIFT_FILL * (1.0 + 0.5 * min(1.0, value(cid, 'curve') / 300.0))


def drifts_to_fill(cid):
    from .botroad import DRIFT_FILL
    return max(1, round(6 * DRIFT_FILL / drift_fill(cid)))


def boost_mult(cid, boost):
    """The nitro's speed (x top speed) by the car's total Boost: boost - 0.1 at 0 up to boost + 0.1 at BOOST_FULL."""
    return boost - 0.1 + 0.2 * min(1.0, _total(cid, 3) / BOOST_FULL)


def turn_mult(cid):
    """Corner speed: Curva, and the Drifter Booster's average push (its chance by Ritmo)."""
    m = 1.0 + CURVE_UP * value(cid, 'curve') / MAX
    if parts(cid).get('drifter'):
        m *= 1.0 + DRIFT_PUSH * drift_chance(cid)
    return m


def brake_mult(cid):
    """Braking before a corner: Curva (up to +BRAKE_UP)."""
    return 1.0 + BRAKE_UP * value(cid, 'curve') / MAX


def pause_mult(cid):
    return 1.0 - RHYTHM_PAUSE * value(cid, 'rhythm') / MAX


def huv_bonus(cid):
    return FOCUS_HUV * value(cid, 'focus') / MAX


def rush_bonus(cid):
    return FOCUS_RUSH * value(cid, 'focus') / MAX


def race_skill(cid):
    """0..1: the stats that win a race (user 2026-12-26 20:16: "velocidade e curva, estiver esse dois mais, mais chance de
    ganhar", 20:18: "E ritmo tambem"): Velocidade 35 %, Curva 35 %, Ritmo 30 %."""
    s = get(cid)['v']
    return (0.35 * s[0] + 0.35 * s[1] + 0.3 * s[3]) / MAX


def race_bonus(cid):
    """0..0.15: how much better a worked-out race goes (speed and curve, a little focus)."""
    s = get(cid)['v']
    return 0.15 * (0.4 * s[0] + 0.4 * s[1] + 0.2 * s[2]) / MAX


def parts(cid):
    """{'launcher': bool, 'drifter': bool} of the car the bot drives (cached; refresh_parts reads the database)."""
    got = _parts.get(int(cid))
    return got[2] if got else {}


async def refresh_parts(cid, name=None, force=False):
    """Reads the bot's car assists (qstart: Turbo Start = the launcher; driftbooster) -> the parts dict."""
    from . import botworld
    cid = int(cid)
    car_id = botworld.W.car_id.get(cid)
    got = _parts.get(cid)
    if got and not force and got[0] == car_id and time.monotonic() - got[1] < PARTS_TTL:
        return got[2]
    out = {'launcher': False, 'drifter': False}
    try:
        from . import player
        from .assists import car_assists
        if name is None:
            r = await context.db.row("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s",
                                     (context.db.server_id, cid))
            name = str(r[0]) if r else None
        if name:
            remember_name(cid, name)
            p = await player.load(name)
            got = list(car_assists(p))
            kinds = {k for k, _ in got}
            out = {'launcher': 'qstart' in kinds, 'drifter': 'driftbooster' in kinds,
                   # the booster's own assists on the car (user 2026-12-10: a part / option that recharges it faster)
                   'recharge': sum(float(v) for k, v in got if k in RECHARGE_KINDS),
                   'overturbo': sum(float(v) for k, v in got if k == 'overturbo')}
            try:                                # the car's stats as the game shows them (Player.stats, no buffs)
                st = p.stats()
                _car[cid] = (tuple(st.based), tuple(sum(g[i] for g in (st.based, st.equip, st.char)) for i in range(4)))
            except Exception:
                pass
    except Exception:
        pass
    _parts[cid] = (car_id, time.monotonic(), out)
    return out


def describe(cid):
    """botctl stats: lines 'stat\\tvalue\\tlvl\\txp\\tneed' x4, then 'free\\tN', 'level\\tN', 'parts\\tlauncher drifter',
    'drift', 'cost', 'power\\tkey\\tstat\\tpoints\\tunlocked\\tname\\twhat\\tneeds\\tstats' (one per power), and once read 'car\\tspeed accel crash boost (total) speed accel crash boost (the V's own)'."""
    s = get(cid)
    out = [f'{STATS[i]}\t{s["v"][i]}\t{s["lvl"][i]}\t{s["xp"][i]}\t{need(s["v"][i])}' for i in range(4)]
    p = parts(cid)
    out.append(f'free\t{s["free"]}')
    out.append(f'level\t{s["level"]}')
    out.append(f'parts\t{int(bool(p.get("launcher")))}\t{int(bool(p.get("drifter")))}')
    out.append(f'drift\t{round(drift_chance(cid) * 100)}')
    out.append(f'cost\t{RESET_COST}')
    for k, req, name, what in POWERS:          # the powers: unlocked (1) or not; shown under the first stat
        needs = ' + '.join(f'{NAMES_PT[STATS.index(st)]} {pts}' for st, pts in req)
        stats = ','.join(st for st, _ in req)
        out.append(f'power\t{k}\t{req[0][0]}\t{req[0][1]}\t{int(has(cid, k))}\t{name}\t{what}\t{needs}\t{stats}')
    c = car(cid)
    if c:                                       # the car's stats: total speed / accel / crash / boost, then the V's own
        (bs, bc, ba, bb), (ts, tc, ta, tb) = c
        out.append(f'car\t{ts}\t{ta}\t{tc}\t{tb}\t{bs}\t{ba}\t{bc}\t{bb}')
    try:                                        # the booster: lasts / recharges in s (user 2026-12-09 17:40)
        lasts, refill = boost_time(cid)
        out.append(f'boost\t{lasts:.1f}\t{refill:.1f}\t{drifts_to_fill(cid)}')
    except Exception:
        pass
    return '\n'.join(out)
