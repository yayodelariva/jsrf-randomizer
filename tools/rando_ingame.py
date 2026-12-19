#!/usr/bin/env python3
"""The in-game randomizer (docs/randomizer.md "In-game settings and seeds"; the C is
tools/recolour/rando.c, included in recolour.c): seed and settings chosen on the title menu.

Usage:
  rando_ingame.py build <spec.json>              the ISO ({"name", "label"?}); spec "iso": false = XBE only
  rando_ingame.py spoiler <seed hex> [settings]  what that seed does (settings: 11 digits, the panel's
                                                 rows in order: starter, unlocks, test runs, outfits,
                                                 cans, souls, tape, tutorial, fights, archetypes,
                                                 trails, goals; default the panel's 1211111111112)
  rando_ingame.py cspoiler <seed hex> [settings] the game's own SPOILER.TXT for it (the C, run natively)
  rando_ingame.py check [seed hex]               the C (compiled natively) against tools/rando, its twin
                                                 on every vanilla mission, a few settings

The code is the package tools/rando: settings + rng, prep/* (build time, from the vanilla files), tables, the draws and edits
(the C's twin, line for line, so a spoiler is exact), then fill, spoiler, native, check and build (docs/code_structure.md).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rando.build import build  # noqa: E402
from rando.check import check  # noqa: E402
from rando.native import cspoiler  # noqa: E402
from rando.settings import parse_opts  # noqa: E402
from rando.spoiler import spoiler  # noqa: E402


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    os.makedirs(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out"), exist_ok=True)   # (a fresh checkout)
    if argv[1] == "build":
        build(argv[2])
    elif argv[1] == "spoiler":
        sys.stdout.write(spoiler(int(argv[2], 16), parse_opts(argv[3] if len(argv) > 3 else None)))
    elif argv[1] == "cspoiler":   # (the game's SPOILER.TXT (rando.c sp_write), compiled natively)
        sys.stdout.write(cspoiler(int(argv[2], 16), parse_opts(argv[3] if len(argv) > 3 else None)))
    elif argv[1] == "check":
        sys.exit(1 if check(int(argv[2], 16) if len(argv) > 2 else 0x1234ABCD) else 0)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
