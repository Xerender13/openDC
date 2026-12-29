"""openDC Launcher helper: account and character data straight from the openDC PostgreSQL database
(the same tables the emulator uses: MEUSERMT, SKID_CHARACTER_TB, SKID_CAR_TB, SKID_ITEM_TB, SKID_UNALISCOIN_TB)
and the admin list. Runs with the launcher's portable Python from the Emulator folder.

stdin: one JSON object {"db": {...}, "cmd": "...", ...}; stdout: one JSON object {"ok": true, ...} or {"ok": false, "error": ...}.
"""
import hashlib
import json
import os
import re
import sys

import pg8000.dbapi as pg

ID_RE = re.compile(r'^[A-Za-z0-9_.-]{1,32}$')
NAME_RE = re.compile(r'^[A-Za-z0-9_]{2,16}$')
BOT_NAME_RE = re.compile(r'^[A-Za-z0-9_]{3,12}$')     # the emulator's botmake.NAME_RE


def connect(d):
    return pg.connect(host='127.0.0.1', port=int(d['port']), user=d['user'], password=d['pass'], database=d['name'])


def admins(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return [l.strip() for l in f if l.strip() and not l.strip().startswith(('#', ';'))]
    except OSError:
        return []


def set_admin(path, member, on):
    lines = []
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            lines = f.read().splitlines()
    except OSError:
        pass
    low = member.lower()
    lines = [l for l in lines if l.strip().lower() != low]
    if on:
        lines.append(member)
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def car_names():
    """car type (Unique Id) -> shown name, from the server's VehicleList.xlt."""
    out = {}
    for base in ('server_data_2016', 'server_data'):
        p = os.path.join(base, 'Init', 'VehicleList.xlt')
        if not os.path.exists(p):
            continue
        with open(p, 'rb') as f:
            rows = [l.split('\t') for l in f.read().decode('utf-16-le').lstrip('﻿').split('\r\n')]
        for r in rows[4:]:
            if len(r) > 9 and r[9].strip().isdigit():
                out[int(r[9])] = (r[6].strip() or r[5].strip())
        break
    return out


# Export / import: a character is its rows in these tables (all keyed by SERVERID + CID). Logs, friends, crews,
# auctions and stickers stay behind (they point at other players or at shared data).
CHAR_TABLES = ['skid_character_tb', 'skid_car_tb', 'skid_item_tb', 'skid_vsitem_tb', 'skid_quest_tb', 'skid_instant_tb',
               'skid_playmode_tb', 'skid_couponvalue_tb', 'skid_couponstamp_tb', 'skid_couponparamvalue_tb',
               'skid_auctionmileage_tb', 'skid_botparty_tb']
# the bots kept in the character's party (the emulator's game/bots.py PARTY_SQL, the bot window's "Ativado"): by the
# bots' names, so on another install the bots of the same names come with the character
BOTPARTY_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTPARTY_TB(SERVERID numeric(18,0) NOT NULL, CID numeric(18,0) NOT NULL,
 SLOT int NOT NULL, BOTNAME varchar(32) NOT NULL, PRIMARY KEY(SERVERID,CID,SLOT))"""
FORMAT = 'opendc-export'
# the runner's bots go with him (user 2026-12-28: "os bots da party, bots do jogador, queria que ficasse junto com o
# corredor quando exportar o save"): the bots he made (SKID_BOTMADE_TB) and the ones kept in his party, each with its
# rows of CHAR_TABLES, its kept cars (SKID_BOTCAR_TB) and its stat points (the emulator's bot_stats.json), under the
# character's "_bots" (older launchers ignore it). Import: each bot is made again as a new bot character ('_bot<n>');
# a name taken here (by a player or a bot) is asked for like a runner's (import_check "taken"; user 2026-12-28: "se
# tiver bot com mesmo nome no servidor pede para trocar e cria novo bots"); the runner's party follows the new name.
# An account holds at most CHARS_MAX runners (user 2026-12-28).
CHARS_MAX = 3
BOTMADE_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTMADE_TB(SERVERID numeric(18,0) NOT NULL, CID numeric(18,0) NOT NULL,
 BCID numeric(18,0) NOT NULL, CDATE timestamp NOT NULL DEFAULT now(), PRIMARY KEY(SERVERID,BCID))"""
BOTCAR_SQL = """CREATE TABLE IF NOT EXISTS SKID_BOTCAR_TB(SERVERID numeric(18,0) NOT NULL, BCID numeric(18,0) NOT NULL,
 CARID numeric(18,0) NOT NULL, CARTYPE integer NOT NULL, PRIMARY KEY(SERVERID,BCID,CARID))"""
BOT_STATS = 'bot_stats.json'                    # the emulator's botstats.FILE (the helper runs in the Emulator folder)
BOT_STATS_IMPORT = 'bot_stats_import.json'      # stats of imported bots: botstats takes them in at its next load
BOT_PREFIX = '_bot'


def team_mark(one, mark):
    """A crew's mark picture as crews.mark_data finds it: an uploaded one in SKID_IMAGE_TB (IMGID = TMARKID), else the
    built-in marks 1-10 (the client's Data_US/gameui/teammark, copied to <server_data>/teammark by sync_data).
    -> {'type': 'bmp' | 'jpeg' | 'png' | 'dds', 'b64': ...} or None."""
    import base64
    data = b''
    try:
        if one("SELECT 1 FROM information_schema.tables WHERE lower(table_name) = 'skid_image_tb'"):
            r = one('SELECT imgdata FROM skid_image_tb WHERE imgid = %s', (mark,))
            data = bytes(r[0] or b'') if r else b''
    except Exception:
        data = b''
    if not data:
        for base in ('server_data_2016', 'server_data'):
            try:
                with open(os.path.join(base, 'teammark', f'{max(1, min(mark, 99)):02d}'), 'rb') as f:
                    data = f.read()
                break
            except OSError:
                continue
    if not data:
        return None
    kind = 'bmp' if data[:2] == b'BM' else 'jpeg' if data[:2] == b'\xff\xd8' else 'png' if data[:4] == b'\x89PNG' \
        else 'dds' if data[:4] == b'DDS ' else 'gif' if data[:3] == b'GIF' else ''
    return {'type': kind, 'b64': base64.b64encode(data).decode()} if kind else None


def plain(v):
    """a database value -> JSON (numbers stay exact as text, dates as ISO text)."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if hasattr(v, 'isoformat'):
        return v.isoformat(sep=' ')
    return str(v)


def main():
    req = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    d, cmd, sid = req['db'], req['cmd'], int(req['db'].get('server_id', 100))
    adm = req.get('admin_list', 'server_data/adminlist.txt')
    con = connect(d)
    cur = con.cursor()

    def rows(sql, args=()):
        cur.execute(sql, args)
        return cur.fetchall()

    def one(sql, args=()):
        r = rows(sql, args)
        return r[0] if r else None

    if cmd == 'catalog':
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import odc_inv
        return odc_inv.catalog()
    if cmd == 'accounts':
        gm = {a.lower() for a in admins(adm)}
        out = []
        for m, valid, joined, coin, n in rows("""
                SELECT m.memberid, m.valid, m.joindate, COALESCE(c.coin, 0),
                       (SELECT count(*) FROM skid_character_tb ch WHERE ch.memberid = m.memberid AND ch.serverid = %s AND ch.state <> 'D')
                FROM meusermt m LEFT JOIN skid_unaliscoin_tb c ON c.memberid = m.memberid ORDER BY m.joindate, m.memberid""", (sid,)):
            out.append({'id': str(m), 'banned': str(valid or 'y').lower() != 'y', 'joined': str(joined)[:10],
                        'coin': int(coin), 'chars': int(n), 'gm': str(m).lower() in gm})
        return {'accounts': out}

    def table_rows(table, where, args):
        cur.execute(f'SELECT * FROM "{table}" WHERE {where}', args)
        cols = [c[0] for c in cur.description]
        return [{k: plain(v) for k, v in zip(cols, r)} for r in cur.fetchall()]

    def export_char(cid, with_bots=True):
        out = {t: table_rows(t, 'serverid = %s AND cid = %s', (sid, cid)) for t in CHAR_TABLES}
        if with_bots:
            out['_bots'] = export_bots(cid)
        return out

    def bot_stats():
        try:
            with open(BOT_STATS, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def export_bots(cid):
        """The runner's bots: made by him, or kept in his party (by name)."""
        cur.execute(BOTMADE_SQL)
        cur.execute(BOTCAR_SQL)
        made = {int(r[0]) for r in rows('SELECT bcid FROM skid_botmade_tb WHERE serverid = %s AND cid = %s', (sid, cid))}
        kept = {int(r[0]) for r in rows("""SELECT c.cid FROM skid_botparty_tb p JOIN skid_character_tb c
                 ON c.serverid = p.serverid AND c.ucname = UPPER(p.botname) AND c.state = 'P'
                 WHERE p.serverid = %s AND p.cid = %s AND c.memberid LIKE %s""", (sid, cid, BOT_PREFIX + '%'))}
        stats = bot_stats()
        out = []
        for b in sorted(made | kept):
            if not one("SELECT 1 FROM skid_character_tb WHERE serverid = %s AND cid = %s AND state = 'P'", (sid, b)):
                continue
            out.append({'made': b in made, 'rows': export_char(b, False),
                        'botcar': table_rows('skid_botcar_tb', 'serverid = %s AND bcid = %s', (sid, b)),
                        'stats': stats.get(f'{sid}:{b}')})
        return out

    def next_bot_member():
        nums = [0]
        for (m,) in rows('SELECT memberid FROM skid_character_tb WHERE serverid = %s AND memberid LIKE %s',
                         (sid, '%' + BOT_PREFIX + '%')):
            tail = str(m).split(BOT_PREFIX, 1)[-1]
            if tail.isdigit():
                nums.append(int(tail))
        return f'{BOT_PREFIX}{max(nums) + 1}'

    def import_bots(owner, bots_, stats_out, renames):
        """The runner's bots of a file into this install, made again -> {old name: name here} for the renamed ones;
        or {'error': ..., 'name': ...}."""
        cur.execute(BOTMADE_SQL)
        cur.execute(BOTCAR_SQL)
        names = {}
        for b in bots_ or []:
            data = b.get('rows') or {}
            if not data.get('skid_character_tb'):
                continue
            old = str(data['skid_character_tb'][0]['cname'])
            name = renames.get(old) or old
            if not BOT_NAME_RE.match(name):
                return {'error': 'bad_name', 'name': old}
            if name_taken(name):
                return {'error': 'name_taken', 'name': old}
            bcid = import_char(data, next_bot_member(), name, False)
            for r in b.get('botcar') or []:
                insert('skid_botcar_tb', dict(r, serverid=sid, bcid=bcid))
            if b.get('stats') is not None:
                stats_out[f'{sid}:{bcid}'] = b['stats']
            if b.get('made'):
                cur.execute('INSERT INTO skid_botmade_tb (serverid, cid, bcid) VALUES (%s, %s, %s)'
                            ' ON CONFLICT (serverid, bcid) DO NOTHING', (sid, owner, bcid))
            for a, f2 in ((owner, bcid), (bcid, owner)):    # friends both ways, as botmake makes them
                if not one('SELECT 1 FROM skid_friend_tb WHERE serverid = %s AND cid = %s AND fcid = %s', (sid, a, f2)):
                    cur.execute("INSERT INTO skid_friend_tb (serverid, cid, fcid, fstate) VALUES (%s, %s, %s, 'F')",
                                (sid, a, f2))
            if name != old:
                names[old] = name
                cur.execute('UPDATE skid_botparty_tb SET botname = %s WHERE serverid = %s AND cid = %s AND botname = %s',
                            (name, sid, owner, old))
        return names

    def save_bot_stats(stats_out):
        if not stats_out:
            return
        try:
            with open(BOT_STATS_IMPORT, encoding='utf-8') as f:
                pending = json.load(f)
        except (OSError, ValueError):
            pending = {}
        pending.update(stats_out)
        with open(BOT_STATS_IMPORT, 'w', encoding='utf-8') as f:
            json.dump(pending, f, separators=(',', ':'))

    def name_taken(name):
        return bool(one("SELECT 1 FROM skid_character_tb WHERE serverid = %s AND ucname = UPPER(%s) AND state <> 'D'", (sid, name)))

    def insert(table, row):
        cols = list(row)
        cur.execute(f'INSERT INTO "{table}" ({", ".join(cols)}) VALUES ({", ".join(["%s"] * len(cols))})', [row[c] for c in cols])

    def import_char(data, member, name, gm):
        ch = dict(data['skid_character_tb'][0])
        ch.pop('cid', None)
        ch.update(serverid=sid, memberid=member, cname=name, ucname=name.upper(), state='P', ptype='A' if gm else 'N',
                  teamid=-1, teamrank=-1, teamclosedate=None, teamleavedate=None, teamjoindate=None)
        cols = list(ch)
        cur.execute(f'INSERT INTO skid_character_tb ({", ".join(cols)}) VALUES ({", ".join(["%s"] * len(cols))}) RETURNING cid',
                    [ch[c] for c in cols])
        cid = int(cur.fetchone()[0])
        for t in CHAR_TABLES[1:]:
            for r in data.get(t, []):
                r = dict(r)
                r.update(serverid=sid, cid=cid)
                if 'cname' in r:
                    r['cname'] = name
                if 'memberid' in r:
                    r['memberid'] = member
                insert(t, r)
        return cid

    def check_file(f):
        if not isinstance(f, dict) or f.get('format') != FORMAT:
            return 'bad_file'
        if int(f.get('server_id', sid)) != sid:
            return 'other_client'
        return None

    if cmd in ('export', 'import'):
        cur.execute(BOTPARTY_SQL)
    if cmd == 'export':
        member = req.get('id', '')
        acc = one('SELECT 1 FROM meusermt WHERE memberid = %s', (member,))
        if not acc:
            return {'ok': False, 'error': 'no_account'}
        cid = req.get('cid')
        q = "SELECT cid, cname FROM skid_character_tb WHERE serverid = %s AND memberid = %s AND state <> 'D'"
        chars = rows(q + (' AND cid = %s' if cid else '') + ' ORDER BY cid', (sid, member, int(cid)) if cid else (sid, member))
        if cid and not chars:
            return {'ok': False, 'error': 'no_char'}
        out = {'format': FORMAT, 'version': 1, 'kind': 'char' if cid else 'account', 'server_id': sid,
               'client': req.get('client', ''), 'chars': [export_char(int(c)) for c, _ in chars]}
        if not cid:
            out['account'] = {'meusermt': table_rows('meusermt', 'memberid = %s', (member,)),
                              'skid_member_tb': table_rows('skid_member_tb', 'memberid = %s', (member,)),
                              'skid_unaliscoin_tb': table_rows('skid_unaliscoin_tb', 'memberid = %s', (member,)),
                              'gm': member.lower() in {a.lower() for a in admins(adm)}}
        return {'data': out}

    if cmd == 'import_check':
        f = req.get('data')
        bad = check_file(f)
        if bad:
            return {'ok': False, 'error': bad}
        names = [str(c['skid_character_tb'][0]['cname']) for c in f['chars'] if c.get('skid_character_tb')]
        bot_names = [str(b['rows']['skid_character_tb'][0]['cname']) for c in f['chars'] for b in c.get('_bots') or []
                     if (b.get('rows') or {}).get('skid_character_tb')]
        info = {'kind': f['kind'], 'names': names, 'bots': bot_names,
                'taken': [n for n in names + bot_names if name_taken(n)]}
        if f['kind'] == 'account':
            mid = str(f['account']['meusermt'][0]['memberid'])
            info.update(id=mid, exists=bool(one('SELECT 1 FROM meusermt WHERE memberid = %s', (mid,))))
        return {'info': info}

    if cmd == 'import':
        f = req.get('data')
        bad = check_file(f)
        if bad:
            return {'ok': False, 'error': bad}
        renames = req.get('names') or {}
        if f['kind'] == 'account':
            member = req.get('new_id') or str(f['account']['meusermt'][0]['memberid'])
            if not ID_RE.match(member):
                return {'ok': False, 'error': 'bad_id'}
            if one('SELECT 1 FROM meusermt WHERE memberid = %s', (member,)):
                return {'ok': False, 'error': 'exists'}
            gm = bool(f['account'].get('gm'))
            for t in ('meusermt', 'skid_member_tb', 'skid_unaliscoin_tb'):
                for r in f['account'].get(t, []):
                    insert(t, dict(r, memberid=member))
        else:
            member = req.get('id', '')
            if not one('SELECT 1 FROM meusermt WHERE memberid = %s', (member,)):
                return {'ok': False, 'error': 'no_account'}
            gm = member.lower() in {a.lower() for a in admins(adm)}
        have = int(one("SELECT count(*) FROM skid_character_tb WHERE serverid = %s AND memberid = %s AND state <> 'D'",
                       (sid, member))[0])
        if have + sum(1 for c in f['chars'] if c.get('skid_character_tb')) > CHARS_MAX:
            con.rollback()
            return {'ok': False, 'error': 'char_limit'}
        done, bot_names, stats_out = [], {}, {}
        for c in f['chars']:
            if not c.get('skid_character_tb'):
                continue
            old = str(c['skid_character_tb'][0]['cname'])
            name = renames.get(old) or old
            if not NAME_RE.match(name):
                con.rollback()
                return {'ok': False, 'error': 'bad_name', 'name': old}
            if name_taken(name):
                con.rollback()
                return {'ok': False, 'error': 'name_taken', 'name': old}
            new_cid = import_char(c, member, name, gm)
            done.append(name)
            got = import_bots(new_cid, c.get('_bots'), stats_out, renames)
            if 'error' in got:
                con.rollback()
                return {'ok': False, 'error': got['error'], 'name': got['name']}
            bot_names.update(got)
        if f['kind'] == 'account' and gm:
            set_admin(adm, member, True)
        con.commit()
        save_bot_stats(stats_out)
        return {'id': member, 'chars': done, 'bots_renamed': bot_names}

    member = req.get('id', '')
    if cmd == 'create':
        pw = req.get('password', '')
        if not ID_RE.match(member):
            return {'ok': False, 'error': 'bad_id'}
        if not pw or len(pw.encode()) > 63 or ' ' in pw:
            return {'ok': False, 'error': 'bad_password'}
        if one('SELECT 1 FROM meusermt WHERE memberid = %s', (member,)):
            return {'ok': False, 'error': 'exists'}
        cur.execute("INSERT INTO meusermt (memberid, password, valid, joindate) VALUES (%s, %s, 'y', GetDate())",
                    (member, hashlib.md5(pw.encode()).hexdigest()))
        if req.get('gm'):
            set_admin(adm, member, True)
        con.commit()
        return {}

    # a bot's cars and inventory (odc_bots), and the runner's More pages / the auction for a bot (the bot window's
    # "Mais...", user 2026-12-07: "queria que estivesse tudo funcionando")
    bot_acc = member.startswith('_bot') and (cmd in ('char', 'inv', 'inv_do', 'char_stats') or cmd.startswith('more_')
                                             or cmd.startswith('auc_'))
    if not bot_acc and not one('SELECT 1 FROM meusermt WHERE memberid = %s', (member,)):
        return {'ok': False, 'error': 'no_account'}

    if cmd.startswith('bots_'):                     # the bots menu (odc_bots.py): the player's character and its bots
        cid = int(req.get('cid', 0))
        if cmd != 'bots_all' and not one("SELECT 1 FROM skid_character_tb WHERE serverid = %s AND cid = %s AND memberid = %s"
                                         " AND state <> 'D'", (sid, cid, member)):
            return {'ok': False, 'error': 'no_char'}
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import odc_bots
        gm = member.lower() in {a.lower() for a in admins(adm)}
        r = odc_bots.run(cmd, req, sid, cid, cur, rows, one, gm)
        if r.get('error'):
            con.rollback()
            return {'ok': False, 'error': r['error']}
        con.commit()
        return r

    if cmd == 'account':
        valid, joined = one('SELECT valid, joindate FROM meusermt WHERE memberid = %s', (member,))
        coin = one('SELECT coin FROM skid_unaliscoin_tb WHERE memberid = %s', (member,))
        chars = [{'cid': int(c), 'name': str(n), 'level': int(l), 'mito': int(g), 'state': str(s), 'last': str(ld)[:16]}
                 for c, n, l, g, s, ld in rows("""SELECT cid, cname, nlevel, gold, state, lastdate FROM skid_character_tb
                     WHERE serverid = %s AND memberid = %s AND state <> 'D' ORDER BY cid""", (sid, member))]
        return {'account': {'id': member, 'banned': str(valid or 'y').lower() != 'y', 'joined': str(joined)[:10],
                            'coin': int(coin[0]) if coin else 0, 'gm': member.lower() in {a.lower() for a in admins(adm)},
                            'chars': chars}}
    if cmd == 'password':
        pw = req.get('password', '')
        if not pw or len(pw.encode()) > 63 or ' ' in pw:
            return {'ok': False, 'error': 'bad_password'}
        cur.execute('UPDATE meusermt SET password = %s WHERE memberid = %s', (hashlib.md5(pw.encode()).hexdigest(), member))
    elif cmd == 'gm':
        on = bool(req.get('on'))
        set_admin(adm, member, on)
        cur.execute("UPDATE skid_character_tb SET ptype = %s WHERE serverid = %s AND memberid = %s AND state <> 'D'",
                    ('A' if on else 'N', sid, member))
    elif cmd == 'ban':
        cur.execute('UPDATE meusermt SET valid = %s WHERE memberid = %s', ('n' if req.get('on') else 'y', member))
    elif cmd == 'coin':
        n = max(0, int(req.get('coin', 0)))
        if one('SELECT 1 FROM skid_unaliscoin_tb WHERE memberid = %s', (member,)):
            cur.execute("UPDATE skid_unaliscoin_tb SET coin = %s, lastaction = 'GM', lastdate = GetDate() WHERE memberid = %s", (n, member))
        else:
            cur.execute("INSERT INTO skid_unaliscoin_tb (memberid, coin, lastaction, lastdate) VALUES (%s, %s, 'GM', GetDate())", (member, n))
    elif cmd == 'delete':
        cur.execute("UPDATE skid_character_tb SET state = 'D', deldate = GetDate() WHERE serverid = %s AND memberid = %s AND state <> 'D'",
                    (sid, member))
        cur.execute('DELETE FROM skid_unaliscoin_tb WHERE memberid = %s', (member,))
        cur.execute('DELETE FROM meusermt WHERE memberid = %s', (member,))
        set_admin(adm, member, False)
    elif cmd in ('char', 'rename', 'char_delete', 'char_stats', 'car_delete', 'item_delete', 'inv', 'inv_do', 'auc_list', 'auc_mine',
                 'auc_buy', 'auc_on', 'auc_cancel', 'auc_collect') or cmd.startswith('more_'):
        cid = int(req.get('cid', 0))
        ch = one("""SELECT cname, nlevel, gold FROM skid_character_tb WHERE serverid = %s AND cid = %s AND memberid = %s
                    AND state <> 'D'""", (sid, cid, member))
        if not ch:
            return {'ok': False, 'error': 'no_char'}
        if cmd in ('inv', 'inv_do') or cmd.startswith('auc_') or cmd.startswith('more_'):
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import odc_inv
            import odc_auc
            import odc_more
            r = (odc_auc if cmd.startswith('auc_') else odc_more if cmd.startswith('more_') else odc_inv).run(cmd, req, sid, cid, cur, rows, one)
            if r.get('error'):
                con.rollback()
                return {'ok': False, 'error': r['error']}
            con.commit()
            return r
        if cmd == 'char':
            names = car_names()
            cur_car = one('SELECT curcar FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, cid))
            cur_car = int(cur_car[0] or 0) if cur_car else 0
            auction = {int(r[0]) for r in rows('SELECT carid FROM skid_auctioncar_tb WHERE serverid = %s AND cid = %s', (sid, cid))} \
                if one("SELECT 1 FROM information_schema.tables WHERE lower(table_name) = 'skid_auctioncar_tb'") else set()
            cars = [{'id': int(c), 'type': int(t), 'name': names.get(int(t), f'#{int(t)}'), 'grade': int(u), 'km': int(km),
                     'current': int(c) == cur_car, 'auction': int(c) in auction}
                    for c, t, u, km in rows("""SELECT carid, cartype, nupgrade, km FROM skid_car_tb
                        WHERE serverid = %s AND cid = %s ORDER BY carid""", (sid, cid))]
            items = [{'slot': int(i), 'item': str(it), 'count': int(n), 'state': int(s),
                      'car': int(cr or 0) if (int(s) & 0xffff) == 1 else 0,
                      'auction': (int(s) & 0xffff) == 4}
                     for i, it, n, s, cr in rows("""SELECT invenidx, itemid, stacknum, state, carid FROM skid_item_tb
                         WHERE serverid = %s AND cid = %s ORDER BY invenidx LIMIT 300""", (sid, cid))]
            extra = one('SELECT km, playtime, teamid, avatar, guildtype FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, cid)) or (0, 0, -1, 1, 0)
            team, mark = None, None
            if int(extra[2] or -1) > 0:
                t = one('SELECT teamname, tmarkid FROM skid_team_tb WHERE serverid = %s AND tid = %s', (sid, int(extra[2])))
                team = str(t[0]) if t else None
                mark = team_mark(one, int(t[1] or 1)) if t else None
            return {'char': {'cid': cid, 'name': str(ch[0]), 'level': int(ch[1]), 'mito': int(ch[2]), 'cars': cars, 'items': items,
                             'km': int(extra[0] or 0), 'playtime': int(extra[1] or 0), 'team': team, 'team_mark': mark,
                             'avatar': int(extra[3] or 0), 'side': 'roo' if int(extra[4] or 0) == 1 else 'omd'}}
        if cmd == 'rename':
            new = req.get('name', '')
            if not NAME_RE.match(new):
                return {'ok': False, 'error': 'bad_name'}
            if one("SELECT 1 FROM skid_character_tb WHERE serverid = %s AND ucname = UPPER(%s) AND state <> 'D'", (sid, new)):
                return {'ok': False, 'error': 'name_taken'}
            # every table that keeps the character's name next to its CID
            for (t,) in rows("""SELECT a.table_name FROM information_schema.columns a JOIN information_schema.columns b
                    ON a.table_name = b.table_name AND a.table_schema = b.table_schema
                    WHERE a.table_schema = 'public' AND a.column_name = 'cname' AND b.column_name = 'cid'"""):
                cur.execute(f'UPDATE "{t}" SET cname = %s WHERE cid = %s', (new, cid))
            cur.execute('UPDATE skid_character_tb SET ucname = UPPER(%s) WHERE serverid = %s AND cid = %s', (new, sid, cid))
        elif cmd == 'char_delete':
            cur.execute("UPDATE skid_character_tb SET state = 'D', deldate = GetDate() WHERE serverid = %s AND cid = %s", (sid, cid))
        elif cmd == 'car_delete':
            # as selling it in the game (dcemu native/game/cars.py sell_car), without the Mito: not the car in use,
            # not the last car, not in the car auction. Its parts go back to the inventory; its drift shop items
            # (paint, neon...) and stickers go with it, and its car key (the item named after the car's model, pc_XXXX,
            # NRANDOM = the car: items.py link_keys).
            car = int(req.get('car', 0))
            cars = [int(r[0]) for r in rows('SELECT carid FROM skid_car_tb WHERE serverid = %s AND cid = %s', (sid, cid))]
            cur_car = one('SELECT curcar FROM skid_character_tb WHERE serverid = %s AND cid = %s', (sid, cid))
            if car not in cars:
                return {'ok': False, 'error': 'no_car'}
            if cur_car and int(cur_car[0] or 0) == car:
                return {'ok': False, 'error': 'car_current'}
            if len(cars) < 2:
                return {'ok': False, 'error': 'car_last'}
            if one("SELECT 1 FROM information_schema.tables WHERE lower(table_name) = 'skid_auctioncar_tb'") and \
                    one('SELECT 1 FROM skid_auctioncar_tb WHERE serverid = %s AND cid = %s AND carid = %s', (sid, cid, car)):
                return {'ok': False, 'error': 'car_auction'}
            cur.execute('DELETE FROM skid_car_tb WHERE serverid = %s AND cid = %s AND carid = %s', (sid, cid, car))
            cur.execute('UPDATE skid_character_tb SET numcar = numcar - 1 WHERE serverid = %s AND cid = %s AND numcar > 0', (sid, cid))
            cur.execute('UPDATE skid_item_tb SET carid = 0, state = 0 WHERE serverid = %s AND cid = %s AND carid = %s', (sid, cid, car))
            cur.execute("DELETE FROM skid_item_tb WHERE serverid = %s AND cid = %s AND carid = 0 AND nrandom = %s AND itemid LIKE 'pc\\_%%'",
                        (sid, cid, car))
            for t in ('skid_vsitem_tb', 'skid_stitem_tb'):
                if one('SELECT 1 FROM information_schema.tables WHERE lower(table_name) = %s', (t,)):
                    cur.execute(f'DELETE FROM {t} WHERE serverid = %s AND cid = %s AND carid = %s', (sid, cid, car))
        elif cmd == 'item_delete':
            # as dropping it in the game (items.py drop_item): the whole stack or a count of it; an item in the
            # auction stays. A part on a car comes off with it.
            slot, n = int(req.get('slot', -1)), int(req.get('count', 0))
            it = one('SELECT stacknum, state FROM skid_item_tb WHERE serverid = %s AND cid = %s AND invenidx = %s', (sid, cid, slot))
            if not it:
                return {'ok': False, 'error': 'no_item'}
            if (int(it[1]) & 0xffff) == 4:
                return {'ok': False, 'error': 'item_auction'}
            if 0 < n < int(it[0]):
                cur.execute('UPDATE skid_item_tb SET stacknum = %s WHERE serverid = %s AND cid = %s AND invenidx = %s',
                            (int(it[0]) - n, sid, cid, slot))
            else:
                cur.execute('DELETE FROM skid_item_tb WHERE serverid = %s AND cid = %s AND invenidx = %s', (sid, cid, slot))
        elif cmd == 'char_stats':
            cur.execute('UPDATE skid_character_tb SET gold = %s WHERE serverid = %s AND cid = %s',
                        (max(0, int(req.get('mito', ch[2]))), sid, cid))
    else:
        return {'ok': False, 'error': 'unknown_command'}
    con.commit()
    return {}


if __name__ == '__main__':
    try:
        r = main()
        r.setdefault('ok', True)
    except Exception as e:  # report, never a traceback on stdout
        import traceback; traceback.print_exc(file=sys.stderr)
        r = {'ok': False, 'error': f'{type(e).__name__}: {e}'}
    sys.stdout.write(json.dumps(r, ensure_ascii=True, default=str))
