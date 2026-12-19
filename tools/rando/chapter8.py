"""Draws and edits: Chapter 8 Custom."""
import struct

from rando.settings import F_CH8, LOAD_DIR
from rando.rng import Rng
from rando.missions import nodes_of
from rando.prep.chapter8 import CH8_MISSION, CH8_RADIO_DELAY, ch8_files
from rando.tables import tables


def ch8_pick(seed, opt):
    """rando.c ch8_pick: the Zero Beat fight's extra enemies (ch8_pool.POOL's index), None = Chapter 8 Vanilla (or the test spec ch8_only)."""
    if len(opt) <= F_CH8 or not opt[F_CH8] or "ch8_fb" not in tables():
        return None
    return Rng(seed, F_CH8, 1).below(len(tables()["ch8_fb"]) // 32)


def ch8_air(seed, ents):
    """rando.c ch8_air: the fight's jets on ch8_pool.AIR_SPOTS (FB15, the user's 8, in pairs): two = a pair, one = any of the 8, and a
    helicopter beside it on the route without that spot (FB16)."""
    from ch8_pool import AIR_N, ROUTES
    jet, heli = tables()["ch8_air"]
    ents = list(ents)
    at = [i for i, e in enumerate(ents) if jet <= e < jet + AIR_N]
    if not at:
        return ents
    r = Rng(seed, F_CH8, 2)
    s = 2 * r.below(AIR_N // 2) if len(at) == 2 else r.below(AIR_N)
    for k, i in enumerate(at):
        ents[i] = jet + s + k
    if len(at) == 1 and heli in ents:
        ents[ents.index(heli)] = heli + (s + 1 in [p[0] for p in ROUTES[0]])
    return ents


def ch8_two_drones(ents):
    """rando.c ch8_drones: (the fight's own group, the drones that take turns: the first, the second)."""
    from ch8_pool import KEYS
    base = tables()["ch8_air"][0] - KEYS.index("jet0")
    two = [base + KEYS.index(k) for k in ("drone1", "drone2")]
    return ([e for e in ents if e not in two], two) if all(e in ents for e in two) else (list(ents), [])


def ch8_apply(seed, opt, d, m):
    """rando.c mission_ch8: Chapter 8 "Custom" starts just before the Zero Beat fight (user): 0896's last scene also leaves story flag 0x1e1."""
    if len(opt) <= F_CH8 or not opt[F_CH8]:
        return
    if m == int(CH8_MISSION):
        lo, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
        files, pick = list(ch8_files()), ch8_pick(seed, opt)
        if pick is not None:
            fb = tables()["ch8_fb"][32 * pick:32 * pick + 32]
            files = list(fb[13:13 + fb[12]])
        for k in range(cnt):   # (user: no cars in this fight, 3.2 MB: their set's request becomes the first enemy file; their nodes never run)
            if struct.unpack_from("<2I", d, lo + 32 * k) in ((7, 1), (12, 0)):   # (12, 0: People01, 1.29 MB, the pedestrians' file)
                struct.pack_into("<2I", d, lo + 32 * k, 5, files.pop(0))
        for n in nodes_of(d):
            if (n["block"], n["type"]) in ((372, 166), (388, 167), (372, 96), (388, 97)):   # (96, 97: the parked cars, the same set's models)
                struct.pack_into("<2I", d, n["offset"], tables()["ch8_never"], 1)
        for n in nodes_of(d):   # (user: no pedestrians in this fight: the +156 lists (walking paths); 102 -> 103, its "remove" finds nothing and still gives the outputs)
            if n["type"] == 102:
                struct.pack_into("<I", d, n["offset"] + 16, 103)
        for f in files:
            if not any(struct.unpack_from("<2I", d, lo + 32 * k) == (5, f) for k in range(cnt)):
                at = lo + 32 * cnt
                d[at:at + 32] = d[lo:lo + 32]
                struct.pack_into("<4I", d, at, 5, f, struct.unpack_from("<I", d, at + 8)[0], 0)
                struct.pack_into("<I", d, at + 20, 0)
                cnt += 1
        struct.pack_into("<I", d, LOAD_DIR + 4, cnt)
        grp, n = struct.unpack_from("<I", d, 92)[0] + 8 * tables()["ch8_group"], tables()["ch8_n"]
        if pick is not None:
            ents, two = ch8_two_drones(ch8_air(seed, fb[21:21 + fb[20]]))
            n = len(ents)
            struct.pack_into(f"<{n}I", d, struct.unpack_from("<I", d, grp)[0], *ents)
            for i, e in enumerate(two):
                struct.pack_into("<I", d, struct.unpack_from("<I", d, grp + 8 * (i + 1))[0], e)
                struct.pack_into("<I", d, grp + 8 * (i + 1) + 4, 1)
            at, idx = tables()["ch8_nav"]
            d[at:at + 84] = struct.pack("<4I2i", 0, 0, 0, 0, 160, idx).ljust(84, b"\0")
        struct.pack_into("<I", d, grp + 4, n)
        for n in nodes_of(d):   # (the win also needs the extra enemies beaten; ch8_prep)
            if n["block"] == 380 and n["type"] == 32 and 0x804a8 in n["B"]:
                struct.pack_into("<2I", d, n["offset"], tables()["ch8_and"], tables()["ch8_and_n"] + (1 if pick is not None and two else 0))
            if n["block"] == 388 and n["type"] == 87 and n["args"][0] == CH8_RADIO_DELAY:   # (DJ K's radio: its timer's real inputs)
                struct.pack_into("<2I", d, n["offset"], tables()["ch8_radio"], 4)
        return
    if m != 896:
        return
    from events import nodes
    for n in nodes(d):
        if n["block"] == 396 and n["type"] == 227 and n["args"][0] == 274:
            for i, v in enumerate(n["B"]):
                if v == 0x80028:
                    struct.pack_into("<I", d, n["b_off"] + 4 * i, 0x801e1)
