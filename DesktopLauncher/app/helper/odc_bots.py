"""openDC Launcher: the bots menu (the account window's "Bots" button), on the server's own tables.

The bots are characters of accounts '_bot<n>' (the emulator's game/bots.py; no MEUSERMT row, nobody logs in with them,
never online). Commands (req: id = the player's account, cid = the player's character):
  bots_friends   the bots that are friends of the character (SKID_FRIEND_TB 'F' or asked) -> {bots: [...], made: n}
                 (each with made: the runner made it, SKID_BOTMADE_TB of the emulator's botmake)
  bots_all       every bot (only for a GM account: the helper checks the admin list) -> {bots: [...]}
  bots_car       a car from one to the other: dir 'give' (the player's car -> the bot) or 'take' (the bot's -> the
                 player), car = the giver's CarID, bot = the bot's cid. As the auction moves a car (odc_auc): not the
                 player's current car, no parts on it (car_parts), not listed in the auction; its drift items bound to it
                 go (deleted, as an auctioned car's); the car key goes with it. A bot keeps at least one car (its
                 current car moves to another one). The receiver's garage must have room (8 cars a floor).
  bots_item      an inventory item (not on a car, not on auction, not bound): dir 'give' / 'take', inv = its INVENIDX
                 at the giver, count (a stack splits).
The bot's inventory and cars use the account window's own inventory / garage (inv, inv_do, char) with the bot's
account id: odc_helper lets '_bot' accounts through for those.
"""
from odc_auc import NEXT_GID_SQL, INSERT_ITEM_SQL
from odc_inv import Data

BOT_WHERE = "memberid LIKE '\\_bot%%' AND state = 'P'"
BOT_WHERE_A = "a.memberid LIKE '\\_bot%%' AND a.state = 'P'"


def bot_rows(rows, sid, extra='', args=()):
    names = {}
    out = []
    for c, n, lv, mem, tid, car, grade, ncars, ava in rows(
            "SELECT a.cid, a.cname, a.nlevel, a.memberid, a.teamid, k.cartype, k.nupgrade,"
            " (SELECT count(*) FROM skid_car_tb x WHERE x.serverid = a.serverid AND x.cid = a.cid), a.avatar"
            " FROM skid_character_tb a LEFT JOIN skid_car_tb k ON k.serverid = a.serverid AND k.cid = a.cid AND k.carid = a.curcar"
            f" WHERE a.serverid = %s AND {BOT_WHERE_A}" + extra
            + " ORDER BY a.nlevel DESC, a.cname", (sid,) + tuple(args)):
        out.append({'cid': int(c), 'name': str(n), 'level': int(lv or 1), 'account': str(mem), 'team': int(tid or -1),
                    'car': int(car or 0), 'grade': int(grade or 1), 'cars': int(ncars or 0), 'avatar': int(ava or 1)})
    tids = {b['team'] for b in out if b['team'] > 0}
    if tids:
        for tid, tname in rows('SELECT tid, teamname FROM skid_team_tb WHERE serverid = %s AND tid = ANY(%s)', (sid, list(tids))):
            names[int(tid)] = str(tname)
    D = Data()
    for b in out:
        b['teamName'] = names.get(b['team'], '')
        b['carName'] = D.cars.get(b['car'], {}).get('name', f"#{b['car']}") if b['car'] else ''
    return out


def garage_room(one, sid, cid, vis):
    floors = 1 + int((one('SELECT hancoingarage FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, cid)) or [0])[0] or 0)
    g_uid = next((v['uid'] for v in vis.values() if v.get('item') == 'i_d_garage'), '-')
    floors += int((one('SELECT count(*) FROM skid_vsitem_tb WHERE serverid = %s AND cid = %s AND itemid IN (%s, %s)',
                       (sid, cid, 'i_d_garage', g_uid)) or [0])[0])
    ncars = int(one('SELECT count(*) FROM skid_car_tb WHERE serverid = %s AND cid = %s', (sid, cid))[0])
    return ncars < floors * 8


def move_car(sid, src, dst, car_id, cur, rows, one, src_is_bot):
    D = Data()
    s = one('SELECT cname, curcar FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, src))
    d = one('SELECT cname, partinvenidx FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, dst))
    if not s or not d:
        return {'error': 'no_char'}
    car = one('SELECT cartype, color, nupgrade, slot, mitron, km FROM skid_car_tb WHERE serverid = %s AND cid = %s AND carid = %s',
              (sid, src, car_id))
    if not car:
        return {'error': 'no_car'}
    if one('SELECT 1 FROM skid_item_tb WHERE serverid = %s AND cid = %s AND carid = %s AND (state::bigint & 65535) = 1',
           (sid, src, car_id)):
        return {'error': 'car_parts'}
    if one("SELECT 1 FROM information_schema.tables WHERE lower(table_name) = 'skid_auctioncar_tb'") and \
            one('SELECT 1 FROM skid_auctioncar_tb WHERE serverid = %s AND cid = %s AND carid = %s', (sid, src, car_id)):
        return {'error': 'auc_car_use'}
    if int(s[1] or 0) == car_id:
        if not src_is_bot:
            return {'error': 'car_current'}
        other = one('SELECT carid FROM skid_car_tb WHERE serverid = %s AND cid = %s AND carid <> %s ORDER BY carid LIMIT 1',
                    (sid, src, car_id))
        if not other:
            return {'error': 'bot_last_car'}
        cur.execute('UPDATE skid_character_tb SET curcar = %s WHERE serverid = %s AND cid = %s', (int(other[0]), sid, src))
    if not garage_room(one, sid, dst, D.visuals()):
        return {'error': 'garage_full'}
    r = one('SELECT pc_skid_createcar(%s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (sid, dst, str(d[0]), int(car[0]), int(car[1] or 0), int(car[2] or 1), 0, int(car[4] or 0), int(car[5] or 0)))
    new_id = int(r[0] or -1) if r else -1
    if new_id <= 0:
        return {'error': 'no_char'}
    cur.execute('UPDATE skid_car_tb SET slot = %s WHERE serverid = %s AND cid = %s AND carid = %s', (int(car[3] or 0), sid, dst, new_id))
    model = D.cars.get(int(car[0]), {}).get('model', '')
    key = one('SELECT invenidx, itemid FROM skid_item_tb WHERE serverid = %s AND cid = %s AND state = 0 AND lower(itemid) = lower(%s)'
              ' AND nrandom IN (%s, 0) ORDER BY nrandom DESC LIMIT 1', (sid, src, model, car_id)) if model else None
    if key:
        cur.execute('DELETE FROM skid_item_tb WHERE serverid = %s AND cid = %s AND invenidx = %s', (sid, src, int(key[0])))
    key_id = str(key[1]) if key else model
    if key_id:                                  # the car's key, naming it (NRANDOM = CarID), for the receiver
        gid = int(one(NEXT_GID_SQL)[0])
        top = one('SELECT max(invenidx) FROM skid_item_tb WHERE serverid = %s AND cid = %s', (sid, dst))
        inv = max(int(d[1] or 0), int(top[0] or 0) if top else 0) + 1
        cur.execute(INSERT_ITEM_SQL, (sid, dst, str(d[0]), gid, 0, inv, key_id, 1, new_id, 0, 0, 0, '', '', 0))
    cur.execute('DELETE FROM skid_vsitem_tb WHERE serverid = %s AND cid = %s AND carid = %s', (sid, src, car_id))
    cur.execute('DELETE FROM skid_car_tb WHERE serverid = %s AND cid = %s AND carid = %s', (sid, src, car_id))
    cur.execute('UPDATE skid_character_tb SET numcar = numcar - 1 WHERE serverid = %s AND cid = %s AND numcar > 0', (sid, src))
    return {'car': new_id, 'name': D.cars.get(int(car[0]), {}).get('name', f'#{int(car[0])}'), 'to': str(d[0])}


def move_item(sid, src, dst, inv, count, cur, rows, one):
    """An inventory item (not on a car, not on auction, not bound) from one character to the other; a stack splits."""
    r = one('SELECT itemid, stacknum, carid, state, nrandom, nupgrade, assist_a, assist_b, box, ctime, belonging'
            ' FROM skid_item_tb WHERE serverid = %s AND cid = %s AND invenidx = %s', (sid, src, inv))
    d = one('SELECT cname, partinvenidx FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, dst))
    if not r or not d:
        return {'error': 'no_item'}
    if int(r[2] or 0) or (int(r[3] or 0) & 0xffff) != 0 or int(r[10] or 0):
        return {'error': 'auc_item'}
    stack = int(r[1] or 1)
    count = max(1, min(int(count or 1), stack))
    gid = int(one(NEXT_GID_SQL)[0])
    top = one('SELECT max(invenidx) FROM skid_item_tb WHERE serverid = %s AND cid = %s', (sid, dst))
    idx = max(int(d[1] or 0), int(top[0] or 0) if top else 0) + 1
    cur.execute(INSERT_ITEM_SQL, (sid, dst, str(d[0]), gid, 0, idx, str(r[0]), count, int(r[4] or 0), 0, int(r[5] or 0), 0,
                                  r[6] or '', r[7] or '', int(r[9] or 0)))
    if int(r[8] or 0):
        cur.execute('UPDATE skid_item_tb SET box = %s WHERE serverid = %s AND cid = %s AND invenidx = %s', (int(r[8]), sid, dst, idx))
    if count >= stack:
        cur.execute('DELETE FROM skid_item_tb WHERE serverid = %s AND cid = %s AND invenidx = %s', (sid, src, inv))
    else:
        cur.execute('UPDATE skid_item_tb SET stacknum = %s WHERE serverid = %s AND cid = %s AND invenidx = %s',
                    (stack - count, sid, src, inv))
    return {'name': str(r[0]), 'count': count, 'to': str(d[0])}


def run(cmd, req, sid, cid, cur, rows, one, gm):
    if cmd == 'bots_all':
        if not gm:
            return {'error': 'not_gm'}
        return {'bots': bot_rows(rows, sid)}
    if cmd == 'bots_friends':
        also = int(req.get('bot', 0) or 0)      # a party bot clicked over the game (not always a friend)
        out = bot_rows(rows, sid, " AND (a.cid IN (SELECT fcid FROM skid_friend_tb WHERE serverid = %s AND cid = %s"
                                  " AND fstate IN ('F', 'R')) OR a.cid = %s)", (sid, cid, also))
        # the bots this runner made (the emulator's botmake, "Criar bot"): marked in the list
        made = set()
        if (one("SELECT to_regclass('skid_botmade_tb')") or [None])[0]:
            made = {int(r[0]) for r in rows('SELECT bcid FROM skid_botmade_tb WHERE serverid = %s AND cid = %s', (sid, cid))}
        for b in out:
            b['made'] = b['cid'] in made
        return {'bots': out, 'made': len([b for b in out if b['made']])}
    if cmd in ('bots_car', 'bots_item'):
        bot = int(req.get('bot', 0))
        b = one(f"SELECT 1 FROM skid_character_tb WHERE serverid = %s AND cid = %s AND {BOT_WHERE}", (sid, bot))
        if not b:
            return {'error': 'no_bot'}
        friend = one("SELECT 1 FROM skid_friend_tb WHERE serverid = %s AND cid = %s AND fcid = %s AND fstate IN ('F', 'R')",
                     (sid, cid, bot))
        if not friend and not gm:
            return {'error': 'not_friend'}
        if cmd == 'bots_item':
            inv, count = int(req.get('inv', 0)), int(req.get('count', 1) or 1)
            if req.get('dir') == 'give':
                return move_item(sid, cid, bot, inv, count, cur, rows, one)
            return move_item(sid, bot, cid, inv, count, cur, rows, one)
        car = int(req.get('car', 0))
        if req.get('dir') == 'give':
            return move_car(sid, cid, bot, car, cur, rows, one, False)
        return move_car(sid, bot, cid, car, cur, rows, one, True)
    return {'error': 'bad_cmd'}
