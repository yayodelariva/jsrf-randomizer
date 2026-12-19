#!/usr/bin/env python3
"""A mod as a patch on the tester's own game: no game files shipped (user, 2026-11-09).

  patch_kit.py make  <vanilla.iso> <mod.iso> <out.jsrfpatch> [title]
  patch_kit.py apply <patch> <game: iso or extracted folder> <out_dir>
  patch_kit.py stats <patch>
  patch_kit.py exe   <jsrfpatch.exe> <patch> [<patch>...] <out.exe>   the patcher with the patch(es) inside (what
      testers get; one patch per game version, titled "<build> [USA]", "<build> [Europe]": the patcher picks by default.xbe)

The patcher: tools/patcher/jsrfpatch.c (x86_64-w64-mingw32-gcc -O2 -s -static -o jsrfpatch.exe jsrfpatch.c: -s strips ~640 KB of debug info; natively
with gcc ... -lm for tests).

The patch lists the vanilla files it reads (path, size, CRC32) and every file of the
mod's game folder as a recipe: COPY (bytes of a vanilla file) and LIT (bytes of the
mod's own). An unchanged file is one COPY of itself. "make" prints, per file, how
many LIT bytes it needed: LIT bytes are what the patch ships, so a big LIT count in
a file made from game data (a re-encoded texture) is game data in the patch.

Format (little endian):
  "JSRFPK03", u16 title length, title
  u32 n sources; each: u16 path length, path, u32 size, u32 crc32, u32 n pieces (0 but for default.xbe), then if n:
      u32 piece size, n x u32 crc32 (the vanilla file in pieces: a tester's default.xbe that differs in a few pieces
      only, e.g. media patched or re-signed by the tool that made their ISO, is used as it is, their bytes kept there;
      user 2026-11-19)
  billboards (stage_tex.variants, made by the patcher from the tester's own sheets: their pixels are the game's ads,
  resized and re-encoded, so no COPY can make them; user 2026-11-09):
      u8 n sheets; each: u32 source, u32 offset (its 32-byte header in that file), u16 width, u8 mips,
          u8 n slots; each slot: u8 0 + u16 x0 y0 x1 y1, or u8 1 (split) + u16 x0 y0 x1 y1 (left), x0 y0 x1 y1 (right), overlap
      u16 n pool ads; each: u8 sheet, u8 slot
  u32 n outputs; each: u16 path length, path, u32 size, u32 crc32, u32 n ops; ops:
      u8 0 (COPY), u32 source, u32 offset, u32 length
      u8 1 (LIT),  u32 length, bytes
      u8 2 (BILLBOARD), u8 sheet, then per slot of the sheet u16 pool ad: the sheet's mip chain with those ads
Paths use "/" and are matched case-insensitively (an extracted folder may differ in case).
The patcher (tools/patcher/jsrfpatch.c) reads the same format, and "JSRFPK02" (before 2026-11-19: no pieces).
"""
import os
import struct
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xiso

MAGIC = b"JSRFPK03"
MAGICS = (b"JSRFPK02", MAGIC)
PIECE = 256              # (default.xbe's pieces: 8,913 for USA, 36 KB of CRCs)
PIECES_OFF = 64          # (at most this many pieces may differ, and at most 1 in 100: more is another build)


def pieces(data):
    return [zlib.crc32(data[o:o + PIECE]) for o in range(0, len(data), PIECE)]


def pieces_off(data, want):
    """The pieces of data that differ from the vanilla file's (want: its piece CRCs), None if the size is wrong."""
    got = pieces(data)
    return None if len(got) != len(want) else [i for i, (a, b) in enumerate(zip(got, want)) if a != b]


def pieces_ok(off, n):
    return off is not None and len(off) <= PIECES_OFF and len(off) * 100 <= n
K_LOCAL, S_LOCAL = 16, 4     # (the same path's vanilla file: 16-byte blocks every 4 bytes: matches >= 19 bytes)
K_POOL, S_POOL = 32, 32      # (every pool file: matches >= 63 bytes)
POOL_SKIP = ("media/z_adx/",)   # (the music: 1.5 GB, no mod file is made from it)
MIN_COPY = 12                # (a COPY op is 13 bytes: shorter matches go as LIT)


def iso_files(path):
    """{path: (start sector, size)} and the partition base of an ISO."""
    with open(path, "rb") as f:
        base, items = xiso.entries(f)
    return base, {p: (s, l) for p, s, l, d in items if not d}


def read_iso(f, base, start, length):
    f.seek(base + start * xiso.SECTOR)
    return f.read(length)


def common_len(a, ao, b, bo, limit):
    """The length of the common prefix of a[ao:] and b[bo:], at most limit (slices compared in C)."""
    n = 0
    step = 4096
    while n < limit:
        k = min(step, limit - n)
        if a[ao + n:ao + n + k] == b[bo + n:bo + n + k]:
            n += k
            step *= 2
            continue
        if k == 1:
            break
        step = max(1, k // 2)
    return n


def common_back(a, ao, b, bo, limit):
    """How many bytes before a[ao] and b[bo] match, at most limit."""
    n = 0
    while n < limit and a[ao - n - 1] == b[bo - n - 1]:
        n += 1
    return n


def index(data, k, s, sid, into):
    for o in range(0, len(data) - k + 1, s):
        into.setdefault(hash(data[o:o + k]), (sid << 32) | o)


def diff(target, local_sid, sources, pool):
    """The ops of target: copies from the same path's vanilla file first, then from the pool."""
    local = {}
    if local_sid is not None:
        index(sources[local_sid], K_LOCAL, S_LOCAL, local_sid, local)
    ops = []
    lit_from = 0
    p = 0
    n = len(target)
    mask = (1 << 32) - 1
    while p < n:
        best = None
        if p + K_LOCAL <= n:
            for table, k in ((local, K_LOCAL), (pool, K_POOL)):
                if p + k > n:
                    continue
                v = table.get(hash(target[p:p + k]))
                if v is None:
                    continue
                sid, so = v >> 32, v & mask
                src = sources[sid]
                if src[so:so + k] != target[p:p + k]:
                    continue
                ln = k + common_len(src, so + k, target, p + k, min(len(src) - so - k, n - p - k))
                back = common_back(src, so, target, p, min(so, p - lit_from))
                if best is None or ln + back > best[3] + best[2]:
                    best = (sid, so, back, ln)
                if table is local and ln >= 4096:
                    break
        if best is None or best[2] + best[3] < MIN_COPY:
            p += 1
            continue
        sid, so, back, ln = best
        if p - back > lit_from:
            ops.append((1, target[lit_from:p - back]))
        if ops and ops[-1][0] == 0 and ops[-1][1] == sid and ops[-1][2] + ops[-1][3] == so - back:
            ops[-1] = (0, sid, ops[-1][2], ops[-1][3] + back + ln)
        else:
            ops.append((0, sid, so - back, back + ln))
        p += ln
        lit_from = p
    if lit_from < n:
        ops.append((1, target[lit_from:]))
    return ops


def billboards(names, sources, vf, vbase, van):
    """([(source, offset, width, mips, slots)] per sheet, [(sheet, slot)] pool), each sheet found by its bytes in the
    vanilla files (stage_tex.find may read a custom stage first); None when stage_tex can't run (no extracted game)."""
    try:
        import stage_tex
        stage_tex.find(stage_tex.BILLBOARDS[0][0])
    except Exception as e:
        print(f"billboards: stage_tex unavailable ({e})")
        return None
    sheets = []
    for tid, slots, _ in stage_tex.BILLBOARDS:
        want, w = stage_tex.find(tid)
        hit = None
        for sid, p in enumerate(names):
            if not p.lower().startswith(("media/stage/", "media/stgobj/")):
                continue
            d = sources[sid] if sources[sid] is not None else read_iso(vf, vbase, *van[p])
            o = d.find(want)
            if o >= 0:
                hit = (sid, o)
                break
        if hit is None:
            raise SystemExit(f"billboard sheet {tid:08x}: its bytes are in no vanilla file")
        assert w[6] & 0xff == 5, "DXT1 sheets only"
        sheets.append((hit[0], hit[1], w[5], w[7], slots))
    index = {(tid, repr(r)): (si, k) for si, (tid, slots, _) in enumerate(stage_tex.BILLBOARDS) for k, r in enumerate(slots)}
    pool = [index[(tid, repr(r))] for tid, r in stage_tex.pool_slots()]
    return sheets, pool


def gen_table(bb, remap):
    if not bb:
        return b"\0" + struct.pack("<H", 0)
    sheets, pool = bb
    out = bytearray(struct.pack("<B", len(sheets)))
    for sid, off, width, mips, slots in sheets:
        out += struct.pack("<IIHBB", remap[sid], off, width, mips, len(slots))
        for r in slots:
            if r[0] == "split":
                out += struct.pack("<B9H", 1, *r[1], *r[2], r[3])
            else:
                out += struct.pack("<B4H", 0, *r)
    out += struct.pack("<H", len(pool))
    for si, k in pool:
        out += struct.pack("<BB", si, k)
    return bytes(out)


def pstr(s):
    b = s.encode("latin-1")
    return struct.pack("<H", len(b)) + b


def make(van_iso, mod_iso, out, title=""):
    t0 = time.time()
    vbase, van = iso_files(van_iso)
    mbase, mod = iso_files(mod_iso)
    vf, mf = open(van_iso, "rb"), open(mod_iso, "rb")
    vlow = {p.lower(): p for p in van}
    names = sorted(van)
    sid_of = {p: i for i, p in enumerate(names)}
    sources = [None] * len(names)
    pool = {}
    for p in names:   # (the pool: every vanilla file but the music, loaded and indexed)
        if p.lower().startswith(POOL_SKIP):
            continue
        sources[sid_of[p]] = read_iso(vf, vbase, *van[p])
        index(sources[sid_of[p]], K_POOL, S_POOL, sid_of[p], pool)
    print(f"pool: {sum(len(s) for s in sources if s) / 1e6:.0f} MB, {len(pool)} blocks ({time.time() - t0:.0f} s)")
    outs, used, report = [], set(), []
    bb = billboards(names, sources, vf, vbase, van)
    bb_files = {}
    if bb:
        import stage_tex
        dealt = stage_tex.deal()
        for si, (tid, slots, _) in enumerate(stage_tex.BILLBOARDS):
            for v, picks in enumerate(dealt[tid]):
                bb_files[stage_tex.BB_FILE.format(tid, v).lower()] = (si, picks)
        used.update(sh[0] for sh in bb[0])
    for p in sorted(mod):
        if p.lower().startswith("media/z_adx/bgm/") and p.lower() not in vlow:   # (Expanded music: the user's setlists are
            print(f"left out (Expanded music, installed separately): {p}")      # installed separately, never in the exe; user 2026-11-17)
            continue
        data = read_iso(mf, mbase, *mod[p])
        if p.lower() in bb_files:
            outs.append((p, data, [(2,) + bb_files[p.lower()]]))
            continue
        vp = vlow.get(p.lower())
        if vp is not None and van[vp][1] == len(data):
            if sources[sid_of[vp]] is None:
                sources[sid_of[vp]] = read_iso(vf, vbase, *van[vp])
            if sources[sid_of[vp]] == data:
                outs.append((p, data, [(0, sid_of[vp], 0, len(data))]))
                used.add(sid_of[vp])
                if p.lower().startswith(POOL_SKIP):
                    sources[sid_of[vp]] = None
                continue
        ops = diff(data, sid_of[vp] if vp is not None and sources[sid_of[vp]] is not None else None, sources, pool)
        used.update(o[1] for o in ops if o[0] == 0)
        lit = sum(len(o[1]) for o in ops if o[0] == 1)
        report.append((p, len(data), lit, vp is None))
        outs.append((p, data, ops))
    used = sorted(used)
    remap = {s: i for i, s in enumerate(used)}
    blob = bytearray(MAGIC + pstr(title) + struct.pack("<I", len(used)))
    for s in used:
        p = names[s]
        d = sources[s] if sources[s] is not None else read_iso(vf, vbase, *van[p])
        blob += pstr(p) + struct.pack("<II", van[p][1], zlib.crc32(d))
        pc = pieces(d) if p.lower() == "default.xbe" else []
        blob += struct.pack("<I", len(pc)) + (struct.pack(f"<I{len(pc)}I", PIECE, *pc) if pc else b"")
    blob += gen_table(bb, remap)
    blob += struct.pack("<I", len(outs))
    for p, data, ops in outs:
        blob += pstr(p) + struct.pack("<III", len(data), zlib.crc32(data), len(ops))
        for o in ops:
            if o[0] == 0:
                blob += struct.pack("<BIII", 0, remap[o[1]], o[2], o[3])
            elif o[0] == 2:
                blob += struct.pack(f"<BB{len(o[2])}H", 2, o[1], *o[2])
            else:
                blob += struct.pack("<BI", 1, len(o[1])) + o[1]
    open(out, "wb").write(blob)
    report.sort(key=lambda r: -r[2])
    total = sum(r[2] for r in report)
    print(f"billboards: {len(bb_files)} variants made by the patcher" if bb else "billboards: none")
    print(f"{len(outs)} files, {len(report)} changed or new; LIT bytes {total} ({total / 1e6:.2f} MB); patch {len(blob) / 1e6:.2f} MB"
          f" ({time.time() - t0:.0f} s)")
    print("most LIT bytes (path, size, LIT, new?):")
    for p, size, lit, new in report[:40]:
        print(f"  {lit:>9} / {size:>9}  {'new ' if new else '    '}{p}")
    return report


def read_patch(path):
    d = open(path, "rb").read()
    assert d[:8] in MAGICS, "not a JSRF patch"
    v3 = d[:8] == MAGIC
    o = 8

    def s():
        nonlocal o
        (n,) = struct.unpack_from("<H", d, o)
        o += 2 + n
        return d[o - n:o].decode("latin-1")
    title = s()
    (ns,) = struct.unpack_from("<I", d, o)
    o += 4
    srcs = []
    for _ in range(ns):
        p = s()
        size, crc = struct.unpack_from("<II", d, o)
        o += 8
        pc = []
        if v3:
            (n,) = struct.unpack_from("<I", d, o)
            o += 4
            if n:
                (psize,) = struct.unpack_from("<I", d, o)
                assert psize == PIECE, "piece size"
                pc = list(struct.unpack_from(f"<{n}I", d, o + 4))
                o += 4 + 4 * n
        srcs.append((p, size, crc, pc))
    sheets = []
    ns_ = d[o]
    o += 1
    for _ in range(ns_):
        sid, off, width, mips, nsl = struct.unpack_from("<IIHBB", d, o)
        o += 12
        slots = []
        for _ in range(nsl):
            if d[o] == 1:
                v = struct.unpack_from("<9H", d, o + 1)
                slots.append(("split", v[0:4], v[4:8], v[8]))
                o += 19
            else:
                slots.append(struct.unpack_from("<4H", d, o + 1))
                o += 9
        sheets.append((sid, off, width, mips, slots))
    (npool,) = struct.unpack_from("<H", d, o)
    o += 2
    pool = [tuple(d[o + 2 * i:o + 2 * i + 2]) for i in range(npool)]
    o += 2 * npool
    (no,) = struct.unpack_from("<I", d, o)
    o += 4
    outs = []
    for _ in range(no):
        p = s()
        size, crc, nops = struct.unpack_from("<III", d, o)
        o += 12
        ops = []
        for _ in range(nops):
            if d[o] == 0:
                ops.append(struct.unpack_from("<BIII", d, o))
                o += 13
            elif d[o] == 2:
                si = d[o + 1]
                k = len(sheets[si][4])
                ops.append((2, si, list(struct.unpack_from(f"<{k}H", d, o + 2))))
                o += 2 + 2 * k
            else:
                (ln,) = struct.unpack_from("<I", d, o + 1)
                ops.append((1, d[o + 5:o + 5 + ln]))
                o += 5 + ln
        outs.append((p, size, crc, ops))
    return title, srcs, (sheets, pool), outs


def game_reader(game):
    """A function path -> bytes over an ISO or an extracted folder (paths case-insensitive)."""
    if os.path.isdir(game):
        found = {}
        for root, _, files in os.walk(game):
            for n in files:
                full = os.path.join(root, n)
                found[os.path.relpath(full, game).replace(os.sep, "/").lower()] = full
        return lambda p: open(found[p.lower()], "rb").read() if p.lower() in found else None
    f = open(game, "rb")
    base, files = iso_files(game)
    low = {p.lower(): v for p, v in files.items()}
    return lambda p: read_iso(f, base, *low[p.lower()]) if p.lower() in low else None


def apply(patch, game, out_dir):
    title, srcs, bb, outs = read_patch(patch)
    read = game_reader(game)
    data = []
    bad = []
    tolerant = set()
    for p, size, crc, pc in srcs:
        b = read(p)
        if b is not None and len(b) == size and zlib.crc32(b) != crc and pc:
            off = pieces_off(b, pc)
            if pieces_ok(off, len(pc)):   # (a few pieces of theirs: kept in the mod's file)
                print(f"{p}: {len(off)} of {len(pc)} pieces differ from vanilla, theirs kept: "
                      + ", ".join(f"{i * PIECE:x}" for i in off[:16]))
                tolerant.add(p.lower())
                data.append(b)
                continue
        if b is None or len(b) != size or zlib.crc32(b) != crc:
            bad.append(p)
        data.append(b)
    if bad:
        raise SystemExit(f"{len(bad)} game files missing or different (not a clean JSRF USA?), e.g. {bad[:5]}")
    made = {}
    for p, size, crc, ops in outs:
        b = bytearray()
        for o in ops:
            if o[0] == 2:
                b += billboard(bb, data, o[1], o[2], made)
            else:
                b += data[o[1]][o[2]:o[2] + o[3]] if o[0] == 0 else o[1]
        assert len(b) == size and (zlib.crc32(b) == crc or p.lower() in tolerant), p
        dest = os.path.join(out_dir, *p.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest, "wb").write(b)
    print(f"{title}: {len(outs)} files written to {out_dir}")


def billboard(bb, data, si, picks, made):
    """A variant's mip chain (the reference for jsrfpatch.c: stage_tex's own steps on the tester's sheets)."""
    import stage_tex
    sheets, pool = bb
    if "img" not in made:
        made["img"] = []
        for sid, off, width, mips, slots in sheets:
            w = struct.unpack_from("<8I", data[sid], off)
            made["img"].append(stage_tex.image(data[sid], off, w).convert("RGB"))
        made["ads"] = [stage_tex.slot_crop(made["img"][s], sheets[s][4][k]) for s, k in pool]
    sid, off, width, mips, slots = sheets[si]
    img = made["img"][si].copy()
    for k, r in enumerate(slots):
        stage_tex.slot_paste(img, stage_tex.fit(made["ads"][picks[k]], *stage_tex.slot_size(r)), r)
    return stage_tex.mip_chain(img, mips)


def stats(patch):
    title, srcs, bb, outs = read_patch(patch)
    lit = sum(len(o[1]) for _, _, _, ops in outs for o in ops if o[0] == 1)
    print(f"{title}: {len(srcs)} sources, {len(outs)} files, LIT {lit} bytes")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["make"] and len(a) in (4, 5):
        make(a[1], a[2], a[3], a[4] if len(a) == 5 else "")
    elif a[:1] == ["apply"] and len(a) == 4:
        apply(*a[1:])
    elif a[:1] == ["stats"] and len(a) == 2:
        stats(a[1])
    elif a[:1] == ["exe"] and len(a) >= 4:   # exe <patcher exe> <patch> [<patch>...] <out exe>: one file for the testers
        exe = open(a[1], "rb").read()
        patches = [open(p, "rb").read() for p in a[2:-1]]
        if len(patches) == 1:
            patch = patches[0]
        else:   # (a patch per game version: the patcher picks the one the tester's default.xbe matches)
            patch = b"JPKMULTI" + struct.pack("<I", len(patches)) + b"".join(struct.pack("<I", len(p)) + p for p in patches)
        raw = len(patch)   # (LZMA, user 2026-12-02 "make the patcher smaller": 52 MB -> ~3 MB; jsrfpatch.c lzma_unpack)
        import lzma
        patch = b"JPKLZMA1" + struct.pack("<Q", raw) + lzma.compress(patch, format=lzma.FORMAT_ALONE,
                                                                       preset=9 | lzma.PRESET_EXTREME)
        open(a[-1], "wb").write(exe + patch + struct.pack("<Q", len(exe)) + b"JPKEXE01")
        print(f"{a[-1]}: {(len(exe) + len(patch)) / 1e6:.2f} MB, {len(patches)} patch(es) ({raw / 1e6:.1f} MB unpacked)")
    else:
        sys.exit(__doc__)
