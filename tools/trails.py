#!/usr/bin/env python3
"""Character trails (the light streaks from the skates when jumping at speed;
docs/characters.md "Trails").

Each Media/Player/<name>.dat is a MULT container whose **last item** is a NORM holding one
544-byte texture: id (u32), 12 zero bytes, u32 0, u32 0x20 (data offset), u32 0x105, u32 0,
then 512 bytes of **DXT1**: 32 x 32 pixels, a horizontal strip in the character's colour
fading to black (Beat yellow, Gum teal, Corn red, Gouji blue...). A recolour keeps the
strip's brightness gradient and replaces its colour.

Usage:
  trails.py                         every character's trail colour (the strip's brightest pixel)
  trails.py png <out.png>           all trails side by side
  trails.py build <spec.json>       {"name": "TRAIL1", "trails": {"Beat": "ff00ff", "Gum": "ffffff"}}
      builds an ISO (QS XBE unless "quicksave": false) with the recoloured .dat files.
"""
import glob
import json
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PLAYER_DIR = os.path.join(ROOT, "extracted", "Media", "Player")
SIZE, HEADER, W = 544, 32, 32


def items(d, base):
    """(start, size) of a MULT / NORM container's items: chained 16-byte headers
    (data offset, next header offset, size, 0), offsets from the container's start."""
    cnt = struct.unpack_from("<I", d, base + 4)[0]
    h, out = base + 16, []
    for _ in range(cnt):
        st, nx, sz, _ = struct.unpack_from("<4I", d, h)
        out.append((base + st, sz))
        h = base + nx
    return out


def trail_offset(d):
    """File offset of the trail texture (the last item's only entry)."""
    a = items(d, 0)[-1][0]
    if d[a:a + 4] != b"NORM":
        raise ValueError("last item isn't a NORM")
    b, s = items(d, a)[0]
    if s != SIZE or struct.unpack_from("<I", d, b + 20)[0] != HEADER:
        raise ValueError(f"no trail texture (entry of {s} bytes)")
    return b


def c565(c):
    return ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)


def to565(rgb):
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb)
    return (r * 31 + 127) // 255 << 11 | (g * 63 + 127) // 255 << 5 | (b * 31 + 127) // 255


def decode(data):
    """32 x 32 DXT1 -> rows of (r, g, b, a)."""
    px = [[None] * W for _ in range(W)]
    o = 0
    for by in range(0, W, 4):
        for bx in range(0, W, 4):
            c0, c1, idx = struct.unpack_from("<HHI", data, o)
            o += 8
            a, b = c565(c0), c565(c1)
            if c0 > c1:
                pal = [a, b, tuple((2 * x + y) / 3 for x, y in zip(a, b)), tuple((x + 2 * y) / 3 for x, y in zip(a, b))]
                alpha = [255] * 4
            else:
                pal = [a, b, tuple((x + y) / 2 for x, y in zip(a, b)), (0, 0, 0)]
                alpha = [255, 255, 255, 0]
            for k in range(16):
                i = idx >> (2 * k) & 3
                px[by + k // 4][bx + k % 4] = tuple(pal[i]) + (alpha[i],)
    return px


def dxt1_block(blk):
    """A 4-colour DXT1 block of 16 (r, g, b): its ends = the block's brightest and darkest pixel."""
    lum = [sum(p) for p in blk]
    c0, c1 = to565(blk[lum.index(max(lum))]), to565(blk[lum.index(min(lum))])
    if c0 < c1:
        c0, c1 = c1, c0
    if c0 == c1:
        return struct.pack("<HHI", c0, c1, 0)
    a, b = c565(c0), c565(c1)
    pal = [a, b, tuple((2 * x + y) / 3 for x, y in zip(a, b)), tuple((x + 2 * y) / 3 for x, y in zip(a, b))]
    idx = 0
    for k, p in enumerate(blk):
        i = min(range(4), key=lambda j: (p[0] - pal[j][0]) ** 2 + (p[1] - pal[j][1]) ** 2 + (p[2] - pal[j][2]) ** 2)
        idx |= i << (2 * k)
    return struct.pack("<HHI", c0, c1, idx)


def encode(px):
    """Rows of (r, g, b, a) -> 32 x 32 DXT1 (4-colour blocks; each block's ends are its
    brightest and darkest pixel)."""
    out = bytearray()
    for by in range(0, W, 4):
        for bx in range(0, W, 4):
            blk = [px[by + k // 4][bx + k % 4][:3] for k in range(16)]
            out += dxt1_block(blk)
    return bytes(out)


def colour(px):
    """The strip's colour: its brightest pixel."""
    return max((p[:3] for row in px for p in row), key=sum)


def recolour(data, rgb):
    """The 512 DXT1 bytes with the strip in colour rgb (brightness per pixel kept: each
    pixel's brightness relative to the brightest one scales the new colour)."""
    px = decode(data)
    top = max(max(p[:3]) for row in px for p in row) or 1
    new = [[tuple(c * max(p[:3]) / top for c in rgb) + (p[3],) for p in row] for row in px]
    return encode(new)


def parse_rgb(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def characters():
    return sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(PLAYER_DIR, "*.dat")))


def png(path):
    from PIL import Image, ImageDraw
    tiles = []
    for n in characters():
        d = open(os.path.join(PLAYER_DIR, f"{n}.dat"), "rb").read()
        try:
            b = trail_offset(d)
        except ValueError:
            continue
        im = Image.new("RGBA", (W, W))
        im.putdata([tuple(int(v) for v in p) for row in decode(d[b + HEADER:b + SIZE]) for p in row])
        tiles.append((n, im.resize((96, 96), Image.NEAREST)))
    out = Image.new("RGBA", (8 * 110, (len(tiles) + 7) // 8 * 120), (128, 128, 128, 255))
    dr = ImageDraw.Draw(out)
    for i, (n, im) in enumerate(tiles):
        x, y = i % 8 * 110, i // 8 * 120
        out.paste(im, (x + 5, y + 5), im)
        dr.text((x + 5, y + 103), n, fill=(0, 0, 0, 255))
    out.save(path)


def build(spec_path):
    from exits import make_iso
    spec = json.load(open(spec_path))
    name = spec["name"]
    out_dir = os.path.join(ROOT, "out", "layouts", name)
    os.makedirs(out_dir, exist_ok=True)
    extra = {}
    for n, rgb in spec["trails"].items():
        d = bytearray(open(os.path.join(PLAYER_DIR, f"{n}.dat"), "rb").read())
        b = trail_offset(d)
        old = colour(decode(d[b + HEADER:b + SIZE]))
        d[b + HEADER:b + SIZE] = recolour(bytes(d[b + HEADER:b + SIZE]), parse_rgb(rgb))
        local = os.path.join(out_dir, f"{n}.dat")
        open(local, "wb").write(d)
        extra[f"Media/Player/{n}.dat"] = local
        print(f"{n}: trail {'%02x%02x%02x' % tuple(int(v) for v in old)} -> {rgb}")
    make_iso(name, dict(spec, extra_files=extra), {}, out_dir)


def main(argv):
    if len(argv) == 3 and argv[1] == "build":
        return build(argv[2])
    if len(argv) == 3 and argv[1] == "png":
        return png(argv[2])
    if len(argv) != 1:
        sys.exit(__doc__)
    for n in characters():
        d = open(os.path.join(PLAYER_DIR, f"{n}.dat"), "rb").read()
        try:
            b = trail_offset(d)
        except ValueError as e:
            print(f"{n:10s} {e}")
            continue
        c = colour(decode(d[b + HEADER:b + SIZE]))
        print(f"{n:10s} id {struct.unpack_from('<I', d, b)[0]:#010x}  colour {'%02x%02x%02x' % tuple(int(v) for v in c)}")


if __name__ == "__main__":
    main(sys.argv)
