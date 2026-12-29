"""Bots step 5: bots in the Auction House (from the Enhanced Rice Auction.cs), local only, off with the bots.

The three auctions: items, cars ([auction] cars) and drift items ([auction] drift_items; user 2026-12-05 "pode
colocar dos carros e drift no leilao"). Every minute (one loop for the server, started with the server, the first
stock 10 s after it; emulator.ini [bots] auction = 1):

- stock: the bots keep listings on sale under their own CID / name, as a player's listing (auction.py), with nothing
  in their inventory (INVENIDX, and a car's CARID, = the listing's serial; no client holds it):
  items [bots] auction_stock (100; user: at most 100 items, 20 cars): ItemClient parts / option parts and
    UseItemClient shop items with a price (column
    cost), tradeable, not grade H, not docking, an ASCII name without "test" (a "신뎀_Test" part showed "??_Test",
    user); a part's random base rolled as a drop (items.roll_base), stacks of usable items 1-10; price = cost x count
    x 0.9-1.5;
  cars auction_cars (20): dealership cars (VehicleList PlayerCar, Support 1, Sellable 1) with a key item, at their
    start grade +0..3 (45 / 30 / 17 / 8 %), a full tank, 0-3000 km; price = the dealership's (VehicleUpgrade Price
    at that grade) x 0.85-1.3; the buyer gets it through auction_car_buy (AUCTIONCNT 1: it cannot be resold);
  drift items auction_drift (12): G Coin looks items of the drift shop (paints, neons, tint, decals in white, aero,
    ducts, spoilers, tyres; DRIFT_CATEGORIES) for one of their periods (7 / 30 / 90 days or for good), the period
    counted from the listing (CTIME = now); price = G Coin price x [bots] drift_coin (1500) x 0.9-1.4.
  A listing stays [bots] auction_min .. auction_max minutes (30 .. 60, by its serial; user: the items change every
  30-60 minutes), then a new one takes its place. The seller: a "comerciante" bot six times out of ten. The
  registrations count in SKID_AUCTIONMILEAGE_TB.
- a bot listing that a player bought (state 2) is deleted at once (auction.sold -> sold_to_player: the bot collects,
  and thanks the buyer in the general chat); expired ones and those of items no longer in the pool are deleted;
  1 %/min a bot listing is bought by another bot (the stock turns over).
- a player's listing (any of the three) on sale for 2 minutes or more is bought by a bot with a chance a minute by
  its price against the shop's (reference): <= 70 % 30 %, <= 100 % 12 %, <= 150 % 5 %, <= 300 % 1.5 %, more 0.2 %;
  unknown: 2 %. As a player's purchase (auction.claim): state 2, BUYNUM / SELLNUM, the seller's GC_AuctionSuccess
  license count from 20k Mito, the "sold" message to the seller if online, who collects with Complete as usual; the
  buying bot says so in the seller's general chat.
- botchat: one kind of general chat line is a bot advertising one of its listings ("Vendendo ... no leilao").
- the players' listings sold (to a bot here, to a player in auction.claim) are kept for the launcher: control port
  command auctionsales [ID] (sales_text); the launcher asks it once a minute and shows a notice card per sale.
"""
import asyncio
import random

from .. import context
from . import bots

rnd = random.Random()
BOT_LISTINGS = ("SELECT REGID, CID, CNAME, ITEMID, STATE, extract(epoch FROM GETDATE() - REGDATE)::bigint FROM"
                " {table} WHERE SERVERID=%s AND CID IN ({cids})")
_pool = None
_task = None
_seen = set()                      # player listings already logged
SALES = []                         # the players' listings sold (by a bot or a player): control port auctionsales
_sale_id = 0


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def on():
    return bots.enabled() and bool(setting('auction', 1))


def pool():
    """[(ItemInfo, max count)] the bots may list."""
    global _pool
    if _pool is None:
        from ..data import DOCK_TYPE, USE_TYPE
        t = context.data
        _pool = []
        for item_id, idx in t.item_index.items():
            info = t.item_info(idx)
            if not info or info.cost <= 0 or not info.tradeable or info.grade == 'H' or info.kind == 'car':
                continue
            name = info.name or ''
            if not name.isascii() or 'test' in name.lower() or 'test' in item_id.lower():   # "신뎀_Test" (user)
                continue
            if info.type == USE_TYPE:
                if info.shop:
                    _pool.append((info, min(10, max(1, info.stack_max))))
            elif info.type < DOCK_TYPE and not item_id.startswith('dock_'):
                _pool.append((info, 1))
    return _pool


def lifetime(serial):
    """Seconds a bot listing stays on sale: [bots] auction_min .. auction_max minutes (30 .. 60; user 2026-12-05
    "Cada 30-60 minutos, vai mudando os itens"), fixed per serial."""
    lo = max(1, int(setting('auction_min', 30)))
    hi = max(lo, int(setting('auction_max', 60)))
    return 60 * (lo + int(serial) * 7919 % (hi - lo + 1))


def shop_price(info, count):
    return info.cost * max(1, count) if info and info.cost > 0 else 0


def buy_chance(price, ref):
    if ref <= 0:
        return 0.02
    r = price / ref
    for limit, chance in ((0.7, 0.30), (1.0, 0.12), (1.5, 0.05), (3.0, 0.015)):
        if r <= limit:
            return chance
    return 0.002


async def bot_rows():
    """{cid: (name, personality)} of the bots."""
    db = context.db
    rows = await db.rows("SELECT CID, CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%'"
                         " AND STATE='P'", (db.server_id,))
    from .botchat import profile
    return {int(r[0]): (str(r[1]), profile(str(r[1])).get('personality', '')) for r in rows}


CAR_GRADES = (0.45, 0.3, 0.17, 0.08)          # a bot's car: its start grade, +1, +2, +3 (lower more often)
DRIFT_CATEGORIES = {'PAINT', 'PAINTHIGHGLOSS', 'UNDERNEON', 'WINDOWTINTING', 'DECAL', 'AERO', 'AEROWING', 'Air Duct',
                    'SPOILER', 'TIRE', 'TIREWHEEL', 'BOOSTERWING'}
PERIODS = ('7D', '30D', '90D', '0D')
_car_pool = None
_drift_pool = None


def car_pool():
    """[car type]: player cars the client has (VehicleList PlayerCar, Support 1) sold in the dealership (Sellable 1),
    with a key item (gotcha.car_key) and a price row."""
    global _car_pool
    if _car_pool is None:
        from .cars import start_grade
        from .gotcha import car_key
        t = context.data
        _car_pool = [k for k, v in t.vehicles.items()
                     if v.get('Desc') == 'PlayerCar' and v.get('Support', '1') == '1' and v.get('Sellable') == '1'
                     and car_key(k) and t.upgrade.get((k, start_grade(k)), {}).get('price')]
    return _car_pool


def car_price(car_type, grade):
    """The dealership's price of the car at that grade (VehicleUpgrade Price), or 0."""
    return int((context.data.upgrade.get((car_type, grade)) or {}).get('price') or 0)


def drift_pool():
    """[(VShop UniqueId, [(days, G Coin price)])]: G Coin drift items on sale in the drift shop (Support 1, SellStage 1,
    CloseStage 0, UseHancoin 1) of the looks categories (DRIFT_CATEGORIES: paints, neons, tint, decals, aero, ducts,
    spoilers, tyres; no number plates, gloss tyres, car remodeling or items that do something), with a VisualItem row."""
    global _drift_pool
    if _drift_pool is None:
        t = context.data
        _drift_pool = []
        for uid, r in t.vshop.items():
            if (r.get('Support') != '1' or r.get('SellStage') != '1' or r.get('CloseStage') != '0'
                    or r.get('UseHancoin') != '1' or r.get('Category') not in DRIFT_CATEGORIES or uid not in t.visuals):
                continue
            prices = []
            for p in PERIODS:
                try:
                    coin = int(r.get('$Price ' + p) or 0)
                    days = 0 if p == '0D' else int(r.get('Period ' + p) or 0)
                except ValueError:
                    continue
                if coin > 0 and (days or p == '0D'):
                    prices.append((days, coin))
            if prices:
                _drift_pool.append((uid, prices))
    return _drift_pool


def drift_price(item_id, period):
    """The drift item's value in Mito: its G Coin price for that period x [bots] drift_coin (1500 Mito a coin), or 0."""
    t = context.data
    uid = t.visual_index.get(item_id, 0)
    for u, prices in drift_pool():
        if u == uid:
            for days, coin in prices:
                if days == period:
                    return coin * int(setting('drift_coin', 1500))
            return min(c for _, c in prices) * int(setting('drift_coin', 1500))
    return 0


async def new_listing(kind, seller):
    """One listing of a bot: seller (cid, name). -> the listing's serial, or None."""
    from .auction import CARS, DRIFT, count_up_cid, next_serial
    db = context.db
    if kind is CARS:
        cars = car_pool()
        if not cars:
            return None
        from .cars import start_grade
        from .gotcha import car_key
        car_type = rnd.choice(cars)
        g0 = start_grade(car_type)
        grade = min(9, g0 + rnd.choices(range(len(CAR_GRADES)), weights=CAR_GRADES)[0])
        while grade > g0 and not car_price(car_type, grade):
            grade -= 1
        up = context.data.upgrade.get((car_type, grade)) or {}
        price = max(100, int(car_price(car_type, grade) * rnd.uniform(0.85, 1.3)) // 100 * 100)
        serial = await next_serial(CARS)
        await db.execute("INSERT INTO SKID_AUCTIONCAR_TB(SERVERID, CID, CNAME, REGID, ITEMID, INVENIDX, CARID, CARTYPE,"
                         " BASECOLOR, NGRADE, NSLOT, FMITRON, FKMH, PRICE, STATE) VALUES"
                         " (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1)",
                         (db.server_id, seller[0], seller[1], serial, car_key(car_type), serial, serial, car_type, 0,
                          grade, 0, int(float(up.get('capacity') or 0)), rnd.randint(0, 3000), price))
    elif kind is DRIFT:
        items = drift_pool()
        if not items:
            return None
        from .. import now
        uid, prices = rnd.choice(items)
        days, coin = rnd.choice(prices)
        vis = context.data.visuals[uid]
        text = '-1' if context.data.vshop[uid].get('Category') == 'DECAL' else ''   # a decal's colour (ARGB): white
        price = max(100, int(coin * int(setting('drift_coin', 1500)) * rnd.uniform(0.9, 1.4)) // 100 * 100)
        serial = await next_serial(DRIFT)
        t0 = now()
        await db.execute("INSERT INTO SKID_AUCTIONVS_TB(SERVERID, CID, CNAME, REGID, ITEMID, INVENIDX, ITEM_DATA, PERIOD,"
                         " CTIME, UTIME, PRICE, STATE) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1)",
                         (db.server_id, seller[0], seller[1], serial, vis.item_id, serial, text, days, t0, t0, price))
    else:
        from .auction import ITEMS
        from .items import roll_base
        p = pool()
        if not p:
            return None
        info, most = rnd.choice(p)
        count = rnd.randint(1, most)
        price = max(10, int(shop_price(info, count) * rnd.uniform(0.9, 1.5)) // 10 * 10)
        serial = await next_serial(ITEMS)
        await db.execute("INSERT INTO SKID_AUCTION_TB(SERVERID, CID, CNAME, REGID, ITEMID, ITEMNUM, NRANDOM, NUPGRADE,"
                         " INVENIDX, PRICE, STATE, ASSIST_A, ASSIST_B, BOX, CTIME) VALUES"
                         " (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1,%s,%s,%s,%s)",
                         (db.server_id, seller[0], seller[1], serial, info.item_id, count, roll_base(info), 0, serial,
                          price, '', '', 0, 0))
    await count_up_cid(seller[0], seller[1], 'REGNUM')
    return serial


def kinds():
    """[(Kind, stock, allowed item ids)] of the auctions open (emulator.ini [auction] cars / drift_items)."""
    from .auction import CARS, DRIFT, ITEMS
    from .gotcha import car_key
    out = [(ITEMS, int(setting('auction_stock', 100)), {info.item_id for info, _ in pool()})]
    if context.auction_cars:
        out.append((CARS, int(setting('auction_cars', 20)), {car_key(k) for k in car_pool()}))
    if context.auction_drift:
        out.append((DRIFT, int(setting('auction_drift', 12)),
                    {context.data.visuals[u].item_id for u, _ in drift_pool()}))
    return out


def reference(x):
    """What a player's listing is worth to a bot: the shop's price (items cost x count, cars the dealership at its
    grade, drift items their G Coin price x drift_coin), 0 = unknown."""
    from .auction import CARS, DRIFT
    if x.kind is CARS:
        car = x.car()
        return car_price(car.car_type, car.grade)
    if x.kind is DRIFT:
        return drift_price(x.item_id, x.drift()[3])
    return shop_price(context.data.item_info(x.table_idx), x.count())


async def tick(log=None):
    """One minute of the bots' auction."""
    from . import auction
    from .auction import LOCK, ON_SALE, SOLD, EXPIRED, DELETE_SQL, CLAIM_SQL
    db = context.db
    who = await bot_rows()
    if not who:
        return
    await auction.expire_old()
    cids = list(who)
    traders = [c for c in cids if who[c][1] == 'comerciante'] or cids
    open_kinds = kinds()
    for kind, stock, allowed in open_kinds:
        async with LOCK:
            mine = await db.rows(BOT_LISTINGS.format(table=kind.table, cids=','.join(str(c) for c in who)),
                                 (db.server_id,))
            on_sale = 0
            for serial, cid, name, item_id, state, elapsed in mine:
                state = int(state)
                if (state in (SOLD, EXPIRED) or (state == ON_SALE and (rnd.random() < 0.01 or item_id not in allowed
                                                                         or int(elapsed or 0) >= lifetime(serial)))):
                    await db.execute(DELETE_SQL.format(table=kind.table), (db.server_id, serial))
                elif state == ON_SALE:
                    on_sale += 1
            for _ in range(max(0, stock - on_sale)):
                c = rnd.choice(traders) if rnd.random() < 0.6 else rnd.choice(cids)
                await new_listing(kind, (c, who[c][0]))
    # the players' listings
    for kind, _, _ in open_kinds:
        for x in await auction.listings(kind, ' AND a.STATE=1'):
            if x.cid in who:
                continue
            key = (kind.name, x.serial, x.cid)
            if log and key not in _seen:            # one line per player listing (user: did the bots see it?)
                _seen.add(key)
                log(f'bot auction: {x.seller!r} lists {kind.name} {x.serial} ({x.item_id}) for {x.price}; shop price'
                    f' {reference(x)}, a bot buys it with {buy_chance(x.price, reference(x)):.1%} a minute after 2 min'
                    f' (state {x.state}, listed {x.elapsed} s ago)')
            if x.state != ON_SALE or x.elapsed < 120:
                continue
            if rnd.random() >= buy_chance(x.price, reference(x)):
                continue
            buyer = rnd.choice(cids)
            async with LOCK:
                r = await db.row(CLAIM_SQL.format(table=kind.table), (db.server_id, x.serial, auction.period_seconds()))
                if not r or not r[0]:
                    continue
                await auction.count_up_cid(buyer, who[buyer][0], 'BUYNUM')
                await auction.count_up_cid(x.cid, x.seller, 'SELLNUM')
                if x.price >= auction.AUCTION_MIN:
                    from .licenses import count_cid
                    await count_cid(x.cid, 'AuctionSuccess')
            auction.tell_seller(kind, x)
            record_sale(kind, x, who[buyer][0])
            s = auction.seller_session(x.cid)
            if s:
                s.log.note(f'auction: the bot {who[buyer][0]!r} bought {kind.name} {x.serial} ({x.item_id}) for {x.price}')
                from .botchat import say_later
                say_later(s, 2.0, 'channel', who[buyer][0],
                          rnd.choice(["Comprei seu {i} no leilao por {m} mito. Valeu, {p}!",
                                      "Peguei aquele {i} que voce anunciou. Negocio fechado, {p}!",
                                      "{i} por {m}? Comprei! Passa no leilao pra pegar seu mito, {p}."])
                          .format(i=x.name(), m=x.price, p=s.state['player'].char.name))
            elif log:
                log(f'auction: the bot {who[buyer][0]!r} bought {kind.name} {x.serial} ({x.item_id}) of {x.seller!r}'
                    f' for {x.price}')


def record_sale(kind, x, buyer):
    """A player's listing sold: kept (the last 50) for the launcher's notices (admin 'auctionsales'; user 2026-12-05:
    "notificar quando alguem comprou no launcher")."""
    global _sale_id
    _sale_id += 1
    name = x.name()
    if kind.name == 'car':
        name = f'{name} V{x.car().grade}'
    elif x.count() > 1:
        name = f'{x.count()}x {name}'
    SALES.append((_sale_id, kind.name, x.seller, name, x.price, buyer))
    del SALES[:-50]


def sales_text(after=0):
    """'auctionsales [ID]': the sales after ID, one per line: id<TAB>kind<TAB>seller<TAB>item<TAB>price<TAB>buyer; the
    first line 'last N' (the newest id, also with no sale after ID)."""
    lines = [f'last {_sale_id}']
    for sid, kind, seller, item, price, buyer in SALES:
        if sid > after:
            lines.append('\t'.join(str(v).replace('\t', ' ') for v in (sid, kind, seller, item, price, buyer)))
    return '\n'.join(lines)


async def sold_to_player(session, kind, x):
    """auction.auction_buy: a bot's listing that a player bought: the bot collects at once and says thanks."""
    from .auction import DELETE_SQL, LOCK
    if not bots.enabled() or not await bots.is_bot(x.cid):
        return False
    db = context.db
    async with LOCK:
        await db.execute(DELETE_SQL.format(table=kind.table), (db.server_id, x.serial))
    from .botchat import chat_on, say_later
    if chat_on():
        say_later(session, 2.0, 'channel', x.seller,
                  rnd.choice(["Valeu pela compra, {p}! Bom proveito.", "Vendido! Obrigado, {p}.",
                              "Negocio fechado, {p}! Volta sempre."]).format(p=session.state['player'].char.name))
    return True


async def ad():
    """botchat: (bot name, line) advertising one of the bots' listings, or None."""
    from .auction import CARS, listings
    who = await bot_rows()
    found = []
    for kind, _, _ in kinds():
        found += [x for x in await listings(kind, ' AND a.STATE=1') if x.cid in who]
    if not found:
        return None
    x = rnd.choice(found)
    n = f'{x.count()}x {x.name()}' if x.count() > 1 else x.name()
    if x.kind is CARS:
        n = f'{x.name()} V{x.car().grade}'
    return x.seller, rnd.choice(["Vendendo {n} por {m} mito no leilao!", "Ta no leilao: {n}, {m} mito. Corre!",
                                 "Anunciei {n} no leilao por {m}. Quem quer?"]).format(n=n, m=x.price)


async def loop(log):
    log('bot auction: running (one round a minute)')
    first = True
    while True:
        await asyncio.sleep(10 if first else 60)    # the first stock right after the server starts
        first = False
        if not on():
            continue
        try:
            await tick(log)
        except Exception as e:                  # never stop the loop
            log(f'bot auction: {e!r}')


def start(log):
    """The server's loop: started with the server (__main__.run, user: the bots list as soon as the server is up,
    before anyone enters the game); a game session starts it again if it stopped."""
    global _task
    if _task is None or _task.done():
        _task = asyncio.ensure_future(loop(log))
