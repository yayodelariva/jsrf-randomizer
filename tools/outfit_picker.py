#!/usr/bin/env python3
"""The outfit colour picker page (to-do 27): every character's menu parts (outfit_areas.CHAR_PARTS /
HEAD_PARTS) with a free hex colour each and a live preview, exporting an `outfit.py build`
spec ({"name": ..., "colours": {"Beat": {"Shirt": "ff2020"}}}).

The preview is precomputed here: for each view (body front / back, head close-up, each
accessory) two images of the same size, the vanilla render and a map
(R = menu part + 1 (0: kept vanilla), G = 1 "dark" / 2 "light" / 3 a dark detail (near-black rule), B = brightness factor × 100,
outfit_areas.recolour_parts' rule; the vanilla image's alpha 0 = background). The page recolours a pixel as min(255, colour × B / 100).
The game's encoder works per 4×4 block, so the in-game result can differ slightly at edges.

Usage:
  outfit_picker.py [out.html] [Name ...]   (default out/picker/outfit_picker.html, every character)
"""
import base64
import io
import json
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import outfit_areas  # noqa: E402
import outfit_model  # noqa: E402
import outfit_render  # noqa: E402
from chars import DISPLAY  # noqa: E402
from trails import characters  # noqa: E402

TEMPLATE = os.path.join(TOOLS, "outfit_picker.html")
BODY_W, BODY_H, HEAD_W, ACC_W, TRAIL_W = 200, 400, 200, 120, 128


def texel_map(name, head, idx):
    """{texel: (menu part + 1, mode, factor × 100)} for one sheet's parts, + the sheet number
    and the parts' vanilla colours {menu part: (rgb, pixels)}."""
    px, labels, pieces, _ = outfit_areas.menu_colours(name, {}, head=head)
    sheet = outfit_areas.menu_parts.sheet
    owner, entries = outfit_areas.menu_colours.owner, outfit_areas.menu_colours.entries
    piece_of = {v: k for k, p in enumerate(pieces) for v in p[3]}
    out, vanilla = {}, {}
    for k, p in enumerate(pieces):
        e = entries[owner[k]]
        if "dark" in e[2:] or "light" in e[2:]:
            continue   # (a shade of another entry's colour: not the part's own swatch)
        best = vanilla.get(idx[e[0]])
        if best is None or p[2] > best[1]:
            vanilla[idx[e[0]]] = (p[1], p[2])
    for i, v in enumerate(labels):
        k = piece_of.get(v)
        if k is None:
            continue
        e = entries[owner[k]]
        mode = 1 if "dark" in e[2:] else 2 if "light" in e[2:] else 0
        top = max(pieces[k][1]) or 1
        f = min(1.5, max(px[i][:3]) / top) if top >= 40 else 1.0
        out[i] = (idx[e[0]] + 1, mode, round(f * 100))
    # (mode 3: the part's dark details: light when the part is near-black, outfit_areas.NEAR_BLACK)
    for e, ids in outfit_areas.contrast_details(px, labels, pieces, owner).items():
        for i in ids:
            out.setdefault(i, (idx[entries[e][0]] + 1, 3, 100))
    return sheet, out, vanilla


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def views(name):
    from PIL import Image
    d = outfit_model.player_dat(name)
    idx = outfit_areas.menu_index(name)
    tids = [struct.unpack_from("<I", d, b)[0] for b in outfit_model.sheet_offsets(d)]
    tex = {t: outfit_model.sheet_pixels(d, t) for t in tids}
    maps, vanilla = {}, {}
    for head in (False, True) if name in outfit_areas.HEAD_PARTS else (False,):
        sheet, m, van = texel_map(name, head, idx)
        maps.setdefault(tids[sheet - 1], {}).update(m)   # (Cube: both on the body sheet)
        for k, v in van.items():
            if k not in vanilla or v[1] > vanilla[k][1]:
                vanilla[k] = v
    ms = outfit_model.models(d)
    shots = [("Front", "Back", outfit_model.rasterise(ms, BODY_W, BODY_H), BODY_W, BODY_H)]
    heads = [m for m in ms if m[3] == "head"]
    if heads:
        shots.append(("Head front", "Head back", outfit_model.rasterise(heads, HEAD_W, HEAD_W), HEAD_W, HEAD_W))
    for k, (sh, av, at) in enumerate(outfit_model.accessory_models(d)):
        shots.append((f"Accessory {k + 1} front", f"Accessory {k + 1} back",
                      outfit_model.rasterise([(av, at, tids[sh - 1], "head")], ACC_W, ACC_W), ACC_W, ACC_W))
    out = []
    for front, back, vs, W, H in shots:
        for title, hit in zip((front, back), vs):
            van, mp = Image.new("RGBA", (W, H), (0, 0, 0, 0)), Image.new("RGB", (W, H), (0, 0, 0))
            a, b = van.load(), mp.load()
            seen = False
            for (x, y), (tid, u, v, _) in hit.items():
                tp, ts = tex.get(tid, (None, 0))
                if not tp:
                    continue
                i = outfit_model.texel(u, v, ts)
                a[x, y] = tuple(tp[i][:3]) + (255,)
                m = maps.get(tid, {}).get(i)
                if m:
                    b[x, y] = m
                seen = True
            if seen:
                out.append({"title": title, "w": W, "h": H, "vanilla": png(van), "map": png(mp)})
    parts = []
    for label, k in idx.items():
        c = vanilla.get(k, ((128, 128, 128), 0))[0]
        parts.append({"name": label, "vanilla": "%02x%02x%02x" % tuple(c)})
    tv = trail_view(d, len(parts) + 1)
    if tv:   # the trail: the last part (spec label outfit_areas.TRAIL; in game the editor's Trail row)
        view, rgb = tv
        parts.append({"name": outfit_areas.TRAIL, "vanilla": "%02x%02x%02x" % rgb})
        out.append(view)
    return parts, out


# The enemies' sheets (Media/Enemy/<file>.dat, user): preview only, the game doesn't recolour them and the spec leaves them
# out. Their atlases are flat, so a part = rectangles (x0, y0, x1, y1) of the 512 sheet, an optional colour it must be
# near (rgb, distance), first part wins. Models: the file's model list (the body, one head, the hands / claws).
LIGHT, DARK, GREY = ((210, 210, 205), 150), ((16, 16, 16), 120), ((89, 89, 81), 60)
HAIR_EDGE = ((176, 177, 184), 100)   # (Hayashi's hair and its blend with the skin, not the skin)
DARK_FIRE = ((46, 46, 40), 30)   # (the flame chick's dark grey and the beret's olive)
ENEMIES = {
    "Hayashi": ("Hayashi (enemy)", (0, 1, 6, 7), [
        ("Tie", [(0, 0, 96, 64)], ((230, 200, 30), 110)),
        # (user: one part)
        ("Shirt/Gloves", [(0, 0, 96, 64), (192, 192, 256, 512)], None),
        ("Suit", [(0, 64, 192, 450), (192, 128, 256, 192)], None),
        # (user: the skin stays vanilla, no part; so the hair's lower rows, the hairline, keep out the skin's colour)
        ("Hair", [(256, 128, 512, 140), (256, 140, 512, 145, HAIR_EDGE), (256, 320, 512, 332), (256, 332, 512, 337, HAIR_EDGE)], None),
        ("Shoes", [(0, 450, 160, 499)], None),
        ("Trousers", [(160, 478, 192, 512)], None),
        ("Blade", [(192, 96, 320, 128)], None),
        ("Gun", [(192, 0, 512, 96), (320, 96, 512, 128)], None),
        # (user: follows the shoes and stays darker. Vanilla it is 0.1 x the shoes, black on any colour, so a fixed half)
        ("Shoes dark", [(0, 499, 160, 512)], None, "Shoes", 0.5)]),
    "Arm": ("Claw guy (enemy)", (0, 6), [
        ("Armour", [(0, 0, 224, 192), (416, 0, 512, 448)], ((205, 180, 40), 170)),
        ("Cap", [(0, 192, 112, 256)], ((80, 125, 165), 90)),
        # (user: the skin stays vanilla, no part)
        # (user: Details = the collar trim, the buttons, the jacket's dark lines and the hem's light line)
        ("Details", [(224, 1, 318, 7, LIGHT), (321, 1, 416, 8, LIGHT), (224, 279, 416, 280, LIGHT),
                     (224, 9, 316, 10, LIGHT), (321, 9, 416, 10, LIGHT),
                     (282, 53, 294, 65, LIGHT), (344, 53, 356, 65, LIGHT), (282, 118, 294, 130, LIGHT),
                     (344, 118, 356, 130, LIGHT), (282, 183, 294, 195, LIGHT), (344, 183, 356, 195, LIGHT),
                     (290, 12, 319, 42, DARK), (224, 276, 276, 279, DARK), (280, 277, 416, 279, DARK),
                     (224, 280, 416, 284)], None),
        # (user: one part; the thighs' mesh samples one texel of the jacket's plate, so they go with it anyway)
        ("Jacket/trousers", [(224, 0, 416, 280), (224, 298, 416, 497, GREY), (352, 497, 416, 503, GREY)], None),
        ("Waistband/boots main", [(224, 284, 416, 298), (352, 503, 416, 504), (224, 415, 352, 497, ((49, 52, 41), 50))], None),
        # (user: the back of his head samples this black strip below the faces)
        ("Hair", [(162, 381, 176, 382)], ((0, 0, 0), 40)),
        # (user: the boot plate keeps its lighter ratio to the main colour)
        ("Boot plate", [(309, 415, 331, 466)], ((130, 129, 120), 90), "Waistband/boots main"),
        # (user: no colour of its own: the main colour, each pixel keeping its vanilla brightness against it. The black bits stay)
        ("Soles", [(224, 497, 352, 500), (224, 501, 352, 503), (224, 503, 416, 512)], ((45, 46, 38), 70), "Waistband/boots main")]),
    "Fire": ("Flame chick (enemy)", (0, 1), [
        ("Flames", [(192, 96, 320, 240), (264, 376, 312, 490)], ((255, 170, 0), 150)),
        ("Trousers", [(0, 0, 192, 256)], None),
        ("Jacket", [(320, 128, 448, 256)], None),
        ("Visor", [(320, 256, 448, 320)], ((145, 180, 30), 110)),
        # (user: the skin stays vanilla, no part)
        ("Logo", [(448, 128, 512, 192)], ((230, 190, 30), 120)),
        # (user: tile 9 linked with the boots: the beret's block, the soles' strip and the same dark colour beside them; the black lines and the logo stay vanilla)
        ("Beret/Boots", [(256, 192, 320, 352), (416, 64, 512, 128, DARK_FIRE), (384, 35, 448, 63, DARK_FIRE),
                         (448, 35, 512, 64, DARK_FIRE), (256, 128, 320, 144, DARK_FIRE)], None),
        # (user: the soles stay vanilla: the strip x384-510 y35-63, only the shoes' triangles sample it; x448+ was never in Metal.
        # The beret too: the block x416-511 y64-127, only the head's triangles sample it)
        ("Metal", [(256, 0, 448, 35), (256, 35, 384, 63), (256, 63, 448, 64), (256, 64, 416, 128), (256, 352, 448, 512), (448, 192, 512, 512),
                   (448, 0, 480, 35)], None)]),   # (user: the gun's tip, the barrel's end of x258-480 y2-30: dark by its vanilla ratio)
}


def enemy_data(file):
    """An ENEMIES entry: (title, spec, sheet pixels, size, per texel its part or -1, per part its main colour, models, texture id)."""
    from collections import Counter
    from trails import items
    title, keep, spec = ENEMIES[file]
    d = open(os.path.join(ROOT, "extracted", "Media", "Enemy", f"{file}.dat"), "rb").read()
    top = items(d, 0)
    b = items(d, top[0][0])[0][0]
    tid, size, fmt = struct.unpack_from("<I", d, b)[0], *struct.unpack_from("<2I", d, b + 20)
    block = {5: 8, 6: 16}[fmt & 0xFF]
    px = outfit_model.decode(d[b + 32:b + 32 + size * size * block // 16], size, size, block)
    owner = [-1] * len(px)
    for k, (_, rects, near) in enumerate(e[:3] for e in spec):
        for r in rects:   # (x0, y0, x1, y1[, this rectangle's own colour rule])
            x0, y0, x1, y1 = r[:4]
            nr = r[4] if len(r) > 4 else near
            for y in range(y0, y1):
                for x in range(x0, x1):
                    i = y * size + x
                    if owner[i] < 0 and (not nr or sum(abs(p - q) for p, q in zip(px[i][:3], nr[0])) <= nr[1]):
                        owner[i] = k
    counts = [Counter() for _ in spec]
    for i, k in enumerate(owner):
        if k >= 0:
            counts[k][tuple(v & 0xF8 for v in px[i][:3])] += 1
    main = [c.most_common(1)[0][0] for c in counts]
    ms = []
    for k, (mb, n) in enumerate(items(d, top[outfit_model.MODELS][0])):
        if k in keep:
            ms.append((*outfit_model.model_mesh(d[mb:mb + n]), tid, "head"))
    return title, spec, px, size, owner, main, ms, tid


SHADE_MAX = 2.55   # (the map's B channel: factor x 100)


def enemy_follow(spec):
    """Per part the part whose colour it takes: itself, or (a 4th item, a shade with no colour of its own) that one."""
    names = [e[0] for e in spec]
    return [names.index(e[3]) if len(e) > 3 else k for k, e in enumerate(spec)]


def enemy_views(file):
    """The ENEMIES entry's (parts, views): model front / back + the whole sheet, map as views()."""
    from PIL import Image
    title, spec, px, size, owner, main, ms, tid = enemy_data(file)
    follow = enemy_follow(spec)
    tops = [max(m) or 1 for m in main]
    def m_at(i):
        k = owner[i]
        if k < 0:
            return (0, 0, 0)
        if len(spec[k]) > 4:   # (a shade with a fixed ratio, the 5th item)
            return (follow[k] + 1, 0, round(spec[k][4] * 100))
        top = SHADE_MAX if follow[k] != k else 1.5   # (a shade keeps its vanilla ratio, lighter too)
        k = follow[k]
        return (k + 1, 0, round(min(top, max(px[i][:3]) / tops[k]) * 100 if tops[k] >= 40 else 100))
    out = []
    # (these models face the other way from the players': rasterise's first view is their back)
    for name, hit in reversed(list(zip(("Back", "Front"), outfit_model.rasterise(ms, BODY_W, BODY_H)))):
        van, mp = Image.new("RGBA", (BODY_W, BODY_H), (0, 0, 0, 0)), Image.new("RGB", (BODY_W, BODY_H), (0, 0, 0))
        for (x, y), (_, u, v, _g) in hit.items():
            i = outfit_model.texel(u, v, size)
            van.putpixel((x, y), tuple(px[i][:3]) + (255,))
            mp.putpixel((x, y), m_at(i))
        out.append({"title": name, "w": BODY_W, "h": BODY_H, "vanilla": png(van), "map": png(mp)})
    van, mp = Image.new("RGBA", (size, size)), Image.new("RGB", (size, size))
    van.putdata([tuple(p[:3]) + (255,) for p in px])
    mp.putdata([m_at(i) for i in range(len(px))])
    out.append({"title": "Texture sheet", "w": size, "h": size, "vanilla": png(van), "map": png(mp)})
    assert all(f == k or k > max(j for j, g in enumerate(follow) if g == j) for k, f in enumerate(follow))   # (shades last: the row numbers)
    parts = [{"name": e[0], "vanilla": "%02x%02x%02x" % m} for k, (e, m) in enumerate(zip(spec, main)) if follow[k] == k]
    if file == "Fire":   # (her fire: a row of its own after the texture rows; in game rando.c fire_colour, Outfits row FIRE_ROW)
        view, rgb = fire_view(len(parts) + 1)
        parts.append({"name": "Fire", "vanilla": "%02x%02x%02x" % rgb})
        out.append(view)
    return title, parts, out


FIRE_FRAMES, FIRE_W = (1, 5, 9, 13), 96   # (fire_view: the flipbook frames shown, each FIRE_W wide)


def fire_view(part):
    """The flame chick's ground fire (ptclE016 pack 2's flipbook c_firepat05, 4 x 4 frames of 64) as a preview tile:
    vanilla = its orange; map R = part, B = each texel's brightest channel / 255 x 100: the game's rule (rando_ingame
    fire_grey's grey copy x the colour; the stream's grey texture the same); (view, its vanilla colour)."""
    from collections import Counter
    from PIL import Image
    from trails import items
    sys.path.insert(0, TOOLS)
    import xiso_build as X
    with open(os.path.join(ROOT, "JSRF - Jet Set Radio Future (USA).xiso.iso"), "rb") as f:
        base, ents = X.entries(f)
        _, st, sz, _ = next(e for e in ents if e[0].lower() == "media/effect/ptcle016.dat")
        f.seek(base + st * X.SECTOR)
        d = f.read(sz)
    o, n = items(d, items(d, 0)[7][0])[0]
    size = struct.unpack_from("<I", d, o + 20)[0]
    px = outfit_model.decode(d[o + 32:o + n], size, size, 8)
    f = size // 4
    van = Image.new("RGBA", (f * len(FIRE_FRAMES), f))
    mp = Image.new("RGB", van.size)
    hot = Counter()
    for j, fr in enumerate(FIRE_FRAMES):
        fx, fy = fr % 4 * f, fr // 4 * f
        for y in range(f):
            for x in range(f):
                p = px[(fy + y) * size + fx + x][:3]
                van.putpixel((j * f + x, y), tuple(p) + (255,))
                mp.putpixel((j * f + x, y), (part, 0, round(max(p) * 100 / 255)))
                if max(p) >= 200:
                    hot[tuple(v & 0xF0 for v in p)] += 1
    w = FIRE_W * len(FIRE_FRAMES)
    van, mp = van.resize((w, FIRE_W), Image.NEAREST), mp.resize((w, FIRE_W), Image.NEAREST)
    return {"title": "Fire", "w": w, "h": FIRE_W, "vanilla": png(van), "map": png(mp)}, hot.most_common(1)[0][0]


MIN_SHOWN, SMALL = 12, 400   # (enemy_legends: a detail's pixels on the two 120 x 240 views; a small area's texels)


class EnemyLegends:
    """The numbered exports of an enemy file, numbered as the picker."""

    def __init__(self, file):
        self.title, self.spec, self.px, self.size, self.owner, self.main, self.models, _ = enemy_data(file)
        self.found, self.labels = outfit_areas.parts(self.px, tol=36, min_px=6)
        self.shown = {}   # (per texel its pixels on the two model views)
        for hit in self.views(120, 240):
            for _, u, v, _g in hit.values():
                i = outfit_model.texel(u, v, self.size)
                self.shown[i] = self.shown.get(i, 0) + 1
        # the details of each part (user: the jacket's buttons and collar must show): its connected colour areas; areas of one
        # colour and a similar size are one detail (the 6 buttons), so a small area never joins a big one of its colour
        self.areas = {}
        for i, l in enumerate(self.labels):
            if l >= 0:
                self.areas.setdefault((self.owner[i], l), set()).add(i)
        self.tiles = self.number()

    def views(self, W, H):
        return list(reversed(outfit_model.rasterise(self.models, W, H)))   # (front first: see enemy_views)

    def details(self, k):
        """Part k's details, the biggest first: [colour, texels, pixels of its first area]."""
        areas = self.areas
        ks = sorted((a for a in areas if a[0] == k), key=lambda a: -len(areas[a]))
        vis = {a: any(i in self.shown for i in areas[a]) for a in ks}
        if k >= 0 and not any(vis.values()):   # (on no rendered model: Hayashi's gun and blade)
            ks, least = [a for a in ks if len(areas[a]) >= 150], 0
        else:
            ks, least = [a for a in ks if vis[a]], MIN_SHOWN   # (too small to make out on the model: out)
        out = []
        for a in ks:
            c, n = self.found[a[1]][0], len(areas[a])
            for g in out:   # (small areas: near shades are one detail, the buttons' faces and edges)
                d = outfit_areas.dist(g[0], c)
                if d <= 30 and g[2] <= 2 * n or d <= 90 and n < SMALL and g[2] < SMALL and (g[2] < 200 or g[2] <= 3 * n):   # (not the collar trim's long strip with the buttons)
                    g[1].update(areas[a])
                    break
            else:
                out.append([c, set(areas[a]), n])
        return sorted((g for g in out if sum(self.shown.get(i, 0) for i in g[1]) >= least), key=lambda g: -len(g[1]))

    def number(self):
        """Every tile: (its number, a line, its texels); a part's are 3a, 3b...; the rest numbered on, vanilla."""
        tiles = []
        for k, e in enumerate(self.spec):
            ds = self.details(k)
            if ds:   # (specks under the area size: with the part's main detail)
                ds[0][1].update({i for i, o in enumerate(self.owner) if o == k} - set().union(*(g[1] for g in ds)))
            for n, g in enumerate(ds):
                tiles.append((f"{k + 1}{chr(97 + n)}" if n < 26 else f"{k + 1}z{n}", f"{'%02x%02x%02x' % tuple(g[0])} {e[0]}", g[1]))
        for n, g in enumerate(self.details(-1)):
            tiles.append((str(len(self.spec) + 1 + n), f"{'%02x%02x%02x' % tuple(g[0])} vanilla (no part)", g[1]))
        return tiles

    def groups(self, W=120, H=240):
        """One tile per detail: magenta on the model and on the sheet."""
        from PIL import Image, ImageDraw
        views, out = self.views(W, H), []
        for num, line, ids in self.tiles:
            def colour(tid, u, v):
                i = outfit_model.texel(u, v, self.size)
                return self.px[i], i in ids
            t = Image.new("RGB", (3 * W + W + 12, H + 16), (20, 20, 20))
            for k, hit in enumerate(views):
                t.paste(outfit_render.lit_view(hit, W, H, colour), (k * (W + 4), 0))
            sh = Image.new("RGB", (self.size, self.size))
            sh.putdata([(255, 0, 255) if i in ids else tuple(30 + q // 3 for q in p[:3]) for i, p in enumerate(self.px)])
            t.paste(sh.resize((2 * W, H), Image.NEAREST), (2 * W + 8, 0))
            ImageDraw.Draw(t).text((2, H + 2), f"{num}  {line}", fill=(255, 220, 120) if "vanilla" in line else (255, 255, 255))
            out.append(t)
        return outfit_render.tile_sheet(out, 4)

    def sheet(self):
        """The sheet, at twice the size: each number on the biggest connected area of its texels."""
        from PIL import Image, ImageDraw
        big = Image.new("RGB", (self.size, self.size))
        big.putdata([tuple(p[:3]) for p in self.px])
        big = big.resize((self.size * 2, self.size * 2), Image.NEAREST)
        dr = ImageDraw.Draw(big)
        for num, line, ids in self.tiles:
            marks = {}
            for i in ids:
                marks[self.labels[i]] = marks.get(self.labels[i], 0) + 1
            for l in sorted((l for l in marks if l >= 0), key=lambda l: -marks[l])[:3]:
                x0, y0, x1, y1 = self.found[l][2]
                if marks[l] < 12:
                    continue
                dr.rectangle((x0 * 2, y0 * 2, x1 * 2 + 1, y1 * 2 + 1), outline=(255, 0, 255))
                dr.rectangle((x0 * 2 + 1, y0 * 2 + 1, x0 * 2 + 8 + 7 * len(str(num)), y0 * 2 + 12), fill=(0, 0, 0))
                dr.text((x0 * 2 + 3, y0 * 2 + 1), str(num), fill=(255, 255, 0))
        return big

    def legend(self, W=240, H=480):
        """The model with the picker's parts, numbered as in its list."""
        import colorsys
        from PIL import Image, ImageDraw
        spec, main = self.spec, self.main
        follow = enemy_follow(spec)
        hues = [tuple(int(c * 255) for c in colorsys.hsv_to_rgb(k / len(spec), .85, 1)) for k in range(len(spec))]
        card = Image.new("RGB", (2 * W + 12 + 190, H + 30), (24, 24, 30))
        pix = card.load()
        for k, hit in enumerate(self.views(W, H)):
            for (x, y), (_, u, v, _g) in hit.items():
                i = outfit_model.texel(u, v, self.size)
                c, own = self.px[i][:3], self.owner[i]
                if own >= 0:
                    o = follow[own]
                    f = min(SHADE_MAX if o != own else 1.5, max(c) / max(main[o])) if max(main[o]) >= 40 else 1   # (as enemy_views: a near-black part is flat)
                    if len(spec[own]) > 4:
                        f = spec[own][4]
                    c = tuple(min(255, int(q * f)) for q in hues[o])
                pix[k * (W + 4) + x, 24 + y] = tuple(c)
        dr = ImageDraw.Draw(card)
        dr.text((6, 6), self.title, fill=(255, 255, 255))
        for k, e in enumerate(spec):
            y = 30 + 22 * k
            dr.rectangle((2 * W + 12, y, 2 * W + 28, y + 16), fill=hues[follow[k]])
            how = f"shade of {follow[k] + 1}" if follow[k] != k else '%02x%02x%02x' % main[k]
            dr.text((2 * W + 34, y + 2), f"{k + 1}.{e[0]} ({how})", fill=(255, 255, 255))
        return card


def enemy_legends(file, out_dir, name):
    """The numbered exports, numbered as the picker: <name>_groups.png (one tile per detail of a picker part, 3a, 3b...:
    magenta on the model and on the sheet; then, numbered on, the visible details in no part, which stay vanilla),
    <name>_sheet.png (the sheet at twice the size with the numbers), <name>_legend.png (the model with the parts)."""
    e = EnemyLegends(file)
    for what, img in (("groups", e.groups()), ("sheet", e.sheet()), ("legend", e.legend())):
        img.save(os.path.join(out_dir, f"{name}_{what}.png"))
    return len(e.tiles)


def trail_view(d, part):
    """The trail texture (trails.py, 32 x 32) as a preview tile, TRAIL_W wide: map R = part, B = each
    pixel's brightest channel / the texture's brightest × 100 (the game's rule, rando.c
    rando_trail_recolour); (view, its vanilla colour)."""
    import trails
    from PIL import Image
    try:
        t = trails.trail_offset(bytes(d)) + trails.HEADER
    except ValueError:
        return None
    px = trails.decode(bytes(d[t:t + 512]))
    top = max(max(p[:3]) for row in px for p in row) or 1
    van, mp = Image.new("RGBA", (32, 32)), Image.new("RGB", (32, 32))
    for y in range(32):
        for x in range(32):
            p = px[y][x]
            van.putpixel((x, y), tuple(int(v) for v in p[:3]) + (255,))
            mp.putpixel((x, y), (part, 0, round(max(p[:3]) * 100 / top)))
    van, mp = van.resize((TRAIL_W, TRAIL_W), Image.NEAREST), mp.resize((TRAIL_W, TRAIL_W), Image.NEAREST)
    rgb = tuple(int(v) for v in trails.colour(px))
    return {"title": "Trail", "w": TRAIL_W, "h": TRAIL_W, "vanilla": png(van), "map": png(mp)}, rgb


def main(argv):
    if "--enemy-legends" in argv:
        d = argv[argv.index("--enemy-legends") + 1]
        os.makedirs(d, exist_ok=True)
        for file, name in (("Hayashi", "Hayashi"), ("Arm", "Claw_guy"), ("Fire", "Flame_chick")):
            print(name, enemy_legends(file, d, name), "tiles", flush=True)
        return
    path = argv[1] if len(argv) > 1 and argv[1].endswith(".html") else os.path.join(ROOT, "out", "picker", "outfit_picker.html")
    names = [a for a in argv[1:] if not a.endswith(".html")] or \
        [c for c in characters() if c.lower() != "djk" and c in outfit_areas.CHAR_PARTS]
    data = []
    for name in names:
        parts, vs = views(name)
        data.append({"file": name, "name": DISPLAY.get(name.lower(), name), "parts": parts, "views": vs})
        print(f"{name}: {len(parts)} parts, {len(vs)} views", flush=True)
    if not [a for a in argv[1:] if not a.endswith(".html")]:
        for file in ENEMIES:   # (preview only: the spec leaves them out)
            title, parts, vs = enemy_views(file)
            data.append({"file": file, "name": title, "enemy": True, "parts": parts, "views": vs})
            print(f"{file}: {len(parts)} parts, {len(vs)} views", flush=True)
    data.sort(key=lambda c: c["name"].lower())
    palette = json.load(open(os.path.join(TOOLS, "picker_palette.json")))   # (the graffiti editor's swatches)
    html = open(TEMPLATE).read().replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))) \
        .replace("/*NEAR*/null", json.dumps([outfit_areas.NEAR_BLACK, list(outfit_areas.CONTRAST_GREY)])) \
        .replace("/*PALETTE*/null", json.dumps(palette, separators=(",", ":")))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(html)
    print(f"written: {path} ({len(html) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv)
