"""Bots (game/bots.py): make, list or remove the simulated drivers and their crews.

usage (from Emulator/, with the server's python):
    python -m tools.bots create      every bot of dcemu/data/bots.json that is missing, then their crews
    python -m tools.bots list
    python -m tools.bots delete      every bot character, and the crews whose master is a bot
The server may keep running: bots are never online. Make a database backup first (the launcher's Backup button).
"""
import argparse
import asyncio
import os

from dcemu.__main__ import HERE, load_config, native_setup
from dcemu.native.game import bots


async def run(cmd):
    if cmd == 'create':
        made, crews = await bots.create_all()
        print(f'{made} bots and {crews} crews made')
    elif cmd == 'delete':
        n, crews = await bots.delete_all()
        print(f'{n} bots and {crews} crews deleted')
    else:
        rows = await bots.listing()
        for cid, name, level, crew in rows:
            print(f'{cid:>8}  {name:<14} Lv {level:<3} {crew}')
        print(f'{len(rows)} bots')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cmd', choices=['create', 'list', 'delete'])
    ap.add_argument('-c', '--config', default=os.path.join(HERE, 'emulator.ini'))
    a = ap.parse_args()
    native_setup(load_config(a.config))     # the same database, tables and client build as the server
    asyncio.run(run(a.cmd))


if __name__ == '__main__':
    main()
