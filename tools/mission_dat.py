#!/usr/bin/env python3
"""Reader for JSRF Media/Mission/mssnNNNN.dat graffiti-spot files.

Each record is a graffiti projection mesh: a 272-byte header (id, total size,
3x4 rotation + position) followed by vertex and index buffers. Layout based on
the JSRF ModTool (github.com/neodoso/JSRF_ModTool, Mission_dat.cs).

The matching mssnNNNN.bin stores the number of spots at SPOT_COUNT_OFFSET; the
game loads that many records, so it must be updated whenever spots are added or
removed (a stale count crashes on the stage's loading screen).

Usage:
  mission_dat.py <mssnNNNN.dat>                        list graffiti spots
  mission_dat.py setcount <in.bin> <out.bin> <count>   write a mission .bin with
                                                       a new spot count
"""
import struct
import sys

HEADER_SIZE = 272
SPOT_COUNT_OFFSET = 0x21C  # int32 in mssnNNNN.bin, verified on all 311 missions


def stage_id(bin_path):
    """Return the stage number (e.g. 10) of a mission .bin file."""
    with open(bin_path, "rb") as f:
        raw = struct.unpack("<I", f.read(4))[0]
    return (raw >> 16) % 10 * 10 + (raw & 0xFFFF) % 10


def set_spot_count(src_bin, dst_bin, count):
    with open(src_bin, "rb") as f:
        data = bytearray(f.read())
    old = struct.unpack_from("<i", data, SPOT_COUNT_OFFSET)[0]
    struct.pack_into("<i", data, SPOT_COUNT_OFFSET, count)
    with open(dst_bin, "wb") as f:
        f.write(data)
    return old


def read_spots(path):
    with open(path, "rb") as f:
        data = f.read()
    spots = []
    i = 0
    while i + HEADER_SIZE <= len(data):
        spot_id, total_size, count, unk12 = struct.unpack_from("<iiii", data, i)
        if spot_id == -1 or total_size <= 0:
            break
        m = struct.unpack_from("<16f", data, i + 16)
        vcount = struct.unpack_from("<i", data, i + 248)[0]
        vsize = struct.unpack_from("<i", data, i + 256)[0]
        tcount = struct.unpack_from("<i", data, i + 264)[0]
        spots.append({
            "offset": i,
            "id": spot_id,
            "size": total_size,
            "count": count,
            "unk12": unk12,
            "right": m[0:3],
            "up": m[4:7],
            "normal": m[8:11],
            "pos": m[12:15],
            "unk80": struct.unpack_from("<4i", data, i + 80),
            "unk96": struct.unpack_from("<5i", data, i + 96),
            "verts": vcount,
            "vsize": vsize,
            "indices": tcount,
        })
        i += total_size
    return spots


def main(argv):
    if len(argv) == 5 and argv[1] == "setcount":
        old = set_spot_count(argv[2], argv[3], int(argv[4]))
        print(f"wrote {argv[3]}: spot count {old} -> {argv[4]}")
        return
    if len(argv) != 2:
        sys.exit(__doc__)
    for s in read_spots(argv[1]):
        x, y, z = s["pos"]
        print(f"@0x{s['offset']:06X} id {s['id']:3d} size {s['size']:6d} cnt {s['count']} unk12 {s['unk12']} "
              f"pos ({x:9.2f},{y:9.2f},{z:9.2f}) n ({s['normal'][0]:5.2f},{s['normal'][1]:5.2f},{s['normal'][2]:5.2f}) "
              f"v {s['verts']} i {s['indices']} unk80 {s['unk80']} unk96 {s['unk96']}")


if __name__ == "__main__":
    main(sys.argv)
