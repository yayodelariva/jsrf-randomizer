"""Build time: the stat archetypes and the trick pools."""
import os
import struct

from rando.settings import ROOT


def arch_prep(t):
    """The archetypes (randomizer.archetypes: characters with identical stats), their values at
    the stats block's offsets, each character's archetype and block."""
    import chars
    from randomizer import arch_stats, archetypes
    st = arch_stats()
    offs, types = [], []
    for k, (o, typ, both, _) in sorted(st.items()):
        for s_ in ((0, 1) if both else (0,)):
            offs.append((o + chars.SET * s_, typ))
    for name, members, stats in archetypes():
        vals = []
        for k, (o, typ, both, _) in sorted(st.items()):
            for v in stats[k]:
                vals.append(struct.unpack("<I", struct.pack("<" + typ, v))[0])
        files_ = {f.lower(): n for f, n in chars.IDS}
        types.append((" / ".join(files_[f.lower()] for f in members), members, vals))
    assert len(offs) <= 96 and len(types) <= 16
    own, block, check = [0xFF] * 24, [0] * 24, [0] * 24
    files = {f.lower(): i for i, (f, _) in enumerate(chars.IDS)}
    for a, (name, members, vals) in enumerate(types):
        for f in members:
            i = files[f.lower()]
            data, off = chars.read(f)
            own[i], block[i] = a, off
            check[i] = struct.unpack_from("<I", data, off + offs[0][0])[0]
    t["arch_offs"], t["arch_types"], t["arch_own"], t["arch_block"], t["arch_check"] = offs, types, own, block, check


TRICK_NAMES = 0x21cb10   # (English air trick names: id - 23; 0x214f40 maps the id)


def trick_pools():
    """Every trick id a vanilla character has on X, and on Y (trick numbers 32-35, 36-39), sorted: an id some have on each
    is in both (user; 47, 89). rando.c rd_trick_pool: X then Y, rd_trick_nx X's."""
    import chars
    import tricks
    x, y = set(), set()
    for f, _ in chars.IDS:
        d = tricks.read(f)
        ids = struct.unpack_from("<16I", d, tricks.tables(d) + 0x40 + 8 * 32)
        x |= set(ids[:8])
        y |= set(ids[8:])
    return sorted(x), sorted(y)


TRICK_SLOTS = (129, 117, 130, 118, 131, 119, 132, 120, 121, 125, 122, 126, 123, 127, 124, 128)   # (rando.c trick_slot)
TRICK_FULL, TRICK_SHORT = 6664, 6376
TRICK_FIRST_Y = 60   # (ids 23-59 are mostly X tricks, 60-97 Y: a motion donor on that button first; Soda has 47 on Y, 89 on X)


def _trick_entry(d, o, sz):
    """A motion for RdTricks.bin: TRICK_FULL bytes; one with root rotation has its least-moving bone's rotation last. Returns
    (bytes, the bone a short slot drops, or 255)."""
    frames = struct.unpack_from("<H", d, o + 2)[0]
    table = [list(struct.unpack_from("<4I", d, o + 8 + 16 * j)) for j in range(20)]
    drop = 255
    if sz > TRICK_SHORT:
        def moved(j):   # (dropped, the bone stays at its bind pose: how far it ever is from it)
            return max(abs(v) for v in struct.unpack_from(f"<{frames * 3}h", d, o + table[j][2]))
        drop = min((j for j in range(2, 20) if table[j][0] & 0x10), key=moved)
    tracks = []
    for j, (fl, po, ro, so) in enumerate(table):
        tracks += [(off, j, f, n) for f, off, n in ((1, po, 12), (2, ro, 6), (3, so, 12)) if off]
    tracks.sort(key=lambda x: (x[1] == drop and x[2] == 2, x[0]))
    out = bytearray(d[o:o + 8 + 16 * 20])
    for off, j, f, n in tracks:
        struct.pack_into("<I", out, 8 + 16 * j + 4 * f, len(out))
        out += d[o + off:o + off + n * frames]
    assert len(out) == sz, (len(out), sz)
    return bytes(out) + bytes(TRICK_FULL - sz), drop


_TRICK_BANK = None


def trick_bank():
    """(RdTricks.bin's bytes, rd_trick_idx, rd_trick_drop): per (trick id, table word) a vanilla character's motion, from the first
    character with it in that word (Gouji and A.KU.MU last: their own skeletons); else the id's other word."""
    global _TRICK_BANK
    if _TRICK_BANK:
        return _TRICK_BANK
    import chars
    import tricks
    found = {}
    for own_button in (True, False):   # (a donor on the id's own button first: Soda's 47 and 89 sit on the other)
        for f, _ in sorted(chars.IDS, key=lambda x: x[0] in ("Gouji", "TypeB")):
            d = bytes(tricks.read(f))
            ids = struct.unpack_from("<16I", d, tricks.tables(d) + 0x40 + 8 * 32)
            m = tricks.motions(d)
            for i, (t, s) in enumerate(zip(ids, TRICK_SLOTS)):
                if not own_button or (i < 8) == (t < TRICK_FIRST_Y):
                    found.setdefault((t, i & 1), (d, *m[s]))
    bank, drops, idx = bytearray(), [], [255] * 150
    seen = {}
    for (t, w), (d, o, sz) in sorted(found.items()):
        data, drop = _trick_entry(d, o, sz)
        if data not in seen:
            seen[data] = len(drops)
            bank += data
            drops.append(drop)
        idx[(t - 23) * 2 + w] = seen[data]
    for t in range(23, 98):
        for w in (0, 1):
            k = (t - 23) * 2
            if idx[k + w] == 255:
                idx[k + w] = idx[k + 1 - w]
    assert 255 not in idx and len(drops) <= 150, len(drops)
    _TRICK_BANK = (bytes(bank), bytes(idx), bytes(drops) + bytes(150 - len(drops)))
    return _TRICK_BANK


def trick_bank_file():
    """{iso path: local file} of RdTricks.bin."""
    local = os.path.join(ROOT, "out", "RdTricks.bin")
    data = trick_bank()[0]
    if not os.path.exists(local) or open(local, "rb").read() != data:
        open(local, "wb").write(data)
    return {"Media/Player/RdTricks.bin": local}
