#!/usr/bin/env python3
"""Stage textures (docs/stage_textures.md): the textures inside the level chunk files
Media/Stage/Stg<ab>_<nn>.dat (and Media/StgObj/StgObj<ab>.dat), for a billboard texture option.

A texture = a 32-byte header at any byte offset (not aligned): u32 id (a hash, the id the models'
material lists use), 16 zero bytes, u32 width (square: width = height), u32 format (0x505 = DXT1,
0x506 = DXT3; 0x105 / 0x106 / 0x10005 / 0x10006 in the _t.dat / object files), u32 mip count;
then the mip chain (each level half the size, at least one 4 x 4 block) and 4 more bytes.

Usage:
  stage_tex.py list <stage>             every texture of the stage (file, offset, id, size, format)
  stage_tex.py sheet <stage> <out.png>  a numbered contact sheet of the stage's textures
  stage_tex.py sheets <dir>             a sheet per story stage (stageNN_<name>.png)
  stage_tex.py build <spec.json>        {"name": "BB1", "replace": [{"id": "25f52c82", "with": "59f70b23"}]}
      a test ISO: every copy of texture id gets the pixels of texture "with" (same width, format and mip
      count) in every stage / object file (QS XBE unless "quicksave": false)
  stage_tex.py variants <out_dir> [n]   the billboard variants (n per sheet, default VARIANTS) + a preview
  stage_tex.py catalog <out.png>        every variant of every sheet (out/rdbb), labelled with its levels and number
"""
import functools
import glob
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STAGE_DIR = os.path.join(ROOT, "extracted", "Media", "Stage")
OBJ_DIR = os.path.join(ROOT, "extracted", "Media", "StgObj")
P2 = (4, 8, 16, 32, 64, 128, 256, 512, 1024)


def textures(d):
    """(offset, (id, 0, 0, 0, 0, width, format, mips)) of every texture header in d."""
    out = []
    for m in re.finditer(rb"\x00{16}", d):
        o = m.start() - 4
        if o < 0 or o + 32 > len(d):
            continue
        w = struct.unpack_from("<8I", d, o)
        if w[1] == w[2] == w[3] == w[4] == 0 and w[5] in P2 and w[6] and w[6] < 0x100000 and w[7] < 16 \
                and w[0] > 0x10000:
            out.append((o, w))
    return out


def data_size(w):
    """The texture's pixel bytes (the mip chain; DXT1 4 bits a pixel, DXT3 8)."""
    bpp = 4 if w[6] & 0xff == 5 else 8
    return sum(max(w[5] >> i, 4) ** 2 * bpp // 8 for i in range(max(w[7], 1)))


def stage_files(st):
    """The stage's chunk files (not _t.dat) and its object file."""
    fs = sorted(f for f in glob.glob(os.path.join(STAGE_DIR, "*"))
                if os.path.basename(f).lower().startswith(f"stg{st:02d}_") and f.lower().endswith(".dat")
                and not f.lower().endswith("_t.dat"))
    return fs + [f for f in glob.glob(os.path.join(OBJ_DIR, "*")) if os.path.basename(f).lower() == f"stgobj{st:02d}.dat"]


def stage_textures(st):
    """The stage's textures, each id once: (file, offset, header)."""
    seen, out = set(), []
    for f in stage_files(st):
        d = open(f, "rb").read()
        for o, w in textures(d):
            if w[0] not in seen:
                seen.add(w[0])
                out.append((f, o, w))
    return out


def image(d, o, w):
    from PIL import Image
    n = w[5] * w[5] // 2 if w[6] & 0xff == 5 else w[5] * w[5]
    return Image.frombytes("RGBA", (w[5], w[5]), d[o + 32:o + 32 + n], "bcn", 1 if w[6] & 0xff == 5 else 2)


def sheet(st, out, cell=160, cols=10):
    from PIL import Image, ImageDraw
    tex = stage_textures(st)
    rows = (len(tex) + cols - 1) // cols
    img = Image.new("RGB", (cols * cell, rows * (cell + 12)), (40, 40, 40))
    dr = ImageDraw.Draw(img)
    cache = {}
    for k, (f, o, w) in enumerate(tex):
        d = cache.setdefault(f, open(f, "rb").read())
        x, y = (k % cols) * cell, (k // cols) * (cell + 12)
        img.paste(image(d, o, w).convert("RGB").resize((cell, cell)), (x, y + 12))
        dr.text((x + 2, y), f"{k} {w[0]:08x}", fill=(255, 255, 0))
    img.save(out)
    return tex


# ---- billboards (user, 2026-10-26: the wall-rideable billboards' ads shuffled) ----
# the 7 billboard sheets (DXT1 atlases, 512 x 512 but 40810e9e 256; the user's picks: stage 10 #34 = 11 / 12 / 13 / 33 the same sheet,
# 00 #28, 20 #22 = 22 #57, 34 #47, 30 #25, 54 #24 / #12): their ad slots (x0, y0, x1, y1) and which slots go in the pool (None = all; the
# developer placeholders "hl_02_wallkanban05/06" too, user)
BILLBOARDS = (
    (0x25f52c82, [(x0, y0, x1, y1) for y0, y1 in ((0, 116), (116, 232), (232, 344)) for x0, x1 in ((0, 168), (168, 336), (336, 509))]
     + [(0, 344, 168, 464), (168, 344, 336, 500), (336, 344, 509, 464)], None),
    (0x59f70b23, [(0, 0, 250, 168), (250, 0, 498, 168), (0, 168, 250, 338), (250, 168, 498, 338), (0, 338, 250, 509)], None),
    (0x334de2a1, [(0, 0, 253, 170), (253, 0, 498, 170), (0, 170, 253, 336), (253, 170, 498, 336), (0, 336, 253, 509),
                  (253, 336, 498, 509)], None),
    (0x3f2b1cf1, [(0, 0, 317, 253), (0, 253, 317, 509), ("split", (318, 0, 499, 253), (318, 253, 499, 509), 12)], None),
    # (99th Street, stage 30 #25: a neon atlas; its top four panels (user, 2026-10-30: the pink fist; 2026-10-31: + the
    # emblem board, the white board, the green kanji board; the fist is under a neon overlay in game, kept anyway)
    (0x4598c469, [(0, 7, 138, 101), (138, 7, 276, 101), (0, 101, 138, 195), (138, 101, 276, 195)], None),
    # (the Secondary Stadium, VS stage 54 #24, 256 x 256: the dinosaur poster, the Iguana album, the phones + frogs ad in
    # two pieces (no shared seam); #12: the 6 construction boards, also in the story's Expo Stadium 32 and 28 / 29; user)
    (0x40810e9e, [(0, 0, 170, 128), (0, 128, 170, 256), ("split", (170, 0, 250, 128), (170, 128, 250, 256), 0)], None),
    (0x49872b51, [(x0, y0, x0 + 248, y1) for y0, y1 in ((10, 176), (184, 342), (350, 508)) for x0 in (4, 260)], None))
# ("split", left, right, overlap): one wide ad in two pieces (user: the "319" ad's left half, the pencil, is the
# top of the right column, its right half the bottom; the halves share ~12 px at the seam)
# (per sheet; the seed picks one: rando.c rd_bb). As many as the pool's ads (user, 2026-10-30: "all levels a chance of any
# ad": with 16, 99th Street's one slot could show 14 of the 36), and variants() deals every ad to every sheet
VARIANTS = sum(len(slots) if real is None else len(real) for _, slots, real in BILLBOARDS)
BB_FILE = "Media/Stage/rdbb{:08x}_{:02d}.bin"   # (a variant's pixels: the mip chain, as the sheet's)


def to565(r, g, b):
    return (r * 31 + 127) // 255 << 11 | (g * 63 + 127) // 255 << 5 | (b * 31 + 127) // 255


def dxt1(img):
    """An opaque RGB image (w, h multiples of 4) -> DXT1 blocks in row order (4-colour blocks; the ends = the
    block's colour range per channel, each pixel the nearest of the 4)."""
    w, h = img.size
    px = img.load()
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            blk = [px[bx + k % 4, by + k // 4] for k in range(16)]
            lo = tuple(min(p[c] for p in blk) for c in range(3))
            hi = tuple(max(p[c] for p in blk) for c in range(3))
            c0, c1 = to565(*hi), to565(*lo)
            if c0 == c1:
                out += struct.pack("<HHI", c0, c1, 0)
                continue
            if c0 < c1:
                c0, c1, hi, lo = c1, c0, lo, hi
            e0 = ((c0 >> 11 & 31) * 255 // 31, (c0 >> 5 & 63) * 255 // 63, (c0 & 31) * 255 // 31)
            e1 = ((c1 >> 11 & 31) * 255 // 31, (c1 >> 5 & 63) * 255 // 63, (c1 & 31) * 255 // 31)
            pal = (e0, e1, tuple((2 * a + b) // 3 for a, b in zip(e0, e1)), tuple((a + 2 * b) // 3 for a, b in zip(e0, e1)))
            idx = 0
            for k, p in enumerate(blk):
                best, bi = 1 << 30, 0
                for i, q in enumerate(pal):
                    dd = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
                    if dd < best:
                        best, bi = dd, i
                idx |= bi << (2 * k)
            out += struct.pack("<HHI", c0, c1, idx)
    return bytes(out)


def mip_chain(img, mips):
    """The image's DXT1 mip chain (mips levels, each half the last, at least 4 x 4)."""
    from PIL import Image
    out, w = bytearray(), img.size[0]
    for i in range(max(mips, 1)):
        s = max(w >> i, 4)
        out += dxt1(img if s == w else img.resize((s, s), Image.BOX))
    return bytes(out)


def billboard_sheets():
    """{id: (header, the decoded RGB image)} of the 4 sheets."""
    out = {}
    for tid, _, _ in BILLBOARDS:
        src, w = find(tid)
        out[tid] = (w, image(src, 0, w).convert("RGB"))
    return out


def fit(img, w, h):
    """img cropped to w : h (centred) and resized to w x h."""
    from PIL import Image
    iw, ih = img.size
    if iw * h > ih * w:
        cw = ih * w // h
        img = img.crop(((iw - cw) // 2, 0, (iw - cw) // 2 + cw, ih))
    else:
        ch = iw * h // w
        img = img.crop((0, (ih - ch) // 2, iw, (ih - ch) // 2 + ch))
    return img.resize((w, h), Image.LANCZOS)


def slot_size(r):
    """A slot's (width, height): a split slot's = the whole ad's."""
    if r[0] == "split":
        (a0, b0, a1, b1), (c0, d0, c1, d1), ov = r[1:]
        return a1 - a0 + c1 - c0 - ov, b1 - b0
    return r[2] - r[0], r[3] - r[1]


def slot_crop(img, r):
    """The ad in slot r (a split slot's two pieces joined)."""
    from PIL import Image
    if r[0] != "split":
        return img.crop(r)
    left, right, ov = r[1:]
    w, h = slot_size(r)
    out = Image.new("RGB", (w, h))
    a, b = img.crop(left), img.crop(right)
    out.paste(b, (w - b.width, 0))
    out.paste(a, (0, 0))
    return out


def slot_paste(img, ad, r):
    """ad (the slot's size) into slot r (a split slot: its left / right parts into the two pieces)."""
    if r[0] != "split":
        img.paste(ad, r[:2])
        return
    left, right, ov = r[1:]
    w, h = ad.size
    img.paste(ad.crop((0, 0, left[2] - left[0], h)), left[:2])
    img.paste(ad.crop((w - (right[2] - right[0]), 0, w, h)), right[:2])


def pool_slots():
    """The ads' pool: (sheet id, slot) of every pooled slot, in BILLBOARDS order."""
    return [(tid, r) for tid, slots, real in BILLBOARDS for k, r in enumerate(slots) if real is None or k in real]


def deal(n=VARIANTS, seed=0x6b62):
    """{sheet id: n variants, each its slots' pool indices} (variants' ads; also the patcher's recipe, patch_kit)."""
    import random
    size = len(pool_slots())
    rng = random.Random(seed)
    out = {}
    for tid, slots, _ in BILLBOARDS:
        # (the ads dealt from shuffled decks of the whole pool, slot after slot, variant after variant: with n = the
        # pool's size every ad lands on this sheet len(slots) times; a variant never shows an ad twice (a clash at a
        # deck's seam swaps with a later card))
        stream = []
        while len(stream) < n * len(slots):
            stream += rng.sample(range(size), size)
        out[tid] = []
        for v in range(n):
            at = v * len(slots)
            for k in range(len(slots)):
                j = at + k
                while stream[j] in stream[at:at + k] and j + 1 < len(stream):
                    j += 1
                stream[at + k], stream[j] = stream[j], stream[at + k]
            out[tid].append(stream[at:at + len(slots)])
    return out


def variants(out_dir, n=VARIANTS, seed=0x6b62):
    """n variants per sheet: every slot a random ad of the pool (all sheets' real ads; a sheet doesn't repeat an
    ad while the pool lasts), the rest of the sheet as it was; written as BB_FILE (the pixels only). Returns
    {iso path: local file} and writes preview.png (every variant, small)."""
    from PIL import Image
    sheets = billboard_sheets()
    pool = [slot_crop(sheets[tid][1], r) for tid, r in pool_slots()]
    files, thumbs = {}, []
    os.makedirs(out_dir, exist_ok=True)
    dealt = deal(n, seed)
    for tid, slots, _ in BILLBOARDS:
        w, base = sheets[tid]
        size = data_size(w)
        for v in range(n):
            img = base.copy()
            for k, r in enumerate(slots):
                slot_paste(img, fit(pool[dealt[tid][v][k]], *slot_size(r)), r)
            data = mip_chain(img, w[7])
            assert len(data) == size, (hex(tid), len(data), size)
            local = os.path.join(out_dir, os.path.basename(BB_FILE.format(tid, v)))
            open(local, "wb").write(data)
            files[BB_FILE.format(tid, v)] = local
            thumbs.append(img.resize((128, 128)))
    sheet = Image.new("RGB", (n * 128, len(BILLBOARDS) * 128))
    for k, t in enumerate(thumbs):
        sheet.paste(t, ((k % n) * 128, (k // n) * 128))
    sheet.save(os.path.join(out_dir, "preview.png"))
    return files


BB_AREAS = {0x25f52c82: "Shibuya Terminal, Chuo Street, Dogenzaka Hill, Hikage Street, Highway Zero",
            0x59f70b23: "The Garage", 0x334de2a1: "Rokkaku-dai Heights, Kibogaoka Hill",
            0x3f2b1cf1: "The Skyscraper District and Pharaoh Park", 0x4598c469: "99th Street",
            0x40810e9e: "The Secondary Stadium (VS)",
            0x49872b51: "The Future Site of Rokkaku Expo Stadium, the Secondary Stadium (VS)"}


def catalog(out, var_dir=os.path.join(ROOT, "out", "rdbb"), cell=384, cols=4):
    """One PNG of every sheet's variants (the spoiler's numbers), each sheet headed with its levels."""
    from PIL import Image, ImageDraw, ImageFont
    big, mid, small = (ImageFont.truetype(f, z) for f, z in (("DejaVuSans-Bold.ttf", 32), ("DejaVuSans.ttf", 26),
                                                               ("DejaVuSans.ttf", 22)))
    lab, head = 30, 90
    rows = (VARIANTS + cols - 1) // cols
    sec = head + rows * (cell + lab) + 10
    w_ = cols * cell + (cols + 1) * 12
    img = Image.new("RGB", (w_, len(BILLBOARDS) * sec + 20), (24, 24, 28))
    dr = ImageDraw.Draw(img)
    for si, (tid, _, _) in enumerate(BILLBOARDS):
        src, w = find(tid)
        y0 = si * sec + 10
        dr.text((12, y0), f"Sheet {si + 1} ({tid:08x})", fill=(255, 220, 80), font=big)
        dr.text((12, y0 + 42), BB_AREAS[tid], fill=(255, 240, 180), font=mid)
        for v in range(VARIANTS):
            data = open(os.path.join(var_dir, os.path.basename(BB_FILE.format(tid, v))), "rb").read()
            x, y = 12 + (v % cols) * (cell + 12), y0 + head + (v // cols) * (cell + lab)
            dr.text((x, y - 2), f"variant {v}", fill=(200, 200, 200), font=small)
            img.paste(image(src[:32] + data, 0, w).convert("RGB").resize((cell, cell)), (x, y + lab - 4))
    img.save(out)


@functools.lru_cache(maxsize=None)
def billboard_sites():
    """Every copy of a billboard sheet in the stage chunk files: (stage ab, chunk nn, offset, sheet index)."""
    ids = [tid for tid, _, _ in BILLBOARDS]
    out = []
    for f in sorted(glob.glob(os.path.join(STAGE_DIR, "*.dat")) + glob.glob(os.path.join(STAGE_DIR, "Custom", "*.dat"))):
        m = re.match(r"stg(\d\d)_(\d\d)\.dat$", os.path.basename(f).lower())
        if not m:
            continue
        d = open(f, "rb").read()
        for o, w in textures(d):
            if w[0] in ids:
                out.append((int(m.group(1)), int(m.group(2)), o, ids.index(w[0]), w[5]))
    for f in sorted(glob.glob(os.path.join(OBJ_DIR, "*.dat"))):   # (the stage objects' StgObj<a><b>.dat: stage 100 + ab, chunk 0xFE;
        m = re.match(r"stgobj(\d\d)\.dat$", os.path.basename(f).lower())   #  rando.c rando_stage_obj: 99th Street's fist sign, StgObj43)
        if not m:
            continue
        d = open(f, "rb").read()
        for o, w in textures(d):
            if w[0] in ids:
                out.append((100 + int(m.group(1)), 0xFE, o, ids.index(w[0]), w[5]))
    width = {tid: find(tid)[1][5] for tid in ids}   # (a variant fits only a copy of the base's size: StgObj43's fist sheet
    return [x[:4] for x in out if x[4] == width[ids[x[3]]]]   #  is 256 (IG68), its 512 variant would overrun it)


def all_files():
    """Every file that can hold stage textures (the stages, Custom, StgObj)."""
    return sorted(glob.glob(os.path.join(STAGE_DIR, "*.dat")) + glob.glob(os.path.join(STAGE_DIR, "Custom", "*.dat"))
                  + glob.glob(os.path.join(OBJ_DIR, "*.dat")))


# the copy a sheet's variants are made from when its copies differ (4598c469: Custom stg09_07's fist is red, 99th
# Street's own stg30_05 pink; user IG68)
BB_BASE = {0x4598c469: "stg30_05.dat"}


@functools.lru_cache(maxsize=None)   # (each call scans every stage file; rando_ingame.fill asks for these once per table)
def find(tid):
    """The first copy of texture tid (BB_BASE's file first): (bytes of its header + pixels, header)."""
    files = all_files()
    if tid in BB_BASE:
        files = sorted(files, key=lambda f: os.path.basename(f).lower() != BB_BASE[tid])
    for f in files:
        d = open(f, "rb").read()
        for o, w in textures(d):
            if w[0] == tid:
                return d[o:o + 32 + data_size(w)], w
    raise KeyError(f"no texture {tid:08x}")


def build(spec_path):
    import json
    from exits import make_iso
    spec = json.load(open(spec_path))
    name = spec["name"]
    out_dir = os.path.join(ROOT, "out", "layouts", name)
    os.makedirs(out_dir, exist_ok=True)
    reps = []
    for r in spec["replace"]:
        src, sw = find(int(r["with"], 16))
        reps.append((int(r["id"], 16), src, sw))
    extra = {}
    for f in all_files():
        d = bytearray(open(f, "rb").read())
        n = 0
        for o, w in textures(d):
            for tid, src, sw in reps:
                if w[0] == tid:
                    assert w[5:8] == sw[5:8], (f, hex(tid), w, sw)
                    d[o + 32:o + 32 + data_size(w)] = src[32:]
                    n += 1
        if n:
            rel = os.path.relpath(f, os.path.join(ROOT, "extracted")).replace(os.sep, "/")
            local = os.path.join(out_dir, os.path.basename(f))
            open(local, "wb").write(d)
            extra[rel] = local
            print(f"{rel}: {n} replaced")
    make_iso(name, dict(spec, extra_files=extra), {}, out_dir)


def main(argv):
    if len(argv) >= 3 and argv[1] == "list":
        for k, (f, o, w) in enumerate(stage_textures(int(argv[2]))):
            print(f"{k:3d} {os.path.basename(f):14s} {o:#9x} {w[0]:08x} {w[5]:4d} {w[6]:#x} mips {w[7]}")
    elif len(argv) >= 4 and argv[1] == "sheet":
        print(len(sheet(int(argv[2]), argv[3])), "textures")
    elif len(argv) >= 3 and argv[1] == "sheets":
        from level_doc import STAGES
        os.makedirs(argv[2], exist_ok=True)
        for st, (_, name) in sorted(STAGES.items()):
            if stage_files(st):
                n = len(sheet(st, os.path.join(argv[2], f"stage{st:02d}_{name.replace(' ', '_')}.png")))
                print(st, name, n)
    elif len(argv) >= 3 and argv[1] == "variants":
        f = variants(argv[2], int(argv[3]) if len(argv) > 3 else VARIANTS)
        print(len(f), "files;", len(billboard_sites()), "sites")
    elif len(argv) >= 3 and argv[1] == "catalog":
        catalog(argv[2])
    elif len(argv) >= 3 and argv[1] == "build":
        build(argv[2])
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
