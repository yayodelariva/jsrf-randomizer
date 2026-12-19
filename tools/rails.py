#!/usr/bin/env python3
"""Grind rails in Media/Stage/StgNN_.bin (block 1, decoded 2026-10-08, docs/stage_rails.md).

Block 1 (file offset / size = the 2nd (u32, u32) pair of the file header):
  * grid cells (up to 32 x 32): (u32 count, u32 offset) into the index array (a
    spatial lookup; its size varies by stage);
  * index array: u32 offsets of rail entries;
  * rail entries (36 bytes): u32 point-list offset, u32 point count, u32 flags,
    bbox min xyz, bbox max xyz (floats);
  * points (24 bytes): x, y, z, then a direction (0, 1, 0 on most rails: "up").
All offsets are relative to block 1.

Usage:
  rails.py <stage>                 list the rails of stage NN (e.g. 12)
  (library) rails(stage) -> [{"index", "flags", "points": [(x, y, z)], "up": [...]}]
            crossing(rails, quad) -> [(rail index, segment index)] of rails through a quad
"""
import glob
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STAGE_DIR = os.path.join(ROOT, "extracted", "Media", "Stage")
CELLS, ENTRY, POINT = 1024, 36, 24


def stage_path(stage):
    for p in glob.glob(os.path.join(STAGE_DIR, "*")):
        if os.path.basename(p).lower() == f"stg{stage:02d}_.bin":
            return p
    return None


def entry_table(b):
    """(start, end) of the rail entries. The grid size varies by stage: the cells end
    where the index array begins (the lowest offset a cell holds). The entries are one
    contiguous table from the lowest referenced entry to the first point list."""
    refs, first_index = [], len(b)
    c = 0
    while 8 * c + 8 <= min(first_index, len(b)):
        cnt, off = struct.unpack_from("<2I", b, 8 * c)
        if cnt:
            first_index = min(first_index, off)
            refs += [struct.unpack_from("<I", b, off + 4 * k)[0] for k in range(cnt)]
        c += 1
    # a few cells' lists overlap the next one and end in non-offsets (stages 21, 33):
    # keep only refs that look like entries (aligned, inside the block, after the index)
    refs = [r for r in refs if r % 4 == 0 and first_index < r and r + ENTRY <= len(b)]
    end = min(struct.unpack_from("<I", b, r)[0] for r in refs)
    refs = [r for r in refs if r < end]
    start = min(refs)
    start = end - (end - start) // ENTRY * ENTRY  # the table is whole 36-byte entries
    return start, end


def parse_block(b):
    start, end = entry_table(b)
    out = []
    for i, e in enumerate(range(start, end, ENTRY)):
        lo, n, flags = struct.unpack_from("<3I", b, e)
        bbox = struct.unpack_from("<6f", b, e + 12)
        pts = [struct.unpack_from("<6f", b, lo + POINT * k) for k in range(n)]
        out.append({"index": i, "entry": e, "flags": flags, "bbox": bbox,
                    "points": [p[:3] for p in pts], "up": [p[3:] for p in pts]})
    return out


def rails(stage):
    path = stage_path(stage)
    if path is None:
        return []
    data = open(path, "rb").read()
    off, size = struct.unpack_from("<2I", data, 8)
    return parse_block(data[off:off + size]) if size >= 8 * CELLS else []


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _seg_tri(p, q, a, b, c):
    """Does segment p-q pass through triangle a-b-c?"""
    d = _sub(q, p)
    e1, e2 = _sub(b, a), _sub(c, a)
    h = _cross(d, e2)
    det = _dot(e1, h)
    if abs(det) < 1e-9:
        return False
    s = _sub(p, a)
    u = _dot(s, h) / det
    if u < 0 or u > 1:
        return False
    qv = _cross(s, e1)
    v = _dot(d, qv) / det
    if v < 0 or u + v > 1:
        return False
    t = _dot(e2, qv) / det
    return 0 <= t <= 1


def crossing(rail_list, quad):
    """Rails whose polyline passes through the quad (4 corners, as gates / portals)."""
    a, b, c, d = quad
    hits = []
    for r in rail_list:
        pts = r["points"]
        for k in range(len(pts) - 1):
            if _seg_tri(pts[k], pts[k + 1], a, b, c) or _seg_tri(pts[k], pts[k + 1], a, c, d):
                hits.append((r["index"], k))
                break
    return hits


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    rs = rails(int(argv[1]))
    for r in rs:
        p = r["points"]
        length = sum(sum((p[k + 1][j] - p[k][j]) ** 2 for j in range(3)) ** 0.5 for k in range(len(p) - 1))
        print(f"rail {r['index']:3d}  flags {r['flags']:#07x}  {len(p):3d} points  length {length:7.1f}  "
              f"from ({p[0][0]:.1f}, {p[0][1]:.1f}, {p[0][2]:.1f}) to ({p[-1][0]:.1f}, {p[-1][1]:.1f}, {p[-1][2]:.1f})")
    print(f"{len(rs)} rails")


if __name__ == "__main__":
    main(sys.argv)
