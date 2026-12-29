"""Finish every story mission and every Neo City chapter for a character that is not in the game.

Story missions: every row of the quest table, marked rewarded with its reward given (tools.complete_quests),
plus the battle tutorial. Neo City: every NC_chapter.xlt chapter marked cleared once (SKID_QUEST_TB
'neo_<chapter>' STATE 2, FAILNUM 1, as a real clear saves it); no chapter rewards are paid.

usage (from Emulator/, with the server's python): python -m tools.complete_all NAME
The character must be offline: the game keeps a loaded character in memory and would not see the change.
"""
import argparse
import asyncio
import os

from dcemu.__main__ import HERE, load_config, native_setup
from dcemu.native import context
from dcemu.native.game import neocity, player
from tools.complete_quests import run as run_quests


async def run(name, neo_only):
    if not neo_only:
        await run_quests(name, len(context.data.quests), True)
    p = await player.load(name)
    done = await neocity.cleared(p)
    n = 0
    for ch in neocity.chapters():
        if done.get(ch['key'], 0) > 0:
            continue
        await neocity._save(p, ch, 1)
        n += 1
        print(f"Neo City {ch['id']} {ch['title']}: cleared")
    print(f'Neo City: {n} chapters marked cleared, {len(neocity.chapters())} in all')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('name')
    ap.add_argument('--neo-only', action='store_true')
    ap.add_argument('-c', '--config', default=os.path.join(HERE, 'emulator.ini'))
    a = ap.parse_args()
    cp = load_config(a.config)
    native_setup(cp)        # the same database, tables and client build (2011 / 2016) as the server
    asyncio.run(run(a.name, a.neo_only))


if __name__ == '__main__':
    main()
