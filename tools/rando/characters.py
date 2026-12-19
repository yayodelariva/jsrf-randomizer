"""Draws and edits: the starter, the unlock map, the gangs, who stands where."""
import struct

from rando.settings import (
    F_GANGS, F_STARTER, F_UNLOCKS, GARAM, JAZZ, ROBOY, SITE_CREW, SITE_CSCENE, SITE_DBRADIO, SITE_DBTEXT,
    SITE_GANG, SITE_GSCENE, SITE_RADIO, SITE_RIVAL, SITE_SPOT, SITE_UNLOCK, YOYO)
from rando.rng import Rng
from rando.missions import add_char_load, load_list, replace_load, swap_icon, swap_model
from rando.prep.names import SPEAKER_OF
from rando.tables import tables
from rando.battles import tagb_key


def unlock_map(seed, opt):
    t = tables()
    mp = list(range(32))
    if opt[F_UNLOCKS]:   # ("All chars shuffled": the node and Test Run unlocks one pool)
        a = t["node_pool"] + t["tr_pool"]
        v = list(a)
        Rng(seed, F_UNLOCKS, 1).shuffle(v)
        for x, y in zip(a, v):
            mp[x] = y
    st = starter(seed) if opt[F_STARTER] else YOYO
    for sw, taker in ((starter_swap(seed, opt), YOYO), (crew_swap(seed, opt, 0), YOYO if st == 1 else 1),
                      (crew_swap(seed, opt, 1), YOYO if st == 2 else 2)):   # (a starter Corn / Gum: Yoyo takes that pick's)
        if sw is not None:   # (Yoyo takes the starter's unlock, Corn / Gum their picks')
            for a in t["node_pool"] + t["tr_pool"]:
                if mp[a] == sw:
                    mp[a] = taker
    return mp


def crew_char(seed, opt, k):
    """rando.c crew_char: Corn's (k 0) / Gum's (k 1) part's character (user: "same way as Yoyo"), unlocked at New
    Game in their place; stream (seed, F_STARTER, 1): Corn's pick, then Gum's of the rest; not the starter, Corn or Gum;
    None when Starter is Vanilla or the starter is that character."""
    if not opt[F_STARTER]:
        return None
    s = starter(seed)
    if k == 2:   # (Roboy's part, user: visual only; stream (seed, F_STARTER, 2))
        x, y = crew_char(seed, opt, 0), crew_char(seed, opt, 1)
        q = [c for c in tables()["starters"] if c not in (1, 2, ROBOY, s, x, y)]
        return q[Rng(seed, F_STARTER, 2).below(len(q))] if q else None
    p = [c for c in tables()["starters"] if c not in (1, 2, ROBOY, s)]   # (not Roboy: his part is swapped too)
    if len(p) < 2:   # (a starter Corn / Gum doesn't keep that part: never one character twice; user, IG71)
        return None
    r = Rng(seed, F_STARTER, 1)
    a = r.below(len(p))
    b = r.below(len(p) - 1)
    b += b >= a
    return p[a] if k == 0 else p[b]


def crew_swap(seed, opt, k):
    c = crew_char(seed, opt, k)
    return c if c is not None and (c in tables()["node_pool"] or c in tables()["tr_pool"]) else None


def start_swaps(seed, opt):
    """rando.c start_swaps: an unlock moved by the starter or the crew."""
    return starter_swap(seed, opt) is not None or crew_swap(seed, opt, 0) is not None or crew_swap(seed, opt, 1) is not None


def cast_char(seed, opt, m, c):
    """rando.c cast_char: who plays vanilla c in mission m (Yoyo the starter in the opening; Corn / Gum the crew's
    picks in 0101 and the opening)."""
    if not opt[F_STARTER]:
        return None
    if c == YOYO:
        return opening_char(seed, opt, m)
    if c in (1, 2) and m in (101, OPENING_M, 811, 812):   # (+ the finale's e100: Corn)
        return crew_char(seed, opt, c - 1)
    if c == ROBOY and any(sm == m and k == SITE_CREW for sm, k, _, _ in tables()["sites"]):
        return crew_char(seed, opt, 2)
    return None


def cast_any(seed, opt, m):
    return any(cast_char(seed, opt, m, c) is not None for c in (1, 2, YOYO, ROBOY))


def speaker_index(c):
    """rando.c speaker: character c's speaker (pause-list position -> SPEAKER_OF), None if not in the list."""
    cl = tables()["char_list"]
    return SPEAKER_OF[cl.index(c)] if c in cl and cl.index(c) < 24 else None


def db_radio_apply(seed, opt, d, m):
    """rando.c mission_db_radio."""
    t = tables()
    for sm, kind, c, o in sorted(t["sites"]):
        if sm != m or kind not in (SITE_DBRADIO, SITE_DBTEXT):
            continue
        z = db_radio_char(seed, opt, m, c)
        if z is None or z == c:
            continue
        if kind == SITE_DBRADIO:
            a, b = speaker_index(c), speaker_index(z)
            if b is not None and struct.unpack_from("<I", d, o)[0] == a:
                struct.pack_into("<I", d, o, b)
                add_char_load(t, d, m, b, 13)
        else:
            text = bytes(d[o:d.index(0, o)]).replace(t["names"][c].encode(), t["names"][z].encode())
            d[o:o + len(text) + 1] = text + b"\0"


def db_radio_char(seed, opt, m, c):
    """Who c is in Death Ball: Jazz the teammate's stand-in (Character unlocks), a gang its pick (Rival gangs); Garam in
    his halfpipe test 0361: his stand-in (Character unlocks)."""
    if c in (JAZZ, GARAM):
        return unlock_map(seed, opt)[c] if opt[F_UNLOCKS] else None
    return gang_pick(seed, tagb_key(m, c), c, opt) if len(opt) > F_GANGS and opt[F_GANGS] else None


def crew_apply(seed, opt, d, m):
    """rando.c mission_crew: Roboy's talk-spot entries and model load -> his part's pick."""
    z = cast_char(seed, opt, m, ROBOY)
    n = 0
    for sm, kind, value, o in sorted(tables()["sites"]):
        zc = cast_char(seed, opt, m, value) if sm == m and kind == SITE_CREW else None
        if zc is not None and struct.unpack_from("<I", d, o)[0] == value:
            struct.pack_into("<I", d, o, zc)
            n += value == ROBOY
    for sm, kind, value, o in sorted(tables()["sites"]):   # (rando.c mission_radio: the portraits)
        zc = cast_char(seed, opt, m, value) if sm == m and kind == SITE_RADIO else None
        a, b = speaker_index(value), speaker_index(zc) if zc is not None else None
        if a is None or b is None or struct.unpack_from("<I", d, o)[0] != a:
            continue
        struct.pack_into("<I", d, o, b)
        if not replace_load(d, 13, a, b):
            add_char_load(tables(), d, m, b, 13)
    if n and unlock_into(seed, opt, m, ROBOY):   # (a challenger turned into Roboy there keeps his model)
        add_char_load(tables(), d, m, z)
    elif n:
        replace_load(d, 2, ROBOY, z)


def starter_swap(seed, opt):
    """The random starter when an unlock (node or Test Run) gives it: Yoyo then starts locked
    and takes that unlock (user, IG8: Garam started and Combo's challenge unlocked Garam again)."""
    if not opt[F_STARTER]:
        return None
    t, s = tables(), starter(seed)
    return s if s in t["node_pool"] or s in t["tr_pool"] else None


def gang_pick(seed, m, vanilla, opt):
    """rando.c gang_char: with Character unlocks the gang's own stand-in of the
    unlock map, so no gang matches a challenger, the teammate (Jazz in Death Ball) or the starter
    (user); else one of the other 23 characters for the encounter's whole gang."""
    if opt[F_UNLOCKS]:
        return unlock_map(seed, opt)[vanilla]
    c = Rng(seed, F_GANGS, m).below(23)
    return c + 1 if c >= vanilla else c


OPENING_M = 196


def opening_char(seed, opt, m):
    """rando.c opening_char: in the opening (0196: scenes e202 / e203 with Corn, Gum and Yoyo) a random starter plays
    Yoyo's part, so one model serves the player and the scenes (with both, ~1 MB more: Stg08_05.dat's load failed,
    the disc error; user, IG61c); None when Yoyo stays."""
    if m != OPENING_M or not opt[F_STARTER]:
        return None
    s = starter(seed)
    return s if s != 6 else None


def unlock_into(seed, opt, m, c):
    """rando.c unlock_into: a challenger swapped in mission m became c (c's model is that challenger's too)."""
    if not opt[F_UNLOCKS]:
        return False
    mp = unlock_map(seed, opt)
    return any(sm == m and k in (SITE_RIVAL, SITE_SPOT, SITE_CSCENE) and v != c and mp[v] == c for sm, k, v, _ in tables()["sites"])


def starter(seed):
    p = tables()["starters"]
    return p[Rng(seed, F_STARTER, 0).below(len(p))]


def unlocks_apply(seed, opt, d, m):
    """rando.c mission_unlocks: the unlock nodes, the challengers (their nodes, talk spots, scenes)."""
    if not (opt[F_UNLOCKS] or start_swaps(seed, opt)):
        return
    t, mp = tables(), unlock_map(seed, opt)
    for sm, kind, value, o in sorted(t["sites"]):
        if sm != m or kind not in (SITE_UNLOCK, SITE_RIVAL, SITE_SPOT, SITE_CSCENE):
            continue
        c = mp[value]
        if kind == SITE_UNLOCK:
            if struct.unpack_from("<I", d, o)[0] == value:
                struct.pack_into("<I", d, o, c)
        elif not opt[F_UNLOCKS] or c == value:
            continue
        elif kind == SITE_CSCENE:   # (the scene's model)
            if (2, value) in load_list(d):
                swap_model(t, d, m, value, c)
        elif struct.unpack_from("<I", d, o)[0] == value:
            struct.pack_into("<I", d, o, c)
            swap_model(t, d, m, value, c)
            if c < 24 and value < 24:
                swap_icon(t, d, m, value, c)


def opening_apply(seed, opt, d, m):
    """rando.c mission_opening: the crew's models (Corn, Gum, Yoyo)."""
    for c in (1, 2, YOYO):
        op = cast_char(seed, opt, m, c)
        if op is not None:
            replace_load(d, 2, c, op)


def gangs_apply(seed, opt, d, m):
    """rando.c mission_gangs: a gang's nodes and talk spots, its models (none where the mission never loads the gang's)."""
    if len(opt) <= F_GANGS or not opt[F_GANGS]:
        return
    t = tables()
    for sm, kind, value, o in sorted(t["sites"]):
        if sm != m or not (kind == SITE_GSCENE or kind == SITE_GANG and struct.unpack_from("<I", d, o)[0] == value):
            continue
        c = gang_pick(seed, tagb_key(m, value), value, opt)
        if kind == SITE_GANG:
            struct.pack_into("<I", d, o, c)
        if (2, value) in load_list(d):
            swap_model(t, d, m, value, c, shared=unlock_into(seed, opt, m, value))
        if kind == SITE_GANG:
            swap_icon(t, d, m, value, c)
