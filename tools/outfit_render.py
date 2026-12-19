#!/usr/bin/env python3
"""Render a character's body (+ one pair of hands, + the head) front and back, textured, to
check the outfit parts offline against in-game screenshots (to-do 27).

Orthographic, depth-buffered, the texture sampled per pixel (nearest texel). The body /
hands use the body sheet, recoloured as `outfit.py build` would ("garments" colours, or
the vanilla texture); the head uses its own sheet.

Usage:
  outfit_render.py <name> [out.png] [--vanilla | --menu | --menu-card | --groups]
  (--head-groups: the head sheet's groups; group tiles name the menu part they went to.
  --menu: the outfit menu's parts, outfit_areas.CHAR_PARTS, one colour each; --menu-card: vanilla
  + menu render + a key of the part names; --groups: one tile per outfit group, numbered,
  to pick CHAR_PARTS selectors)
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import outfit_areas  # noqa: E402
import outfit_model  # noqa: E402
from trails import parse_rgb  # noqa: E402

GARMENTS = {"top": "ff2020", "trousers": "2040ff", "gloves": "20e020", "skates": "ffd000", "arms": "ff00ff"}


def render(name, vanilla=False, W=300, H=600, menu=False, head=False, acc=None, colours=None):
    """head: the head model alone (close-up); acc: accessory model `acc` alone
    (outfit_model.accessory_models: their own skeleton, not placed on the body); colours: the menu
    parts' colours ({menu name: rgb}, outfit_areas.menu_colours; default MENU_COLOURS by position)."""
    if colours is None:
        colours = [parse_rgb(c) for c in outfit_areas.MENU_COLOURS]
    from PIL import Image
    d = outfit_model.player_dat(name)
    tid0 = outfit_model.body_tid(d)
    tex = {}
    ms = outfit_model.models(d)
    for _, _, tid, _ in ms:
        if tid not in tex:
            tex[tid] = outfit_model.sheet_pixels(d, tid)
    if tid0 not in tex:
        tex[tid0] = outfit_model.sheet_pixels(d, tid0)
    tids = [struct.unpack_from("<I", d, b)[0] for b in outfit_model.sheet_offsets(d)]
    for t in tids:
        if t not in tex:
            tex[t] = outfit_model.sheet_pixels(d, t)
    if acc is not None:
        sh, av, at = outfit_model.accessory_models(d)[acc]
        views = outfit_model.rasterise([(av, at, tids[sh - 1], "head")], W, H)
    else:
        views = outfit_model.rasterise([m for m in ms if m[3] == "head"] if head else ms, W, H)
    if not vanilla:
        if menu:
            px, labels, main, want = outfit_areas.menu_colours(name, colours)
        else:
            px, found, labels, groups = outfit_areas.outfit_parts(name)
            main = [g for g in groups if g[2] >= outfit_areas.MAIN_PX]
            want = outfit_areas.garment_colours(main, labels, name, {g: parse_rgb(c) for g, c in GARMENTS.items()})
        tex[tid0] = (outfit_areas.recolour_parts(px, labels, main, want), tex[tid0][1])
        if menu and name in outfit_areas.HEAD_PARTS:   # + the head sheet (HEAD_PARTS)
            hpx, hl, hp, hw = outfit_areas.menu_colours(name, colours, head=True)
            htid = struct.unpack_from("<I", d, outfit_model.sheet_offsets(d)[outfit_areas.menu_parts.sheet - 1])[0]
            if htid in tex:   # (Cube: the body sheet, already recoloured)
                tex[htid] = (outfit_areas.recolour_parts(tex[htid][0] if htid == tid0 else hpx, hl, hp, hw), tex[htid][1])
    out = Image.new("RGB", (W * 2 + 10, H), (30, 30, 30))
    for k, hit in enumerate(views):
        img = Image.new("RGB", (W, H), (60, 60, 70))
        pix = img.load()
        for (x, y), (tid, u, v, _) in hit.items():
            tp, ts = tex.get(tid, (None, 0))
            if tp:
                pix[x, y] = tuple(tp[outfit_model.texel(u, v, ts)][:3])
        out.paste(img, (k * (W + 10), 0))
    return out


def menu_card(name, W=240, H=480, colours=None):
    """Vanilla and the menu parts (outfit_areas.CHAR_PARTS, each in its MENU_COLOURS colour, or in
    `colours` {menu name: rgb}, the others vanilla), front + back, with a key: the legend card
    of a `"menu"` / `"colours"` build."""
    def swatch(label, k):
        if colours is None or isinstance(colours, list):
            return parse_rgb(outfit_areas.MENU_COLOURS[k % len(outfit_areas.MENU_COLOURS)])
        return colours.get(label)   # (None: vanilla)
    from PIL import Image, ImageDraw
    a, b = render(name, True, W, H), render(name, False, W, H, menu=True, colours=colours)
    parts = [(e[0], None) for e in outfit_areas.body_entries(name)]
    heads = [(label, None) for label in dict.fromkeys(e[0] for e in outfit_areas.HEAD_PARTS.get(name, []))]
    key = 24 * max(len(parts), len(heads)) + 30
    hs = H // 2 if heads else 0   # + the head close-up (vanilla | menu), front + back
    out = Image.new("RGB", (a.width + b.width + 10, H + hs + 10 * bool(hs) + key), (20, 20, 20))
    out.paste(a, (0, 0))
    out.paste(b, (a.width + 10, 0))
    if hs:
        out.paste(render(name, True, W, hs, head=True), (0, H + 10))
        out.paste(render(name, False, W, hs, menu=True, head=True, colours=colours), (a.width + 10, H + 10))
        H += hs + 10
    # + each accessory alone (front, back): vanilla | menu
    accs = outfit_model.accessory_models(outfit_model.player_dat(name))
    if accs:
        aw = W // 2
        big = Image.new("RGB", (out.width, H + (aw + 14) * len(accs) + key), (20, 20, 20))
        big.paste(out.crop((0, 0, out.width, H)), (0, 0))
        dr = ImageDraw.Draw(big)
        for k in range(len(accs)):
            y = H + (aw + 14) * k
            dr.text((4, y + 1), f"accessory {k} (sheet {accs[k][0]}): vanilla | menu", fill=(255, 255, 255))
            big.paste(render(name, True, aw, aw, acc=k), (0, y + 12))
            big.paste(render(name, False, aw, aw, menu=True, acc=k, colours=colours), (a.width + 10, y + 12))
        H = y + aw + 14
        out = big
    dr = ImageDraw.Draw(out)
    dr.text((8, H + 6), f"{name}: vanilla | menu parts", fill=(255, 255, 255))
    for i, (label, _) in enumerate(parts):
        y = H + 26 + 24 * i
        k = outfit_areas.menu_index(name)[label]   # (skate parts: after the head's)
        c = swatch(label, k)
        dr.rectangle((8, y, 26, y + 18), fill=c or (20, 20, 20), outline=(255, 255, 255))
        dr.text((34, y + 4), f"{k + 1}. {label}" + (("  #%02x%02x%02x" % c if c else "  (vanilla)") if isinstance(colours, dict) else ""), fill=(255, 255, 255))
    if heads:
        dr.text((a.width + 18, H + 6), "head:", fill=(255, 255, 255))
        for i, (label, _) in enumerate(heads):
            y = H + 26 + 24 * i
            k = outfit_areas.menu_index(name)[label]   # (numbered after the body's; a body part's name: that part)
            c = swatch(label, k)
            dr.rectangle((a.width + 18, y, a.width + 36, y + 18), fill=c or (20, 20, 20), outline=(255, 255, 255))
            body = label in {p for p, _ in parts}   # (named like a body part: that part)
            dr.text((a.width + 44, y + 4), f"{k + 1}. {label}" + (" (= body part)" if body else "")
                    + (("  #%02x%02x%02x" % c if c else "  (vanilla)") if isinstance(colours, dict) and not body else ""), fill=(255, 255, 255))
    return out


def group_owners(name, groups, head=False):
    """{group number: "menu part names"} (outfit_areas.menu_parts: the parts its sub-areas went
    to; "vanilla" for none): the second line of a --groups / --head-groups tile."""
    entries = outfit_areas.HEAD_PARTS.get(name, []) if head else outfit_areas.body_entries(name)
    if not entries:
        return {}
    _, _, pieces, owner = outfit_areas.menu_parts(name, head=head)
    out = {}
    for gi, g in enumerate(groups):
        ks = sorted({owner[k] for k, p in enumerate(pieces) if set(p[3]) & set(g[3])})
        out[gi] = ", ".join(f"{outfit_areas.menu_index(name)[entries[k][0]] + 1}.{entries[k][0]}" for k in ks) or "vanilla"
    return out


def lit_view(hit, W, H, colour):
    """One view (outfit_model.rasterise) as an image: each pixel's colour(texture id, u, v) -> (rgb, lit), lit ones magenta, the
    rest dimmed; None: the background."""
    from PIL import Image
    img = Image.new("RGB", (W, H), (60, 60, 70))
    pix = img.load()
    for (x, y), (tid, u, v, _) in hit.items():
        c = colour(tid, u, v)
        if c:
            pix[x, y] = (255, 0, 255) if c[1] else tuple(30 + q // 3 for q in c[0][:3])
    return img


def tile_sheet(tiles, cols, gap=4):
    """The tiles (all of one size) in rows of cols."""
    from PIL import Image
    w, h = tiles[0].width + gap, tiles[0].height + gap
    out = Image.new("RGB", (cols * w, (len(tiles) + cols - 1) // cols * h), (0, 0, 0))
    for i, t in enumerate(tiles):
        out.paste(t, (i % cols * w, i // cols * h))
    return out


def group_tile(views, W, H, colour, line, owner):
    """A group's tile: its views side by side, its line, the menu part it went to."""
    from PIL import Image, ImageDraw
    t = Image.new("RGB", (2 * W + 4, H + 26), (20, 20, 20))
    for k, hit in enumerate(views):
        t.paste(lit_view(hit, W, H, colour), (k * (W + 4), 0))
    dr = ImageDraw.Draw(t)
    dr.text((2, H + 1), line, fill=(255, 255, 255))
    dr.text((2, H + 13), f"-> {owner}", fill=(255, 220, 120))
    return t


def group_sheet(name, W=120, H=240, only=None):
    """Every outfit group (main parts and details: outfit_areas.outfit_parts), one tile each: front
    + back with that group bright magenta (white stays its vanilla) and the rest dimmed; under
    it the group's number (as in outfit_areas.outfit_parts' groups), garment, vanilla colour and
    pixels on screen. To pick the selectors of outfit_areas.CHAR_PARTS."""
    d = outfit_model.player_dat(name)
    tid0 = outfit_model.body_tid(d)
    ms = outfit_model.models(d)
    tex = {tid: outfit_model.sheet_pixels(d, tid) for _, _, tid, _ in ms}
    views = outfit_model.rasterise(ms, W, H)
    px, found, labels, groups = outfit_areas.outfit_parts(name)
    sub = {v: gi for gi, g in enumerate(groups) for v in g[3]}
    owners = group_owners(name, groups)
    area = [0] * len(groups)
    for i, n in outfit_model.texel_hits(name, int(len(labels) ** 0.5)).items():
        if labels[i] >= 0 and labels[i] in sub:
            area[sub[labels[i]]] += n

    def colour(gi):
        def at(tid, u, v):
            tp, ts = tex.get(tid, (None, 0))
            if tp:
                i = outfit_model.texel(u, v, ts)
                return tp[i], tid == tid0 and sub.get(labels[i]) == gi
        return at
    return tile_sheet([group_tile(views, W, H, colour(gi), f"{gi} {g[0][:5]} {'%02x%02x%02x' % tuple(g[1])} {area[gi]}", owners.get(gi, ""))
                       for gi, g in enumerate(groups) if area[gi] and (only is None or gi in only)], 8)


def head_sheet(name, W=160, H=160):
    """The head's colour groups (outfit_areas.head_parts), one tile each: the head models (front,
    side, back) with that group magenta and the rest dimmed; group number, garment, colour."""
    meshes, sheet = outfit_model.head_models(outfit_model.player_dat(name))
    px, found, labels, groups = outfit_areas.head_parts(name)
    size = int(len(labels) ** 0.5)
    views = outfit_model.rasterise([(v, t, 0, "head") for v, t in meshes[:1]], W, H)
    sub = {v: gi for gi, g in enumerate(groups) for v in g[3]}
    owners = group_owners(name, groups, head=True)

    def colour(gi):
        def at(tid, u, v):
            i = outfit_model.texel(u, v, size)
            return px[i], sub.get(labels[i]) == gi
        return at
    return tile_sheet([group_tile(views, W, H, colour(gi), f"{gi} {g[0]} {'%02x%02x%02x' % tuple(g[1])} {g[2]}", owners.get(gi, ""))
                       for gi, g in enumerate(groups)], 6)


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    name = argv[1]
    path = next((a for a in argv[2:] if not a.startswith("--")), os.path.join(ROOT, "out", f"render_{name}.png"))
    if "--head-groups" in argv:
        head_sheet(name).save(path)
    elif "--groups" in argv:
        group_sheet(name).save(path)
    elif "--menu-card" in argv:
        menu_card(name).save(path)
    else:
        render(name, "--vanilla" in argv, menu="--menu" in argv).save(path)
    print(path)


if __name__ == "__main__":
    main(sys.argv)
