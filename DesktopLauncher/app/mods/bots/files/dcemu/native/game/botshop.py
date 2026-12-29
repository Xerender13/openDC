"""Bots go into a shop only to do something there (user 2026-12-11: "ele entra na loja de peca, e compra algum item que
o servidor deixou la, na loja de carro (ele vai pegar a tabela de carro do mod do rice aprimorado), garagem para trocar
de carro, leilao se for para comprar algo la e battle zone para correr. Eles vao na loja somente fazer isso, nao apenas
verificar e sair").

Before, a Driver Dome / Neo City base bot drove to a random shop's red pad now and then (botcity._next_point
SHOP_CHANCE), stood in it 5-15 s and drove on. Now a bot only goes to a shop with a plan, made here every REFRESH s for
the world's bots in the Dome / the base (not the player's: the ones he made, his bot friends, his party, the bots held
by the Mapa's lobby orders), at most one plan a bot, then a rest of [bots] shop_rest_min..max s (240-600):

- 'garage' (the Dome / the base): it owns a car better than the one it drives (VehicleUpgrade stats at their grades,
  + 10 %): it comes out of the garage with it (botlobby.swap_car: SKID_CHARACTER_TB CURCAR; bots are never online).
- 'dealership' (the Dome): a car of the dealership's list (bots.shop_list: VehicleList PlayerCar / Support 1 / Sellable
  1, the table the launcher's "Dealership Style Rice Enhanced" mod writes) of its level (Req Level), better than all its
  cars, at its start grade's price (VehicleUpgrade Price) <= SPEND_CAR of its Mito, a free garage slot (8): it pays
  and the car is made as the dealership makes one (pc_skid_createcar, a starter colour, its key item); its next plan
  is the garage, to drive it.
- 'parts shop': a part the shop sells on that floor (ItemClient column 15: '1F' / 'True' in the Dome, 'B1F' Neo items
  in the base), of its level and its car's grade (data.part_req_grade), not one it has, cost <= SPEND_PART of its Mito,
  fewer than MAX_ITEMS items: it pays and the part goes into its inventory (items.new_item, no base bonus, as the
  shop's).
- 'auction' (the Dome): another bot's item or car listing on sale (botauction's stock) at <= SPEND_AUCTION of its Mito:
  the listing is gone (as a bot buying a bot's listing), it pays and gets the item / the car.
- 'battle zone' (the Dome): a race: at the door it joins a waiting bot room it fits, else opens one
  (botzone.race_for); then the Battle Zone keeps it (botcity.zone_dome) until the race is over.
Every plan is checked again when the bot is in the shop (it may have spent its Mito meanwhile). Cars of AVOID_CARS are
never bought or driven (the SS crashed the client in the Dome: EMULATOR_NOTES 2026-12-11, still open).

[bots] shops = 1 (0: no shop visits at all), shop_plan (25: % a refresh gives a resting bot a plan), shop_rest_min /
shop_rest_max.
"""
import asyncio
import random
import time

from .. import context
from . import bots

REFRESH = 20.0                  # s between plans
SPEND_CAR, SPEND_PART, SPEND_AUCTION = 0.6, 0.25, 0.4
MAX_ITEMS = 60                  # a bot with this many inventory items buys no more parts
GARAGE_SLOTS = 8
BETTER = 1.10                   # a car is better by this much (sum of its stats at its grade)
AVOID_CARS = bots.BOT_UNSAFE_CARS   # SS (David, 2026-12-10/11), 324 Spyder (ReiDoRespawn, 2026-12-16): client crash 5009
WEIGHTS = {'garage': 6, 'dealership': 3, 'parts shop': 3, 'auction': 1.5, 'battle zone': 2}
rnd = random.Random()

plans = {}          # bot cid -> plan: (shop, what, ...) still to go to
rest = {}           # bot cid -> world time: no new plan before
_info = {}          # bot cid -> dict(name, level, mito, cur, cars [(carid, type, grade)], items set, n_items)
_mine = set()       # the player's bots (made, friends): never planned
_next = 0.0
_busy = set()       # bots whose shop action runs now


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def on():
    return bool(int(setting('shops', 1)))


def car_score(car_type, grade):
    return sum(context.data.car_stats(car_type, grade))


def start_grade(car_type):
    from .cars import start_grade as sg
    return sg(car_type)


def car_price(car_type):
    u = context.data.upgrade.get((car_type, bots.shop_grade(car_type)))
    return int(u['price']) if u else 0


_parts = {}


def shop_parts(neo):
    """[(ItemInfo)] the parts shop sells on the Dome's floor (or the base's, neo); read once."""
    if neo in _parts:
        return _parts[neo]
    t = context.data
    rows = getattr(t, '_part_rows', None) or []
    marks = ('B1F',) if neo else ('True', '1F')
    out = []
    for i, r in enumerate(rows):
        if len(r) > 15 and r[15] in marks:
            info = t.item_info(i)
            if info and info.cost > 0:
                out.append(info)
    _parts[neo] = out
    return out


# ---- the plans -----------------------------------------------------------------------------------------------------

def choose(cid, b, where, listings=()):
    """A plan for the bot b (an _info entry) in 'dome' / 'neo', or None."""
    t = context.data
    opts = []
    cur = next((c for c in b['cars'] if c[0] == b['cur']), None)
    cur_score = car_score(cur[1], cur[2]) if cur else 0
    best = max((c for c in b['cars'] if c[1] not in AVOID_CARS and c[0] != b['cur']),
               key=lambda c: car_score(c[1], c[2]), default=None)
    if best is not None and car_score(best[1], best[2]) > cur_score * BETTER:
        opts.append(('garage', best[0]))
    if where == 'dome' and len(b['cars']) < GARAGE_SLOTS:
        top = max([car_score(c[1], c[2]) for c in b['cars']] or [0])
        owned = {c[1] for c in b['cars']}
        cands = []
        for car_type, req in bots.shop_list().items():
            if car_type in AVOID_CARS or car_type in owned or req > b['level']:
                continue
            price = car_price(car_type)
            if not price or price > b['mito'] * SPEND_CAR:
                continue
            if car_score(car_type, bots.shop_grade(car_type)) > top * BETTER:
                cands.append(car_type)
        if cands:
            opts.append(('dealership', rnd.choice(cands)))
    if b['n_items'] < MAX_ITEMS:
        grade = cur[2] if cur else 1
        parts = [i for i in shop_parts(where == 'neo') if i.req_level <= b['level'] and i.item_id not in b['items']
                 and t.part_req_grade(i) <= grade and i.cost <= b['mito'] * SPEND_PART]
        if parts:
            opts.append(('parts shop', rnd.choice(parts).table_idx))
    if where == 'dome':
        ok = [x for x in listings if x[1] != cid and x[3] <= b['mito'] * SPEND_AUCTION]
        if ok:
            x = rnd.choice(ok)
            opts.append(('auction', x[0], x[2]))
        try:
            from . import botzone
            if botzone.on() and botzone.state_of(cid) is None:
                opts.append(('battle zone', 'race'))
        except Exception:
            pass
    if not opts:
        return None
    return rnd.choices(opts, weights=[WEIGHTS.get(o[0], 1) for o in opts])[0]


async def read_bots():
    """_info for every bot character, _mine (the player's bots)."""
    db = context.db
    rows = await db.rows("SELECT CID, CNAME, NLEVEL, GOLD, CURCAR FROM SKID_CHARACTER_TB WHERE SERVERID=%s"
                         " AND MEMBERID LIKE '\\_bot%%' AND STATE='P'", (db.server_id,))
    info = {int(r[0]): dict(name=str(r[1]), level=int(r[2] or 1), mito=int(r[3] or 0), cur=int(r[4] or -1), cars=[],
                            items=set(), n_items=0) for r in rows}
    if not info:
        return info
    ids = ','.join(str(c) for c in info)
    for cid, carid, ctype, grade in await db.rows(f"SELECT CID, CARID, CARTYPE, NUPGRADE FROM SKID_CAR_TB WHERE SERVERID=%s"
                                                  f" AND CID IN ({ids})", (db.server_id,)):
        info[int(cid)]['cars'].append((int(carid), int(ctype or 0), max(1, int(grade or 1))))
    for cid, item_id in await db.rows(f"SELECT CID, ITEMID FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID IN ({ids})",
                                      (db.server_id,)):
        b = info[int(cid)]
        b['items'].add(str(item_id))
        b['n_items'] += 1
    mine = set()
    for r in await db.rows("SELECT DISTINCT f.FCID FROM SKID_FRIEND_TB f JOIN SKID_CHARACTER_TB p ON p.SERVERID=f.SERVERID"
                           " AND p.CID=f.CID AND p.MEMBERID NOT LIKE '%%\\_bot%%' WHERE f.SERVERID=%s AND f.FSTATE='F'",
                           (db.server_id,)):
        mine.add(int(r[0]))
    try:
        from .botmake import all_made
        mine |= set(await all_made())
    except Exception:
        pass
    _mine.clear()
    _mine.update(mine)
    return info


async def bot_listings():
    """[(serial, seller cid, kind name, price)] of the bots' item and car listings on sale."""
    try:
        from . import auction, botauction
        if not botauction.on():
            return []
        who = await botauction.bot_rows()
        out = []
        for kind in (auction.ITEMS, auction.CARS):
            for x in await auction.listings(kind, ' AND a.STATE=1'):
                if x.cid in who and x.state == auction.ON_SALE:
                    out.append((x.serial, x.cid, kind.name, x.price))
        return out
    except Exception:
        return []


async def refresh(now, log=None):
    """Every REFRESH s (botworld's loop): plans for resting world bots in the Dome / the base."""
    global _next
    if now < _next:
        return
    _next = now + REFRESH
    try:
        await _refresh(now)
    except Exception as e:                      # never the world's loop
        if log:
            log(f'bot shop: {e!r}')


async def _refresh(now):
    global _info
    if not on():
        plans.clear()
        return
    from . import botworld, botlobby
    from .botcity import DomeDriver
    w = botworld.W
    _info = await read_bots()
    listings = await bot_listings()
    party = botworld.party_cids()
    chance = int(setting('shop_plan', 25)) / 100
    for where, coll in (('dome', w.dome), ('neo', w.neo)):
        for cid, d in list(coll.items()):
            if not isinstance(d, DomeDriver) or cid in plans or cid in _busy or getattr(d, 'errand', None):
                continue
            if cid in _mine or cid in party or botlobby.is_held(cid) or now < rest.get(cid, 0):
                continue
            b = _info.get(cid)
            if b is None or rnd.random() >= chance:
                continue
            plan = choose(cid, b, where, listings)
            if plan:
                plans[cid] = plan
                if plan[0] == 'auction':                # one buyer a listing
                    listings = [x for x in listings if x[0] != plan[1]]


def take(d):
    """botcity._next_point: the bot's plan, if it has one for this floor -> (shop name, plan) or None."""
    cid = getattr(d, 'cid', None)
    if cid is None or cid not in plans:
        return None
    plan = plans[cid]
    if plan[0] not in d.map.pads:
        plans.pop(cid, None)
        return None
    return plans.pop(cid)


def rest_now(cid, now):
    lo, hi = int(setting('shop_rest_min', 240)), int(setting('shop_rest_max', 600))
    rest[cid] = now + lo + rnd.random() * max(0, hi - lo)


def arrived(cid, d, now, log=None):
    """botworld.tick: the bot stands in its shop's pad (inside): what it came for, once."""
    plan = d.errand
    d.errand_on = True
    rest_now(cid, now)
    if cid in _busy:
        return
    _busy.add(cid)
    try:
        asyncio.get_running_loop().create_task(_do(cid, plan, d, log))
    except RuntimeError:
        _busy.discard(cid)


async def _do(cid, plan, d, log):
    try:
        text = await act(cid, plan)
        if text and log:
            log(f'bot shop: {text}')
    except Exception as e:
        if log:
            log(f'bot shop: {cid} {plan[0]} failed: {e!r}')
    finally:
        _busy.discard(cid)


async def _player(cid):
    from . import player
    b = _info.get(cid)
    name = b['name'] if b else None
    if name is None:
        db = context.db
        r = await db.row("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
        name = str(r[0]) if r else None
    p = await player.load(name) if name else None
    return p if p is not None and p.char.cid == cid else None


async def give_car(p, car_type, color, grade, carid_key=True):
    """A new car (not driven) for the bot p, with its key item. -> car id or None."""
    from .cars import GIVE_CAR_SQL
    from .items import new_item
    t, db, c = context.data, context.db, p.char
    up = t.upgrade.get((car_type, grade)) or t.upgrade.get((car_type, start_grade(car_type)))
    if not up:
        return None
    r = await db.row(GIVE_CAR_SQL, (db.server_id, c.cid, c.name, car_type, color, grade, float(up['capacity'])))
    car_id = int(r[0]) if r else -1
    if car_id <= 0:
        return None
    if carid_key:
        v = t.vehicles.get(car_type, {})
        key = t.item_info(t.item_index.get(v.get('File Name', '').rsplit('.', 1)[0], -1))
        if key:
            await new_item(p, key, 1, car_id)
    return car_id


async def act(cid, plan):
    """Do the plan (the bot is in the shop). -> a line for the log, or None."""
    from .items import add_money, new_item
    from . import botlobby
    t = context.data
    kind = plan[0]
    if kind == 'garage':
        ok = await botlobby.swap_car(cid, plan[1])
        return f'{cid} came out of the garage with its car {plan[1]}' if ok else None
    if kind == 'battle zone':
        from . import botzone
        room = await botzone.race_for(cid)
        return f'{cid} races in room {room.id}' if room is not None else None
    p = await _player(cid)
    if p is None:
        return None
    c = p.char
    if kind == 'parts shop':
        info = t.item_info(plan[1])
        if info is None or info.cost > c.mito or not await add_money(c, -info.cost):
            return None
        await new_item(p, info, 1, 0)
        return f'{c.name} bought {info.item_id} ({info.name}) for {info.cost} Mito at the parts shop'
    if kind == 'dealership':
        car_type = plan[1]
        price = car_price(car_type)
        if not price or price > c.mito or len(c.cars) >= GARAGE_SLOTS:
            return None
        if not await add_money(c, -price):
            return None
        from .botmake import colors
        col = rnd.choice(colors(car_type))['value']
        car_id = await give_car(p, car_type, col, bots.shop_grade(car_type))
        if car_id is None:
            await add_money(c, price)
            return None
        plans[cid] = ('garage', car_id)         # then it goes to drive it
        rest.pop(cid, None)
        return (f'{c.name} bought a {t.vehicles.get(car_type, {}).get("UI Name", car_type)} (car {car_id}) for {price}'
                f' Mito at the dealership')
    if kind == 'auction':
        from . import auction
        kd = auction.ITEMS if plan[2] == 'item' else auction.CARS
        async with auction.LOCK:
            x = await auction.listing(kd, plan[1])
            if x is None or x.state != auction.ON_SALE or x.price > c.mito or x.cid == cid:
                return None
            if not await add_money(c, -x.price):
                return None
            db = context.db
            await db.execute(auction.DELETE_SQL.format(table=kd.table), (db.server_id, x.serial))
        if kd is auction.ITEMS:
            it = x.item()
            info = t.item_info(it.table_idx)
            if info is None:
                return None
            await new_item(p, info, max(1, it.stack), it.random)
            what = f'{info.name} x{max(1, it.stack)}'
        else:
            car = x.car()
            if car.car_type in AVOID_CARS:
                return None
            car_id = await give_car(p, car.car_type, car.color, car.grade)
            what = f'the car {t.vehicles.get(car.car_type, {}).get("UI Name", car.car_type)} V{car.grade}'
            if car_id is not None and car_score(car.car_type, car.grade) > 0:
                plans[cid] = ('garage', car_id)
                rest.pop(cid, None)
        return f'{c.name} bought {what} of {x.seller} for {x.price} Mito at the auction'
    return None
