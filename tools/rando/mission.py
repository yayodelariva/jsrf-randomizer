"""Every edit of one mission file (rando.c rando_apply)."""
import os
import struct

from mission_header import MISSION_DIR
from rando.settings import F_PRACTICE, F_UNLOCKS, PRACTICE
from rando.tables import tables
from rando.characters import crew_apply, db_radio_apply, gangs_apply, opening_apply, start_swaps, unlock_map, unlocks_apply
from rando.names import names_apply
from rando.enemies import army_apply, bosses_apply, fights_apply, kibo_apply, spot_apply
from rando.clutch import clutch_apply
from rando.switches import switches_apply, tanks_apply
from rando.chapter8 import ch8_apply
from rando.goals import banners_apply, chals_apply, goals_apply
from rando.tags import tag_apply
from rando.souls import cans_apply, souls_apply
from rando.exits import guides_apply, skates_apply, tokyo_apply
from rando.people import people_apply, traffic_apply
from rando.tutorial import tutorial_apply


def practice_apply(seed, opt, d, m):
    """rando.c mission_practice: Jazz practice skip."""
    t = tables()
    if len(opt) > F_PRACTICE and opt[F_PRACTICE] and m == int(PRACTICE) and struct.unpack_from("<i", d, t["practice"])[0] == 120:
        struct.pack_into("<i", d, t["practice"], 0)


# rando_apply's order (rando.c); each edit checks its own setting
EDITS = (cans_apply, souls_apply, unlocks_apply, opening_apply, crew_apply, tutorial_apply, fights_apply, goals_apply, banners_apply,
         tag_apply, chals_apply, traffic_apply, people_apply, switches_apply, army_apply, spot_apply, kibo_apply, clutch_apply,
         tanks_apply, gangs_apply, db_radio_apply, names_apply, practice_apply, ch8_apply, guides_apply, skates_apply, tokyo_apply,
         bosses_apply)   # (the bosses last: after every load request edit)


def apply(seed, opt, data, m):
    """rando_apply: the mission's bytes after the run's edits."""
    d = bytearray(data)
    for edit in (crew_apply, names_apply) if m >= 1000 else EDITS:   # (>= 1000: the move tutorials, Roboy's part only)
        edit(seed, opt, d, m)
    return bytes(d)


def testrun_table(seed, opt):
    t = tables()
    mp = unlock_map(seed, opt)
    out = list(t["unlock_table"])
    if opt[F_UNLOCKS] or start_swaps(seed, opt):
        for L, p in enumerate(out):
            if p >= 0:
                out[L] = t["char_list"].index(mp[t["char_list"][p]])
    return out


def mission_file(m):
    """The file the ISO ships (a room mission: its edited copy)."""
    t = tables()
    if m in t["rooms"]:
        return t["rooms"][m]
    return open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
