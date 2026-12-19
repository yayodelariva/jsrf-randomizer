"""Edits: the randomized characters' names in a mission's texts."""
import struct

from rando.settings import F_GANGS, F_UNLOCKS, ROBOY, SITE_GANG, SITE_GSCENE
from rando.tables import tables
from rando.battles import tagb_key
from rando.characters import crew_char, gang_pick, unlock_map


def names_who(seed, opt, m, c):
    """rando.c nt_who."""
    gangs = len(opt) > F_GANGS and opt[F_GANGS]
    if c in (11, 12, 14, 15, 16, 23):
        if not gangs or not (opt[F_UNLOCKS] or any(sm == m and v == c and k in (SITE_GANG, SITE_GSCENE) for sm, k, v, _ in tables()["sites"])):
            return c
        return gang_pick(seed, tagb_key(m, c), c, opt)
    if c in (1, 2, ROBOY):
        z = crew_char(seed, opt, 2 if c == ROBOY else c - 1)
        return c if z is None else z
    return unlock_map(seed, opt)[c] if opt[F_UNLOCKS] else c


def names_line(seed, opt, m, at):
    """rando.c nt_expand: template `at` for mission m, None when nobody in it is swapped."""
    import nametext as N
    t = tables()
    b = t["nt_txt"][at:]
    who = {c: names_who(seed, opt, m, c) for c in range(24) if struct.unpack_from("<I", b, 0)[0] >> c & 1}
    return N.expand(b, who.get, t["names"]) if any(c != z for c, z in who.items()) else None


def names_apply(seed, opt, d, m):
    for sm, at, o in tables()["nt_sites"]:
        s = names_line(seed, opt, m, at) if sm == m else None
        if s is not None:
            d[o:o + len(s) + 1] = s + b"\0"
