"""Bots: their cars' paint and drift shop looks kept in the database, so the game and the launcher show the same car
(user 2026-12-06: the launcher's garage showed the bots' cars plain white while the game drew them painted, with neon,
spoilers and wheels: "tem que sincronizar os itens do bot com launcher, pintura e pecas visual").

- sync(log), at the server's start (after bots.shop_cars): a bot whose car in use has no drift item on it gets the looks
  the game drew for it until now (botcity.bot_visuals + bot_paint, fixed per bot) as real drift items, on that car
  (SKID_VSITEM_TB, STATE 1, CARID = its car, PERIOD 0 = for good): wheels, neon (its colour as the item text, decimal
  RGB), decal (its ARGB colour as the item text, signed decimal), spoiler, air duct, bumper, hood, flame, roof item; a
  glossy RGB paint (category 32, the colour as the item text, decimal RGB: player.apply_paints) and a window tint (3)
  when it has one. A bot that already has drift items on its car (the player put some on in the launcher) is left as
  it is.
- visual_block(cid): the bot's XiVisualItem from those rows (misc.visual_item, as for a player); no rows: none for a bot
  written once (DONE_FILE), else None (the game falls back to the generated looks).
- paints(): {cid: (colour, tint)} of every bot from those rows (0x83RRGGBB / 0x82RRGGBB), read every PAINT_REFRESH s
  (botworld's loop): botcity.bot_paint uses it before its generated colour.
"""
import os
import struct
import time
from types import SimpleNamespace

from .. import context

PAINT_REFRESH = 30.0
# the bots whose looks were written once (sync): with no drift item on their car afterwards (the player took them off
# in the launcher) they stay plain in the game too, and are not written again (Emulator/bot_looks.txt, a cid a line)
DONE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'bot_looks.txt')
_done = None


def done():
    global _done
    if _done is None:
        try:
            with open(DONE_FILE, encoding='utf-8') as f:
                _done = {int(x) for x in f.read().split() if x.isdigit()}
        except OSError:
            _done = set()
    return _done


def mark_done(cids):
    done().update(cids)
    try:
        with open(DONE_FILE, 'w', encoding='utf-8') as f:
            f.write('\n'.join(str(c) for c in sorted(done())) + '\n')
    except OSError:
        pass
_paints = {}
_paints_at = 0.0

ROWS_SQL = ("SELECT a.CID, a.CNAME, a.NLEVEL, a.CURCAR, k.CARTYPE FROM SKID_CHARACTER_TB a JOIN SKID_CAR_TB k"
            " ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
            " WHERE a.SERVERID=%s AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'")
VS_SQL = ("SELECT v.CID, v.ITEMID, v.ITEM_DATA, v.INVENIDX FROM SKID_VSITEM_TB v JOIN SKID_CHARACTER_TB a"
          " ON a.SERVERID=v.SERVERID AND a.CID=v.CID AND a.CURCAR=v.CARID"
          " WHERE v.SERVERID=%s AND v.STATE=1 AND a.MEMBERID LIKE '\\_bot%%' AND a.STATE='P'")


def fits(vis, car_type):
    return not vis.cars or car_type in vis.cars


def vis_of(category, index, car_type):
    t = context.data
    found = [v for v in t.visuals.values() if v.category == category and v.index == index and fits(v, car_type)]
    return found[0] if found else None


def paint_item(car_type):
    """A glossy RGB paint (category 32) that fits the car, else a colour (1)."""
    t = context.data
    for cat in (32, 1):
        found = sorted((v for v in t.visuals.values() if v.category == cat and fits(v, car_type)), key=lambda v: v.uid)
        named = [v for v in found if 'paint' in (v.name or '').lower()]
        if named or found:
            return (named or found)[0]
    return None


def looks_of(cid, car_type, level):
    """[(VisualItem row, item text)] of the looks the game generated for this bot."""
    from .botcity import bot_visuals, bot_paint
    from .misc import VISUAL_OFFSETS, DECAL_COLOUR, NEON_COLOUR
    block = bot_visuals(cid, car_type, level)
    out, seen = [], set()
    for cat, off in sorted(VISUAL_OFFSETS.items()):
        if off in seen:
            continue
        n, = struct.unpack_from('<h', block, off)
        if n <= 0:
            continue
        vis = vis_of(cat, n, car_type)
        if not vis:
            continue
        seen.add(off)
        text = ''
        if cat == 2:
            text = str(struct.unpack_from('<I', block, NEON_COLOUR)[0] & 0xffffff)
        elif cat == 11:
            text = str(struct.unpack_from('<i', block, DECAL_COLOUR)[0])
        out.append((vis, text))
    colour, tint = bot_paint(cid, generated=True)
    p = paint_item(car_type)
    if p:
        out.append((p, str(colour & 0xffffff)))
    if tint:
        tv = next((v for v in context.data.visuals.values() if v.category == 3 and fits(v, car_type)), None)
        if tv:
            out.append((tv, str(tint & 0xffffff)))
    return out


async def sync(log=print):
    """Write the generated looks of the bots without drift items on their car (see the module text). -> bots written."""
    from .items import NEXT_GID_SQL
    from .vshop import INSERT_SQL
    from .. import now
    db = context.db
    sid = db.server_id
    have = {int(r[0]) for r in await db.rows(VS_SQL, (sid,))}
    try:                                        # the bots a runner made start plain (botmake): never generated looks
        from .botmake import all_made
        mark_done(await all_made())
    except Exception as e:
        log(f'bots: made bots: {e!r}')
    written = 0
    for cid, name, level, car_id, car_type in await db.rows(ROWS_SQL, (sid,)):
        cid = int(cid)
        if cid in have or cid in done() or not car_type:
            continue
        top = await db.row("SELECT max(INVENIDX) FROM SKID_VSITEM_TB WHERE SERVERID=%s AND CID=%s", (sid, cid))
        inven = max(int(top[0] or 0) if top else 0, 61)
        for vis, text in looks_of(cid, int(car_type), int(level or 1)):
            gid = int((await db.row(NEXT_GID_SQL))[0])
            inven += 1
            await db.execute(INSERT_SQL, (sid, cid, str(name), gid, vis.item_id, inven, int(car_id), 1, text, 0, now(), 0))
        written += 1
        mark_done([cid])
    mark_done(have)
    if written:
        log(f'bots: {written} bots got their looks as drift items (paint, wheels, neon, parts) for the launcher')
    global _paints_at
    _paints_at = 0.0
    return written


async def rows_of(cid):
    db = context.db
    return await db.rows("SELECT v.ITEMID, v.ITEM_DATA, v.INVENIDX, a.CURCAR, k.CARTYPE FROM SKID_VSITEM_TB v"
                         " JOIN SKID_CHARACTER_TB a ON a.SERVERID=v.SERVERID AND a.CID=v.CID AND a.CURCAR=v.CARID"
                         " JOIN SKID_CAR_TB k ON k.SERVERID=a.SERVERID AND k.CID=a.CID AND k.CARID=a.CURCAR"
                         " WHERE v.SERVERID=%s AND v.CID=%s AND v.STATE=1", (db.server_id, cid))


async def visual_block(cid):
    """The bot's XiVisualItem from its drift item rows; None without rows (the generated looks), or no looks at all
    for a bot whose looks were written once (done: the player took them off)."""
    from .misc import visual_item, VISUAL_2011
    from .records import VisualItem
    rows = await rows_of(cid)
    if not rows:
        return bytes(VISUAL_2011) if int(cid) in done() else None
    t = context.data
    car = SimpleNamespace(car_id=int(rows[0][3]), car_type=int(rows[0][4] or 0), aero_points=None)
    items = []
    for item_id, data, inven, car_id, _ in rows:
        uid = t.visual_index.get(str(item_id))
        if uid is None:
            continue
        vis = t.visuals.get(uid)
        if vis is not None and not fits(vis, car.car_type):
            continue        # a part for another car: the 2016 client crashes on it ("carmodel fail 5009", 2026-12-13)
        items.append(VisualItem(0, str(item_id), int(inven), int(car_id), 1, str(data or ''), 0, 0, 0, uid))
    try:
        from .botcity import safe_looks
        return safe_looks(visual_item(SimpleNamespace(car=car, vsitems=items)))
    except Exception:
        return None


async def refresh_paints(force=False):
    """{cid: (colour, tint)} from the bots' paint / tint drift items on their car (every PAINT_REFRESH s)."""
    global _paints, _paints_at
    if not force and time.monotonic() - _paints_at < PAINT_REFRESH:
        return _paints
    _paints_at = time.monotonic()
    t, db = context.data, context.db
    out = {}
    for cid, item_id, data, _ in await db.rows(VS_SQL, (db.server_id,)):
        uid = t.visual_index.get(str(item_id))
        vis = t.visuals.get(uid) if uid is not None else None
        text = str(data or '').strip()
        if not vis or not text.isdigit():
            continue
        rgb = int(text)
        if len(text) == 9 and rgb > 0xffffff:
            rgb = (int(text[:3]) & 0xff) << 16 | (int(text[3:6]) & 0xff) << 8 | (int(text[6:]) & 0xff)
        cur = out.get(int(cid), (None, 0))
        if vis.category in (1, 32):
            out[int(cid)] = (0x83000000 | (rgb & 0xffffff), cur[1])
        elif vis.category == 3:
            out[int(cid)] = (cur[0], 0x82000000 | (rgb & 0xffffff))
    _paints = out
    return out


def paint_of(cid):
    """(colour or None, tint) from the database, or None (not read / no paint item)."""
    return _paints.get(int(cid))
