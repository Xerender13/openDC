"""Bots step 3: bots in the chat (from the Enhanced Rice BotChatter.cs / PartyTalk.cs), local only, off with the bots.

Every line goes out as 0x93 ChatMsgAck (wchar[10] room, wchar[16] sender, u32 colour 0, u16 length = characters
without the 0, the text + 0; the layout session.chat sends and Rice's Bots.Say). The texts are Portuguese without
accents, as Rice's. emulator.ini [bots]: chat = 1 (default; 0 = quiet bots), answer (180), chatter_min / chatter_max (seconds
between two lines of the general chat, 120 / 300), suggest (seconds between two suggestions of the party, 300).

- party chat ("party", room of the client's party tab): a bot that joins the bot party (bots.invite) greets in it;
  what the player writes there with a bot party (social has no party for it) comes back to the player (as
  Party.cast does) and one bot answers (two sometimes) after 1.5-4 s: a greeting, "bora", thanks, a laugh, a
  question, a goodbye (by the words) or, 40 %, something generic; the bot named in the text answers first. Quiet
  party for `suggest` s: one bot suggests something (HUV, Rush, Undercity, a race...). Marsteh and Brunizin.X in
  the same party, quiet for 3 minutes: their argument (Rice PartyTalk ScriptsM / ScriptsB, the two-person ones),
  once per party.
- general chat ("channel"): every chatter_min..chatter_max s a bot says a line to the player (an idle line, a race
  challenge (botrace.py, [bots] race = 1), a call for a party: "Alguem pra HUV? (responda bora)", or, without a crew,
  a crew of bots recruiting:
  "(responda sim)"). An answer (bora / sim / s / yes / y / eu / quero / to dentro) in the general chat only (user:
  "Apenas all") within `answer` s (180; an idle line in between keeps the call open, a new call replaces it):
  a race challenge -> botrace.open_challenge (a room "Desafio de <bot>" in the battle zone; the bot says where);
  a party call -> that bot joins the bot party (bots.join_party; the party of players, a full party: it says so);
  a crew call -> crews.apply to that crew (the bot master answers as bots.answer_apply does).
- auction ads: one line in ten of the general chat is a bot advertising one of its auction listings (botauction.ad).
- crew chat ("team"): a player in a crew with bots; a bot of the crew answers 60 % of the time.

Not done: whispers to a bot (0x94) still answer 20213 "does not exist"; the speech bubble over a car (area chat
0x23b) waits for bots driving in the city.
"""
import asyncio
import random
import re
import struct
import time

from ...handlers import on_open
from .. import context
from . import bots
from .login import SVC

rnd = random.Random()
ANSWER_SECONDS = 180                # default of [bots] answer (seconds to answer a call; user 2026-12-05)
ARGUE_QUIET = 180

YES = re.compile(r"^\s*(bora+|sim|s|yes|y|eu|eu vou|quero|to dentro|vamo+s?|partiu|claro|ok|да|го|давай|иду|хочу|конечно|ок)\b", re.I)
KINDS = [
    ('greet', re.compile(r"\b(oi+|ola|eae|eai|e ai|salve|fala+|hey|hi|hello|bom dia|boa tarde|boa noite|yo|привет|здравствуй\w*|хай|здорово)\b", re.I)),
    ('bye', re.compile(r"\b(tchau|flw|falou|bye|fui|ate mais|vou sair|vou dormir|пока|до свидания|бб)\b", re.I)),
    ('thanks', re.compile(r"\b(valeu|vlw|obrigad\w*|obg|brigad\w*|thanks|thx|ty|tmj|спасибо|спс|благодар\w*)\b", re.I)),
    ('go', re.compile(r"\b(bora+|vamos|vamo|partiu|go|lets|corre|corrida|го|погнали|поехали|гонка)\b", re.I)),
    ('laugh', re.compile(r"(k{3,}|(ha){2,}|(he){2,}|rsrs|lol|lmao|(ха){2,}|(ах){2,}|лол)", re.I)),
    ('question', re.compile(r"\?")),
]

# {p} = the player's name, {b} = the bot's name
LINES = {
    'join': {
        '': ["Opa, {p}! Valeu pelo convite!", "Bora, {p}! To junto!", "Eae galera! Cheguei.", "Cheguei! Pra onde vamos?"],
        'competitivo': ["Entrei. Tenta acompanhar, {p}!", "Beleza, mas eu vou na frente.", "Cheguei. Quem e o mais rapido aqui? Eu."],
        'comerciante': ["Cheguei! Se precisar de peca, fala comigo.", "Opa! Party boa da lucro, bora.", "Entrei! Depois passa no leilao comigo."],
        'calado': ["oi", "...cheguei.", "blz", "to aqui"],
    },
    'greet': {
        '': ["Eae, {p}!", "Opa, tudo certo?", "Salve, {p}!", "Fala, {p}! Bora andar?"],
        'competitivo': ["Fala, {p}. Pronto pra perder?", "Eae. Bora correr logo?"],
        'comerciante': ["Opa, {p}! Precisando de alguma peca?", "Fala, {p}! Bom dia pra negocios."],
        'calado': ["oi", "eae", "opa"],
    },
    'bye': {
        '': ["Falou, {p}! Ate mais.", "Tchau, {p}! Foi bom andar contigo.", "Flw! Ate a proxima."],
        'competitivo': ["Vai fugir? Ta bom, ate a proxima.", "Falou. Proxima vez eu ganho de novo."],
        'comerciante': ["Ate mais! Volta pro leilao depois.", "Falou, {p}! Bons negocios."],
        'calado': ["flw", "tchau"],
    },
    'thanks': {
        '': ["Tmj, {p}!", "Nada, {p}! Estamos juntos.", "Que isso, precisando e so chamar."],
        'competitivo': ["De nada. Mas a proxima e minha.", "Tmj. Agora bora treinar."],
        'comerciante': ["Tmj! Amizade boa vale mais que mito.", "Nada! Depois me ajuda no leilao."],
        'calado': ["tmj", "nada"],
    },
    'go': {
        '': ["Bora!", "Partiu!", "To junto, {p}!", "Vamo nessa!"],
        'competitivo': ["Bora! Quem chegar por ultimo paga o nitro.", "Partiu, e eu chego primeiro."],
        'comerciante': ["Bora! Mas na volta passa no leilao.", "Vamo! Tempo e dinheiro."],
        'calado': ["bora", "ok", "vamo"],
    },
    'laugh': {
        '': ["kkkkk", "Hahaha boa!", "kkk ri alto aqui", "rsrs"],
        'competitivo': ["kkk ri agora, depois na corrida a gente ve.", "Haha, engracado. Mas eu ainda sou melhor."],
        'comerciante': ["kkkk boa!", "Hahaha essa valeu ouro."],
        'calado': ["kk", "haha"],
    },
    'question': {
        '': ["Boa pergunta... acho que sim!", "Hmm, nao sei. Bora descobrir?", "Acho que nao, {p}.", "Sei la, mas bora!"],
        'competitivo': ["Pergunta pro melhor: eu. E a resposta e sim.", "Isso importa? Bora correr."],
        'comerciante': ["Depende do preco, kkk.", "Pergunta no leilao, la tem resposta pra tudo."],
        'calado': ["sei la", "talvez", "hm"],
    },
    'other': {
        '': ["Verdade.", "Pode crer!", "Faz sentido, {p}.", "Hmm, entendi.", "Isso ai!"],
        'competitivo': ["Tanto faz, bora correr.", "Ok, mas eu sou mais rapido."],
        'comerciante': ["Interessante... isso vale quanto?", "Boa! Anotado."],
        'calado': ["ok", "hm", "blz"],
    },
    'suggest': {
        '': ["Que tal uma corrida? Cria a sala na Battle Zone que a gente entra.", "Bora cacar HUV? Liga a sirene que eu vou na frente.",
             "Rush Time! Bora derrubar o boss juntos?", "Ta parado ai, {p}? Bora pra Undercity!", "Vamos fazer umas entregas? Da um dinheiro bom.",
             "Que tal uma patrulha? Eu pego os pontos do outro lado.", "Bora la no leilao ver as promocoes?"],
        'competitivo': ["Parado nao da. Bora uma corrida, {p}? Te dou vantagem.", "Bora Rush Time, quero ver quem da mais dano."],
        'comerciante': ["Queria uma peca melhor pro meu carro... se ver no leilao, me avisa!", "Bora no leilao? Hoje tem coisa barata."],
        'calado': ["...bora fazer algo?", "HUV?"],
    },
    'idle': {
        '': ["Alguem viu o HUV por ai?", "Hoje a cidade ta animada!", "Acabei de subir de nivel!", "Que corrida boa agora pouco.",
             "Moon Palace ta lotado hoje.", "Alguem sabe a missao do Oros?", "Tunei o carro, ficou outra coisa.", "Bora, Drift City!"],
        'competitivo': ["Ninguem me passa hoje.", "Procurando alguem a altura pra correr.", "Bati meu recorde na volta de Koinonia!"],
        'comerciante': ["Leilao ta com preco bom hoje, aproveitem.", "Comprei barato e vendi caro, dia bom.", "Alguem precisando de peca?"],
        'calado': ["...", "bom dia", "eae"],
    },
    'call': {
        '': ["Alguem pra HUV? Faz party comigo! (responda bora)", "Bora Rush Time? Preciso de gente. (responda bora)",
             "Undercity agora, quem vem? (responda bora)", "Procurando party pra patrulha. Alguem? (responda bora)"],
        'competitivo': ["Quem aguenta acompanhar no HUV? (responda bora)", "Rush Time, quero gente que bate forte. (responda bora)"],
        'comerciante': ["Party pra entregas, da um dinheiro bom. Quem vem? (responda bora)"],
        'calado': ["party? (responda bora)"],
    },
    'race': {
        '': ["Quem encara uma corrida comigo? Vale bonus! (responda bora)", "Bora uma corrida na Battle Zone? (responda bora)",
             "Procurando adversario pra correr. Alguem? (responda bora)"],
        'competitivo': ["Duvido alguem me ganhar na Battle Zone. (responda bora)", "Quem tem coragem de correr comigo? (responda bora)"],
        'comerciante': ["Corrida valendo bonus, quem topa? (responda bora)"],
        'calado': ["corrida? (responda bora)"],
    },
    'race_ok': {'': ["Fechou, {p}! Abri a sala '{r}' na Battle Zone, secao {s}. Entra la e aperta Start!"]},
    'call_ok': {'': ["Fechou, {p}! Entrei na sua party.", "Boa, {p}! To na sua party, bora."], 'calado': ["blz, entrei"]},
    'call_late': {'': ["Ja fechou a party, {p}. Fica pra proxima!", "Ih, ja fui, {p}. Outra hora!"]},
    'recruit': {'': ["A crew {c} esta recrutando! Requisito: {r}. (responda sim para entrar)",
                     "Vagas na {c} ({r}). Quem quer entrar? (responda sim)"]},
    'recruit_low': {'': ["Foi mal, {p}, a {c} pede nivel {n} ou mais."]},
    'recruit_has': {'': ["{p}, voce ja tem crew. Sai dela antes se quiser vir."]},
    'team': {
        '': ["Isso ai, {p}!", "Crew unida e outra coisa.", "Tmj, {p}!", "Bora subir o nivel da crew!"],
        'competitivo': ["Nossa crew e a melhor, simples.", "Bora treinar, crew."],
        'comerciante': ["Doem mito pra crew, pessoal!", "Crew boa, negocio bom."],
        'calado': ["ok", "tmj"],
    },
}

# Rice PartyTalk: M = Marsteh (o melhor), B = Brunizin.X (o esperto); the two-person arguments
ARGUMENTS = [
    ["M:{B}, vai chupar um prego! Tu nem sabe trocar de marcha.", "B:Engracado, eu troco de marcha pensando. Ja tu...",
     "M:Eu nem preciso pensar, eu sou o melhor naturalmente.", "B:O melhor em perder o Rush pro boss, ne?",
     "M:Aquilo foi lag. Lag conta.", "B:Claro, claro. Lag que so acontece contigo.", "M:Quer apostar uma corrida agora?",
     "B:So se for valendo o teu carro.", "M:Esperto voce, hein. Nao vou cair nessa.", "B:Viu? Esperto e outra coisa."],
    ["B:{M}, vai cagar! Ta ocupando duas vagas com esse carro.", "M:O melhor carro merece duas vagas.",
     "B:O melhor carro, com o pior piloto.", "M:Repete isso numa corrida, esperto.",
     "B:Repito. Ja calculei a curva da ponte, tu perde ali.", "M:Calculou? Eu nem preciso de calculo, eu sou natural.",
     "B:Natural mesmo e tu errar a curva.", "M:Quem errou foi outro, nao eu.",
     "B:Mudou de assunto. Esperto que sou, percebi.", "M:Tsc. Bora logo que eu quero provar quem e o melhor."],
]
ARGUERS = {'M': 'Marsteh', 'B': 'Brunizin.X'}


def setting(key, default):
    return getattr(context, 'bots_chat', {}).get(key, default)


def answer_seconds():
    return max(30, int(setting('answer', ANSWER_SECONDS)))


def chat_on():
    return bots.enabled() and bool(setting('chat', 1))


_profiles = None


def profile(name):
    global _profiles
    if _profiles is None:
        try:
            _profiles = {b['name'].lower(): b for b in bots.load()['bots']}
        except (OSError, ValueError, KeyError):
            _profiles = {}
    return _profiles.get((name or '').lower(), {})


def line(kind, bot='', **kw):
    """A line of LINES[kind] for this bot's personality (its own lines or the common ones)."""
    table = LINES[kind]
    pers = profile(bot).get('personality', '')
    pool = list(table.get('', []))
    if pers in table:
        pool = table[pers] + (pool if pers != 'calado' else [])
    text = rnd.choice(pool)
    for k, v in dict(b=bot, **kw).items():
        text = text.replace('{' + k + '}', str(v))
    return text


def kind_of(text):
    for k, rx in KINDS:
        if rx.search(text):
            return k
    return 'other'


def chat_frame(room, name, text, colour=0):
    from .records import wstr
    from ...wire import Frame
    return Frame(0x93, wstr(room, 20) + wstr(name, 32) + struct.pack('<IH', colour, len(text))
                 + (text + '\0').encode('utf-16-le'))


def say(session, room, name, text):
    from .login import send
    if session.state.get('player'):
        from .botlang import tr, lang_of             # in this player's language (user 2026-12-29 11:03)
        send(session, chat_frame(room, name, tr(text, lang_of(session))))


def say_later(session, delay, room, name, text):
    async def run():
        await asyncio.sleep(delay)
        say(session, room, name, text)
    return asyncio.ensure_future(run())


def state(session):
    return session.state.setdefault('botchat', {'heard': time.monotonic(), 'suggested': time.monotonic(),
                                                'argued': None, 'offer': None})


def player_name(session):
    return session.state['player'].char.name


# ---- party ---------------------------------------------------------------------------------------------------------

def greet(session, name):
    """bots.invite: the bot that just joined says hello in the party."""
    if chat_on():
        say_later(session, 1.0 + rnd.random(), 'party', name, line('join', name, p=player_name(session)))


def text_of(payload):
    """The text of a 0x92 ChatMsg (wchar[10] room, u32 colour, u16 length, the text)."""
    length, = struct.unpack_from('<H', payload, 24)
    return payload[26:26 + 2 * length].decode('utf-16-le', 'replace').split('\0')[0]


def hear_party(session, frame_out, text):
    """session.chat "party" with a bot party: the line back to the player, then the bots answer. -> True if handled."""
    from .login import send
    party = bots.party_of(session)
    if not party or not party.bots:
        return False
    send(session, frame_out)
    if not chat_on():
        return True
    st = state(session)
    st['heard'] = st['suggested'] = time.monotonic()
    names = [b[1] for b in party.bots]
    low = text.lower()
    named = [n for n in names if n.lower() in low]
    first = named[0] if named else rnd.choice(names)
    kind = kind_of(text)
    if kind == 'other' and not named and rnd.random() > 0.4:
        return True
    p = player_name(session)
    delay = 1.5 + rnd.random() * 2.5
    say_later(session, delay, 'party', first, line(kind, first, p=p))
    others = [n for n in names if n != first]
    if others and kind in ('greet', 'bye', 'go', 'laugh') and rnd.random() < 0.5:
        second = rnd.choice(others)
        say_later(session, delay + 1.5 + rnd.random() * 2, 'party', second, line(kind, second, p=p))
    return True


def argument_lines(names):
    """The lines of an argument between Marsteh and Brunizin.X when both are in names, else None."""
    if not all(n in names for n in ARGUERS.values()):
        return None
    script = rnd.choice(ARGUMENTS)
    out = []
    for s in script:
        who, text = s.split(':', 1)
        for k, n in ARGUERS.items():
            text = text.replace('{' + k + '}', n)
        out.append((ARGUERS[who], text))
    return out


def party_tick(session, st, t):
    party = bots.party_of(session)
    if not party or not party.bots:
        st['argued'] = None
        return
    names = [b[1] for b in party.bots]
    if st['argued'] != party.id and t - st['heard'] >= ARGUE_QUIET:
        script = argument_lines(names)
        if script:
            st['argued'] = party.id
            st['heard'] = st['suggested'] = t
            d = 0.5
            for who, text in script:
                say_later(session, d, 'party', who, text)
                d += 2 + rnd.random() * 6
            return
    if t - st['suggested'] >= setting('suggest', 300) and t - st['heard'] >= 60:
        st['suggested'] = t
        b = rnd.choice(names)
        say(session, 'party', b, line('suggest', b, p=player_name(session)))


# ---- general chat: lines, party calls, crew recruiting ----------------------------------------------------------

async def channel_tick(session, st):
    """One line of the general chat by a bot: idle, a party call or (the player without a crew) a crew recruiting."""
    db = context.db
    p = session.state['player']
    r = rnd.random()                             # a new call replaces the open one; an idle line keeps it
    rows = await db.rows("SELECT CID, CNAME, TEAMID, NLEVEL FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND MEMBERID LIKE '\\_bot%%'"
                         " AND STATE='P'", (db.server_id,))
    party = bots.party_of(session)
    inside = {b[0] for b in party.bots} if party else set()
    rows = [x for x in rows if int(x[0]) not in inside]
    if not rows:
        return
    if r < 0.2 and p.char.team_id <= 0:
        from . import crews
        crewed = [x for x in rows if int(x[2] or -1) > 0]
        if crewed:
            who = rnd.choice(crewed)
            t = await crews.team(int(who[2]))
            if t and t['state'] == 'A':
                need = bots.min_level(t['name'])
                req = f'nivel {need} ou mais' if need > 1 else 'qualquer nivel'
                st['offer'] = dict(kind='crew', bot=str(who[1]), tid=t['tid'], name=t['name'], need=need,
                                   until=time.monotonic() + answer_seconds())
                return say(session, 'channel', str(who[1]), line('recruit', str(who[1]), c=t['name'], r=req))
    from . import botauction
    if 0.85 <= r < 0.95 and botauction.on():        # a bot advertising its listing in the auction
        got = await botauction.ad()
        if got:
            return say(session, 'channel', *got)
    who = rnd.choice(rows)
    name = str(who[1])
    from . import botrace
    if r < 0.4 and setting('race', 1) and not botrace.challenge_of(session):
        level = int(who[3] or 1)
        near = [x for x in rows if x is not who and abs(int(x[3] or 1) - level) <= 15]
        others = [(int(x[0]), str(x[1]), int(x[3] or 1)) for x in rnd.sample(near, min(len(near), rnd.randint(0, 2)))]
        st['offer'] = dict(kind='race', bot=name, racer=(int(who[0]), name, level), others=others,
                           until=time.monotonic() + answer_seconds())
        return say(session, 'channel', name, line('race', name))
    if r < 0.65 and (not party or len(party.bots) < bots.PARTY_MAX):
        st['offer'] = dict(kind='party', bot=name, cid=int(who[0]), until=time.monotonic() + answer_seconds())
        return say(session, 'channel', name, line('call', name))
    say(session, 'channel', name, line('idle', name))


async def hear_channel(session, text):
    """session.chat "channel": an answer (bora / sim ...) to the last call of a bot."""
    if not chat_on() or not YES.search(text):
        return False
    st = state(session)
    o = st.get('offer')
    if not o:
        return False
    st['offer'] = None
    p = session.state['player']
    pn = p.char.name
    d = 1.2 + rnd.random() * 1.5
    if time.monotonic() > o['until']:
        say_later(session, d, 'channel', o['bot'], line('call_late', o['bot'], p=pn))
        return True
    if o['kind'] == 'race':
        from . import botrace
        room, sec = await botrace.open_challenge(session, o['racer'], o['others'])
        say_later(session, d, 'channel', o['bot'], line('race_ok', o['bot'], p=pn, r=room.name, s=sec) if room else sec)
        return True
    if o['kind'] == 'party':
        why = await bots.join_party(session, o['cid'])
        say_later(session, d, 'channel', o['bot'], why or line('call_ok', o['bot'], p=pn))
        return True
    from . import crews
    if p.char.team_id > 0:
        say_later(session, d, 'channel', o['bot'], line('recruit_has', o['bot'], p=pn))
        return True
    if p.char.level < o['need']:
        say_later(session, d, 'channel', o['bot'], line('recruit_low', o['bot'], p=pn, c=o['name'], n=o['need']))
        return True
    await crews.apply(session, await crews.team(o['tid']), b'')
    return True


async def hear_team(session, text):
    """session.chat "team": a bot of the player's crew answers sometimes."""
    if not chat_on() or rnd.random() > 0.6:
        return
    db = context.db
    p = session.state['player']
    rows = await db.rows("SELECT CNAME FROM SKID_CHARACTER_TB WHERE SERVERID=%s AND TEAMID=%s AND MEMBERID LIKE '\\_bot%%'"
                         " AND STATE='P'", (db.server_id, p.char.team_id))
    if not rows:
        return
    names = [str(r[0]) for r in rows]
    named = [n for n in names if n.lower() in text.lower()]
    b = named[0] if named else rnd.choice(names)
    kind = kind_of(text)
    say_later(session, 1.5 + rnd.random() * 2.5, 'team', b, line('team' if kind == 'other' else kind, b, p=p.char.name))


@on_open(SVC)
async def botchat_loop(session):
    """The bots' own lines for this player: the party (suggestions, the argument) and the general chat."""
    next_line = time.monotonic() + 60
    from . import botauction
    while True:
        await asyncio.sleep(5)
        if bots.enabled() and session.state.get('player'):
            botauction.start(session.log.note)      # the bots' auction loop, if it stopped
            from . import botzone
            botzone.start(session.log.note)         # the bots' Battle Zone rooms, if they stopped
        if not chat_on() or not session.state.get('player') or not session.state.get('channel'):
            continue
        from .rooms import room_of
        if room_of(session):                         # in a race room: no general chatter
            continue
        st = state(session)
        t = time.monotonic()
        try:
            party_tick(session, st, t)
            if t >= next_line:
                lo = max(30, int(setting('chatter_min', 120)))
                next_line = t + lo + rnd.random() * max(0, int(setting('chatter_max', 300)) - lo)
                await channel_tick(session, st)
        except Exception as e:                       # never let the chatter break the session
            session.log.note(f'bot chat: {e!r}')
