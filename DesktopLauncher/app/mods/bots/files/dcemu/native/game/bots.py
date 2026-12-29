"""Bots: simulated drivers, step 1 (the profiles and their crews), off by default.

The idea comes from the Enhanced Rice offline server (Rice/Server/Packets/Game/Bots.cs and res/bots.default.json, by the
same user): a crowd of drivers with a name, level, car, paint, face and personality, some of them in crews. Here a bot
is an ordinary character row, so everything that reads characters and crews (crew windows, member lists, rankings,
the friend search, another player's info) sees it without changes:

- each bot has an account of its own, MEMBERID '_bot<n>' (no MEUSERMT row, so nobody can log in with it; one account
  per bot, because a crew allows one character per account: crews.ACCOUNT_TEAM_SQL);
- the character is made as lobby.create_in_db makes one (its first car by pc_skid_createcar), then gets the profile's
  level (NEXP at the start of that level), some Mito and a car grade that fits the level;
- the crews of dcemu/data/bots.json are made as crews.create does (master = the bot of the highest level), the other
  members join with rank 3.

Made and removed by `python -m tools.bots create | delete | list` (the server may be running: bots are never online).
emulator.ini [bots] enabled = 1 turns on what bots do in the game; so far:
- a crew whose master is a bot answers a join request at once (yes when the applicant has the crew's min_level, else
  no), since that master is never online to approve it (crews.apply);
- a bot accepts a friend request at once (social.friend_add: both rows 'F', then to the asker the 0xef answer and
  0xe1 UpdateFriend that social.friend_answer sends when a player says yes); a request left waiting from before is
  accepted when the asker opens the friend list (social.friend_list).

- party (as the Rice bots, BotSocial.cs): a bot that is your friend or in your crew shows in the friend list as in the
  city with a serial of its own (0x7000 + cid % 0xfff, out of the sessions' range), so the client's Party button works.
  0xe4 PartyPreCheck on a bot -> 0xe5 with that serial (party -1); 0xf0 PartyInvite to it -> the bot says yes (always for
  a friend or crew mate, else by its personality: calado 30 %, competitivo 50 %, others 75 %; refused: 0xf1 + a text)
  and joins a party of bots kept per player (BotParty, at most 3 bots): 0xf3 PartyJoinResult with the player first.
  0xf5 PartyBanish of a bot's serial removes it; the last one gone, 0xf4 dissolves it. The client sends 0xf4 PartyLeave
  when it changes area: the bot party is sent again 1.5 s later (Rice OnAreaJoin), so to break it up banish the bots.
  A bot party is ours only: the party features of the server (party patrol, the virtual HUV, the Undercity) still see
  the player alone, and a real party (social.join) replaces it.

- chat: botchat.py (party, general and crew chat; a bot answering its own party call joins through join_party).

Not done yet (next steps, from the Rice bots): race invitations, the auction, bots driving in the city (party bots
following the player).
"""
import json
import os
import random
import struct

from .. import context

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data', 'bots.json')
MEMBER_PREFIX = '_bot'
BOT_SQL = "SELECT CID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%' AND STATE='P'"
_cids = None


def enabled():
    return bool(getattr(context, 'bots_enabled', False))


def load():
    with open(DATA, encoding='utf-8') as f:
        return json.load(f)


async def bot_cids(refresh=False):
    """The CIDs of every bot character (cached: they only change through tools.bots)."""
    global _cids
    if _cids is None or refresh:
        db = context.db
        _cids = {int(r[0]) for r in await db.rows(BOT_SQL, (db.server_id,))}
    return _cids


async def is_bot(cid):
    return int(cid or 0) in await bot_cids()


def grade_for(level):
    """The car grade (V1-V9) a bot of that level drives: V1 below 10, then one grade per 11 levels."""
    return max(1, min(9, 1 + max(0, level - 1) // 11))


MITO_A_LEVEL = 1000


def mito_for(level, rnd=None):
    """A world bot's Mito to start with: 1.000 a level (user 2026-12-13: "Nivel 1: 1.000, nivel 10: 10.000, nivel 25:
    25.000. E assim por diante"; before: level^2 x 150 + up to 20.000)."""
    return int(max(1, int(level)) * MITO_A_LEVEL)


def usable_car(car, level, rnd):
    """The profile's car when this client has it (VehicleList: PlayerCar, Support 1; the 2016 client crashed on a car
    it lacks, rooms.pick_ai), else a sellable one."""
    vl = context.data.vehicles

    def ok(v):
        return v.get('Desc') == 'PlayerCar' and v.get('Support', '1') == '1'
    if ok(vl.get(car, {})) and vl[car].get('Sellable') == '1' and car not in BOT_UNSAFE_CARS:   # (odd_cars)
        return car
    cars = sorted(k for k, v in vl.items() if ok(v) and v.get('Sellable') == '1' and k not in BOT_UNSAFE_CARS)
    return rnd.choice(cars) if cars else car


def shop_grade(car_type):
    """The V the dealership sells the car at: VehicleList "Lvl" (the class the launcher's Rice Enhanced dealership mod
    writes: Rice's ST / BT cars are V9 cars), when that grade has a VehicleUpgrade row; else cars.start_grade."""
    t = context.data
    lvl = str((t.vehicles.get(car_type) or {}).get('Lvl') or '')
    if lvl.isdigit() and 1 <= int(lvl) <= 9 and t.upgrade.get((car_type, int(lvl))):
        return int(lvl)
    from .cars import start_grade
    return start_grade(car_type)


# Cars the 2016 client crashed on when a bot drove them (GameLog "GetVehicleInfo - wrong id: 5009" / "carmodel fail
# 5009" right after the bot's info): 324 Porsche 918 Spyder (ReiDoRespawn, 2026-12-16 08:02, 08:30 and 20:34 in the
# Dome) and 32 SS / GM Daewoo Tosca (David, the Dome crashes of 2026-12-10 / 11). The PC's VehicleList (the launcher's
# dealership mod) sells them, so "on sale" is not enough: the bots never take these (shop_list, usable_car, botshop's
# garage) and odd_cars swaps them for a world bot.
BOT_UNSAFE_CARS = {32, 324}

# The game's avatar codes are 0..7: the client draws the character as VehicleList model 5001 + code (ph001..ph008 =
# 5001..5008; the player's AVATAR 0 is portrait 01). bots.json gave ten bots avatar 8 (ReiDoRespawn, SaboFrancis, ...):
# the client loads model 5009, which is not there ("GetVehicleInfo - wrong id: 5009", "carmodel fail 5009") and
# crashes on that bot's info (0x329 @0x96). Every 5009 crash with a known last info was one of them: ReiDoRespawn
# 2026-12-16 08:02 / 08:30 / 20:34 (blamed on its car 324), SaboFrancis 2026-12-26 20:39, 12-27 23:20 (blamed on
# spoiler 27) and 12-28 18:41 (spoiler 27 already gone; user: "Travou").
AVATAR_CODES = 8


def avatar_code(a):
    """A valid avatar code (0..7) for a bot's stored or profile avatar."""
    a = int(a or 0)
    return a if 0 <= a < AVATAR_CODES else a % AVATAR_CODES


async def fix_avatars(log=print):
    """At every start: bots with an avatar code the client has no model for (8, from bots.json) get AVATAR % 8."""
    db = context.db
    n = await db.execute("UPDATE SKID_CHARACTER_TB SET AVATAR=MOD(AVATAR, %s) WHERE SERVERID=%s"
                         " AND MEMBERID LIKE '\\_bot%%' AND AVATAR >= %s", (AVATAR_CODES, db.server_id, AVATAR_CODES))
    if n:
        log(f'bots: {n} bots had an avatar the client cannot draw (8): now {AVATAR_CODES} -> 0')
    return n or 0


def shop_list():
    """{car type: required level} of the dealership's cars (VehicleList PlayerCar, Support 1, Sellable 1: the 353 of
    the 2016 tables with openDC's cars on sale, every one with a model in vehicles.agt; the list the Rice Enhanced
    dealership mod writes). The level is the one of the V the shop sells it at (shop_grade: its VehicleUpgrade row's
    "Req Level"), not only VehicleList "Req Level": Rice's V9 ST / BT cars have 1 there and 80 at V9 (user 2026-12-12:
    "nada de um carro que e v9 mas algum bot pega ele v1 e utiliza sendo nivel 5")."""
    t = context.data
    out = {}
    for k, v in t.vehicles.items():
        if v.get('Desc') == 'PlayerCar' and v.get('Support', '1') == '1' and v.get('Sellable') == '1' \
                and k not in BOT_UNSAFE_CARS:
            req = v.get('Req Level', '1')
            req = int(req) if req.isdigit() else 1
            up = t.upgrade.get((k, shop_grade(k))) or {}
            out[k] = max(req, int(up.get('req_level') or 0))
    return out


def shop_assign(bots_, cars, seed=11):
    """{bot cid: car type}: every bot a dealership car it may drive (required level <= its level), different cars
    while there are enough, rather ones of its level range (required level >= its level - 30). bots_: [(cid, level)]."""
    rnd = random.Random(seed)
    used, out = set(), {}
    for cid, level in sorted(bots_, key=lambda b: (b[1], b[0])):
        ok = [c for c, req in sorted(cars.items()) if req <= level]
        if not ok:
            continue
        near = [c for c in ok if cars[c] >= min(level, 80) - 30] or ok
        fresh = [c for c in near if c not in used] or [c for c in ok if c not in used] or near
        car = rnd.choice(fresh)
        used.add(car)
        out[cid] = car
    return out


async def shop_cars(log=print):
    """[bots] shop_cars = 1 (user 2026-12-06: "os bots pode usar os carros da loja"; off since 2026-12-12, run once more
    by botmake's fix 'shop-cars-rice'): each world bot's current car becomes the dealership car shop_assign gives it, at
    the V the dealership sells it (shop_grade; its level from shop_list), only rows that differ are written; not a bot
    a player made, has as a friend (2026-12-09) or keeps in his party ("Ativado"). Bots are never online. -> the number
    of cars changed."""
    cars = shop_list()
    if not cars:
        return 0
    db = context.db
    # not the bots that are a player's: the ones he made (botmake) and his bot friends keep the car they have (user
    # 2026-12-09: "meu bot fica trocando de carro sendo que nao tem esse carro, ja aconteceu pela 6a vez": the made
    # bot David went Drifter -> Ironia -> Kicker, one dealership car per start, as his level and the bot list changed;
    # a car given to a bot in the garage was rewritten too)
    rows = await db.rows("SELECT a.CID, a.NLEVEL, a.CURCAR, k.CARTYPE, k.NUPGRADE FROM SKID_CHARACTER_TB a"
                         " JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                         " WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'"
                         " AND NOT EXISTS (SELECT 1 FROM SKID_FRIEND_TB f JOIN SKID_CHARACTER_TB p ON p.SERVERID=f.SERVERID"
                         "  AND p.CID=f.CID AND p.MEMBERID NOT LIKE '%%\\_bot%%'"
                         "  WHERE f.SERVERID=a.SERVERID AND f.FCID=a.CID AND f.FSTATE='F')", (db.server_id,))
    try:
        from .botmake import all_made
        made = set(await all_made())
        rows = [r for r in rows if int(r[0]) not in made]
    except Exception:
        pass
    try:                                        # the bots kept in a player's party ("Ativado")
        kept = {str(r[0]).upper() for r in await db.rows("SELECT BOTNAME FROM SKID_BOTPARTY_TB WHERE SERVERID=%s",
                                                          (db.server_id,))}
        names = {int(r[0]): str(r[1]).upper() for r in await db.rows(
            "SELECT CID, CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%'", (db.server_id,))}
        rows = [r for r in rows if names.get(int(r[0])) not in kept]
    except Exception:
        pass
    want = shop_assign([(int(r[0]), int(r[1] or 1)) for r in rows], cars)
    changed = 0
    for cid, level, car_id, car_type, grade in rows:
        new = want.get(int(cid))
        if new is None:
            continue
        g = shop_grade(new)
        if int(car_type or 0) == new and int(grade or 1) == g:
            continue
        cap = context.data.mitron_capacity(new, g) or context.data.mitron_capacity(new) or 0
        await db.execute("UPDATE SKID_CAR_TB SET CARTYPE=%s, NUPGRADE=%s, MITRON=%s WHERE SERVERID=%s AND CID=%s"
                         " AND CARID=%s", (new, g, cap, db.server_id, int(cid), int(car_id)))
        changed += 1
    if changed:
        log(f'bots: {changed} of {len(rows)} bots drive a dealership car now ({len(set(want.values()))} different, '
            f'{len(cars)} on sale)')
    return changed


async def odd_cars(log=print):
    """At every start: a bot that is not a player's own (botmake: made by him) and drives a car the dealership does not
    sell (shop_list: e.g. car 324 Porsche 918 Spyder, a GOTCHA car, Sellable 50) gets a dealership car in its place
    (shop_assign, at its shop V), as shop_cars did. The 2016 client crashed twice right after the info (0x329) of the
    one bot drawn in car 324, ReiDoRespawn (user 2026-12-16 08:04 / 08:30; GameLog "GetVehicleInfo - wrong id: 5009",
    "carmodel fail 5009"); usable_car had let its profile car through (Support 1). -> the number of cars changed."""
    cars = shop_list()
    if not cars:
        return 0
    db = context.db
    rows = await db.rows("SELECT a.CID, a.NLEVEL, a.CURCAR, k.CARTYPE, a.CNAME FROM SKID_CHARACTER_TB a"
                         " JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                         " WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'", (db.server_id,))
    rows = [r for r in rows if int(r[3] or 0) not in cars]     # (BOT_UNSAFE_CARS are never in it)
    if not rows:
        return 0
    try:
        from .botmake import all_made
        made = set(await all_made())
        rows = [r for r in rows if int(r[0]) not in made]
    except Exception:
        pass
    want = shop_assign([(int(r[0]), int(r[1] or 1)) for r in rows], cars, seed=23)
    changed = 0
    for cid, level, car_id, car_type, name in rows:
        new = want.get(int(cid))
        if new is None:
            continue
        g = shop_grade(new)
        cap = context.data.mitron_capacity(new, g) or context.data.mitron_capacity(new) or 0
        await db.execute("UPDATE SKID_CAR_TB SET CARTYPE=%s, NUPGRADE=%s, MITRON=%s WHERE SERVERID=%s AND CID=%s"
                         " AND CARID=%s", (new, g, cap, db.server_id, int(cid), int(car_id)))
        log(f'bots: {name} drove car {int(car_type or 0)}, not sold at the dealership: car {new} V{g} now')
        changed += 1
    return changed


def _create_bot(cur, sid, n, b, car, grade, capacity, mito, exp):
    from ..lobby import create_in_db
    cid, car_id = create_in_db(cur, sid, b['name'], avatar_code(b.get('avatar', 1)), f'{MEMBER_PREFIX}{n}', car,
                               int(b.get('color', 0x01000002)), capacity, False, 0)
    cur.execute("UPDATE SKID_CHARACTER_TB SET NLEVEL=%s, NEXP=%s, GOLD=%s WHERE SERVERID=%s AND CID=%s",
                (b['level'], exp, mito, sid, cid))
    cur.execute("UPDATE SKID_CAR_TB SET NUPGRADE=%s WHERE SERVERID=%s AND CID=%s AND CARID=%s", (grade, sid, cid, car_id))
    return cid


async def create_all(log=print, seed=1):
    """Every bot of bots.json that does not exist yet, then the crews. -> (bots made, crews made)."""
    from ..lobby import name_free
    from . import crews
    data, db, rnd = load(), context.db, random.Random(seed)
    sid = db.server_id
    taken = {int(str(r[0])[len(MEMBER_PREFIX):]) for r in await db.rows(
        "SELECT MEMBERID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%'", (sid,))
        if str(r[0])[len(MEMBER_PREFIX):].isdigit()}
    n, made, cids = max(taken, default=0), 0, {}
    for b in data['bots']:
        r = await db.row("SELECT CID, MEMBERID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE='P'",
                         (sid, b['name']))
        if r:
            if str(r[1]).startswith(MEMBER_PREFIX):
                cids[b['name']] = int(r[0])
            else:
                log(f"{b['name']}: the name belongs to a player, skipped")
            continue
        if not await name_free(b['name']):
            log(f"{b['name']}: name not free, skipped")
            continue
        level = max(1, min(int(b['level']), 100))
        car = usable_car(int(b['car']), level, rnd)
        grade = grade_for(level)
        capacity = context.data.mitron_capacity(car, grade) or context.data.mitron_capacity(car) or 0
        exp = context.data.exp_bounds(level)[0] if context.data.level_exp else 0
        n += 1
        cid = await db.transaction(lambda cur, n=n, b=b: _create_bot(cur, sid, n, dict(b, level=level), car, grade,
                                                                       capacity, mito_for(level, rnd), exp))
        cids[b['name']] = cid
        made += 1
        log(f"{b['name']}: level {level}, car {car} V{grade} (cid {cid})")
    crews_made = 0
    for c in data.get('crews', []):
        members = sorted(((b['level'], b['name']) for b in data['bots'] if b.get('crew') == c['name'] and b['name'] in cids),
                         reverse=True)
        if not members:
            continue
        t = await crews.team_by_name(c['name'])
        if not t:
            master = members[0][1]
            r = await db.row(crews.CREATE_SQL, (sid, max(int(c.get('mark', 1)), 1), c['name'], c['name'], c.get('desc', '')[:80],
                                                cids[master], master, '', ''))
            tid = int(r[0])
            await crews.save_char(cids[master], tid, crews.MASTER, joined=1)
            crews_made += 1
            log(f"crew {c['name']}: made, master {master}")
        else:
            tid = t['tid']
        for _, name in members:
            r = await db.row("SELECT TEAMID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (sid, cids[name]))
            if r and int(r[0] or -1) <= 0:
                await crews.save_char(cids[name], tid, crews.MEMBER, joined=1)
        await crews.recount(tid)
    await bot_cids(refresh=True)
    return made, crews_made


async def delete_all(log=print):
    """Every bot character goes (as lobby.delete_char: STATE 'D', MEMBERID '$' + member) and every crew whose master
    was a bot, its other members (players too) leaving it. -> (bots, crews)."""
    from . import crews
    db = context.db
    sid = db.server_id
    cids = await bot_cids(refresh=True)
    n_crews = 0
    for r in await db.rows("SELECT TID, TEAMNAME, CID FROM SKID_TEAM_TB WHERE SERVERID=%s", (sid,)):
        if int(r[2] or 0) in cids:
            await db.execute("UPDATE SKID_CHARACTER_TB SET TEAMID=-1, TEAMRANK=-1 WHERE SERVERID=%s AND TEAMID=%s", (sid, r[0]))
            await db.execute("DELETE FROM SKID_TEAM_TB WHERE SERVERID=%s AND TID=%s", (sid, r[0]))
            n_crews += 1
            log(f'crew {r[1]}: deleted')
    for r in await db.rows("SELECT DISTINCT TEAMID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%'"
                           " AND STATE='P' AND TEAMID>0", (sid,)):
        await db.execute("UPDATE SKID_CHARACTER_TB SET TEAMID=-1, TEAMRANK=-1 WHERE SERVERID=%s AND TEAMID=%s"
                         " AND MEMBERID LIKE '\\_bot%%'", (sid, r[0]))
        await crews.recount(int(r[0]))
    await db.execute("UPDATE SKID_CHARACTER_TB SET MEMBERID='$' || MEMBERID, STATE='D', DELDATE=GETUTCDATE()"
                     " WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%' AND STATE='P'", (sid,))
    log(f'{len(cids)} bots deleted')
    await bot_cids(refresh=True)
    return len(cids), n_crews


async def listing():
    db = context.db
    return [(int(r[0]), str(r[1]), int(r[2] or 0), str(r[3] or '')) for r in await db.rows(
        "SELECT a.CID, a.CNAME, a.NLEVEL, t.TEAMNAME FROM SKID_CHARACTER_TB a LEFT JOIN SKID_TEAM_TB t"
        " ON t.SERVERID=a.SERVERID AND t.TID=a.TEAMID WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'"
        " ORDER BY a.NLEVEL DESC, a.CNAME", (db.server_id,))]


def min_level(crew_name):
    try:
        return next((int(c.get('min_level', 1)) for c in load().get('crews', []) if c['name'].lower() == crew_name.lower()), 1)
    except (OSError, ValueError):
        return 1


async def answer_apply(session, p, t):
    """crews.apply: a join request to a crew whose master is a bot. The bot answers at once: yes (the applicant joins
    as the 2008 server's approve does, 0x34f + notice 4) when the applicant has the crew's min_level, else no (0x36c,
    as a master's refusal). -> True when handled."""
    from . import crews
    from .login import send
    from ...wire import Frame
    if not enabled() or not t or not await is_bot(t['master']):
        return False
    c = p.char
    need = min_level(t['name'])
    if c.level < need:
        session.log.note(f'crew apply to {t["name"]!r}: the bot master refused (level {c.level} < {need})')
        send(session, crews.reject_frame(t['master_name'], c.cid, t))
        return True
    await crews.save_char(c.cid, t['tid'], crews.MEMBER, joined=1)
    await crews.recount(t['tid'])
    t = await crews.team(t['tid'])
    crews.set_char(p, t, crews.MEMBER)
    for x in crews.crew_sessions(t['tid']):
        x.state['crew'] = t
    send(session, Frame(0x34f, struct.pack('<i', 1) + crews.info_bytes(t) + struct.pack('<H', crews.age(session))))
    crews.notify(t['tid'], t['name'], 4, c.name, crews.MEMBER, skip=session)
    session.log.note(f'crew {t["name"]!r}: {c.name} joined (the bot master accepted)')
    return True


async def friend_refusal(c, fcid, name, level):
    """A friend request to a bot of a higher level than the runner: refused (user 2026-12-08: "para adicionar outros
    bots de amigo, somente se corredor for do mesmo nivel ou maior do que o bot"). The bots the runner made himself
    (botmake) always come. -> the text for the player, or None."""
    if not enabled() or not await is_bot(fcid) or int(level) <= int(c.level):
        return None
    from . import botmake
    if await botmake.owner_of(fcid) == c.cid:
        return None
    return f'{name} e nivel {level}: so aceita amizade de corredores do nivel {level} ou mais (voce e nivel {c.level}).'


async def answer_friend(session, c, fcid, name, level, city):
    """social.friend_add: a friend request to a bot is accepted at once. -> True when the friend was a bot."""
    from .login import send
    from .records import name_bytes
    from .social import UPDATE_SQL, friend_record
    from ...wire import Frame
    if not enabled() or not await is_bot(fcid):
        return False
    db = context.db
    await db.execute(UPDATE_SQL, ('F', db.server_id, c.cid, fcid))
    await db.execute(UPDATE_SQL, ('F', db.server_id, fcid, c.cid))
    send(session, Frame(0xe1, friend_record(fcid, list_name(name), level, city, 'F', None)))
    send(session, Frame(0xef, struct.pack('<qh', fcid, 1) + name_bytes(name)))
    session.log.note(f'friend request {c.name!r} -> {name!r}: the bot accepted')
    return True


async def accept_pending(cid):
    """Requests to bots still waiting ('R' from the player, 'C' on the bot's side): both become friends."""
    if not enabled():
        return
    db = context.db
    bots = await bot_cids()
    for (fcid,) in await db.rows("SELECT FCID FROM SKID_FRIEND_TB WHERE SERVERID=%s AND CID=%s AND FSTATE='R'", (db.server_id, cid)):
        if int(fcid) in bots:
            await db.execute("UPDATE SKID_FRIEND_TB SET FSTATE='F' WHERE SERVERID=%s AND ((CID=%s AND FCID=%s) OR (CID=%s AND FCID=%s))",
                             (db.server_id, cid, int(fcid), int(fcid), cid))


# ---- party (BotSocial.cs): a party of bots per player, in memory ----------------------------------------------------

PARTY_MAX = 3                      # bots in one party (the player + 3, the client's party of 4)
SERIAL_BASE = 0x7000
_parties = {}                      # player cid -> BotParty
_party_ids = iter(range(0x40000000, 0x7fffffff))


class BotParty:
    def __init__(self):
        self.id = next(_party_ids)
        self.bots = []             # [(cid, name, avatar, level, grade)]
        self.modes = {}            # cid -> ('stay', area) | 'return' (botctl mode: the overlay's Seguir menu)
        self.status = {}           # cid -> the overlay's line (botcity: a car errand's step, 'Parado')
        self.swap_req = set()      # cids told to change car (botctl swap): the errand even for the same model
        self.formation = 'padrao'  # botcity.FORMATIONS: where the bots stop around the player (botctl formation)


def serial_of(cid):
    return SERIAL_BASE + (int(cid) % 0xfff)


async def bot_by_serial(serial):
    for cid in await bot_cids():
        if serial_of(cid) == serial:
            return cid
    return None


async def bot_row(cid=None, name=None):
    """(cid, name, avatar, level, car grade, team id) of a bot, or None."""
    db = context.db
    where, arg = ('a.CID=%s', cid) if cid is not None else ('a.UCNAME=UPPER(%s)', name)
    r = await db.row("SELECT a.CID, a.CNAME, a.AVATAR, a.NLEVEL, k.NUPGRADE, a.TEAMID FROM SKID_CHARACTER_TB a"
                     " LEFT JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                     f" WHERE a.SERVERID=%s AND {where} AND a.STATE='P'", (db.server_id, arg))
    if not r or int(r[0]) not in await bot_cids():
        return None
    return int(r[0]), str(r[1]), avatar_code(1 if r[2] is None else r[2]), int(r[3] or 1), int(r[4] or 1), int(r[5] or -1)


async def player_info_bot(serial):
    """misc.player_info_req: (XiPlayerInfo 0xd8, 0x326 nameplate frame) of the bot with this serial (botcity.py shows
    bots as other players' cars), or None. Name, serial, age (botcity.car_age: the same as in its car's moves), cid, level, crew
    (id, mark, name; crew level 0), drift shop looks (botcity.bot_visuals), avatar @0x96 (misc.player_info's layout); the nameplate
    licenses: its mounted ones (botlic, 2026-12-14; slot 1 never empty, Rookie at least: Rice, without one the minimap
    logged "idx error -7000")."""
    from ...wire import Frame
    from .records import wstr
    cid = await bot_by_serial(serial)
    b = await bot_row(cid=cid) if cid is not None else None
    if b is None:
        return None
    cid, name, avatar, level, _, tid = b
    db = context.db
    r = await db.row("SELECT k.CARTYPE FROM SKID_CHARACTER_TB a JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID"
                     " AND k.CARID=a.CURCAR WHERE a.SERVERID=%s AND a.CID=%s", (db.server_id, cid))
    from .botcity import bot_visuals
    from .botlooks import visual_block
    # its drift items in the database (botlooks: the same the launcher shows), else the generated looks
    visual = await visual_block(cid) or bot_visuals(cid, int(r[0]) if r and r[0] else 0, level)
    mark, tname = -1, ''
    if tid > 0:
        from . import crews
        t = await crews.team(tid)
        if t:
            mark, tname = t['mark'], t['name']
    from .botcity import car_age
    out = (wstr(name, 26) + struct.pack('<HHqHI', serial, car_age(), cid, level, 0)
           + struct.pack('<qq', tid if tid > 0 else -1, mark if tid > 0 else -1) + wstr(tname, 28) + struct.pack('<H', 0)
           + visual)
    out = bytearray(out.ljust(0xd8, b'\0'))
    struct.pack_into('<H', out, 0x96, avatar_code(avatar))
    try:                                            # its mounted licenses (botlic; slot 1 never empty: the race ladder)
        from .botlic import licenses_of
        mount = list((await licenses_of(cid))[1])[:3]
        if not mount or not mount[0]:
            mount = [7000] + mount[1:3]
    except Exception:
        mount = [7000, 0, 0]
    mount = (mount + [0, 0, 0])[:3]
    return bytes(out), Frame(0x326, struct.pack('<H3H', serial, *mount))


async def reachable(c, cid):
    """A bot the player can call into a party: a friend ('F') or a crew mate."""
    db = context.db
    if await db.row("SELECT 1 FROM SKID_FRIEND_TB WHERE SERVERID=%s AND CID=%s AND FCID=%s AND FSTATE='F'", (db.server_id, c.cid, cid)):
        return True
    r = await db.row("SELECT TEAMID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
    return bool(r and c.team_id > 0 and int(r[0] or -1) == c.team_id)


BOT_TAG = '[bot] '              # before a bot's name in the friend list only (user 2026-12-06)


def list_name(name):
    """A bot's name as the friend list shows it ("[bot] Daisuke"; XiStrFriend name wchar[21]: 20 characters)."""
    return (BOT_TAG + name)[:20]


def untag(name):
    """A name the client sends back from the friend list (Remove, Whisper, Party, profile, message): without the tag."""
    return name[len(BOT_TAG):] if name and name.startswith(BOT_TAG) else name


def friend_record_bot(cid, name, level, grade, state):
    """XiStrFriend of a bot shown as in the city (place kind 1) with its serial (social.friend_record's layout); its
    name with BOT_TAG in front (list_name)."""
    from .records import name_bytes
    return (name_bytes(list_name(name)) + bytes(0x1a) + struct.pack('<qqqi', cid, -1, -1, ord(state)) + struct.pack('<BBHI', 1, 0, 0, 0)
            + struct.pack('<HHI', level or 1, grade or 0, serial_of(cid)))


def member_info_bot(b):
    from .records import name_bytes
    cid, name, avatar, level, grade = b[:5]
    return struct.pack('<q', cid) + name_bytes(name) + struct.pack('<HHI', avatar_code(avatar), level, grade)


def party_frame(session, party):
    from .records import wstr
    from .social import member_info
    from ...wire import Frame
    c = session.state['player'].char
    units = struct.pack('<I', session.state.get('serial', 0)) + member_info(session)
    units += b''.join(struct.pack('<I', serial_of(b[0])) + member_info_bot(b) for b in party.bots)
    return Frame(0xf3, struct.pack('<Ii', 1, party.id) + wstr(f"{c.name}'s party", 60)
                 + struct.pack('<I', 1 + len(party.bots)) + units)


def party_of(session):
    p = session.state.get('player')
    return _parties.get(p.char.cid) if p else None


async def precheck(session, name, serial):
    """social.party_precheck: 0xe4 on a bot -> 0xe5 (bot serial, cid, name, party -1). -> True when it was a bot."""
    from .login import send
    from .records import name_bytes
    from ...wire import Frame
    if not enabled():
        return False
    b = await bot_row(name=name) if name.strip() else None
    if b is None and not name.strip():
        cid = await bot_by_serial(serial)
        b = await bot_row(cid=cid) if cid else None
    if b is None:
        return False
    send(session, Frame(0xe5, struct.pack('<Iq', serial_of(b[0]), b[0]) + name_bytes(b[1]) + struct.pack('<i', -1) + bytes(60)))
    return True


async def invite(session, serial, ticket, rnd=random):
    """social 0xf0 PartyInvite to a bot's serial. -> True when it was a bot."""
    from .login import send
    from .social import party_of as real_party
    from .. import admin
    from ...wire import Frame
    if not enabled() or serial < SERIAL_BASE:
        return False
    cid = await bot_by_serial(serial)
    if cid is None:
        return False
    b = await bot_row(cid=cid)
    c = session.state['player'].char
    why = None
    party = party_of(session)
    if real_party(session):
        why = 'You are in a party with other players: leave it first to call bots.'
    elif party and any(x[0] == cid for x in party.bots):
        why = f'{b[1]} is already in your party.'
    elif party and len(party.bots) >= PARTY_MAX:
        why = f'Your party is full ({PARTY_MAX} bots at most).'
    else:
        close = await reachable(c, cid)
        pers = next((x.get('personality', '') for x in load()['bots'] if x['name'].lower() == b[1].lower()), '')
        chance = 1.0 if close else {'calado': 0.3, 'competitivo': 0.5}.get(pers, 0.75)
        if rnd.random() > chance:
            why = f'{b[1]} turned the invitation down.' + ('' if close else ' (Friends always accept: add the bot as a friend.)')
    if why:
        session.log.note(f'party invitation to the bot {b[1]!r}: {why}')
        send(session, Frame(0xf1, struct.pack('<II', serial, ticket) + member_info_bot(b) + bytes(200)))
        admin.message(session, why)
        return True
    if not party:
        party = _parties[c.cid] = BotParty()
    party.bots.append(b[:5])
    session.log.note(f'party: the bot {b[1]!r} joined ({len(party.bots)} bots)')
    send(session, party_frame(session, party))
    from . import botchat
    botchat.greet(session, b[1])
    return True


async def join_party(session, cid):
    """botchat: a bot whose party call the player answered joins the bot party. -> None, or why not (a chat line)."""
    from .login import send
    from .social import party_of as real_party
    b = await bot_row(cid=cid)
    if b is None:
        return 'Ih, deu ruim aqui. Fica pra proxima!'
    if real_party(session):
        return 'Voce ja esta numa party com outros jogadores. Sai dela e me chama!'
    c = session.state['player'].char
    party = party_of(session)
    if party and any(x[0] == cid for x in party.bots):
        return 'Ja to na sua party!'
    if party and len(party.bots) >= PARTY_MAX:
        return 'Sua party ta cheia. Fica pra proxima!'
    if not party:
        party = _parties[c.cid] = BotParty()
    party.bots.append(b[:5])
    session.log.note(f'party: the bot {b[1]!r} joined (answered its call; {len(party.bots)} bots)')
    send(session, party_frame(session, party))
    return None


async def banish(session, serial):
    """social 0xf5 PartyBanish of a bot's serial. -> True when it was a bot of the player's party."""
    from .login import send
    from ...wire import Frame
    party = party_of(session)
    if not party:
        return False
    b = next((x for x in party.bots if serial_of(x[0]) == serial), None)
    if not b:
        return False
    party.bots.remove(b)
    send(session, Frame(0xf5, struct.pack('<I', serial)))
    if party.bots:
        send(session, party_frame(session, party))
    else:
        drop_party(session)
        send(session, Frame(0xf4, struct.pack('<I', session.state.get('serial', 0))))
    return True


# ---- the party kept on (the launcher's bot window "Ativado", user 2026-12-07): the bots marked there join the
# player's bot party as soon as he is in the game, so the Simular finds them. Saved with the character, by the bots'
# names (SKID_BOTPARTY_TB, one row a slot): the launcher's character export carries it, and on another install the
# bots of the same names come with the imported character ("vai o bot (no maximo 3) com corredor").
PARTY_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTPARTY_TB(SERVERID numeric(18,0) NOT NULL, CID numeric(18,0) NOT NULL,
 SLOT int NOT NULL, BOTNAME varchar(32) NOT NULL, PRIMARY KEY(SERVERID,CID,SLOT))"""


async def kept_party(cid):
    """The names of the bots the player marked "Ativado" (at most PARTY_MAX), in their order."""
    db = context.db
    await db.execute(PARTY_SQL)
    rows = await db.rows('SELECT BOTNAME FROM SKID_BOTPARTY_TB WHERE SERVERID=%s AND CID=%s ORDER BY SLOT', (db.server_id, cid))
    return [str(r[0]) for r in rows][:PARTY_MAX]


async def keep_party(cid, names):
    db = context.db
    await db.execute(PARTY_SQL)
    names = [n for n in names if n][:PARTY_MAX]

    def write(cur):
        cur.execute('DELETE FROM SKID_BOTPARTY_TB WHERE SERVERID=%s AND CID=%s', (db.server_id, cid))
        for k, n in enumerate(names):
            cur.execute('INSERT INTO SKID_BOTPARTY_TB(SERVERID,CID,SLOT,BOTNAME) VALUES(%s,%s,%s,%s)', (db.server_id, cid, k, n))
    await db.transaction(write)
    try:                                        # whose bots they are (botstats: their points wait for him)
        from . import botstats
        await botstats.load_owned()
    except Exception:
        pass
    return names


def in_other_party(bot, owner):
    """The cid of another runner in the game whose bot party has this bot, or None (a bot is in one party at a time:
    the runner who came into the game first keeps it; user 2026-12-28 17:39: "e se tiver outro corredor online? pode
    ter conflitos com bots?")."""
    online = online_owners()
    for k, party in list(_parties.items()):
        if k != owner and k in online and any(x[0] == bot for x in party.bots):
            return k
    return None


async def auto_party(session):
    """The player is in the game (social, once per game connection) or changed his list in the launcher: the bots he
    marked "Ativado" join his bot party (no invitation; not with a party of players). -> the names that joined."""
    from .login import send
    from .social import party_of as real_party
    p = session.state.get('player')
    if not enabled() or p is None or real_party(session):
        return []
    want = await kept_party(p.char.cid)
    if not want:
        return []
    party = party_of(session)
    joined = []
    for nm in want:
        b = await bot_row(name=nm)
        if b is None or party and (any(x[0] == b[0] for x in party.bots) or len(party.bots) >= PARTY_MAX):
            continue
        if in_other_party(b[0], p.char.cid):        # another runner in the game has it already (user 2026-12-28)
            continue
        if not party:
            party = _parties[p.char.cid] = BotParty()
        party.bots.append(b[:5])
        joined.append(b[1])
    if joined:
        try:                                # the paints read before they are drawn (the client keeps the first colour)
            from .botlooks import refresh_paints
            await refresh_paints(force=True)
        except Exception:
            pass
        from . import botoff                # farming alone while he was out (the Simular): his party's farms now
        botoff.adopt(session, party)
        session.log.note(f'party: kept on in the launcher, joined: {", ".join(joined)} ({len(party.bots)} bots)')
        send(session, party_frame(session, party))
        from . import botchat
        botchat.greet(session, joined[0])
    return joined


async def join_one(session, cid):
    """The launcher's bot window, Mais > Chamar para a party: the bot joins the player's bot party now. -> None or why."""
    from .login import send
    from .social import party_of as real_party
    p = session.state.get('player')
    if not enabled() or p is None:
        return 'not_online'
    if real_party(session):
        return 'real_party'
    party = party_of(session)
    if party and any(x[0] == cid for x in party.bots):
        return 'in_party'
    if party and len(party.bots) >= PARTY_MAX:
        return 'party_full'
    if in_other_party(cid, p.char.cid):
        return 'other_runner'
    b = await bot_row(cid=cid)
    if b is None:
        return 'not_bot'
    try:
        from .botlooks import refresh_paints
        await refresh_paints(force=True)
    except Exception:
        pass
    if not party:
        party = _parties[p.char.cid] = BotParty()
    party.bots.append(b[:5])
    from . import botoff
    botoff.adopt(session, party)
    session.log.note(f'party: {b[1]} joined from the launcher ({len(party.bots)} bots)')
    send(session, party_frame(session, party))
    from . import botchat
    botchat.greet(session, b[1])
    return None


def online_owners():
    """The cids of the players in the game now (login.sessions: the game connections, gone when they close)."""
    from . import login
    return {s.state['player'].char.cid for s in list(login.sessions.values()) if s.state.get('player')}


def drop_party(session):
    p = session.state.get('player')
    if p:
        _parties.pop(p.char.cid, None)


async def after_leave(session):
    """social 0xf4: the client leaves its party when it changes area; the bot party is sent again 1.5 s later."""
    import asyncio
    from .login import send
    if not party_of(session):
        return
    await asyncio.sleep(1.5)
    party = party_of(session)
    if party and party.bots:
        send(session, party_frame(session, party))
