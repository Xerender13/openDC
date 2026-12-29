"""Bots made by the player (the launcher's bot window "Criar bot"; user 2026-12-08: "Um botao de criar pelo menos 5 bot
por corredor, que quando criar, pode escolher os personagem (somente OMD) nome (e um botao de dado para gerar aleatorio)
e quais dos 4 carros inicias. Quando criar, vai comecar do nivel 1, com licencia rookie. Coisas que necessita quando
cria um novo corredor.").

A made bot is a bot character like the others (an account '_bot<n>', bots.py), made as a new character is
(lobby.create_in_db: the row and its first car, current; the four starter cars only: VehicleList Sellable 10001 / 20001 /
30001 / 40001, as the apprentice picker), and then:
- level 1, no EXP, OMD (GUILDTYPE 0), the portrait picked (1-8: "유저정보_omd캐릭터01..08") stored as the game's
  avatar code (PORTRAIT_CODE: the client lists the portraits 01 05 02 06 03 07 04 08 and takes AVATAR as the index);
- the Rookie license held and mounted (licenses: SKID_PLAYMODE_TB 'LIC_7000' and 'LICSLOTS' 7000, 0, 0);
- a friend of its runner both ways ('F'), so it is in the bot window's list and the game's friend list at once;
- its runner kept in SKID_BOTMADE_TB (at most MAX_MADE a runner), its car chosen kept in
  SKID_BOTCAR_TB (with the cars a player gives it, bottrade) and put back at every start if something rewrote it
  (repair_cars); bots.shop_cars leaves made bots and bot friends alone (2026-12-09);
- placed in a city of the bot world when that runs (botworld.place_city).
Its car key comes when the car reaches a player (items.link_keys at that player's login), as for the other bots.

A made bot starts plain (user 2026-12-08: "ele esta aparecendo com visual sendo que nao tem nada"): it is marked in
botlooks' done list at once, so the game draws only what is on its car in the database (no generated wheels, neon,
paint) and botlooks.sync never writes generated looks for it (sync marks every made bot done too).

Removing (the bot window's "Remover", user 2026-12-08: "tem como tirar ele (isso remove de amigo) e do bot que foi
criado, se remover ele, no criar bot (abaixa um criado)"): a bot friend stops being a friend (both rows), leaves the
player's party and his "Ativado" list; a bot the runner made is deleted as lobby.delete_char deletes a character (STATE
'D', MEMBERID '$' + member, its name free again), its SKID_BOTMADE_TB row goes (the count goes down) and it leaves the
bot world and any farm.

The car's colour is one of its 4 starter colours (colors(): VehicleList "Default_Color IDs", as the client's picker;
user 2026-12-09: "4 cores iniciais (aquela que comeca com preto, igual do carro que eu tenho)").

Control port (botctl): newinfo NAME -> JSON (cars with their colours); randname -> a free name; new NAME BOTNAME AVATAR
CARTYPE [COLOUR] -> the bot's cid;
remove NAME BOTCID -> 'deleted' (made by NAME) or 'unfriended'.
Errors: no_char, limit, bad_name, name_taken, bad_avatar, bad_car, bad_color, not_bot.
"""
import json
import random
import re

from .. import context
from . import bots

MAX_MADE = 5
AVATARS = tuple(range(1, 9))     # the portraits the launcher offers ("유저정보_omd캐릭터01..08")
# the game's AVATAR -> portrait: every user-info dialog of game.nui lists them 01 05 02 06 03 07 04 08 and the client
# takes AVATAR as the index (user 2026-12-12: Yasmi_gamer, AVATAR 6, picked as portrait 06, the long-haired blonde,
# showed portrait 04 in the game's User Information; Discosauro AVATAR 2 portrait 02; the player AVATAR 0 portrait 01)
CODE_PORTRAIT = (1, 5, 2, 6, 3, 7, 4, 8)
PORTRAIT_CODE = {p: code for code, p in enumerate(CODE_PORTRAIT)}
STARTERS = (10001, 20001, 30001, 40001)          # VehicleList Sellable of the four starter cars
COLOR = 0x01000002
ROOKIE = 7000
NAME_RE = re.compile(r'^[A-Za-z0-9_]{3,12}$')
MADE_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTMADE_TB(SERVERID numeric(18,0) NOT NULL, CID numeric(18,0) NOT NULL,
 BCID numeric(18,0) NOT NULL, CDATE timestamp NOT NULL DEFAULT now(), PRIMARY KEY(SERVERID,BCID))"""
LIC_SQL = ("INSERT INTO SKID_PLAYMODE_TB(SERVERID, CID, CNAME, MODEID, CDATE, LASTDATE, TRYCNT, WINCNT, POINT, PLAYTIME,"
           " NEXP, GAMEMONEY, BESTCNT, RETIRECNT) VALUES (%s,%s,%s,%s,GetDate(),GetDate(),%s,0,%s,0,0,0,0,0)")
FRIEND_SQL = "INSERT INTO SKID_FRIEND_TB(SERVERID, CID, FCID, FSTATE) VALUES (%s, %s, %s, 'F')"

BASES = ('Akira', 'Ren', 'Kaito', 'Yuna', 'Hana', 'Sora', 'Riku', 'Mika', 'Nao', 'Kenta', 'Rin', 'Haru', 'Aiko', 'Shun',
         'Toma', 'Emi', 'Ryo', 'Kira', 'Leo', 'Max', 'Nova', 'Vex', 'Zed', 'Drift', 'Turbo', 'Nitro', 'Apex', 'Volt',
         'Comet', 'Flash', 'Storm', 'Raven', 'Fox', 'Wolf', 'Tiger', 'Hawk', 'Luna', 'Kai', 'Jin', 'Yuto')
TAILS = ('', '_R', '_X', '_DC', 'GT', 'Jr', '07', '21', '77', '88', '99', '_Z', 'RS', '01')


COLOR_NAMES = {1: 'Prata', 8: 'Branco baunilha', 16: 'Cinza escuro', 23: 'Preto pérola'}   # VehicleColorGroups 'default'


def color_value(body, window):
    """SKID_CAR_TB COLOR as the client's starter picker makes it (2016 0x7f3810: (Body << 24 | Window << 8) | 2)."""
    return (int(body) << 24) | (int(window) << 8) | 2


def colors(car_type):
    """The car's 4 starter colours (VehicleList "Default_Color IDs": Body0 / Window x4; the four starters: 8 Vanilla
    white, 1 Silver, 16 Dark grey, 23 Black pearl), black first as the user asked -> [{id, value, name}]."""
    pairs = list(getattr(context.data, 'car_colors', {}).get(int(car_type)) or [(23, 1), (16, 1), (1, 1), (8, 1)])
    order = {23: 0, 16: 1, 1: 2, 8: 3}                     # Preto perola, Cinza escuro, Prata, Branco
    pairs.sort(key=lambda p: order.get(p[0], 9))
    return [{'id': b, 'value': color_value(b, w), 'name': COLOR_NAMES.get(b, f'Cor {b}')} for b, w in pairs]


def starters():
    """[(car type, name)] of the four starter cars, in the picker's order."""
    out = []
    for t, v in (context.data.vehicles or {}).items():
        try:
            s = int(v.get('Sellable') or 0)
        except (TypeError, ValueError):
            continue
        if s in STARTERS and context.data.upgrade.get((t, 1)):
            out.append((s, int(t), str(v.get('UI Name') or f'#{t}')))
    return [(t, n) for _, t, n in sorted(out)]


async def ensure():
    db = context.db
    if getattr(db, '_botmade_ok', False):
        return
    await db.execute(MADE_SQL)
    await db.execute(KEEP_SQL)
    try:
        db._botmade_ok = True
    except AttributeError:
        pass


# A bot's cars a player chose: the one picked when he made the bot, and the cars he gave it (bottrade). bots.shop_cars
# rewrote a bot's current car at every start (user 2026-12-09: "meu bot fica trocando de carro sendo que nao tem esse
# carro, ja aconteceu pela 6a vez": David went Drifter -> Ironia, then the Drifter V1 given him -> Kicker); repair_cars
# puts these back at the start.
KEEP_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTCAR_TB(SERVERID numeric(18,0) NOT NULL, BCID numeric(18,0) NOT NULL,
 CARID numeric(18,0) NOT NULL, CARTYPE integer NOT NULL, PRIMARY KEY(SERVERID,BCID,CARID))"""
KEEP_INSERT = ("INSERT INTO SKID_BOTCAR_TB(SERVERID, BCID, CARID, CARTYPE) VALUES (%s, %s, %s, %s)"
               " ON CONFLICT (SERVERID, BCID, CARID) DO UPDATE SET CARTYPE=EXCLUDED.CARTYPE")
BACKFILL_TYPE = 81      # a made bot from before the record whose first car is no starter any more: David's Drifter
BACKFILL = [(100145, 2, 81)]    # (bot, car, type) given before the record: log 20261209-103017 10:38:44, "bottrade: car
                                # 3 (Drifter V1) to the bot 'David' (its car 2)"; written only if the bot still has it


async def keep_car(bcid, car_id, car_type):
    db = context.db
    await ensure()
    await db.execute(KEEP_INSERT, (db.server_id, int(bcid), int(car_id), int(car_type)))


async def forget_car(bcid, car_id):
    db = context.db
    await ensure()
    await db.execute("DELETE FROM SKID_BOTCAR_TB WHERE SERVERID=%s AND BCID=%s AND CARID=%s", (db.server_id, int(bcid), int(car_id)))


# One-time fixes asked by the user, done once at a start (SKID_BOTFIX_TB keeps which; bots are never online):
#   ('level', bot, level): the bot back to that level with no exp, its level points taken back (botstats: the trained
#      ones stay). 2026-12-09 "volta o nivel da yasmim 1": Yasmi_gamer reached 18 with two ROO Member's Cars (bot_huv).
#   ('car', bot, (car id, type, colour)): that car of the bot made that type and colour, and its current one.
#      2026-12-09 "o david volta para drifter branco": car 2, the Drifter V1 the user gave him (bottrade), white
#      (VehicleColorGroups 8, Branco baunilha; Body 8, Window 1).
#   ('points', None, None): every player's bot (botstats._owned) gets its level and starting points back free (botstats.
#      reset, the trained ones stay): 2026-12-09 16:45 "subiu de nivel mas nao ganhou os pontos": its 20 starting
#      points and the level ones had been spent at random (it was in no party, or read before whose it was).
FIXES = [('yasmi-level-1', 'level', 100147, 1),
         ('david-white-drifter', 'car', 100145, (2, 81, (8 << 24) | (1 << 8) | 2)),
         ('owned-points-free', 'points', None, None),
         # the dealership's cars once more, now as the Rice Enhanced shop sells them (its V, its level), not the
         # player's bots (user 2026-12-12: "So gere pela ultima vez (sem ser dos meus bots)"); [bots] shop_cars is off
         ('shop-cars-rice', 'shopcars', None, None),
         # the made bots stored the portrait number as AVATAR: the game showed another character (2026-12-12)
         ('made-avatar-code', 'avatars', None, None),
         # the world's bots start again with 1.000 Mito a level (bots.mito_for), not the player's (user 2026-12-13)
         ('mito-by-level', 'mito', None, None)]
FIX_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTFIX_TB(SERVERID numeric(18,0) NOT NULL, FIXKEY varchar(64) NOT NULL,
 CDATE timestamp NOT NULL DEFAULT now(), PRIMARY KEY(SERVERID,FIXKEY))"""


async def player_bots():
    """The cids of the player's bots: made, his bot friends (botshop.read_bots), the party kept on."""
    from . import botshop
    db = context.db
    await botshop.read_bots()
    mine = set(botshop._mine)
    try:
        for r in await db.rows("SELECT a.CID FROM SKID_BOTPARTY_TB p JOIN SKID_CHARACTER_TB a ON a.SERVERID=p.SERVERID"
                               " AND UPPER(a.CNAME)=UPPER(p.BOTNAME) WHERE p.SERVERID=%s", (db.server_id,)):
            mine.add(int(r[0]))
    except Exception:
        pass
    return mine


async def mito_by_level(log=print):
    """Every world bot (not the player's) gets bots.mito_for(its level) Mito. -> how many changed."""
    db = context.db
    mine = await player_bots()
    n = 0
    for cid, name, level, gold in await db.rows("SELECT CID, CNAME, NLEVEL, GOLD FROM SKID_CHARACTER_TB WHERE SERVERID=%s"
                                                " AND MEMBERID LIKE '\\_bot%%' AND STATE='P'", (db.server_id,)):
        if int(cid) in mine:
            continue
        want = bots.mito_for(int(level or 1))
        if int(gold or 0) != want:
            await db.execute("UPDATE SKID_CHARACTER_TB SET GOLD=%s WHERE SERVERID=%s AND CID=%s", (want, db.server_id, int(cid)))
            n += 1
    return n


async def one_time_fixes(log=print, fixes=None):
    """FIXES not done yet on this database, then marked done. -> the keys done now."""
    db = context.db
    sid = db.server_id
    await ensure()
    await db.execute(FIX_SQL)
    done = []
    for key, kind, bcid, what in (FIXES if fixes is None else fixes):
        if await db.row("SELECT 1 FROM SKID_BOTFIX_TB WHERE SERVERID=%s AND FIXKEY=%s", (sid, key)):
            continue
        if kind == 'avatars':
            for bcid in await all_made():
                r = await db.row("SELECT CNAME, AVATAR FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (sid, bcid))
                if not r or int(r[1] or 0) not in PORTRAIT_CODE:
                    continue
                code = PORTRAIT_CODE[int(r[1])]
                await db.execute("UPDATE SKID_CHARACTER_TB SET AVATAR=%s WHERE SERVERID=%s AND CID=%s", (code, sid, bcid))
                log(f'botmake fix {key}: {r[0]}: portrait {int(r[1])} -> avatar {code}')
            await db.execute("INSERT INTO SKID_BOTFIX_TB(SERVERID, FIXKEY) VALUES (%s, %s)", (sid, key))
            done.append(key)
            continue
        if kind == 'mito':
            n = await mito_by_level(log)
            log(f'botmake fix {key}: {n} world bots have 1.000 Mito a level now')
            await db.execute("INSERT INTO SKID_BOTFIX_TB(SERVERID, FIXKEY) VALUES (%s, %s)", (sid, key))
            done.append(key)
            continue
        if kind == 'shopcars':
            from . import bots as _bots
            n = await _bots.shop_cars(log)
            log(f'botmake fix {key}: {n} bots drive a dealership car at its shop V now')
            await db.execute("INSERT INTO SKID_BOTFIX_TB(SERVERID, FIXKEY) VALUES (%s, %s)", (sid, key))
            done.append(key)
            continue
        if kind == 'points':
            from . import botstats
            if not botstats._owned_ready:
                await botstats.load_owned()
            if not botstats._owned_ready:
                continue                            # next start
            for cid in sorted(botstats._owned):
                back = botstats.reset(cid)
                st = botstats.get(cid)
                log(f'botmake fix {key}: bot {cid}: {back} points free (free {st["free"]}, level {st["level"]})')
            await db.execute("INSERT INTO SKID_BOTFIX_TB(SERVERID, FIXKEY) VALUES (%s, %s)", (sid, key))
            done.append(key)
            continue
        r = await db.row("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s AND STATE='P'", (sid, bcid))
        if r:
            name = str(r[0])
            if kind == 'level':
                await db.execute("UPDATE SKID_CHARACTER_TB SET NLEVEL=%s, NEXP=0 WHERE SERVERID=%s AND CID=%s",
                                 (int(what), sid, bcid))
                try:
                    from . import botstats, botworld
                    st = botstats.get(bcid, int(what))
                    st['v'] = [max(0, a - b) for a, b in zip(st['v'], st['lvl'])]
                    st['lvl'], st['free'], st['level'] = [0, 0, 0, 0], int(st.get('start') or 0), int(what)
                    botstats.save()
                    if bcid in botworld.W.level:
                        botworld.W.level[bcid] = int(what)
                except Exception as e:
                    log(f'botmake fix {key}: stats: {e!r}')
                log(f'botmake fix {key}: {name} back to level {what}, exp 0')
            elif kind == 'car':
                car_id, car_type, color = what
                if await db.row("SELECT 1 FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s", (sid, bcid, car_id)):
                    cap = context.data.mitron_capacity(car_type, 1) or context.data.mitron_capacity(car_type) or 0
                    await db.execute("UPDATE SKID_CAR_TB SET CARTYPE=%s, COLOR=%s, MITRON=%s WHERE SERVERID=%s AND CID=%s"
                                     " AND CARID=%s", (car_type, color, cap, sid, bcid, car_id))
                    await db.execute("UPDATE SKID_CHARACTER_TB SET CURCAR=%s WHERE SERVERID=%s AND CID=%s", (car_id, sid, bcid))
                    await db.execute(KEEP_INSERT, (sid, bcid, car_id, car_type))
                    log(f'botmake fix {key}: {name} drives car {car_id}: type {car_type}, colour {color:#x}')
        await db.execute("INSERT INTO SKID_BOTFIX_TB(SERVERID, FIXKEY) VALUES (%s, %s)", (sid, key))
        done.append(key)
    return done


async def repair_cars(log=print):
    """At the start: every kept bot car (SKID_BOTCAR_TB) back to its type if something rewrote it. A made bot without a
    record gets its first car recorded (its type, or BACKFILL_TYPE when that is no starter any more), and BACKFILL is
    recorded once. -> the number of cars put back."""
    db = context.db
    await ensure()
    sid = db.server_id
    starters_ = {t for t, _ in starters()}
    for (bcid,) in await db.rows("SELECT m.BCID FROM SKID_BOTMADE_TB m WHERE m.SERVERID=%s AND NOT EXISTS (SELECT 1 FROM"
                                 " SKID_BOTCAR_TB k WHERE k.SERVERID=m.SERVERID AND k.BCID=m.BCID)", (sid,)):
        first = await db.row("SELECT CARID, CARTYPE FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s ORDER BY CARID", (sid, bcid))
        if first:
            now = int(first[1] or 0)
            await db.execute(KEEP_INSERT, (sid, int(bcid), int(first[0]), now if now in starters_ else BACKFILL_TYPE))
    for bcid, car_id, car_type in BACKFILL:
        if await db.row("SELECT 1 FROM SKID_CAR_TB c WHERE c.SERVERID=%s AND c.CID=%s AND c.CARID=%s AND NOT EXISTS (SELECT 1"
                        " FROM SKID_BOTCAR_TB k WHERE k.SERVERID=c.SERVERID AND k.BCID=c.CID AND k.CARID=c.CARID)",
                        (sid, bcid, car_id)):
            await db.execute(KEEP_INSERT, (sid, bcid, car_id, car_type))
    rows = await db.rows("SELECT k.BCID, k.CARID, k.CARTYPE, c.CARTYPE, a.CNAME FROM SKID_BOTCAR_TB k"
                         " JOIN SKID_CAR_TB c ON c.SERVERID=k.SERVERID AND c.CID=k.BCID AND c.CARID=k.CARID"
                         " JOIN SKID_CHARACTER_TB a ON a.SERVERID=k.SERVERID AND a.CID=k.BCID"
                         " WHERE k.SERVERID=%s AND a.STATE='P' AND c.CARTYPE<>k.CARTYPE", (sid,))
    for bcid, car_id, want, now, name in rows:
        want = int(want)
        cap = context.data.mitron_capacity(want, 1) or context.data.mitron_capacity(want) or 0
        await db.execute("UPDATE SKID_CAR_TB SET CARTYPE=%s, MITRON=%s WHERE SERVERID=%s AND CID=%s AND CARID=%s",
                         (want, cap, sid, int(bcid), int(car_id)))
        log(f'botmake: {name}\'s car {int(car_id)} back to type {want} (was {int(now or 0)})')
    return len(rows)


async def made_by(owner):
    """The cids of the bots this runner made that still exist."""
    db = context.db
    await ensure()
    return [int(r[0]) for r in await db.rows(
        "SELECT m.BCID FROM SKID_BOTMADE_TB m JOIN SKID_CHARACTER_TB a ON a.SERVERID=m.SERVERID AND a.CID=m.BCID"
        " WHERE m.SERVERID=%s AND m.CID=%s AND a.STATE='P' ORDER BY m.CDATE", (db.server_id, owner))]


async def owner_of(bcid):
    db = context.db
    await ensure()
    r = await db.row("SELECT CID FROM SKID_BOTMADE_TB WHERE SERVERID=%s AND BCID=%s", (db.server_id, bcid))
    return int(r[0]) if r else None


async def random_name(rnd=random):
    from ..lobby import name_free
    for _ in range(40):
        n = rnd.choice(BASES) + rnd.choice(TAILS)
        if NAME_RE.match(n) and await name_free(n):
            return n
    for _ in range(40):
        n = f'{rnd.choice(BASES)}{rnd.randint(100, 9999)}'
        if await name_free(n):
            return n
    return ''


async def char_of(name):
    db = context.db
    r = await db.row("SELECT CID, CNAME, NLEVEL FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE='P'",
                     (db.server_id, name))
    return (int(r[0]), str(r[1]), int(r[2] or 1)) if r else None


async def info(owner_name, rnd=random):
    me = await char_of(owner_name)
    if not me:
        return None
    return {'made': len(await made_by(me[0])), 'max': MAX_MADE, 'level': me[2], 'avatars': list(AVATARS),
            'cars': [{'type': t, 'name': n, 'colors': colors(t)} for t, n in starters()], 'name': await random_name(rnd)}


def _make(cur, sid, owner, name, avatar, car_type, capacity, color=COLOR):
    from ..lobby import create_in_db
    cur.execute("SELECT MEMBERID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE %s",
                (sid, '%' + bots.MEMBER_PREFIX + '%'))
    nums = [0]
    for (m,) in cur.fetchall():                 # '_bot12' and the deleted '$_bot12' both keep their number
        tail = str(m).split(bots.MEMBER_PREFIX, 1)[-1]
        if tail.isdigit():
            nums.append(int(tail))
    member = f'{bots.MEMBER_PREFIX}{max(nums) + 1}'
    cid, car_id = create_in_db(cur, sid, name, avatar, member, car_type, color, capacity, False, 0)
    cur.execute("UPDATE SKID_CHARACTER_TB SET NLEVEL=1, NEXP=0, GUILDTYPE=0 WHERE SERVERID=%s AND CID=%s", (sid, cid))
    cur.execute(LIC_SQL, (sid, cid, name, f'LIC_{ROOKIE}', 0, 1))
    cur.execute(LIC_SQL, (sid, cid, name, 'LICSLOTS', ROOKIE, 0))
    cur.execute("DELETE FROM SKID_FRIEND_TB WHERE SERVERID=%s AND ((CID=%s AND FCID=%s) OR (CID=%s AND FCID=%s))",
                (sid, owner, cid, cid, owner))
    cur.execute(FRIEND_SQL, (sid, owner, cid))
    cur.execute(FRIEND_SQL, (sid, cid, owner))
    cur.execute("INSERT INTO SKID_BOTMADE_TB(SERVERID, CID, BCID) VALUES (%s, %s, %s)", (sid, owner, cid))
    cur.execute(KEEP_INSERT, (sid, cid, car_id, car_type))
    return cid, car_id


async def create(owner_name, name, avatar, car_type, find=None, log=print, color=None):
    """-> (cid, None) or (None, why)."""
    from ..lobby import name_free
    me = await char_of(owner_name)
    if not me:
        return None, 'no_char'
    if len(await made_by(me[0])) >= MAX_MADE:
        return None, 'limit'
    if not NAME_RE.match(name or ''):
        return None, 'bad_name'
    if not await name_free(name):
        return None, 'name_taken'
    if avatar not in AVATARS:
        return None, 'bad_avatar'
    if car_type not in [t for t, _ in starters()]:
        return None, 'bad_car'
    allowed = [c['value'] for c in colors(car_type)]
    if color is None:
        color = allowed[0]
    elif color not in allowed:
        return None, 'bad_color'
    capacity = context.data.mitron_capacity(car_type, 1) or context.data.mitron_capacity(car_type) or 0
    db = context.db
    await ensure()
    code = PORTRAIT_CODE[avatar]                 # the portrait picked -> the game's avatar
    cid, _ = await db.transaction(lambda cur: _make(cur, db.server_id, me[0], name, code, car_type, capacity, color))
    made_cids.add(int(cid))                     # its 20 starting points free for the player (botstats.get)
    try:
        from . import botstats
        botstats._owned.add(int(cid))
    except Exception:
        pass
    from . import botlooks
    botlooks.mark_done([cid])                   # plain: only what is on its car in the database
    await bots.bot_cids(refresh=True)
    log(f'botmake: {me[1]} made the bot {name} (cid {cid}, avatar {avatar}, car {car_type}, colour {color:#010x})')
    try:                                        # into the bot world now (else at the next server start)
        from . import botworld
        if botworld.W.ready:
            from .botcity import bot_cars
            cars = await bot_cars()
            c = cars.get(cid)
            if c is not None:
                botworld.W.info[cid] = (bots.serial_of(cid), c[2], c[3])
                botworld.W.level[cid] = c[1]
                botworld.W.grade[cid] = 1
                cities = [n for n in botworld.CITIES if botworld.city_of(n) is not None and botworld.city_of(n).spawn]
                if cities:
                    botworld.place_city(cid, random.choice(cities), drive=True)
    except Exception as e:                      # the bot is made; the world takes it at the next start
        log(f'botmake: bot world: {e!r}')
    session = find(me[1]) if find else None
    if session is not None and session.state.get('player'):     # the game's friend list at once
        from .login import send
        from .social import friend_record
        from ...wire import Frame
        send(session, Frame(0xe1, friend_record(cid, bots.list_name(name), 1, 0, 'F', None)))
    return cid, None


made_cids = set()       # the made bots, as all_made read them last (botstats.owned)


async def all_made():
    db = context.db
    await ensure()
    got = [int(r[0]) for r in await db.rows("SELECT BCID FROM SKID_BOTMADE_TB WHERE SERVERID=%s", (db.server_id,))]
    made_cids.clear()
    made_cids.update(got)
    return got


async def remove(owner_name, bcid, find=None, log=print):
    """-> ('deleted' | 'unfriended', None) or (None, why)."""
    import struct
    me = await char_of(owner_name)
    if not me:
        return None, 'no_char'
    db = context.db
    sid = db.server_id
    r = await db.row("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s AND STATE='P'"
                     " AND MEMBERID LIKE '\\_bot%%'", (sid, bcid))
    if not r:
        return None, 'not_bot'
    bname = str(r[0])
    mine = await owner_of(bcid) == me[0]
    session = find(me[1]) if find else None
    if session is not None and session.state.get('player'):
        party = bots.party_of(session)
        if party is not None and any(b[0] == bcid for b in party.bots):
            await bots.banish(session, bots.serial_of(bcid))
        from .login import send
        from .records import name_bytes
        from ...wire import Frame
        send(session, Frame(0xed, struct.pack('<qh', bcid, 0) + name_bytes(me[1]) + name_bytes(bots.list_name(bname))))
    kept = await bots.kept_party(me[0])
    if any(n.lower() == bname.lower() for n in kept):
        await bots.keep_party(me[0], [n for n in kept if n.lower() != bname.lower()])
    await db.execute("DELETE FROM SKID_FRIEND_TB WHERE SERVERID=%s AND ((CID=%s AND FCID=%s) OR (CID=%s AND FCID=%s))",
                     (sid, me[0], bcid, bcid, me[0]))
    if not mine:
        log(f'botmake: {me[1]} removed the bot {bname} from his friends')
        return 'unfriended', None
    from . import botfarm, botworld
    botfarm.farms.pop(bcid, None)
    await db.execute("UPDATE SKID_CHARACTER_TB SET MEMBERID='$' || MEMBERID, STATE='D', DELDATE=GETUTCDATE()"
                     " WHERE SERVERID=%s AND CID=%s AND STATE='P'", (sid, bcid))
    await db.execute("DELETE FROM SKID_BOTMADE_TB WHERE SERVERID=%s AND BCID=%s", (sid, bcid))
    botworld.take(bcid)
    for d in (botworld.W.where, botworld.W.info, botworld.W.level, botworld.W.grade, botworld.W.car_id):
        d.pop(bcid, None)
    await bots.bot_cids(refresh=True)
    log(f'botmake: {me[1]} deleted the bot {bname} he made (cid {bcid})')
    return 'deleted', None


async def control(find, args, log=print):
    """botctl newinfo / randname / new -> (done, reply)."""
    what = args[0].lower()
    if what == 'randname':
        n = await random_name()
        return (True, n) if n else (False, 'no_name')
    if what == 'newinfo' and len(args) == 2:
        got = await info(args[1])
        return (True, json.dumps(got)) if got else (False, 'no_char')
    if what == 'new' and len(args) in (5, 6) and args[3].isdigit() and args[4].isdigit() and \
            (len(args) == 5 or args[5].isdigit()):
        cid, why = await create(args[1], args[2], int(args[3]), int(args[4]), find, log,
                                int(args[5]) if len(args) == 6 else None)
        return (True, str(cid)) if cid else (False, why)
    if what == 'remove' and len(args) == 3 and args[2].isdigit():
        got, why = await remove(args[1], int(args[2]), find, log)
        return (True, got) if got else (False, why)
    return False, 'usage: botctl newinfo NAME | randname | new NAME BOTNAME AVATAR CARTYPE [COLOUR] | remove NAME BOTCID'
