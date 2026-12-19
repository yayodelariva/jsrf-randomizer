"""A character's .dat for the outfit tools: its texture sheets, its meshes, which texels they draw and what shows on screen."""
import os
import struct
from collections import Counter

from trails import PLAYER_DIR, c565, dxt1_block, items

SHEETS, HEADER, SIZE = 8, 32, 512


def sheet_offsets(d):
    """File offsets of the texture sheets (item 8's entries; usually 2)."""
    return [b for b, s in items(d, items(d, 0)[SHEETS][0])]


def sheet_info(d, b):
    """(id, size, block bytes, levels) of the texture at b. Header: id, 12 zero bytes, u32 0,
    u32 size (256 / 512), u32 format (low byte 5 = DXT1, 8-byte blocks; 6 = DXT3/5,
    16-byte blocks: 8 alpha + 8 colour), u32 mip levels after level 0 (0, 8 or 10 = down
    to 4 x 4 or to 1 x 1)."""
    tid, size, fmt, lv = struct.unpack_from("<I", d, b)[0], *struct.unpack_from("<3I", d, b + 20)
    block = {5: 8, 6: 16}[fmt & 0xFF]
    return tid, size, block, lv


def body_sheet(d):
    """Index (1-based) of the sheet the body model uses: model 0's first texture id (item 0
    entry 0: count, ids); with 3 textures (Pots: sheet 1 a robot costume, sheet 2 his
    hoodie, both on the same UV layout) the second, the one his hands list first and the
    game draws his body with (OUTFIT12: only his skates changed, they use sheet 1)."""
    b = items(d, items(d, 0)[0][0])[0][0]
    n = struct.unpack_from("<I", d, b)[0]
    tid = struct.unpack_from("<I", d, b + (8 if n == 3 else 4))[0]
    for k, o in enumerate(sheet_offsets(d)):
        if struct.unpack_from("<I", d, o)[0] == tid:
            return k + 1
    raise ValueError(f"no sheet with the body's texture id {tid:#x}")


def decode(data, w=SIZE, h=SIZE, block=8):
    """DXT level 0 -> flat list of (r, g, b, a), row by row (16-byte blocks: the alpha half
    is skipped; every vanilla character sheet is opaque)."""
    px = [None] * (w * h)
    o = 0
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            c0, c1, idx = struct.unpack_from("<HHI", data, o + block - 8)
            o += block
            a, b = c565(c0), c565(c1)
            if c0 > c1 or block == 16:
                pal = [a + (255,), b + (255,), tuple((2 * x + y) // 3 for x, y in zip(a, b)) + (255,),
                       tuple((x + 2 * y) // 3 for x, y in zip(a, b)) + (255,)]
            else:
                pal = [a + (255,), b + (255,), tuple((x + y) // 2 for x, y in zip(a, b)) + (255,), (0, 0, 0, 0)]
            for k in range(16):
                px[(by + k // 4) * w + bx + k % 4] = pal[idx >> (2 * k) & 3]
    return px


def encode_dxt1(px, w, h, block=8):
    """Flat (r, g, b, a) list -> DXT1 (4-colour blocks; ends = each block's brightest and
    darkest pixel); block 16 = DXT3/5 with an opaque alpha half. Levels under 4 x 4 repeat
    their pixels to fill the block."""
    out = bytearray()
    for by in range(0, max(h, 4), 4):
        for bx in range(0, max(w, 4), 4):
            blk = [px[min(by + k // 4, h - 1) * w + min(bx + k % 4, w - 1)][:3] for k in range(16)]
            if block == 16:
                out += b"\xff" * 8
            out += dxt1_block(blk)
    return bytes(out)


# Texels two body parts share, given back to one of them (to-do 27): the triangles of
# `bones` whose UVs fall in `box` (sheet texels x0, y0, x1, y1) are pointed at a copy of
# their texels in an unused area of the sheet (player_dat). Beat's butt (hips) and his
# shoulders draw the same block: one of them always showed the other's colour (OUTFIT12-15).
# Beat's wristbands (forearms) and the bottom of his sleeves (upper arms) too.
# (A third value scales the copy: Beat's forearms only fit at half size; the sheet has no
# free 85 x 103 area.)
# OUTFIT16 moved Beat's ({1}, (240, 120, 300, 190)) and ({14, 18}, (250, 10, 340, 95), 0.5);
# the user preferred one linked part (CHAR_PARTS), so no character uses a move now.
UV_MOVES = {}
_DAT = {}


def player_dat(name):
    """A character's .dat as the outfit tools use and ship it: the vanilla file + its
    UV_MOVES (cached)."""
    if name not in _DAT:
        d = open(os.path.join(PLAYER_DIR, f"{name}.dat"), "rb").read()
        for bones, box, *scale in UV_MOVES.get(name, []):
            d = uv_move(d, bones, box, *scale)
        _DAT[name] = d
    return _DAT[name]


ACCESSORIES = (6, 7)   # item 6: texture lists, item 7: models (OUTFIT21)


def accessory_models(d):
    """[(sheet number, verts, tris)] of the accessory models (item 7, texture lists item 6):
    hair strands, scarves, hoods, tails, with their own small skeleton (bone 0 at their
    attach point), so not placed on the body here. Clutch's hair, the Love Shockers'
    scarf, NT-3000's hood; 15 characters have some."""
    top = items(d, 0)
    if len(top) <= ACCESSORIES[1]:
        return []
    tids = [struct.unpack_from("<I", d, b)[0] for b in sheet_offsets(d)]
    out = []
    for (tb, _), (mb, ms) in zip(items(d, top[ACCESSORIES[0]][0]), items(d, top[ACCESSORIES[1]][0])):
        if not ms:
            continue
        tid = struct.unpack_from("<I", d, tb + 4)[0]
        mesh = model_mesh(d[mb:mb + ms])
        if mesh and tid in tids:
            out.append((tids.index(tid) + 1, *mesh))
    return out


def body_models(d):
    """[(model offset in d, mesh vertex offset in the model, vertex size, verts, tris)] of
    every item 1 / 3 model drawing the body sheet with skinned vertices (body, hands; item 1
    by its texture list, item 0)."""
    top = items(d, 0)
    out = []
    tex = items(d, top[0][0])   # per item 1 model: (count, first texture id, ...)
    tid0 = struct.unpack_from("<I", d, sheet_offsets(d)[body_sheet(d) - 1])[0]
    for item_k in (MODELS, 3):
        if item_k >= len(top):
            continue
        for k, (b, s) in enumerate(items(d, top[item_k][0])):
            # (item 1: only the models on the body sheet; Beat's head models use their own)
            if not s or item_k == MODELS and k < len(tex) and struct.unpack_from("<I", d, tex[k][0] + 4)[0] != tid0:
                continue
            m = d[b:b + s]
            best = None
            for i in range(struct.unpack_from("<I", m, 4)[0]):
                vbo = struct.unpack_from("<i", m, 16 + 128 * i)[0]
                if vbo < 0 or vbo + 40 > len(m):
                    continue
                hdr = struct.unpack_from("<6i", m, vbo + 16)
                if hdr[3] in (40, 44, 48) and hdr[2] & 0x1000 and (best is None or hdr[1] > best[1]):
                    best = hdr
            if best is None:
                continue
            vo, n, _flag, size, to, tc = best
            verts = [struct.unpack_from(VERTEX[size], m, vo + 16 + i * size) for i in range(n)]
            idx = struct.unpack_from(f"<{tc}H", m, to + 16)
            out.append((b, vo + 16, size, verts, [idx[i:i + 3] for i in range(0, tc, 3)]))
    return out


def mips(px, w, levels=8, block=8, orig=None, changed=None):
    """`levels` levels (level 0 = px, then 2 x 2 box filters), as the sheets store them
    (the header's mip field = the level count; 0 = 1). With `orig` (the sheet's original
    data) and `changed` (level-0 pixel flags), only blocks covering a changed pixel are
    re-encoded; every other block is copied byte for byte."""
    out, cur, size, off = bytearray(), px, w, 0
    for lv in range(max(1, levels)):
        enc = encode_dxt1(cur, size, size, block)
        nb = max(1, size // 4)
        if orig is not None and changed is not None:
            scale = w // size   # level-0 pixels per pixel of this level
            span = 4 * scale    # level-0 pixels per block side
            enc = bytearray(enc)
            for by in range(nb):
                for bx in range(nb):
                    hit = any(changed[y * w + x]
                              for y in range(by * span, min(w, (by + 1) * span))
                              for x in range(bx * span, min(w, (bx + 1) * span)))
                    if not hit:
                        o = (by * nb + bx) * block
                        enc[o:o + block] = orig[off + o:off + o + block]
        out += enc
        off += nb * nb * block
        if size == 1:
            break
        n = size // 2
        cur = [tuple(sum(cur[(2 * y + dy) * size + 2 * x + dx][c] for dy in (0, 1) for dx in (0, 1)) // 4 for c in range(4))
               for y in range(n) for x in range(n)]
        size = n
    return bytes(out)


def write_sheet(d, sheet, px, changed=None):
    """d (bytearray) with the sheet's texture replaced by px (+ the levels its header lists);
    with `changed` (level-0 pixel flags) only the blocks over changed pixels are rewritten."""
    b = sheet_offsets(bytes(d))[sheet - 1]
    _, size, block, lv = sheet_info(bytes(d), b)
    total = sum(max(1, (size >> k) // 4) ** 2 * block for k in range(max(1, lv)))
    data = mips(px, size, lv, block, bytes(d[b + HEADER:b + HEADER + total]), changed)
    assert len(data) == total, (len(data), total)
    d[b + HEADER:b + HEADER + len(data)] = data
    return d


def uv_move(d, bones, box, scale=1.0):
    """d with the triangles of `bones` whose UVs touch `box` (+ the triangles of those bones
    joined to them by a vertex) drawing a copy of their texels (UV_MOVES); the copy goes to
    the first free aligned area (no model draws a texel there)."""
    d = bytearray(d)
    sheet = body_sheet(bytes(d))
    b = sheet_offsets(bytes(d))[sheet - 1]
    _, size, block, _ = sheet_info(bytes(d), b)
    px = decode(bytes(d[b + HEADER:b + HEADER + size * size * block // 16]), size, size, block)
    x0, y0, x1, y1 = box
    inb = lambda v: x0 <= v[8] * size <= x1 and y0 <= v[9] * size <= y1
    used = [False] * (size * size)
    moving = []   # (model, vertex index)
    for mb, vo, vs, verts, tris in body_models(bytes(d)):
        bone = lambda t: max(set(verts[j][4] & 0xFF for j in t), key=[verts[j][4] & 0xFF for j in t].count)
        picked = {k for k, t in enumerate(tris) if bone(t) in bones and any(inb(verts[j]) for j in t)}
        while True:   # + every triangle of those bones sharing a vertex (no stretched triangle)
            sel = {j for k in picked for j in tris[k]}
            more = {k for k, t in enumerate(tris) if k not in picked and bone(t) in bones and set(t) & sel}
            if not more:
                break
            picked |= more
        if any(k not in picked and set(t) & sel for k, t in enumerate(tris)):
            raise ValueError(f"uv_move: bones {bones} share vertices with other bones' triangles")
        for t in tris:
            if not set(t) <= sel:
                for i in tri_texels(verts, t, size, size):
                    used[i] = True
        moving += [(mb, vo, vs, verts, j) for j in sorted(sel)]
    if not moving:
        raise ValueError(f"uv_move: no triangle of bones {bones} in {box}")
    us = [v[3][v[4]][8] * size for v in moving]
    ws = [v[3][v[4]][9] * size for v in moving]
    m = 4   # margin (texels), so filtering and mip levels see the same colours
    sx0, sy0 = (int(min(us)) - m) & ~3, (int(min(ws)) - m) & ~3
    sx1, sy1 = int(max(us)) + m + 1, int(max(ws)) + m + 1
    w, h = int((sx1 - sx0) * scale + 0.999), int((sy1 - sy0) * scale + 0.999)
    w, h = (w + 3) & ~3, (h + 3) & ~3
    spots = [(dx, dy) for dy in range(0, size - h, 4) for dx in range(0, size - w, 4)]
    spots.sort(key=lambda p: (p[0] % 16 or p[1] % 16, p[1], p[0]))   # aligned to 16 first
    for dx, dy in spots:
        if not any(used[y * size + x] for y in range(dy, dy + h) for x in range(dx, dx + w)):
            break
    else:
        raise ValueError("uv_move: no free area")
    changed = [False] * (size * size)
    k = max(1, int(round(1 / scale)))
    for y in range(h):
        for x in range(w):
            src = [px[min(size - 1, sy0 + y * k + yy) * size + min(size - 1, sx0 + x * k + xx)]
                   for yy in range(k) for xx in range(k)]
            px[(dy + y) * size + dx + x] = tuple(sum(p[c] for p in src) // len(src) for c in range(4))
            changed[(dy + y) * size + dx + x] = True
            used[(dy + y) * size + dx + x] = True
    write_sheet(d, sheet, px, changed)
    for mb, vo, vs, verts, j in moving:
        o = mb + vo + j * vs + UV_AT[vs]
        u, v = struct.unpack_from("<2f", d, o)
        struct.pack_into("<2f", d, o, (dx + (u * size - sx0) / k) / size, (dy + (v * size - sy0) / k) / size)
    uv_move.last = ((sx0, sy0, w, h), (dx, dy), len(moving))
    return bytes(d)


def load_sheet(name, sheet=None):
    """(pixels, size, block, sheet) of a character's sheet (default: the body's)."""
    d = player_dat(name)
    sheet = sheet or body_sheet(d)
    b = sheet_offsets(d)[sheet - 1]
    _, size, block, _ = sheet_info(d, b)
    return decode(d[b + HEADER:b + HEADER + size * size * block // 16], size, size, block), size, block, sheet


MODELS, VISUAL = 1, 20   # item 1 entry 0 = the body MDLB; its part 20 = the visual mesh (0-19: shadow boxes)
# body regions by bone (the low byte of a vertex's bone field; Beat's rig, from where each
# bone's vertices are: x < 0 is called "right")
REGION = {1: "hips", 2: "right thigh", 3: "right shin", 4: "right skate", 5: "left thigh",
          6: "left shin", 7: "left skate", 8: "waist", 9: "chest", 10: "neck", 11: "neck",
          12: "right shoulder", 13: "right upper arm", 14: "right forearm", 16: "left shoulder",
          17: "left upper arm", 18: "left forearm", 15: "right hand", 19: "left hand"}
GARMENT = {"hips": "trousers", "right thigh": "trousers", "left thigh": "trousers",
           "right shin": "trousers", "left shin": "trousers", "right skate": "skates",
           "left skate": "skates", "waist": "top", "chest": "top", "neck": "top",
           "right shoulder": "arms", "left shoulder": "arms", "right upper arm": "arms",
           "left upper arm": "arms", "right forearm": "arms", "left forearm": "arms",
           "right hand": "arms", "left hand": "arms", "gloves": "gloves", "accessory": "accessory"}
HAND_BONES = {14, 15, 18, 19}
# vertex layouts by size: position (3 f), weight, bone field, normal (3 f), UV (2 f); 44
# bytes (Roboy's heads): 4 more bytes before the UV (UV at +36)
VERTEX = {40: "<3ffI3f2f", 44: "<3ffI3f4x2f", 48: "<3ffI3f2f"}
UV_AT = {40: 32, 44: 36, 48: 32}


def model_mesh(m):
    """(verts, tris) of a model's visual mesh: the part with the most skinned vertices
    (40 / 44 / 48 bytes, flag 0x1000, VERTEX; the 40-byte shadow boxes have flag 0x212),
    or None."""
    best = None
    for i in range(struct.unpack_from("<I", m, 4)[0]):
        vbo = struct.unpack_from("<i", m, 16 + 128 * i)[0]
        hdr = struct.unpack_from("<6i", m, vbo + 16)
        if hdr[3] in (40, 44, 48) and hdr[2] & 0x1000 and (best is None or hdr[1] > best[1]):
            best = hdr
    if best is None:
        return None
    vo, n, _flag, size, to, tc = best
    verts = [struct.unpack_from(VERTEX[size], m, vo + 16 + i * size) for i in range(n)]
    idx = struct.unpack_from(f"<{tc}H", m, to + 16)
    return verts, [idx[i:i + 3] for i in range(0, tc, 3)]


def glove_regions(d, regs, w=SIZE, h=SIZE, labels=None):
    """Mark as "gloves" the pixels the hand models draw (item 1 entries after the body whose
    texture list starts with the body sheet's id and whose bones are hand / forearm bones:
    Beat 1.5-1.12). They override the body's regions (OUTFIT3: the gloves were drawn by
    these, not the body, so they had followed the trousers). Models with a third texture
    are skipped (Beat 1.12, a hand holding something)."""
    top = items(d, 0)
    tid = struct.unpack_from("<I", d, sheet_offsets(d)[body_sheet(d) - 1])[0]
    for (tb, _), (mb, ms) in list(zip(items(d, top[0][0]), items(d, top[MODELS][0])))[1:]:
        if not ms or struct.unpack_from("<I", d, tb + 4)[0] != tid or struct.unpack_from("<I", d, tb)[0] > 2:
            continue   # (a third texture = a hand holding something, Beat 1.12: its UVs span the sheet)
        mesh = model_mesh(d[mb:mb + ms])
        if not mesh or not {v[4] & 0xFF for v in mesh[0]} <= HAND_BONES:
            continue
        for i, r in enumerate(uv_regions(*mesh, w=w, h=h, fixed="gloves")):
            if r:
                regs[i] = r
    if labels is not None:   # 2 px more, inside the same colour areas (texels on triangle edges),
        # only into texels the body does not draw (OUTFIT11: Beat's dark shoulders, the
        # gloves' colour, had gone green)
        for _ in range(2):
            grow = []
            for i, r in enumerate(regs):
                if r == "gloves":
                    x, y = i % w, i // w
                    for j in ((i - 1) if x else -1, (i + 1) if x < w - 1 else -1, i - w, i + w):
                        if 0 <= j < w * h and regs[j] is None and labels[j] >= 0 and labels[j] == labels[i]:
                            grow.append(j)
            for j in grow:
                regs[j] = "gloves"
    return regs


def uv_regions(verts, tris, w=SIZE, h=SIZE, fixed=None):
    """Flat list: the body region drawn at each texture pixel (None = unused), by
    rasterising every triangle in UV space (its region = its vertices' commonest bone)."""
    out = [None] * (w * h)
    for t in tris:
        bones = [verts[j][4] & 0xFF for j in t]
        reg = fixed or REGION.get(max(set(bones), key=bones.count))
        (x0, y0), (x1, y1), (x2, y2) = [(verts[j][8] * w, verts[j][9] * h) for j in t]
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 2:   # no area in UV space: a point-sampled colour (Rhyth's hands: every
            for i in point_texels(verts, t, w, h):   # vertex at one texel); mark the texels sampled
                out[i] = reg
            continue
        for y in range(max(0, int(min(y0, y1, y2))), min(h, int(max(y0, y1, y2)) + 1)):
            for x in range(max(0, int(min(x0, x1, x2))), min(w, int(max(x0, x1, x2)) + 1)):
                px, py = x + 0.5, y + 0.5
                a = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / den
                b_ = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / den
                if a >= -0.01 and b_ >= -0.01 and a + b_ <= 1.02:
                    out[y * w + x] = reg
    return out


BODIES = ((MODELS, 0), (3, 0))   # the body models: item 1 entry 0 and item 3 entry 0 (Beat: the
                                 # same mapping, 3.0 draws a few more texels)
PRIORITY = ("skates", "gloves")   # who keeps a texel several garments draw (OUTFIT7: the skates and
                                  # the trousers' shins share 2833 texels; the trousers use them
                                  # for 4.7% of their surface, at the ankles)


def texel_regions(d, w=SIZE, h=SIZE):
    """Per texel, the region the body models draw there: every body model (BODIES), all
    regions kept (uv_regions keeps the last triangle only); a texel drawn by several
    garments goes to the first of PRIORITY among them, else the body's own last region.
    Returns (the regions, per texel every region drawing it)."""
    top = items(d, 0)
    every = [set() for _ in range(w * h)]
    first, lines = None, []
    for item_k, entry_k in BODIES:
        if item_k >= len(top):
            continue
        es = items(d, top[item_k][0])
        if entry_k >= len(es) or not es[entry_k][1]:
            continue
        b, s = es[entry_k]
        mesh = model_mesh(d[b:b + s])
        if not mesh:
            continue
        verts, tris = mesh
        for t in tris:
            reg = REGION.get(max({verts[j][4] & 0xFF for j in t}, key=[verts[j][4] & 0xFF for j in t].count))
            if not reg:
                continue
            for i in tri_texels(verts, t, w, h):
                every[i].add(reg)
            lines.append((verts, t, reg))
        if first is None:
            first = uv_regions(verts, tris, w, h)
    # + triangles that are a line on the sheet, along the whole line, where nothing else
    # draws (OUTFIT24: Poison Jam's shoulder horns sample one row; everywhere, the skates'
    # lines took his trousers)
    drawn = [bool(r) for r in every]
    for verts, t, reg in lines:
        if line_tri(verts, t, w, h):
            for i in point_texels(verts, t, w, h, line=True):
                if not drawn[i]:
                    every[i].add(reg)
    # + the accessories on the body sheet, where no body model draws (garment "accessory":
    # NT-3000's hood; a texel the body draws keeps its garment)
    for sheet, verts, tris in accessory_models(d):
        if sheet == body_sheet(d):
            for t in tris:
                for i in tri_texels(verts, t, w, h):
                    if not every[i] or "accessory" in every[i]:
                        every[i].add("accessory")
    out = []
    for i, regs in enumerate(every):
        pick = None
        for g in PRIORITY:
            hit = [r for r in sorted(regs) if GARMENT.get(r, r) == g]   # (sorted: set order follows the hash seed)
            if hit:
                pick = hit[0]
                break
        out.append(pick or (first[i] if first and first[i] else (min(regs) if regs else None)))
    return out, every


def point_texels(verts, t, w=SIZE, h=SIZE, line=False):
    """The texels a triangle with no UV area samples: each vertex's texel and its 8
    neighbours (filtering and the smaller mip levels read around it). line: the texels
    along its edges too (a line on the sheet: Poison Jam's shoulder horns sample one row,
    OUTFIT24)."""
    out = set()
    uv = [(verts[j][8] * w, verts[j][9] * h) for j in t]
    for (ax, ay), (bx, by) in zip(uv, uv[1:] + uv[:1]):
        steps = max(1, int(max(abs(bx - ax), abs(by - ay)))) if line else 1
        for s in range(steps + 1 if line else 1):   # (not line: each vertex)
            cx, cy = int(ax + (bx - ax) * s / steps), int(ay + (by - ay) * s / steps)
            for y in range(max(0, cy - 1), min(h, cy + 2)):
                for x in range(max(0, cx - 1), min(w, cx + 2)):
                    out.add(y * w + x)
    return sorted(out)


def line_tri(verts, t, w=SIZE, h=SIZE):
    """True for a triangle with no UV area (tri_texels samples only its vertices)."""
    (x0, y0), (x1, y1), (x2, y2) = [(verts[j][8] * w, verts[j][9] * h) for j in t]
    return abs((y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)) < 2


def tri_texels(verts, t, w=SIZE, h=SIZE):
    (x0, y0), (x1, y1), (x2, y2) = [(verts[j][8] * w, verts[j][9] * h) for j in t]
    den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    out = []
    if abs(den) < 2:
        return point_texels(verts, t, w, h)
    for y in range(max(0, int(min(y0, y1, y2))), min(h, int(max(y0, y1, y2)) + 1)):
        for x in range(max(0, int(min(x0, x1, x2))), min(w, int(max(x0, x1, x2)) + 1)):
            a = ((y1 - y2) * (x + 0.5 - x2) + (x2 - x1) * (y + 0.5 - y2)) / den
            b_ = ((y2 - y0) * (x + 0.5 - x2) + (x0 - x2) * (y + 0.5 - y2)) / den
            if a >= -0.01 and b_ >= -0.01 and a + b_ <= 1.02:
                out.append(y * w + x)
    return out


HEADS = range(1, 5)   # item 1 models 1-4: the head (its variants), on their own texture list


def head_models(d):
    """[(verts, tris)] of the head models and the sheet number (1-based) they draw."""
    top = items(d, 0)
    tex, mods = items(d, top[0][0]), items(d, top[MODELS][0])
    tids = [struct.unpack_from("<I", d, b)[0] for b in sheet_offsets(d)]
    out, sheet = [], None
    for k in HEADS:
        (tb, _), (mb, ms) = tex[k], mods[k]
        mesh = model_mesh(d[mb:mb + ms]) if ms else None
        if not mesh:
            continue
        tid = struct.unpack_from("<I", d, tb + 4)[0]
        if tid in tids:
            sheet = sheet or tids.index(tid) + 1
            out.append(mesh)
    return out, sheet


def sheet_pixels(d, tid):
    for b in sheet_offsets(d):
        t, size, block, _ = sheet_info(d, b)
        if t == tid:
            return decode(d[b + 32:b + 32 + size * size * block // 16], size, size, block), size
    return None, 0


def models(d):
    """[(verts, tris, texture id, kind)]: the body (item 1.0, kind "body"), the first hand of
    each side (hand bones, "gloves"), the first head model (HEADS, "head")."""
    top = items(d, 0)
    out, sides = [], set()
    for k, ((tb, _), (mb, ms)) in enumerate(zip(items(d, top[0][0]), items(d, top[MODELS][0]))):
        if not ms:
            continue
        mesh = model_mesh(d[mb:mb + ms])
        if not mesh:
            continue
        tid = struct.unpack_from("<I", d, tb + 4)[0]
        bones = frozenset(v[4] & 0xFF for v in mesh[0])
        if k == 0:
            out.append((*mesh, body_tid(d), "body"))   # (Pots: his list's second sheet)
        elif bones <= HAND_BONES and struct.unpack_from("<I", d, tb)[0] <= 2:
            side = min(bones)
            if side not in sides:
                sides.add(side)
                out.append((*mesh, tid, "gloves"))
        elif k in HEADS and "head" not in sides:   # (Roboy's head is on bone 9)
            sides.add("head")
            out.append((*mesh, tid, "head"))
    return out


def texel(u, v, size):
    """The index of the texel of a size x size sheet at (u, v), clamped to its edges."""
    return min(size - 1, max(0, int(v * size))) * size + min(size - 1, max(0, int(u * size)))


def rasterise(ms, W=300, H=600, side=False):
    """Front and back views of the models: per view a {(x, y): (texture id, u, v, garment)}
    of the visible (nearest) surface (garment: of the triangle's body region; "gloves" for
    the hands, None for the head)."""
    allv = [v for vs, *_ in ms for v in vs]
    ys = [v[1] for v in allv]
    xs = [v[2] if side else v[0] for v in allv]
    y0, y1 = min(ys), max(ys)
    s = (H - 20) / (y1 - y0)
    cx = (min(xs) + max(xs)) / 2
    views = []
    for back in (False, True):
        depth, hit = {}, {}
        # (side: the left and right views instead, x <-> z)
        for verts, tris, tid, kind in ms:
            for t in tris:
                if kind == "body":
                    bones = [verts[j][4] & 0xFF for j in t]
                    reg = REGION.get(max(set(bones), key=bones.count))
                    gar = GARMENT.get(reg, reg)
                else:
                    gar = "gloves" if kind == "gloves" else None
                P = []
                for j in t:
                    x, y, z = verts[j][0], verts[j][1], verts[j][2]
                    if side:
                        x, z = z, -x
                    sx = (cx - x if back else x - cx) * s + W / 2
                    sy = H - 10 - (y - y0) * s
                    P.append((sx, sy, -z if back else z, verts[j][8], verts[j][9]))
                (ax, ay, az, au, av), (bx, by, bz, bu, bv), (qx, qy, qz, qu, qv) = P
                den = (by - qy) * (ax - qx) + (qx - bx) * (ay - qy)
                if abs(den) < 1e-6:
                    continue
                for py in range(max(0, int(min(ay, by, qy))), min(H, int(max(ay, by, qy)) + 1)):
                    for px_ in range(max(0, int(min(ax, bx, qx))), min(W, int(max(ax, bx, qx)) + 1)):
                        l1 = ((by - qy) * (px_ - qx) + (qx - bx) * (py - qy)) / den
                        l2 = ((qy - ay) * (px_ - qx) + (ax - qx) * (py - qy)) / den
                        l3 = 1 - l1 - l2
                        if l1 < 0 or l2 < 0 or l3 < 0:
                            continue
                        z = l1 * az + l2 * bz + l3 * qz
                        if z <= depth.get((px_, py), -1e9):
                            continue
                        depth[(px_, py)] = z
                        hit[(px_, py)] = (tid, l1 * au + l2 * bu + l3 * qu, l1 * av + l2 * bv + l3 * qv, gar)
        views.append(hit)
    return views


def body_tid(d):
    return struct.unpack_from("<I", d, sheet_offsets(d)[body_sheet(d) - 1])[0]


_HITS = {}


def garment_hits(name, size):
    """Counter {(texel, garment): screen pixels}: how many pixels (front + back views) show
    each body-sheet texel, and as which garment (outfit_parts: who keeps a texel two
    garments draw)."""
    if (name, size) not in _HITS:
        d = player_dat(name)
        tid0, out = body_tid(d), Counter()
        for view in rasterise(models(d)):
            for tid, u, v, gar in view.values():
                if tid == tid0:
                    out[(texel(u, v, size), gar)] += 1
        _HITS[(name, size)] = out
    return _HITS[(name, size)]


def texel_hits(name, size):
    """Counter: how many screen pixels (front + back views) show each body-sheet texel; the
    on-screen size of a part (garment_mains: Cube's navy trousers are smaller on the
    sheet than his grey waistband, but not on screen)."""
    out = Counter()
    for (i, _), n in garment_hits(name, size).items():
        out[i] += n
    return out
