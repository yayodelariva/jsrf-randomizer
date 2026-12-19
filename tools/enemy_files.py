#!/usr/bin/env python3
"""The enemy asset files, Media/Enemy/<name>.bin + .dat (docs/enemy_files.md).

Both are MULT containers of NORM items (trails.items: chained 16-byte headers):
  .bin  item 0  texture lists, one per .dat model: u32 count, count texture ids
        item 1  motions (animations): `type, bones, u16 frames, 8`, one 16-byte entry per bone
                (flags, position offset, rotation offset, scale offset; offsets from the
                motion's start), then the tracks: 0x01 position (3 f per frame), 0x10
                rotation (3 int16, 65536 = 360 deg), 0x04 scale (3 f)
        item 2  collision (rigid enemies and props): 48-byte nodes, then convex shapes
  .dat  item 0  textures: u32 id, 12 zero bytes, u32 0, u32 size, u32 format (low byte 5 =
                DXT1, 6 = DXT3/5), u32 mip levels after level 0, the data from +32
        item 1  models: MDLB (outfit_model.model_mesh)
There are no stats (health, speed, damage) in either file: those are in the enemy code.

Usage:
  enemy_files.py                       every file: textures, models, motions, collision
  enemy_files.py <name>                one enemy in detail (e.g. Hayashi)
  enemy_files.py png <name> [out_dir]  its textures as PNG (level 0; DXT3/5 alpha dropped)
"""
import os
import struct
import sys
import zlib

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from outfit_model import decode  # noqa: E402
from trails import items  # noqa: E402

ENEMY_DIR = os.path.join(ROOT, "extracted", "Media", "Enemy")
# Media\Enemy file index (mission header +52 load requests (5, n); XBE name table 0x1ec310)
FILES = {0: "Keikan", 1: "Hayashi", 2: "Patcar", 3: "Zako", 4: "Armed", 5: "Kigurumi", 6: "Heli",
         7: "Harrier", 8: "Tank", 9: "Benz", 10: "Fire", 11: "Arm", 12: "Robo", 13: "Train",
         15: "Noise", 16: "Light", 17: "Barricad", 18: "Effect", 19: "Akumu", 20: "LastStage",
         21: "Tower", 22: "Switch", 23: "Manikin"}
WHAT = {"Keikan": "foot cops", "Hayashi": "Hayashi", "Patcar": "patrol car (no vanilla spawn)",
        "Zako": "golden rhinos", "Armed": "SWAT cops", "Kigurumi": "Kigurumi", "Heli": "helicopter",
        "Harrier": "jets", "Tank": "army tank", "Benz": "car", "Fire": "fire truck", "Arm": "Arm",
        "Robo": "Terror Drone", "Train": "train (Tokyo Line)", "Noise": "Noise Tanks",
        "Light": "spotlight", "Barricad": "barricades (electric fence)", "Effect": "effects",
        "Akumu": "A.KU.MU (final boss)", "LastStage": "final stage", "Tower": "Gouji's tower",
        "Switch": "switches", "Manikin": "tutorial fake cop"}
TRACKS = ((0x01, "pos", 12), (0x10, "rot", 6), (0x04, "scale", 12))   # (flag, name, bytes a frame)


def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def load(name):
    return (open(os.path.join(ENEMY_DIR, name + ".bin"), "rb").read(),
            open(os.path.join(ENEMY_DIR, name + ".dat"), "rb").read())


def textures(dat):
    """[(offset, id, size, format, levels)]"""
    out = []
    for o, _ in items(dat, items(dat, 0)[0][0]):
        out.append((o, u32(dat, o), *struct.unpack_from("<3I", dat, o + 20)))
    return out


def tex_format(fmt):
    return {5: "DXT1", 6: "DXT3/5"}.get(fmt & 0xFF, f"{fmt & 0xFF:#x}") + (f" ({fmt:#x})" if fmt >> 8 != 5 else "")


def models(dat):
    """[(offset, size, parts, materials)] (size 0 = an empty slot)"""
    return [(o, s, *(struct.unpack_from("<2I", dat, o + 4) if s else (0, 0)))
            for o, s in items(dat, items(dat, 0)[1][0])]


def texture_lists(binf):
    out = []
    for o, s in items(binf, items(binf, 0)[0][0]):
        n = u32(binf, o) if s else 0
        out.append(list(struct.unpack_from(f"<{n}I", binf, o + 4)) if n else [])
    return out


def motion(d):
    """(type, bones, frames, [(bone, flags, {track: offset})]) of one motion; the size check:
    8 + 16 bones + frames * the tracks' bytes == len(d) for every vanilla motion."""
    kind, bones, frames = d[0], d[1], struct.unpack_from("<H", d, 2)[0]
    out = []
    for b in range(bones):
        fl, *offs = struct.unpack_from("<4I", d, 8 + 16 * b)
        out.append((b, fl, {n: offs[i] for i, (bit, n, _) in enumerate(((1, "pos", 0), (0x10, "rot", 0), (4, "scale", 0))) if fl & bit}))
    return kind, bones, frames, out


def motion_size(d):
    _, bones, frames, bl = motion(d)
    return 8 + 16 * bones + frames * sum(c for _, fl, _ in bl for bit, _, c in TRACKS if fl & bit)


def motions(binf):
    """[(offset, size)] of item 1's motions"""
    return items(binf, items(binf, 0)[1][0])


def collision(binf):
    """[(item offset, size, [node (pos, rot, scale, shape, child, sibling)])] of item 2: 48-byte
    nodes from the start (pos 3 f, 0, rot 3 f? (2 f + ...), scale 3 f, then 3 offsets: shape,
    child, sibling; 0 = none) until the first shape offset; then the convex shapes."""
    out = []
    top = items(binf, 0)
    if len(top) < 3:
        return out
    for o, s in items(binf, top[2][0]):
        if not s:
            continue
        nodes, k, end = [], 0, s
        while 48 * k + 48 <= end:
            f = struct.unpack_from("<9f3I", binf, o + 48 * k)
            nodes.append((f[0:3], f[4:6], f[6:9], f[9], f[10], f[11]))
            if f[9]:
                end = min(end, f[9])
            k += 1
        out.append((o, s, nodes))
    return out


def png(path, px, w, h):
    raw = b"".join(b"\0" + bytes(c for p in px[y * w:(y + 1) * w] for c in p[:3]) for y in range(h))
    def chunk(t, data):
        return struct.pack(">I", len(data)) + t + data + struct.pack(">I", zlib.crc32(t + data))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0))
                            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def summary():
    print(f"{'n':>2} {'file':10} {'what':28} {'tex':>3} {'models':>6} {'motions':>7} {'bones':>9} coll")
    for n, name in FILES.items():
        binf, dat = load(name)
        ms = [binf[o:o + s] for o, s in motions(binf) if s]
        bones = sorted({m[1] for m in ms})
        bad = sum(motion_size(m) != len(m) for m in ms)
        col = sum(len(nd) for _, _, nd in collision(binf))
        print(f"{n:2} {name:10} {WHAT[name]:28} {len(textures(dat)):3} {len(models(dat)):6} {len(ms):7}"
              f" {','.join(map(str, bones)):>9} {col or '-'}{'  (size check: ' + str(bad) + ' bad)' if bad else ''}")


def detail(name):
    binf, dat = load(name)
    print(f"{name} ({WHAT.get(name, '?')})  .bin {len(binf)} bytes, .dat {len(dat)} bytes")
    print("textures (.dat item 0):")
    for o, tid, size, fmt, lv in textures(dat):
        print(f"  {tid:08x}  {size:4} x {size:<4} {tex_format(fmt):14} {lv:2} mips")
    tl = texture_lists(binf)
    print("models (.dat item 1, with their .bin item 0 texture list):")
    for k, (o, s, parts, mats) in enumerate(models(dat)):
        print(f"  {k:2}  {s:7} bytes  {parts:2} parts  {mats} materials  textures "
              f"{' '.join(f'{t:08x}' for t in (tl[k] if k < len(tl) else []))}")
    print("motions (.bin item 1):")
    for k, (o, s) in enumerate(motions(binf)):
        if not s:
            print(f"  {k:2}  empty")
            continue
        d = binf[o:o + s]
        kind, bones, frames, bl = motion(d)
        anim = [b for b, fl, _ in bl if fl]
        tracks = {n: sum(1 for _, fl, _ in bl if fl & bit) for bit, n, _ in TRACKS}
        print(f"  {k:2}  type {kind:#x}  {bones:2} bones  {frames:4} frames  "
              f"animated {len(anim):2}  " + " ".join(f"{n} {c}" for n, c in tracks.items() if c)
              + ("" if motion_size(d) == s else "  SIZE MISMATCH"))
    for o, s, nodes in collision(binf):
        print(f"collision (.bin item 2) at {o:#x}, {s} bytes: {len(nodes)} nodes")
        for k, (p, r, sc, shape, child, sib) in enumerate(nodes):
            print(f"  {k:2}  pos ({p[0]:7.2f}, {p[1]:7.2f}, {p[2]:7.2f})  scale ({sc[0]:.2f}, {sc[1]:.2f}, {sc[2]:.2f})"
                  f"  shape {shape:#x}  child {child:#x}  sibling {sib:#x}")


def main(argv):
    if len(argv) == 1:
        return summary()
    if argv[1] == "png" and len(argv) in (3, 4):
        out = argv[3] if len(argv) == 4 else os.path.join(ROOT, "out", "enemy", argv[2])
        os.makedirs(out, exist_ok=True)
        _, dat = load(argv[2])
        for o, tid, size, fmt, lv in textures(dat):
            block = {5: 8, 6: 16}.get(fmt & 0xFF)
            if not block:
                continue
            png(os.path.join(out, f"{tid:08x}.png"), decode(dat[o + 32:o + 32 + size * size * block // 16], size, size, block), size, size)
        return print(f"wrote {out}")
    if len(argv) == 2:
        return detail(argv[1])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
