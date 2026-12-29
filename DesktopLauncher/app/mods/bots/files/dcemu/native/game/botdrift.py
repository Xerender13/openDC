"""Bots buy their drift shop looks for 7 days (user 2026-12-12: "sobre os drift shop, eles vai comprar de 7 dias, quando
acabar, os item sai, o bot para, espera 10 segundo e compras os items do drift shop").

The world's bots (not the player's: the ones he made, his bot friends, his party, the bots the Mapa holds) wear drift
items bought for PERIOD_DAYS (7) days (SKID_VSITEM_TB PERIOD 7, CTIME the purchase): items.active says when one has run
out. Every CHECK s (botworld's loop, tick):
- a bot with run-out drift items: they are deleted (vshop.DELETE_SQL: "os item sai"), the bot stops where it is
  (botworld.W.pause: drawn standing, its driver does not move) for STOP s (10), then buys a new set (buy_set);
- a bot whose looks are still the generated ones written for good at the server's start (botlooks.sync, PERIOD 0) and
  with no timed item: they become 7-day items bought sometime in the last 7 days (CTIME spread at random), so the
  bots' sets run out one by one and not all at once;
- a bot with no drift item at all buys a set (at most BUY_A_CHECK bots a check, each with its stop).
A set (buy_set) is bought as the drift shop sells it (vshop.grant: on its car in use, replacing the item of the same
slot): paint always (glossy RGB paint 32, else a colour 1) and wheels (8); neon (2) from level 11; window tint (3) 30 %;
decal (11) 60 %; spoiler (7) 70 %; air duct (52) 35 %; bumper (4) / hood (5) 40 %; booster flame (10) 30 %; roof (47)
8 % (the chances of botcity.bot_visuals). Only VShopItem rows with a 7-day period, not hidden ([vshop] hidden), with a
model in the client (botcity.has_model) and for the car (VisualItem "Exist", the car's own first for 4 / 5 / 7 / 10 /
52). Colours are random (decimal RGB; a decal's signed ARGB). A row with a Mito price for 7 days is paid in Mito (not
bought without it); G Coin rows cost the bot nothing.
The game shows the new paint within botlooks.PAINT_REFRESH (30 s); the other parts when the client next asks for the
bot's info (it comes into view again).

[bots] drift = 1 (0: off), drift_days (7), drift_stop (10).
"""
import asyncio
import random
import struct
import time

from .. import context
from . import bots

CHECK = 60.0
BUY_A_CHECK = 6
CHANCES = ((8, 1.0), (2, 1.0), (3, 0.3), (11, 0.6), (7, 0.7), (52, 0.35), (4, 0.4), (5, 0.4), (10, 0.3), (47, 0.08))
OWN_FIRST = (4, 5, 7, 10, 52)
COLOURED = (1, 2, 3, 11, 32)
rnd = random.Random()
_next = 0.0
_pending = {}       # bot cid -> world time: it buys its new set then (after its stop)
_busy = set()


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def on():
    return bool(int(setting('drift', 1)))


def days():
    return max(1, int(setting('drift_days', 7)))


def _n(row, name):
    try:
        return int(float(row.get(name) or 0))
    except (TypeError, ValueError):
        return 0


def has_week(row):
    return _n(row, 'Period 7D') > 0 or _n(row, 'Mito Price7D') > 0 or _n(row, '$Price 7D') > 0


def candidates(cat, car_type):
    """[(table_idx, vis, row)] the drift shop sells for 7 days in this category for this car."""
    from .botcity import has_model
    t = context.data
    hidden = getattr(context, 'vshop_hidden', ())
    out = []
    for uid, row in t.vshop.items():
        vis = t.visuals.get(uid)
        if vis is None or vis.category != cat or uid in hidden or not has_model(vis) or not has_week(row):
            continue
        if vis.cars and car_type not in vis.cars:
            continue
        out.append((uid, vis, row))
    if cat in OWN_FIRST:
        own = [x for x in out if x[1].cars]
        out = own or out
    return out


def colour_text(cat):
    rgb = rnd.randrange(0x202020, 0xffffff)
    if cat == 11:
        return str(struct.unpack('<i', struct.pack('<I', 0xff000000 | rgb))[0])
    return str(rgb)


def pick_set(car_type, level):
    """[(table_idx, vis, row, text)] a set of looks for this car."""
    out = []
    paints = candidates(32, car_type) or candidates(1, car_type)
    if paints:
        uid, vis, row = rnd.choice(paints)
        out.append((uid, vis, row, colour_text(vis.category)))
    for cat, chance in CHANCES:
        if cat == 2 and level < 11 or rnd.random() >= chance:
            continue
        got = candidates(cat, car_type)
        if got:
            uid, vis, row = rnd.choice(got)
            out.append((uid, vis, row, colour_text(cat) if cat in COLOURED else ''))
    return out


async def buy_set(cid, log=None):
    """The bot buys a set of 7-day drift items for its car in use. -> how many."""
    from . import player
    from .items import add_money
    from .vshop import grant
    db = context.db
    r = await db.row("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
    p = await player.load(str(r[0])) if r else None
    if p is None or p.char.cid != cid or not getattr(p, 'car', None):
        return 0
    car, n, spent = p.car, 0, 0
    for uid, vis, row, text in pick_set(car.car_type, p.char.level):
        price = _n(row, 'Mito Price7D')
        if price:
            if price > p.char.mito or not await add_money(p.char, -price):
                continue
            spent += price
        await grant(p, vis, uid, car, text, days())
        n += 1
    if n and log:
        log(f'bot drift: {p.char.name} bought {n} drift items for {days()} days ({spent} Mito)')
    try:
        from . import botlooks
        await botlooks.refresh_paints(force=True)
    except Exception:
        pass
    return n


def theirs():
    """The player's bots: never buying on their own."""
    from . import botshop, botworld, botlobby
    return set(botshop._mine) | botworld.party_cids() | set(botlobby.held)


async def tick(now, log=None):
    """botworld's loop: the stops' buys when due; every CHECK s the run-out items, the conversions, the first sets."""
    global _next
    if not on():
        return
    from . import botworld
    w = botworld.W
    for cid, at in list(_pending.items()):
        if now >= at and cid not in _busy:
            del _pending[cid]
            _busy.add(cid)
            try:
                await buy_set(cid, log)
            except Exception as e:
                if log:
                    log(f'bot drift: {cid}: {e!r}')
            finally:
                _busy.discard(cid)
                w.pause.pop(cid, None)
    if now < _next:
        return
    _next = now + CHECK
    try:
        await check(now, log)
    except Exception as e:
        if log:
            log(f'bot drift: {e!r}')


MISFIT_SQL = ("SELECT v.CID, v.INVENIDX, v.ITEMID, k.CARTYPE FROM SKID_VSITEM_TB v JOIN SKID_CHARACTER_TB a"
              " ON a.SERVERID=v.SERVERID AND a.CID=v.CID AND a.CURCAR=v.CARID JOIN SKID_CAR_TB k"
              " ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR WHERE v.SERVERID=%s"
              " AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P' AND v.STATE=1")


async def misfits(mine=()):
    """[(cid, invenidx)] the world bots' mounted drift items whose VisualItem "Exist" list leaves out the car in use
    (the one-time shop-cars fix changed CARTYPE under the items: the 2016 client then loads a model that is not there,
    "GetVehicleInfo - wrong id: 5009" / "carmodel fail 5009", and crashes; user 2026-12-13)."""
    from .botlooks import fits
    db, t = context.db, context.data
    out = []
    for cid, inven, item_id, car_type in await db.rows(MISFIT_SQL, (db.server_id,)):
        if int(cid) in mine:
            continue
        vis = t.visuals.get(t.visual_index.get(str(item_id)))
        if vis is not None and not fits(vis, int(car_type or 0)):
            out.append((int(cid), int(inven)))
    return out


async def check(now, log=None):
    from . import botworld
    from .. import now as clock
    from .vshop import DELETE_SQL
    w = botworld.W
    db = context.db
    mine = theirs()
    rows = await db.rows("SELECT v.CID, v.INVENIDX, v.PERIOD, v.CTIME FROM SKID_VSITEM_TB v JOIN SKID_CHARACTER_TB a"
                         " ON a.SERVERID=v.SERVERID AND a.CID=v.CID WHERE v.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%'"
                         " AND a.STATE='P' AND v.STATE IN (0, 1)", (db.server_id,))
    t_now = clock()
    by = {}
    for cid, inven, period, ctime in rows:
        by.setdefault(int(cid), []).append((int(inven), int(period or 0), int(ctime or 0)))
    stop = max(0, int(setting('drift_stop', 10)))
    started = 0
    for cid, inven in await misfits(mine):     # parts made for another car (the car's type changed): off
        await db.execute(DELETE_SQL, (db.server_id, cid, inven))
        by[cid] = [i for i in by.get(cid, []) if i[0] != inven]
        if log:
            log(f'bot drift: {cid}: drift item {inven} is not for its car: taken off')
    for cid in list(w.info):
        if cid in mine or cid in _pending or cid in _busy:
            continue
        items = by.get(cid, [])
        gone = [i for i in items if i[1] and i[2] and i[2] + i[1] * 86400 <= t_now]
        if gone:                                # run out: off, a stop, then a new set
            for inven, _, _ in gone:
                await db.execute(DELETE_SQL, (db.server_id, cid, inven))
            _pending[cid] = now + stop
            w.pause[cid] = now + stop + 5       # (until the set is bought: tick clears it)
            if log:
                log(f'bot drift: {cid}: {len(gone)} drift items ran out; it stops {stop} s and buys new ones')
            continue
        if items and not any(i[1] for i in items):
            # the generated looks (for good): 7-day items bought sometime in the last 7 days
            spread = rnd.random() * days() * 86400
            await db.execute("UPDATE SKID_VSITEM_TB SET PERIOD=%s, CTIME=%s WHERE SERVERID=%s AND CID=%s AND PERIOD=0"
                             " AND STATE IN (0, 1)", (days(), int(t_now - spread), db.server_id, cid))
            continue
        if not items and started < BUY_A_CHECK and w.where.get(cid) not in (None, 'mission'):
            started += 1
            _pending[cid] = now + stop
            w.pause[cid] = now + stop + 5
