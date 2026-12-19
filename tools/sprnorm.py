#!/usr/bin/env python3
"""HUD sprite models added to Media/Disp/SprNorm*.dat (bank 10, type-1 resources; executable.md "The pause map").

The pause map's hint rows (rando.c rando_map_hint, PM2 / PM3) need icons the game doesn't have, made from its own:
  L_STICK (262): a copy of the R stick (model 256, "ROTATE MAP") whose cap's UVs are moved from the R key's letter
                 (model 257's area of atlas 0x3300db46) onto the L key's (model 258's), shrunk: the same stick with an L.
                 Drawn with the R stick's animation (the panel's +0x94 / +0x98): unanimated it lies on its side (PM2).
  WHITE / X / Y (263-265): copies of the R key's quad (257, drawn with the keys' animation +0x88 / +0x8c) over three
                 new 28 x 28 tiles painted into the atlas's free area (276-380, 236-276: transparent in all five
                 languages): round buttons (as on the controller model 147), a blue X and a yellow Y with the A / B
                 tiles' black bold italic letter, and a plain white one. (The game has only A / B tiles and tiny coloured
                 A B X Y letters; PM2's White = a white sphere 115 drew flat white, user pauseHints.png.)

The model block (the .dat's second top-level item, a NORM of chained 16-byte headers (data, next, size, 0), offsets
from the block) is the file's last item, so models are appended at the end: SprNorm / SprNorm1 hold 262 models (the
last two empty), SprNorm2-4 260: those get two empty entries first, so the new models have the same index in every
language. The loader (0x34d37..) builds its model array from the block's count. **SprNorm*.bin** (the companion
file) item 0 = a NORM of per-model texture lists (n, texture ids), 260 in every language: the loader (0x34cb8..) gives
model k list k's textures ([+0x8][k] -> the model's +0x60), read past the array's end for k >= 260 (PM3 crashed at
0x476cb in the X tile's draw, +0x60 = 0x01040001; PM2's 262 / 263 survived on luck). bin_edit pads it with empty
lists to 262 and gives the new models 256's / 257's list (the atlas 0x3300db46); item 1 (the motions, offsets from
its own block) moves down.

The guide arrows' level names (executable.md "Guide arrows"): arrow kind k < 23 draws text model 75 + k, 3D glyph
meshes (one part, 32-byte vertices (xyz, normal, one uv: every label one flat colour), a triangle list) right-aligned
at x ~34, baseline y -18.53 (one line) or -17.67 / -19.65 (two lines). SEWER_SIDE (v0.8, user 2026-12-06: the
sewer-side door of Rokkaku-dai Heights gets its own name on the arrow): kind 16, the second "Shibuya Terminal" that no
mission file uses (311 files), gets model 91 = "Rokkaku-dai Heights" (model 79's glyphs) over "(sewer-side)" (s e d i -
from model 79, w r from model 80, the brackets drawn in the font's angular style, slant 0.224). The model is appended
and header 91 repointed to it. The pause map's names (models 190 + kind: the same glyphs x 0.707, centred on x 0,
24-byte vertices without uv) get the same on model 206 (kind 16's, empty in vanilla). English only (SprNorm1-4);
SprNorm (Japanese) points 91 / 206 at its own Rokkaku-dai models 79 / 194.

Usage:
  sprnorm.py check          build the five files in out/sprnorm and print what changed
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
DISP = os.path.join(ROOT, "extracted", "Media", "Disp")
FILES = ("SprNorm", "SprNorm1", "SprNorm2", "SprNorm3", "SprNorm4")
R_STICK, R_KEY, L_KEY = 256, 257, 258
L_STICK, WHITE, X_BTN, Y_BTN, ARROW = 262, 263, 264, 265, 266
LAST = ARROW
STICK_SCALE = 0.8    # (the rows are 28 apart: the stick 25 -> 20 tall)
ATLAS = 0x3300db46
TILE = 28
TILES = {WHITE: (280, 240), X_BTN: (316, 240), Y_BTN: (352, 240),   # (atlas x, y: 4 x 4 blocks)
         ARROW: (340, 152)}   # (the down arrow over the sticks, PM3g; free in all 5 languages too)
# The keys' quad is 1.354 x 2.378 model units. PM3 (0.746, 0.97) drew 33 x 42 px (user betterHints.png, a 2x shot):
# x 1.27 too narrow, and taller than the L / R keys' 30 px: these half sizes = a 30 x 30 px square.
TILE_HALF = (0.675, 0.69)
TILE_COLS = {X_BTN: (24, 96, 232), Y_BTN: (250, 202, 0)}   # (RGB, the Xbox X blue / Y yellow)
SEWER_SIDE, ROKKAKU, TOKYO_UG = 91, 79, 80   # (arrow text models: kind 16's, kind 4's, kind 5's)
MAP_SEWER_SIDE, MAP_ROKKAKU, MAP_TOKYO_UG = 206, 194, 195   # (the pause map's names: 190 + kind; 206 is empty)
SLANT = 0.2239       # (the font's x per unit of y, read off model 79's i)
FONT = "/usr/share/fonts/truetype/freefont/FreeSansBoldOblique.ttf"


def block(d):
    """(block offset, [(header offset, data offset, size)]) of the model block."""
    e0 = struct.unpack_from("<4I", d, 16)
    b = struct.unpack_from("<4I", d, e0[1])[0]
    assert d[b:b + 4] == b"NORM", "model block"
    n = struct.unpack_from("<I", d, b + 4)[0]
    h, out = b + 16, []
    for _ in range(n):
        st, nx, sz, _ = struct.unpack_from("<4I", d, h)
        out.append((h, b + st, sz))
        h = b + nx
    return b, out


def model(d, ms, k):
    return bytes(d[ms[k][1]:ms[k][1] + ms[k][2]])


def part_vertices(m):
    """(vertex offset, count, size) of the model's only part."""
    assert struct.unpack_from("<I", m, 4)[0] == 1, "one part"
    vbo = struct.unpack_from("<i", m, 16)[0]
    vo, n, _fl, size = struct.unpack_from("<4i", m, vbo + 16)
    return vo + 16, n, size


def uv_box(m):
    vo, n, size = part_vertices(m)
    at = {20: 12, 32: 24}[size]
    uv = [struct.unpack_from("<2f", m, vo + i * size + at) for i in range(n)]
    return min(u for u, _ in uv), min(v for _, v in uv)


def l_stick(d, ms):
    """Model 256 with its UVs moved from the R key's letter to the L key's, shrunk."""
    m = bytearray(model(d, ms, R_STICK))
    (ru, rv), (lu, lv) = uv_box(model(d, ms, R_KEY)), uv_box(model(d, ms, L_KEY))
    assert abs(rv - lv) < 1e-4, (rv, lv)
    du = lu - ru
    vo, n, size = part_vertices(m)
    assert size == 32
    for i in range(n):
        u, v = struct.unpack_from("<2f", m, vo + i * size + 24)
        struct.pack_into("<2f", m, vo + i * size + 24, u + du, v)
        p = struct.unpack_from("<3f", m, vo + i * size)
        struct.pack_into("<3f", m, vo + i * size, *(c * STICK_SCALE for c in p))
    return bytes(m), du


def tile_model(d, ms, k):
    """The R key's quad, squared (TILE_HALF) and mapped onto tile k (+x = right = u max, -y = bottom = v max)."""
    m = bytearray(model(d, ms, R_KEY))
    vo, n, size = part_vertices(m)
    assert size == 32 and n == 4
    tx, ty = TILES[k]
    u0, u1, v0, v1 = (tx + 0.5) / 512, (tx + TILE - 0.5) / 512, (ty + 0.5) / 512, (ty + TILE - 0.5) / 512
    for i in range(n):
        o = vo + i * size
        x, y, z = struct.unpack_from("<3f", m, o)
        struct.pack_into("<2f", m, o, TILE_HALF[0] if x > 0 else -TILE_HALF[0], TILE_HALF[1] if y > 0 else -TILE_HALF[1])
        struct.pack_into("<2f", m, o + 24, u1 if x > 0 else u0, v1 if y < 0 else v0)
    return bytes(m)


def tile_image(k):
    """Tile k (RGBA, TILE x TILE): a round button (the controller model 147's buttons are round; user PM3c: "why are
    the x and y icons square?"), lit top left, a darker ring, transparent corners (the ring's colour under them: one
    DXT colour block holds both); X / Y with a black bold italic letter (the A / B tiles' letters), White plain."""
    from PIL import Image, ImageDraw, ImageFont
    if k == ARROW:   # (a white down arrow, a dark outline, transparent around: the corners' colour = the outline's)
        img = Image.new("RGBA", (TILE, TILE), (30, 30, 30, 0))
        dr = ImageDraw.Draw(img)
        shape = [(10, 2), (18, 2), (18, 13), (25, 13), (14, 25), (3, 13), (10, 13)]
        dr.polygon(shape, fill=(250, 250, 250, 255), outline=(30, 30, 30, 255), width=2)
        return img
    base = (252, 252, 252) if k == WHITE else TILE_COLS[k]
    ring = (110, 110, 110) if k == WHITE else tuple(int(v * 0.5) for v in base)
    img = Image.new("RGBA", (TILE, TILE), ring + (0,))
    px = img.load()
    c = (TILE - 1) / 2
    for y in range(TILE):
        for x in range(TILE):
            r = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            if r > c + 0.5:
                continue
            if r >= c - 1.5:
                px[x, y] = ring + (255,)
                continue
            f = 1.0 - 0.3 * (x + y) / (2 * (TILE - 1))
            px[x, y] = tuple(int(v * f) for v in base) + (255,)
    if k != WHITE:
        dr = ImageDraw.Draw(img)
        font = ImageFont.truetype(FONT, 18)
        ch = "X" if k == X_BTN else "Y"
        l, t_, r_, b = dr.textbbox((0, 0), ch, font=font)
        dr.text(((TILE - (r_ - l)) / 2 - l, (TILE - (b - t_)) / 2 - t_), ch, font=font, fill=(0, 0, 0, 255))
    return img


def dxt3(img):
    """RGBA (w, h multiples of 4) -> DXT3 blocks in row order: 4-bit alpha, then a DXT1 colour block."""
    import stage_tex
    w, h = img.size
    px = img.load()
    cols = stage_tex.dxt1(img.convert("RGB"))
    out, n = bytearray(), 0
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            a = 0
            for q in range(16):
                a |= (px[bx + q % 4, by + q // 4][3] * 15 + 127) // 255 << (4 * q)
            out += struct.pack("<Q", a) + cols[8 * n:8 * n + 8]
            n += 1
    return bytes(out)


def glyphs(m):
    """Model m's glyphs: [(x0, x1, y0, y1, vertices, triangles [(a, b, c)] on them)], line by line (top first), left to
    right by x0 (an i's dot is its own entry, after its stem)."""
    vo, n, _fl, size = struct.unpack_from("<4i", m, 0xd0)
    io, ni = struct.unpack_from("<2i", m, 0xe0)
    assert size in (24, 32) and ni % 3 == 0 and struct.unpack_from("<I", m, 0x90)[0] == ni // 3
    V = [m[vo + 16 + i * size:vo + 16 + (i + 1) * size] for i in range(n)]
    I = struct.unpack_from("<%dH" % ni, m, io + 16)
    par = list(range(n))

    def root(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for i in range(0, ni, 3):
        for x in I[i + 1:i + 3]:
            par[root(x)] = root(I[i])
    comp = {}
    for i in range(0, ni, 3):
        comp.setdefault(root(I[i]), []).append(I[i:i + 3])
    out = []
    for ts in comp.values():
        vs = sorted({x for t in ts for x in t})
        P = [struct.unpack_from("<2f", V[i]) for i in vs]
        at = {v: j for j, v in enumerate(vs)}
        out.append((min(p[0] for p in P), max(p[0] for p in P), min(p[1] for p in P), max(p[1] for p in P),
                    [V[i] for i in vs], [tuple(at[x] for x in t) for t in ts]))
    hs = sorted(g[3] - g[2] for g in out)
    gap = 0.6 * hs[len(hs) // 2]   # (lines: glyph centres more than 0.6 of a typical glyph's height apart)
    out.sort(key=lambda g: -(g[2] + g[3]))
    lines, line = [], [out[0]]
    for g in out[1:]:
        if (line[-1][2] + line[-1][3] - g[2] - g[3]) / 2 > gap:
            lines.append(line)
            line = []
        line.append(g)
    lines.append(line)
    return [g for ln in lines for g in sorted(ln, key=lambda g: g[0])]


def bracket(right, tail, k):
    """An angular bracket in the font's style (baseline 0, size k: 1 = the arrows'): the i's stem width, a chevron (the
    k's diagonals), descender to ascender; slanted. Vertices end with tail (z, normal, uv) of a glyph vertex."""
    t, w, c, lo, hi = 0.21 * k, 0.52 * k, 0.42 * k, -0.20 * k, 1.64 * k
    quads = [[(0, lo + c), (t, lo + c), (t, hi - c), (0, hi - c)],
             [(0, hi - c), (t, hi - c), (w, hi), (w - t, hi)],
             [(w - t, lo), (w, lo), (t, lo + c), (0, lo + c)]]
    V, T = [], []
    for q in quads:
        q = [(w - x if right else x, y) for x, y in q]
        q = [(x + SLANT * y, y) for x, y in q]
        area = sum(q[i][0] * q[(i + 1) % 4][1] - q[(i + 1) % 4][0] * q[i][1] for i in range(4))
        if area > 0:     # (the game's triangles turn clockwise)
            q = q[::-1]
        n = len(V)
        V += [struct.pack("<2f", x, y) + tail for x, y in q]
        T += [(n, n + 1, n + 2), (n, n + 2, n + 3)]
    xs = [struct.unpack_from("<f", v)[0] for v in V]
    return (min(xs), max(xs), lo, hi, V, T)


# (per set: one-line model, two-line model, their baselines (one line; two lines: 1st, 2nd), size, centred)
LABEL_SETS = {"arrow": (ROKKAKU, TOKYO_UG, -18.53, -17.67, -19.65, 1.0, False),
              "map": (MAP_ROKKAKU, MAP_TOKYO_UG, -0.54, 0.18, -1.20, 0.707, True)}


def sewer_label(d, ms, which="arrow"):
    """"Rokkaku-dai Heights" / "(sewer-side)" as a two-line label of set which (LABEL_SETS): line 1 = the one-line
    model's glyphs at the two-line labels' first baseline; line 2 right-aligned under it; the map's centred on x 0."""
    k79, k80, base79, base80a, base80b, k, centre = LABEL_SETS[which]
    rk, ug = model(d, ms, k79), model(d, ms, k80)
    g79, g80 = glyphs(rk), glyphs(ug)
    assert len(g79) == 20 and len(g80) == 32
    tail = g79[0][4][0][8:]
    assert len({v[8:12] for g in g79 + g80 for v in g[4]}) == 1, "one z"
    # (R o k k a k u - d a i . H e i . g h t s; T o k y o U n d e r g r o u n d / S e w ...)
    src = {"s": [(g79[19], base79)], "e": [(g79[13], base79)], "d": [(g79[8], base79)], "-": [(g79[7], base79)],
           "i": [(g79[10], base79), (g79[11], base79)], "w": [(g80[18], base80b)], "r": [(g80[9], base80a)],
           "(": [(bracket(False, tail, k), 0.0)], ")": [(bracket(True, tail, k), 0.0)]}
    verts, tris = [], []

    def put(g, dx, dy):
        n = len(verts)
        for v in g[4]:
            x, y = struct.unpack_from("<2f", v)
            verts.append(struct.pack("<2f", x + dx, y + dy) + v[8:])
        tris.extend(tuple(n + i for i in t) for t in g[5])
    for g in g79:
        put(g, 0.0, base80a - base79)
    right = max(g[1] for g in g79)
    line, x, prev = [], 0.0, ""   # (line 2: [(glyph, dx, dy)] from x 0, then right-aligned under line 1)
    for ch in "(sewer-side)":
        parts = src[ch]
        left = min(g[0] for g, _ in parts)
        if line:
            x += 0.0 if "-" in (ch, prev) else -0.12 * k
        line += [(g, x - left, -base) for g, base in parts]
        x += max(g[1] for g, _ in parts) - left
        prev = ch
    for g, dx, dy in line:
        put(g, dx + right - x, dy + base80b)
    assert len(verts) < 0x10000
    P = [struct.unpack_from("<2f", v) for v in verts]
    x0, x1 = min(p[0] for p in P), max(p[0] for p in P)
    if centre:
        verts = [struct.pack("<f", struct.unpack_from("<f", v)[0] - (x0 + x1) / 2) + v[4:] for v in verts]
        P = [struct.unpack_from("<2f", v) for v in verts]
        x0, x1 = min(p[0] for p in P), max(p[0] for p in P)
    y0, y1 = min(p[1] for p in P), max(p[1] for p in P)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = max(((p[0] - cx) ** 2 + (p[1] - cy) ** 2) ** 0.5 for p in P)
    size = len(verts[0])
    io = 0xe0 + size * len(verts)
    m = bytearray(ug[:0xf0])     # (the two-line model's header)
    if centre:                   # (the map's: the sphere's centre at +0x20, +0x30 zero)
        struct.pack_into("<4f", m, 0x20, cx, cy, 0.0, r)
    else:
        struct.pack_into("<4f", m, 0x20, 0.0, 0.0, 0.0, r)
        struct.pack_into("<2f", m, 0x30, cx, cy)
    struct.pack_into("<I", m, 0x90, len(tris))
    struct.pack_into("<i", m, 0xd4, len(verts))
    struct.pack_into("<2i", m, 0xe0, io, 3 * len(tris))
    m += b"".join(verts) + struct.pack("<%dH" % (3 * len(tris)), *[i for t in tris for i in t])
    m += b"\0" * (-len(m) % 16)
    assert len(glyphs(bytes(m))) == 20 + 11 + 2 * 3   # (line 1; s e w e r - s i (2) d e; two brackets of 3 quads)
    return bytes(m)


def paint(d):
    """The tiles painted into the atlas (in place); asserts their area was transparent."""
    import stage_tex
    (o, w), = [(o, w) for o, w in stage_tex.textures(bytes(d)) if w[0] == ATLAS]
    assert w[5] == 512 and w[6] & 0xff == 6, w
    atlas = stage_tex.image(bytes(d), o, w)
    for k, (tx, ty) in TILES.items():
        assert tx % 4 == 0 and ty % 4 == 0
        assert all(atlas.getpixel((tx + x, ty + y))[3] == 0 for x in range(TILE) for y in range(TILE)), k
        blocks = dxt3(tile_image(k))
        for j in range(TILE // 4):
            row = blocks[16 * (TILE // 4) * j:16 * (TILE // 4) * (j + 1)]
            at = o + 32 + 16 * ((ty // 4 + j) * 128 + tx // 4)
            d[at:at + len(row)] = row


def edit(d, english=True):
    """The file with the new models appended (L_STICK .. LAST) and model SEWER_SIDE repointed (sewer_label)."""
    d = bytearray(d)
    b, ms = block(d)
    assert ms[-1][1] + ms[-1][2] == len(d), "the model block is the file's end"
    paint(d)
    new = [b""] * (L_STICK - len(ms)) + [l_stick(d, ms)[0]] + [tile_model(d, ms, k) for k in range(WHITE, LAST + 1)]
    for data in new:
        assert len(data) % 16 == 0
        h = len(d)
        last_h = ms[-1][0]
        struct.pack_into("<I", d, last_h + 4, h - b)   # (the last header's next)
        d += struct.pack("<4I", h + 16 - b, h + 16 + len(data) - b, len(data), 0) + data
        ms.append((h, h + 16, len(data)))
    struct.pack_into("<I", d, b + 4, len(ms))
    for which, k, rk in (("arrow", SEWER_SIDE, ROKKAKU), ("map", MAP_SEWER_SIDE, MAP_ROKKAKU)):
        if english:    # (the label's data after the last model, its header pointed at it)
            lbl = sewer_label(d, ms, which)
            struct.pack_into("<I", d, ms[k][0], len(d) - b)
            struct.pack_into("<I", d, ms[k][0] + 8, len(lbl))
            d += lbl
        else:          # (Japanese: the level's own name)
            st, _nx, sz, _ = struct.unpack_from("<4I", d, ms[rk][0])
            struct.pack_into("<I", d, ms[k][0], st)
            struct.pack_into("<I", d, ms[k][0] + 8, sz)
    e0 = struct.unpack_from("<4I", d, 16)
    struct.pack_into("<4I", d, e0[1], b, len(d), len(d) - b, 0)   # (top entry 1: start, next, size)
    b2, ms2 = block(d)
    assert len(ms2) == LAST + 1 and [model(d, ms2, k) for k in range(L_STICK, LAST + 1)] == new[-(LAST - L_STICK + 1):]
    assert model(d, ms2, SEWER_SIDE) == (sewer_label(d, ms2) if english else model(d, ms2, ROKKAKU))
    assert model(d, ms2, MAP_SEWER_SIDE) == (sewer_label(d, ms2, "map") if english else model(d, ms2, MAP_ROKKAKU))
    return bytes(d)


def bin_edit(b):
    """SprNorm*.bin with texture lists for the new models (item 0 rebuilt, item 1 moved)."""
    assert b[:4] == b"MULT" and struct.unpack_from("<I", b, 4)[0] == 2
    s0, n0, z0, _ = struct.unpack_from("<4I", b, 16)
    assert s0 == 32 and n0 == s0 + z0 and b[32:36] == b"NORM"
    s1, n1, z1, _ = struct.unpack_from("<4I", b, n0)
    assert s1 == n0 + 16 and n1 == len(b) == s1 + z1
    blk, cnt = 32, struct.unpack_from("<I", b, 36)[0]
    lists, h = [], blk + 16
    for _ in range(cnt):
        st, nx, sz, _ = struct.unpack_from("<4I", b, h)
        lists.append(bytes(b[blk + st:blk + st + sz]))
        h = blk + nx
    assert cnt <= L_STICK and lists[R_STICK] and lists[R_KEY]
    lists += [b""] * (L_STICK - cnt) + [lists[R_STICK]] + [lists[R_KEY]] * (LAST - WHITE + 1)
    item = bytearray(b"NORM" + struct.pack("<3I", len(lists), 0, 0))
    for i, data in enumerate(lists):
        h = len(item)
        pad = data + b"\0" * (-len(data) % 16)
        last = i == len(lists) - 1
        item += struct.pack("<4I", h + 16, h + 16 if last else h + 16 + len(pad), len(data), int(last)) + pad
    out = bytearray(b[:16]) + struct.pack("<4I", 32, 32 + len(item), len(item), 0) + item
    out += struct.pack("<4I", len(out) + 16, len(out) + 16 + z1, z1, 0) + b[s1:]
    import enemy_files
    tl = enemy_files.texture_lists(bytes(out))
    assert len(tl) == LAST + 1 and tl[:cnt] == enemy_files.texture_lists(b) and tl[L_STICK] == tl[R_STICK] \
        and tl[Y_BTN] == tl[R_KEY] and out[-z1:] == b[s1:]
    return bytes(out)


def files(out_dir, iso_paths=None):
    """{iso path: local file} of the five edited .dat / .bin pairs (rando_ingame.build ships them in every build)."""
    od = os.path.join(out_dir, "sprnorm")
    os.makedirs(od, exist_ok=True)
    out = {}
    for f in FILES:
        local = os.path.join(od, f + ".dat")
        open(local, "wb").write(edit(open(os.path.join(DISP, f + ".dat"), "rb").read(), f != "SprNorm"))
        out[f"Media/Disp/{f}.dat"] = local
        local = os.path.join(od, f + ".bin")
        open(local, "wb").write(bin_edit(open(os.path.join(DISP, f + ".bin"), "rb").read()))
        out[f"Media/Disp/{f}.bin"] = local
        if iso_paths is not None:
            iso_paths.append(f"d:\\media\\disp\\{f.lower()}.dat")
            iso_paths.append(f"d:\\media\\disp\\{f.lower()}.bin")
    return out


def preview(out):
    """The painted atlas area of the edited SprNorm.dat, x 6, over the panel's teal."""
    import stage_tex
    from PIL import Image
    d = open(os.path.join(ROOT, "out", "sprnorm", "SprNorm.dat"), "rb").read()
    (o, w), = [(o, w) for o, w in stage_tex.textures(d) if w[0] == ATLAS]
    im = stage_tex.image(d, o, w)
    a = Image.new("RGBA", (216, 40))
    a.paste(im.crop((200, 236, 384, 276)), (0, 0))
    a.paste(im.crop((340, 152, 368, 180)), (186, 6))
    bg = Image.new("RGBA", a.size, (60, 150, 150, 255))
    bg.alpha_composite(a)
    bg.resize((a.size[0] * 6, a.size[1] * 6), Image.NEAREST).save(out)
    print(out)


def main(argv):
    if len(argv) > 1 and argv[1] == "check":
        for f in FILES:
            d = open(os.path.join(DISP, f + ".dat"), "rb").read()
            _, ms = block(d)
            e = edit(d, f != "SprNorm")
            print(f"{f}.dat: {len(ms)} models -> {len(block(e)[1])}, {len(d)} -> {len(e)} bytes, "
                  f"L stick du {l_stick(d, ms)[1]:+.4f}")
        files(os.path.join(ROOT, "out"))
        preview(os.path.join(ROOT, "out", "sprnorm", "tiles.png"))
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
