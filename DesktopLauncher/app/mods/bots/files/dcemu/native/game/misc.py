"""Player profiles, team / channel battle answers without teams, GM commands
(batch 3 of the native game).

0x294 GameCharInfo (character name) -> 0x295 GameCharInfoAck (2011: 844 bytes; client 0x515be0 reads
    XiStrCharInfo @0, XiStrCarInfo @0x11b, XiStrStatInfo @0x14c, XiStrTeamInfo @0x1b4 (384), u32
    serial @0x334 (2016 @0x47d: with 0 the client draws no car in the window; a bot gets its world serial), then the location: 2008 one u32 (1 recorded), here u32 city @0x338 and zeros).
    Cmd_GameCharInfo: any character by name (online or not here), else 20019.
0x29e GameCharInfoOffLine (2016) -> 0x29f: game_char_info_offline.
0x348 MyTeamInfo and the other crew messages: crews.py.
0x35e GetCBattleTime (act) -> 0x35f (act, u32 battle time: channels.battle_time).
0x387 CBattleInstance (act, ..) -> 0x388 (act, u32 0 battles; 2011 10 bytes).
0xf4 PartyLeave: social.py.
0x82 GameStream (u16 byte length, chat text; PacketParser::Cmd_GameStream): GM commands of accounts
    with PType 'A' or in the admin list: gmlevel [name] level, gmexp [name] exp, gmmoney [name] Mito,
    gmitem [name] item id [count] [+level] [A|B|C [tier]] (a part enhanced to +level, up to +20, and converted
    with that type's PartModify_Client.tdf row, 1-34, no tier = 34; a docking item: [+purple] [white] points:
    gm_part_args), gmcar [name] car name [V1-V9] (gm_car: a car and its key, by its shown / model name), gmneo [name]
    [rare|u] (neocity.gm_gear: one of each strongest Neo City weapon, amplifier, fuse and armour; 2016). The 2008 server answered them
    with 0x0001 "cmd(arg1,arg2,arg3)=[1 or 0]"; here 0x0001 carries a line of text saying what was done or why
    not (user, 2026-10-18). The character changed gets 0x169 CharUpdate (XiStrCharInfo) and its stats. Without a name the command is for the sender. (2008 also had gmcar, gmmove, gmeventitem.)
    Kick / block / ban (native/admin.py; the 2008 server had them on its GM console only): gmkick name
    [days], gmblock name days, gmunblock name, gmchatblock name minutes, gmban account-or-name, gmunban
    account-or-name, gmwho; answered with a line of text. gmgate N (0-7) makes every gate of every
    race give reward N, gmgate off ends it (to match the reward numbers to the power-ups). Rush time (rush.py, the
    2008 names): rushtimenow / rushtime [HUV type] [course], getrushtime, rushend.
"""
import struct

from ...handlers import on
from ...protocol import C2S
from ...wire import Frame, read_wstr
from .. import admin, context, now
from . import player
from .channels import battle_time
from .login import SVC, error, send, serial_of, sessions, stat_frames
from .progress import CHAR_EXP_SQL, add_exp

CHAR_INFO_ACK = 844
# 2016 (handler 0x529160 / 0x58dbd0, type included: car @0x143, stats @0x175, team @0x1e5, serial @0x47d, location
# @0x489 / @0x48f, u32 @0x495, size 0x499): the 2016 records (char 0x141, car 0x32, stats 0x70, team 664) in a row,
# then the 2011 tail (serial, city, zeros) and one more u32. The 2011 layout (877 bytes) left the F2 window wrong.
CHAR_INFO_ACK_2016 = 0x497
ADMIN_COMMANDS = ('kick', 'block', 'unblock', 'chatblock', 'ban', 'unban', 'who', 'realmatch')   # native/admin.py
TEAM_2011 = 384
NO_TEAM = struct.pack('<qq', -1, -1) + bytes(TEAM_2011 - 16)


def online(name):
    """-> the session of the character with this name, or None."""
    name = name.lower()
    return next((s for s in list(sessions.values())
                 if s.state.get('player') and s.state['player'].char.name.lower() == name), None)


@on(SVC, C2S, 0x294)
async def game_char_info(session, frame):
    name = read_wstr(frame.payload, 0, 0x2a)
    s = online(name)
    p = s.state['player'] if s else await player.load(name)
    if not p:
        return error(session, '20019')
    c = p.char
    car = p.car
    from .crews import info_bytes, team                 # the character's crew (XiStrTeamInfo, crews.py)
    crew = await team(c.team_id) if c.team_id > 0 else None
    from .records import Car
    out = bytearray(c.encode() + (car.encode() if car else bytes(len(Car(0, 0, 0, 0, 0, 0, 0, 0).encode())))
                    + p.stats().encode() + info_bytes(crew))
    serial = s.state.get('serial', 0) if s else 0
    if not serial:
        # the client builds the window's car only with a serial (2016 0x529160 -> 0x58f960: serial 0 = no car model,
        # 0x4dad60 never called): a bot is never online, so its world serial (bots.serial_of) shows its car too (user
        # 2026-12-12: "Consegue fazer o carro aparecer no my info de alguem?")
        from . import bots
        if await bots.is_bot(c.cid):
            serial = bots.serial_of(c.cid)
    out += struct.pack('<II', serial, c.city)
    from ..version import is_2016
    size = CHAR_INFO_ACK_2016 if is_2016() else CHAR_INFO_ACK
    send(session, Frame(0x295, bytes(out.ljust(size, b'\0'))))



NAME_BY_CID_SQL = "SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s"


@on(SVC, C2S, 0x29e)
async def game_char_info_offline(session, frame):
    """0x29e GameCharInfoOffLine (2016 only; sender 0x8472d0, 0x38 bytes with the type): wchar[21] name @2, i64 cid
    @0x2c, u32 mode @0x34 (from a list: the name, cid 0, mode 2 (0x67a65b); from a record: no name, the cid, mode 3
    (0x67a748)) -> 0x29f GameCharInfoOffLineAck (handler 0x52f200, 0x147 bytes): the 2016 XiCharInfo (0x141) @2, u32
    the mode @0x143 (1: the client only keeps the cid; 2 / 3: the info window 0xe, with no car). Online or not."""
    from ..version import is_2016
    if not is_2016() or len(frame.payload) < 0x36:
        return
    name = read_wstr(frame.payload, 0, 0x2a).strip()
    cid, mode = struct.unpack_from('<qI', frame.payload, 0x2a)
    if not name and cid > 0:
        db = context.db
        r = await db.row(NAME_BY_CID_SQL, (db.server_id, cid))
        name = (r[0] or '').strip() if r else ''
    s = online(name) if name else None
    p = s.state['player'] if s else (await player.load(name) if name else None)
    if not p:
        return error(session, '20019')
    send(session, Frame(0x29f, p.char.encode() + struct.pack('<I', mode)))


@on(SVC, C2S, 0x35e)
async def cbattle_time(session, frame):
    act, = struct.unpack_from('<i', frame.payload) if len(frame.payload) >= 4 else (0,)
    send(session, Frame(0x35f, struct.pack('<iI', act, battle_time())))


@on(SVC, C2S, 0x387)
async def cbattle_instance(session, frame):
    act, = struct.unpack_from('<i', frame.payload) if len(frame.payload) >= 4 else (0,)
    send(session, Frame(0x388, struct.pack('<iI', act, 0)))


PLAYER_INFO, MAX_KEYS = 0xd8, 0x28
VISUAL_2011 = 0x36                             # XiVisualItem (2011)
# VisualItem.xlt category -> offset of its i16 in the 2011 XiVisualItem: the 2008 struct (ZoneServer.pdb:
# Neon, Plate, Decal, DecalColor, AeroBumper, AeroIntercooler, AeroSet, MufflerFlame, Wheel, Spoiler,
# Reserve), from AeroBumper on 6 bytes further on, with two 2011 slots in the old reserve: roof items and air ducts. The client
# reads @0xe/0x10/0x12/0x18/0x1a/0x1c in the car model 0x468100 with categories 4, 5, 6, 7, 47, 52 and
# the wheels @0x16 (0x4baf70). The first version put category c @6 + 2c: right for 4-6 and 8 only; the
# booster flame (10) went into the roof slot and showed an X-cat Doll on the car (user, 2026-10-13).
# Neon, plate and decal are at the 2008 offsets (neon @0, plate @2, decal @4, decal colour u32 @6): the car model
# (2011 0x468100, 2016 0x471170) reads plate +2 (category 9), plate text +0x26, decal +4 and its colour +6. They were
# 6 bytes on (@6 / 8 / 0xa) like the aero slots: other players saw no decal (user, 2026-10-20, 2016; 2011 too).
DECAL, DECAL_COLOUR = 11, 0x06                 # VisualItem category of decals; their colour in XiVisualItem
NEON, NEON_COLOUR = 2, 0x0a                    # neon; its colour (u32 @0xa: 2016 0x4cd2b0 takes it for neons above
                                                # 6 with Etc.ColorSetReform on, 0 = no neon; 1-6 are fixed colours)
PLATE, PLATE_TEXT, PLATE_CHARS = 9, 0x26, 8     # licence plates; their text (wchar, the car model copies at most 8 with
                                                # 0x43ddd0 into car data +0x172 and compares it with wcscmp)
VISUAL_OFFSETS = {2: 0x00, 9: 0x02, 11: 0x04, 4: 0x0e, 5: 0x10, 6: 0x12, 10: 0x14, 8: 0x16, 48: 0x16, 7: 0x18,
                  47: 0x1a, 52: 0x1c}


def aero_model(vis, v, car):
    """The look of a generic aero set (category 6 with no index: pc_Aero, pc_Aero2, pc_AeroMK2, ...): the shop writes
    10 reserved characters + car type (3 digits) + style (1) + the VisualItem UniqueId of the car's own aero model (5),
    e.g. "          081220082" = car 81, style 2, pc_0073s_03 "Drifter aerokit Mk.2" (index 312). -> its index, or 0.
    Until 2026-10-14 these sent 0: other players saw the car without its aero kit (user)."""
    tail = (v.data or '')[10:].strip()
    if vis.category != 6 or len(tail) < 5 or not tail[-5:].isdigit():
        return 0
    model = context.data.visuals.get(int(tail[-5:]))
    if not model or model.category != 6 or (model.cars and car.car_type not in model.cars):
        return 0
    return model.index


def visual_item(p):
    """XiVisualItem, 2011 (0x36 bytes): an i16 per look (VISUAL_OFFSETS) holding the item's number inside
    its category (the table's "index" column, from 1; 0 = none, the client then takes the car's default);
    a decal's colour (u32 @6, from its item text), the plate's text (wchar[8] @0x26), the neon's colour (u32 @0xa); the rest 0 (the bytes after 0x1e are not known). A remote
    car's info is applied by 0x4bc9c0 -> car model 0x468100, which checks each value with 0x769460 (car
    type, category - 1, number: 1 .. the category's item count, and the item must fit the car type).
    Sending VisualItem ids in the 2008 slots showed no wheels (user, 2026-10-13).
    The 2011 stat items (index 0 in the table: "Tire S5", "AeroWing S5", ...) get their look chosen at
    the purchase; the client sends it as the item text and it is the number for the slot: a TireList.xlt
    "Tire ID" ("54") or a SpoilerList.xlt "Spoiler ID" ("26"), the same numbering as the classic items'
    index (tires 1-18, glossy tires 31.., spoilers 1-23, SpoilerList from 24). Glossy tires are their
    own category (48) but go on the wheels. Items of other categories (drinks, Sticker Glue, ...) have no
    slot."""
    out = bytearray(VISUAL_2011)
    car = p.car
    for v in p.vsitems:
        vis = context.data.visuals.get(v.table_idx)
        if not (car and vis and v.state == 1 and v.car_id == car.car_id):
            continue
        offset = VISUAL_OFFSETS.get(vis.category)
        text = (v.data or '').strip()
        number = vis.index or (int(text) if text.isdigit() and len(text) <= 4 and vis.category != PLATE else 0) \
            or aero_model(vis, v, car)
        if offset is not None and number:
            struct.pack_into('<h', out, offset, number)
            if vis.category == DECAL and text.lstrip('-').isdigit():
                # its colour, from the shop as the item text (a signed ARGB, "-16185079" = 0xff090909): u32 @6
                # after the decal. The car takes it as a colour with Etc.ColorSetReform on, else its low byte as a
                # palette number (2016 0x471876, 2011 0x468745); with 0 other players saw no decal (user, 2026-10-20)
                struct.pack_into('<I', out, DECAL_COLOUR, int(text) & 0xffffffff)
            if vis.category == NEON and text.isdigit():
                # its colour, the item text as a decimal RGB ("16382457" = 0xf9f9f9; user, 2026-10-20: no neon for others)
                struct.pack_into('<I', out, NEON_COLOUR, int(text) & 0xffffffff)
            if vis.category == PLATE:
                # the plate's text (the item text as the client sent it; user, 2026-10-20: not shown to others)
                plate = (v.data or '').rstrip('\0')[:PLATE_CHARS].encode('utf-16le')
                out[PLATE_TEXT:PLATE_TEXT + len(plate)] = plate
    return bytes(out)


def player_info(session):
    """XiPlayerInfo of the session's character, 2011 size (0xd8). The 2011 client reads the 2008 fields
    at the 2008 offsets (its uses of a car's info pointer [car+0x41e0]: name @0, u16 serial @0x1a, age
    @0x1c, i64 cid @0x1e, u16 level @0x26, u32 exp @0x28, i64 team @0x2c, team mark @0x34, team name
    @0x3c, u16 team level @0x58, XiVisualItem @0x5a) and takes the first 0x96 bytes from the server
    (handler 0x519f00); the bytes after XiVisualItem (@0x90: u16 @0x92, u8 @0x95 are read): u8 @0x95 = the
    delivery cargo the player carries (a_i_%04u model number, 0 none; jobs.set_delivery_item), drawn above
    their car by the other clients (0x6eac50); the rest is not known: 0."""
    from .records import wstr
    from .crews import crew_level
    p = session.state['player']
    c = p.char
    out = (wstr(c.name, 26) + struct.pack('<HHqHI', session.state.get('serial', 0),
                                           session.state.get('visual_age', 1) & 0xffff, c.cid, c.level, c.exp)
           + struct.pack('<qq', c.team_id, c.team_mark if c.team_id >= 0 else -1) + wstr(c.team_name, 28)
           + struct.pack('<H', crew_level(session.state.get('crew')) if c.team_id > 0 else 0) + visual_item(p))
    assert len(out) == 0x5a + VISUAL_2011
    out = bytearray(out.ljust(PLAYER_INFO, b'\0'))
    out[0x95] = session.state.get('cargo', 0) & 0xff
    # the client's own block (0x537ed0) also has u16 avatar @0x96 (char +0x36) and u16 guild type @0x98 (char +0xf1,
    # 1 = ROO: car 0x4ba640 tests it); 0x322 drops everything after 0x96, 0x329 keeps it (user, 2026-10-16: another
    # player still saw a ROO driver as OMD)
    struct.pack_into('<HH', out, 0x96, c.avatar & 0xffff, c.guild & 0xffff)
    return bytes(out)


@on(SVC, C2S, 0x321)
async def player_info_req(session, frame):
    """0x321 PlayerInfoReq (u32 n, n x XiPlayerKey: u16 serial, u16 age), sent for every car the client
    sees and does not know (again every 10 s until answered, and when a car's age changes) -> 0x329 (2011;
    2008: 0x322) PlayerInfoRes (u32 n, n x XiPlayerInfo) for the serials that are in the game (Cmd_PlayerInfoReq
    0x5eba80, at most 40 keys). Without it the other players have no name, no profile (the client's
    0x294 goes out with an empty name) and no visual items on their cars."""
    p = frame.payload
    if len(p) < 4:
        return
    n = min(struct.unpack_from('<I', p)[0], MAX_KEYS, (len(p) - 4) // 4)
    by_serial = {s.state.get('serial'): s for s in list(sessions.values()) if s.state.get('player')}
    keys = [struct.unpack_from('<H', p, 4 + 4 * i)[0] for i in range(n)]
    found = [by_serial[k] for k in keys if k in by_serial]
    from . import bots
    if bots.enabled():                              # bots' cars (botcity.py): their info and nameplate
        for k in keys:
            if k not in by_serial and k >= bots.SERIAL_BASE:
                got = await bots.player_info_bot(k)
                if got:
                    send(session, Frame(0x329, struct.pack('<I', 1) + got[0]), got[1])
    if found:
        # 0x329 PlayerInfoRes (2011: handler 0x519e90 stores the whole 0xd8 bytes; 0x322 "PlayerInfoOld" 0x519f00
        # keeps only the first 0x96 and zeroes the avatar / guild / 0xd0 / 0xd4 fields)
        send(session, Frame(0x329, struct.pack('<I', len(found)) + b''.join(player_info(s) for s in found)))
        from .stickers import info_frame
        from .licenses import nameplate_frame
        for s in found:                             # their stickers (Cmd_PlayerInfoReq: StickerInfoRes)
            f = await info_frame(s)
            if f:
                send(session, f)
            send(session, nameplate_frame(s))       # their mounted licenses (nameplate)


def is_admin(session):
    p = session.state.get('player')
    member = (session.state.get('member') or '').lower()
    return bool(p) and (p.char.ptype == 'A' or member in context.data.admins)


def char_update(session):
    p = session.state['player']
    send(session, Frame(0x169, p.char.encode()))
    for f in stat_frames(p):
        send(session, f)


@on(SVC, C2S, 0x82)
async def game_stream(session, frame):
    if len(frame.payload) < 2:
        return
    n, = struct.unpack_from('<H', frame.payload)
    text = read_wstr(frame.payload, 2, n).strip()
    words = text.split()
    if words and words[0].lower().lstrip('/') == 'report':     # /report <sticker name> [reason]: anyone
        from .stickers import report
        return await report(session, words[1:])
    from .rush import RUSH_COMMANDS, gm_command as rush_command
    name = words[0].lower().lstrip('/') if words else ''
    if name.startswith('gm') and name[2:] in RUSH_COMMANDS:
        name = name[2:]
    if name in RUSH_COMMANDS and is_admin(session):    # the 2008 server's rush commands, by their own names
        reply = await rush_command(name, words[1:])
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if not words or not words[0].lower().startswith('gm') or not is_admin(session):
        return
    cmd, args = words[0].lower(), words[1:]
    if cmd in ('gmbadsticker', 'gmgoodsticker', 'gmreports'):
        from .stickers import gm_command
        return await gm_command(session, cmd, args)
    if cmd == 'gmdrift':                        # gmdrift <drift item id> [days]: a drift shop item (0 days = for good)
        from .driftuse import Gains, give_drift_item
        p, t = session.state.get('player'), context.data
        name = args[0] if args else ''
        days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 0
        if name not in t.visual_index:
            close = [k for k in t.visual_index if name.lower() in k.lower()][:5] if name else []
            reply = f'no drift item {name!r}' + (f'; like: {", ".join(close)}' if close else '')
        else:
            gains = Gains()
            await give_drift_item(p, name, days, gains, session)
            gains.send(session, p)
            from .items import bonus_update
            send(session, bonus_update(p))
            reply = f'drift item {name} given ({days or "no"} days limit)'
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmsets':                         # gmsets [set]: one of every set part (or of one set: gmsets kayla)
        from .combo import take
        from .items import mod_list
        p, t = session.state.get('player'), context.data
        want = args[0].lower() if args else ''
        rows = [r for r in t._part_rows if r[2].startswith('si_') and not r[2].endswith('_to')
                and (not want or r[1].lower() == want)]
        room = (p.char.hancoin_inven + 2) * 20 - sum(1 for i in p.items if not i.car_id)
        if not rows or len(rows) > room:
            reply = (f'no such set: {want}' if not rows else f'{len(rows)} parts need {len(rows)} free slots, {room} free')
        else:
            got = [await take(p, t.item_info(t.item_index[r[2]])) for r in rows]
            send(session, mod_list(*got))
            reply = f'{len(got)} set parts given ({len({r[1] for r in rows})} sets)'
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmpartytest':                    # gmpartytest on | off: party patrol test mode alone (partypatrol.py)
        from .partypatrol import gm_test
        reply = gm_test(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmvchasetest':                   # gmvchasetest on | off: Virtual HUV with two players (vchase.py)
        from .vchase import gm_test
        reply = gm_test(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmuctest':                       # gmuctest on | off: the Undercity alone (undercity.py)
        from .undercity import gm_test
        reply = gm_test(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmcbtest':                       # gmcbtest on | off: a channel battle attack alone (channels.py)
        from .channels import gm_test
        reply = gm_test(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd in ('gmcbattle', 'gmcbstart'):       # gmcbattle now | start | end | owner | status (channels.py);
        from .channels import gm_command        # gmcbstart [battle minutes] = gmcbattle start
        reply = await gm_command(session, (['start'] if cmd == 'gmcbstart' else []) + args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmtour':                         # gmtour start [minutes] | next | end | status | test on|off (championship.py)
        from .championship import gm_command
        reply = await gm_command(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmgate':                         # gmgate 0-7: every gate gives that reward; gmgate off
        from . import rooms
        rooms.forced_reward = int(args[0]) if args and args[0].isdigit() and int(args[0]) < rooms.REWARDS else None
        reply = (f'every gate now gives reward {rooms.forced_reward}' if rooms.forced_reward is not None
                 else 'gate rewards follow gate_rewards.txt again')
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmneo':                          # gmneo [name] [rare|u]: the strongest Neo City gear (2016, neocity.py)
        from .neocity import gm_gear
        target = online(args[0]) if args and args[0].lower() not in ('rare', 'u') else session
        ok, reply = (await gm_gear(target, args[1:] if target is not session else args) if target
                     else (False, f'{args[0]} is not online'))
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmevent':                        # gmevent [event on|off|auto]: season events (native/events.py)
        from .. import events
        reply = events.gm_command(args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmcar':                          # gmcar [name] car name [V1-V9]: a car (with its key) by its name
        ok, reply = await gm_car(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmcoin':                         # gmcoin [name or account] amount: G Coin (Hancoin) to an account
        if len(args) == 1:
            args = [session.state['player'].char.name] + args
        ok, reply = await admin.command('coin', args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmrushevent':                    # gmrushevent [name] [hp]: GM rush event, that car is the monster (2016)
        reply = gm_rush_event(session, args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd == 'gmcrewexp':                      # gmcrewexp [name] amount: crew EXP to that character's crew (2016)
        if len(args) == 1:
            args = [session.state['player'].char.name] + args
        ok, reply = await admin.command('crewexp', args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    if cmd[2:] in ADMIN_COMMANDS:
        ok, reply = await admin.command(cmd[2:], args)
        session.log.note(f'GM {text!r}: {reply}')
        return admin.message(session, reply)
    ok, reply = await gm(session, cmd, args)
    session.log.note(f'GM {text!r}: {reply}')
    admin.message(session, reply)


RUSH_EVENT_HP = 10000


def gm_rush_event(session, args):
    """0xfc3 GMEventRush (2016 only; handler 0x545330, 8 bytes: u32 HP @2, u16 serial @6; SIZED_PROTOCOL section 1):
    a GM rush event in the GM's area, with one player's car as the rush monster. Each client shows the rush panel
    (boss HP bar) and "GM Event rush time start. GM HP:%d"; the one whose serial it is also "I am rush monster." and
    takes the HP. The handler returns at once unless the receiving character's PType is below 'N' (0x545344: the GM
    check the client also uses for its debug lines), so only GM accounts see it. No stop message exists."""
    from ..version import is_2016
    from ..area import worlds
    if not is_2016():
        return 'gmrushevent: 2016 only'
    hp = int(args[-1]) if args and args[-1].isdigit() else RUSH_EVENT_HP
    name = ' '.join(a for a in args if not a.isdigit()) or session.state['player'].char.name
    target = online(name)
    if target is None:
        return f'gmrushevent: {name} is not online'
    by_serial = {s.state.get('serial'): s for s in sessions.values() if s.state.get('serial') is not None}
    me = session.state.get('serial')
    area = next((c.area for cars in worlds['area'].areas.values() for c in cars.values()
                 if c.serial == me and c.area is not None), None)
    if area is None:
        return 'gmrushevent: you are not in an area'
    serials = {c.serial for c in worlds['area'].cars(area).values()}
    frame = Frame(0xfc3, struct.pack('<IH', hp, serial_of(target) & 0xffff))
    told = [by_serial[x] for x in serials if x in by_serial]
    for s in told:
        send(s, frame)
    return f'GM rush event in area {area}: {target.state["player"].char.name} is the monster, HP {hp} ({len(told)} players)'


GM_PART_MAX_LEVEL = 20          # ItemUpgradeClient.tdf has 20 steps (players enhance up to upgrade.MAX_LEVEL 15)
GM_DOCK_MAX_PURPLE = 25         # the client's largest "Docking Bonus" (docking.purple_assist)
GM_DOCK_MAX_WHITE = 99


def gm_part_args(info, extra):
    """gmitem's part words after the count: [+LEVEL] [A|B|C TIER] (convert type and PartModify_Client.tdf row
    1-34, as convert.py: A speed, B acceleration, C booster time + durability); for a docking item [+PURPLE]
    [WHITE] (purple 0-25 = its docking_b assist, white = its base points, docking.py) -> () none given,
    (level, assist A, assist B, belonging, white), or None when they are wrong or the item is neither."""
    if not extra:
        return ()
    from .combo import PART_KINDS
    from .convert import UNTRADEABLE_ROWS, rows
    from .docking import PART_OF_DOCK, purple_assist
    if info.kind in PART_OF_DOCK:
        purple, white = 0, 0
        if extra[0].startswith('+'):
            if not extra[0][1:].isdigit() or not 0 <= int(extra[0][1:]) <= GM_DOCK_MAX_PURPLE:
                return None
            purple, extra = int(extra[0][1:]), extra[1:]
        if extra:
            if len(extra) > 1 or not extra[0].isdigit() or int(extra[0]) > GM_DOCK_MAX_WHITE:
                return None
            white = int(extra[0])
        return 0, purple_assist(purple), '', 0, white
    if info.kind not in PART_KINDS and not info.kind.startswith('op_'):
        return None
    level, a, b, belonging = 0, '', '', 0
    if extra[0].startswith('+'):
        if not extra[0][1:].isdigit() or not 0 <= int(extra[0][1:]) <= GM_PART_MAX_LEVEL:
            return None
        level, extra = int(extra[0][1:]), extra[1:]
    if extra:
        pair = {'a': 0, 'b': 1, 'c': 2}.get(extra[0].lower())
        tier = int(extra[1]) if len(extra) > 1 and extra[1].isdigit() else len(rows())     # no tier: the best row
        if pair is None or not 1 <= tier <= len(rows()) or len(extra) > 2:
            return None
        a, b = rows()[tier - 1][pair * 2], rows()[tier - 1][pair * 2 + 1]
        belonging = 1 if tier - 1 < UNTRADEABLE_ROWS else 0
    return level, a, b, belonging, 0


async def gm_part(p, info, level, a, b, belonging, white):
    """A new part with an enhancement level and converted options, or a docking item with its purple and white
    points (gmitem) -> (item, NEW)."""
    from .convert import ASSIST_SQL
    from .docking import POINTS_SQL
    from .items import NEW, new_item
    from .upgrade import UPGRADE_SQL
    db = context.db
    from .items import roll_base
    it = await new_item(p, info, 1, roll_base(info, perfect=True))     # GM parts: the perfect base
    if info.item_id.startswith('dock_'):
        it.box, it.assist_a = white, a
        await db.execute(POINTS_SQL, (it.random, white, a, db.server_id, p.char.cid, it.inven_idx))
        return it, NEW
    it.upgrade, it.assist_a, it.assist_b, it.belonging = level, a, b, max(it.belonging, belonging)
    await db.execute(UPGRADE_SQL, (level, db.server_id, p.char.cid, it.inven_idx))
    await db.execute(ASSIST_SQL, (a, b, it.belonging, db.server_id, p.char.cid, it.inven_idx))
    return it, NEW


GMCAR_USAGE = 'gmcar [name] car name [V1-V9] (the shown name, e.g. AXIS ST; the model name; pc_0199s; or the car number)'


def find_cars(query):
    """VehicleList player cars matching query -> [(Unique Id, row)]: an exact shown name (UI Name), model name
    (Car Name), model file (pc_0199s) or Unique Id first, else the cars whose names contain it."""
    t, q = context.data, query.strip().lower()
    cars = [(u, v) for u, v in sorted(t.vehicles.items()) if v.get('Vehicle') == '0' and (u, 1) in t.upgrade]
    names = lambda v: (v.get('UI Name', '').strip().lower(), v.get('Car Name', '').strip().lower(),
                       v.get('File Name', '').strip().lower().rsplit('.', 1)[0])
    exact = [(u, v) for u, v in cars if q in names(v) or q == str(u)]
    if exact:
        ui = [(u, v) for u, v in exact if names(v)[0] == q]
        return ui or exact
    return [(u, v) for u, v in cars if any(q in n for n in names(v))]


async def gm_car(session, args):
    """gmcar [name] car name [V1-V9]: the car at that grade (V1 when not given) to a character online (the GM
    without a name), as a gift box gives one: the car with full Mittron, its key, 0x62 RewardCar. -> (done, reply)."""
    from .cars import create_car
    from .driftuse import Gains
    from .items import NEW, new_item
    target = session
    if len(args) > 1 and online(args[0]):
        target, args = online(args[0]), args[1:]
    grade = 1
    if len(args) > 1 and args[-1].lower().lstrip('v').isdigit() and len(args[-1].lstrip('vV')) == 1:
        grade, args = int(args[-1].lower().lstrip('v')), args[:-1]
    if not target or not args or not 1 <= grade <= 9:
        return False, f'usage: {GMCAR_USAGE}'
    found = find_cars(' '.join(args))
    if not found:
        return False, f'no car {" ".join(args)!r} (' + GMCAR_USAGE.split('(', 1)[1]
    if len(found) > 1:
        return False, (f'{len(found)} cars match {" ".join(args)!r}: '
                       + ', '.join(f'{v.get("UI Name")} ({u})' for u, v in found[:12]) + (' ...' if len(found) > 12 else ''))
    uid, v = found[0]
    p, t = target.state['player'], context.data
    car = await create_car(target, p, uid, grade)
    if not car:
        return False, f'{p.char.name}: no garage space (or no V{grade} row for {v.get("UI Name")})'
    gains = Gains()
    gains.cars.append(car)
    key = v.get('File Name', '').rsplit('.', 1)[0]
    if key in t.item_index:
        gains.items.append((await new_item(p, t.item_info(t.item_index[key]), 1, car.car_id), NEW))
    gains.send(target, p)
    return True, f'{p.char.name} got {v.get("UI Name")} V{car.grade} ({v.get("Car Name")}, car number {uid})'


GM_USAGE = {'gmitem': 'gmitem [name] item-id [count] [+level] [A|B|C [tier]] (docking: [+purple] [white])', 'gmlevel': 'gmlevel [name] level (1-200)',
            'gmexp': 'gmexp [name] exp', 'gmmoney': 'gmmoney [name] Mito (below 0 takes it)'}


def part_text(info, part):
    """What gm_part_args asked for, for the reply: "+20, converted tier 34 (Speed Up 6 + Speed Up 6)", or a
    docking item's "purple 25, white 35"."""
    from .convert import assist_name, tier_of
    from .records import Item
    level, a, b, _, white = part
    if info.item_id.startswith('dock_'):
        from .docking import purple_points
        d = Item(0, 0, info.item_id, 0, 1, 0, 0, 0, 0, a, '', white, 0)
        return f'purple {purple_points(d)}, white {white}'
    out = [f'+{level}'] if level else []
    if a:
        it = Item(0, 0, info.item_id, 0, 1, 0, 0, level, 0, a, b, 0, 0)
        names = ' + '.join(assist_name(x) for x in (a, b))
        out.append(f'converted tier {tier_of(it) + 1} ({names})')
    return ', '.join(out)


def like_items(word):
    """'; like: i_s_000015 Enigma, ...': items whose id or shown name has the word."""
    t, word = context.data, word.lower()
    infos = (t.item_info(i) for i in t.item_index.values())
    close = [f'{i.item_id} {i.name}'.strip() for i in infos if i and (word in i.item_id.lower() or word in i.name.lower())]
    return f'; like: {", ".join(close[:5])}' if close else ''


async def gm(session, cmd, args):
    """The 2008 GM commands gmitem / gmlevel / gmexp / gmmoney -> (done, the reply shown to the GM)."""
    from .combo import PART_KINDS, take
    from .items import add_money, mod_list
    if cmd not in GM_USAGE:
        return False, (f'unknown GM command {cmd!r}: gmitem, gmlevel, gmexp, gmmoney, gmdrift, gmsets, gmneo, gmevent, gmgate, '
                       f'gmpartytest, gmvchasetest, gmuctest, gmcbtest, gmcbattle, gmcbstart, gmtour, gmcoin, gmcrewexp, gmrushevent, gmcar, gm' + ', gm'.join(ADMIN_COMMANDS))
    target = session
    if args and not args[0].lstrip('-').isdigit() and args[0] not in context.data.item_index:
        target = online(args[0])
        if not target:
            return False, f'no character {args[0]} online and no item {args[0]!r}' + like_items(args[0])
        args = args[1:]
    if not target or not args:
        return False, f'usage: {GM_USAGE[cmd]}'
    p, t, db = target.state['player'], context.data, context.db
    c = p.char
    if cmd == 'gmitem':
        info = t.item_info(t.item_index.get(args[0], -1))
        if not info:
            return False, f'no item {args[0]!r}' + like_items(args[0])
        has_count = len(args) > 1 and args[1].isdigit()
        count = min(int(args[1]) if has_count else 1, 99)
        if count < 1:
            return False, f'usage: {GM_USAGE[cmd]}'
        part = gm_part_args(info, args[1 + has_count:])
        if part is None:
            return False, (f'{info.item_id} is not a part: only the count can be given' if args[1 + has_count:]
                           and info.kind not in PART_KINDS and not info.kind.startswith(('op_', 'dock_'))
                           else f'usage: {GM_USAGE[cmd]} (level up to +{GM_PART_MAX_LEVEL}, tier 1-34; purple up '
                                f'to {GM_DOCK_MAX_PURPLE}, white up to {GM_DOCK_MAX_WHITE})')
        if part:
            send(target, mod_list(*[await gm_part(p, info, *part) for _ in range(count)]))
        else:
            send(target, mod_list(*[await take(p, info) for _ in range(count)]))
        what = f' {part_text(info, part)}' if part else ''
        return True, f'{c.name} got {count} x {info.name or info.item_id} ({info.item_id}){what}'
    try:
        value = int(args[0])
    except ValueError:
        return False, f'usage: {GM_USAGE[cmd]}'
    if cmd == 'gmlevel':
        if not 1 <= value <= 200:
            return False, f'usage: {GM_USAGE[cmd]}'
        c.level = value
        c.exp_base, c.exp_next = t.exp_bounds(value)
        c.exp = c.exp_base
        await db.execute(CHAR_EXP_SQL, (c.level, c.exp, db.server_id, c.cid))
        reply = f'{c.name} is now level {c.level}'
    elif cmd == 'gmexp':
        if value < 0:
            return False, f'usage: {GM_USAGE[cmd]} (0 or more)'
        before = c.level
        await add_exp(c, value)
        reply = f'{c.name} got {value} exp' + (f', level {before} -> {c.level}' if c.level != before else
                                                f' (level {c.level})')
    else:
        if not await add_money(c, value):
            return False, f'{c.name} has {c.mito} Mito: cannot take {-value}'
        reply = f'{c.name} {"got" if value >= 0 else "lost"} {abs(value)} Mito (now {c.mito})'
    char_update(target)
    return True, reply
