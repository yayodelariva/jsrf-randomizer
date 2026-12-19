"""Draws: tag / flag battles, the Graffiti Wars round."""
from build_options import OPTIONS
from rando.settings import F_CLUTCH, F_GRAFFITI
from rando.rng import Rng
from rando.tables import tables


def graffiti_pick(seed):
    """rando.c rando_graffiti: the 5 design ids (one per size: 28 * size + below(28)) of Your graffiti."""
    r = Rng(seed, F_GRAFFITI, 0)
    return [28 * b + r.below(28) for b in range(5)]


def gw_forced():
    """The index into t["gw"] of spec "gw_map"'s map."""
    return next(i for i, g in enumerate(tables()["gw"]) if g[1] == int(OPTIONS.value("gw_map")))


def gw_pick(seed):
    """rando.c gw_file: the index into t["gw"] (stream (seed, F_CLUTCH, 1)); spec "gw_map" (tests): that map's."""
    if OPTIONS.value("gw_map"):
        return gw_forced()
    return Rng(seed, F_CLUTCH, 1).below(len(tables()["gw"]))


def tagb_pick(seed, b):
    """rando.c tagb_file: the battle's level (an index into its files; the battle's own = vanilla), stream
    (seed, its row (Tag battles / Flag battles), battle)."""
    e = next(e for e in tables()["tagb"] if e[0] == b)
    return Rng(seed, e[4], b).below(len(e[3]))


def tagb_key(m, c):
    """rando.c gang_key: a tag battle's file -> the battle, a talk mission's gang c -> its encounter (the
    gang's pick follows the encounter; per gang: 0510 shows the three Death Ball teams)."""
    t = tables()
    return int(t["tagb_files"].get(f"{m:04d}", t["gang_keys"].get((m, c), m)))
