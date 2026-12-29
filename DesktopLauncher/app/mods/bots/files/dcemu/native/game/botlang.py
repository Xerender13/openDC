"""The bots' chat lines in the player's language (user 2026-12-29 11:03: "ate os texto do bots tambem e para traduzir
nessas duas linguas", English and Russian).

Every line a bot writes is made in Portuguese where it is said (botchat.LINES, botfarm, botzone, ...); botchat.say
turns it into the language of the player who gets it: tr(text, lang_of(session)). TABLE has each Portuguese line as
it is written in the code, with {x} where the code puts a name or a number; the line said is matched against those
(the names and numbers are carried over). A line not in TABLE goes out in Portuguese (noted once in server.out).
Joined lines (give's reward, a delivery's "Volta dupla!", the deliveries unlocked " · ") are taken apart by SUFFIXES
and " · ".

The language: `botctl lang NAME pt|en|ru` (the launcher's overlay, with the language set in the launcher, for its
runner), else emulator.ini [bots] lang (pt). Room titles (the room list) and names from the game tables stay as they
are.
"""
import re

LANGS = ('pt', 'en', 'ru')
by_name = {}            # character name (lower) -> 'en' / 'ru' / 'pt' (botctl lang)

# value maps for a {x:map} placeholder: the captured text, word by word
MAPS = {
    'medal': {'ouro': ('gold', 'золото'), 'prata': ('silver', 'серебро'), 'bronze': ('bronze', 'бронза'),
              'sem medalha': ('no medal', 'без медали')},
    'stats': {'Velocidade': ('Speed', 'Скорость'), 'Curva': ('Cornering', 'Повороты'), 'Foco': ('Focus', 'Фокус'),
              'Ritmo': ('Rhythm', 'Ритм')},
    'shop': {'o Leilão': ('the Auction', 'на аукцион'), 'a Concessionária': ('the Dealership', 'в автосалон'),
             'a Battle Zone': ('the Battle Zone', 'в Battle Zone'), 'a Garagem': ('the Garage', 'в гараж'),
             'a Loja de peças': ('the Parts Shop', 'в магазин деталей'), 'o Crew Center': ('the Crew Center', 'в Crew Center'),
             'a loja': ('the shop', 'в магазин')},
    'kind': {'missao': ('mission', 'миссию'), 'missão': ('mission', 'миссию'), 'entrega': ('delivery', 'доставку'),
             'quest': ('quest', 'квест')},
    'req': {'qualquer nivel': ('any level', 'любой уровень')},
}

# (Portuguese as in the code, English, Russian)
TABLE = [
    # ---- botchat.LINES: join
    ("Opa, {p}! Valeu pelo convite!", "Hey, {p}! Thanks for the invite!", "Привет, {p}! Спасибо за приглашение!"),
    ("Bora, {p}! To junto!", "Let's go, {p}! I'm in!", "Погнали, {p}! Я с тобой!"),
    ("Eae galera! Cheguei.", "Hey everyone! I'm here.", "Всем привет! Я на месте."),
    ("Cheguei! Pra onde vamos?", "I'm here! Where are we going?", "Я тут! Куда едем?"),
    ("Entrei. Tenta acompanhar, {p}!", "I'm in. Try to keep up, {p}!", "Я в группе. Попробуй не отстать, {p}!"),
    ("Beleza, mas eu vou na frente.", "Alright, but I'm going first.", "Ладно, но я поеду первым."),
    ("Cheguei. Quem e o mais rapido aqui? Eu.", "I'm here. Who's the fastest here? Me.", "Я тут. Кто здесь самый быстрый? Я."),
    ("Cheguei! Se precisar de peca, fala comigo.", "I'm here! If you need parts, talk to me.", "Я тут! Нужны детали — обращайся."),
    ("Opa! Party boa da lucro, bora.", "Hey! A good party means profit, let's go.", "О! Хорошая группа — это прибыль, погнали."),
    ("Entrei! Depois passa no leilao comigo.", "I'm in! Come to the auction with me later.", "Я в группе! Потом заглянем на аукцион."),
    ("oi", "hi", "привет"),
    ("...cheguei.", "...here.", "...я тут."),
    ("blz", "ok", "ок"),
    ("to aqui", "here", "я тут"),
    # greet
    ("Eae, {p}!", "Hey, {p}!", "Привет, {p}!"),
    ("Opa, tudo certo?", "Hey, all good?", "О, как дела?"),
    ("Salve, {p}!", "Yo, {p}!", "Здорово, {p}!"),
    ("Fala, {p}! Bora andar?", "Hey, {p}! Wanna drive?", "Привет, {p}! Покатаемся?"),
    ("Fala, {p}. Pronto pra perder?", "Hey, {p}. Ready to lose?", "Привет, {p}. Готов проиграть?"),
    ("Eae. Bora correr logo?", "Hey. Shall we race already?", "Привет. Может, уже погоняем?"),
    ("Opa, {p}! Precisando de alguma peca?", "Hey, {p}! Need any parts?", "Привет, {p}! Нужны какие-нибудь детали?"),
    ("Fala, {p}! Bom dia pra negocios.", "Hey, {p}! Good day for business.", "Привет, {p}! Хороший день для торговли."),
    ("eae", "hey", "хай"),
    ("opa", "hey", "о"),
    # bye
    ("Falou, {p}! Ate mais.", "See you, {p}!", "Пока, {p}! До встречи."),
    ("Tchau, {p}! Foi bom andar contigo.", "Bye, {p}! It was fun driving with you.", "Пока, {p}! Было здорово покататься."),
    ("Flw! Ate a proxima.", "Later! Until next time.", "Давай! До следующего раза."),
    ("Vai fugir? Ta bom, ate a proxima.", "Running away? Fine, see you next time.", "Сбегаешь? Ладно, до следующего раза."),
    ("Falou. Proxima vez eu ganho de novo.", "Later. Next time I win again.", "Пока. В следующий раз я снова выиграю."),
    ("Ate mais! Volta pro leilao depois.", "See you! Come back to the auction later.", "До встречи! Заглядывай потом на аукцион."),
    ("Falou, {p}! Bons negocios.", "See you, {p}! Good deals.", "Пока, {p}! Удачных сделок."),
    ("flw", "later", "давай"),
    ("tchau", "bye", "пока"),
    # thanks
    ("Tmj, {p}!", "Anytime, {p}!", "Всегда пожалуйста, {p}!"),
    ("Nada, {p}! Estamos juntos.", "No problem, {p}! We're a team.", "Не за что, {p}! Мы же вместе."),
    ("Que isso, precisando e so chamar.", "No worries, just call if you need me.", "Да ладно, зови, если нужно."),
    ("De nada. Mas a proxima e minha.", "You're welcome. But the next one is mine.", "Пожалуйста. Но следующая — моя."),
    ("Tmj. Agora bora treinar.", "Anytime. Now let's train.", "Всегда пожалуйста. А теперь тренироваться."),
    ("Tmj! Amizade boa vale mais que mito.", "Anytime! A good friend is worth more than Mito.", "Всегда! Хороший друг дороже Mito."),
    ("Nada! Depois me ajuda no leilao.", "No problem! Help me at the auction later.", "Не за что! Потом поможешь мне на аукционе."),
    ("tmj", "np", "не за что"),
    ("nada", "np", "не за что"),
    # go
    ("Bora!", "Let's go!", "Погнали!"),
    ("Partiu!", "Off we go!", "Поехали!"),
    ("To junto, {p}!", "I'm with you, {p}!", "Я с тобой, {p}!"),
    ("Vamo nessa!", "Let's do it!", "Давай!"),
    ("Bora! Quem chegar por ultimo paga o nitro.", "Let's go! Last one there pays for the nitro.", "Погнали! Последний платит за нитро."),
    ("Partiu, e eu chego primeiro.", "Off we go, and I get there first.", "Поехали, и я приеду первым."),
    ("Bora! Mas na volta passa no leilao.", "Let's go! But on the way back we stop at the auction.", "Погнали! Но на обратном пути — на аукцион."),
    ("Vamo! Tempo e dinheiro.", "Let's go! Time is money.", "Поехали! Время — деньги."),
    ("bora", "let's go", "погнали"),
    ("ok", "ok", "ок"),
    ("vamo", "let's go", "поехали"),
    # laugh
    ("kkkkk", "hahaha", "ахахах"),
    ("Hahaha boa!", "Hahaha good one!", "Ахаха, хорошая!"),
    ("kkk ri alto aqui", "lol I laughed out loud", "ахах, громко посмеялся"),
    ("rsrs", "lol", "хех"),
    ("kkk ri agora, depois na corrida a gente ve.", "lol laugh now, we'll see in the race.", "ахах, смейся сейчас, в гонке посмотрим."),
    ("Haha, engracado. Mas eu ainda sou melhor.", "Haha, funny. But I'm still better.", "Хаха, смешно. Но я всё равно лучше."),
    ("kkkk boa!", "haha good one!", "ахах, хорошая!"),
    ("Hahaha essa valeu ouro.", "Hahaha that one's gold.", "Ахаха, это было золото."),
    ("kk", "haha", "хах"),
    ("haha", "haha", "хаха"),
    # question
    ("Boa pergunta... acho que sim!", "Good question... I think so!", "Хороший вопрос... думаю, да!"),
    ("Hmm, nao sei. Bora descobrir?", "Hmm, I don't know. Shall we find out?", "Хм, не знаю. Узнаем?"),
    ("Acho que nao, {p}.", "I don't think so, {p}.", "Думаю, нет, {p}."),
    ("Sei la, mas bora!", "No idea, but let's go!", "Без понятия, но погнали!"),
    ("Pergunta pro melhor: eu. E a resposta e sim.", "Ask the best: me. And the answer is yes.", "Спроси лучшего — меня. Ответ: да."),
    ("Isso importa? Bora correr.", "Does it matter? Let's race.", "Это важно? Давай гонять."),
    ("Depende do preco, kkk.", "Depends on the price, lol.", "Зависит от цены, ахах."),
    ("Pergunta no leilao, la tem resposta pra tudo.", "Ask at the auction, it has an answer for everything.", "Спроси на аукционе, там на всё есть ответ."),
    ("sei la", "dunno", "не знаю"),
    ("talvez", "maybe", "может быть"),
    ("hm", "hm", "хм"),
    # other
    ("Verdade.", "True.", "Правда."),
    ("Pode crer!", "For sure!", "Точно!"),
    ("Faz sentido, {p}.", "Makes sense, {p}.", "Логично, {p}."),
    ("Hmm, entendi.", "Hmm, got it.", "Хм, понял."),
    ("Isso ai!", "That's it!", "Вот это да!"),
    ("Tanto faz, bora correr.", "Whatever, let's race.", "Без разницы, давай гонять."),
    ("Ok, mas eu sou mais rapido.", "Ok, but I'm faster.", "Ок, но я быстрее."),
    ("Interessante... isso vale quanto?", "Interesting... how much is that worth?", "Интересно... и сколько это стоит?"),
    ("Boa! Anotado.", "Nice! Noted.", "Отлично! Записал."),
    # suggest
    ("Que tal uma corrida? Cria a sala na Battle Zone que a gente entra.", "How about a race? Make a room in the Battle Zone and we'll join.",
     "Как насчёт гонки? Создай комнату в Battle Zone, мы зайдём."),
    ("Bora cacar HUV? Liga a sirene que eu vou na frente.", "Let's hunt a HUV? Turn on the siren and I'll go ahead.",
     "Поохотимся на HUV? Включай сирену, я поеду впереди."),
    ("Rush Time! Bora derrubar o boss juntos?", "Rush Time! Shall we take down the boss together?", "Rush Time! Завалим босса вместе?"),
    ("Ta parado ai, {p}? Bora pra Undercity!", "Just standing there, {p}? Let's go to Undercity!", "Стоишь на месте, {p}? Погнали в Undercity!"),
    ("Vamos fazer umas entregas? Da um dinheiro bom.", "Shall we do some deliveries? They pay well.", "Сделаем пару доставок? Хорошо платят."),
    ("Que tal uma patrulha? Eu pego os pontos do outro lado.", "How about a patrol? I'll take the points on the other side.",
     "Как насчёт патруля? Я возьму точки с другой стороны."),
    ("Bora la no leilao ver as promocoes?", "Shall we check the deals at the auction?", "Заглянем на аукцион посмотреть скидки?"),
    ("Parado nao da. Bora uma corrida, {p}? Te dou vantagem.", "Standing still is no good. A race, {p}? I'll give you a head start.",
     "Стоять — не дело. Гонку, {p}? Дам тебе фору."),
    ("Bora Rush Time, quero ver quem da mais dano.", "Let's do Rush Time, I want to see who deals more damage.",
     "Погнали в Rush Time, посмотрим, кто нанесёт больше урона."),
    ("Queria uma peca melhor pro meu carro... se ver no leilao, me avisa!", "I'd like a better part for my car... if you see one at the auction, tell me!",
     "Хочу деталь получше для машины... увидишь на аукционе — скажи!"),
    ("Bora no leilao? Hoje tem coisa barata.", "Auction? There's cheap stuff today.", "На аукцион? Сегодня там дёшево."),
    ("...bora fazer algo?", "...shall we do something?", "...займёмся чем-нибудь?"),
    ("HUV?", "HUV?", "HUV?"),
    # idle
    ("Alguem viu o HUV por ai?", "Has anyone seen the HUV around?", "Кто-нибудь видел HUV?"),
    ("Hoje a cidade ta animada!", "The city is lively today!", "Сегодня в городе оживлённо!"),
    ("Acabei de subir de nivel!", "I just leveled up!", "Я только что поднял уровень!"),
    ("Que corrida boa agora pouco.", "That was a good race just now.", "Хорошая была гонка только что."),
    ("Moon Palace ta lotado hoje.", "Moon Palace is packed today.", "В Moon Palace сегодня полно народу."),
    ("Alguem sabe a missao do Oros?", "Does anyone know the Oros mission?", "Кто-нибудь знает миссию в Oros?"),
    ("Tunei o carro, ficou outra coisa.", "I tuned my car, it's a whole new thing.", "Затюнил машину — совсем другое дело."),
    ("Bora, Drift City!", "Let's go, Drift City!", "Погнали, Drift City!"),
    ("Ninguem me passa hoje.", "Nobody passes me today.", "Сегодня меня никто не обгонит."),
    ("Procurando alguem a altura pra correr.", "Looking for someone worthy to race.", "Ищу достойного соперника для гонки."),
    ("Bati meu recorde na volta de Koinonia!", "I beat my record on the Koinonia lap!", "Побил свой рекорд круга в Koinonia!"),
    ("Leilao ta com preco bom hoje, aproveitem.", "Good prices at the auction today, enjoy.", "Сегодня на аукционе хорошие цены, налетайте."),
    ("Comprei barato e vendi caro, dia bom.", "Bought cheap and sold high, good day.", "Купил дёшево, продал дорого — хороший день."),
    ("Alguem precisando de peca?", "Anyone need parts?", "Кому-нибудь нужны детали?"),
    ("...", "...", "..."),
    ("bom dia", "good morning", "доброе утро"),
    # call / race
    ("Alguem pra HUV? Faz party comigo! (responda bora)", "Anyone for HUV? Party with me! (answer yes)", "Кто на HUV? Вступай в группу! (ответь да)"),
    ("Bora Rush Time? Preciso de gente. (responda bora)", "Rush Time? I need people. (answer yes)", "Rush Time? Нужны люди. (ответь да)"),
    ("Undercity agora, quem vem? (responda bora)", "Undercity now, who's coming? (answer yes)", "Undercity сейчас, кто со мной? (ответь да)"),
    ("Procurando party pra patrulha. Alguem? (responda bora)", "Looking for a party to patrol. Anyone? (answer yes)",
     "Ищу группу для патруля. Кто-нибудь? (ответь да)"),
    ("Quem aguenta acompanhar no HUV? (responda bora)", "Who can keep up on a HUV? (answer yes)", "Кто выдержит темп на HUV? (ответь да)"),
    ("Rush Time, quero gente que bate forte. (responda bora)", "Rush Time, I want people who hit hard. (answer yes)",
     "Rush Time, нужны те, кто бьёт сильно. (ответь да)"),
    ("Party pra entregas, da um dinheiro bom. Quem vem? (responda bora)", "A party for deliveries, it pays well. Who's coming? (answer yes)",
     "Группа для доставок, хорошо платят. Кто со мной? (ответь да)"),
    ("party? (responda bora)", "party? (answer yes)", "группа? (ответь да)"),
    ("Quem encara uma corrida comigo? Vale bonus! (responda bora)", "Who'll race me? There's a bonus! (answer yes)",
     "Кто погоняет со мной? Есть бонус! (ответь да)"),
    ("Bora uma corrida na Battle Zone? (responda bora)", "A race in the Battle Zone? (answer yes)", "Гонка в Battle Zone? (ответь да)"),
    ("Procurando adversario pra correr. Alguem? (responda bora)", "Looking for an opponent to race. Anyone? (answer yes)",
     "Ищу соперника для гонки. Кто-нибудь? (ответь да)"),
    ("Duvido alguem me ganhar na Battle Zone. (responda bora)", "I doubt anyone can beat me in the Battle Zone. (answer yes)",
     "Сомневаюсь, что меня кто-то обгонит в Battle Zone. (ответь да)"),
    ("Quem tem coragem de correr comigo? (responda bora)", "Who's brave enough to race me? (answer yes)", "Кто осмелится погонять со мной? (ответь да)"),
    ("Corrida valendo bonus, quem topa? (responda bora)", "A race with a bonus, who's in? (answer yes)", "Гонка с бонусом, кто в деле? (ответь да)"),
    ("corrida? (responda bora)", "race? (answer yes)", "гонка? (ответь да)"),
    ("Fechou, {p}! Abri a sala '{r}' na Battle Zone, secao {s}. Entra la e aperta Start!",
     "Deal, {p}! I opened the room '{r}' in the Battle Zone, section {s}. Go in and press Start!",
     "Договорились, {p}! Я открыл комнату '{r}' в Battle Zone, раздел {s}. Заходи и жми Start!"),
    ("Fechou, {p}! Entrei na sua party.", "Deal, {p}! I joined your party.", "Договорились, {p}! Я в твоей группе."),
    ("Boa, {p}! To na sua party, bora.", "Nice, {p}! I'm in your party, let's go.", "Отлично, {p}! Я в твоей группе, погнали."),
    ("blz, entrei", "ok, I'm in", "ок, я в группе"),
    ("Ja fechou a party, {p}. Fica pra proxima!", "The party is already closed, {p}. Next time!", "Группа уже собрана, {p}. В следующий раз!"),
    ("Ih, ja fui, {p}. Outra hora!", "Oops, I already left, {p}. Another time!", "Ой, я уже уехал, {p}. В другой раз!"),
    ("A crew {c} esta recrutando! Requisito: nivel {n} ou mais. (responda sim para entrar)",
     "The crew {c} is recruiting! Requirement: level {n} or higher. (answer yes to join)",
     "Crew {c} набирает людей! Требование: уровень {n} или выше. (ответь да, чтобы вступить)"),
    ("Vagas na {c} (nivel {n} ou mais). Quem quer entrar? (responda sim)", "Spots open in {c} (level {n} or higher). Who wants in? (answer yes)",
     "Есть места в {c} (уровень {n} или выше). Кто хочет вступить? (ответь да)"),
    ("A crew {c} esta recrutando! Requisito: {r:req}. (responda sim para entrar)", "The crew {c} is recruiting! Requirement: {r:req}. (answer yes to join)",
     "Crew {c} набирает людей! Требование: {r:req}. (ответь да, чтобы вступить)"),
    ("Vagas na {c} ({r:req}). Quem quer entrar? (responda sim)", "Spots open in {c} ({r:req}). Who wants in? (answer yes)",
     "Есть места в {c} ({r:req}). Кто хочет вступить? (ответь да)"),
    ("Foi mal, {p}, a {c} pede nivel {n} ou mais.", "Sorry, {p}, {c} asks for level {n} or higher.", "Извини, {p}, в {c} нужен уровень {n} или выше."),
    ("{p}, voce ja tem crew. Sai dela antes se quiser vir.", "{p}, you already have a crew. Leave it first if you want to come.",
     "{p}, у тебя уже есть crew. Сначала выйди из неё, если хочешь к нам."),
    # team
    ("Isso ai, {p}!", "That's it, {p}!", "Так держать, {p}!"),
    ("Crew unida e outra coisa.", "A united crew is something else.", "Сплочённая crew — это сила."),
    ("Bora subir o nivel da crew!", "Let's level up the crew!", "Прокачаем уровень crew!"),
    ("Nossa crew e a melhor, simples.", "Our crew is the best, simple.", "Наша crew лучшая, всё просто."),
    ("Bora treinar, crew.", "Let's train, crew.", "Тренируемся, crew."),
    ("Doem mito pra crew, pessoal!", "Donate Mito to the crew, everyone!", "Жертвуйте Mito в crew, народ!"),
    ("Crew boa, negocio bom.", "Good crew, good business.", "Хорошая crew — хорошие дела."),
    # botchat.ARGUMENTS ({M} Marsteh, {B} Brunizin.X)
    ("{B}, vai chupar um prego! Tu nem sabe trocar de marcha.", "{B}, get lost! You can't even shift gears.", "{B}, отвали! Ты даже передачи переключать не умеешь."),
    ("Engracado, eu troco de marcha pensando. Ja tu...", "Funny, I shift gears while thinking. You, on the other hand...", "Забавно, я переключаю передачи, думая. А ты..."),
    ("Eu nem preciso pensar, eu sou o melhor naturalmente.", "I don't even need to think, I'm naturally the best.", "Мне даже думать не надо, я от природы лучший."),
    ("O melhor em perder o Rush pro boss, ne?", "The best at losing the Rush to the boss, right?", "Лучший в том, чтобы проиграть Rush боссу, да?"),
    ("Aquilo foi lag. Lag conta.", "That was lag. Lag counts.", "Это был лаг. Лаг считается."),
    ("Claro, claro. Lag que so acontece contigo.", "Sure, sure. Lag that only happens to you.", "Конечно, конечно. Лаг, который бывает только у тебя."),
    ("Quer apostar uma corrida agora?", "Want to bet on a race right now?", "Хочешь поспорить на гонку прямо сейчас?"),
    ("So se for valendo o teu carro.", "Only if your car is on the line.", "Только если на кону твоя машина."),
    ("Esperto voce, hein. Nao vou cair nessa.", "Smart, huh. I won't fall for that.", "Хитрый ты, а. Я на это не куплюсь."),
    ("Viu? Esperto e outra coisa.", "See? Smart is something else.", "Видишь? Ум — это другое."),
    ("{M}, vai cagar! Ta ocupando duas vagas com esse carro.", "{M}, come on! You're taking two parking spots with that car.",
     "{M}, ну ты даёшь! Занял два места своей машиной."),
    ("O melhor carro merece duas vagas.", "The best car deserves two spots.", "Лучшая машина заслуживает двух мест."),
    ("O melhor carro, com o pior piloto.", "The best car, with the worst driver.", "Лучшая машина с худшим водителем."),
    ("Repete isso numa corrida, esperto.", "Say that again in a race, smart guy.", "Повтори это в гонке, умник."),
    ("Repito. Ja calculei a curva da ponte, tu perde ali.", "I will. I've worked out the bridge corner, you lose there.",
     "Повторю. Я уже рассчитал поворот у моста, там ты и проиграешь."),
    ("Calculou? Eu nem preciso de calculo, eu sou natural.", "Worked it out? I don't need math, I'm a natural.", "Рассчитал? Мне расчёты не нужны, у меня талант."),
    ("Natural mesmo e tu errar a curva.", "What's natural is you missing the corner.", "Талант у тебя — промахиваться мимо поворота."),
    ("Quem errou foi outro, nao eu.", "That was someone else, not me.", "Промахнулся кто-то другой, не я."),
    ("Mudou de assunto. Esperto que sou, percebi.", "Changing the subject. Smart as I am, I noticed.", "Сменил тему. Я умный, я заметил."),
    ("Tsc. Bora logo que eu quero provar quem e o melhor.", "Tsk. Let's go, I want to prove who's the best.", "Тц. Давай уже, хочу доказать, кто лучший."),
    # bots.join_party, botrace.open_challenge
    ("Ih, deu ruim aqui. Fica pra proxima!", "Oops, something went wrong. Next time!", "Ой, что-то пошло не так. В следующий раз!"),
    ("Voce ja esta numa party com outros jogadores. Sai dela e me chama!", "You're already in a party with other players. Leave it and call me!",
     "Ты уже в группе с другими игроками. Выйди из неё и позови меня!"),
    ("Ja to na sua party!", "I'm already in your party!", "Я уже в твоей группе!"),
    ("Sua party ta cheia. Fica pra proxima!", "Your party is full. Next time!", "Твоя группа заполнена. В следующий раз!"),
    ("Voce ja tem um desafio aberto na Battle Zone. Vai la!", "You already have a challenge open in the Battle Zone. Go there!",
     "У тебя уже открыт вызов в Battle Zone. Езжай туда!"),
    ("Voce ta numa sala agora. Sai dela e me chama de novo!", "You're in a room now. Leave it and call me again!", "Ты сейчас в комнате. Выйди и позови меня снова!"),
    ("Hoje nao da: a Battle Zone ta sem corredores IA.", "Not today: the Battle Zone has no AI racers.", "Сегодня никак: в Battle Zone нет ИИ-гонщиков."),
    ("Ih, nao achei pista boa agora. Fica pra proxima!", "Oops, I couldn't find a good track now. Next time!", "Ой, не нашёл хорошую трассу. В следующий раз!"),
    ("Cansei de esperar, {p}. Fechei a sala.", "I got tired of waiting, {p}. I closed the room.", "Надоело ждать, {p}. Я закрыл комнату."),
    ("GG, {p}! Voce e rapido mesmo.", "GG, {p}! You really are fast.", "GG, {p}! Ты и правда быстрый."),
    ("Perdi pra voce, {p}. Revanche depois!", "I lost to you, {p}. Rematch later!", "Я тебе проиграл, {p}. Реванш потом!"),
    ("Boa corrida, {p}! Mereceu.", "Good race, {p}! You earned it.", "Хорошая гонка, {p}! Заслужил."),
    ("Ganhei! Treina mais e me chama, {p}.", "I won! Train more and call me, {p}.", "Я выиграл! Потренируйся и зови, {p}."),
    ("Essa foi minha, {p}. GG!", "That one was mine, {p}. GG!", "Эта была моя, {p}. GG!"),
    ("Quase, {p}! Mas hoje nao.", "Almost, {p}! But not today.", "Почти, {p}! Но не сегодня."),
    ("Ue, {p}, desistiu? Fica pra proxima.", "Huh, {p}, you gave up? Next time.", "Э, {p}, сдался? В следующий раз."),
    ("Abandonou a corrida, {p}? kkk", "You quit the race, {p}? lol", "Бросил гонку, {p}? ахах"),
    # botauction
    ("Comprei seu {i} no leilao por {m} mito. Valeu, {p}!", "I bought your {i} at the auction for {m} Mito. Thanks, {p}!",
     "Купил твой {i} на аукционе за {m} Mito. Спасибо, {p}!"),
    ("Peguei aquele {i} que voce anunciou. Negocio fechado, {p}!", "I took that {i} you listed. Deal, {p}!", "Забрал тот {i}, что ты выставил. Сделка, {p}!"),
    ("{i} por {m}? Comprei! Passa no leilao pra pegar seu mito, {p}.", "{i} for {m}? Bought it! Stop by the auction for your Mito, {p}.",
     "{i} за {m}? Купил! Загляни на аукцион за своими Mito, {p}."),
    ("Valeu pela compra, {p}! Bom proveito.", "Thanks for buying, {p}! Enjoy.", "Спасибо за покупку, {p}! Пользуйся на здоровье."),
    ("Vendido! Obrigado, {p}.", "Sold! Thank you, {p}.", "Продано! Спасибо, {p}."),
    ("Negocio fechado, {p}! Volta sempre.", "Deal, {p}! Come back anytime.", "Сделка, {p}! Заходи ещё."),
    ("Vendendo {n} por {m} mito no leilao!", "Selling {n} for {m} Mito at the auction!", "Продаю {n} за {m} Mito на аукционе!"),
    ("Ta no leilao: {n}, {m} mito. Corre!", "At the auction: {n}, {m} Mito. Hurry!", "На аукционе: {n}, {m} Mito. Успевай!"),
    ("Anunciei {n} no leilao por {m}. Quem quer?", "I listed {n} at the auction for {m}. Who wants it?", "Выставил {n} на аукцион за {m}. Кому?"),
    # botcity (car errands)
    ("Vou trocar de carro, ja volto!", "I'm going to change car, be right back!", "Поеду сменю машину, скоро вернусь!"),
    ("Peraí, vou pegar o carro novo!", "Hold on, I'm getting the new car!", "Погоди, заберу новую машину!"),
    ("Ja volto, vou trocar de carro.", "Be right back, changing car.", "Скоро вернусь, меняю машину."),
    ("Voltei com o carro novo!", "I'm back with the new car!", "Я вернулся на новой машине!"),
    ("Pronto, carro novo!", "Done, new car!", "Готово, новая машина!"),
    # botctl (orders from the launcher / the overlay)
    ("Saindo do lobby, to indo ai!", "Leaving the lobby, on my way!", "Выезжаю из лобби, еду к тебе!"),
    ("Ok, termino isso e volto!", "Ok, I'll finish this and come back!", "Ок, закончу и вернусь!"),
    ("Parei de farmar, to voltando!", "Stopped farming, coming back!", "Закончил фарм, возвращаюсь!"),
    ("Bora caçar HUV, OMD! {names} vem comigo!", "Let's hunt a HUV, OMD! {names} come with me!", "Охотимся на HUV, OMD! {names}, за мной!"),
    ("Bora caçar HUV, OMD!", "Let's hunt a HUV, OMD!", "Охотимся на HUV, OMD!"),
    ("Vou correr na Battle Zone ({s}), te mando o premio!", "I'm going to race in the Battle Zone ({s}), I'll send you the prize!",
     "Поеду гонять в Battle Zone ({s}), пришлю тебе приз!"),
    ("Vou correr na Battle Zone, te mando o premio!", "I'm going to race in the Battle Zone, I'll send you the prize!",
     "Поеду гонять в Battle Zone, пришлю тебе приз!"),
    ("Vou esperar o rush e caçar o HUV!", "I'll wait for the rush and hunt the HUV!", "Подожду Rush и поохочусь на HUV!"),
    ("Vou abrir uma corrida de equipe na Battle Zone ({s})!", "I'll open a team race in the Battle Zone ({s})!", "Открою командную гонку в Battle Zone ({s})!"),
    ("Vou abrir uma corrida de equipe na Battle Zone!", "I'll open a team race in the Battle Zone!", "Открою командную гонку в Battle Zone!"),
    ("Fui fazer {j}! Te mando o que eu ganhar.", "Off to do {j}! I'll send you what I win.", "Поехал на {j}! Пришлю тебе, что заработаю."),
    ("Beleza, fico esperando aqui.", "Alright, I'll wait here.", "Ладно, подожду здесь."),
    ("To indo ai!", "On my way!", "Еду к тебе!"),
    ("Falou, ate a proxima!", "See you, until next time!", "Пока, до следующего раза!"),
    # botfarm
    ("Terminei, to voltando!", "Done, coming back!", "Закончил, возвращаюсь!"),
    ("Terminei a entrega, to voltando!", "Delivery done, coming back!", "Доставка готова, возвращаюсь!"),
    ("Bora junto nessa entrega!", "Let's do this delivery together!", "Сделаем эту доставку вместе!"),
    ("Vou fazer essa entrega com voce!", "I'll do this delivery with you!", "Сделаю эту доставку с тобой!"),
    ("Partiu entrega!", "Off to deliver!", "Поехали на доставку!"),
    ("Delivery liberado para os bots", "Delivery unlocked for the bots", "Доставка открыта для ботов"),
    ("Delivery dos bots liberado em: {x}", "Bots' delivery unlocked at: {x}", "Доставка ботов открыта в: {x}"),
    ("Valeu pela {w:kind}! +{m} Mito, +{e} exp", "Thanks for the {w:kind}! +{m} Mito, +{e} exp", "Спасибо за {w:kind}! +{m} Mito, +{e} опыта"),
    ("Treinei! {x:stats}", "I trained! {x:stats}", "Потренировался! {x:stats}"),
    ("{j} volta {l}: {m:medal} em {t} s!", "{j} lap {l}: {m:medal} in {t} s!", "{j}, круг {l}: {m:medal} за {t} с!"),
    ("Corrida de equipe {k}: {r}º de {n}!", "Team race {k}: {r} of {n}!", "Командная гонка {k}: {r}-й из {n}!"),
    ("Corrida {k}: {r}º de {n}!", "Race {k}: {r} of {n}!", "Гонка {k}: {r}-й из {n}!"),
    ("Corrida de equipe feita, to voltando!", "Team race done, coming back!", "Командная гонка окончена, возвращаюсь!"),
    ("Chase {l}: pegamos {c} de {n} HUVs!", "Chase {l}: we caught {c} of {n} HUVs!", "Погоня {l}: поймали {c} из {n} HUV!"),
    ("Chase {l}: peguei {c} de {n} HUVs!", "Chase {l}: I caught {c} of {n} HUVs!", "Погоня {l}: поймал {c} из {n} HUV!"),
    ("Chase acabou, to voltando!", "Chase over, coming back!", "Погоня окончена, возвращаюсь!"),
    ("Ganhei o rush! O HUV foi meu!", "I won the rush! The HUV was mine!", "Я выиграл Rush! HUV мой!"),
    ("Rush acabou, nao fui eu que derrubei o HUV.", "Rush over, I wasn't the one who took down the HUV.", "Rush окончен, HUV завалил не я."),
    ("Nao deu pra entrar na corrida de equipe, to voltando!", "Couldn't get into the team race, coming back!", "Не получилось попасть в командную гонку, возвращаюсь!"),
    ("Abri uma corrida de equipe (sala {r}). {names}, vem pra Battle Zone! Comeca quando todo mundo chegar.",
     "I opened a team race (room {r}). {names}, come to the Battle Zone! It starts when everyone is there.",
     "Я открыл командную гонку (комната {r}). {names}, езжайте в Battle Zone! Начнём, когда все соберутся."),
    ("Party, bora! {names} vem comigo!", "Party, let's go! {names} come with me!", "Группа, погнали! {names}, за мной!"),
    # bothuv, botassist, botcards, botlic
    ("Chegou um chamado de HUV perto de {x}! Bora junto!", "A HUV call came in near {x}! Let's go together!", "Пришёл вызов HUV рядом с {x}! Поехали вместе!"),
    ("To indo junto no chase!", "I'm joining the chase!", "Еду с тобой в погоню!"),
    ("Peguei {x} batendo no HUV!", "I got {x} hitting the HUV!", "Получил {x}, тараня HUV!"),
    ("Pegamos o HUV! +{m} Mito, +{e} exp", "We got the HUV! +{m} Mito, +{e} exp", "Мы взяли HUV! +{m} Mito, +{e} опыта"),
    ("Carta da corrida: {x}!", "Race card: {x}!", "Карта гонки: {x}!"),
    ("Ganhei a licença {x}!", "I got the license {x}!", "Я получил лицензию {x}!"),
    # botlobby
    ("Vou sair da garagem com esse carro!", "I'm leaving the garage with this car!", "Выезжаю из гаража на этой машине!"),
    ("To indo para o lobby!", "I'm going to the lobby!", "Еду в лобби!"),
    ("Ja to no lobby!", "I'm already in the lobby!", "Я уже в лобби!"),
    ("Vou na garagem trocar de carro!", "I'm going to the garage to change car!", "Еду в гараж сменить машину!"),
    ("Beleza, to indo ai!", "Alright, on my way!", "Ладно, еду к тебе!"),
    ("Vou dar uma passada n{x:shop}!", "I'm stopping by {x:shop}!", "Заскочу {x:shop}!"),
    # botzone
    ("Valeu pela corrida, fui!", "Thanks for the race, I'm off!", "Спасибо за гонку, я поехал!"),
    ("Vou nessa, gg!", "I'm off, gg!", "Я поехал, gg!"),
    ("Boa corrida, ate a proxima!", "Good race, until next time!", "Хорошая гонка, до следующего раза!"),
    ("Bora! Comecando!", "Let's go! Starting!", "Погнали! Начинаем!"),
    ("Deu o tempo, vamos correr!", "Time's up, let's race!", "Время вышло, гоняем!"),
    ("Valendo!", "Go!", "Поехали!"),
    ("Todo mundo pronto! Comeca em {n} s.", "Everyone's ready! Starting in {n} s.", "Все готовы! Старт через {n} с."),
    ("Aperta pronto quando quiser correr!", "Press ready when you want to race!", "Жми «Готов», когда захочешь гонять!"),
    ("Todo mundo aqui! Comeca em 1 minuto.", "Everyone's here! Starting in 1 minute.", "Все здесь! Старт через 1 минуту."),
    ("Opa, posso correr tambem?", "Hey, can I race too?", "Привет, можно мне тоже?"),
    ("Entrei! Bora?", "I'm in! Shall we?", "Я зашёл! Погнали?"),
    ("Cheguei pra correr!", "I'm here to race!", "Я приехал гонять!"),
    ("Essa sala ta boa, to dentro.", "This room looks good, I'm in.", "Хорошая комната, я в деле."),
    ("E ai, bora uma?", "Hey, one race?", "Ну что, одну гонку?"),
    ("Abri uma sala na Battle Zone ({s}): \"{t}\". Bora correr!", "I opened a room in the Battle Zone ({s}): \"{t}\". Let's race!",
     "Открыл комнату в Battle Zone ({s}): «{t}». Погоняем!"),
    ("Sala aberta na Battle Zone, {s}: \"{t}\". Quem vem?", "Room open in the Battle Zone, {s}: \"{t}\". Who's coming?",
     "Комната открыта в Battle Zone, {s}: «{t}». Кто со мной?"),
    ("Tem sala minha na Battle Zone ({s}). Chega ai!", "I have a room in the Battle Zone ({s}). Come over!", "У меня комната в Battle Zone ({s}). Заезжай!"),
    ("Corrida de equipe na Battle Zone ({s}): \"{t}\". Escolhe teu lado!", "Team race in the Battle Zone ({s}): \"{t}\". Pick your side!",
     "Командная гонка в Battle Zone ({s}): «{t}». Выбирай сторону!"),
    ("Abri sala de equipe na Battle Zone ({s}). Bora montar os times!", "I opened a team room in the Battle Zone ({s}). Let's make the teams!",
     "Открыл командную комнату в Battle Zone ({s}). Собираем команды!"),
    ("{a} desafia {b} na Battle Zone ({s})! Sala \"{t}\".", "{a} challenges {b} in the Battle Zone ({s})! Room \"{t}\".",
     "{a} бросает вызов {b} в Battle Zone ({s})! Комната «{t}»."),
    ("Corrida de crew: {a} x {b} na Battle Zone ({s}). Tem crew? Chega!", "Crew race: {a} vs {b} in the Battle Zone ({s}). Got a crew? Come!",
     "Гонка crew: {a} против {b} в Battle Zone ({s}). Есть crew? Заезжай!"),
    ("Sala {r} aberta na Battle Zone ({s}, corrida de crew): \"{t}\". Comeca em {n} s, bora!",
     "Room {r} open in the Battle Zone ({s}, crew race): \"{t}\". Starts in {n} s, let's go!",
     "Комната {r} открыта в Battle Zone ({s}, гонка crew): «{t}». Старт через {n} с, погнали!"),
    ("Sala {r} aberta na Battle Zone ({s}, corrida de equipe, party x party): \"{t}\". Comeca em {n} s, bora!",
     "Room {r} open in the Battle Zone ({s}, team race, party vs party): \"{t}\". Starts in {n} s, let's go!",
     "Комната {r} открыта в Battle Zone ({s}, командная гонка, группа против группы): «{t}». Старт через {n} с, погнали!"),
    ("Sala {r} aberta na Battle Zone ({s}): \"{t}\". Comeca em {n} s, bora!", "Room {r} open in the Battle Zone ({s}): \"{t}\". Starts in {n} s, let's go!",
     "Комната {r} открыта в Battle Zone ({s}): «{t}». Старт через {n} с, погнали!"),
    ("Ganhei a corrida na Battle Zone! {x} vieram atras.", "I won the race in the Battle Zone! {x} came in behind.", "Выиграл гонку в Battle Zone! {x} приехали следом."),
    ("Vitoria na Battle Zone! GG {x}.", "Victory in the Battle Zone! GG {x}.", "Победа в Battle Zone! GG {x}."),
    ("Voltei da Battle Zone com o primeiro lugar!", "Back from the Battle Zone in first place!", "Вернулся из Battle Zone с первым местом!"),
    ("Essa e corrida de crew: so a crew de voces corre. Fico de fora!", "This is a crew race: only your crew races. I'll sit this one out!",
     "Это гонка crew: едет только ваша crew. Я пропущу!"),
    ("Nao posso entrar: essa sala e {s} (nivel {lv}, V{a}-V{b}) e eu sou nivel {n} com carro V{g}.",
     "I can't join: this room is {s} (level {lv}, V{a}-V{b}) and I'm level {n} with a V{g} car.",
     "Не могу зайти: эта комната {s} (уровень {lv}, V{a}-V{b}), а у меня уровень {n} и машина V{g}."),
    ("Nao posso entrar: essa sala e {s} (, V{a}-V{b}) e eu sou nivel {n} com carro V{g}.",
     "I can't join: this room is {s} (V{a}-V{b}) and I'm level {n} with a V{g} car.",
     "Не могу зайти: эта комната {s} (V{a}-V{b}), а у меня уровень {n} и машина V{g}."),
    ("Nao posso entrar nessa sala.", "I can't join this room.", "Не могу зайти в эту комнату."),
    ("Sala cheia, fico de fora dessa.", "Room full, I'll sit this one out.", "Комната полная, я пропущу."),
]

# a reward or an extra written after a line (botfarm.give, lap_done): taken apart, each part on its own
SUFFIXES = [
    (" +{m} Mito, +{e} exp (voce +{hm} Mito, +{he} exp)", " +{m} Mito, +{e} exp (you +{hm} Mito, +{he} exp)",
     " +{m} Mito, +{e} опыта (тебе +{hm} Mito, +{he} опыта)"),
    (" +{m} Mito, +{e} exp (voce +{hm} Mito, +{he} exp) Volta dupla!", " +{m} Mito, +{e} exp (you +{hm} Mito, +{he} exp) Double lap!",
     " +{m} Mito, +{e} опыта (тебе +{hm} Mito, +{he} опыта) Двойной круг!"),
]

_PH = re.compile(r'\{(\w+)(?::(\w+))?\}')


def _compile(pt, anchor_start=True):
    out, pos, names = [], 0, []
    for m in _PH.finditer(pt):
        out.append(re.escape(pt[pos:m.start()]))
        out.append(f'(?P<{m.group(1)}>.+?)')
        names.append((m.group(1), m.group(2)))
        pos = m.end()
    out.append(re.escape(pt[pos:]))
    return re.compile(('^' if anchor_start else '') + ''.join(out) + '$', re.S), dict(names)


_compiled = None
_suffixes = None
_missed = set()


def _tables():
    global _compiled, _suffixes
    if _compiled is None:
        _compiled = [(_compile(pt), en, ru) for pt, en, ru in TABLE]
        _suffixes = [(_compile(pt, False), en, ru) for pt, en, ru in sorted(SUFFIXES, key=lambda x: -len(x[0]))]
    return _compiled, _suffixes


def _value(v, mp, lang):
    if not mp or mp not in MAPS:
        return v
    k = 0 if lang == 'en' else 1
    table = MAPS[mp]
    if v in table:
        return table[v][k]
    for pt in sorted(table, key=len, reverse=True):    # a list ("Velocidade 120, Curva 80"): word by word
        v = re.sub(r'(?<!\w)' + re.escape(pt) + r'(?!\w)', table[pt][k], v)
    return v


def _fill(template, m, maps, lang):
    def rep(x):
        name = x.group(1)
        return _value(m.group(name), maps.get(name) or x.group(2), lang)
    return _PH.sub(rep, template)


def _one(text, lang):
    """text (a whole line) in lang, or None."""
    lines, suffixes = _tables()
    for (rx, maps), en, ru in lines:
        m = rx.match(text)
        if m:
            return _fill(en if lang == 'en' else ru, m, maps, lang)
    for (rx, maps), en, ru in suffixes:            # "<line> +100 Mito, +50 exp (voce ...)"
        m = rx.search(text)
        if m and m.start() > 0:
            head = _one(text[:m.start()], lang)
            if head is not None:
                return head + _fill(en if lang == 'en' else ru, m, maps, lang)
    return None


# Russian players get the English lines: the game client's chat may not draw Cyrillic (user 2026-12-29 11:39: "o texto
# do bot em russo, pode ser a versao ingles para nao dar problema de string no jogo"); the ru texts stay for later
CHAT_AS = {'ru': 'en'}


def tr(text, lang):
    """A bot's line in lang (pt / unknown: as it is; ru: English, CHAT_AS)."""
    lang = CHAT_AS.get(lang, lang)
    if not text or lang not in ('en', 'ru'):
        return text
    lead = text[:len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    if lead or trail:                              # "Bora caçar HUV, OMD! " (nobody else went)
        return lead + tr(text.strip(), lang) + trail
    got = _one(text, lang)
    if got is not None:
        return got
    if ' · ' in text:                              # the deliveries unlocked ("A · B!"): each part, the end kept
        end = text[-1] if text[-1] in '!.' else ''
        parts = (text[:-1] if end else text).split(' · ')
        done = [_one(p, lang) for p in parts]
        if all(d is not None for d in done):
            return ' · '.join(done) + end
    if text[-1:] in '!.':                          # "Delivery liberado para os bots" + "!" / "."
        got = _one(text[:-1], lang)
        if got is not None:
            return got + text[-1]
    if text not in _missed and len(_missed) < 200:
        _missed.add(text)
        print(f'bot chat: no {lang} text for {text!r}', flush=True)
    return text


def set_lang(name, lang):
    if lang not in LANGS:
        return False
    by_name[str(name).lower()] = lang
    return True


def default_lang():
    from .. import context
    v = str(getattr(context, 'bots_chat', {}).get('lang', 'pt') or 'pt').lower()
    return v if v in LANGS else 'pt'


def lang_of(session):
    try:
        p = session.state.get('player')
        if p is not None:
            got = by_name.get(p.char.name.lower())
            if got:
                return got
    except Exception:
        pass
    return default_lang()
