#!/usr/bin/env python3
"""Export a stage's collision mesh plus a mission's graffiti spots to OBJ for Blender.

Usage:
  export_obj.py <StgNN_.bin> <mssnNNNN.dat> <out.obj>

Collision triangles get one material per surface type (wall, floor, ...).
Each graffiti spot becomes its own object named tag_<id>_size<size>, in world
coordinates, so Blender's N panel shows real game coordinates. Grind rails
(tools/rails.py) are yellow polylines named rail_<index>.
In Blender: File > Import > Wavefront (.obj), with "Forward: -Z, Up: Y"
to keep the game's axes (Y is up in JSRF).
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mission_dat import HEADER_SIZE, read_spots
from stage_bin import SURFACES, read_collision, transform

COLORS = {
    "pass_through": (0.35, 0.18, 0.43), "floor": (0.25, 0.54, 0.84), "wall": (0.84, 0.54, 0.25),
    "stairs": (0.85, 0.88, 0.16), "billboard": (0.17, 0.88, 0.16), "halfpipe": (0.09, 0.09, 0.52),
    "ceiling": (0.0, 1.0, 0.91), "untouchable": (0.88, 0.16, 0.16), "ramp": (0.80, 0.16, 0.88),
}


def surface_name(flags):
    return SURFACES.get(flags, f"surf_{flags}")


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    stage_path, dat_path, out_path = argv[1:]
    mtl_path = os.path.splitext(out_path)[0] + ".mtl"
    used = set()
    lines = [f"mtllib {os.path.basename(mtl_path)}"]
    base = 1

    lines.append("o collision")
    for model in read_collision(stage_path):
        verts = model["verts"]
        lines += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in verts]
        current = None
        for a, b, c, flags in model["tris"]:
            if max(a, b, c) >= len(verts):
                continue
            name = surface_name(flags)
            if name != current:
                lines.append(f"usemtl {name}")
                used.add(name)
                current = name
            lines.append(f"f {a + base} {b + base} {c + base}")
        base += len(verts)

    with open(dat_path, "rb") as f:
        data = f.read()
    for s in read_spots(dat_path):
        off = s["offset"]
        m = struct.unpack_from("<16f", data, off + 16)
        lines.append(f"o tag_{s['id']:02d}_size{s['count']}")
        lines.append("usemtl tag")
        for k in range(s["verts"]):
            x, y, z = transform(m, struct.unpack_from("<3f", data, off + HEADER_SIZE + k * s["vsize"] + 4))
            lines.append(f"v {x:.4f} {y:.4f} {z:.4f}")
        idx = struct.unpack_from(f"<{s['indices']}h", data, off + 96 + struct.unpack_from("<i", data, off + 260)[0])
        for t in range(0, len(idx) - 2, 3):
            lines.append(f"f {idx[t] + base} {idx[t + 1] + base} {idx[t + 2] + base}")
        base += s["verts"]
    used.add("tag")

    # grind rails (stage block 1, tools/rails.py) as polylines named rail_<index>
    from rails import parse_block
    raw = open(stage_path, "rb").read()
    r_off, r_size = struct.unpack_from("<2I", raw, 8)
    try:
        rail_list = parse_block(raw[r_off:r_off + r_size])
    except (struct.error, ValueError):
        rail_list = []
    for r in rail_list:
        lines.append(f"o rail_{r['index']:03d}")
        lines.append("usemtl rail")
        lines += [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in r["points"]]
        lines.append("l " + " ".join(str(base + k) for k in range(len(r["points"]))))
        base += len(r["points"])
    if rail_list:
        used.add("rail")

    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(mtl_path, "w") as f:
        for name in sorted(used):
            r, g, b = {"tag": (1.0, 0.0, 0.6), "rail": (1.0, 1.0, 0.0)}.get(name, COLORS.get(name, (0.5, 0.5, 0.5)))
            f.write(f"newmtl {name}\nKd {r} {g} {b}\n\n")
    print(f"wrote {out_path} and {mtl_path}")


if __name__ == "__main__":
    main(sys.argv)
