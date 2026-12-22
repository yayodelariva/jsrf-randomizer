#!/usr/bin/env python3
"""End credits (docs/credits.md): add a block of names to the staff roll.

The roll is 5 pre-drawn 1024 x 1024 DXT3 sheets, Media/Ending/tex_<lang>.dat (Eng = Frn = Ger = Spa; Jpn its own),
drawn as 10 strips of 512 x 1024 (sheet n // 2, left / right half by n % 2) stacked into one column 10240 tall
(code 0x72760 / 0x723f0). Adding a block: the column's content runs move up into its larger blank gaps (whole
4-pixel block rows: the DXT3 blocks are copied as they are), the block is drawn just before "Created by Smilebit",
and everything from "Thanks for playing!" on stays where it is (the roll's last screen, at scroll 10728).
The block's letters are the credits' own, cut from the sheets (names: the name column's size; the message: the
role labels' size); the digits 3 4 5 7 the column never has come from jetfont (straightened, scaled).

Usage:
  credits.py preview <out.png> [lang]   the new column (and the old one beside it)
  credits.py write <out_dir>            tex_Eng / Frn / Ger / Spa / Jpn.dat with the block (= files())
  credits.py glyphs <out.png>           the harvested letters
"""
import os
import struct
import sys

from PIL import Image, ImageChops

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from trails import items  # noqa: E402

ENDING = os.path.join(ROOT, "extracted", "Media", "Ending")
FONT = os.path.join(ROOT, "extracted", "Media", "Font", "jetfont.dat")
LANGS = ("Eng", "Frn", "Ger", "Spa", "Jpn")
W, STRIP, STRIPS = 512, 1024, 10
BR = 4                                   # (DXT block rows)

# --- the block (user, 2026-11-22): a big title, the message (the role labels' size), the supporters in columns ---
TITLE = [("JSRF Randomizer", 1.6), ("by YayodelaRiva", 1.25)]   # (text, scale of the name size)
MESSAGE = ["This project wouldn't have been possible", "without the help and support of all of you!"]
NAMES = ["chein405", "Fatalr0ck", "Silent Lumina", "B3nkh0", "olo_ili", "JonIsDifferent", "Miku_ds", "Beee231",
         "ycarcomed", "7thAce", "Fusecv", "Neodos", "DigitalDuck", "basedsaiya", "wiisports", "Merihel", "SlowCream"]    # (drawn sorted, ignoring case)
COLS = 4                                 # (names per row, in alphabetical order left to right, top to bottom)
NAME_SCALE = 0.7                         # (the supporters' size against the roll's names; smaller = more fit, user 2026-12-14)

CX = 245                                 # (the roll's centre line: between the role labels and the names)
NAME_X, ROLE_RIGHT = 247, 242            # (the name column's left edge; role labels end here, right-aligned)
LINE = 23                                # (line pitch, both sizes)
GAP_MIN = 64                             # (no section gap is squeezed below this: vanilla 74-78)
LAST_TOP = 9768                          # (the roll's last screen: column rows 9768 .. 10240, strip 9's 552 ..)

# --- glyph sources: (column row of the line's top, text); name lines x 245..512 (threshold 40),
# role lines x 0..244 (threshold 140: the small letters touch) ---
P0L = ["Masayoshi Kikuchi", "Masayoshi Yokoyama", "Keiichiro Maeda", "Yuji Takii", "Takahiro Tabata", "Norihisa Iwasaki",
       "Tadashi Okuda", "Satoshi Kawase", "Ryuta Ueda", "Yuichi Higuchi", "Yusuke Ichikawa", "Daisuke Tomoda",
       "Masamitsu Hayashi", "Minobu Fujii", "Miho Takayanagi", "Tomokazu Honma", "Hiroyuki Arai", "Chisai Abe",
       "Hiromi Kawamata", "Yosuke Karasawa", "Yuji Saito", "Yukie Shimizu", "Kazuhisa Hasuoka", "Outa Sano",
       "Kentaro Yamamoto", "Toshiharu Kume", "Hiromasa Kaneko", "Kentaro Tomii", "Yoshiaki Hattori", "Yuichi Okazaki"]
NAME_LINES = {1178: "Eric Haze", 1223: 'Brian "MonkeyMan"', 1270: "Darwin Yamamoto", 1316: "Jason E Cavalier AKA",
              1546: "Naoko Noguchi", 1682: "Carlos PARDO", 1728: "Julien Lasserre", 1774: "LIVENEAU patrick",
              1934: 'Luca "Seil2" Orlandini', 1980: 'Christian "Blef"', 2554: "Music 2001."}
ROLE_LINES = {
    4: "Director", 96: "Chief Planner", 142: "Planner", 348: "Chief Graphic Designer &", 372: "Scenario",
    418: "Character Graphic Designer", 556: "Level Graphic Designer", 809: "Chief Programmer", 855: "Programmer",
    2118: "Wave Master Inc.", 2140: "Music Producer & Creator", 2163: "Sound Effects & Voice over",
    2186: "Sound Producer & License", 2279: "London Unit Creator", 2302: "New York Unit Creator",
    2325: "Los Angels Unit Creator", 2371: "Tokyo Unit Creator",
    6502: "Links DigiWorks Inc.", 6525: "Producer", 6548: "Supervisor", 6571: "Recording Engineer",
    6594: "Lead Editor", 6617: "Editor", 6640: "Editor", 6801: "SEGA OF JAPAN", 6847: "Test:", 6870: "Team Manager",
    6916: "Lead Tester", 6939: "Assistant Lead Tester", 6962: "Assistant Lead Tester", 7008: "Quality Assurance:",
    7031: "Team Manager", 7054: "Lead Tester", 7100: "Package&Manual:", 7123: "Team Manager",
    7145: "Editor (Japanese version)", 7170: "Designer (Japanese version)", 7194: "Designer",
    7216: "(Multi language version)", 7240: "Editor", 7262: "(Multi language version)", 7309: "Marketing:",
    7332: "PR:", 7355: "Product Management:", 7447: "SEGA OF AMERICA", 7493: "PD:", 7516: "VP of Product Development",
    7539: "Localization Manager", 7562: "Localization Producer", 7608: "Test:", 7631: "Lead Tester",
    7654: "Assistant Lead Tester", 7677: "Assistant Lead Tester", 7723: "Marketing:",
    7746: "Group Director of Marketing", 7769: "Product Manager", 7792: "Associate Product Manager",
    7838: "Director of Creative", 7861: "Services", 7907: "PR Manager", 7953: "Publishing Partnership",
    7976: "Manager", 8022: "Senior Advertising Manager", 8045: "Media Specialist", 8091: "Special Thanks:",
    8231: "SEGA OF EUROPE", 8277: "Director of Product", 8300: "Department", 8346: "Producer",
    8391: "Producer's Manager", 8438: "Head of Product Marketing", 8484: "European Product Manager",
    8530: "Lead Tester", 8691: "Special Thanks", 9128: "Assistant Producer", 9268: "Executive Producer",
    9452: "Producer"}
JETFONT_DIGITS = {"3": 0, "4": 1, "5": 2, "7": 4}   # (jetfont item 3, the row at y 342-361: 3 4 5 6 7 8 9 A B ...)
JF_SLANT = 0.21                                       # (its italic: x shift per pixel up)


# ---------------------------------------------------------------- file + column

def sheets(d):
    """File offsets of the 5 textures' pixel data (after the 32-byte headers)."""
    out = []
    for o, s in items(d, 0):
        h = struct.unpack_from("<8I", d, o)
        assert h[5] == 1024 and h[6] == 0x106 and s == 32 + 1024 * 1024, h
        out.append(o + 32)
    assert len(out) == 5
    return out


def block_row(d, offs, r):
    """Byte range (start, end) of column block row r (512 px = 128 DXT3 blocks)."""
    s, rr = divmod(r, STRIP // BR)
    o = offs[s // 2] + rr * 4096 + (s % 2) * 2048
    return o, o + 2048


def column(d):
    """The column, 512 x 10240 RGBA."""
    offs = sheets(d)
    col = Image.new("RGBA", (W, STRIP * STRIPS))
    for i, o in enumerate(offs):
        im = Image.frombytes("RGBA", (1024, 1024), d[o:o + 1024 * 1024], "bcn", 2)
        col.paste(im.crop((0, 0, 512, 1024)), (0, 2 * i * STRIP))
        col.paste(im.crop((512, 0, 1024, 1024)), (0, (2 * i + 1) * STRIP))
    return col


def runs(flags, base=0):
    out, i = [], 0
    while i < len(flags):
        if flags[i]:
            s = i
            while i < len(flags) and flags[i]:
                i += 1
            out.append((base + s, base + i))
        else:
            i += 1
    return out


# ---------------------------------------------------------------- glyphs

class Glyphs:
    def __init__(self, col):
        self.a = col.getchannel("A")
        self.rgb = col.convert("RGB")
        self.px = self.a.load()
        self.name, self.role = {}, {}
        self.harvest(NAME_LINES | self.p0_lines(), 245, 512, 40, self.name)
        self.harvest(ROLE_LINES, 0, 244, 140, self.role)
        self.fallbacks()

    def lines(self, x0, x1, y0, y1, th):
        px = self.px
        return runs([any(px[x, y] > th for x in range(x0, x1)) for y in range(y0, y1)], y0)

    def segs(self, x0, x1, ya, yb, th):
        px = self.px
        return runs([any(px[x, y] > th for y in range(ya, yb)) for x in range(x0, x1)], x0)

    def p0_lines(self):
        ls = self.lines(245, 512, 0, STRIP, 40)
        assert len(ls) == len(P0L), len(ls)
        return {a: t for (a, b), t in zip(ls, P0L)}

    def harvest(self, table, x0, x1, th, out):
        """out[ch] = (score, RGBA crop, x offset of the crop from the letter's left edge, top - baseline, width)."""
        px = self.px
        tops = {}
        for st in range(STRIPS):
            for a, b in self.lines(x0, x1, st * STRIP, (st + 1) * STRIP, th):
                tops[a] = (a, b)
        self.gaps = getattr(self, "gaps", {})
        gl, sp = [], []
        for y, text in table.items():
            a, b = tops[min(tops, key=lambda t: abs(t - y))]   # (the table's rows: threshold 40's line tops)
            assert abs(a - y) <= 3, (y, a)
            sg = self.segs(x0, x1, a, b, th)
            chars = text.replace(" ", "")
            assert len(sg) == len(chars), (y, text, len(sg))
            bottoms = []
            for s, e in sg:
                rows = [yy for yy in range(a, b) if any(px[x, yy] > th for x in range(s, e))]
                bottoms.append(rows[-1] + 1)
            base = max(set(bottoms), key=bottoms.count)
            k = 0
            words = text.split(" ")
            ends = set()
            for w in words[:-1]:
                k += len(w)
                ends.add(k - 1)
            for i, ((s, e), ch) in enumerate(zip(sg, chars)):
                if i + 1 < len(sg):
                    (sp if i in ends else gl).append(sg[i + 1][0] - e)
                left = (s + sg[i - 1][1]) // 2 if i else s - 2
                right = (e + sg[i + 1][0] + 1) // 2 if i + 1 < len(sg) else e + 2
                lg = s - sg[i - 1][1] if i else 9
                rg = sg[i + 1][0] - e if i + 1 < len(sg) else 9
                score = min(lg, rg)
                y0, y1 = a - 3, b + 3
                crop = self.rgb.crop((left, y0, right, y1)).convert("RGBA")
                crop.putalpha(self.a.crop((left, y0, right, y1)))
                cur = out.get(ch)
                if cur is None or score > cur[0]:
                    out[ch] = (score, crop, left - s, y0 - base, e - s)
        med = lambda v: sorted(v)[len(v) // 2]
        self.gaps[id(out)] = (med(gl), med(sp))

    def fallbacks(self):
        n, r = self.name, self.role
        # name-size 3 4 5 7: jetfont's (straightened, scaled to the column's 2)
        two = n["2"]
        for ch, k in JETFONT_DIGITS.items():
            n[ch] = jetfont_digit(k, two)
        # "_": a bar as thick as the letters' strokes, under the baseline
        h = 2
        bar = Image.new("RGBA", (12, h), (255, 255, 255, 255))
        n["_"] = (0, bar, 0, 1, 12)
        # role "!": "l"'s stem cut above the baseline + "i"'s dot under it
        sc, l, lx, lt, lw = r["l"]
        sc, i, ix, it, iw = r["i"]
        ia = i.getchannel("A")
        dot_rows = runs([any(ia.getpixel((x, y)) > 60 for x in range(ia.width)) for y in range(ia.height)])
        d0, d1 = dot_rows[0]
        g = l.copy()
        base = -lt                                        # (the baseline's row in the crop)
        dh = d1 - d0
        ImageChops_clear(g, base - dh - 2, base)
        dot = i.crop((0, d0, i.width, d1))
        g.alpha_composite(dot, (max(0, (g.width - dot.width) // 2 + (lx - ix) // 2), base - dh))
        r["!"] = (0, g, lx, lt, lw)
        # role "j": the name-size "j" scaled to the role letters' x-height
        if "j" not in r:
            r["j"] = scaled(n["j"], xheight(r) / xheight(n))
        if "F" not in r:
            raise SystemExit("no role-size F")

    def text(self, s, role):
        """RGBA image of s and the baseline's row in it."""
        tab = self.role if role else self.name
        g, sp = self.gaps[id(tab)]
        pieces, x = [], 0
        for k, ch in enumerate(s):
            if ch == " ":
                x += sp - g
                continue
            _, crop, ox, top, w = tab[ch]
            pieces.append((crop, x + ox, top))
            x += w + g
        x -= g
        top = min(t for _, _, t in pieces)
        bot = max(t + c.height for c, _, t in pieces)
        left = min(0, min(px for _, px, _ in pieces))
        right = max(x, max(px + c.width for c, px, _ in pieces))
        im = Image.new("RGBA", (right - left, bot - top), (0, 0, 0, 0))
        for crop, px, t in pieces:
            lighten(im, crop, px - left, t - top)
        return im, -top, -left, x            # (image, baseline row, x of the pen's start, advance)


def ImageChops_clear(im, y0, y1):
    a = im.getchannel("A")
    a.paste(0, (0, max(0, y0), im.width, max(0, y1)))
    im.putalpha(a)


def lighten(dst, src, x, y):
    """Paste src at (x, y) keeping the brighter / more opaque pixel (overlapping letter edges)."""
    box = (x, y, x + src.width, y + src.height)
    cur = dst.crop(box)
    dst.paste(ImageChops.lighter(cur, src), box)


def xheight(tab):
    _, crop, ox, top, w = tab["x"] if "x" in tab else tab["o"]
    a = crop.getchannel("A")
    rows = runs([any(a.getpixel((x, y)) > 100 for x in range(a.width)) for y in range(a.height)])
    return rows[0][1] - rows[0][0]


def scaled(g, f):
    sc, crop, ox, top, w = g
    nw, nh = max(1, round(crop.width * f)), max(1, round(crop.height * f))
    return (0, crop.resize((nw, nh), Image.LANCZOS), round(ox * f), round(top * f), round(w * f))


def jetfont_digit(k, ref):
    """jetfont item 3's digit k of the 3..9 row, straightened and scaled to the column's "2" (ref)."""
    d = open(FONT, "rb").read()
    o, s = items(d, 0)[3]
    at = Image.frombytes("RGBA", (512, 512), d[o + 32:o + 32 + 512 * 512], "bcn", 2)
    row = at.crop((0, 337, 512, 365))
    a = row.getchannel("A")
    cells = runs([any(a.getpixel((x, y)) > 60 for y in range(a.height)) for x in range(a.width)])
    # straighten: x' = x + slant * (y - baseline) (the top moves left)
    h = row.height
    sh = row.transform((row.width + 12, h), Image.AFFINE, (1, -JF_SLANT, JF_SLANT * h, 0, 1, 0), Image.BICUBIC)
    a2 = sh.getchannel("A")
    cells = runs([any(a2.getpixel((x, y)) > 60 for y in range(h)) for x in range(sh.width)])
    s0, e0 = cells[k]
    rows = runs([any(a2.getpixel((x, y)) > 60 for x in range(s0, e0)) for y in range(h)])
    r0, r1 = rows[0][0], rows[-1][1]
    g = sh.crop((s0 - 1, r0 - 1, e0 + 1, r1 + 1))
    # scale to the column's 2: same cap height
    _, rc, rox, rtop, rw = ref
    ra = rc.getchannel("A")
    rr = runs([any(ra.getpixel((x, y)) > 60 for x in range(ra.width)) for y in range(ra.height)])
    cap = rr[-1][1] - rr[0][0]
    f = cap / (r1 - r0)
    g = g.resize((max(1, round(g.width * f)), max(1, round(g.height * f))), Image.LANCZOS)
    # white on the letters' 4 grey levels (as the sheets' DXT3 colours)
    al = g.getchannel("A").point(lambda v: min(255, int(v * 1.25)))
    g = Image.new("RGBA", g.size, (255, 255, 255, 0))
    g.putalpha(al)
    return (0, g, -round(f), rr[0][0] + rtop - round(f), g.width - 2 * round(f))


# ---------------------------------------------------------------- the block

def block(gl):
    """The new block, 512 wide RGBA (height a multiple of 4)."""
    rows = []                         # (image, x, baseline y)
    y = 8
    for text, f in TITLE:
        im, base, pen, adv = gl.text(text, False)
        if f != 1:
            im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
            base, pen, adv = round(base * f), round(pen * f), round(adv * f)
        y += round(LINE * f)
        rows.append((im, CX - adv // 2 - pen, y, base))
    y += LINE
    for line in MESSAGE:
        y += LINE
        im, base, pen, adv = gl.text(line, True)
        rows.append((im, CX - adv // 2 - pen, y, base))
    y += LINE
    # the names: a grid, each column as wide as its widest name, the columns spread evenly across the 512
    names = sorted(NAMES, key=str.lower)
    cells = []
    for nm in names:
        im, *m = gl.text(nm, False)
        if NAME_SCALE != 1:
            im = im.resize((round(im.width * NAME_SCALE), round(im.height * NAME_SCALE)), Image.LANCZOS)
            m = [round(v * NAME_SCALE) for v in m]
        cells.append((im, *m))
    pitch = max(round(LINE * NAME_SCALE), 1)
    ncol = min(COLS, len(names))
    widths = [max(c[0].width for c in cells[k::ncol]) for k in range(ncol)]
    gap = (W - 8 - sum(widths)) // max(1, ncol - 1) if ncol > 1 else 0
    if ncol > 1 and gap < 16:
        raise SystemExit(f"the names don't fit {ncol} columns ({sum(widths)} px): lower COLS")
    gap = min(gap, 48)
    total = sum(widths) + gap * (ncol - 1)
    x0 = min(max(CX - total // 2, 4), W - 4 - total)     # (centred, or as near as the 512 allows)
    lefts = [x0 + sum(widths[:k]) + gap * k for k in range(ncol)]
    for i, (im, base, pen, adv) in enumerate(cells):
        k = i % ncol
        if k == 0:
            y += LINE if i == 0 else pitch
        rows.append((im, lefts[k] + (widths[k] - im.width) // 2, y, base))
    h = y + 8
    h = (h + BR - 1) // BR * BR
    out = Image.new("RGBA", (W, h), (0, 0, 0, 0))
    for im, x, yb, base in rows:
        assert 0 <= x and x + im.width <= W, (x, im.width)
        lighten(out, im, x, yb - base)
    return out


# ---------------------------------------------------------------- layout

def layout(col, add_h):
    """[(old block row, new block row, n rows)] moves + the new block's block row + the gap cap (px).
    The roll stops on its last screen (scroll 10728: column rows LAST_TOP .. 10240), vanilla "Thanks for playing!",
    the SEGA logo and the copyright. The block takes that screen (centred where the Thanks section was); the Thanks
    section moves up into the block's old place, just before "Created by Smilebit" (strip 9, the first run from
    row 360), which follows it. To make room every content run above moves up into the column's larger gaps
    (each gap squeezed to the largest cap that fits, never below GAP_MIN); the sections keep their inner spacing."""
    a = col.getchannel("A")
    nbr = col.height // BR
    occ = [a.crop((0, r * BR, W, r * BR + BR)).getbbox() is not None for r in range(nbr)]
    seg = runs(occ)
    s9 = 9 * STRIP // BR
    ins = next(i for i, (s, e) in enumerate(seg) if s >= s9 + 360 // BR)       # "Created by"
    thx = next(i for i, (s, e) in enumerate(seg) if s >= LAST_TOP // BR)        # "Thanks for playing!"
    add = add_h // BR
    gmin = GAP_MIN // BR
    gaps = [seg[i][0] - seg[i - 1][1] for i in range(1, len(seg))]    # gaps[i - 1] = before seg i
    centre = (seg[thx][0] + seg[-1][1]) // 2
    blk = min(max(centre - add // 2, LAST_TOP // BR), nbr - add)     # (a tall block: kept inside the screen)
    assert blk >= LAST_TOP // BR and blk + add <= nbr, (blk, add)

    def squeeze(g, cap):
        return min(g, max(cap, gmin)) if g > gmin else g

    def place(cap):
        """New starts of every run: 0 .. ins - 1 (Producer) squeezed, then the Thanks section, then Created by
        + Smilebit (each with its own spacing); the end of the last."""
        new, y = {}, seg[0][0]
        for i in range(ins):
            if i:
                y += squeeze(gaps[i - 1], cap)
            new[i] = y
            y += seg[i][1] - seg[i][0]
        g = squeeze(gaps[ins - 1], cap)
        for part in (range(thx, len(seg)), range(ins, thx)):
            y += g
            for k, i in enumerate(part):
                if k:
                    y += gaps[i - 1]
                new[i] = y
                y += seg[i][1] - seg[i][0]
        return new, y + g

    for cap in range(max(gaps), gmin - 1, -1):
        new, end = place(cap)
        if end <= LAST_TOP // BR:
            break
    else:
        raise SystemExit(f"no room for the sections above the last screen")
    moves = [(seg[i][0], new[i], seg[i][1] - seg[i][0]) for i in range(len(seg))]
    return moves, blk, cap * BR


def apply(d, col, blk_img):
    """The file with the block (bytes)."""
    offs = sheets(d)
    moves, blk, cap = layout(col, blk_img.height)
    out = bytearray(d)
    nbr = col.height // BR
    first = min(m[0] for m in moves)
    last = max(m[0] + m[2] for m in moves)
    # clear every block row from the first content row to the anchor, then copy the runs and draw the block
    anc_row = max(max(m[1] + m[2] for m in moves), blk + blk_img.height // BR, last)
    empty = bytes(8) + struct.pack("<HHI", 0, 0xffff, 0x55555555)   # (vanilla's blank block: white, alpha 0)
    for r in range(first, anc_row):
        a, b = block_row(out, offs, r)
        out[a:b] = empty * 128
    for old, new, n in moves:
        for k in range(n):
            a, b = block_row(d, offs, old + k)
            c, e = block_row(out, offs, new + k)
            out[c:e] = d[a:b]
    for k in range(blk_img.height // BR):
        c, e = block_row(out, offs, blk + k)
        out[c:e] = encode_row(blk_img.crop((0, k * BR, W, k * BR + BR)))
    return bytes(out), moves, blk, cap


def encode_row(im):
    """128 DXT3 blocks of a 512 x 4 RGBA strip: 4-bit alpha; colour endpoints 0x0000 / 0xffff (the sheets')."""
    px = im.load()
    out = bytearray()
    for bx in range(0, W, 4):
        alpha = 0
        idx = 0
        for k in range(16):
            x, y = bx + k % 4, k // 4
            r, g, b, a = px[x, y]
            alpha |= (min(15, (a + 8) // 17)) << (4 * k)
            grey = (r + g + b) / 3 if a else 255          # (transparent = white, as vanilla's blank blocks)
            lvl = min(3, int(grey / 85 + 0.5))        # 0, 85, 170, 255
            idx |= (0, 2, 3, 1)[lvl] << (2 * k)        # (c0 = 0 black, c1 = 1 white, 2 = 1/3, 3 = 2/3)
        out += struct.pack("<QHHI", alpha, 0, 0xffff, idx)
    return bytes(out)


def build(lang):
    d = open(os.path.join(ENDING, f"tex_{lang}.dat"), "rb").read()
    col = column(d)
    gl = Glyphs(col if lang != "Jpn" else column(open(os.path.join(ENDING, "tex_Eng.dat"), "rb").read()))
    blk = block(gl)
    out, moves, b, cap = apply(d, col, blk)
    return d, out, blk, moves, b, cap


def files(out_dir):
    """{iso path: local file} of the 5 credit sheets with the block (rando_ingame.build ships them in every build;
    open_story's "credits" test key)."""
    d = os.path.join(out_dir, "credits")
    os.makedirs(d, exist_ok=True)
    out = {}
    for lang in ("Eng", "Jpn"):
        src, data, *_ = build(lang)
        for l2 in ((lang,) if lang == "Jpn" else ("Eng", "Frn", "Ger", "Spa")):
            assert l2 == lang or open(os.path.join(ENDING, f"tex_{l2}.dat"), "rb").read() == src
            local = os.path.join(d, f"tex_{l2}.dat")
            open(local, "wb").write(data)
            out[f"Media/Ending/tex_{l2}.dat"] = local
    return out


def main(argv):
    if len(argv) >= 3 and argv[1] == "preview":
        lang = argv[3] if len(argv) > 3 else "Eng"
        d, out, blk, moves, b, cap = build(lang)
        old, new = column(d), column(out)
        bg = Image.new("RGB", (W * 2 + 16, old.height), (40, 40, 40))
        for i, c in enumerate((old, new)):
            t = Image.new("RGBA", c.size, (0, 0, 0, 255))
            t.alpha_composite(c)
            bg.paste(t.convert("RGB"), (i * (W + 16), 0))
        bg.save(argv[2])
        print(f"{lang}: block {blk.height} px at column row {b * BR}; gaps squeezed to {cap} px; "
              f"{sum(1 for o, n, k in moves if o != n)} runs moved")
    elif len(argv) >= 3 and argv[1] == "write":
        os.makedirs(argv[2], exist_ok=True)
        for lang in ("Eng", "Jpn"):
            d, out, blk, moves, b, cap = build(lang)
            for l2 in ((lang,) if lang == "Jpn" else ("Eng", "Frn", "Ger", "Spa")):
                src = open(os.path.join(ENDING, f"tex_{l2}.dat"), "rb").read()
                assert src == d or l2 == "Jpn"
                open(os.path.join(argv[2], f"tex_{l2}.dat"), "wb").write(out)
            print(f"{lang}: block {blk.height} px at column row {b * BR}, gaps squeezed to {cap} px")
    elif len(argv) >= 3 and argv[1] == "glyphs":
        d = open(os.path.join(ENDING, "tex_Eng.dat"), "rb").read()
        gl = Glyphs(column(d))
        sheet = Image.new("RGBA", (1024, 120), (0, 0, 0, 255))
        for k, (tab, txt) in enumerate(((gl.name, "".join(sorted(gl.name))), (gl.role, "".join(sorted(gl.role))))):
            x = 4
            for ch in txt:
                _, crop, ox, top, w = tab[ch]
                sheet.alpha_composite(crop, (x, 20 + k * 50 + top + 20))
                x += crop.width + 4
        sheet.convert("RGB").resize((2048, 240), Image.NEAREST).save(argv[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
