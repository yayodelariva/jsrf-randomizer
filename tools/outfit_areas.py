"""The outfit's parts: a sheet's colour areas, grouped by garment (outfit_parts, head_parts), then the menu's named parts
(CHAR_PARTS ..., menu_parts) and their recolouring."""
from collections import Counter, deque

from outfit_model import (GARMENT, HEADS, MODELS, SIZE, accessory_models, body_models, body_sheet, garment_hits,
                          glove_regions, head_models, load_sheet, player_dat, rasterise, texel, texel_hits, texel_regions,
                          tri_texels)
from trails import items


def parts(px, w=SIZE, h=SIZE, tol=36, min_px=150):
    w = h = int(len(px) ** 0.5)
    """[(colour, pixel count, bbox, label)] of the connected one-colour areas, biggest
    first; `labels` (flat list) gives each pixel's part index or -1."""
    labels = [-1] * (w * h)
    out = []
    for start in range(w * h):
        if labels[start] != -1 or px[start][3] == 0:
            continue
        seed = px[start][:3]
        q, area = deque([start]), []
        labels[start] = -2
        while q:
            i = q.popleft()
            area.append(i)
            x, y = i % w, i // w
            for j in ((i - 1) if x else -1, (i + 1) if x < w - 1 else -1, i - w, i + w):
                if 0 <= j < w * h and labels[j] == -1 and px[j][3] and \
                        dist(px[j][:3], seed) <= tol:
                    labels[j] = -2
                    q.append(j)
        k = len(out) if len(area) >= min_px else -3
        for i in area:
            labels[i] = k
        if k >= 0:
            xs, ys = [i % w for i in area], [i // w for i in area]
            r, g, b = (sum(px[i][c] for i in area) // len(area) for c in range(3))
            out.append(((r, g, b), len(area), (min(xs), min(ys), max(xs), max(ys))))
    order = sorted(range(len(out)), key=lambda k: -out[k][1])
    remap = {old: new for new, old in enumerate(order)}
    labels = [remap.get(v, -1) for v in labels]
    return [out[k] for k in order], labels


# + "skin" (outfit_parts: skin-toned arm / top groups)
MAIN_PX = 1500   # parts below this size are listed as details
# a detail with no close main part in its own garment joins another garment's main part of its
# colour, the neighbouring garments first
NEIGHBOURS = {"top": ("arms", "trousers", "gloves"), "arms": ("top", "gloves", "trousers"),
              "trousers": ("top", "arms"), "gloves": ("arms", "top")}


def shade(a, b):
    """a and b are the same hue at different brightness (Clutch's shirt and its dark red
    shading, OUTFIT12): both saturated and bright enough for a hue, and their r : g : b
    proportions within 0.08."""
    if min(sum(a), sum(b)) < 60 or min((max(c) - min(c)) / max(c) for c in (a, b)) < 0.3:
        return False
    return sum(abs(x / sum(a) - y / sum(b)) for x, y in zip(a, b)) <= 0.08


def grey(a, b):
    """a and b are both greys (white to dark grey; Gouji's white scarf and its grey creases)."""
    return all(max(c) - min(c) <= 16 and sum(c) >= 60 for c in (a, b))


def dist(a, b):
    return sum(abs(x - y) for x, y in zip(a, b))


def is_skin(colour):
    """Warm, red > green > blue, with blue at least 40 % of red (orange / yellow cloth has almost none: Sugar's trousers were
    "skin"); dark skin too (Combo 7a6c52)."""
    r, g, b = colour
    return r >= 90 and r > g > b and r - b >= 25 and b >= 0.4 * r


def around(i, size):
    """The 4 neighbours of pixel i (-1 or past the end: none there)."""
    x = i % size
    return (i - 1) if x else -1, (i + 1) if x < size - 1 else -1, i - size, i + size


def absorb(group, other):
    """Join another group ([garment, colour, pixels, [sub-areas], {region: pixels}]) into group."""
    group[2] += other[2]
    group[3] += other[3]
    group[4].update(other[4])


class BodyAreas:
    """The body sheet's colour areas and the garments drawn on them, step by step (outfit_parts). Per pixel: `labels` (its colour
    area or -1), `regs` (its body region), `garment`, then `new` (its sub-area = colour area + garment)."""

    def __init__(self, name, sheet, tol, min_px):
        d = player_dat(name)
        self.name = name
        self.px, self.size, block, self.sheet = load_sheet(name, sheet)
        self.found, self.labels = parts(self.px, tol=tol, min_px=min_px)
        regs, self.every = texel_regions(d, self.size, self.size)
        self.regs = glove_regions(d, regs, self.size, self.size, self.labels)

    def own_garment(self, i):
        return GARMENT.get(self.regs[i], self.regs[i])

    def share_out(self):
        """A texel two garments draw (PRIORITY gave it to the skates) goes to the garment that shows its colour area most on
        screen (garment_hits): Corn's flared trousers move with the skate bone at the bottom, so his whole trouser colour had
        become "skates"."""
        labels, regs = self.labels, self.regs
        shared = [i for i, rs in enumerate(self.every) if labels[i] >= 0 and regs[i] != "gloves"
                  and len({GARMENT.get(r, r) for r in rs}) > 1]
        if not shared:
            return
        votes, own = {}, {}
        for (i, g), n in garment_hits(self.name, self.size).items():
            if labels[i] >= 0 and g:
                votes.setdefault(labels[i], Counter())[g] += n
                own.setdefault(i, Counter())[g] += n
        for i in shared:
            # the texel's own screen pixels when it shows enough (OUTFIT12: Beat's black
            # shoulders went with his black trousers' area), else its colour area's
            v = own.get(i) if sum(own.get(i, {}).values()) >= 4 else votes.get(labels[i])
            if v:
                best = max(sorted(self.every[i]), key=lambda r: v[GARMENT.get(r, r)])
                if v[GARMENT.get(best, best)]:
                    regs[i] = best

    def garments(self):
        """Each pixel's garment: its own region's, else its area's main one (an area mostly not drawn, e.g. one colour shared
        with the sheet's unused background, still gives its drawn pixels their garment: Combo's trousers had been dropped
        whole)."""
        per_area = [Counter() for _ in self.found]
        for i, k in enumerate(self.labels):
            if k >= 0 and self.regs[i]:
                per_area[k][self.own_garment(i)] += 1
        main = [c.most_common(1)[0][0] if c and sum(c.values()) >= 0.3 * self.found[k][1] else None
                for k, c in enumerate(per_area)]
        self.garment = [None] * len(self.labels)
        for i, k in enumerate(self.labels):
            if k >= 0 and self.regs[i]:
                self.garment[i] = self.own_garment(i)
            elif k >= 0 and main[k]:
                self.garment[i] = main[k]
        self.main = [m or (c.most_common(1)[0][0] if c else None) for m, c in zip(main, per_area)]

    def shirt_hem(self, hem_tol):
        """The shirt's hem, pixel by pixel: trousers pixels drawn on the hips / waist, of an area of the shirt's main colour (the
        colour of the area with the most "top" pixels) are the shirt (Clutch's maroon is one area over his shirt's hem, his
        flames and his boots). Only when the trousers are another colour (Cube's top and trousers are one navy: her hips had
        gone to the top, a red spot on her butt in OUTFIT12) = no area of the shirt's colour on the thighs (Clutch's maroon is
        on his hips and boots only)."""
        found, labels, garment = self.found, self.labels, self.garment
        tops, self.hem = Counter(labels[i] for i, g in enumerate(garment) if g == "top"), set()
        thighs = Counter(labels[i] for i, g in enumerate(garment)
                         if g == "trousers" and self.regs[i] and self.regs[i].endswith("thigh"))
        ref = found[tops.most_common(1)[0][0]][0] if tops else None
        if ref and any(n >= 50 and dist(found[k][0], ref) <= hem_tol for k, n in thighs.items()):
            ref = None
        self.shirt = ref
        for i, g in enumerate(garment) if ref else ():
            # (drawn on the hips at all: Clutch's hem shares its texels with his maroon
            # boots, which then follow the shirt)
            if g == "trousers" and self.every[i] & {"hips", "waist"} and dist(found[labels[i]][0], ref) <= hem_tol:
                garment[i] = "top"
                self.hem.add(i)   # (no speck rule: a few texels stretched over the whole hem)

    def split(self, speck):
        """The sub-areas [colour, pixels, garment, {region: pixels}]: each colour area, per garment."""
        cnt = Counter((self.labels[i], g) for i, g in enumerate(self.garment) if g)
        vid, self.subs, self.new = {}, [], [-1] * len(self.labels)
        for i, g in enumerate(self.garment):
            if not g:
                continue
            k = self.labels[i]
            if cnt[(k, g)] < speck and {g, self.main[k]}.isdisjoint(("skates", "gloves")) and i not in self.hem:
                g = self.main[k]   # specks only move between arms / top / trousers (OUTFIT5: skate leaks)
            if (k, g) not in vid:
                vid[(k, g)] = len(self.subs)
                self.subs.append([self.found[k][0], 0, g, Counter()])
            v = self.new[i] = vid[(k, g)]
            self.subs[v][1] += 1
            if self.regs[i]:
                self.subs[v][3][self.regs[i]] += 1

    def group(self, colour_tol):
        """The groups [garment, colour, pixels, [sub-areas], {region: pixels}]: one garment's sub-areas of a similar colour. A
        skin-toned group on the arms / top / legs (bare arms, neck, back, thighs: Beat's forearms, Rhyth's arms, back and thighs)
        is "skin", not a garment; gloves too (the hand models cover Combo's bare forearms). Before the hem rule, so a top's main
        colour is its garment's."""
        self.groups = []
        for v, (c, n, g, rc) in enumerate(self.subs):
            one = [g, c, n, [v], Counter(rc)]
            same = next((grp for grp in self.groups if grp[0] == g and (dist(grp[1], c) <= colour_tol or shade(grp[1], c))), None)
            if same:
                absorb(same, one)
            else:
                self.groups.append(one)
        for g in self.groups:
            if g[0] in ("arms", "top", "trousers", "gloves") and is_skin(g[1]):
                g[0] = "skin"

    def join_shirt(self, hem_tol):
        """The shirt's hem (on the hips / waist) and short sleeves (shoulders / upper arms): a trousers or arms group mostly
        there, of the main top group's colour, joins it (per colour area, not per group: Clutch's maroon is his shirt on the hips
        and his flames on the shins, one trousers group)."""
        near = {"trousers": ("hips", "waist"),
                "arms": ("right shoulder", "left shoulder", "right upper arm", "left upper arm")}
        for t in [g for g in self.groups if g[0] in near]:
            # only into the shirt's main colour (the biggest top group): Boogie's navy trousers
            # had joined her navy collar
            best = max([g for g in self.groups if g[0] == "top"], key=lambda g: g[2], default=None)
            if not best or dist(best[1], t[1]) > hem_tol:
                continue
            if t[0] == "trousers" and self.shirt is None:   # (the trousers are the shirt's colour too: Cube's navy hips)
                continue
            for v in list(t[3]):
                n, rc = self.subs[v][1], self.subs[v][3]
                if sum(k for r, k in rc.items() if r in near[t[0]]) < 0.6 * max(1, sum(rc.values())):
                    continue
                t[3].remove(v)
                t[2] -= n
                t[4].subtract(rc)
                absorb(best, [None, None, n, [v], rc])
            t[4] += Counter()   # drop the zero counts
            if not t[3]:
                self.groups.remove(t)

    def join_boots(self, hem_tol):
        """Tall boots: a trousers group mostly on the shins, of the main skates colour, joins the skates (Sugar's teal boots were
        half trousers); never the trousers' biggest group (most pixels on screen: Corn's teal trousers = his skates' teal, and
        his red flames take more of the sheet)."""
        hits = texel_hits(self.name, self.size)

        def screen(g):
            subs = set(g[3])
            return sum(n for i, n in hits.items() if self.new[i] in subs)
        trousers = [g for g in self.groups if g[0] == "trousers"]
        biggest = max(trousers, key=screen, default=None)
        for t in [g for g in trousers if g is not biggest]:
            there = sum(v for r, v in t[4].items() if r.endswith("shin"))
            if there < 0.6 * max(1, sum(t[4].values())):
                continue
            # only into the skates' main colour (most on screen): Corn's red flames had
            # joined a red skates group (their own bottom, drawn by the skate bone)
            best = max([g for g in self.groups if g[0] == "skates"], key=screen, default=None)
            if best and dist(best[1], t[1]) <= hem_tol:
                absorb(best, t)
                self.groups.remove(t)

    def join_details(self, detail_tol):
        """Details (under MAIN_PX) join the nearest main part of their garment when close or a shade of it (OUTFIT4: the collar's
        green strip was a detail, never recoloured; OUTFIT12: with 100 the skates' details joined their main colour and took its
        new hue), else a main part of another garment in the same colour (Poison Jam's shorts: a trousers detail in his overalls'
        navy, the overalls on the top and arms), neighbouring garments first (Beat's black chest spot by his shoulders had joined
        his black trousers: a trousers-coloured spot on the shoulder)."""
        mains = [g for g in self.groups if g[2] >= MAIN_PX]
        for t in [g for g in self.groups if g[2] < MAIN_PX]:
            best = min([g for g in mains if g[0] == t[0]], key=lambda g: dist(g[1], t[1]), default=None)
            if not (best and (dist(best[1], t[1]) <= detail_tol or shade(best[1], t[1]))):
                near = NEIGHBOURS.get(t[0], ())
                cand = [g for g in mains if g[0] not in ("skin", "skates") and dist(g[1], t[1]) <= LINK_TOL]
                best = None if t[0] in ("skin", "skates") else \
                    min(cand, key=lambda g: (near.index(g[0]) if g[0] in near else len(near), dist(g[1], t[1])), default=None)
            if best:
                absorb(best, t)
                self.groups.remove(t)

    def fill_edges(self, edge):
        """Edge pixels: drawn by the model but in no part (antialiased edges between two colours, too mixed for any area; small
        areas) join a neighbouring main part **of their own region's garment** within `edge` px, the closest colour (OUTFIT4:
        green pixels around the logo; OUTFIT5: dark marks left on the hips, red / blue leaking into the skates)."""
        new, groups, subs = self.new, self.groups, self.subs
        sub_group = {v: gi for gi, g in enumerate(groups) for v in g[3] if g[2] >= MAIN_PX}   # (main parts' sub-areas only)
        edge_sub = {}
        frontier = [i for i, v in enumerate(new) if v in sub_group]
        for _ in range(edge):
            nxt = []
            for i in frontier:
                for j in around(i, self.size):
                    if not (0 <= j < len(new) and new[j] < 0 and self.regs[j] and self.px[j][3]):
                        continue
                    own = self.own_garment(j)
                    cands = [sub_group[new[k]] for k in around(j, self.size)
                             if 0 <= k < len(new) and new[k] in sub_group and groups[sub_group[new[k]]][0] == own]
                    if not cands:
                        continue
                    gi = min(cands, key=lambda c: dist(groups[c][1], self.px[j][:3]))
                    if gi not in edge_sub:
                        edge_sub[gi] = len(subs)
                        subs.append([groups[gi][1], 0, groups[gi][0], Counter()])
                        groups[gi][3].append(edge_sub[gi])
                        sub_group[edge_sub[gi]] = gi
                    new[j] = edge_sub[gi]
                    subs[edge_sub[gi]][1] += 1
                    groups[gi][2] += 1
                    nxt.append(j)
            frontier = nxt


def outfit_parts(name, sheet=None, tol=36, min_px=40, colour_tol=45, speck=60, hem_tol=24, detail_tol=45, edge=6):
    """The outfit's parts: colour areas that the body mesh shows, **split per pixel by the
    garment its body region belongs to** (one texture area can serve trousers, gloves and
    shoulders: OUTFIT2), grouped by garment and similar colour; then trouser groups of a
    shirt's colour join the shirt (its hem is drawn on the hips). Returns px, sub-areas
    [(colour, pixels, garment)], labels (per pixel: sub-area or -1), groups [(garment,
    colour, pixels, [sub-areas], {region: pixels})]. Sub-areas under `speck` pixels go
    to their area's main garment. After: outfit_parts.sheet (the sheet), .every (per texel,
    the regions drawing it), .sub_regions (per sub-area, {region: pixels})."""
    a = BodyAreas(name, sheet, tol, min_px)
    a.share_out()
    a.garments()
    a.shirt_hem(hem_tol)
    a.split(speck)
    a.group(colour_tol)
    a.join_shirt(hem_tol)
    a.join_boots(hem_tol)
    a.join_details(detail_tol)
    a.fill_edges(edge)
    a.groups.sort(key=lambda g: (g[0], -g[2]))
    outfit_parts.sheet, outfit_parts.every = a.sheet, a.every
    outfit_parts.sub_regions = [rc for _, _, _, rc in a.subs]
    return a.px, [(c, n, g) for c, n, g, _ in a.subs], a.new, a.groups


def recolour_parts(px, labels, groups, colours):
    """px with part g's pixels in colours[g] (r, g, b), each pixel scaled by its brightness
    relative to the part's colour (keeps shading and antialiased edges)."""
    owner = {}
    for g, rgb in colours.items():
        for k in groups[g][3]:
            owner[k] = (rgb, max(groups[g][1]) or 1)
    out = []
    for p, v in zip(px, labels):
        if v in owner:
            rgb, top = owner[v]
            f = min(1.5, max(p[:3]) / top) if top >= 40 else 1.0   # black parts: the flat colour
            out.append(tuple(min(255, int(c * f)) for c in rgb) + (p[3],))
        else:
            out.append(p)
    return out


def level_layout(size, block, levels):
    """[(level size, byte offset in the sheet data, blocks per side)] for the stored levels."""
    out, off = [], 0
    for k in range(max(1, levels)):
        n = size >> k
        if n < 1:
            break
        nb = max(1, n // 4)
        out.append((n, off, nb))
        off += nb * nb * block
    return out


def garment_mains(main_parts, labels=None, name=None):
    """Per garment, the index of its biggest part (its main colour). Recolouring only that
    keeps the details (logos, stripes, flames, skate parts: OUTFIT11 painted every part of a
    garment and lost them all). With labels + the character's name, "biggest" = most
    pixels on screen (texel_hits), else on the sheet."""
    if labels is not None and name:
        hits = texel_hits(name, int(len(labels) ** 0.5))
        sub = {v: k for k, g in enumerate(main_parts) for v in g[3]}
        area = [0] * len(main_parts)
        for i, n in hits.items():
            k = sub.get(labels[i])
            if k is not None:
                area[k] += n
    else:
        area = [g[2] for g in main_parts]
    best = {}
    for k, g in enumerate(main_parts):
        if g[0] not in best or area[k] > area[best[g[0]]]:
            best[g[0]] = k
    return sorted(best.values())


LINK_ORDER = ("top", "trousers", "arms", "gloves", "skates")
LINK_TOL, LINK_BRIGHT = 30, 96


def garment_colours(main_parts, labels, name, colours):
    """{part index: rgb} for a {garment: rgb} choice: each garment's main colour, plus the
    parts of other garments **of the same material** (vanilla colour within LINK_TOL), in
    LINK_ORDER (the first garment wins): the Immortals' bandages are one grey on the top,
    legs and hands, Roboy's metal one grey on the top, arms and legs, Poison Jam's scales
    one blue (OUTFIT12). A dark main colour (brightest channel under LINK_BRIGHT) links only
    a top with its arms (Poison Jam's navy overalls): Beat's trousers, gloves and skates are
    one black but separate garments, Cube's top and trousers one navy. Skates never link."""
    mains = garment_mains(main_parts, labels, name)
    by_garment = {main_parts[k][0]: k for k in mains}
    return linked_colours(main_parts, [(by_garment[g], colours[g]) for g in LINK_ORDER
                                       if g in by_garment and g in colours])


def linked_colours(main_parts, picks):
    """{part index: rgb} for [(part index, rgb)] (in order; the first pick wins): each
    picked part, plus the linked parts of other garments (garment_colours)."""
    want = {}
    for m, rgb in picks:
        if m in want:
            continue
        want[m] = rgb
        gar, ref = main_parts[m][0], main_parts[m][1]
        for k, g in enumerate(main_parts):
            if k in want or g[0] in ("skin", "skates", gar) or gar == "skates" or dist(g[1], ref) > LINK_TOL:
                continue
            # (a dark top and its sleeves still link: Poison Jam's navy overalls are his top
            # and the straps / arm bands his arms, one navy; no other dark links)
            # (an accessory of a part's colour is that part at any brightness: the Doom
            # Riders' navy coat tails)
            if max(ref) >= LINK_BRIGHT or {gar, g[0]} == {"top", "arms"} or g[0] == "accessory":
                want[k] = rgb
    return want


# Per character, the parts the outfit menu lists (to-do 27): [(menu name, selectors[, "nolink"])].
# Skates stay vanilla for now (they will get their own parts: wheels, details, ...).
# A selector picks sub-areas (outfit_parts' colour areas per garment):
#   "top"                the garment's main group (most on screen: garment_mains)
#   "top=edf529"         the garment's group closest to that vanilla colour
#   "top~ffcd00/60"      every sub-area of the garment within 60 (default 40) of the colour
#                        ("*~..." any garment but skin; skates too: Zero Beat's joints)
#   ...@forearm,hand     only sub-areas mostly on regions whose name contains a word
# A part's selectors claim their sub-areas first (in list order; no later part takes them),
# "flat": each colour of the part gets the new colour at full strength (Clutch's sleeves:
# two shades of teal become one colour, not two stripes). Then each part (unless "nolink") also takes the unclaimed main groups of its material
# (linked_colours: same vanilla colour within LINK_TOL, other garments, no skin / skates).
CHAR_PARTS = {
    # (his butt / shoulders and wristbands / sleeves share texels: one black part, user
    # 2026-10-12, instead of OUTFIT16's UV moves)
    "Beat": [("Shirt", "top"), ("Trousers/Arm pads/Gloves", "trousers arms gloves"),
             ("Back logo 1", "top=44433e"), ("Back logo 2", "top=d1d1d4"), ("Front logo outline", "top=005c72"),
             ("Front logo main/Front skate lights", "top=00d09c skates=00ce9b")],   # (body groups 19, 21, 18, 20 + 9)
    "Bis": [("Dress", "top"), ("Stockings", "trousers=29558b"), ("Stocking stripes", "trousers~39a5f6/80"),
            ("Sleeves", "gloves=e1f6f9"), ("Bra", "top=e33442")],
    "Clutch": [("Shirt", "top"), ("Trousers", "trousers"), ("Flames", "trousers=e38a02"),
               ("Sleeves", "arms=23505d", "flat"), ("Sleeve stripes", "arms=6ab2ac"),
               ("Jewelry", "accessory=d39800")],   # (his gold chain: accessory 1)
    "Combo": [("Vest", "top"), ("Trousers", "trousers"), ("Jewelry", "gloves=ffcd00 *~ffcd00/80")],
    "Corn": [("Jacket", "top=515451"), ("Shirt", "top=edf529"), ("Trousers/hat", "trousers"),
             ("Flames", "trousers=a50418 skates=aa0018 top=700a18"), ("Gloves", "gloves")],
    "Cube": [("Top", "top"), ("Trousers", "trousers=182c40 top@upper,hips"), ("Belt", "trousers=62716a"),
             ("Gloves", "gloves")],
    "Galam": [("Shirt", "top"), ("Trousers", "trousers"), ("Gloves", "gloves top=4a485a"),   # (body group 10: with the gloves)
              ("Shirt logo", "top=393043"), ("Logo outline", "top=fefefe"),
              ("Lenses/Rings/Shirt back detail", "arms=ffae00 top=ffae00")],   # (body groups 1, 16: with the head's lenses)
    # (jacket and trousers share texels: one suit)
    "Gouji": [("Suit", "top=222223 trousers arms=202429"), ("Shirt", "top=ededed")],
    # (user, OUTFIT26 legends: the helmet's teal = the collar, armband and skirt bottom (body
    # groups 0, 25, 34); its orange stripe = their secondary (2, 4, 6); the helmet dots = the logos (24))
    "Gum": [("Dress", "top"), ("Leg warmers", "trousers=73aaa4"),
            ("Bands", "trousers=313b40", "nolink"),
            ("Helmet main/Collar main/Armband main/Skirt Bottom&Back", "arms=386573 top=386573 trousers=458d87"),
            ("Helmet stripe secondary/Armband secondary/Collar secondary", "arms=f07c01 arms=966623 arms=6a7573"),
            ("Front/Back logos/Helmet dots", "top=02b9b3"),
            ("Skirt details", "trousers=b3ceb8")],
    # (jacket and trousers share texels on the forearms: one suit)
    "HellMets": [("Suit", "top=182029 trousers"), ("Chest", "top=ddf531"), ("Gloves", "arms=9d201c")],
    "Immortal": [("Shorts", "skin~726859/20"), ("Suspenders/Jewelry", "arms=fddd00 top=fedd00")],
    "Jazz": [("Top", "arms"), ("Trousers", "trousers skates=ccd0b7"), ("Gloves", "gloves"),
             ("Scarf green", "top~626d22/12 accessory~626d22/12"),
             ("Scarf yellow", "top~b0c441/12 accessory~b0c441/12")],   # (group 15 + the tails, accessories 0-1: a chessboard)
    "LShocker": [("Pink", "top=cc005a"), ("Blue", "top=497894")],
    "NTank": [("Suit", "arms"), ("Helmet/Gloves", "top=939083 arms=939083", "nolink"), ("Internals", "gloves"),
              ("Visor", "top=fef100")],
    "PJam": [("Overalls", "top=102029"), ("Scales/Mask", "gloves skates=2978ab"), ("Shoulder spikes", "top=ac3418"),
             ("Arm bands", "arms=807f80"), ("Hair/Logo", "top=bafd29")],   # (the spikes: vanilla; body group 17: the hair)
    "Sugar": [("Top", "top"), ("Trousers", "trousers"), ("Sleeves", "arms"), ("Gloves", "gloves"),
              ("Stars/Pockets/Flames", "*~fce218/50")],
    "TypeB": [("Armour", "gloves *~e5e5e5/40 *~c3c8cc/20"), ("Exo-skeleton", "top=616061"), ("Trim", "top=20659c"),
              ("Crown", "top=fe9500")],   # (his spike crown: accessory 0)
    # (Outlines: the strap squares' and "E"'s outlines, the hoodie holes' outlines and its
    # inside: the shorts' brown drawn on the hoodie)
    "Yoyo": [("Hoodie", "top"), ("Strap", "top=ff9500"), ("Shorts/Gloves", "trousers gloves arms=29240b@forearm,hand"),
             ("Outlines", "trousers=29240f@chest,neck,waist,shoulder,upper arms=29240b@shoulder,upper")],
    "YoyoB": [("Hoodie", "top"), ("Strap", "top=cd0018"), ("Shorts/Gloves", "trousers gloves arms=2c250b@forearm,hand"),
              ("Outlines", "trousers=30270f@chest,neck,waist,shoulder,upper arms=2c250b@shoulder,upper")],
    "ZeroBeat": [("Body", "top=525452 trousers=525452"), ("Dark joints", "gloves=313431 trousers=313431"),
                 ("Light joints", "top=bbb9b2"), ("Eyes", "top=08fafe")],   # (not "*~": the skates' greys too)
    "pots": [("Shirt", "top=10445a"), ("Jacket/trousers", "trousers")],
    # (body groups 19, 25: the bright pink outlines (~) claim first, the darker pink fill is the rest)
    "rapid99": [("Jacket/Gloves", "top gloves=201831"), ("Stockings", "trousers"), ("Shorts", "trousers=00697b"),
                ("Logo outline/stripe outline", "*~e80d81/40"),
                ("Logo main/Short stripes/skates secondary", "top=e80d81 trousers=e70e82 skates=ac1362")],
    "soda": [("Jacket", "top"), ("Trousers", "trousers"), ("Gloves", "gloves")],
    "typea": [("Body", "top"), ("Dark metal", "arms=424b42 gloves=424b42"),
              ("Hat main/Claws", "gloves=003b69")],   # (body group 5: the claws)
}
# Skate parts (first pass, 2026-10-14, user away: the two biggest skate colour groups no other
# part takes, "Skates" and "Skates 2"; group numbers = the *_body_groups.png tiles; for the user
# to rename / regroup). They come **last** in the menu (menu_index: body, head, then these), so
# the menu positions saved before them (JSRFOUTF.SAV) keep their parts.
SKATE_PARTS = {
    "Beat": [("Skates", "skates=292821"), ("Skates 2", "skates=696962")],   # (body groups 5, 6)
    "Bis": [("Skates", "skates=108492"), ("Skates 2", "skates=cdcccd")],   # (body groups 6, 7)
    "Clutch": [("Skates", "skates=203c51"), ("Skates 2", "skates=821800")],   # (body groups 9, 10)
    "Combo": [("Skates", "skates=181518"), ("Skates 2", "skates=727472")],   # (body groups 3, 4)
    "Corn": [("Skates", "skates=6ad9dd"), ("Skates 2", "skates=014061")],   # (body groups 5, 6)
    "Cube": [("Skates", "skates=2a3031"), ("Skates 2", "skates=62706a")],   # (body groups 1, 2)
    "Galam": [("Skates", "skates=8a2831"), ("Skates 2", "skates=c4c5c5")],   # (body groups 3, 4)
    "Gouji": [("Skates", "skates=292018"), ("Skates 2", "skates=aba9ab")],   # (body groups 2, 3)
    "Gum": [("Skates", "skates=517d82"), ("Skates 2", "skates=9baaa4")],   # (body groups 7, 8)
    "HellMets": [("Skates", "skates=f5a100"), ("Skates 2", "skates=949594")],   # (body groups 5, 6)
    "Immortal": [("Skates", "skates=fedd00"), ("Skates 2", "skates=cccbcc")],   # (body groups 4, 5)
    "Jazz": [("Skates", "skates=191c19"), ("Skates 2", "skates=686868")],   # (body groups 7, 8)
    "LShocker": [("Skates", "skates=d4d1cc"), ("Skates 2", "skates=4a7895")],   # (body groups 3, 4)
    "NTank": [("Skates", "skates=cccccc"), ("Skates 2", "skates=281411")],   # (body groups 11, 12)
    "PJam": [("Skates", "skates=cdcdcd"), ("Skates 2", "skates=bbfe29")],   # (body groups 6, 7)
    "Sugar": [("Skates", "skates=0085a3"), ("Skates 2", "skates=cdcccc")],   # (body groups 6, 7)
    "TypeB": [("Skates", "skates=616061")],   # (body groups 1)
    "Yoyo": [("Skates", "skates=f6c202"), ("Skates 2", "skates=949494")],   # (body groups 9, 10)
    "YoyoB": [("Skates", "skates=f58104"), ("Skates 2", "skates=949594")],   # (body groups 15, 16)
    "ZeroBeat": [("Skates", "skates=525452"), ("Skates 2", "skates=222422")],   # (body groups 1, 2)
    "pots": [("Skates", "skates=ffffff"), ("Skates 2", "skates=292820")],   # (body groups 7, 8)
    "rapid99": [("Skates", "skates=201831"), ("Skates 2", "skates=9b0052")],   # (body groups 8, 9)
    "soda": [("Skates", "skates=203c4a"), ("Skates 2", "skates=52686a")],   # (body groups 4, 5)
    "typea": [("Skates", "skates=033c6a"), ("Skates 2", "skates=9c9d94")],   # (body groups 6, 7)
}


def body_entries(name):
    """The body sheet's menu entries: CHAR_PARTS, then SKATE_PARTS."""
    return CHAR_PARTS.get(name, []) + SKATE_PARTS.get(name, [])


# The head and its accessories (to-do 27, 2026-10-12): parts of the head sheet, which item 1
# models 1-4 (the head variants) draw (head_parts; garment "head" / "skin"; selectors as in
# CHAR_PARTS). From offline renders (outfit_render.py <name> --head-groups). Not listed:
# Clutch (face only), the Noise Tanks (their head models draw a spark texture; the hood is
# the body), Zero Beat (his head is on the body sheet: his ring = Light joints). Cube's
# head is on her body sheet: one table with the body (build).
HEAD_PARTS = {
    "Beat": [("Hair", "head=942400"), ("Lenses", "head=007082")],
    "Bis": [("Hair", "head=10a4c4"), ("Headphones", "head=cccdcc")],
    "Combo": [("Hair/Facial hair", "head=31599c"), ("Sunglasses", "head=939193")],
    "Corn": [("Cap", "head=295459"), ("Cap logo", "head=ebf429"), ("Hair", "head=fed918")],   # (83644b: the cap's shadow, vanilla)
    # (Cube, head on the body sheet: her grey face a9a5a0 is next to the silver hair aba9a6;
    # the navy eye patch, sub-area 8, draws the trousers' texels: the trousers; the red
    # stitches draw the skates' red trim: vanilla, as the skates; the lips are the hair's area)
    "Cube": [("Hair", "head=a39c41"), ("Silver hair", "head~aba9a6/8", "nolink"),
             ("Trousers", "head#8", "nolink")],
    "Galam": [("Lenses/Rings/Shirt back detail", "head=ffc500"), ("Lens mesh", "head=ff6600"), ("Goggle frame", "head=cc1e62")],
    # (the sunglasses' upper half is the beard's colour group: its sub-areas, a dark shade of
    # the sunglasses' colour; the scarf is accessory 0, its grey creases unlabelled: "shades")
    "Gouji": [("Sunglasses", "head=583715"), ("Sunglasses", "head#6,13,34,52,59,94,99", "nolink", "dark"),
              ("Beard", "head=2a1515 head=382f29"), ("Scarf", "head=ebeceb head=d9d7d6", "shades")],
    "Clutch": [("Hair", "head=6a0000")],   # (his spiky hair: accessory 0)
    # (her real hair is the orange fringe f4b100; the teal strands, accessories 0 and 1, go
    # with the helmet; the lower lip, ef8b1d, is a lighter shade of the stripe outline's colour)
    "Gum": [("Hair", "head=f4b100"), ("Helmet main/Collar main/Armband main/Skirt Bottom&Back", "head=386472"),
            ("Helmet stripe", "head=d3d9ab"), ("Front/Back logos/Helmet dots", "head=02bab6"),
            ("Helmet stripe secondary/Armband secondary/Collar secondary", "head=ab5708"),
            ("Helmet stripe secondary/Armband secondary/Collar secondary", "head=ef8b1d", "nolink", "light"),
            ("Headphones", "head=626562")],   # (292829: the headphones' black lines, and her eyes)
    "HellMets": [("Helmet", "head=f5a000"), ("Stripe", "head=f63001"), ("Bolts", "head=012945"),
                 ("Visor", "head=53c9e5"), ("Mask", "head=a4bdc4")],
    # (the hat's black group also holds the eye hole's outline: the hat's sub-areas only)
    "Immortal": [("Hat", "head#42,60,64"), ("Hat band", "skin=726859")],
    "Jazz": [("Hair", "head=fefefe"), ("Lipstick", "head=08898b")],
    # (her scarf, accessory 0, draws the same yellow / grey striped texels as her hair clip)
    "LShocker": [("Hair", "head=fe5093"), ("Eye patch", "head=202320"), ("Scarf/Hair clip yellow", "head=fdff00"),
                 ("Scarf/Hair clip grey", "head=636063")],
    "PJam": [("Scales/Mask", "head=2978ab"), ("Helmet band", "head=c5c6c5"), ("Hair/Logo", "head=bcfe29"),
             ("Mask number", "head#10")],   # (the dark blue "1" on his forehead: a sub-area of the mask's group)
    "Sugar": [("Hair", "head=fade19"), ("Headband", "head=0085a3")],
    "TypeB": [("Armour", "head=e5e6e6"), ("Teeth/Eyes", "head=8bffee")],
    "Yoyo": [("Hair", "head=6fa900"), ("Glasses", "head=e51c00"), ("Lenses", "head=2a0905")],
    "YoyoB": [("Hair", "head=72ad00"), ("Glasses", "head=e61c00"), ("Lenses", "head=290801")],
    "pots": [("Frames", "head=edeaed"), ("Left lens", "head=51d529"), ("Right lens", "head=f59d00")],
    "rapid99": [("Hair/Eye makeup", "head=00989b")],
    "soda": [("Goggles", "head=173740"), ("Lenses", "head=ccfd4a"), ("Hair", "head=e55d00")],
    # (head group 15, 09202a: a dark shade of the hat's colour)
    "typea": [("Hat main/Claws", "head=214762"), ("Hat main/Claws", "head=09202a", "nolink", "dark"), ("Hat stripe", "head~2b6787/10"), ("Body", "head=9c9d94"),
              ("Eyes", "head=ffa500")],
}
# Body sub-areas kept vanilla (selectors; no part takes them, not even by a link): the
# front of Gum's boots (cream top band, teal stripes, black front) had taken the dress,
# leg warmers and bands colours (OUTFIT24); the plain teal back stays "Leg warmers"
VANILLA_AREAS = {
    "Gum": "trousers#74,75,87,93,95,105,112,145,146,147,154",
}
# (a head part named like a body part is that part: Roboy's face is his "Body", A.KU.MU's
# helmet his "Armour"; one menu entry, one colour, both sheets: menu_index)
MENU_COLOURS = ["ff2020", "2040ff", "20e020", "ffd000", "ff00ff", "00e0e0", "ff8000", "ffffff"]
SEL_TOL = 40
FILL_TOL, FILL_STEPS = 30, 20
SPLIT_GROW = 4
DARK = 0.3
LIGHT = 0.4
# Near-black contrast rule (user, 2026-10-13): a part coloured near-black (brightest channel
# <= NEAR_BLACK) turns its dark details light (CONTRAST_GREY, flat) so outlines and seams stay
# visible. A detail = a connected area of dark (<= DETAIL_DARK), unrecoloured pixels, at most
# DETAIL_MAX px, with >= DETAIL_SHARE of its border on that one part (seams between two parts
# and big vanilla black areas stay as they are), and darker than DETAIL_REL × the part's
# vanilla colour. Parts already near-black in vanilla get none (their dark-on-dark shading
# was never meant to show: Beat's black trousers).
NEAR_BLACK, CONTRAST_GREY = 64, (205, 205, 205)
DETAIL_DARK, DETAIL_MAX, DETAIL_SHARE, DETAIL_REL = 80, 1500, 0.6, 0.6


def dark_rgb(c):
    """The "dark" flag's colour (integer maths, as the in-game core: q * 3 / 10)."""
    return tuple(q * round(DARK * 10) // 10 for q in c)


def light_rgb(c):
    """The "light" flag's colour: towards white (q + (255 - q) * 4 / 10)."""
    return tuple(q + (255 - q) * round(LIGHT * 10) // 10 for q in c)


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def select(sel, name, groups, found, labels, mains, every, claimed=()):
    """The sub-areas (ids) a CHAR_PARTS selector picks. "@regions" splits sub-areas per
    pixel (Beat's black wristbands and shoulder pads are one texture area): the matching
    pixels get a new sub-area id (appended to found, labels changed in place)."""
    sel, _, where = sel.partition("@")
    gar_of = {v: g[0] for g in groups for v in g[3]}
    if "#" in sel:   # sub-area ids (Cube's eye patch: the trousers' colour, its own area)
        vs = [int(v) for v in sel.partition("#")[2].split(",")]
    elif "~" in sel:
        gar, _, col = sel.partition("~")
        col, _, tol = col.partition("/")
        ref, tol = _rgb(col), int(tol or SEL_TOL)
        vs = [v for v in gar_of if (gar_of[v] == gar or gar == "*" and gar_of[v] != "skin")
              and dist(found[v][0], ref) <= tol]
    else:
        gar, _, col = sel.partition("=")
        cand = [g for g in groups if g[0] == gar]
        if not cand:
            raise ValueError(f"{name}: no {gar} group for {sel}")
        if col:
            ref = _rgb(col)
            g = min(cand, key=lambda g: dist(g[1], ref))
        else:
            g = next((m for m in mains if m[0] == gar), None) or max(cand, key=lambda g: g[2])
        vs = list(g[3])
    if not where:
        return vs
    words = where.split(",")
    split = {}
    vs = set(vs) - set(claimed)   # (never re-split what an earlier part took)
    for i, v in enumerate(labels):
        if v in vs and any(any(w in r for w in words) for r in every[i]):
            if v not in split:
                split[v] = len(found)
                found.append((found[v][0], 0, found[v][2]))
                outfit_parts.sub_regions.append({})
                for g in groups:   # (the new sub-area stays in its group: links, colour)
                    if v in g[3]:
                        g[3].append(split[v])
            labels[i] = split[v]
            c, n, gg = found[split[v]]
            found[split[v]] = (c, n + 1, gg)
    # + undrawn pixels of the same areas next to them (SPLIT_GROW px): texture filtering
    # and the mip levels blend a drawn texel with its neighbours (OUTFIT16: a red outline
    # around Cube's hip texels, whose undrawn neighbours stayed her top's red)
    size = int(len(labels) ** 0.5)
    back = {n: v for v, n in split.items()}
    frontier = [i for i, v in enumerate(labels) if v in back]
    for _ in range(SPLIT_GROW):
        nxt = []
        for i in frontier:
            for j in around(i, size):
                if 0 <= j < len(labels) and labels[j] == back[labels[i]] and not every[j]:
                    labels[j] = labels[i]
                    nxt.append(j)
        frontier = nxt
    return list(split.values())


class MenuParts:
    """menu_parts, step by step: which menu entry (index in `entries`) each sub-area belongs to (`claimed`; None: kept vanilla)
    and each entry's sub-areas (`picked`)."""

    def __init__(self, name, head):
        self.name, self.head = name, head
        if head:
            self.px, found, labels, self.groups = head_parts(name)
            self.sheet, self.every = head_parts.sheet, head_parts.every
            outfit_parts.sub_regions = [Counter() for _ in found]   # (no body regions)
            self.main = [g for g in self.groups if g[2] >= MAIN_PX]
            self.mains = sorted(self.groups, key=lambda g: -g[2])
            self.entries = HEAD_PARTS[name]
        else:
            self.px, found, labels, self.groups = outfit_parts(name)
            self.sheet, self.every = outfit_parts.sheet, outfit_parts.every
            self.main = [g for g in self.groups if g[2] >= MAIN_PX]
            self.mains = [self.main[k] for k in garment_mains(self.main, labels, name)]
            self.entries = body_entries(name)
        self.found, self.labels = list(found), list(labels)
        self.claimed, self.picked, self.lead = {}, [[] for _ in self.entries], {}

    def select(self, sel):
        return select(sel, self.name, self.groups, self.found, self.labels, self.mains, self.every, self.claimed)

    def take(self, e, v):
        self.claimed[v] = e
        self.picked[e].append(v)

    def claim(self):
        """Every entry's selectors: the narrow ones ("~", "@", "#") first, then whole groups."""
        for s in ("" if self.head else VANILLA_AREAS.get(self.name, "")).split():   # (kept vanilla: no part, no link)
            for v in self.select(s):
                self.claimed[v] = None
        for narrow in (True, False):
            for e, (label, sels, *flags) in enumerate(self.entries):
                for n, s in enumerate(sels.split()):
                    if any(c in s for c in "~@#") != narrow:
                        continue
                    for v in self.select(s):
                        if n == 0:
                            self.lead.setdefault(e, v)   # (links go by the first selector's colour)
                        if v not in self.claimed:
                            self.take(e, v)

    def link(self):
        """The main groups of a part's colour join it, per sub-area."""
        for e, (label, sels, *flags) in enumerate(self.entries):
            if "nolink" in flags or not self.picked[e]:
                continue
            gar, ref = next(g for g in self.groups if self.lead.get(e, self.picked[e][0]) in g[3])[:2]
            for g in self.main:
                if g[0] in ("skin", "skates", gar) or gar == "skates" or dist(g[1], ref) > LINK_TOL:
                    continue
                # (an accessory of a part's colour is that part at any brightness: the Doom
                # Riders' navy coat tails)
                if max(ref) >= LINK_BRIGHT or {gar, g[0]} == {"top", "arms"} or g[0] == "accessory":
                    for v in g[3]:
                        if v not in self.claimed and dist(self.found[v][0], ref) <= 2 * LINK_TOL:
                            self.take(e, v)

    def fill_holes(self):
        """Pixels in no colour area (outfit_parts: areas under min_px, edges past `edge` px) next to a part, in its colour
        (within FILL_TOL), join it (Jazz's trousers kept light specks at the bottom). A "Hair..." part: also every shade of its
        hue, its shadows (the Love Shockers' darker pink streaks stay a darker shade of the new colour). Head sheet: not across
        head / accessory texels (Gum's helmet had spread into her hair strands)."""
        px, labels, found, size = self.px, self.labels, self.found, int(len(self.labels) ** 0.5)
        hole_of = {}   # (part) -> new sub-area id
        frontier = [i for i, v in enumerate(labels) if self.claimed.get(v) is not None]
        for _ in range(FILL_STEPS):
            nxt = []
            for i in frontier:
                e, ref = self.claimed[labels[i]], found[labels[i]][0]
                hair = self.entries[e][0].startswith("Hair") or "shades" in self.entries[e][2:]
                for j in around(i, size):
                    if not (0 <= j < len(labels) and labels[j] == -1 and px[j][3]):
                        continue
                    c = px[j][:3]
                    if not (dist(c, ref) <= FILL_TOL or hair and (shade(c, ref) or grey(c, ref))):
                        continue
                    if self.head and self.every[i] and self.every[j] and self.every[i].isdisjoint(self.every[j]):
                        continue
                    if e not in hole_of:
                        hole_of[e] = len(found)
                        found.append((ref, 0, found[labels[i]][2]))
                        outfit_parts.sub_regions.append({})
                        next(g for g in self.groups if labels[i] in g[3])[3].append(hole_of[e])
                        self.take(e, hole_of[e])
                    labels[j] = hole_of[e]
                    nxt.append(j)
            frontier = nxt

    def flat(self, sets):
        """One set per colour (within 12)."""
        out = []
        for v in (v for mine in sets for v in mine):
            same = next((f for f in out if dist(self.found[f[0]][0], self.found[v][0]) <= 12), None)
            if same:
                same.append(v)
            else:
                out.append([v])
        return out

    def pieces(self):
        """(the recolour parts, the entry each one belongs to): one per entry and source group."""
        found, pieces, owner = self.found, [], []
        for e, vs in enumerate(self.picked):
            vs = set(vs)
            sets = [[v for v in g[3] if v in vs] for g in self.groups]
            for mine in self.flat(sets) if "flat" in self.entries[e][2:] else filter(None, sets):
                g = next(g for g in self.groups if mine[0] in g[3])
                colour = g[1] if len(mine) == len(g[3]) else found[max(mine, key=lambda v: found[v][1])][0]
                rc = Counter()
                for v in mine:
                    rc.update(outfit_parts.sub_regions[v])
                pieces.append([g[0], tuple(colour), sum(found[v][1] for v in mine), mine, rc])
                owner.append(e)
        return pieces, owner


def menu_parts(name, head=False):
    """The outfit menu's parts, resolved: (px, labels, pieces, owner). pieces are recolour
    parts in the groups' format [garment, colour, pixels, [sub-areas], {region: pixels}] (one
    per part and source group; colour = its biggest sub-area's), owner[k] = the menu part
    (index in CHAR_PARTS[name]) piece k belongs to. Narrow selectors ("~", "@", "#") claim first,
    then whole groups, then the links (per sub-area: within LINK_TOL * 2 of the part's colour
    too, so Rhyth's darker teal ankles stay with her skates). head: the head sheet's parts
    (head_parts, HEAD_PARTS; menu_parts.sheet = the sheet)."""
    m = MenuParts(name, head)
    menu_parts.sheet = m.sheet
    m.claim()
    m.link()
    m.fill_holes()
    return m.px, m.labels, *m.pieces()


def head_parts(name, tol=36, min_px=40, colour_tol=45):
    """The head's colour areas (to-do 27: hair, hats, helmets, goggles, face), as
    outfit_parts gives the body's: (px, found, labels, groups); garment "head" (or "skin"),
    only areas the head models draw. head_parts.sheet: the sheet."""
    d = player_dat(name)
    meshes, sheet = head_models(d)
    if not meshes:
        raise ValueError(f"{name}: no head model")
    px, size, block, sheet = load_sheet(name, sheet)
    head_parts.sheet = sheet
    drawn = [False] * (size * size)
    every = [set() for _ in drawn]   # who draws each texel: "head" / "accessory" (@ selectors)
    for kind, ms in (("head", meshes), ("accessory", [(v, t) for s, v, t in accessory_models(d) if s == sheet])):
        for verts, tris in ms:   # (+ the accessories on this sheet: Clutch's hair, the Love Shockers' scarf)
            for t in tris:
                for i in tri_texels(verts, t, size, size):
                    drawn[i] = True
                    every[i].add(kind)
    head_parts.every = every
    # + the texels the rendered heads show (thin UV strips: the Immortals' hat is drawn by
    # triangles too narrow on the sheet for tri_texels; Gum's hair strands too)
    accs = [(v, t) for s, v, t in accessory_models(d) if s == sheet]
    for kind, ms in (("head", [meshes]), ("accessory", [[m] for m in accs])):
        for group in ms:   # (each accessory alone: they all sit at their own origin)
            if not group:
                continue
            g = [(v, t, 0, "head") for v, t in group]
            for view in rasterise(g, 200, 200) + rasterise(g, 200, 200, side=True):
                for _, u, v, _ in view.values():
                    i = texel(u, v, size)
                    drawn[i] = True
                    every[i].add(kind)
    head_parts.drawn = drawn
    found, labels = parts(px, tol=tol, min_px=min_px)
    n = Counter(v for i, v in enumerate(labels) if v >= 0 and drawn[i])
    keep = {v for v, c in n.items() if c >= 4}
    labels = [v if v in keep else -1 for v in labels]
    groups = []
    for v in sorted(keep, key=lambda v: -n[v]):
        c = found[v][0]
        for g in groups:
            if dist(g[1], c) <= colour_tol or shade(g[1], c):
                g[2] += found[v][1]
                g[3].append(v)
                break
        else:
            groups.append(["head", c, found[v][1], [v], Counter()])
    for g in groups:
        if is_skin(g[1]):
            g[0] = "skin"
    found = [(c, k, "head") for c, k, _ in found]
    return px, found, labels, groups


def menu_index(name):
    """{menu part name: position}: the body's parts (CHAR_PARTS), then the head's (HEAD_PARTS)
    not named like a body part (those are the body part: one entry, both sheets)."""
    out = {}
    for label, *_ in CHAR_PARTS.get(name, []) + HEAD_PARTS.get(name, []) + SKATE_PARTS.get(name, []):
        out.setdefault(label, len(out))
    return out


def menu_colours(name, colours, head=False):
    """(px, labels, pieces, {piece: rgb}) for a choice per menu part ({menu name: rgb}, or
    a list by menu position, menu_index); head: the head sheet's (HEAD_PARTS)."""
    px, labels, pieces, owner = menu_parts(name, head)
    d = player_dat(name)
    if name in HEAD_PARTS and head_models(d)[1] == body_sheet(d):
        # (Cube: the head on the body sheet: a sub-area can span both; the head's parts keep
        # the texels only the head draws, the body's those only the body draws: the skates'
        # red is the colour of her eye patch's stitches)
        heads = {items(d, items(d, 0)[MODELS][0])[k][0] for k in HEADS}
        size = int(len(labels) ** 0.5)
        every = [False] * (size * size)   # (every non-head model: texel_regions skips the skates)
        for b, _, _, verts, tris in body_models(d):
            if b not in heads:
                for t in tris:
                    for i in tri_texels(verts, t, size, size):
                        every[i] = True
        if not head:
            head_parts(name)
        drawn = head_parts.drawn
        labels = [-1 if (every[i] and not drawn[i] if head else drawn[i] and not every[i]) else v
                  for i, v in enumerate(labels)]
    entries = HEAD_PARTS[name] if head else body_entries(name)
    menu_colours.owner, menu_colours.entries = owner, entries   # (tools/outfit_picker.py)
    if isinstance(colours, list):
        colours = {label: colours[i % len(colours)] for label, i in menu_index(name).items()}
    want = {k: colours[entries[e][0]] for k, e in enumerate(owner) if entries[e][0] in colours}
    for k, e in enumerate(owner):   # ("dark": a dark shade of the part's colour: Gouji's upper sunglasses)
        if k in want and "dark" in entries[e][2:]:
            c = want[k] if isinstance(want[k], tuple) else _rgb(want[k])
            want[k] = dark_rgb(c)
        if k in want and "light" in entries[e][2:]:   # ("light": towards white: Gum's lower lip)
            c = want[k] if isinstance(want[k], tuple) else _rgb(want[k])
            want[k] = light_rgb(c)
    # near-black parts: their dark details turn light (one extra flat piece, colour 0 = flat)
    near = {e for e, (label, *_) in enumerate(entries) if label in colours
            and max(colours[label] if isinstance(colours[label], tuple) else _rgb(colours[label])) <= NEAR_BLACK}
    if near:
        det = [i for e, idx in contrast_details(px, labels, pieces, owner).items() if e in near for i in idx]
        if det:
            labels, new = list(labels), max(labels) + 1
            for i in det:
                labels[i] = new
            pieces = pieces + [["detail", (0, 0, 0), len(det), [new], {}]]
            want[len(pieces) - 1] = CONTRAST_GREY
    return px, labels, pieces, want


def contrast_details(px, labels, pieces, owner):
    """{menu entry index: [pixel indices]}: each part's dark details (NEAR_BLACK rule):
    connected areas of dark pixels in no piece, small, mostly bordered by that part."""
    size = int(len(labels) ** 0.5)
    part_of = {v: owner[k] for k, p in enumerate(pieces) for v in p[3]}
    top = {}   # (each part's vanilla brightness: its biggest piece's brightest channel)
    for k, p in sorted(enumerate(pieces), key=lambda kp: kp[1][2]):
        top[owner[k]] = max(p[1])
    dark = [labels[i] not in part_of and px[i][3] and max(px[i][:3]) <= DETAIL_DARK for i in range(len(labels))]
    seen, out = [False] * len(labels), {}
    for s0 in range(len(labels)):
        if not dark[s0] or seen[s0]:
            continue
        comp, stack, border = [], [s0], Counter()
        seen[s0] = True
        while stack:
            i = stack.pop()
            comp.append(i)
            x = i % size
            for j in ((i - 1) if x else -1, (i + 1) if x < size - 1 else -1, i - size, i + size):
                if 0 <= j < len(labels):
                    if dark[j]:
                        if not seen[j]:
                            seen[j] = True
                            stack.append(j)
                    else:
                        border[part_of.get(labels[j])] += 1   # (None: vanilla / not a part)
        if len(comp) > DETAIL_MAX or not border:
            continue
        e, n = border.most_common(1)[0]
        if e is not None and n >= DETAIL_SHARE * sum(border.values()) and top[e] > NEAR_BLACK \
                and max(max(px[i][:3]) for i in comp) <= DETAIL_REL * top[e]:
            out.setdefault(e, []).extend(comp)
    return out


# Engine v2 (in-game menu, docs/outfits_context.md "In-game plan"): each recolour piece is
# driven by one menu part's colour through a mode
MODE_NORMAL, MODE_DARK, MODE_LIGHT, MODE_CONTRAST = 0, 1, 2, 3
HEAD_OFF = 1 << 20   # (Cube: head sub-area ids on the shared sheet)


def sheet_pieces(name):
    """[(sheet, labels, pieces, pmap)], one per sheet the menu recolours: pieces as
    menu_parts', pmap[k] = (menu position (menu_index), mode) of piece k. The near-black
    rule's details are one MODE_CONTRAST piece per menu part (on when its colour is
    near-black). Cube's head shares her body sheet: one job."""
    idx = menu_index(name)
    jobs = []
    for head in (False, True):
        if head and name not in HEAD_PARTS:
            continue
        px, labels, pieces, _ = menu_colours(name, {}, head=head)
        sheet, owner, entries = menu_parts.sheet, menu_colours.owner, menu_colours.entries
        pmap = []
        for e in owner:
            flags = entries[e][2:]
            pmap.append((idx[entries[e][0]], MODE_DARK if "dark" in flags else MODE_LIGHT if "light" in flags
                         else MODE_NORMAL))
        det = {}
        for e, pix in contrast_details(px, labels, pieces, owner).items():
            det.setdefault(idx[entries[e][0]], []).extend(pix)
        labels, pieces = list(labels), list(pieces)
        new = max(labels) + 1
        for m, pix in sorted(det.items()):
            for i in pix:
                labels[i] = new
            pieces.append(["detail", (0, 0, 0), len(pix), [new], {}])
            pmap.append((m, MODE_CONTRAST))
            new += 1
        if jobs and jobs[0][0] == sheet:   # (Cube) the head's texels into the body's job
            s0, bl, bp, bm = jobs[0]
            own = {v for p in pieces for v in p[3]}
            bl = list(bl)
            for i, v in enumerate(labels):
                if v in own:
                    bl[i] = v + HEAD_OFF
            jobs[0] = (s0, bl, bp + [[g, c, k, [v + HEAD_OFF for v in vs], r] for g, c, k, vs, r in pieces], bm + pmap)
        else:
            jobs.append((sheet, labels, pieces, pmap))
    return jobs


def piece_colours(pmap, menu):
    """{piece: (r, g, b)} for menu colours {menu position: (r, g, b)} (unlisted = vanilla),
    as the in-game core computes them."""
    out = {}
    for k, (m, mode) in enumerate(pmap):
        c = menu.get(m)
        if c is None:
            continue
        if mode == MODE_DARK:
            c = dark_rgb(c)
        elif mode == MODE_LIGHT:
            c = light_rgb(c)
        elif mode == MODE_CONTRAST:
            if max(c) > NEAR_BLACK:
                continue
            c = CONTRAST_GREY
        out[k] = tuple(c)
    return out


def menu_rgb(name, picks):
    """picks ({menu name: rgb} or a list by menu position, cycled) -> {menu position: rgb}."""
    idx = menu_index(name)
    if isinstance(picks, list):
        return {i: picks[i % len(picks)] for i in idx.values()}
    return {idx[label]: c for label, c in picks.items()}


TRAIL = "Trail"   # spec "colours" label: the character's trail colour (in-game: menu slot 15, recolour.c TRAIL_SLOT)


def custom_colours(spec):
    """spec["colours"] as {file name: {menu part: (r, g, b)}} (None without it); in-game
    names (Garam, Roboy) are accepted too, and an unknown character or part name is an error."""
    if "colours" not in spec:
        return None
    from trails import parse_rgb, characters
    from chars import DISPLAY
    files = {c.lower(): c for c in characters()}
    files.update({n.lower(): files[f] for f, n in DISPLAY.items() if f in files})
    out = {}
    for who, picks in spec["colours"].items():
        char = files.get(who.lower())
        if char is None or char not in CHAR_PARTS:
            raise SystemExit(f"colours: unknown character {who!r}")
        names = menu_index(char)
        for label in picks:
            if label not in names and label != TRAIL:
                raise SystemExit(f"colours: {who} has no part {label!r} (parts: {', '.join(names)})")
        out[char] = {label: parse_rgb(c) for label, c in picks.items()}
    return out
