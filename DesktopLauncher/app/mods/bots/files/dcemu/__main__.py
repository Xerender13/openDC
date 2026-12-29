"""Drift City 2011 US emulator (stage 1: a logging, rewriting proxy in front of the 2008 server).

usage: python3 -m dcemu [-c emulator.ini] [-q] [--get SECTION.KEY ...]

One emulator.ini serves both client builds: [client] version picks 2011 or 2016, and with 2016 every
`section.key = value` of its [2016] section replaces that setting (ports, database, data, flags, ...).
--get prints settings as the emulator resolves them (launch.sh reads the ports and the database this way).
"""
import argparse
import asyncio
import configparser
import os

from . import handlers
from .msglog import MsgLog
from .protocol import SERVICES
from .proxy import Service

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config(path):
    cp = configparser.ConfigParser(inline_comment_prefixes=(';', '#'))
    cp.read_dict({'emulator': {'listen': '0.0.0.0', 'upstream': '127.0.0.1', 'log_dir': 'logs', 'control_port': '11099'},
                  'client': {'version': '2011', 'data_2016': 'server_data_2016'},
                  'database': {'host': '127.0.0.1', 'port': '15432', 'user': 'dcemu', 'password': 'z0ne!server',
                               'name': 'skdbtw', 'server_id': '100'},
                  'native': {'server_list': 'server_data/serverlist.txt', 'data': 'server_data',
                             'server_data': 'server_data/tables', 'admin_list': 'server_data/adminlist.txt',
                             'race_traffic_engine': 'dcemu/native/tw_traffic.py',
                             'race_traffic_data': 'server_data/race'},
                  'services': {k: ' '.join(map(str, v)) for k, v in SERVICES.items()}})
    if os.path.exists(path):
        cp.read(path, encoding='utf-8-sig')     # -sig: Windows Notepad may save a BOM
    apply_2016(cp)
    # the database address from the environment wins (docker-compose.yml: the emulator container reaches the
    # database as db:5432, not 127.0.0.1:15432)
    for key in ('host', 'port', 'user', 'password', 'name'):
        value = os.environ.get('DCEMU_DB_' + key.upper())
        if value:
            cp['database'][key] = value
    return cp


def apply_2016(cp):
    """[client] version = 2016: the [2016] section's `section.key = value` lines replace those settings
    (the first dot splits, so `flags.Main.PasserBy = 1` is [flags] Main.PasserBy)."""
    if cp['client'].get('version', '2011').strip() != '2016' or not cp.has_section('2016'):
        return
    for name, value in cp['2016'].items():
        section, dot, key = name.partition('.')
        if not dot or not key:
            raise ValueError(f'emulator.ini [2016] {name}: expected section.key = value')
        if not cp.has_section(section):
            cp.add_section(section)
        cp[section][key] = value


def native_setup(cp):
    """Shared state of the native services (database, tables, server list), if any is native."""
    if not any(spec.split()[1] == '0' for _, spec in cp['services'].items()):
        return
    from .native import context
    from .native.auth import load_server_list
    from .native.data import Tables
    from .native.db import Database
    d, n = cp['database'], cp['native']
    from .native import version
    version.configure(cp['client'])
    if version.is_2016() and not getattr(context, 'gotcha_season_set', False):
        context.gotcha_season = 60          # the 2016 client's GotchaViewSeason (gotcha.py), unless [gotcha] season says
    data_root = cp['client']['data_2016'] if version.is_2016() else n['data']
    table_root = os.path.join(data_root, 'tables') if version.is_2016() else n['server_data']
    if version.is_2016() and not os.path.isfile(os.path.join(HERE, data_root, 'Init', 'VehicleList.xlt')):
        raise ValueError('2016 data missing: run python -m tools.prepare2016 before selecting version = 2016')
    if not os.path.isfile(os.path.join(HERE, table_root, 'ItemClient.tdf')):    # not in git: copied from the client
        raise ValueError(f'the client tables are missing in {table_root}: run python -m tools.client_setup '
                         f'(-c <config> for another config than emulator.ini)')
    context.db = Database(d['host'], int(d['port']), d['user'], d['password'], d['name'], int(d['server_id']))
    context.data = Tables(os.path.join(HERE, data_root), os.path.join(HERE, table_root),
                          os.path.join(HERE, n['admin_list']))
    context.server_list = load_server_list(os.path.join(HERE, n['server_list']))
    context.public_host = (os.environ.get('DCEMU_PUBLIC_HOST') or n.get('public_host', '')).split(';')[0].strip()
    from .native.version import flag_table
    flags_table = flag_table()
    context.extra_flags = {}
    if cp.has_section('flags'):
        for key, value in cp['flags'].items():
            name = next((n for n in flags_table if n.lower() == key.lower()), None)
            if name:
                context.extra_flags[name] = int(value)
            else:
                print(f'emulator.ini [flags]: unknown content flag {key}', flush=True)
    from .native import events
    events.load(cp['events'] if cp.has_section('events') else None)
    if cp.has_section('items'):
        context.drink_exp = int(cp['items'].get('drink_exp', context.drink_exp))
        context.drink_mito = int(cp['items'].get('drink_mito', context.drink_mito))
        context.option_parts = cp['items'].get('option_parts', '0').strip() == '1'
        context.docking_parts = cp['items'].get('docking_parts', '1').strip() == '1'
        context.random_base = cp['items'].get('random_base', '1').strip() == '1'
        context.rename_days = int(cp['items'].get('rename_days', context.rename_days) or 0)
        context.enhancer_plus = float(cp['items'].get('enhancer_plus', context.enhancer_plus) or 1)
        context.enhancer_deluxe = float(cp['items'].get('enhancer_deluxe', context.enhancer_deluxe) or 1)
        context.ultra_odds = float(cp['items'].get('ultra_odds', context.ultra_odds) or 1)
    if cp.has_section('vshop'):
        from .native.game.vshop import row_changes
        context.vshop_hidden, changes = row_changes(cp['vshop'])
        for uid, cols in changes.items():
            if uid in context.data.vshop:
                context.data.vshop[uid].update(cols)
    if cp.has_section('bots'):              # game/bots.py: simulated drivers (made by tools.bots)
        context.bots_enabled = cp['bots'].get('enabled', '0').strip() == '1'
        context.bots_chat = {k: int(cp['bots'].get(k, d) or d) for k, d in
                             (('chat', 1), ('answer', 180), ('chatter_min', 120), ('chatter_max', 300),
                              ('suggest', 300), ('race', 1), ('race_exp', 100), ('race_mito', 1000),
                              ('race_minutes', 5), ('auction', 1), ('auction_stock', 100),
                              ('auction_min', 30), ('auction_max', 60),
                              ('auction_cars', 20), ('auction_drift', 12), ('drift_coin', 1500),
                              ('city', 1), ('dome_bots', 12), ('dome_driving', 70), ('city_bots', 30), ('city_driving', 75),
                              ('zone', 1), ('zone_rooms', 6), ('zone_rooms_min', 3), ('zone_every_min', 45), ('zone_every_max', 120),
                              ('zone_open', 180), ('zone_join_min', 10), ('zone_join_max', 30), ('zone_team', 25),
                              ('zone_crew', 20), ('zone_race_min', 120), ('zone_race_max', 300), ('shop_cars', 0),
                              ('shops', 1), ('shop_plan', 25), ('shop_rest_min', 240), ('shop_rest_max', 600),
                              ('drift', 1), ('drift_days', 7), ('drift_stop', 10),
                              ('zone_fill', 1), ('zone_fill_min', 3), ('zone_fill_max', 10), ('zone_players', 1),
                              ('dome_leave', 5), ('dome_come', 60), ('neo_chance', 35), ('neo_bots', 20), ('neo_area', 1), ('city_racers', 50), ('city_delivery', 6),
                              ('mission_min', 120), ('mission_max', 480))}
        context.bots_chat['lang'] = cp['bots'].get('lang', 'pt').strip().lower() or 'pt'    # botlang: the chat lines
    if cp.has_section('auth'):
        context.auto_register = cp['auth'].get('auto_register', '1').strip() not in ('0', 'no', 'off')
    from .native import nation
    nation.configure(cp['nation'] if cp.has_section('nation') else {})
    if cp.has_section('mail'):
        context.mail_min_level = int(cp['mail'].get('min_level', context.mail_min_level))
        context.mail_fee = int(cp['mail'].get('fee', context.mail_fee))
    if cp.has_section('auction'):
        a = cp['auction']
        context.auction_days = int(a.get('days', context.auction_days))
        context.auction_min_level = int(a.get('min_level', context.auction_min_level))
        context.auction_item_fee = int(a.get('item_fee', context.auction_item_fee))
        context.auction_cars = a.get('cars', '1').strip() == '1'
        context.auction_car_fee = int(a.get('car_fee', context.auction_car_fee))
        context.auction_drift = a.get('drift_items', '0').strip() == '1'
        context.auction_drift_fee = int(a.get('drift_fee', context.auction_drift_fee))
    if cp.has_section('daymission'):
        context.daymission_reset_hour = int(cp['daymission'].get('reset_hour', '0') or 0) % 24
    if cp.has_section('instant'):
        context.instant_city_minutes = int(cp['instant'].get('city_offer_minutes', '5') or 0)
    if cp.has_section('partypatrol'):
        pp = cp['partypatrol']
        for k, v in list(context.partypatrol.items()):
            raw = pp.get(k, '').strip()
            if raw:
                context.partypatrol[k] = raw not in ('0', 'no', 'off') if isinstance(v, bool) else int(float(raw))
    if cp.has_section('vchase'):
        vc = cp['vchase']
        for k, v in list(context.vchase.items()):
            raw = vc.get(k, '').strip()
            if raw:
                context.vchase[k] = raw not in ('0', 'no', 'off') if isinstance(v, bool) else float(raw)
    if cp.has_section('undercity'):
        uc = cp['undercity']
        context.undercity['test'] = uc.get('test', '0').strip() not in ('0', 'no', 'off', '')
        phase = uc.get('test_phase', '1').strip()
        context.undercity['phase'] = int(phase) if phase in ('1', '2', '3', '4') else 1
        context.undercity['beta_class'] = int(uc.get('beta_class', '4').strip() or 4)
        context.undercity['enhancer'] = uc.get('enhancer', 'i_n_00003').strip() or 'i_n_00003'
        counts = [int(x) for x in uc.get('enhancers', '1, 1, 2, 3, 3').replace(',', ' ').split() if x.isdigit()]
        context.undercity['enhancers'] = tuple(counts) or (1, 1, 2, 3, 3)
    if cp.has_section('cbattle'):
        cb = cp['cbattle']
        c = context.cbattle
        nums = lambda v: [float(x) for x in v.replace(',', ' ').split()]
        for k in ('channels', 'day', 'hour', 'open_minutes', 'battle_minutes', 'defence_reward', 'tax_hour', 'replays'):
            if cb.get(k, '').strip():
                c[k] = int(cb[k])
        for k in ('coupon', 'test', 'major_stakes'):
            if cb.get(k, '').strip():
                c[k] = cb[k].strip() not in ('0', 'no', 'off')
        if cb.get('tax_major', '').strip():
            c['tax_major'] = float(cb['tax_major'])
        for k in ('tax_minor', 'tax_semi'):
            if cb.get(k, '').strip():
                c[k] = tuple(nums(cb[k]))
        for g in ('', 'eu.'):
            key = g.replace('.', '_')
            if cb.get(g + 'main', '').strip():
                c[key + 'main'] = tuple(int(x) for x in nums(cb[g + 'main'])[:3])
            semis = {int(k[len(g) + 5:]): tuple(int(x) for x in nums(v)[:3]) for k, v in cb.items()
                     if k.startswith(g + 'semi.') and k[len(g) + 5:].isdigit()}
            if semis:
                c[key + 'semi'] = semis
        c['channels'] = max(10, min(24, c['channels']))
    if cp.has_section('pickem'):
        pk = cp['pickem']
        context.pickem['enabled'] = pk.get('enabled', '1').strip() not in ('0', 'no', 'off')
        context.pickem['free'] = pk.get('free', '0').strip() in ('1', 'yes', 'on')
        for k in ('exp', 'mito'):
            if pk.get(k, '').strip():
                context.pickem[k] = int(pk[k])
    if cp.has_section('worldmatch'):
        wm = cp['worldmatch']
        context.worldmatch['enabled'] = wm.get('enabled', '0').strip() not in ('0', 'no', 'off', '')
        context.worldmatch['daily_tries'] = int(wm.get('daily_tries', '5').strip() or 5)
    if cp.has_section('promotion'):
        pm = cp['promotion']
        context.promotion = {'enabled': pm.get('enabled', '0').strip() not in ('0', 'no', 'off', ''),
                             'dormant_days': int(pm.get('dormant_days', '30').strip() or 30),
                             'new_reward': pm.get('new_reward', '').strip(),
                             'dormant_reward': pm.get('dormant_reward', '').strip()}
    if cp.has_section('dcgp'):
        dg = cp['dcgp']
        context.dcgp['enabled'] = dg.get('enabled', '0').strip() not in ('0', 'no', 'off', '')
        for k in ('season', 'phase', 'win_points', 'play_points'):
            if dg.get(k, '').strip():
                context.dcgp[k] = int(dg[k])
        for k in ('winner', 'loser'):
            if dg.get(k, '').strip():
                context.dcgp[k] = dg[k].strip()
    if cp.has_section('championship'):
        ch, c = cp['championship'], context.championship
        c['enabled'] = ch.get('enabled', '1').strip() not in ('0', 'no', 'off')
        for k in ('pre', 'wait', 'main', 'final', 'min_players', 'touring_a', 'touring_b'):
            if ch.get(k, '').strip():
                c[k] = int(ch[k])
        c['min_players_ini'] = c['min_players']
        if ch.get('maps', '').strip():
            c['maps'] = [int(x) for x in ch['maps'].replace(',', ' ').split()] or c['maps']
        if ch.get('map_flag', '').strip():
            c['map_flag'] = int(ch['map_flag'], 0)
        c['rotate'] = ch.get('rotate', '1').strip() not in ('0', 'no', 'off')
        c['pool'] = [int(x) for x in ch.get('pool', '').replace(',', ' ').split()]
        days = {'sun': 0, 'mon': 1, 'tue': 2, 'wed': 3, 'thu': 4, 'fri': 5, 'sat': 6, '*': None}
        c['schedule'] = []
        for entry in ch.get('schedule', '').split(','):     # "sat 20:00, * 21:30"
            f = entry.split()
            if len(f) == 2 and f[0].lower()[:3] in days and ':' in f[1]:
                hh, mm = f[1].split(':', 1)
                c['schedule'].append((days[f[0].lower()[:3]], int(hh), int(mm)))
        for k, v in ch.items():                              # reward.<class>.<rank> = Mito[, item id[, count]]
            parts = k.split('.')
            if parts[0] == 'reward' and len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
                f = [x.strip() for x in v.split(',')]
                c['rewards'][(int(parts[1]), int(parts[2]))] = (
                    int(f[0] or 0), f[1] if len(f) > 1 else '', int(f[2]) if len(f) > 2 and f[2] else 1)
    c = context.championship                    # the client's tournament clock and limits (championship.py)
    for flag, v in (('BattleZone.PreMatchTime', c['pre']), ('BattleZone.MatchWaitTime', c['wait']),
                    ('BattleZone.MainMatchTime', c['main']), ('BattleZone.FinalMatchTime', c['final']),
                    ('BattleZone.TouringASpeed', c['touring_a']), ('BattleZone.TouringBSpeed', c['touring_b'])):
        context.extra_flags.setdefault(flag, v)
    if cp.has_section('gotcha'):
        g = cp['gotcha']
        context.gotcha_enabled = g.get('enabled', '1').strip() == '1'
        context.gotcha_season = int(g.get('season', context.gotcha_season))
        context.gotcha_season_set = 'season' in g
        context.gotcha_mito_price = int(g.get('mito_price', '0') or 0)
        context.gotcha_coin_price = int(g.get('coin_price', '0') or 0)
        if version.is_2016():                       # the 2016 window's seven car slots (gotcha.py, tools/gotcha_slots.py)
            from .native.game.gotcha import parse_slots
            context.gotcha_car_slots = parse_slots(dict(g), context.data.vehicles)
    if cp.has_section('rush'):
        rs = cp['rush']
        on = lambda k, d: rs.get(k, d).strip() not in ('0', 'no', 'off')
        context.rush_schedule = on('schedule', '1')
        context.rush_always = on('always', '0')
        context.rush_start_members = max(1, min(255, int(rs.get('start_members', '2') or 2)))
        context.rush_countdown = max(0, int(rs.get('countdown', '60') or 0))
        context.rush_test_health = max(0.0, float(rs.get('test_health', '0') or 0))
    if cp.has_section('mita500'):
        mt = cp['mita500']
        context.mita500 = dict(
            enabled=mt.get('enabled', '0').strip() not in ('0', 'no', 'off'),
            bottles=max(1, min(16, int(mt.get('bottles', '10') or 10))), regen_sec=int(mt.get('regen_sec', '300') or 300),
            buff_sec=int(mt.get('buff_sec', '1800') or 1800), fee=int(mt.get('fee', '500') or 0),
            lucky_rate=int(mt.get('lucky_rate', '10') or 0))
    if context.mita500['enabled']:               # the client's bottles and salesperson (2008 XiMita500)
        m = context.mita500
        for flag, v in (('InstantMission.Mita500', 1), ('InstantMission.Mita500RegenCnt', m['bottles']),
                        ('InstantMission.Mita500RegenSec', m['regen_sec']), ('InstantMission.Mita500BuffSec', m['buff_sec'])):
            context.extra_flags.setdefault(flag, v)
    from .native.game.items import BACCHUS_SECONDS     # Bacchus F / D: the client's boost protection lasts this long
    context.extra_flags.setdefault('InstantMission.BacchusBuffSec', BACCHUS_SECONDS)
    if context.rush_always:                     # the client shows "N or more users ..." (texts 11138 / 11139)
        context.extra_flags.setdefault('City.AlwaysRushTime', 1)
        context.extra_flags.setdefault('City.RushTimeStartMember', context.rush_start_members)
    if cp.has_section('stickers'):
        context.sticker_upload = cp['stickers'].get('upload', 'all').strip().lower()
        context.sticker_daily_limit = int(cp['stickers'].get('daily_limit', '0') or 0)
    context.sections = {}
    if cp.has_section('battlezone'):
        context.practice_alone = cp['battlezone'].get('practice_alone', '1').strip() not in ('0', 'no', 'off')
        context.battle_ai = cp['battlezone'].get('ai', '0').strip() not in ('0', 'no', 'off')
        context.realmatch = cp['battlezone'].get('realmatch', 'always').strip().lower()
        context.laptime_level_limit = cp['battlezone'].get('laptime_level_limit', '0').strip() == '1'
        context.realmatch_minutes = int(cp['battlezone'].get('realmatch_minutes', '60'))
        rm_car = [v.strip() for v in cp['battlezone'].get('realmatch_car', '50, 9').split(',') if v.strip()]
        context.realmatch_car = ((int(rm_car[0]), int(rm_car[1]) if len(rm_car) > 1 else 9)
                                 if rm_car and int(rm_car[0]) else None)
        context.realmatch_effect = int(cp['battlezone'].get('realmatch_effect', '1'))
        bz = cp['battlezone']
        context.attack = {'enabled': bz.get('attack_player', '0').strip() not in ('0', 'no', 'off', ''),
                          'damage': float(bz.get('attack_damage', '10') or 10),
                          'retire': bz.get('attack_retire', '1').strip() not in ('0', 'no', 'off', '')}
        for key, value in cp['battlezone'].items():
            f = [v.strip() for v in value.split(',')]
            if key.startswith(('section.', 'eu.section.')) and len(f) >= 4:
                levels = (int(f[4]), int(f[5])) if len(f) >= 6 else (0, 9999)
                to = context.sections_eu if key.startswith('eu.') else context.sections
                to[int(key.rsplit('.', 1)[1])] = (f[0], int(f[1]), int(f[2]), float(f[3]), *levels)
    if version.is_2016():
        from .native.game.rooms import configure_gate_flags
        configure_gate_flags(cp['battlezone'] if cp.has_section('battlezone') else {})
    w = n.get('delete_wait_days', '').strip()
    context.delete_wait_days = int(w) if w else None
    context.ranking_port = int(cp['services']['ranking'].split()[0]) if 'ranking' in cp['services'] else 0
    if cp['services'].get('barea', '').split()[1:2] == ['0']:
        from .native.race import RaceTraffic
        context.race_traffic = RaceTraffic(os.path.join(HERE, n['race_traffic_engine']), os.path.join(HERE, n['race_traffic_data']),
                                           os.path.join(context.data.root, 'Init', 'PVPTrackInfo.xlt'))
    t = cp['traffic'] if cp.has_section('traffic') else {}
    mode = t.get('city', 'native').strip().lower()
    if cp['services'].get('area', '').split()[1:2] == ['0'] and mode == 'native':
        from .native.city_traffic import CITIES, CityTraffic
        counts = {cid: int(t[f'cars.{name.lower()}']) for cid, (name, _) in CITIES.items() if f'cars.{name.lower()}' in t}
        context.city_traffic = CityTraffic(context.data.root, counts)
    print(f'client protocol: {context.client_version}', flush=True)
    print(f'city traffic: {"native" if context.city_traffic else mode}', flush=True)
    print(f'native: {len(context.server_list)} server(s), database {d["host"]}:{d["port"]}/{d["name"]}', flush=True)


async def run(cp, echo):
    e = cp['emulator']
    log_dir = os.path.join(HERE, e['log_dir'])
    msglog = MsgLog(log_dir, echo=echo)
    handlers.load()
    native_setup(cp)
    from .native import context
    if context.data:
        from .native.mode_tuning import apply
        apply(context.data.root)
    servers = []
    for name, spec in cp['services'].items():
        port, up_port, handshake = map(int, spec.split())
        svc = Service(name, e['listen'], port, e['upstream'], up_port, handshake, msglog)
        servers.append(await svc.start())
        to = f'{e["upstream"]}:{up_port}' if up_port else 'local'
        print(f'{name:7} {e["listen"]}:{port} -> {to}', flush=True)
    from .native import context
    if context.db and int(e['control_port']):     # GM commands (native/admin.py, tools/gmctl.py), local only
        from .native.admin import control
        servers.append(await asyncio.start_server(control, '127.0.0.1', int(e['control_port'])))
        print(f'control 127.0.0.1:{e["control_port"]}', flush=True)
    if context.db and getattr(context, 'bots_enabled', False):     # the bots' auction (botauction.py) from the start
        from .native.game import botauction
        botauction.start(lambda text: print(text, flush=True))
        async def bots_at_start():
            from .native.game import bots as _bots, botlooks
            out = lambda text: print(text, flush=True)
            try:
                from .native.game import botstats             # whose bots they are, before any points are given
                await botstats.load_owned()
                # off by default since 2026-12-12 (user: "o servidor nao fica mais gerando carro novos para os bots"): the
                # bots buy their cars at the dealership themselves (botshop)
                if context.bots_chat.get('shop_cars', 0):    # bots drive the dealership's cars (bots.shop_cars)
                    await _bots.shop_cars(out)
                from .native.game import botmake             # a made bot keeps the car chosen at its creation
                await botmake.one_time_fixes(out)            # fixes the user asked for, once
                await botmake.repair_cars(out)
                await _bots.fix_avatars(out)                 # avatar 8 = model 5009: the client crashed
                await _bots.odd_cars(out)                    # only dealership cars (a GOTCHA car crashed the client)
                await botlooks.sync(out)                     # their looks as drift items, for the launcher too
                await botlooks.refresh_paints(force=True)    # read now: a bot drawn before has no paint for good
                # the bots' world from the start, with nobody in the game too (user 2026-12-13: the launcher's Mapa
                # showed no bot until the bot window's Mapa had started it; botoff.world_on)
                from .native.game import botoff
                await botoff.world_on()
            except Exception as e:
                out(f'bots at start: {e!r}')
        asyncio.ensure_future(bots_at_start())
        from .native.game import botzone            # the bots' Battle Zone rooms (botzone.py)
        botzone.start(lambda text: print(text, flush=True))
    print(f'log: {msglog.path}', flush=True)
    await asyncio.gather(*(s.serve_forever() for s in servers))


def main():
    ap = argparse.ArgumentParser(prog='dcemu', description=__doc__.splitlines()[0])
    ap.add_argument('-c', '--config', default=os.path.join(HERE, 'emulator.ini'))
    ap.add_argument('-q', '--quiet', action='store_true', help='log to the file only')
    ap.add_argument('--get', nargs='+', metavar='SECTION.KEY', help='print these settings and exit')
    a = ap.parse_args()
    if a.get:
        cp = load_config(a.config)
        for name in a.get:
            section, _, key = name.partition('.')
            print(cp.get(section, key, fallback=''))
        return
    try:
        asyncio.run(run(load_config(a.config), not a.quiet))
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
