"""Draws and edits: the spray cans, the graffiti souls, the tape."""
import struct

from rando.settings import CAN_DIR, F_CANS, F_SOULS, F_TAPE, SOUL_DIR, TAPE_DIR
from rando.rng import Rng, f32
from rando.tables import tables


def soul_custom(seed, level):
    """souls "Custom": the pool spot (index) record k moves to (rando.c mission_souls)."""
    pn = len(tables()["soul_pool"].get(level, []))
    idx = list(range(pn))
    Rng(seed, F_SOULS, level).shuffle(idx)
    return idx


def soul_plan(seed, opt, level, n):
    perm = list(range(n))
    if opt[F_SOULS] == 1 and n > 1:
        r = Rng(seed, F_SOULS, level)
        for _ in range(16):
            r.shuffle(perm)
            if perm != sorted(perm):
                break
    if opt[F_TAPE] and n > 0 and tables()["tape"].get(level) is not None:
        return perm, Rng(seed, F_TAPE, level).below(n)
    return perm, -1


def cans_apply(seed, opt, d, m):
    """rando.c mission_cans."""
    s = tables()["can_set"].get(m)
    if s is None or not opt[F_CANS] or opt[F_CANS] == 2 and s & 0x80:
        return
    off, groups = struct.unpack_from("<2I", d, CAN_DIR)
    at = []
    for g in range(min(groups, 64)):
        lo, lc = struct.unpack_from("<2I", d, off + 8 * g)
        at += [lo + 16 * i + 12 for i in range(lc)]
    at = at[:400]
    kinds = [d[o] for o in at]
    r = Rng(seed, F_CANS, s & 0x7F)
    if opt[F_CANS] == 1:
        r.shuffle(kinds)
    else:
        kinds = [0 if x < 81 else 1 if x < 92 else 2 if x < 95 else 3 for x in (r.below(100) for _ in kinds)]
    for o, k in zip(at, kinds):
        struct.pack_into("<I", d, o, k)


def move_by(d, o, dl):
    """A soul record's three points (A the soul, B / C its reveal camera) moved by dl."""
    for f in range(3):
        p = struct.unpack_from("<3f", d, o + 16 * f)
        struct.pack_into("<3f", d, o + 16 * f, *(f32(p[c] + dl[c]) for c in range(3)))


def souls_apply(seed, opt, d, m):
    """rando.c mission_souls: the souls' spots, the tape's swap with one."""
    t = tables()
    lv = t["soul_set"].get(m)
    if lv is None or not (opt[F_SOULS] or opt[F_TAPE]):
        return
    off, n = struct.unpack_from("<2I", d, SOUL_DIR)
    if n > 16:
        return
    van = [bytes(d[off + 48 * k + 16 * f:off + 48 * k + 16 * f + 12]) for k in range(n) for f in range(3)]
    perm, tk = soul_plan(seed, opt, lv, n)
    for k in range(n):
        for f in range(3):
            d[off + 48 * k + 16 * f:off + 48 * k + 16 * f + 12] = van[3 * perm[k] + f]
    if opt[F_SOULS] == 2:   # a pool spot each, B / C (reveal camera) moved with A
        pool, idx = t["soul_pool"].get(lv, []), soul_custom(seed, lv)
        for k in range(min(n, len(idx))):
            a = struct.unpack_from("<3f", d, off + 48 * k)
            move_by(d, off + 48 * k, [f32(pool[idx[k]][c] - a[c]) for c in range(3)])
    if tk >= 0:
        tp = t["tape"][lv]
        a = struct.unpack_from("<3f", d, off + 48 * tk)
        move_by(d, off + 48 * tk, [f32(tp[c] - a[c]) for c in range(3)])
        if struct.unpack_from("<I", d, TAPE_DIR + 4)[0]:
            struct.pack_into("<3f", d, struct.unpack_from("<I", d, TAPE_DIR)[0], *a)
