"""Bots: the launcher's bot window while the player is in the game (user 2026-12-06: the arrow over the game's left
side with the party's bots; clicking one opens its window to swap cars and items). Local only, control port only.

With the game closed the launcher changes the database itself (DesktopLauncher helper/odc_bots.py). With the player in
the game the server holds its character in memory, so the swaps go through here (admin `bottrade`, control port):

  bottrade party NAME                         the party's bots of the character NAME online: "cid<TAB>name<TAB>level<TAB>
                                              avatar<TAB>side (omd / roo)" lines (an empty reply: none / not online)
  bottrade carto NAME CARID BOTCID            the player's car to the bot: as the player selling it (cars.sell_car's
                                              rules and client messages: not the car in use, not on auction, no parts
                                              on it, not the last car; its keys and drift items go; 0x58 with price 0),
                                              then the same car (type, colour, grade, Mitron, km, slot) and its key for
                                              the bot, in the database
  bottrade carfrom NAME BOTCARID BOTCID       the bot's car to the player: as gmcar gives one (cars.create_car, its key,
                                              Gains -> 0x62), at the bot's grade and colour; the bot's row, key and drift
                                              items go; the bot keeps at least one car (its car in use moves)
  bottrade itemto NAME INVIDX COUNT BOTCID    a player's item (not on a car, not on auction, not bound) to the bot: as
                                              dropping it (0x194 + 0x192), the same item for the bot in the database
  bottrade itemfrom NAME BOTINV COUNT BOTCID  a bot's item to the player: new_item (0x192 NEW) with its upgrade, assist,
                                              box and time; the bot's stack shrinks or goes
Every command checks that BOTCID is a bot of the player's party (bots.party_of) or a bot friend (SKID_FRIEND_TB).
"""
import struct

from ...wire import Frame
from .. import context
from . import bots
from .login import send

NEXT_GID_SQL = "UPDATE SKID_SEQUENCE_TB SET item_sq1=item_sq1+1 RETURNING item_sq1"
INSERT_SQL = "SELECT pc_skid_insertitem(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"


async def bot_char(cid):
    db = context.db
    r = await db.row("SELECT CNAME, CURCAR, PARTINVENIDX FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s"
                     " AND MEMBERID LIKE '\\_bot%%' AND STATE='P'", (db.server_id, cid))
    return (str(r[0]), int(r[1] or 0), int(r[2] or 0)) if r else None


async def mine(session, bot):
    """A bot the player may swap with: in his party or a friend."""
    p = session.state['player']
    party = bots.party_of(session)
    if party and any(b[0] == bot for b in party.bots):
        return True
    db = context.db
    return bool(await db.row("SELECT 1 FROM SKID_FRIEND_TB WHERE SERVERID=%s AND CID=%s AND FCID=%s AND FSTATE IN ('F','R')",
                             (db.server_id, p.char.cid, bot)))


async def bot_item(bot, name, inv, item_id, count, random=0, upgrade=0, assist_a='', assist_b='', box=0, ctime=0, belonging=0):
    """A new item row for the bot (its PARTINVENIDX moves on)."""
    db = context.db
    gid = int((await db.row(NEXT_GID_SQL))[0])
    top = await db.row("SELECT max(INVENIDX) FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, bot))
    idx = max(inv, int(top[0] or 0) if top else 0) + 1
    await db.execute(INSERT_SQL, (db.server_id, bot, name, gid, 0, idx, item_id, count, random, 0, upgrade, belonging,
                                  assist_a or '', assist_b or '', ctime or 0))
    if box:
        await db.execute("UPDATE SKID_ITEM_TB SET BOX=%s WHERE SERVERID=%s AND CID=%s AND INVENIDX=%s",
                         (box, db.server_id, bot, idx))
    return idx


def model_of(car_type):
    return ((context.data.vehicles.get(car_type) or {}).get('File Name') or '').rsplit('.', 1)[0]


async def car_to_bot(session, car_id, bot):
    from .items import REMOVED, DELETE_SQL, info_of, mod_list
    from .vshop import REMOVED as VS_REMOVED, destroy, vs_mod_list
    p = session.state['player']
    c, db = p.char, context.db
    b = await bot_char(bot)
    if not b:
        return False, 'no_bot'
    car = next((x for x in c.cars if x.car_id == car_id), None)
    if not car:
        return False, 'no_car'
    if car.rental or car.on_auction:
        return False, 'auc_car_use'
    if car_id == c.cur_car:
        return False, 'car_current'
    if len(c.cars) < 2:
        return False, 'car_current'
    if any(i.car_id == car_id for i in p.items):
        return False, 'car_parts'
    row = await db.row("SELECT CARTYPE, COLOR, NUPGRADE, SLOT, MITRON, KM FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s"
                       " AND CARID=%s", (db.server_id, c.cid, car_id))
    if not row:
        return False, 'no_car'
    r = await db.row("SELECT pc_skid_createcar(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                     (db.server_id, bot, b[0], int(row[0]), int(row[1] or 0), int(row[2] or 1), 0, int(row[4] or 0),
                      int(row[5] or 0)))
    new_id = int(r[0] or -1) if r else -1
    if new_id <= 0:
        return False, 'no_bot'
    await db.execute("UPDATE SKID_CAR_TB SET SLOT=%s WHERE SERVERID=%s AND CID=%s AND CARID=%s",
                     (int(row[3] or 0), db.server_id, bot, new_id))
    try:                                        # a car the player gave stays that car (botmake.repair_cars)
        from .botmake import keep_car
        await keep_car(bot, new_id, int(row[0]))
    except Exception as e:
        session.log.note(f'bottrade: car not kept: {e!r}')
    key = model_of(int(row[0]))
    if key:
        await bot_item(bot, b[0], b[2], key, 1, new_id)
    # the player's side, as sell_car without the money
    await db.execute("DELETE FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s", (db.server_id, c.cid, car_id))
    await db.execute("UPDATE SKID_CHARACTER_TB SET NUMCAR=NUMCAR-1 WHERE SERVERID=%s AND CID=%s AND NUMCAR>0",
                     (db.server_id, c.cid))
    c.cars = [o for o in c.cars if o.car_id != car_id]
    keys = [i for i in p.items if i.random == car_id and getattr(info_of(i), 'kind', '') == 'car']
    for k in keys:
        await db.execute(DELETE_SQL, (db.server_id, c.cid, k.inven_idx))
        p.items.remove(k)
    gone = [v for v in p.vsitems if v.car_id == car_id]
    if gone:
        await destroy(p, *gone)
        p.apply_paints()
    if keys:
        send(session, mod_list(*((k, REMOVED) for k in keys)))
    if gone:
        send(session, vs_mod_list(*((v, VS_REMOVED) for v in gone)))
    send(session, Frame(0x58, struct.pack('<II', car_id, 0)))
    name = (context.data.vehicles.get(car.car_type) or {}).get('UI Name', f'#{car.car_type}')
    session.log.note(f'bottrade: car {car_id} ({name} V{car.grade}) to the bot {b[0]!r} (its car {new_id})')
    return True, f'{name}\t{b[0]}'


async def car_from_bot(session, bot_car, bot):
    from .cars import create_car
    from .driftuse import Gains
    from .items import NEW, new_item
    p = session.state['player']
    db, t = context.db, context.data
    b = await bot_char(bot)
    if not b:
        return False, 'no_bot'
    row = await db.row("SELECT CARTYPE, COLOR, NUPGRADE FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s",
                       (db.server_id, bot, bot_car))
    if not row:
        return False, 'no_car'
    if await db.row("SELECT 1 FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s AND (STATE::bigint & 65535)=1",
                    (db.server_id, bot, bot_car)):
        return False, 'car_parts'
    if b[1] == bot_car:
        other = await db.row("SELECT CARID FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID<>%s ORDER BY CARID LIMIT 1",
                             (db.server_id, bot, bot_car))
        if not other:
            return False, 'bot_last_car'
    else:
        other = None
    car = await create_car(session, p, int(row[0]), int(row[2] or 1), int(row[1] or 0) or 0x01000002)
    if not car:
        return False, 'garage_full'
    gains = Gains()
    gains.cars.append(car)
    key = model_of(car.car_type)
    if key in t.item_index:
        gains.items.append((await new_item(p, t.item_info(t.item_index[key]), 1, car.car_id), NEW))
    gains.send(session, p)
    if other:
        await db.execute("UPDATE SKID_CHARACTER_TB SET CURCAR=%s WHERE SERVERID=%s AND CID=%s", (int(other[0]), db.server_id, bot))
    await db.execute("DELETE FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID=%s AND NRANDOM=%s AND lower(ITEMID)=lower(%s)",
                     (db.server_id, bot, bot_car, key))
    await db.execute("DELETE FROM SKID_VSITEM_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s", (db.server_id, bot, bot_car))
    await db.execute("DELETE FROM SKID_CAR_TB WHERE SERVERID=%s AND CID=%s AND CARID=%s", (db.server_id, bot, bot_car))
    try:
        from .botmake import forget_car
        await forget_car(bot, bot_car)
    except Exception:
        pass
    await db.execute("UPDATE SKID_CHARACTER_TB SET NUMCAR=NUMCAR-1 WHERE SERVERID=%s AND CID=%s AND NUMCAR>0", (db.server_id, bot))
    name = (t.vehicles.get(car.car_type) or {}).get('UI Name', f'#{car.car_type}')
    session.log.note(f'bottrade: the bot {b[0]!r} gave its car {bot_car} ({name} V{car.grade}): car {car.car_id}')
    return True, f'{name}\t{b[0]}'


async def item_to_bot(session, inv, count, bot):
    from .items import REMOVED, CHANGED, STACK_SQL, DELETE_SQL, mod_list
    p = session.state['player']
    db = context.db
    b = await bot_char(bot)
    if not b:
        return False, 'no_bot'
    it = next((i for i in p.items if i.inven_idx == inv), None)
    if not it or it.car_id or (it.state & 0xffff) == 4:
        return False, 'auc_item'
    if it.belonging:
        return False, 'auc_item'
    count = max(1, min(count, max(it.stack, 1)))
    await bot_item(bot, b[0], b[2], it.item_id, count, it.random, it.upgrade, it.assist_a, it.assist_b, it.box, it.ctime)
    it.stack -= count
    if it.stack > 0:
        await db.execute(STACK_SQL, (it.stack, db.server_id, p.char.cid, it.inven_idx))
        state = CHANGED
    else:
        await db.execute(DELETE_SQL, (db.server_id, p.char.cid, it.inven_idx))
        p.items.remove(it)
        state = REMOVED
    send(session, Frame(0x194, struct.pack('<IIi', it.table_idx, inv, count)))
    send(session, mod_list((it, state)))
    session.log.note(f'bottrade: {it.item_id} x{count} to the bot {b[0]!r}')
    return True, f'{it.item_id}\t{b[0]}'


async def item_from_bot(session, binv, count, bot):
    from .items import NEW, new_item, mod_list
    p = session.state['player']
    db, t = context.db, context.data
    b = await bot_char(bot)
    if not b:
        return False, 'no_bot'
    r = await db.row("SELECT ITEMID, STACKNUM, CARID, STATE, NRANDOM, NUPGRADE, ASSIST_A, ASSIST_B, BOX, CTIME, BELONGING"
                     " FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID=%s AND INVENIDX=%s", (db.server_id, bot, binv))
    if not r or int(r[2] or 0) or (int(r[3] or 0) & 0xffff) != 0:
        return False, 'auc_item'
    item_id, stack = str(r[0]), int(r[1] or 1)
    idx = t.item_index.get(item_id)
    info = t.item_info(idx) if idx is not None else None
    if not info:
        return False, 'auc_item'
    count = max(1, min(count, stack))
    it = await new_item(p, info, count, int(r[4] or 0))
    it.upgrade, it.assist_a, it.assist_b, it.box, it.ctime = int(r[5] or 0), r[6] or '', r[7] or '', int(r[8] or 0), int(r[9] or 0)
    await db.execute("UPDATE SKID_ITEM_TB SET NUPGRADE=%s, ASSIST_A=%s, ASSIST_B=%s, BOX=%s, CTIME=%s WHERE SERVERID=%s"
                     " AND CID=%s AND INVENIDX=%s", (it.upgrade, it.assist_a, it.assist_b, it.box, it.ctime, db.server_id,
                                                    p.char.cid, it.inven_idx))
    if count >= stack:
        await db.execute("DELETE FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID=%s AND INVENIDX=%s", (db.server_id, bot, binv))
    else:
        await db.execute("UPDATE SKID_ITEM_TB SET STACKNUM=%s WHERE SERVERID=%s AND CID=%s AND INVENIDX=%s",
                         (stack - count, db.server_id, bot, binv))
    send(session, mod_list((it, NEW)))
    session.log.note(f'bottrade: {item_id} x{count} from the bot {b[0]!r}')
    return True, f'{item_id}\t{b[0]}'


async def control(find, args):
    """admin `bottrade` -> (done, reply)."""
    usage = ('usage: bottrade party NAME | carto NAME CARID BOTCID | carfrom NAME BOTCARID BOTCID | '
             'itemto NAME INVIDX COUNT BOTCID | itemfrom NAME BOTINV COUNT BOTCID')
    if len(args) < 2:
        return False, usage
    what, name = args[0].lower(), args[1]
    session = find(name)
    if what == 'party':
        party = bots.party_of(session) if session else None
        if not party:
            return True, ''
        out = []
        for b in party.bots:              # its face in the launcher: avatar and side (GUILDTYPE 1: Roo, else Omd)
            r = await context.db.row("SELECT AVATAR, GUILDTYPE FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s",
                                     (context.db.server_id, b[0]))
            av, side = (int(r[0] or 1), 'roo' if int(r[1] or 0) == 1 else 'omd') if r else (b[2] or 1, 'omd')
            out.append(f'{b[0]}\t{b[1]}\t{b[3]}\t{av}\t{side}')
        return True, '\n'.join(out)
    if not session or not session.state.get('player'):
        return False, 'not_online'
    try:
        nums = [int(x) for x in args[2:]]
    except ValueError:
        return False, usage
    if not nums or not await mine(session, nums[-1]):
        return False, 'not_friend'
    if what == 'carto' and len(nums) == 2:
        return await car_to_bot(session, nums[0], nums[1])
    if what == 'carfrom' and len(nums) == 2:
        return await car_from_bot(session, nums[0], nums[1])
    if what == 'itemto' and len(nums) == 3:
        return await item_to_bot(session, nums[0], nums[1], nums[2])
    if what == 'itemfrom' and len(nums) == 3:
        return await item_from_bot(session, nums[0], nums[1], nums[2])
    return False, usage
