"""Bots: a party bot farming on its own (user 2026-12-06, the overlay's Seguir > Farmar). First kind: time attack, the
deliveries ("Delivery Service": the part-time jobs, jobs.py), repeated without end with the bot's own car.

A job (ArbeitClient.tdf row: 3 the giver post, a "Station n"; 8.. the delivery posts, the first jobs.PLACES; per medal
exp / Mito / time limit) in a city (its posts' icons: Icon_<city>_Client.tdf, data.icons; map index + 1 = the city).
The farm's legs, each a list of samples (time, x, y, z, rotation, speed) driven ahead of time over the city's road graph
(botroad: the lanes one way, lane changes; PathRun at the car's top speed and acceleration, BOOST x on long straights as
a player's booster):
  travel   the bot goes to the job's station (not seen: TRAVEL s)
  run      the station -> the delivery posts in the row's order: timed; the medal by that time (gold / silver / bronze
           limits, else none) and the medal's exp / Mito (jobs.MEDALS), the bot gets them all, the player half
  back     the last post -> the station (not timed)
  pause    PAUSE s at the station, then the next run
The bot is drawn by botcity only while the player is in that city (`position`); the farm goes on wherever he is (this
module's loop). Stopping (botctl farm stop) or the party ending ends it; the bot then comes back to the player as after a
car change (botcity: 'return' with the place it was at).
Rewards: the bot in the database (progress.add_exp / items.add_money on a stand-in character), the player's half with
0x8a MoneyMessage + the stat frames while he is in the game. Each lap: a line in the party chat.
"""
import asyncio
import math
import random
import time
from types import SimpleNamespace

from .. import context
from . import bots

rnd = random.Random()
TICK = 1.0
DRIFT_CURVA = 100                # a bot with Curva this high drifts every corner (the body sideways, drawn)
DRIFT_SLIP = 0.55                # rad: the most the body turns past its way (about 32 degrees)
DRIFT_GAIN = 0.6                 # slip = the way's turn over DRIFT_WINDOW s (both sides) x this
DRIFT_WINDOW = 0.8               # s
DRIFT_MIN_SPEED = 30 / 3.6       # m/s: slower than this it just turns
SAMPLE = 0.1                    # s between samples of a leg
TRAVEL = (15.0, 25.0)           # s: the way to the job's station (not drawn)
PAUSE = (3.0, 6.0)              # s at the station between two runs
START_PUSH = 0.0                # PathRun.start_push: none. Was 0.8 (x1.8 from a standstill, user 2026-12-13 "muito lento
                                # no comeco dos pontos"); taken off the same day: "nao queria que o bot arrancar mais
                                # rapido pois ai a habilidade de arrancadas nao vai ser tao util" (launch = botstats)
BOOST = 1.3                     # PathRun.boost with the nitro on: the event itself (a delivery's run, the chase after
                                # its HUVs), not the ways to it or back (user 2026-12-10 07:59: "quando eles ir para algum
                                # lugar para comecar algo, eles nao solta nitro. Apenas quando comecar o tal evento, por
                                # exemplo delivery, que dar uma forca na largada"); full gauge only, twice a curve's speed
DRIFT_TURN = 70 / 3.6           # m/s through a sharp corner on the deliveries (drifting; 45 km/h when driving)
CITY_OF_MAP = {0: 1, 1: 2, 2: 3, 3: 4}      # data.icons' map index -> the city (city_traffic.CITIES)
CITY_NAMES = {1: 'Moon Palace', 2: 'Koinonia', 3: 'Cras', 4: 'Oros'}
MEDAL_NAMES = ('ouro', 'prata', 'bronze', 'sem medalha')
farms = {}                      # bot cid -> Farm
_task = None


class Farm:
    def __init__(self, cid, owner, session, job, n):
        self.cid, self.owner, self.session, self.job, self.n = cid, owner, session, job, n
        self.world = owner is None   # a city bot of the world (no party): botworld draws it, no player's half
        self.laps_left = None        # a world bot: runs before it drives on as before
        self.kind = 'ta'
        self.leg, self.t0, self.samples, self.until = 'travel', time.monotonic(), [], 0.0
        self.lap, self.medal, self.ms = 0, None, 0
        self.info = {}               # the other kinds' state (race / rush / huv)
        self.stop_after = False      # stop asked once: it ends what it is doing, then comes back (stop_soft)
        self.once = False            # a delivery with the player (with_player): one run, then back
        self.last = None             # (x, y, z, rot) last drawn / reached
        self.pos = None              # (x, y, z, rot) where it was drawn when it set off (the way starts there)
        self.off = False             # the player's bot farming with him out of the game (botoff): it earns it all


def job_row(idx):
    jobs = getattr(context.data, 'jobs', [])
    return jobs[idx] if 0 <= idx < len(jobs) else None


def post_xy(name):
    t = context.data
    i = t.icon_index.get(name, -1)
    return t.icons[i] if 0 <= i < len(t.icons) else None


def job_places(row):
    """(city, [(x, y, z) of the station, then the delivery posts]) of a job row, or None."""
    from .jobs import posts, PLACES
    giver = post_xy(row[3])
    if not giver:
        return None
    pts = [giver] + [post_xy(p) for p in posts(row)[:PLACES]]
    if any(p is None or p[0] != giver[0] for p in pts):
        return None
    n = CITY_OF_MAP.get(giver[0])
    return (n, [p[1:4] for p in pts]) if n else None


def jobs_list():
    """[(job TableIdx, city, station name, job title, gold s)] of the deliveries the bots can do."""
    from .jobs import _f
    out = []
    t = context.data
    for idx, row in enumerate(getattr(t, 'jobs', [])):
        got = job_places(row)
        if not got:
            continue
        i = t.icon_index.get(row[3], -1)
        station = (t.icon_names[i] if hasattr(t, 'icon_names') and 0 <= i < len(t.icon_names) else row[3])
        out.append((idx, got[0], station, row[4].strip(), _f(row, 30)))
    return out


def drive(path, cid, boost, stop=True, speed=0.0, launch=False, mult=1.0):
    """Samples of driving a path at the bot's car speed -> [(t, x, y, z, rot, speed)]. The driver's stats (botstats):
    Curva (and the Drifter Booster by Ritmo) the corners; launch: the Launcher, a start already rolling; mult: x its top
    speed and acceleration (after a HUV: bothuv.CHASE_SPEED, as botassist's)."""
    from . import botroad, botworld, botstats
    vmax, acc = botworld.top_speed(cid)
    vmax, acc = vmax * mult, acc * mult
    turn = (DRIFT_TURN if boost > 1 else botroad.TURN_SPEED) * botstats.turn_mult(cid)
    if botstats.has(cid, 'perfectdrift'):           # power Drift perfeito (Curva 200)
        turn *= botstats.PERFECT_DRIFT
    if botstats.has(cid, 'ace'):                    # combo As do volante: +10 % in the corners
        turn *= botstats.ACE
    if botstats.has(cid, 'cornerking'):             # combo Rei da curva (Velocidade 200 + Curva 200)
        acc *= botstats.CORNER_KING
    if launch and (botstats.parts(cid).get('launcher') or botstats.has(cid, 'launch')):   # or Largada perfeita
        speed = max(speed, botstats.LAUNCH * vmax)
    elif launch and botstats.has(cid, 'goodstart'):                       # Largada boa (Velocidade 100)
        speed = max(speed, botstats.GOOD_START * vmax)
    bt = botstats.boost_time(cid)                   # the gauge goes on (filling) on every way, used only with boost > 1
    if boost > 1:                                   # the car's Boost: the nitro's speed
        boost = botstats.boost_mult(cid, boost)
    if botstats.has(cid, 'draft'):                  # power Vacuo (Velocidade 200): faster on the long straights
        boost *= botstats.DRAFT
    run = botroad.PathRun(path, vmax, acc, speed, stop_at_end=stop, boost=boost, turn=turn,
                          brake=botroad.BRAKE * botstats.brake_mult(cid), boost_time=bt, gauge=nitro(cid)[:2],
                          drift_fill=botstats.drift_fill(cid), start_push=START_PUSH)
    out, t = [], 0.0
    last = bt[0] if bt else 0.0
    while t < 1800:
        x, y, z, rot, sp, done = run.step(SAMPLE)
        t += SAMPLE
        # 8th: on the booster then (botcity: its nitro); 9th / 10th: its gauge (fraction) and charging (the
        # Simular's nitro bar, user 2026-12-10 07:00), carried on to its next way (nitro())
        out.append((t, x, y, z, rot, sp, rot, run.boosting, run.gauge / last if last else 1.0, run.charging))
        if done:
            break
    if botstats.value(cid, 'curve') >= DRIFT_CURVA:
        out = drift(out)
    return out


def drift(out):
    """Curva 100+ (user 2026-12-08: "fazer os bots fazer drift cada curva"): the body slides into every corner - the
    way's turn over DRIFT_WINDOW s around each sample (a road bends over several waypoints) x DRIFT_GAIN, at most
    DRIFT_SLIP, only above DRIFT_MIN_SPEED; in fast, out slowly (the catch). The 7th field stays the way (velocity)."""
    n, w = len(out), max(1, int(DRIFT_WINDOW / SAMPLE))
    slip, res = 0.0, []
    for i, (t, x, y, z, rot, sp, way, *more) in enumerate(out):
        a, b = out[max(0, i - w)][6], out[min(n - 1, i + w)][6]
        bend = math.remainder(b - a, 2 * math.pi)
        want = max(-DRIFT_SLIP, min(DRIFT_SLIP, bend * DRIFT_GAIN)) if sp > DRIFT_MIN_SPEED else 0.0
        slip += (want - slip) * (0.3 if abs(want) > abs(slip) else 0.1)
        res.append((t, x, y, z, way + slip, sp, way, *more))
    return res


PASS = 15.0     # m: a delivery post between others is passed within this, on the bot's way (not driven onto)


def route(n, pts, exact_end=True):
    """Waypoints through the points in their order over city n's roads, or None. The points between the first and the
    last are passed by (within PASS m, any lane there; the last one too with exact_end False: a delivery's goal, passed
    at speed, user 2026-12-10) and the way goes on from there in the heading it came with:
    each leg used to end on the post itself and the next one start from the lane point nearest to it, often the other
    direction's lane or one behind, so the bot stopped at every post, changed lanes and turned round (user 2026-12-08:
    "nos delivery os bots apenas nao passa reto no checkpoint, eles para muito, passa para outra faixa, faz um 360 e
    comeca para ir outro checkpoint")."""
    from . import botroad, botworld
    city = botworld.city_of(n)
    if city is None:
        return None
    g = botroad.graph(city)
    path, rot = [], None
    legs = list(zip(pts, pts[1:]))
    for k, (a, b) in enumerate(legs):
        last = k == len(legs) - 1 and exact_end
        p = None
        if path:                                    # on from where the way got to, in its heading
            s = path[-1]
            p = g.find(s[0], s[1], s[2], b[0], b[1], rot=rot, reach=PASS, exact=last)
        else:                                       # from the station: its nearest lane point, or the first one
            p = g.find(a[0], a[1], a[2], b[0], b[1], reach=PASS, exact=last)    # ahead towards the post, if better
            q = g.find(a[0], a[1], a[2], b[0], b[1], rot=math.atan2(b[1] - a[1], b[0] - a[0]), reach=PASS, exact=last)
            if q and (not p or (turnarounds(q), way_length(q)) < (turnarounds(p), way_length(p))):
                p = q
        if not p:                                   # as before: from the post itself
            p = g.find(a[0], a[1], a[2], b[0], b[1])
            if not p:
                return None
        path += p if not path else p[1:]
        rot = way_heading(path, rot)
    return no_backsteps(path)


BACKSTEP = 16.0     # m: a waypoint between a step this short and a turn back is dropped


def no_backsteps(path):
    """Waypoints where the way turns back (more than ~130 degrees) next to a step shorter than BACKSTEP m out: where two
    lanes' points meet (1-5 m apart) the way went back and forth, and PathRun braked for each as a sharp corner."""
    path = list(path)
    changed = True
    while changed and len(path) > 2:
        changed = False
        for i in range(1, len(path) - 1):
            a, b, c = path[i - 1], path[i], path[i + 1]
            l1, l2 = math.hypot(b[0] - a[0], b[1] - a[1]), math.hypot(c[0] - b[0], c[1] - b[1])
            if l1 < 0.01 or l2 < 0.01:
                del path[i]
                changed = True
                break
            turn = abs(math.remainder(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]),
                                      2 * math.pi))
            if turn > 2.3 and min(l1, l2) < BACKSTEP:
                del path[i]
                changed = True
                break
    return path


def way_length(path):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))


def turnarounds(path):
    """How often the way turns back (more than ~130 degrees between two steps of 1 m or more)."""
    n = 0
    for a, b, c in zip(path, path[1:], path[2:]):
        if math.hypot(b[0] - a[0], b[1] - a[1]) > 1 and math.hypot(c[0] - b[0], c[1] - b[1]) > 1 and abs(math.remainder(
                math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]), 2 * math.pi)) > 2.3:
            n += 1
    return n


def way_heading(path, rot=None):
    """The heading of the way's last bit (its last two points at least 1 m apart), else rot."""
    for i in range(len(path) - 1, 0, -1):
        dx, dy = path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]
        if dx * dx + dy * dy >= 1.0:
            return math.atan2(dy, dx)
    return rot


def parts_soon(cid):
    """Read the parts of the bot's car (botstats.refresh_parts: Launcher / Drifter) in the background."""
    try:
        import asyncio
        from .botstats import refresh_parts
        asyncio.get_running_loop().create_task(refresh_parts(cid))
    except Exception:
        pass


def start(session, party, cid, job_idx, once=False):
    """botctl farm ta: the bot leaves the party's following and does job job_idx again and again. -> None or why."""
    parts_soon(cid)
    row = job_row(job_idx)
    got = job_places(row) if row else None
    if not got:
        return 'no_job'
    n, pts = got
    if route(n, pts) is None:
        return 'no_way'
    p = session.state['player']
    f = farms[cid] = Farm(cid, p.char.cid, session, job_idx, n)
    f.once = once
    f.until = time.monotonic() + TRAVEL[0] + rnd.random() * (TRAVEL[1] - TRAVEL[0])
    pn, pos = here(session, cid)
    if pn == n and pos:                             # in the job's city: it drives to the job's station, seen
        path = route(n, [pos[:3], pts[0]])
        if path:
            f.samples = drive(path, cid, 1.0)      # going to the job: no nitro (user 2026-12-10 07:59)
            f.until = f.t0 + f.samples[-1][0]
    party.modes[cid] = ('farm', None)
    ensure_loop()
    return None


def stop(party, cid, area_of_city=None):
    """Ends a bot's farm: back to the player ('return' with where it is, if it is seen in a city)."""
    f = farms.pop(cid, None)
    if f and f.kind == 'race':
        try:
            leave_room(f)
        except Exception:
            pass
    from . import botlobby, botworld
    if f and not f.off and f.info.get('in_dome') and botworld.W.where.get(cid) == 'dome' and not botlobby.is_held(cid):
        # a race of the lobby's world begun with the game closed (botoff: a world Dome driver, not held), stopped with
        # the player back in the game: held now, so it leaves as below (user 2026-12-27 23:21: Yasmi_gamer "nao para
        # de andar", a world bot driving on in the lobby as "No lobby")
        botlobby.hold(cid, f.owner)
    if f and (f.info.get('lobby_online') or botlobby.is_held(cid) and f.info.get('in_dome')):
        # it drove in the lobby's world: out of the Battle Zone into the lobby first, then back to the player
        if not botlobby.leave(cid):
            botlobby.free(cid, True)
    if party is not None:
        party.status.pop(cid, None)
        if f and f.last and f.samples:
            party.modes[cid] = ('return', None, f.n, f.last)
        else:
            party.modes.pop(cid, None)
    return f


def in_event(f):
    """In the middle of something that a first stop lets it end: a delivery run (with the way to its first post), a
    race, a rush hunt, a HUV chase."""
    if f.kind == 'ta':
        return f.leg in ('travel', 'run')
    if f.kind == 'race':
        return f.leg in ('room', 'race') or (f.leg == 'zone' and f.info.get('phase') in ('racing', 'alone'))
    if f.kind == 'rush':
        return f.leg == 'rush'
    return f.kind == 'huv' and f.leg == 'chase'


def stop_soft(party, cid):
    """botctl farm stop (user 2026-12-07: "quando peco para cancelar, o bot vai terminar aquilo e vai voltar seguir;
    clicar pela segunda vez, ae vai fazer o forcado"): the first stop, in the middle of an event, lets it end it (then
    finish()); otherwise, or the second time, it stops now. -> 'finishing' | 'stopped'."""
    f = farms.get(cid)
    if f is not None and not f.stop_after and in_event(f):
        f.stop_after = True
        party.status[cid] = status(cid)
        return 'finishing'
    stop(party, cid)
    return 'stopped'


def finish(f, line='Terminei, to voltando!'):
    """The asked stop, after the event: back to the player, a line in the party chat."""
    if f.off:                                       # the player out of the game: a city driver again (botoff)
        from . import botoff
        return botoff.release(f)
    party = bots._parties.get(f.owner)
    stop(party, f.cid)
    if f.session is not None and f.session.state.get('player') and party is not None:
        from .botchat import say
        say(f.session, 'party', next((b[1] for b in party.bots if b[0] == f.cid), 'Bot'), line)


def with_player(session, table_idx):
    """The player started job table_idx (jobs.job_start): the party bots that follow him (no stay, no farm, no car
    errand) do it with him, one run, then back (user 2026-12-07: "os bots que me seguir, se eu fazer delivery, eles
    vao fazer junto comigo (apenas aqueles bots que estao me seguindo)"). -> the bots that went."""
    party = bots.party_of(session)
    if party is None:
        return []
    from .botctl import _busy
    went = []
    for b in party.bots:
        cid = b[0]
        if party.modes.get(cid) or busy(cid) or _busy(session, cid):
            continue
        if start(session, party, cid, table_idx, once=True) is None:
            party.modes[cid] = ('farm', None)
            went.append(b)
    if went:
        ensure_loop()
        from .botchat import say
        say(session, 'party', went[0][1], rnd.choice(['Bora junto nessa entrega!', 'Vou fazer essa entrega com voce!',
                                                     'Partiu entrega!']))
        session.log.note(f'bot farm: {[b[1] for b in went]} do job {table_idx} with the player')
    return went


# ---- deliveries unlocked by the player's own story (user 2026-12-13 19:51) ------------------------------------------
# "limitar os bots de fazer delivery nas outras station e cidades ... so vai estar liberado quando eu liberar o sticker
# de delivery e (para liberar mais delivery) passando de station em station": the player's bots take a delivery only
# when the player has the delivery sticker (the main quest of QuestClient column 5 "arbeit": Moon Palace Rookie
# Mission 5/5) and its station is one he has reached in the main story: the giver post (column 9) of a main quest he
# was rewarded for, or of the next main quest he can start (column 4: the previous quest's number, rewarded). The
# station-change quests ("The 2nd Station", ...) end at the next station, whose quests then come next.
REWARDED_SQL = "SELECT QUESTID FROM SKID_QUEST_TB WHERE SERVERID=%s AND CID=%s AND STATE=2"
LICENCE_KIND = 'arbeit'


def delivery_open(rewarded):
    """(the delivery sticker, {station post ids reached}) of a player rewarded for the quest ids `rewarded`."""
    rows = getattr(context.data, 'quests', None) or []
    main = [r for r in rows if len(r) > 12 and str(r[2]).strip() == 'main' and str(r[0]).strip().startswith('q_')]
    # (only the story's q_ chain: the nq_ quests, Mitro City's children with no previous one, would open far posts)
    done_n = {str(r[1]).strip() for r in main if str(r[0]).strip() in rewarded}
    sticker = any(str(r[5]).strip() == LICENCE_KIND for r in main if str(r[0]).strip() in rewarded)
    posts = set()
    for r in main:
        n, prev = str(r[1]).strip(), str(r[4]).strip()
        if n in done_n or prev in ('', '0') or prev in done_n:
            posts.add(str(r[9]).strip())
    return sticker, posts


def story_city(open_):
    """The city of the player's mission now: the farthest city (Moon Palace 1 .. Oros 4) with a station reached in the
    main missions (delivery_open's posts); 1 before any."""
    t = context.data
    cities = {1}
    for p in open_[1]:
        i = t.icon_index.get(p, -1)
        if 0 <= i < len(t.icons):
            n = CITY_OF_MAP.get(t.icons[i][0])
            if n:
                cities.add(n)
    return max(cities)


async def unlocks(owner_cid):
    db = context.db
    rows = await db.rows(REWARDED_SQL, (db.server_id, int(owner_cid)))
    return delivery_open({str(r[0]).strip() for r in rows})


def job_lock(open_, job_idx):
    """None (open), 'no_sticker' or 'station_locked' for the job row job_idx with the unlocks open_ (delivery_open)."""
    sticker, posts = open_
    if not sticker:
        return 'no_sticker'
    row = job_row(job_idx)
    if row is None or str(row[3]).strip() not in posts:
        return 'station_locked'
    return None


async def tell_unlocks(session, before, after):
    """After a quest reward: the player hears what his bots may deliver now (a party bot says it in the party, else a
    server line): the sticker, then each station newly reached that has deliveries."""
    if after == before:
        return
    t = context.data
    news = []
    if after[0] and not before[0]:
        news.append('Delivery liberado para os bots')
    if after[0]:
        names = []
        for p in sorted(after[1] - (before[1] if before[0] else set())):
            if any(str(r[3]).strip() == p for r in getattr(t, 'jobs', [])):
                i = t.icon_index.get(p, -1)
                nm = t.icon_names[i] if hasattr(t, 'icon_names') and 0 <= i < len(t.icon_names) else p
                n = CITY_OF_MAP.get(t.icons[i][0]) if 0 <= i < len(t.icons) else None
                names.append(f'{nm}' + (f' ({CITY_NAMES.get(n, n)})' if n else ''))
        if names:
            news.append('Delivery dos bots liberado em: ' + ', '.join(names))
    if not news:
        return
    from .botchat import say
    party = bots.party_of(session)
    text = ' · '.join(news)
    if party is not None and party.bots:
        say(session, 'party', party.bots[0][1], text + '!')
    else:
        say(session, 'server', 'openDC', text + '.')
    session.log.note(f'bot farm: deliveries unlocked: {text}')


def busy(cid):
    return cid in farms


def followers(session):
    """The party bots following the player (no stay / botctl mode, no farm, no car errand)."""
    party = bots.party_of(session)
    if party is None:
        return []
    from .botctl import _busy
    return [b for b in party.bots if not party.modes.get(b[0]) and not busy(b[0]) and not _busy(session, b[0])]


async def share_mission(session, exp, money, what='missao', whole_party=False):
    """A mission the player was rewarded for (quests.quest_reward, instant.pay): every party bot following him gets the
    same exp and Mito (user 2026-12-09: "nas missoes, todos da party estiver me seguindo, ganha o mesmo quantidade
    recompensa para os bots"). whole_party (the instant missions 2026-12-13 19:36, the quests 19:38: "nao precisa esta
    me seguindo para ganhar a recompensa da missao que estou fazendo"; both use it now): every bot of his party, also
    one away on an event (a HUV, a delivery, staying somewhere)."""
    if not (exp or money):
        return
    from .botchat import say
    party = bots.party_of(session)
    for b in (list(party.bots) if whole_party and party is not None else followers(session)):
        try:
            await reward_bot(b[0], exp, money)
            say(session, 'party', b[1], f'Valeu pela {what}! +{money} Mito, +{exp} exp')
            session.log.note(f'bot farm: {b[1]} shares the {what}: +{exp} exp +{money} Mito')
        except Exception as e:
            session.log.note(f'bot farm: {what} share for {b[1]} failed: {e!r}')


def status(cid):
    f = farms.get(cid)
    if not f:
        return ''
    if f.info.get('helper'):                        # called for a team race: one race, then back (not a stop asked)
        return 'Ajudando na corrida de equipe · ' + other_status(f).replace('Corrida de equipe · ', '')
    if f.stop_after:
        return 'Terminando, depois volta · ' + (other_status(f) if f.kind != 'ta' else ta_status(f))
    if f.once:
        return 'Entrega junto com você · ' + ta_status(f)
    return other_status(f) if f.kind != 'ta' else ta_status(f)


def ta_status(f):
    row = job_row(f.job)
    title = row[4].strip() if row else 'Delivery'
    short = title.replace(' Delivery', '').strip()[:18] or title[:18]
    if f.leg == 'travel':
        return f'Indo fazer {short}'
    if f.leg == 'run':                              # the clock running (user 2026-12-06: "e mostra o tempo")
        return f'{short} · volta {f.lap + 1} · {max(0.0, time.monotonic() - f.t0):.0f} s'
    medal = f' · {MEDAL_NAMES[f.medal]} {f.ms / 1000:.1f} s' if f.medal is not None else ''
    return f'{short} · volta {f.lap}{medal}'


def position(cid, n, now=None):
    """(x, y, z, rot, speed) of a farming bot to draw in city n, or None (not there / not seen)."""
    f = farms.get(cid)
    if not f or f.n != n or not f.samples:         # drawn while it drives / parks in the player's city
        return None
    now = time.monotonic() if now is None else now
    u = max(0.0, (now - f.t0) / SAMPLE)
    k = min(len(f.samples) - 1, int(u))
    _, x, y, z, rot, sp = f.samples[k][:6]
    if k + 1 < len(f.samples):                      # between two samples: where it is by now (not the last sample
        a = u - k                                   # held over a whole 0.1 s, drawn again with a newer time)
        _, x2, y2, z2, rot2, sp2 = f.samples[k + 1][:6]
        x, y, z = x + (x2 - x) * a, y + (y2 - y) * a, z + (z2 - z) * a
        rot += math.remainder(rot2 - rot, 2 * math.pi) * a
        sp += (sp2 - sp) * a
    f.last = (x, y, z, rot)
    return x, y, z, rot, sp


_gauges = {}        # cid -> (fraction, charging, monotonic): the gauge where its last way stopped being read
_STARTED = time.monotonic()     # the server's start: every bot's nitro empty then, filling on its own


def nitro(cid, now=None):
    """(gauge fraction, charging, on) of a bot's nitro now: from its way's samples (drive), else the last one read
    (recharging since then), else full."""
    now = time.monotonic() if now is None else now
    f = farms.get(cid)
    if f and f.samples:
        k = min(len(f.samples) - 1, max(0, int((now - f.t0) / SAMPLE)))
        s = f.samples[k]
        if len(s) > 9:
            _gauges[cid] = (s[8], s[9], now)
            return s[8], s[9], bool(s[7])
    g = _gauges.get(cid)
    if g is None:               # never read: empty when the server started, filling since (user 2026-12-10 07:52)
        g = _gauges[cid] = (0.0, True, _STARTED)
    try:
        from . import botstats
        last, refill = botstats.boost_time(cid)
    except Exception:
        last, refill = 6.0, 4.0
    frac = min(1.0, g[0] + (now - g[2]) / max(0.1, refill))      # off a way: it recharges
    from .botroad import NITRO_START
    return frac, g[1] and frac < NITRO_START, False


def boosting(cid, now=None):
    """A farming bot on its booster now (the 8th field of its way's samples, botroad.PathRun.boosting)."""
    f = farms.get(cid)
    if not f or not f.samples:
        return False
    now = time.monotonic() if now is None else now
    k = min(len(f.samples) - 1, max(0, int((now - f.t0) / SAMPLE)))
    s = f.samples[k]
    return bool(s[7]) if len(s) > 7 else False


def heading(cid):
    """Where a farming bot is going now (its body can be sideways in a drift): the velocity's direction."""
    f = farms.get(cid)
    if not f or not f.samples:
        return None
    k = min(len(f.samples) - 1, max(0, int((time.monotonic() - f.t0) / SAMPLE)))
    s = f.samples[k]
    return s[6] if len(s) > 6 else s[4]


def next_leg(f, now):
    row = job_row(f.job)
    got = job_places(row) if row else None
    if not got:
        return False
    n, pts = got
    if f.leg in ('travel', 'pause'):
        path = route(n, pts, exact_end=False)
        if not path:
            return False
        # through the last checkpoint at speed, no braking to a stop on it (user 2026-12-10 06:56: "nos ultimos
        # checkpoints, os bots freiam para pegar"): the run ends rolling, the way back goes on from that speed
        f.leg, f.samples = 'run', drive(path, f.cid, BOOST, stop=False, launch=True)
    elif f.leg == 'run':
        path = route(n, [pts[-1], pts[0]])
        end = f.samples[-1][5] if f.samples else 0.0
        f.leg, f.samples = 'back', drive(path, f.cid, 1.0, speed=end) if path else []    # back: no nitro
    elif f.leg == 'back':
        x, y, z = pts[0]
        rot = f.samples[-1][4] if f.samples else 0.0
        f.leg, f.samples = 'pause', [(0.0, x, y, z, rot, 0.0)]
    f.t0 = now
    pause = (PAUSE[0] + rnd.random() * (PAUSE[1] - PAUSE[0])) * pause_of(f.cid)      # Ritmo: shorter pauses
    try:                                            # power Sem pausa (Ritmo 100): straight on to the next run
        from .botstats import has
        if has(f.cid, 'nopause'):
            pause = 0.5
    except Exception:
        pass
    f.until = now + (f.samples[-1][0] if f.samples and f.leg != 'pause' else pause)
    return True


def chase_time(cid):
    """s of an own HUV chase: CHASE_TIME, x0.8 with the combo Corte de caminho (Curva 200 + Foco 100)."""
    t = CHASE_TIME[0] + rnd.random() * (CHASE_TIME[1] - CHASE_TIME[0])
    try:
        from .botstats import has, SHORTCUT
        if has(cid, 'shortcut'):
            t *= SHORTCUT
    except Exception:
        pass
    return t


def ace(cid):
    """x1.1 with the combo As do volante (all four stats 300), else 1."""
    try:
        from .botstats import has, ACE
        return ACE if has(cid, 'ace') else 1.0
    except Exception:
        return 1.0


def call_in(cid):
    """s to the next HUV call: CALL_EVERY, or Faro de HUV's (Foco 100: botstats.NOSE_CALL)."""
    a, b = CALL_EVERY
    try:
        from .botstats import has, NOSE_CALL, MARATHON_CALL
        if has(cid, 'marathon'):                    # combo Maratonista: the next HUV at once
            a = b = MARATHON_CALL
        elif has(cid, 'nose'):
            a, b = NOSE_CALL
    except Exception:
        pass
    return a + rnd.random() * (b - a)


def pause_of(cid):
    try:
        from .botstats import pause_mult
        return pause_mult(cid)
    except Exception:
        return 1.0


def train(f, gains):
    """Farm XP into the bot's stats (botstats.add_xp); a party bot says which went up."""
    try:
        from . import botstats
        if f.kind in ('ta', 'race') and botstats.has(f.cid, 'elite'):     # combo Treino de elite
            gains = {k: v * botstats.ELITE for k, v in gains.items()}
        up = botstats.add_xp(f.cid, gains)
    except Exception:
        return
    if up and not f.world and f.session is not None and f.session.state.get('player'):
        party = bots._parties.get(f.owner)
        name = next((b[1] for b in party.bots if b[0] == f.cid), 'Bot') if party else 'Bot'
        from .botchat import say
        from . import botstats
        s = botstats.get(f.cid)['v']
        try:
            say(f.session, 'party', name, 'Treinei! ' + ', '.join(sorted(set(f'{n} {s[botstats.NAMES_PT.index(n)]}' for n in up))))
        except Exception:
            pass


async def lap_done(f):
    """A run ended: the medal by its time, the rewards (the bot all, the player half), a line in the party chat."""
    from .jobs import MEDALS, _f
    row = job_row(f.job)
    took = f.samples[-1][0] * (0.97 + rnd.random() * 0.08) if f.samples else 999.0   # a little of luck either way
    try:                                            # combo Lenda da pista 8 % faster, else power Linha ideal 5 %
        from .botstats import has, LINE, LEGEND
        if has(f.cid, 'legend'):
            took *= LEGEND
        elif has(f.cid, 'line'):
            took *= LINE
    except Exception:
        pass
    f.ms = int(took * 1000)
    f.medal = next((m for m, (_, _, limit) in enumerate(MEDALS) if limit and took <= _f(row, limit)), 3)
    f.lap += 1
    exp_col, money_col, _ = MEDALS[f.medal]
    exp, money = int(_f(row, exp_col)), int(_f(row, money_col))
    doubled = False
    try:                                            # combo Volta dupla: 15 % of the runs pay twice
        from .botstats import has, DOUBLE_CHANCE
        if has(f.cid, 'double') and rnd.random() < DOUBLE_CHANCE:
            exp, money, doubled = exp * 2, money * 2, True
    except Exception:
        pass
    from .licenses import city_of_post
    await reward_bot(f.cid, exp, money, 'delivery', city_of_post(str(row[3]).strip()) if row else None)
    medal = f.medal + 1 if f.medal < 3 else 0       # (jobs' MEDAL_RESULT: 1 gold, 2 silver, 3 bronze)
    await lic_count(f, lambda: _delivery_names(row, medal))
    bonus = (12, 8, 4, 0)[f.medal]                  # training: a delivery works Velocidade, Curva and Ritmo
    train(f, {'speed': 10 + bonus, 'curve': 12 + bonus, 'rhythm': 8 + bonus})
    try:
        await record(f.cid, f.job, f.ms)            # its time on the job's leaderboard, as a player's (jobs.py)
    except Exception:
        pass
    if f.world:
        if f.laps_left is not None:
            f.laps_left -= 1
        return
    half_exp, half_money = exp // 2, money // 2
    s = f.session
    p = s.state.get('player') if s is not None else None
    if p is not None and p.char.cid == f.owner and (half_exp or half_money):
        await reward_player(s, p, half_exp, half_money)
    party = bots._parties.get(f.owner)
    name = next((b[1] for b in party.bots if b[0] == f.cid), 'Bot') if party else 'Bot'
    if p is not None:
        from .botchat import say
        say(s, 'party', name, f'{row[4].strip()} volta {f.lap}: {MEDAL_NAMES[f.medal]} em {took:.1f} s! '
                              f'+{money} Mito, +{exp} exp (voce +{half_money} Mito, +{half_exp} exp)'
                              + (' Volta dupla!' if doubled else ''))
        s.log.note(f'bot farm: {name} delivery {row[0]} lap {f.lap}: {took:.1f} s, medal {f.medal}, +{exp} exp '
                   f'+{money} Mito (player +{half_exp} / +{half_money})')


async def record(cid, job_idx, ms):
    """SKID_ARBEITREC_TB: the bot's best time on the job (jobs.RECORD_SQL / RECORD_NEW_SQL: kept when better)."""
    from .jobs import RECORD_SQL, RECORD_NEW_SQL
    db = context.db
    r = await db.row("SELECT CNAME, TEAMID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
    if not r or ms <= 0:
        return
    name, tid = str(r[0]), int(r[1] or -1)
    tname = ''
    if tid > 0:
        from . import crews
        t = await crews.team(tid)
        tname = t['name'] if t else ''
    team = tid if tid > 0 else 0
    await db.execute(RECORD_SQL, (ms, team, tname[:16], db.server_id, cid, job_idx, ms))
    await db.execute(RECORD_NEW_SQL, (db.server_id, job_idx, ms, cid, name, team, tname[:16], db.server_id, cid, job_idx))


async def reward_bot(cid, exp, money, activity=None, city=None):
    from .progress import add_exp
    from .items import add_money
    try:                                            # a made bot's mounted licenses: the game's own bonuses (botlic)
        from . import botlic
        be, bm = await botlic.bonus(cid, activity, city)
        if be or bm:
            exp, money = int(exp * (100 + be) / 100), int(money * (100 + bm) / 100)
    except Exception:
        pass
    try:                                            # power Combo (Ritmo 200): +10 % of everything it earns
        from .botstats import has, COMBO, ACE
        m = (COMBO if has(cid, 'combo') else 1.0) * (ACE if has(cid, 'ace') else 1.0)   # and As do volante
        if m != 1.0:
            exp, money = int(round(exp * m)), int(round(money * m))
    except Exception:
        pass
    db = context.db
    r = await db.row("SELECT NLEVEL, NEXP, GOLD FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
    if not r:
        return
    c = SimpleNamespace(cid=cid, level=int(r[0] or 1), exp=int(r[1] or 0), mito=int(r[2] or 0), exp_base=0, exp_next=0,
                        team_id=0)
    await add_exp(c, exp)
    await add_money(c, money)
    from . import botworld
    botworld.W.level[cid] = c.level
    try:                                            # a level up: free stat points (botstats)
        from .botstats import get
        get(cid, c.level)
    except Exception:
        pass


async def reward_player(session, p, exp, money):
    import struct
    from ...wire import Frame
    from .login import send, stat_frames
    from .progress import add_exp
    from .items import add_money
    c = p.char
    if exp:
        await add_exp(c, exp)
    if money:
        await add_money(c, money)
        send(session, Frame(0x8a, struct.pack('<iiqq', 1, 1, money, c.mito) + b'\0\0'))
    for fr in stat_frames(p):
        send(session, fr)


async def tick(now=None):
    now = time.monotonic() if now is None else now
    for cid, f in list(farms.items()):
        if f.world:
            await world_step(f, now)
            continue
        if f.off:                                 # the player out of the game (botoff): on alone
            await off_step(f, now)
            continue
        party = bots._parties.get(f.owner)
        if party is None or not any(b[0] == cid for b in party.bots) or f.session is None \
                or not f.session.state.get('player'):
            if f.owner and f.kind != 'goto' and party is None:
                if not owner_online(f.owner):
                    from . import botoff         # the player left the game: it goes on alone (it earns it all)
                    botoff.to_off(f)
                    continue
                f.info.setdefault('orphan_at', now)
                if now - f.info['orphan_at'] < 5.0:     # his connection closing: a moment to see which
                    continue
            farms.pop(cid, None)                  # the party is gone (left it): so is the farm
            continue
        f.info.pop('orphan_at', None)
        if f.kind != 'ta':
            try:
                await other_step(f, now)
            except Exception as e:
                f.session.log.note(f'bot farm: {f.kind} failed: {e!r}')
            if cid in farms:
                party.status[cid] = status(cid)
            continue
        if now < f.until:
            party.status[cid] = status(cid)
            continue
        if f.leg == 'run':
            try:
                await lap_done(f)
            except Exception as e:
                f.session.log.note(f'bot farm: reward failed: {e!r}')
            if f.stop_after or f.once:              # asked to stop (or a run with the player): done, it comes back
                finish(f, 'Terminei a entrega, to voltando!' if f.once else 'Terminei, to voltando!')
                continue
        if not next_leg(f, now):
            stop(party, cid)
            continue
        party.status[cid] = status(cid)


# ---- the other kinds (user 2026-12-06 20:30 "pode implementar outros de farmar"; 20:55: they drive there, seen in the
# city, "no rush era para aparecer o bot aqui", the race in a real room the player can join):
#   race  Corrida: drives to the nearest station (drawn), goes in; opens a room in the Battle Zone (botzone.
#         open_farm_room): other bots come in, the player may join; after botzone.FARM_OPEN s (60) it starts (with
#         the player: the server presses Start for him; alone: the bots race alone, gone zone_race_min..max s). Its
#         rank: the race's (with the player) or from its car (strength(), against a field like it); the reward of
#         rooms.py's races (data.pvp_reward). Then a new room. Battle Zone bots off: a race worked out (RACE_TIME s).
#   rush  Rush: drives to the city's Rush Time Point (the city icon tables) and parks there (drawn); when the
#         schedule's rush runs (rush.rush_time().current) it hunts it RUSH_TIME s: wins at RUSH_WIN % + its car's
#         strength, the Mito of the city (rush.CITY_MONEY); then waits there for the next one
#   huv   Chase HUV (OMD only; botctl starts it for every OMD bot of the party): drives off (drawn) to a station of
#         the city and is gone after HUVs: chases of 1-4 HUVs of its level (chase.pick_huv), CHASE_TIME s each;
#         each HUV caught at 50-85 % by its car: its exp and Mito (HuvTable)
# All: the bot gets it all, the player half (as the deliveries), a line in the party chat. Drawn while it drives / parks
# in the player's city (position(): f.samples); the way starts where the bot was drawn (here()).

RACE_TIME = (90.0, 180.0)
RACE_FIELD = (4, 8)
RUSH_TIME = 300.0
RUSH_WIN = 12
CHASE_TIME = (60.0, 150.0)
CALL_EVERY = (5.0, 20.0)         # s: a HUV call comes to a bot looking for HUVs (counted outside a chase; user 2026-12-08)
KINDS = ('ta', 'race', 'rush', 'huv')


def stat(effect, cid):
    """A botstats effect (race_bonus, huv_bonus, rush_bonus) or 0."""
    try:
        from . import botstats
        return getattr(botstats, effect)(cid)
    except Exception:
        return 0.0


def car_crash(cid, what):
    """The car's Crash (dano): the own chase's catch chance (share) or the rush win chance (points) it adds."""
    try:
        from . import botstats
        got = botstats.crash_bonus(cid) * (botstats.CRASH_HUV if what == 'huv' else botstats.CRASH_RUSH)
        if botstats.has(cid, 'trap'):               # combo Encurralar (Curva 300 + Foco 200)
            got += botstats.TRAP_HUV if what == 'huv' else botstats.TRAP_RUSH
        return got
    except Exception:
        return 0.0


def strength(cid):
    """0..1: how good the bot's car is (top speed x acceleration against the best of the game's cars)."""
    from . import botworld
    vmax, acc = botworld.top_speed(cid)
    best_v, best_a = (140 + 0.9 * 200) / 3.6, 2 + 200 / 30
    more = 0.0
    try:                                            # combo Lenda da pista: stronger in the races
        from .botstats import has
        more = 0.05 if has(cid, 'legend') else 0.0
    except Exception:
        pass
    return max(0.0, min(1.0, (vmax / best_v) * 0.6 + (acc / best_a) * 0.4 + more))


def in_lobby(session):
    """The player is in the Driver Dome (the lobby, area 0) now."""
    from .botctl import _area_sessions
    from .botcity import view_of, DOME_AREA
    for s in _area_sessions(session):
        v = view_of(s)
        area = v.area if v.area is not None else getattr(s.state.get('car'), 'area', None)
        return area == DOME_AREA
    return False


def to_lobby_world(session, owner, cid):
    """A party bot following the player in the lobby becomes a held Dome driver of the world where it is drawn (as the
    Simular's lobby orders do, botlobby.bring / hold): the world drives it to the Battle Zone's door once it is in a
    room (botcity.zone_dome), parked there in sight until the race starts (user 2026-12-22 19:22: "se tiver no lobby,
    ele procura o caminho para battle zone e o resto da party tambem, so some quando comecar a correr"). False when
    it is not drawn for him (no place to start from)."""
    from . import botlobby
    n, pos = here(session, cid)
    if pos is None:
        return False
    botlobby.bring(cid, 'dome', pos)
    botlobby.hold(cid, owner)
    return True


def here(session, cid):
    """(city, (x, y, z, rot)) where the party bot is drawn for the player now, or (None, None)."""
    from .botctl import _area_sessions
    from .botcity import view_of
    from ..city_traffic import area_city
    for s in _area_sessions(session):
        v = view_of(s)
        area = v.area if v.area is not None else getattr(s.state.get('car'), 'area', None)
        n = area_city(area) if isinstance(area, int) else None
        return n, v.follow.get(cid)
    return None, None


def icon_points(n, name):
    """(x, y, z) of city n's map icons called name ('Rush Time Point', 'Station ...')."""
    t = context.data
    names = getattr(t, 'icon_names', [])
    return [ic[1:4] for i, ic in enumerate(getattr(t, 'icons', []))
            if CITY_OF_MAP.get(ic[0]) == n and i < len(names) and names[i].startswith(name)]


def nearest(pts, pos):
    return min(pts, key=lambda p: (p[0] - pos[0]) ** 2 + (p[1] - pos[1]) ** 2) if pts and pos else (pts[0] if pts else None)


def drive_to(f, now, target):
    """The 'drive' leg: from where the bot was drawn to target over the city's roads, drawn; no way (or not in the
    city): the same leg not drawn, TRAVEL s."""
    path = route(f.n, [f.pos[:3], target]) if f.n and f.pos and target else None
    f.samples = drive(path, f.cid, 1.0) if path else []          # on the way somewhere: no nitro
    f.leg, f.t0 = 'drive', now
    f.until = now + (f.samples[-1][0] if f.samples else TRAVEL[0] + rnd.random() * (TRAVEL[1] - TRAVEL[0]))


def park(f):
    """Stands still where its way ended (drawn) - or not drawn when it had no way."""
    if f.samples:
        _, x, y, z, rot, _ = f.samples[-1][:6]
        f.samples = [(0.0, x, y, z, rot, 0.0)]


def start_other(session, party, cid, kind, team=False, section=None):
    """botctl farm race | raceteam | rush | huv (team: a team race, botzone.open_farm_room; section: the Battle Zone
    section its rooms open in, picked in the launcher / overlay, e.g. 'Pro 4X'; None: drawn). -> None or why."""
    parts_soon(cid)
    count_race(cid, reset=True)                     # a new order: its races counted from 1
    p = session.state['player']
    n, pos = here(session, cid)
    f = farms[cid] = Farm(cid, p.char.cid, session, -1, n)
    f.kind, f.pos = kind, pos
    if team:
        f.info['team'] = True
    if section:
        f.info['section'] = section
    if kind == 'race' and n is None and in_lobby(session) and to_lobby_world(session, p.char.cid, cid):
        f.info.update(in_dome=True, lobby_online=True)       # it drives to the door, its room opens there (door_wait)
        f.leg, f.t0, f.until = 'drive', time.monotonic(), time.monotonic()
        party.modes[cid] = ('farm', None)
        party.status[cid] = status(cid)
        ensure_loop()
        return None
    now = time.monotonic()
    if kind == 'race':
        target = nearest(list(getattr(context.data, 'stations', {}).get(n, {}).values()), pos)
    elif kind == 'rush':
        target = nearest(icon_points(n, 'Rush Time Point'), pos)
    else:
        sts = list(getattr(context.data, 'stations', {}).get(n, {}).values())
        far = [q for q in sts if pos and (q[0] - pos[0]) ** 2 + (q[1] - pos[1]) ** 2 > 300 ** 2] or sts
        target = rnd.choice(far) if far else None
    drive_to(f, now, target[:3] if target else None)
    party.modes[cid] = ('farm', None)
    ensure_loop()
    return None


def start_goto(session, party, cid, x, y):
    """botctl goto (the launcher's Simular: a street clicked on the map): the bot drives there over the roads, seen,
    and waits there. -> None or why ('no_way')."""
    p = session.state['player']
    n, pos = here(session, cid)
    if not n or not pos:
        return 'no_way'
    path = route(n, [pos[:3], (x, y, pos[2])])
    if not path:
        return 'no_way'
    f = farms[cid] = Farm(cid, p.char.cid, session, -1, n)
    f.kind, f.pos = 'goto', pos
    now = time.monotonic()
    f.samples = drive(path, cid, 1.0)
    f.leg, f.t0, f.until = 'drive', now, now + f.samples[-1][0]
    party.modes[cid] = ('farm', None)
    ensure_loop()
    return None


def clock(sec):
    sec = max(0, int(sec))
    return f'{sec // 60}:{sec % 60:02d}'


def other_status(f):
    now, i = time.monotonic(), f.info
    if f.kind == 'race':
        if i.get('team'):                               # a team race (crew x crew / party x party; a helper: one race)
            return other_status_race(f, now, i).replace('Corrida', 'Corrida de equipe', 1)
        return other_status_race(f, now, i)
    return other_status_rest(f, now, i)


def other_status_race(f, now, i):
    if True:
        if f.leg == 'drive':
            return 'Corrida · indo para a Battle Zone'
        if f.leg == 'zone':
            ph = i.get('phase')
            if ph == 'open' and i.get('waiting'):
                return f'Corrida · sala {i.get("room")} ({i.get("section", "")}) · esperando a party ({i["waiting"]})'
            if ph == 'open':
                return f'Corrida · sala {i.get("room")} ({i.get("section", "")}) · começa em {clock(i.get("left", 0))}'
            if ph in ('racing', 'alone'):
                return 'Corrida · correndo'
            return 'Corrida · abrindo sala'
        if f.leg == 'room':
            return 'Corrida · na sala'
        if f.leg == 'race':
            return f'Corrida · correndo {clock(now - f.t0)}'
        return f'Corrida · {i.get("rank", "?")}º de {i.get("n", "?")} · {f.lap} corridas'


def other_status_rest(f, now, i):
    if f.kind == 'rush':
        if f.leg == 'drive':
            return 'Rush · indo para o ponto do rush'
        if f.leg == 'rush':
            return f'Rush · caçando o HUV {clock(now - f.t0)}'
        if i.get('zone_state') is not None:             # at its city's Rush Time Point, in the zone (rush.bot_zone)
            from .. import context as ctx
            last = (' · ganhou!' if i.get('won') else ' · não ganhou') if f.lap else ''
            if i['zone_state'] == 1:
                return f'Rush · começa em {clock(max(0, i.get("zone_start", 0) - time.time()))}{last}'
            return f'Rush · esperando na zona ({i.get("zone_n", 0)}/{getattr(ctx, "rush_start_members", 0) or "?"}){last}'
        at = i.get('at')
        last = (' · ganhou!' if i.get('won') else ' · não ganhou') if f.lap else ''
        when = f'próxima às {time.strftime("%H:%M", time.localtime(at))}' if at else 'sem horário de rush'
        return f'Rush · {when}{last}'
    if f.kind == 'goto':
        return 'Indo para o ponto marcado' if f.leg == 'drive' else 'Parado no ponto marcado'
    if f.kind == 'huv':
        if i.get('assist_at', 0) > now - 1.5:
            return f'Chase HUV · ajudando no seu chase ({i.get("hits", 0)} batidas)'
        if f.leg in ('drive', 'search', 'done'):
            return 'Chase HUV · procurando HUV'
        ch = i.get('ch')
        if f.leg == 'to_spawn' and ch is not None:
            return f'Chase HUV · chamado! indo até {ch.spawn[3]}'
        if f.leg == 'chase' and ch is not None:
            from . import bothuv
            return (f'Chase HUV · {ch.caught}/{len(ch.hv)} pegos · {clock(bothuv.elapsed(f, now))} · '
                    f'falta {clock(bothuv.left(f, now))}')
        return f'Chase HUV · {i.get("total", 0)} HUVs pegos'
    return ''


def _delivery_names(row, medal):
    from .botlic import delivery_names
    return delivery_names(row, medal)


async def lic_count(f, names):
    """A made bot's license conditions (botlic.count): the party hears a license gained."""
    try:
        from . import botlic
        if not botlic.evolves(f.cid):
            return
        await botlic.count(f.cid, names() if callable(names) else names, f.session)
    except Exception as e:
        print(f'bot farm: licenses {f.cid}: {e!r}', flush=True)


async def give(f, exp, money, line, activity=None):
    """The bot all, the player half (while he plays), a party chat line."""
    await reward_bot(f.cid, exp, money, activity, f.n)
    s = f.session
    p = s.state.get('player') if s is not None else None
    half_exp, half_money = exp // 2, money // 2
    if p is not None and p.char.cid == f.owner and (half_exp or half_money):
        await reward_player(s, p, half_exp, half_money)
    party = bots._parties.get(f.owner)
    name = next((b[1] for b in party.bots if b[0] == f.cid), 'Bot') if party else 'Bot'
    if p is not None:
        from .botchat import say
        extra = f' +{money} Mito, +{exp} exp (voce +{half_money} Mito, +{half_exp} exp)' if exp or money else ''
        say(s, 'party', name, line + extra)
        s.log.note(f'bot farm {f.kind}: {name}: {line} +{exp} exp +{money} Mito')


def section_rate(i):
    """The exp multiplier of the race's Battle Zone section (rooms.section_rule: emulator.ini [battlezone], as for the
    player; user 2026-12-26 19:40) - 1.0 for a race without a room (no section)."""
    if i.get('channel') is None:
        return 1.0
    try:
        from .rooms import section_rule
        rule = section_rule(i['channel'], i.get('rtype', 0))
        return float(rule[3]) if rule else 1.0
    except Exception:
        return 1.0


def note_room(i, room):
    """The room's section for the rewards (section_rate)."""
    i['channel'], i['rtype'] = getattr(room, 'channel', None), getattr(room, 'type', 0)


async def race_reward(f, rank, n, alone=False):
    """A race's EXP / Mito by its place (the section's multiplier), licenses, training; alone (no player in it): its
    bonus card simulated (botcards)."""
    from . import botworld
    exp, money = context.data.pvp_reward(rank, n, section_rate(f.info), botworld.W.grade.get(f.cid, 1))
    f.lap += 1
    f.info.update(rank=rank, n=n)
    team = bool(f.info.get('team'))
    k = count_race(f.cid)           # (a team race's helper is a new farm each race: "Corrida de equipe 1" every time)
    await give(f, exp, money, f'Corrida {"de equipe " if team else ""}{k}: {rank}º de {n}!',
               'battle_team' if team else 'battle_personal')
    from .botlic import city_names
    city = f.n
    if f.info.get('map'):                               # the room's track: its city (PVPTrackInfo.xlt)
        try:
            from .licenses import city_of_track
            city = city_of_track(f.info['map']) or f.n
        except Exception:
            pass
    await lic_count(f, ['BattleTeam' if team else 'BattlePersonal'] + city_names('BattleTrack', city)[1:])
    k = 6 + int(20 * (n - rank + 1) / max(1, n))   # training: a race works Velocidade, Curva, Ritmo by its placing
    train(f, {'speed': k, 'curve': k, 'rhythm': k // 2})
    got = ''
    if alone:                                       # no board without the player: its card simulated (botcards)
        try:
            from .botcards import simulate
            got = await simulate(f.cid, chat=f.session is not None and not f.off)
            if got and f.session is not None:
                f.session.log.note(f'bot cards: {f.cid} card simulated: {got}')
        except Exception as e:
            if f.session is not None:
                f.session.log.note(f'bot cards: {e!r}')
    # in server.out too, with the game closed as well (user 2026-12-27 20:33: the cards of a race without him, seen in
    # the log; the session's log has none then)
    print(f'bot farm race: {await race_name(f.cid)}: {rank} of {n}, +{exp} exp +{money} Mito'
          + (f'; card: {got}' if got else ''), flush=True)


async def race_name(cid):
    try:
        from .bottrade import bot_char
        b = await bot_char(cid)
        return b[0] if b else cid
    except Exception:
        return cid


SKILL_WEIGHT = 0.5      # the stats' share of a race: the car x (1 - w/2 .. 1 + w/2) by Velocidade / Curva / Ritmo
FIELD_SKILL = 0.3       # the stats of an unknown opponent (sim_rank: a race without a room)


def race_power(cid, skill=None):
    """A bot's strength in a race: its car (strength) x its stats (botstats.race_skill: Velocidade, Curva, Ritmo; user
    2026-12-26 20:16 / 20:18) x the Lenda da pista combo (in strength)."""
    if skill is None:
        try:
            from .botstats import race_skill
            skill = race_skill(cid)
        except Exception:
            skill = FIELD_SKILL
    try:
        car = strength(cid)
    except Exception:                               # its car not known (no tables): an average one
        car = 0.5
    return car * (1 - SKILL_WEIGHT / 2 + SKILL_WEIGHT * max(0.0, min(1.0, skill)))


def race_score(cid):
    """One race's result for a bot: race_power with luck (x 0.8 .. 1.2). Higher is better."""
    return race_power(cid) * (0.8 + rnd.random() * 0.4)


def sim_rank(cid, n):
    """A race without a room (no other bots known): its place against n - 1 opponents with its car and average stats."""
    me = race_score(cid)
    base = race_power(cid, FIELD_SKILL)
    field = [base * (0.7 + rnd.random() * 0.6) for _ in range(n - 1)]
    return 1 + sum(1 for x in field if x > me)


race_counts = {}        # bot cid -> its races since its race order (the party chat's "Corrida N", helpers included)


def count_race(cid, reset=False):
    if reset:
        race_counts.pop(cid, None)
        return 0
    race_counts[cid] = race_counts.get(cid, 0) + 1
    return race_counts[cid]


def helper_stays(f):
    """A team race's helper whose room has a player in it: it stays for the next race (user 2026-12-27 07:47: "os bots
    sai no meio do resultados, antes mesmo voltar para sala"); it goes back after a race without him (or the room gone)."""
    from . import rooms
    room = rooms.rooms.get(f.info.get('room'))
    return bool(room is not None and room.humans
                and any(getattr(a, 'bot_cid', None) == f.cid for a in room.ais))


async def race_zone(f, now):
    """A farm room's progress (leg 'zone', every tick): open, racing with the player, racing alone, gone."""
    from . import botzone, rooms
    i = f.info
    for rank, n in i.pop('results', []):               # a race with the player ended (the room's on_result)
        await race_reward(f, rank, n)
        i['phase'] = 'open'
        if f.stop_after and not (i.get('helper') and helper_stays(f)):
            return finish(f)
    room = rooms.rooms.get(i.get('room'))
    ai = next((a for a in room.ais if getattr(a, 'bot_cid', None) == f.cid), None) if room else None
    if ai is not None:
        note_room(i, room)
        i['phase'] = 'open' if room.state == rooms.WAIT else 'racing'
        i['left'] = room.bot_zone['open_until'] - now
        i['waiting'] = len(room.bot_zone.get('waiting') or ())
        i['n_seen'] = len(room.members)
        return
    b = botzone.busy.get(f.cid)
    if b and b[0] == 'racing' and b[1] > now:           # nobody came: racing with the bots alone
        i['phase'] = 'alone'
        return
    if i.get('phase') == 'alone':
        got = botzone.alone_places.pop(f.cid, None)   # its place in the room's race (botzone.race_alone: who won)
        rank, n = got if got else (None, max(2, i.get('n_seen', 4)))
        await race_reward(f, rank or sim_rank(f.cid, n), n, alone=True)
        if f.stop_after:
            return finish(f)
    if i.get('helper'):                                 # a team race's helper: one race (or the room gone), then back
        return finish(f, 'Corrida de equipe feita, to voltando!')
    i['phase'], i['room'] = None, None
    f.leg, f.until = 'pause', now + (10 + rnd.random() * 10) * pause_of(f.cid)     # then a new room


BOT_HUV_MIN = 5     # the first level of HuvTable's regular HUVs (B-Punch Z; the Christmas ones)


def bot_huv(level):
    """A HUV for a bot's chase (chase.pick_huv). Below BOT_HUV_MIN the table has only its level 0 rows, the story cars
    (ROO Member's Car 4,000 exp ... Yuki's Car 10,000): a bot of level 1-4 hunts the level 5 HUVs (user 2026-12-09:
    "o bot, abaixo de nivel 4, caca huvs do nivel 5"; Yasmi_gamer went from level 1 to 18 with two ROO Member's Cars)."""
    from .chase import pick_huv
    return pick_huv(max(int(level or 1), BOT_HUV_MIN))


async def huv_step(f, now):
    """Chase HUV (user 2026-12-08): looking for HUVs, it drives around the city (search, drawn); a HUV call comes every
    CALL_EVERY s (counted only outside a chase). Since 2026-12-09 the chase is seen (bothuv): the bot drives to the
    spawn point where its HUVs wait, they flee, it goes after them and hits them down (their HP on the Simular's map).
    While the player chases HUVs himself it helps him (botassist, drawn by botcity): its own clocks wait, and after
    that it goes on from where it got to."""
    from . import bothuv
    i = f.info
    dt = now - i.get('huv_tick', now)
    i['huv_tick'] = now
    if i.get('assist_at', 0) > now - 1.0:               # helping the player: its own clocks wait
        f.until += dt
        f.t0 += dt
        if 'call_at' in i:
            i['call_at'] += dt
        bothuv.shift(f, dt)
        i['assisting'] = True
        return
    if i.pop('assisting', False):                       # the player's chase is over: on from where it got to
        f.pos = i.get('assist_pos') or f.pos
        if f.leg in ('to_spawn', 'chase'):
            bothuv.resume(f, now, f.pos)
        else:
            huv_search(f, now, keep_call=True)
    if f.leg in ('to_spawn', 'chase'):
        if not bothuv.step(f, now):
            return
        f.lap += 1
        i['total'] = i.get('total', 0) + i.get('caught', 0)
        await give(f, i.get('exp', 0), i.get('money', 0), f'Chase {f.lap}: pegamos {i.get("caught", 0)} de {i["count"]} HUVs!', 'chase')
        if i.get('caught'):                         # a HUV round cleared: its license conditions (botlic)
            from .botlic import city_names
            await lic_count(f, city_names('ChasingClear', f.n, 1))
        train(f, {'focus': 5 + 15 * i.get('caught', 0), 'speed': 6 * i.get('caught', 0)})
        if f.stop_after or i.get('joined'):         # called into another bot's chase: back to what it did
            return finish(f, 'Chase acabou, to voltando!')
        f.pos = f.last or f.pos
        return huv_search(f, now)
    if 'call_at' not in i:
        i['call_at'] = now + call_in(f.cid)
    if now >= i['call_at'] and f.leg != 'drive':        # a HUV call: to the place where its HUVs wait
        from . import botworld
        level = botworld.W.level.get(f.cid, 1)
        rows = [h for h in (bot_huv(level) for _ in range(rnd.randint(1, 4))) if h]
        i.pop('call_at', None)
        f.pos = f.last or f.pos
        if not rows or not bothuv.call(f, now, rows):
            return huv_search(f, now)
        return
    if now >= f.until or f.leg not in ('search', 'drive', 'done'):     # on to another spot, looking
        f.pos = f.last or f.pos
        huv_search(f, now, keep_call=True)


def huv_search(f, now, keep_call=False):
    """Looking for HUVs: to a random station of the city, drawn (then another). A bot that came from outside the city
    comes in at a station (bothuv.arrive): before 2026-12-09 it had no place there and was never drawn."""
    from . import bothuv
    bothuv.arrive(f)
    sts = list(getattr(context.data, 'stations', {}).get(f.n, {}).values())
    pos = f.pos
    far = [q for q in sts if pos and (q[0] - pos[0]) ** 2 + (q[1] - pos[1]) ** 2 > 200 ** 2] or sts
    target = rnd.choice(far) if far else None
    drive_to(f, now, target[:3] if target else None)
    f.leg = 'search'
    if not keep_call:
        f.info['call_at'] = now + call_in(f.cid)


async def rush_zone_step(f, now):
    """Rush with the player in the game (user 2026-12-08: the bots were "cacando" while the zone was still waiting, and
    "quando eles estao aqui, conta a presenca deles"): parked at the Rush Time Point the bot is in its zone (the
    player's channel; rush.bot_zone: counted with the players), hunts while that zone's rush runs, and its result
    comes when that rush ends."""
    from . import rush
    i = f.info
    key = (f.n, f.session.state.get('channel'))
    if i.get('zone') != key:
        if i.get('zone'):
            rush.bot_zone(i['zone'], f.cid, False)
        i['zone'] = key
    r = rush.bot_zone(key, f.cid, True)
    i['zone_state'], i['zone_n'], i['zone_start'] = r.state, r.count(), r.start
    if r.state == rush.RUNNING and f.leg != 'rush' and i.get('done_for') != r.run:
        f.leg, f.t0, i['hunting'] = 'rush', now, r.run
    elif f.leg == 'rush' and (r.state != rush.RUNNING or r.run != i.get('hunting')):    # that rush is over
        from .rush import CITY_MONEY
        f.lap += 1
        won = rnd.random() * 100 < (RUSH_WIN + 20 * strength(f.cid) + stat('rush_bonus', f.cid) + car_crash(f.cid, 'rush')) * ace(f.cid)
        i['won'], i['done_for'] = won, i.get('hunting')
        await give(f, 0, CITY_MONEY.get(f.n, CITY_MONEY[1]) if won else 0,
                   'Ganhei o rush! O HUV foi meu!' if won else 'Rush acabou, nao fui eu que derrubei o HUV.')
        await lic_count(f, ['RushtimeClear'] + (['LuckyDriver'] if won else []))
        train(f, {'focus': 30 if won else 15, 'rhythm': 10})
        f.leg = 'wait'
        if f.stop_after:
            return finish(f)
    f.until = now + 1.0


async def other_step(f, now):
    i = f.info
    if f.kind == 'huv':
        return await huv_step(f, now)
    if f.kind == 'race' and f.leg == 'zone':
        return await race_zone(f, now)
    if now < f.until:
        if f.kind == 'huv' and f.leg == 'chase':          # the HUVs are caught along the chase
            due = int(i['count'] * min(1.0, (now - f.t0) / max(1.0, f.until - f.t0)))
            while i.get('tried', 0) < due:
                i['tried'] = i.get('tried', 0) + 1
                if rnd.random() < (0.5 + 0.35 * strength(f.cid) + stat('huv_bonus', f.cid) + car_crash(f.cid, 'huv')) * ace(f.cid):  # Foco, Crash
                    i['caught'] = i.get('caught', 0) + 1
                    h = i['huvs'][i['tried'] - 1]
                    i['exp'] = i.get('exp', 0) + h.get('exp', 0)
                    i['money'] = i.get('money', 0) + h.get('money', 0)
        return
    if f.kind == 'goto':
        if f.leg == 'drive':
            park(f)
            f.leg = 'here'
        f.until = now + 3600
        return
    if f.kind == 'race':
        if f.info.get('helper') and f.leg == 'drive':   # a team race's helper at the station: into the room
            return await join_team_room(f, now)
        if f.leg in ('drive', 'pause', 'done'):
            if f.leg == 'drive' and door_wait(f, now):  # from the lobby: its room opens at the door (user 2026-12-26)
                return
            f.samples = []                          # in the Battle Zone: not in the city
            from . import botzone
            room = None
            if not i.get('no_zone'):
                def result(rank, n, i=i):
                    i.setdefault('results', []).append((rank, n))
                try:
                    room = await botzone.open_farm_room(f.cid, result, f.session.log.note if f.session else None,
                                                        f.session, bool(i.get('team')), f.owner,
                                                        section=i.get('section'))
                    if room is not None and i.get('in_dome'):       # from the lobby: the countdown waits for it
                        room.bot_zone.setdefault('waiting', set()).add(f.cid)
                        room.bot_zone.setdefault('wait_max', now + TEAM_WAIT_MAX)
                    if room is not None and room.bot_zone.get('kind') == 'party':
                        await team_helpers(f, room)
                except Exception as e:
                    if f.session:
                        f.session.log.note(f'bot farm race: no room: {e!r}')
            if room is not None:
                i.update(room=room.id, phase='open', section=room.bot_zone.get('section', ''), map=room.map_id)
                f.leg, f.t0, f.until = 'zone', now, now
                return
            i['no_zone'] = True                      # Battle Zone bots off / no section: the race worked out
            f.leg, f.t0, f.until = 'room', now, now + 20 + rnd.random() * 40
        elif f.leg == 'room':
            f.leg, f.t0, f.until = 'race', now, now + RACE_TIME[0] + rnd.random() * (RACE_TIME[1] - RACE_TIME[0])
        elif f.leg == 'race':
            n = rnd.randint(*RACE_FIELD)
            await race_reward(f, sim_rank(f.cid, n), n, alone=True)
            if f.stop_after:
                return finish(f)
            f.leg, f.t0, f.until = 'done', now, now + (5 + rnd.random() * 10) * pause_of(f.cid)
    elif f.kind == 'rush':
        from .rush import rush_time
        rt = rush_time()
        if f.leg == 'drive':
            park(f)
            f.leg = 'wait'
        if f.session is not None and f.session.state.get('player'):
            return await rush_zone_step(f, now)
        if f.leg == 'rush':
            from .rush import CITY_MONEY
            f.lap += 1
            won = rnd.random() * 100 < (RUSH_WIN + 20 * strength(f.cid) + stat('rush_bonus', f.cid) + car_crash(f.cid, 'rush')) * ace(f.cid)
            i['won'] = won
            await give(f, 0, CITY_MONEY.get(f.n, CITY_MONEY[1]) if won else 0,
                       'Ganhei o rush! O HUV foi meu!' if won else 'Rush acabou, nao fui eu que derrubei o HUV.')
            await lic_count(f, ['RushtimeClear'] + (['LuckyDriver'] if won else []))
            train(f, {'focus': 30 if won else 15, 'rhythm': 10})
            if f.stop_after:
                return finish(f)
            f.leg = 'wait'
            i['done_for'] = i.get('hunting')
        cur = getattr(rt, 'current', 0)
        i['at'] = cur if cur and time.time() < cur + 600 else rt.next
        if cur and time.time() < cur + 600 and i.get('done_for') != cur:     # the schedule's rush is running
            i['hunting'] = cur
            f.leg, f.t0 = 'rush', now
            f.until = now + min(RUSH_TIME, max(30.0, cur + 600 - time.time()))
            return
        f.until = now + 1.0
    elif f.kind == 'huv':
        if f.leg in ('drive', 'done'):
            f.samples = []                          # gone after the HUVs
            from . import botworld
            level = botworld.W.level.get(f.cid, 1)
            count = rnd.randint(1, 4)
            huvs = [h for h in (bot_huv(level) for _ in range(count)) if h]
            if not huvs:
                f.leg, f.until = 'done', now + 60
                return
            i.update(count=len(huvs), huvs=huvs, caught=0, tried=0, exp=0, money=0)
            f.leg, f.t0, f.until = 'chase', now, now + chase_time(f.cid)
        elif f.leg == 'chase':
            f.lap += 1
            i['total'] = i.get('total', 0) + i.get('caught', 0)
            await give(f, i.get('exp', 0), i.get('money', 0), f'Chase {f.lap}: peguei {i.get("caught", 0)} de {i["count"]} HUVs!', 'chase')
            if i.get('caught'):                         # a HUV round cleared: its license conditions (botlic)
                from .botlic import city_names
                await lic_count(f, city_names('ChasingClear', f.n, 1))
            if f.stop_after:
                return finish(f)
            train(f, {'focus': 5 + 15 * i.get('caught', 0), 'speed': 6 * i.get('caught', 0)})
            f.leg, f.until = 'done', now + (10 + rnd.random() * 20) * pause_of(f.cid)


TEAM_SIDE = 4           # a party x party race: 4 x 4 (user 2026-12-15 16:19)


async def team_helpers(f, room):
    """A party x party race (botzone.open_farm_room kind 'party', user 2026-12-15 16:19: "ele chama os meus bots (se
    estiver me seguindo ou parados) e eles vai junto para ajudar"): the player's other bots that follow him or stay
    (not farming, not in the Simular's lobby, not in a room; with the game closed his other kept bots in the world) and
    fit the section, each a race farm of its own (helper: one race, then back). They come as the host came (user
    2026-12-15 17:32: they teleported): a city bot drives to its nearest station (leg 'drive', drawn), then joins
    (race_step: join_room); a Dome bot is seated at once and the world drives it to the Battle Zone's door
    (botcity.zone_dome). The room's countdown waits for them (room.bot_zone['waiting'], botzone.tick). 4 a side; with
    the player in the game one seat of the side stays his. -> the helpers' names."""
    from . import botzone, botlobby, botworld
    rows = {b[0]: b for b in await botzone.roster()}
    online = f.session is not None and f.session.state.get('player') is not None
    party = None
    if f.off or not online:
        from . import botoff
        cands = [c for c in botoff.kept_cids.get(f.owner, []) if c != f.cid and c in botworld.W.where]
    else:
        party = bots._parties.get(f.owner)
        from .botctl import _busy, _coming_back
        # a bot driving back from the last race (its 'back' errand) comes along again (user 2026-12-26 20:36: room 23
        # "called nobody; not ['Yasmi_gamer: follow', 'Procura_noob: follow']", 19 s after they had helped)
        cands = [b[0] for b in (party.bots if party else []) if b[0] != f.cid
                 and (party.modes.get(b[0]) or ('',))[0] in ('', 'stay', 'return')
                 and (not _busy(f.session, b[0]) or _coming_back(f.session, b[0]))]
    room_left = TEAM_SIDE - 1 - (1 if online else 0)
    z = room.bot_zone
    waiting = z.setdefault('waiting', set())
    z.setdefault('wait_max', time.monotonic() + TEAM_WAIT_MAX)
    went = []
    now = time.monotonic()
    skipped = []
    if party is not None:                               # why a party bot was not called (2026-12-16: none was)
        skipped += [f'{b[1]}: {party.modes.get(b[0]) or ("errand" if _busy(f.session, b[0]) else "follow")}'
                    for b in party.bots if b[0] != f.cid and b[0] not in cands]
    for c in cands:
        if len(went) >= room_left:
            break
        b = rows.get(c)
        leaving = botlobby.is_held(c) and botlobby.held[c].leaving and botworld.W.where.get(c) == 'dome'
        why = 'not a bot' if b is None else 'farming' if busy(c) else \
            'in the lobby' if botlobby.is_held(c) and not leaving \
            else f'zone {botzone.state_of(c)}' if botzone.state_of(c) is not None \
            else 'section' if not botzone.fits(room, b[2], b[3]) else None
        if why:
            skipped.append(f'{b[1] if b else c}: {why}')
            continue
        h = Farm(c, f.owner, f.session, -1, f.n)
        h.kind, h.world = 'race', False
        h.off = f.off or not online
        h.stop_after = True                             # one race, then back
        h.info.update(team=True, helper=True, join_room=room.id, section=z.get('section', ''), map=room.map_id)
        in_dome = h.off and botworld.W.where.get(c) == 'dome'
        if leaving:                                     # still in the lobby after its last race (botlobby.leave): back
            hl = botlobby.held[c]                       # to the Battle Zone from there (user 2026-12-27 18:57: room 40
            hl.leaving, hl.free_at, hl.to_exit = False, None, None   # "not ['Yasmi_gamer: in the lobby', ...]")
            in_dome = True
            if not h.off:
                h.info['lobby_online'] = True
                if party is not None:
                    party.modes[c] = ('farm', None)
        elif not h.off and f.info.get('lobby_online') and to_lobby_world(f.session, f.owner, c):
            in_dome = True                              # the player in the lobby: from his side, through the Dome
            h.info['lobby_online'] = True
            if party is not None:
                party.modes[c] = ('farm', None)
        if in_dome:                                     # in the lobby: seated now, the world drives it to the door
            if not await botzone.add_bot(room, b, 0):
                continue
            h.info.update(in_dome=True, room=room.id, phase='open')
            h.leg, h.t0, h.until = 'zone', now, now
            room.farm_hooks[c] = _result_hook(h)
        else:
            if h.off:                                   # a city driver of the world: out of it, from where it is
                got = botworld.take(c)
                h.pos = got[1] if got and got[0] == h.n else None
                botworld.W.where[c] = ('farm', h.n)
            else:
                h.n, h.pos = here(f.session, c)
            target = nearest(list(getattr(context.data, 'stations', {}).get(h.n, {}).values()), h.pos)
            drive_to(h, now, target[:3] if target else None)
            if party is not None:
                party.modes[c] = ('farm', None)
        farms[c] = h
        waiting.add(c)
        went.append(b[1])
    line = f'bot farm: team race room {room.id}: called {went or "nobody"}' + (f'; not {skipped}' if skipped else '')
    print(line, flush=True)
    if f.session is not None:
        f.session.log.note(line)
    if went:
        ensure_loop()
        from .botzone import say_room
        say_room(room, z['host'], 'Party, bora! ' + ', '.join(went) + ' vem comigo!', 0.5)
        if f.session is not None and online:
            from .botchat import say
            say(f.session, 'party', z['host'], f'Abri uma corrida de equipe (sala {room.id}). {", ".join(went)}, vem '
                f'pra Battle Zone! Comeca quando todo mundo chegar.')
    return went


TEAM_WAIT_MAX = 240.0   # s: a team race waits this long at most for the party's bots (then its countdown starts)


def _result_hook(h):
    def result(rank, n, i=h.info):
        i.setdefault('results', []).append((rank, n))
    return result


DOOR_WAIT_MAX = 120.0   # s: a race from the lobby opens its room at the Battle Zone's door, or after this long


def zone_wait(cid):
    """'room' for a race asked in the lobby while its bot drives to the Battle Zone's door (no room yet): botworld
    drives it there as for a room (botcity.zone_dome) and parks it at the door in sight; None otherwise."""
    f = farms.get(cid)
    if f is not None and f.kind == 'race' and f.leg == 'drive' and f.info.get('lobby_online') \
            and f.info.get('in_dome') and not f.info.get('room'):
        return 'room'
    return None


def door_wait(f, now):
    """True while a race from the lobby still drives to the Battle Zone's door (user 2026-12-26 19:27: "ele ja cria
    sala antes de chegar o carro na area do battel zone"): the room opens when it is there (DOOR_WAIT_MAX at most)."""
    if not (f.info.get('lobby_online') and f.info.get('in_dome')) or f.info.get('helper'):
        return False
    if now - f.t0 >= DOOR_WAIT_MAX or arrived(f.cid):
        return False
    f.until = now + 0.5
    return True


def arrived(cid):
    """A team race's bot is in the Battle Zone: a helper farm in the room ('zone'), a Dome bot inside its door."""
    from . import botworld
    f = farms.get(cid)
    if f is None:
        return True                                     # gone (stopped): nobody waits for it
    if f.info.get('in_dome'):
        d = botworld.W.dome.get(cid)
        return d is None or isinstance(d, tuple) or (d.zone and (d.inside_until is not None or (
            d.arrive_at is not None and d.place is not None and d.place[0] == 'battle zone')))   # in / at the door
    return f.leg == 'zone'


async def join_team_room(f, now):
    """A helper at the station: into its team room (side 0), or back when the room is gone / started."""
    from . import botzone, rooms
    i = f.info
    room = rooms.rooms.get(i.get('join_room'))
    b = next((x for x in await botzone.roster() if x[0] == f.cid), None)
    if room is None or room.state != rooms.WAIT or b is None or not await botzone.add_bot(room, b, 0):
        if room is not None:
            room.bot_zone.get('waiting', set()).discard(f.cid)
        return finish(f, 'Nao deu pra entrar na corrida de equipe, to voltando!')
    f.samples = []                                      # in the Battle Zone: not in the city
    room.farm_hooks[f.cid] = _result_hook(f)
    i.update(room=room.id, phase='open')
    f.leg, f.t0, f.until = 'zone', now, now


def leave_room(f):
    """A farm stopped: the bot out of its waiting room (a room with no player left closes)."""
    from . import botzone, rooms
    # not in a room / a race of the bots alone any more (user 2026-12-27 08:34: stopped during a race alone it stayed
    # 'racing' there, so the world did not draw it until that race's time was over)
    botzone.busy.pop(f.cid, None)
    room = rooms.rooms.get(f.info.get('room'))
    if room is None:
        return
    ai = next((a for a in room.ais if getattr(a, 'bot_cid', None) == f.cid), None)
    if ai is not None and room.state == rooms.WAIT:
        botzone.remove_bot(room, ai)
    getattr(room, 'farm_hooks', {}).pop(f.cid, None)
    if f.info.get('helper'):                            # a team race's helper: the room stays its host's
        return
    if not room.humans and room.state == rooms.WAIT:
        for a in list(room.ais):
            botzone.busy.pop(getattr(a, 'bot_cid', None), None)
        rooms.rooms.pop(room.id, None)
        rooms.lists_changed(room.channel)


# ---- city bots of the world doing deliveries too (user 2026-12-06 18:48: "algum dos bots na cidade pode fazer tambem e
# registra o tempo deles"): now and then a city bot (not in a party, not on a trip) takes a job of its city at its
# station, runs it WORLD_LAPS times (its times on the leaderboard) and drives on. At most [bots] city_delivery (6).

WORLD_LAPS = (2, 5)
WORLD_CHECK = 30.0
_next_world = 0.0


def world_count():
    return sum(1 for f in farms.values() if f.world)


async def world_step(f, now):
    from . import botworld
    if now < f.until:
        return
    if f.leg == 'run':
        try:
            await lap_done(f)
        except Exception:
            pass
    if (f.laps_left is not None and f.laps_left <= 0 and f.leg in ('back', 'pause')) or not next_leg(f, now):
        farms.pop(f.cid, None)                      # done: on as a city driver from its station
        row = job_row(f.job)
        got = job_places(row) if row else None
        x, y = (got[1][0][0], got[1][0][1]) if got else (0.0, 0.0)
        city = botworld.city_of(f.n)
        if city is not None:
            from .botcity import lane_spot
            spot = lane_spot(city, x, y, 0, 80, [], 0) or lane_spot(city, x, y, 0, 1e7, [], 0)
            botworld.place_city(f.cid, f.n, True, spot)


def world_pick(now):
    """Maybe one more city bot starts deliveries (every WORLD_CHECK s)."""
    global _next_world
    from . import botworld
    if now < _next_world:
        return None
    _next_world = now + WORLD_CHECK
    if world_count() >= int(botworld.setting('city_delivery', 6)):
        return None
    party = botworld.party_cids()
    by_city = {}
    for idx, n, *_ in jobs_list():
        by_city.setdefault(n, []).append(idx)
    cands = [(n, cid) for n in botworld.CITIES if n in by_city for cid, d in botworld.W.city.get(n, {}).items()
             if not isinstance(d, tuple) and not getattr(d, 'trip', None) and cid not in party and cid not in farms
             and cid not in botworld.W.home]           # (a player's kept bot works only on his orders)
    if not cands:
        return None
    n, cid = rnd.choice(cands)
    job = rnd.choice(by_city[n])
    got = job_places(job_row(job))
    if not got or route(n, got[1]) is None:
        return None
    del botworld.W.city[n][cid]
    f = farms[cid] = Farm(cid, None, None, job, n)
    f.laps_left = rnd.randint(*WORLD_LAPS)
    f.until = now + TRAVEL[0] + rnd.random() * (TRAVEL[1] - TRAVEL[0])
    botworld.W.where[cid] = ('farm', n)
    ensure_loop()
    return cid


def owner_online(cid):
    from .login import sessions
    return any(getattr(s.state.get('player'), 'char', None) is not None and s.state['player'].char.cid == cid
               for s in list(sessions.values()))


async def off_step(f, now):
    """A farm with the player out of the game (botoff): as a party's, no party, no player."""
    if f.kind != 'ta':
        try:
            await other_step(f, now)
        except Exception:
            pass
        return
    if now < f.until:
        return
    if f.leg == 'run':
        try:
            await lap_done(f)
        except Exception:
            pass
        if f.stop_after:
            return finish(f)
    if not next_leg(f, now):
        finish(f)


def world_positions(now):
    """{cid: (('city', n), x, y, z, rot, vx, vy, still)} of the world's delivery bots, for botworld's W.pos."""
    import math
    out = {}
    for cid, f in farms.items():
        if not f.world and not f.off:
            continue
        got = position(cid, f.n, now)
        if got:
            x, y, z, rot, sp = got
            h = heading(cid)
            h = rot if h is None else h
            out[cid] = (('city', f.n), x, y, z, rot, math.cos(h) * sp, math.sin(h) * sp, sp < 0.1)
    return out


async def loop():
    while True:
        await asyncio.sleep(TICK)
        try:
            await tick()
        except Exception:
            pass


def ensure_loop():
    global _task
    if _task is None or _task.done():
        try:
            _task = asyncio.get_running_loop().create_task(loop())
        except RuntimeError:
            _task = None
