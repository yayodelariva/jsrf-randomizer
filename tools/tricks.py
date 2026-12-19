#!/usr/bin/env python3
"""Character tricks: the motion slots and trick tables in Media/Player/<name>.bin (docs/tricks.md).

Usage:
  tricks.py list                  per character: the grind trick-set words, which own motion slots it has
  tricks.py build <spec.json>     test ISO (QS XBE) with characters' .bin edited:
    {"name": "TK1", "chars": {
       "Beat": {"motions_from": "Gum", "slots": [117, 132]},   # copy slots 117-132 (inclusive) from Gum
       "Corn": {"motions_from": "Gum", "slots": [[117, 132], [217, 230]]},   # several ranges
       "Yoyo": {"grind_sets": [0, 0, 2, 0, 1, 4]},             # item 3 words 0-5
       "Combo": {"tables_from": "Gum"}}}                       # item 3 whole

A character .bin is a MULT of 4 NORM items: 0 the parameter block (characters.md), 1 the motion
table (329 records, each with its own 16-byte header (start, end, size, flag) relative to the NORM;
the next record's header is at `end`; empty = size 0), 2 the camera (NCAM), 3 the trick tables
(resource (1, character, 7): player +0x58 = +0, +0x5c = +0x40, +0x60 = +0x240, +0x64 = +0x300,
+0x68 = +0x900; fn_84200). The body file (*SizeCom.bin) fills the shared motion slots; each
character fills its own (117-132, 217-230, 259-262, 317 / 318).
"""
import json
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
PLAYER = os.path.join(ROOT, "extracted", "Media", "Player")


def file_of(name):
    """The .bin file name of a character (case as on the disc), by file or display name."""
    import chars
    want = {f.lower(): f for f, _ in chars.IDS}
    want.update({n.lower(): f for f, n in chars.IDS})
    f = want.get(name.lower(), name)
    real = {x.lower(): x for x in os.listdir(PLAYER)}
    return real[(f + ".bin").lower()]


def items(d):
    """[(NORM offset, size)] of the MULT's items."""
    n, o, out = struct.unpack_from("<I", d, 4)[0], 16, []
    for _ in range(n):
        _, _, sz, _ = struct.unpack_from("<4I", d, o)
        out.append((o + 16, sz))
        o += 16 + sz
    return out


def motions(d):
    """{slot: (data offset in the file, size)} of item 1 (the motion table)."""
    nb = items(d)[1][0]
    cnt, pos, out = struct.unpack_from("<I", d, nb + 4)[0], 16, {}
    for k in range(cnt):
        st, en, sz, _ = struct.unpack_from("<4I", d, nb + pos)
        out[k] = (nb + st, sz)
        pos = en
    return out


def tables(d):
    """The file offset of item 3's data (the trick tables)."""
    nb = items(d)[3][0]
    st = struct.unpack_from("<I", d, nb + 16)[0]
    return nb + st


def read(name):
    return bytearray(open(os.path.join(PLAYER, file_of(name)), "rb").read())


def copy_slots(dst, src, lo, hi):
    """Copy motion slots lo-hi in place; a slot whose sizes differ (two size classes: 129-132
    6376 / 6664, 218-220 and 225-227 8116 / 8248) or that is empty is skipped. Returns the
    skipped slots."""
    md, ms = motions(dst), motions(src)
    skipped = []
    for k in range(lo, hi + 1):
        (od, sd), (os_, ss) = md[k], ms[k]
        if not sd or sd != ss:
            skipped.append(k)
            continue
        dst[od:od + sd] = src[os_:os_ + ss]
    return skipped


def list_():
    import chars
    for f, n in chars.IDS:
        d = read(f)
        t = tables(d)
        m = motions(d)
        own = [k for k, (o, sz) in m.items() if sz]
        cls = "".join("a" if m[k][1] in (6376, 8116) else "b" for k in (129, 218))
        print(f"{n:14} grind sets {struct.unpack_from('<6i', d, t)}  own slots {len(own)}  size class {cls}")


def build(spec_path):
    import chars
    from cache_tbl import bypass_tables
    from exits import make_iso
    spec = json.load(open(spec_path))
    name = spec["name"]
    out_dir = os.path.join(ROOT, "out", "layouts", name)
    os.makedirs(out_dir, exist_ok=True)
    extra, iso_paths = {}, []
    for who, ed in spec["chars"].items():
        d = read(who)
        if "motions_from" in ed:
            src = read(ed["motions_from"])
            rngs = ed["slots"] if isinstance(ed["slots"][0], list) else [ed["slots"]]
            for lo, hi in rngs:
                sk = copy_slots(d, src, lo, hi)
                print(f"{who}: motion slots {lo}-{hi} from {ed['motions_from']}" + (f" (skipped, sizes differ: {sk})" if sk else ""))
        if "tables_from" in ed:   # item 3 whole (the trick tables, 6368 bytes in every character)
            src = read(ed["tables_from"])
            a, b = tables(d), tables(src)
            n = struct.unpack_from("<I", d, items(d)[3][0] + 24)[0]
            assert n == struct.unpack_from("<I", src, items(src)[3][0] + 24)[0], "item 3 sizes differ"
            d[a:a + n] = src[b:b + n]
            print(f"{who}: trick tables (item 3, {n} bytes) from {ed['tables_from']}")
        if "grind_sets" in ed:
            struct.pack_into("<6i", d, tables(d), *ed["grind_sets"])
            print(f"{who}: grind sets {ed['grind_sets']}")
        f = file_of(who)
        local = os.path.join(out_dir, f)
        open(local, "wb").write(d)
        extra[f"Media/Player/{f}"] = local
        iso_paths.append("d:\\media\\player\\" + f.lower())
    extra.update(bypass_tables(iso_paths, out_dir))
    make_iso(name, {"extra_files": extra}, {}, out_dir)


def main(argv):
    if len(argv) >= 2 and argv[1] == "list":
        list_()
    elif len(argv) >= 3 and argv[1] == "build":
        build(argv[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
