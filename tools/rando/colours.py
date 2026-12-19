"""Draws: skyboxes, trails, particles, the enemies' and the fire's colours, billboards."""
import struct

from rando.settings import F_BILLBOARDS, F_OUTFITS, F_PARTICLES, F_SKY, F_TRAILS
from rando.rng import Rng

SKY_STAGES = (0, 10, 11, 12, 13, 20, 21, 22, 23, 24, 30, 31, 32, 33, 34, 50, 51, 52, 53, 54)   # (rando.c sky_stages: every Stg<ab>_t pair)


def sky_stage(seed, opt, st):
    """rando.c rando_sky_stage: the stage whose _t.bin / _t.dat stage st loads (one of the other 19; stream (seed, F_SKY, st))."""
    if st not in SKY_STAGES or len(opt) <= F_SKY or not opt[F_SKY]:
        return st
    k = Rng(seed, F_SKY, st).below(19)
    own = SKY_STAGES.index(st)
    return SKY_STAGES[k + 1 if k >= own else k]


def sky_part(seed, opt, st, part):
    """rando.c rando_sky_part: Skyboxes = Random (2; Swap = 1): atlas 21 (part 1) and atlas 22 (part 2) from their own stage, streams
    (seed, F_SKY, st + 100 / 200); Swap: part 0's stage for all."""
    s0 = sky_stage(seed, opt, st)
    if not part or s0 == st or opt[F_SKY] != 2:
        return s0
    k = Rng(seed, F_SKY, st + 100 * part).below(19)
    own = SKY_STAGES.index(st)
    return SKY_STAGES[k + 1 if k >= own else k]


def sky_name(st):
    from level_doc import STAGES
    return f"{STAGES[st][1]} ({st:02d})" if st in STAGES else f"stage {st:02d}"


# trails (rando.c rando_colour / rando_trail_recolour)
def hsv_rgb(h, s, v):
    sector, f = h // 60, (h % 60) * 255 // 60
    p, q, tt = v * (255 - s) // 255, v * (255 - s * f // 255) // 255, v * (255 - s * (255 - f) // 255) // 255
    r, g, b = [(v, tt, p), (q, v, p), (p, v, tt), (p, q, v), (tt, p, v), (v, p, q)][min(sector, 5)]
    return r << 16 | g << 8 | b


def rando_colour(r):
    if r.below(100) < 14:
        k = r.below(3)
        v = 10 + r.below(37) if k == 0 else 77 + r.below(102) if k == 1 else 224 + r.below(32)
        return v << 16 | v << 8 | v
    h = r.below(360)
    sat = 89 + r.below(167)
    val = 89 + r.below(167)
    return hsv_rgb(h, sat, val)


def trail_colour(seed, c):
    return rando_colour(Rng(seed, F_TRAILS, c))


# Particles (rando.c rando_particles; docs/particles.md): the player effects' colour groups
PT_GROUPS = ("grind", "boost", "wallride", "spray", "spray (no tag)", "ground brake", "grind brake")


def particle_colours(seed, mode):
    """rando.c rando_particles: per group its colour (Matched: stream (seed, F_PARTICLES, 100) for all)."""
    out = []
    for g in range(len(PT_GROUPS)):
        r = Rng(seed, F_PARTICLES, 100 if mode == 1 else g)
        h = r.below(360)
        sat = 200 + r.below(56)
        out.append(hsv_rgb(h, sat, 230 + r.below(26)))
    return out


def c565i(c):
    return [(c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31]


def to565i(p):
    r, g, b = (max(0, min(255, v)) for v in p)
    return (r * 31 + 127) // 255 << 11 | (g * 63 + 127) // 255 << 5 | (b * 31 + 127) // 255


def cdiv(a, b):
    """C's integer division (towards 0)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def trail_recolour(t, rgb):
    t = bytearray(t)
    px = [None] * 1024
    top = 1
    for blk in range(64):
        c0, c1, idx = struct.unpack_from("<HHI", t, 8 * blk)
        pal = [c565i(c0), c565i(c1), [0] * 3, [0] * 3]
        for k in range(3):
            if c0 > c1:
                pal[2][k] = (2 * pal[0][k] + pal[1][k]) // 3
                pal[3][k] = (pal[0][k] + 2 * pal[1][k]) // 3
            else:
                pal[2][k] = (pal[0][k] + pal[1][k]) // 2
        for k in range(16):
            sp = pal[idx >> 2 * k & 3]
            px[(blk // 8 * 4 + k // 4) * 32 + blk % 8 * 4 + k % 4] = list(sp)
            top = max(top, *sp)
    col = [rgb >> 16 & 255, rgb >> 8 & 255, rgb & 255]
    for p in px:
        m = max(p)
        p[:] = [c * m // top for c in col]
    for blk in range(64):
        b = [px[(blk // 8 * 4 + k // 4) * 32 + blk % 8 * 4 + k % 4] for k in range(16)]
        hi = lo = 0
        for k in range(16):
            sm = sum(b[k])
            if sm > sum(b[hi]): hi = k
            if sm < sum(b[lo]): lo = k
        c0, c1, idx = to565i(b[hi]), to565i(b[lo]), 0
        if c0 < c1:
            c0, c1 = c1, c0
        if c0 != c1:
            pa, pb = c565i(c0), c565i(c1)
            pal = [pa, pb, [(2 * x + y) // 3 for x, y in zip(pa, pb)], [(x + 2 * y) // 3 for x, y in zip(pa, pb)]]
            for k in range(16):
                best, bd = 0, None
                for j in range(4):
                    e = sum((b[k][c] - pal[j][c]) ** 2 for c in range(3))
                    if bd is None or e < bd:
                        bd, best = e, j
                idx |= best << 2 * k
        struct.pack_into("<HHI", t, 8 * blk, c0, c1, idx)
    return bytes(t)


def trail_tex(d):
    from trails import HEADER, trail_offset
    try:
        return trail_offset(d) + HEADER
    except ValueError:
        return None


def dat_apply(seed, opt, dat, c):
    d = bytearray(dat)
    if not opt[F_TRAILS] or c >= 24:
        return bytes(d)
    o = trail_tex(d)
    if o is not None:
        d[o:o + 512] = trail_recolour(d[o:o + 512], trail_colour(seed, c))
    return bytes(d)


def enemy_colour(seed, k, row):
    """rando.c rando_enemy_colour."""
    return rando_colour(Rng(seed, F_OUTFITS, 0x200 + 16 * k + row))


FIRE_ROW, FIRE_MIN, FIRE_WHITE = 15, 160, 5


def fire_colour(seed):
    """rando.c fire_colour (a run with Outfits Random): the flame chick's fire (FC2: its own pick on the Fire row's
    stream: FIRE_WHITE % white, else saturation 70-100 %, value 200-255), at least FIRE_MIN bright."""
    r = Rng(seed, F_OUTFITS, 0x200 + 16 * 10 + FIRE_ROW)
    if r.below(100) < FIRE_WHITE:
        c = 0xF0F0F0
    else:
        h = r.below(360)
        sat = 179 + r.below(77)
        c = hsv_rgb(h, sat, 200 + r.below(56))
    rgb = [c >> 16 & 255, c >> 8 & 255, c & 255]
    m = max(rgb)
    if m < FIRE_MIN:
        rgb = [FIRE_MIN] * 3 if not m else [v * FIRE_MIN // m for v in rgb]
    return rgb[0] << 16 | rgb[1] << 8 | rgb[2]


def bb_variant(seed, sheet):
    """rando.c rando_bb_variant: the seed's variant of billboard sheet i."""
    import stage_tex
    return Rng(seed, F_BILLBOARDS, sheet).below(stage_tex.VARIANTS)
