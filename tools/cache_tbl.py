#!/usr/bin/env python3
"""Read/edit JSRF Media/Cache/CacheNN.tbl HDD-cache file lists.

Layout: u32 count, u32 8, count x u32 string offsets, then NUL-terminated
paths (e.g. D:\\Media\\Mission\\mssn0110.dat). Listed files are copied to the
xemu/Xbox Z: cache once and read from there afterwards, so a listed file that
is modded keeps its stale cached copy until the cache is cleared.

Usage:
  cache_tbl.py list <tbl>
  cache_tbl.py drop <in_tbl> <out_tbl> <substring> ...   remove matching paths
"""
import glob
import os
import struct
import sys

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extracted", "Media", "Cache")


def read_tbl(path):
    with open(path, "rb") as f:
        d = f.read()
    n, _ = struct.unpack_from("<II", d)
    offs = struct.unpack_from(f"<{n}I", d, 8)
    return [d[o:d.index(b"\0", o)].decode("latin-1") for o in offs]


def write_tbl(path, names):
    offs, blob, pos = [], bytearray(), 8 + 4 * len(names)
    for name in names:
        offs.append(pos + len(blob))
        blob += name.encode("latin-1") + b"\0"
    with open(path, "wb") as f:
        f.write(struct.pack(f"<II{len(names)}I", len(names), 8, *offs) + blob)


def bypass_tables(paths, out_dir):
    """{iso path: local file} for the cache tables listing any of `paths` (d:\\media\\..., any case), so the game reads
    those from the disc: each listed one is swapped for a duplicate of another file already in that table (same
    extension), keeping every entry's position."""
    edited = {p.lower() for p in paths}
    out = {}
    for path in sorted(glob.glob(os.path.join(CACHE_DIR, "*.tbl"))):
        names = read_tbl(path)
        hit = [k for k, n in enumerate(names) if n.lower() in edited]
        if not hit:
            continue
        new = list(names)
        for k in hit:
            ext = names[k][-4:].lower()
            new[k] = next(n for n in names if n.lower().endswith(ext) and n.lower() not in edited)
        local = os.path.join(out_dir, "cache_" + os.path.basename(path))
        write_tbl(local, new)
        out[f"Media/Cache/{os.path.basename(path)}"] = local
    return out


def cache_tables(missions, mode, out_dir):
    """bypass_tables for the edited missions' .dat / .bin (mode "vanilla": none)."""
    if mode == "vanilla":
        return {}
    return bypass_tables([f"d:\\media\\mission\\mssn{m}.{ext}" for m in missions for ext in ("dat", "bin")], out_dir)


def main(argv):
    if len(argv) >= 3 and argv[1] == "list":
        for name in read_tbl(argv[2]):
            print(name)
    elif len(argv) >= 5 and argv[1] == "drop":
        names = read_tbl(argv[2])
        pats = [p.lower() for p in argv[4:]]
        keep = [n for n in names if not any(p in n.lower() for p in pats)]
        for n in names:
            if n not in keep:
                print(f"dropped {n}")
        write_tbl(argv[3], keep)
        print(f"{len(names)} -> {len(keep)} entries")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
