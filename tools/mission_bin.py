#!/usr/bin/env python3
"""Locate and edit the graffiti tag tables in a JSRF mission .bin.

See docs/graffiti_tags.md for the layout. Three tables per mission:
  A  marker table  42 x 80 B   spray hit lines (5 points + facing vector),
                               followed by the Graffiti Stop trigger (208 B:
                               box, 2 rotations, 4x4 matrix)
  B  sub-markers   N  x 168 B  floating markers (box, 2 rotations, 2 points)
  C  tag objects   43 x 184 B  one per .dat spot; point to their A and B entries
                               and, for a Graffiti Stop, to its trigger

Usage:
  mission_bin.py info  <mssnNNNN.bin> <mssnNNNN.dat>
  mission_bin.py float <in.bin> <in.dat> <out.bin> <distance>
      push every tag's A/B/C data <distance> units along its .dat matrix row 3
      (the wall normal; for floor tags like Graffiti Stops it is horizontal).
      Pair with a .dat whose spot positions were pushed the same way.
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mission_dat import SPOT_COUNT_OFFSET, read_spots

GROUP_DIR = 68        # header: u32 offset of the tag group table, u32 group count (at +4)
LIST_ENTRY = 12       # tag list entry: u32 0, u32 tag number (own id), u32 offset of the tag object
MARKER_SIZE = 80
SUB_SIZE = 168
OBJ_SIZE = 184


def tag_groups(data):
    """[(list offset of the group's first entry, entry count)] from the header's group table."""
    table, n = struct.unpack_from("<2I", data, GROUP_DIR)
    return [struct.unpack_from("<2I", data, table + 8 * g) for g in range(n)]


def tag_list(data):
    """[(group, entry offset, own id, tag object offset)] in list order."""
    out = []
    for g, (start, n) in enumerate(tag_groups(data)):
        for k in range(n):
            e = start + LIST_ENTRY * k
            _, gid, obj = struct.unpack_from("<3I", data, e)
            out.append((g, e, gid, obj))
    return out


def locate(data, count):
    """Return (marker_base, object_base) for a .bin with `count` tag objects."""
    for obj_base in range(0, len(data) - OBJ_SIZE * count, 4):
        if all(struct.unpack_from("<I", data, obj_base + OBJ_SIZE * k + 168)[0] == k for k in range(count)):
            marker_base = struct.unpack_from("<I", data, obj_base + 172)[0]
            if 0 < marker_base < obj_base:
                return marker_base, obj_base
    raise ValueError("tag object table not found")


def tag_objects(data, count=None):
    """Yield dicts describing each tag object (in .dat index order) and the entries it references.

    Tag objects are found through the header's group table and tag list, so objects added
    at the end of the file are found too. count is only checked.
    """
    objs = sorted((struct.unpack_from("<I", data, obj + 168)[0], obj, g, gid) for g, _, gid, obj in tag_list(data))
    if count is not None and len(objs) != count:
        raise ValueError(f"tag list has {len(objs)} tags, expected {count}")
    for k, (idx, o, group, gid) in enumerate(objs):
        if idx != k:
            raise ValueError(f"tag objects are not numbered 0..N-1 (found {idx} at position {k})")
        sub_off, sub_count, unk, idx = struct.unpack_from("<4I", data, o + 156)
        marker, trigger_box, trigger_matrix = struct.unpack_from("<3I", data, o + 172)
        yield {"offset": o, "idx": idx, "group": group, "gid": gid, "sub_offset": sub_off, "sub_count": sub_count,
               "unk164": unk, "marker": marker, "trigger_box": trigger_box,
               "trigger_matrix": trigger_matrix}


def translate(data, offset, vec):
    p = struct.unpack_from("<3f", data, offset)
    struct.pack_into("<3f", data, offset, *(p[a] + vec[a] for a in range(3)))


def move_tag(data, obj, vec):
    """Translate everything a tag object owns by vec."""
    for j in range(6):
        translate(data, obj["offset"] + 12 * j, vec)
    translate(data, obj["offset"] + 144, vec)
    for s in range(obj["sub_count"]):
        e = obj["sub_offset"] + SUB_SIZE * s
        for j in range(6):
            translate(data, e + 12 * j, vec)
        translate(data, e + 144, vec)
        translate(data, e + 156, vec)
    if obj["marker"]:
        for j in range(5):
            translate(data, obj["marker"] + 12 * j, vec)
    if obj["trigger_box"]:
        for j in range(6):
            translate(data, obj["trigger_box"] + 12 * j, vec)
    if obj["trigger_matrix"]:
        translate(data, obj["trigger_matrix"] + 48, vec)


def main(argv):
    if len(argv) == 4 and argv[1] == "info":
        data = open(argv[2], "rb").read()
        count = struct.unpack_from("<i", data, SPOT_COUNT_OFFSET)[0]
        marker_base, obj_base = locate(data, count)
        print(f"count {count}  markers @{marker_base}  objects @{obj_base}")
        for t in tag_objects(data, count):
            extra = f"  trigger box @{t['trigger_box']} matrix @{t['trigger_matrix']}" if t["trigger_box"] else ""
            print(f"  tag {t['idx']:2d} @{t['offset']}  sub {t['sub_count']} @{t['sub_offset']}  marker @{t['marker']}{extra}")
    elif len(argv) == 6 and argv[1] == "float":
        data = bytearray(open(argv[2], "rb").read())
        spots = read_spots(argv[3])
        dist = float(argv[5])
        for t in list(tag_objects(data, len(spots))):
            n = spots[t["idx"]]["normal"]
            length = math.sqrt(sum(c * c for c in n))
            move_tag(data, t, [c / length * dist for c in n])
        open(argv[4], "wb").write(data)
        print(f"wrote {argv[4]}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
