"""Kick, block and ban, as the 2008 server has them (its GM console commands "kick" / "block",
GM_Kick_Player 0x688620, GM_Block_Player 0x688450, and the checks in Cmd_LoadChar 0x6178xx).

  kick       the player gets "Kicked by a GM." (0x0001) and every connection of the account is closed
             (game, lobby, area, barea). With days > 0 the character is also blocked from the game:
  game block SKID_CHARACTER_TB.BLOCKGAMEDATE = now + days (BS_GameDB::BlockGame). LoadChar of a blocked
             character answers error 20089 "This character cannot be used in the game." and loads nothing.
  chat block SKID_CHARACTER_TB.BLOCKCHATDATE = now + time (BS_GameDB::BlockChat) and 0x9c4 ChatBlock
             (bool blocked, long until: time_t) to the player, also sent at LoadChar while it lasts; the
             client stops its own chat (handler 0x5184b0), and the game service drops what still comes.
  ban        the account: MEUSERMT.VALID = 'n' (getAccInfo's check). Login answers 12 "account blocked"
             (native/auth.py), the lobby and game check-ins refuse it, and whoever is online is kicked.
  duplicate login (Cmd_LoadChar): the connection that already plays the character gets "Disconnecting
             by another login!" and is closed, the new one error 20088 and has to try again.

Used by the GM commands typed in chat (game/misc.py: gmkick, gmblock, gmunblock, gmchatblock, gmban,
gmunban, gmwho) and by the control port (emulator.ini [emulator] control_port, tools/gmctl.py), which
takes the same commands without the "gm" prefix, one line per connection.
"""
import struct

from ..proxy import live
from ..wire import Frame
from . import context, now

KICK_TEXT = 'Kicked by a GM.'
DUPLICATE_TEXT = 'Disconnecting by another login!'
BLOCK_GAME_SQL = "UPDATE SKID_CHARACTER_TB SET BLOCKGAMEDATE=GetDate()+%s*interval '1 day' WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE <> 'D'"
BLOCK_CHAT_SQL = "UPDATE SKID_CHARACTER_TB SET BLOCKCHATDATE=GetDate()+%s*interval '1 day' WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE <> 'D'"
CLEAR_SQL = "UPDATE SKID_CHARACTER_TB SET {}=NULL WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE <> 'D'"
BLOCKS_SQL = """SELECT CASE WHEN BLOCKGAMEDATE > GetDate() THEN 1 ELSE 0 END,
    CASE WHEN BLOCKCHATDATE > GetDate() THEN extract(epoch FROM BLOCKCHATDATE - GetDate())::int ELSE 0 END
  FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s"""
CHAR_SQL = "SELECT CNAME, MEMBERID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE IN ('P', 'R')"
VALID_SQL = "SELECT VALID FROM MEUSERMT WHERE MEMBERID=%s"
SET_VALID_SQL = "UPDATE MEUSERMT SET VALID=%s WHERE MEMBERID=%s"


def message(session, text):
    """0x0001 with a text of our own (Send_Error's layout)."""
    data = text.encode('utf-16-le') + b'\0\0'
    session.to_client(Frame(0x0001, struct.pack('<H', len(data)) + data))


def player_of(session):
    return session.state.get('player') if session.service == 'game' else None


def find(name):
    """The game session playing the character with this name, or None."""
    name = name.lower()
    return next((s for s in list(live.values()) if player_of(s) and player_of(s).char.name.lower() == name), None)


def connections(member=None, names=()):
    """Every open connection of an account (game, lobby: by the account they checked in with) and of
    its characters (area, barea: by the car's name)."""
    member = (member or '').lower()
    names = {n.lower() for n in names}
    out = []
    for s in list(live.values()):
        car = s.state.get('car')
        p = player_of(s)
        if member and (s.state.get('member') or '').lower() == member \
                or p and p.char.name.lower() in names \
                or car and s.service != 'game' and car.name.lower() in names:
            out.append(s)
    return out


def drop(session, text=None, account=True):
    """Close a player's game connection and what belongs to it: its area connections, and with
    `account` every other connection of the account (not for a duplicate login: the new connection
    is the same account's)."""
    p = player_of(session)
    if text:
        message(session, text)
    member = session.state.get('member') if account else None
    for s in {session, *connections(member, [p.char.name] if p else [])}:
        s.log.note('closed by the server' + (f': {text}' if text else ''))
        s.close()


async def account_valid(member):
    """getAccInfo's VALID check; an account without a row is not valid."""
    r = await context.db.row(VALID_SQL, (member,))
    return bool(r) and (r[0] or 'y').strip().lower() == 'y'


async def blocks(cid):
    """-> (blocked from the game, chat blocked until: time_t on the server clock, or 0)."""
    db = context.db
    r = await db.row(BLOCKS_SQL, (db.server_id, cid))
    if not r:
        return False, 0
    return bool(r[0]), now() + int(r[1]) if r[1] else 0


def chat_block_frame(until):
    return Frame(0x9c4, struct.pack('<?i', until > now(), until))


async def kick(name, days=0.0):
    """-> True if the character was online (or got a game block)."""
    db = context.db
    s = find(name)
    if days > 0:
        await db.execute(BLOCK_GAME_SQL, (float(days), db.server_id, name))
    if s:
        drop(s, KICK_TEXT)
    return bool(s) or days > 0 and bool(await db.row(CHAR_SQL, (db.server_id, name)))


async def block_game(name, days):
    db = context.db
    if not await db.row(CHAR_SQL, (db.server_id, name)):
        return False
    if days > 0:
        return await kick(name, days)
    await db.execute(CLEAR_SQL.format('BLOCKGAMEDATE'), (db.server_id, name))
    return True


async def block_chat(name, minutes):
    db = context.db
    if not await db.row(CHAR_SQL, (db.server_id, name)):
        return False
    if minutes > 0:
        await db.execute(BLOCK_CHAT_SQL, (minutes / 1440.0, db.server_id, name))
    else:
        await db.execute(CLEAR_SQL.format('BLOCKCHATDATE'), (db.server_id, name))
    s = find(name)
    if s:
        until = now() + int(minutes * 60) if minutes > 0 else 0
        s.state['chat_block'] = until
        s.to_client(chat_block_frame(until))
    return True


async def ban(account, valid=False):
    """account: an account ID, or the name of one of its characters. -> the account, or None."""
    db = context.db
    if not await db.execute(SET_VALID_SQL, ('y' if valid else 'n', account)):
        c = await db.row(CHAR_SQL, (db.server_id, account))
        if not c or c[1].startswith('$'):
            return None
        account = c[1]
        await db.execute(SET_VALID_SQL, ('y' if valid else 'n', account))
    if not valid:
        for s in connections(account):
            if player_of(s):
                drop(s, KICK_TEXT)
            else:
                s.close()
    return account


ACCOUNT_SQL = "SELECT MEMBERID FROM MEUSERMT WHERE MEMBERID=%s"
COIN_NEW_SQL = ("INSERT INTO SKID_UNALISCOIN_TB (MEMBERID, COIN, LASTDATE) SELECT %s, 0, GETDATE()"
                " WHERE NOT EXISTS (SELECT 1 FROM SKID_UNALISCOIN_TB WHERE MEMBERID=%s)")
COIN_ADD_SQL = ("UPDATE SKID_UNALISCOIN_TB SET COIN=CASE WHEN COIN+%s < 0 THEN 0 ELSE COIN+%s END, LASTACTION='GM',"
                " LASTDATE=GETDATE() WHERE MEMBERID=%s RETURNING COIN")


async def add_coin(name, amount):
    """G Coin (Hancoin) of an account, by its ID or one of its characters' names, + amount (below 0 takes, never under
    0); the account's online characters see the new balance (0x579) -> (account, balance) or (None, 0)."""
    db = context.db
    c = await db.row(CHAR_SQL, (db.server_id, name))
    account = c[1] if c else None
    if not account:
        r = await db.row(ACCOUNT_SQL, (name,))
        account = r[0] if r else None
    if not account:
        return None, 0
    await db.execute(COIN_NEW_SQL, (account, account))
    r = await db.row(COIN_ADD_SQL, (amount, amount, account))
    balance = int(r[0]) if r else 0
    from .game.login import send
    for s in connections(account):
        p = player_of(s)
        if p:
            send(s, Frame(0x579, struct.pack('<Iq', balance, p.char.mileage)))
    return account, balance


def who():
    return [f'{p.char.name} (account {s.state.get("member")}, level {p.char.level}, '
            f'{s.client_w.get_extra_info("peername")[0]})'
            for s in list(live.values()) if (p := player_of(s))]


def _num(args, k, default):
    try:
        return float(args[k])
    except (IndexError, ValueError):
        return default


async def command(cmd, args):
    """One GM command -> (done, text). kick NAME [days] | block NAME days | unblock NAME |
    chatblock NAME minutes (0 lifts it) | ban ACCOUNT-or-NAME | unban ACCOUNT-or-NAME | who |
    item NAME ITEM-ID [count] [+LEVEL] [A|B|C [TIER]] (as the chat command gmitem) | drift NAME DRIFT-ITEM-ID [days] (as gmdrift; 0 days
    = for good); car NAME CAR-NAME [V1-V9] (as gmcar); neo NAME [rare|u] (as gmneo); for a character online | coin NAME-or-ACCOUNT amount (G Coin) |
    crewexp NAME AMOUNT (crew EXP to that character's crew; 2016) | realmatch open | close | in MINUTES | auto | status |
    auctionsales [ID] (the players' listings sold after ID: the launcher's notices)"""
    from . import editor_admin
    if cmd in editor_admin.COMMANDS:
        return await editor_admin.command(cmd, args)
    if cmd in ('level', 'exp', 'money'):
        from .game.misc import gm
        return await gm(None, 'gm' + cmd, args)
    if cmd == 'cbattle':
        from .game.channels import gm_command
        return True, await gm_command(None, args)
    if cmd in ('partytest', 'vchasetest', 'uctest', 'cbtest'):
        import importlib
        target = find(args[0]) if args else None
        if not target:
            return False, f'usage: {cmd} ONLINE-CHARACTER on|off [phase]'
        module = {'partytest':'partypatrol', 'vchasetest':'vchase', 'uctest':'undercity', 'cbtest':'channels'}[cmd]
        return True, importlib.import_module('.game.' + module, __package__).gm_test(target, args[1:])
    if cmd in ('rushtimenow', 'rushtime', 'getrushtime', 'rushend'):
        from .game.rush import gm_command
        return True, await gm_command(cmd, args)
    if cmd == 'gate':
        from .game import rooms
        if len(args) != 1 or args[0] not in ('off', '0', '1', '2', '3', '4', '5', '6', '7'):
            return False, 'usage: gate 0-7|off'
        rooms.forced_reward = None if args[0] == 'off' else int(args[0])
        return True, f'forced gate reward: {rooms.forced_reward}'
    if cmd == 'who':
        names = who()
        return True, f'{len(names)} online' + ''.join('\n  ' + n for n in names)
    if cmd == 'event':                      # event [NAME on|off|auto] (as gmevent): season events
        from . import events
        return True, events.gm_command(args)
    if cmd == 'faction' and len(args) == 2 and args[1].lower() in ('omd', 'roo'):     # faction NAME omd|roo (GM)
        from .game import licenses
        s = find(args[0])
        pl = player_of(s) if s else None
        db = context.db
        r = await db.row("SELECT CID, CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s) AND STATE<>'D'", (db.server_id, args[0]))
        if not r:
            return False, 'no_char'
        await licenses.set_faction(int(r[0]), str(r[1]), args[1].lower(), s if pl else None, pl)
        return True, args[1].lower()
    if cmd == 'licprog' and len(args) == 1:  # licprog NAME: each license's conditions, target and value (the launcher)
        import json
        from .game import licenses, player as player_mod
        s = find(args[0])
        pl = player_of(s) if s else None
        if pl is None:
            pl = await player_mod.load(args[0])
            if pl is None:
                return False, 'no_char'
        return True, json.dumps(await licenses.progress(pl), separators=(',', ':'))
    if cmd == 'botctl':                     # botctl ...: the launcher's arrow over the game (the bots' menu)
        from .game.botctl import control as botctl
        return await botctl(find, args)
    if cmd == 'bottrade':                   # bottrade ...: the launcher's bot window with the player in the game
        from .game.bottrade import control as bottrade
        return await bottrade(find, args)
    if cmd == 'auctionsales':               # auctionsales [ID]: the players' listings sold after ID (the launcher)
        from .game.botauction import sales_text
        return True, sales_text(int(args[0]) if args and args[0].isdigit() else 0)
    if cmd == 'realmatch':
        from .game.rooms import gm_realmatch
        return True, gm_realmatch(args)
    if not args:
        return False, 'a name is needed'
    name = args[0]
    if cmd == 'kick':
        ok = await kick(name, _num(args, 1, 0.0))
    elif cmd == 'block':
        ok = await block_game(name, _num(args, 1, 1.0))
    elif cmd == 'unblock':
        ok = await block_game(name, 0)
    elif cmd == 'chatblock':
        ok = await block_chat(name, _num(args, 1, 10.0))
    elif cmd == 'item':
        from .game.misc import gm
        return await gm(None, 'gmitem', args)
    elif cmd == 'car':                      # car NAME car name [V1-V9] (as the chat command gmcar)
        session = find(name)
        if not session:
            return False, f'car: {name} is not online'
        from .game.misc import gm_car
        return await gm_car(session, args[1:])
    elif cmd == 'neo':                      # neo NAME [rare|u] (as gmneo): the strongest Neo City gear (2016)
        session = find(name)
        if not session:
            return False, f'neo: {name} is not online'
        from .game.neocity import gm_gear
        return await gm_gear(session, args[1:])
    elif cmd == 'drift':
        session = find(name)
        if not session or len(args) < 2 or args[1] not in context.data.visual_index:
            return False, f'drift {name}: not online, or no drift item {args[1:2]}'
        from .game.driftuse import Gains, give_drift_item
        from .game.items import bonus_update
        from .game.login import send
        p, gains = player_of(session), Gains()
        await give_drift_item(p, args[1], int(_num(args, 2, 0)), gains, session)
        gains.send(session, p)
        send(session, bonus_update(p))
        ok = True
    elif cmd == 'coin':
        try:
            amount = int(args[1])
        except (IndexError, ValueError):
            return False, 'usage: coin NAME-or-ACCOUNT amount (below 0 takes G Coin)'
        account, balance = await add_coin(name, amount)
        if not account:
            return False, f'no account or character {name!r}'
        return True, f'account {account}: {amount:+d} G Coin, now {balance}'
    elif cmd == 'crewexp':
        # Crew EXP of the crew a character belongs to (crewlevel.py): 1% of members' EXP is the normal source, so this
        # is the way to reach Team Level 1 (50 000 EXP) and open the research lab without grinding.
        try:
            amount = int(args[1])
        except (IndexError, ValueError):
            return False, 'usage: crewexp NAME AMOUNT (crew EXP to the crew of that character)'
        from .game import crewlevel
        db = context.db
        if not crewlevel.is_on():
            return False, 'crew EXP is 2016 only (emulator.ini [client] version)'
        r = await db.row("SELECT TEAMID FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND UCNAME=UPPER(%s)"
                         " AND STATE IN ('P', 'R')", (db.server_id, name))
        if not r or int(r[0]) <= 0:
            return False, f'{name!r} is not in a crew'
        tid = int(r[0])
        await crewlevel.ensure()
        old, points, _ = await crewlevel.extra(tid)
        await db.execute(crewlevel.ENSURE_SQL, (db.server_id, tid))
        await db.execute(crewlevel.GAIN_SQL, (amount, amount, db.server_id, tid))   # EXP and research points
        level = crewlevel.level_of(old + amount)
        if level > crewlevel.level_of(old):
            await crewlevel.event(tid, crewlevel.NEWS, f'The crew reached Team Level {level}.')
        await crewlevel.refresh_crew(tid)
        return True, (f'crew {tid}: {amount:+d} crew EXP ({old} -> {old + amount}), '
                      f'{points + amount} research points, team level {level}')
    elif cmd in ('ban', 'unban'):
        account = await ban(name, valid=cmd == 'unban')
        return bool(account), f'{cmd} account {account}' if account else f'no account or character {name!r}'
    else:
        return False, f'unknown command {cmd!r} (kick, block, unblock, chatblock, ban, unban, who, item, drift, neo, event, coin, realmatch)'
    return ok, f'{cmd} {name}: {"done" if ok else "no such character, or not online"}'


async def control(reader, writer):
    """The control port: one command line, one reply."""
    try:
        words = (await reader.readline()).decode('utf-8', 'replace').split()
        ok, text = await command(words[0].lower(), words[1:]) if words else (False, 'empty command')
        from .editor_admin import SECRET_COMMANDS
        shown = words[:2] + ['<redacted>'] if words and words[0].lower() in SECRET_COMMANDS else words
        # Account list/detail responses contain personal data; omit them from the general log.
        logged = '<account data>' if words and words[0].lower() in ('account', 'accounts') else text
        # the launcher's polls (the Simular every quarter second, the bot window's status): not in the console, which
        # slowed every answer (user 2026-12-07: "abaixa o tempo de resposta do servidor para o simulador")
        if not (len(words) > 1 and words[0].lower() == 'botctl' and words[1].lower() in ('sim', 'status', 'map', 'jobs', 'newinfo', 'randname', 'world', 'party', 'speednow', 'lic', 'licmain')) and words[0].lower() != 'licprog':
            print(f'control: {" ".join(shown)!r} -> {logged}', flush=True)
        writer.write((('OK ' if ok else 'FAILED ') + text + '\n').encode('utf-8'))
        await writer.drain()
    except Exception as e:                      # a bad command must not hurt the server
        writer.write(f'FAILED {e}\n'.encode('utf-8'))
    finally:
        writer.close()
