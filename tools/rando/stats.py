"""Draws and edits: the characters' stats and tricks, the Garage's bars."""
import os
import struct

from rando.settings import F_ARCH, F_TRICKS, ROOT
from rando.rng import Rng
from rando.prep.stats import TRICK_FULL, TRICK_NAMES, TRICK_SHORT, TRICK_SLOTS, trick_bank
from rando.tables import tables


def arch_pick(seed, c):
    t = tables()
    n = len(t["arch_types"])
    if c >= 24 or t["arch_own"][c] == 0xFF or n < 2:
        return -1
    k = Rng(seed, F_ARCH, c).below(n - 1)
    return k + 1 if k >= t["arch_own"][c] else k


GARAGE_DISP = os.path.join(ROOT, "extracted", "Media", "Disp", "map", "Stage00.bin")
BAR_STATS = ("health", "g_stamina", "cans", "spray_delay", "accel", "turn_rate", "grind_magnet")   # (the 7 Garage bars' stats)
BAR_STAT2 = {"turn_rate": "steer_slow"}   # (the cornering bar: air turn, then ground cornering; user, 2026-11-21)
RD_BAR_KEYS = 32   # (rando.c rd_bar_key's row)


def bar_prep():
    """The Garage stat bars (rando.c rando_garage_bars): the 24 x 7 float table's offset in Stage00.bin, per bar its stat
    (rd_arch_offs index), an optional second stat (BAR_STAT2; 0xFF none) and key -> bar (raw floats): the average vanilla
    bar of the characters with that value (that pair). A pair bar lists every pair the archetypes' values can make: one
    vanilla lacks takes the vanilla pairs with the same first value, the nearest second value (the cornering bar:
    vanilla follows air turn, ground cornering breaks ties; Beat 0.6/91 -> 0.72, Garam 0.6/72 -> 0.58)."""
    import chars
    t = tables()
    d = open(GARAGE_DISP, "rb").read()
    first = struct.pack("<7f", 0.64, 0.64, 0.64, 0.64, 0.58, 0.72, 0.64)   # (row 0: Beat)
    off = d.find(first)
    assert off > 0 and d.find(first, off + 1) in (-1, off + 2 * 28), off   # (Corn's row 2 is the same)
    files = {f.lower(): f for f in chars.characters()}
    idx = {o: i for i, (o, _) in enumerate(t["arch_offs"])}
    fval = lambda raw, typ: struct.unpack("<f", struct.pack("<I", raw))[0] if typ == "f" else struct.unpack("<i", struct.pack("<I", raw))[0]
    stat, stat2, keys, keys2, vals = [], [], [], [], []
    for b, k in enumerate(BAR_STATS):
        o = chars.STATS[k][0]
        k2 = BAR_STAT2.get(k)
        o2, typ2 = (chars.STATS[k2][0], chars.STATS[k2][1]) if k2 else (None, None)
        groups = {}
        for row, c in enumerate(t["char_list"]):
            data, boff = chars.read(files[chars.IDS[c][0].lower()])
            raw = struct.unpack_from("<I", data, boff + o)[0]
            raw2 = struct.unpack_from("<I", data, boff + o2)[0] if k2 else 0
            groups.setdefault((raw, raw2), []).append(struct.unpack_from("<f", d, off + 28 * row + 4 * b)[0])
        avg = {g: round(sum(v) / len(v), 2) for g, v in groups.items()}
        if k2:   # (every pair the archetypes can give)
            i1, i2 = idx[o], idx[o2]
            for a in sorted({v[i1] for _, _, v in t["arch_types"]}):
                for a2 in sorted({v[i2] for _, _, v in t["arch_types"]}):
                    if (a, a2) in avg:
                        continue
                    same = [g for g in avg if g[0] == a] or [g for g in avg]
                    near = min(same, key=lambda g: (abs(fval(g[1], typ2) - fval(a2, typ2)), g[1]))
                    avg[(a, a2)] = avg[near]
        stat.append(idx[o])
        stat2.append(idx[o2] if k2 else 0xFF)
        ks = sorted(avg)
        assert len(ks) <= RD_BAR_KEYS, (k, len(ks))
        keys.append([g[0] for g in ks])
        keys2.append([g[1] for g in ks])
        vals.append([struct.unpack("<I", struct.pack("<f", avg[g]))[0] for g in ks])
    check = [struct.unpack_from("<I", d, off)[0], struct.unpack_from("<I", d, off + 23 * 28)[0]]
    return {"off": off, "stat": stat, "stat2": stat2, "keys": keys, "keys2": keys2, "vals": vals, "check": check}


def bar_lookup(bp, b, v):
    """rando.c bar_lookup: bar b's raw value for the stats v, or None."""
    s2 = bp["stat2"][b]
    for j, key in enumerate(bp["keys"][b]):
        if key == v[bp["stat"][b]] and (s2 == 0xFF or bp["keys2"][b][j] == v[s2]):
            return bp["vals"][b][j]
    return None


def garage_bars(seed, opt, data):
    """rando.c rando_garage_bars on Stage00.bin's bytes."""
    bp, t = bar_prep(), tables()
    d = bytearray(data)
    o = bp["off"]
    if not opt[F_ARCH] or struct.unpack_from("<I", d, o)[0] != bp["check"][0] or struct.unpack_from("<I", d, o + 23 * 28)[0] != bp["check"][1]:
        return bytes(d)
    for k, c in enumerate(t["char_list"]):
        v = char_vals(seed, opt, c)
        if not v:
            continue
        for b in range(7):
            x = bar_lookup(bp, b, v)
            if x is not None:
                struct.pack_into("<I", d, o + 28 * k + 4 * b, x)
    return bytes(d)


def char_vals(seed, opt, c):
    """rando.c rando_char_vals: the raw stats (per arch_offs entry) character c gets, or None (its own)."""
    if not opt[F_ARCH]:
        return None
    if opt[F_ARCH] == 2:
        return stat_mix(seed, c)
    a = arch_pick(seed, c)
    return tables()["arch_types"][a][2] if a >= 0 else None


def stat_mix(seed, c):
    """Stat archetypes "Random per stat" (rando.c rando_stat_mix): per arch_offs entry the raw value character c
    gets, each stat one of the archetypes' distinct values; a set-1 field follows its set-0 pick. None: not playable."""
    t = tables()
    types, offs = t["arch_types"], t["arch_offs"]
    if c >= 24 or t["arch_own"][c] == 0xFF or not types:
        return None
    rng, out = Rng(seed, F_ARCH, 0x100 + c), []
    for i, (o, _) in enumerate(offs):
        if i and o == offs[i - 1][0] + 0x98:
            v = next((vals[i] for _, _, vals in types if vals[i - 1] == out[-1]), types[0][2][i])
        else:
            d = list(dict.fromkeys(vals[i] for _, _, vals in types))
            v = d[rng.below(len(d))]
        out.append(v)
    return out


def trick_ids(seed, c):
    """rando.c bin_tricks: the 16 ids (X 1-4, Y 1-4; forward, backward each) of character c."""
    x, y = tables()["trick_pools"]   # (user: each button's own)
    r = Rng(seed, F_TRICKS, c)
    return [x[r.below(len(x))] if k < 8 else y[r.below(len(y))] for k in range(16)]


def grind_sets(seed, c):
    """rando.c bin_tricks: item 3's 6 words, a grind trick set 0-5 per stance: button 2's first, button 3's first, the grind's start."""
    r = Rng(seed, F_TRICKS, 0x100 + c)
    return [r.below(6) for _ in range(6)]


def trick_name(i):
    from xbe import Xbe
    x = Xbe(os.path.join(ROOT, "extracted", "default.xbe"))
    k = struct.unpack_from("<i", x.data, x.va2off(0x214f40) + 4 * i)[0]
    p = struct.unpack_from("<I", x.data, x.va2off(TRICK_NAMES) + 4 * k)[0]
    o = x.va2off(p)
    return x.data[o:x.data.index(b"\0", o)].decode("latin-1")


def bin_apply(seed, opt, buf, c):
    t = tables()
    d = bytearray(buf)
    if c < 24 and opt[F_TRICKS] and d[:4] == b"MULT" and struct.unpack_from("<I", d, 4)[0] == 4:
        import tricks
        ids = trick_ids(seed, c)
        struct.pack_into("<16I", d, tricks.tables(d) + 0x40 + 8 * 32, *ids)
        bank, idx, drops = trick_bank()   # (rando.c bin_trick_motions)
        m = tricks.motions(d)
        for i, (k, s) in enumerate(zip(ids, TRICK_SLOTS)):
            o, sz = m[s]
            e = idx[(k - 23) * 2 + (i & 1)]
            n = TRICK_SHORT if sz < TRICK_FULL else TRICK_FULL
            d[o:o + n] = bank[e * TRICK_FULL:e * TRICK_FULL + n]
            if n == TRICK_SHORT and drops[e] != 255:
                b = o + 8 + 16 * drops[e]
                struct.pack_into("<I", d, b, struct.unpack_from("<I", d, b)[0] & ~0x10)
                struct.pack_into("<I", d, b + 8, 0)
        struct.pack_into("<6I", d, tricks.tables(d), *grind_sets(seed, c))
    if not opt[F_ARCH] or c >= 24 or not t["arch_block"][c]:
        return bytes(d)
    b = t["arch_block"][c]
    if struct.unpack_from("<I", d, b + t["arch_offs"][0][0])[0] != t["arch_check"][c]:
        return bytes(d)
    vals = char_vals(seed, opt, c)
    if vals:
        for (o, _), v in zip(t["arch_offs"], vals):
            struct.pack_into("<I", d, b + o, v)
    return bytes(d)
