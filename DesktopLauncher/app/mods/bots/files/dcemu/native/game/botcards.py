"""The player's party bots and the race's bonus cards (user 2026-12-26 19:40: "os bots da minha party apenas, consegue
pegar uma carta aleatorio. Se eu nao estiver na corrida ou fora do jogo, ela apenas vai simular essa carta e vai dar o
item que fica na tabela dos cards").

- In a race with the player (rooms.result -> pvpreward.on_race_result opened the board): each of his party's bots in
  the room turns one free card, BOT_PICK seconds after the result (`pick_later`), as a player's pick: the card is rolled
  by pvpreward.roll_card for the bot's level, revealed to the room (0x1e4 with the bot's serial under it) and given to
  the bot in the database. Bots of other players / of the world turn none.
- A race without the player (the bots alone: botfarm's 'alone' race, the player out of the room or out of the game):
  `simulate` rolls the same card and gives it, with a party chat line when the player is online. (A race with the
  player and the client's PvP result flag off has no board: no card for anyone.)
The card's item goes into the bot's inventory (a stack of the same item grows when the item stacks); a Mito card adds
the Mito (pvpreward's kind 3)."""
import asyncio
import random
from types import SimpleNamespace

from .. import context

BOT_PICK = (2.0, 6.0)           # s after the result: a bot turns its card


def level_of(cid):
    from . import botworld
    return int(botworld.W.level.get(cid, 1) or 1)


async def give_item(cid, item_id, count):
    """item_id x count into the bot's inventory (an existing stack of it when the item stacks)."""
    from .bottrade import bot_char, bot_item
    from .items import STACK_SQL
    db = context.db
    b = await bot_char(cid)
    if b is None:
        return False
    idx = context.data.item_index.get(item_id)
    info = context.data.item_info(idx) if idx is not None else None
    top = int(getattr(info, 'stack_max', 1) or 1) if info else 1
    if top > 1:
        r = await db.row("SELECT INVENIDX, STACKNUM FROM SKID_ITEM_TB WHERE SERVERID=%s AND CID=%s AND ITEMID=%s"
                         " AND CARID=0 AND (STATE::bigint & 65535)=0 ORDER BY INVENIDX LIMIT 1",
                         (db.server_id, cid, item_id))
        if r is not None and int(r[1] or 0) + count <= top:
            await db.execute(STACK_SQL, (int(r[1] or 0) + count, db.server_id, cid, int(r[0])))
            return True
    await bot_item(cid, b[0], b[2], item_id, count)
    return True


async def grant(cid, card, item):
    """The card's prize for the bot -> its text ("Booster x1", "1000 Mito")."""
    kind, _idx, amount, _ = card
    if kind == 1 and item:
        await give_item(cid, item, max(1, amount))
        info = context.data.item_info(context.data.item_index[item]) if item in context.data.item_index else None
        return f'{(info.name if info and info.name else item)} x{max(1, amount)}'
    if kind == 3 and amount:
        from .items import add_money
        db = context.db
        r = await db.row("SELECT GOLD FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND CID=%s", (db.server_id, cid))
        await add_money(SimpleNamespace(cid=cid, mito=int(r[0] or 0) if r else 0), amount)
        return f'{amount} Mito'
    return ''


def party_bots(room):
    """The room's AIs that are bots of a party of a player in the room (cid -> ai)."""
    from . import bots
    mine = set()
    for m in room.humans:
        party = bots.party_of(m.session) if m.session is not None else None
        if party is not None:
            mine |= {b[0] for b in party.bots}
    return {a.bot_cid: a for a in room.ais if getattr(a, 'bot_cid', None) in mine}


def owner_session(cid):
    """The online session of the player whose party has this bot, or None."""
    from . import bots
    from .login import sessions
    for s in list(sessions.values()):
        party = bots.party_of(s) if s.state.get('player') else None
        if party is not None and any(b[0] == cid for b in party.bots):
            return s
    return None


async def pick_on_board(room, cid, ai):
    """The bot turns a free card of the board (as pvpreward.pick for a player) -> the prize text or None."""
    from .pvpreward import grid_frame, roll_card
    cards = getattr(room, 'bonus_cards', None)
    if cards is None or ('bot', cid) in room.bonus_picked:
        return None
    free = [i for i, c in enumerate(cards) if not c[3]]
    if not free:
        return None
    index = random.choice(free)
    card, item = roll_card(level_of(cid))
    card[3] = ai.serial
    cards[index] = card
    room.bonus_items[index] = item
    room.bonus_picked[('bot', cid)] = index
    room.cast(grid_frame([card], start=index))
    return await grant(cid, card, item)


async def pick_later(room, delay=None):
    """After a race with the player: his party's bots turn a card each (BOT_PICK s). No board there (the client's PvP
    result flag off): no card, as for the player."""
    bots_ = party_bots(room)
    if not bots_ or getattr(room, 'bonus_cards', None) is None:
        return
    await asyncio.sleep(delay if delay is not None else random.uniform(*BOT_PICK))
    note = next((m.session.log.note for m in room.humans if m.session is not None), None)
    for cid, ai in bots_.items():
        try:
            got = await pick_on_board(room, cid, ai)
            if note and got:
                note(f'bot cards: {ai.name!r} turned a card: {got}')
        except Exception as e:
            if note:
                note(f'bot cards: {e!r}')


async def simulate(cid, chat=True, name=None):
    """No board (the player not in the race / out of the game): the card rolled and given -> the prize text."""
    from .pvpreward import roll_card
    card, item = roll_card(level_of(cid))
    got = await grant(cid, card, item)
    s = owner_session(cid) if chat else None
    if s is not None and got:
        from .botchat import say
        from . import bots
        party = bots.party_of(s)
        who = name or next((b[1] for b in party.bots if b[0] == cid), 'Bot')
        say(s, 'party', who, f'Carta da corrida: {got}!')
    return got
