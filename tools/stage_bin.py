#!/usr/bin/env python3
"""Reader for the collision mesh in JSRF Media/Stage/StgNN_.bin files.

Layout based on the JSRF ModTool (github.com/neodoso/JSRF_ModTool,
Stage_Bin/Parser.cs and block_00.cs).

Usage:
  stage_bin.py <StgNN_.bin>              print collision summary
"""
import struct
import sys

SURFACES = {
    0: "pass_through", 1: "floor", 2: "unknown_2", 4: "wall", 8: "unknown_8",
    16: "stairs", 32: "billboard", 128: "halfpipe", 256: "ceiling",
    512: "untouchable", 8192: "ramp",
}


def transform(m, v):
    """Apply a row-vector 4x4 matrix (16 floats) to a point."""
    return tuple(v[0] * m[k] + v[1] * m[4 + k] + v[2] * m[8 + k] + m[12 + k] for k in range(3))


def read_collision(path):
    """Return a list of collision models: {"verts": [(x,y,z)], "tris": [(a,b,c,surface)]}."""
    with open(path, "rb") as f:
        data = f.read()
    b0_off, b0_size = struct.unpack_from("<II", data, 0)
    b0 = data[b0_off:b0_off + b0_size]
    _, list_count = struct.unpack_from("<ii", b0, 0)
    models = []
    for i in range(1, list_count + 1):
        start, count = struct.unpack_from("<ii", b0, 32 * i + 24)
        for k in range(count):
            h = start + 112 * k
            # 24-byte bbox, then a 4x4 local->world matrix (row vectors), then buffer offsets
            m = struct.unpack_from("<16f", b0, h + 24)
            v_off, v_cnt, t_off, t_cnt = struct.unpack_from("<4i", b0, h + 88)
            verts = [transform(m, struct.unpack_from("<3f", b0, v_off + 16 * n)) for n in range(v_cnt)]
            tris = []
            for n in range(t_cnt):
                idx, other = struct.unpack_from("<II", b0, t_off + 8 * n)
                tris.append((idx & 0x3FF, (idx >> 10) & 0x3FF, (idx >> 20) & 0x3FF, other & 0xFFFF))
            models.append({"verts": verts, "tris": tris})
    return models


def bounds(models):
    pts = [v for m in models for v in m["verts"]]
    return tuple(min(p[a] for p in pts) for a in range(3)), tuple(max(p[a] for p in pts) for a in range(3))


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    models = read_collision(argv[1])
    lo, hi = bounds(models)
    print(f"{len(models)} collision models, {sum(len(m['verts']) for m in models)} verts, "
          f"{sum(len(m['tris']) for m in models)} tris")
    print("bounds min", tuple(round(v, 1) for v in lo), "max", tuple(round(v, 1) for v in hi))


if __name__ == "__main__":
    main(sys.argv)
