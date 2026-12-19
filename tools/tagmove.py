#!/usr/bin/env python3
"""Move JSRF graffiti tags to new walls, keeping the .dat and every mission .bin in sync.

A move is rigid: the tag's wall contact point W (where a ray from the tag
position back along its normal hits the stage collision) goes to a new wall
point, and everything is rotated about the vertical axis so the tag faces the
new wall's normal. The same transform is applied to the .dat matrix and to the
.bin tag object, sub-markers and marker record (points, rotation rows, facing
vector). See docs/graffiti_tags.md.

Usage:
  tagmove.py suggest <StgNN_.bin> <mssn.dat> [id ...]
      for each tag, find the wall straight across from it and check that the
      tag's rectangle fits flat on it
  tagmove.py apply <StgNN_.bin> <moves.json> <in_dir> <out_dir> <mission> ...
      moves.json: [{"id": 17, "wall": [x, y, z], "normal": [nx, 0, nz]}, ...]
      "wall" is the new wall contact point (bottom-center of the tag on the
      wall). Reads <in_dir>/mssn<mission>.dat/.bin, writes the same names to
      <out_dir> (the .dat is shared, so every mission gets the same one).
"""
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mission_bin import SUB_SIZE, tag_objects
from mission_dat import HEADER_SIZE, read_spots
from stage_bin import read_collision

FLAT_TOLERANCE = 0.3   # local z spread allowed for a mesh to count as flat
WALL_FIT = 2.0         # max distance between the tag plane and the wall at any sample point
GRAFFITI_STOP = 42     # needs its trigger moved too; not supported here yet


# ---------- collision ----------

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def normalize(a):
    length = math.sqrt(dot(a, a))
    return scale(a, 1 / length)


class Collision:
    def __init__(self, stage_bin):
        self.models = []
        for m in read_collision(stage_bin):
            tris = []
            for a, b, c, flags in m["tris"]:
                if max(a, b, c) >= len(m["verts"]) or flags == 0:  # 0 = pass-through
                    continue
                tris.append((m["verts"][a], m["verts"][b], m["verts"][c], flags))
            if tris:
                pts = [p for t in tris for p in t[:3]]
                lo = tuple(min(p[k] for p in pts) for k in range(3))
                hi = tuple(max(p[k] for p in pts) for k in range(3))
                self.models.append((lo, hi, tris))

    def raycast(self, origin, direction, max_dist, front_only=False):
        """Return (distance, unit normal facing the ray, flags) of the first hit, or None.

        Triangle winding gives the outward side of walls (checked on all original tag spots),
        so front_only=True ignores the back faces of walls.
        """
        best = None
        end = add(origin, scale(direction, max_dist))
        for lo, hi, tris in self.models:
            if any(min(origin[k], end[k]) > hi[k] + 1 or max(origin[k], end[k]) < lo[k] - 1 for k in range(3)):
                continue
            for v0, v1, v2, flags in tris:
                e1, e2 = sub(v1, v0), sub(v2, v0)
                p = cross(direction, e2)
                det = dot(e1, p)
                if abs(det) < 1e-9:
                    continue
                inv = 1 / det
                s = sub(origin, v0)
                u = dot(s, p) * inv
                if u < 0 or u > 1:
                    continue
                q = cross(s, e1)
                v = dot(direction, q) * inv
                if v < 0 or u + v > 1:
                    continue
                t = dot(e2, q) * inv
                if 1e-4 < t <= max_dist and (best is None or t < best[0]):
                    n = normalize(cross(e1, e2))
                    if dot(n, direction) > 0:
                        if front_only:
                            continue
                        n = scale(n, -1)
                    best = (t, n, flags)
        return best

def floor_below(col, point):
    hit = col.raycast(add(point, (0, 30, 0)), (0, -1, 0), 200)
    if hit is None:
        return None
    return (point[0], point[1] + 30 - hit[0], point[2])


# How the game detects zones (executable, see docs/executable.md): every frame the
# player's movement (last frame's position -> this frame's) is tested against each
# enabled zone's two triangles (corners 0,3,2 and 0,2,1). It counts only if the
# movement crosses the zone's plane *against* its normal ((P3-P0) x (P2-P3)) inside
# the quad. Floor zones face up, so they count when the player comes down onto them
# (landing, dropping off a ledge), not when walking/grinding onto them; wall zones
# ("gates") count when passed in one direction.

def quad_normal(q):
    n = cross(sub(q[3], q[0]), sub(q[2], q[3]))
    length = math.sqrt(dot(n, n))
    return scale(n, 1 / length) if length > 1e-9 else (0.0, 0.0, 0.0)


def orient(q, want):
    """The quad with its corners ordered so its normal points along `want`."""
    q = [tuple(p) for p in q]
    return q if dot(quad_normal(q), want) >= 0 else [q[0], q[3], q[2], q[1]]


def face_up(q):
    """Floor-like quads must face up or the game only counts them when moving up through
    them; wall-like quads are left as given."""
    n = quad_normal(q)
    return orient(q, (0, 1, 0)) if abs(n[1]) > 0.5 else [tuple(p) for p in q]


# ---------- tag geometry ----------

def tag_frame(dat, spot):
    """Return (normal, right, up, width, height, flat) for a .dat spot, in world space."""
    n = normalize(spot["normal"])
    right = normalize(spot["right"])
    up = normalize(spot["up"])
    verts = [struct.unpack_from("<3f", dat, spot["offset"] + HEADER_SIZE + k * spot["vsize"] + 4)
             for k in range(spot["verts"])]
    xs, ys, zs = zip(*verts)
    sr = math.sqrt(dot(spot["right"], spot["right"]))
    su = math.sqrt(dot(spot["up"], spot["up"]))
    return n, right, up, (max(xs) - min(xs)) * sr, (max(ys) - min(ys)) * su, max(zs) - min(zs) <= FLAT_TOLERANCE


def wall_contact(col, spot, n):
    """Point where the tag's wall is, straight behind its position."""
    hit = col.raycast(add(spot["pos"], scale(n, 20)), scale(n, -1), 80, front_only=True)
    if hit is None:
        return None
    return add(spot["pos"], scale(n, 20 - hit[0]))


def fits(col, wall, normal, right, up, width, height):
    """True if the whole width x height rectangle sits flat on a wall and nothing blocks it."""
    for fx in (-0.5, -0.25, 0, 0.25, 0.5):
        for fy in (0.05, 0.5, 0.95):
            p = add(wall, add(scale(right, fx * width), scale(up, fy * height)))
            hit = col.raycast(add(p, scale(normal, 10)), scale(normal, -1), 10 + WALL_FIT, front_only=True)
            if hit is None or abs(hit[0] - 10) > WALL_FIT:
                return False
            if col.raycast(add(p, scale(normal, 0.5)), normal, 40):
                return False
    return True


def yaw_matrix(n_from, n_to):
    """Rotation about Y taking horizontal direction n_from to n_to (row-vector convention)."""
    a = math.atan2(n_to[0], n_to[2]) - math.atan2(n_from[0], n_from[2])
    c, s = math.cos(a), math.sin(a)
    return lambda v: (c * v[0] + s * v[2], v[1], -s * v[0] + c * v[2])


# ---------- applying a move ----------

class Move:
    """Rigid transform x -> R(x - w_old) + w_new."""

    def __init__(self, w_old, n_old, w_new, n_new):
        self.w_old, self.w_new = w_old, w_new
        self.rot = yaw_matrix(n_old, n_new)

    def point(self, p):
        return add(self.rot(sub(p, self.w_old)), self.w_new)

    def vector(self, v):
        return self.rot(v)


def edit(data, offset, fn):
    struct.pack_into("<3f", data, offset, *fn(struct.unpack_from("<3f", data, offset)))


def move_dat(dat, spot, mv):
    base = spot["offset"] + 16
    for row in range(3):
        edit(dat, base + 16 * row, mv.vector)
    edit(dat, base + 48, mv.point)


def move_bin(data, obj, mv):
    o = obj["offset"]
    for j in range(6):
        edit(data, o + 12 * j, mv.point)
    for j in range(6):  # two 3x3 matrices whose rows are world directions
        edit(data, o + 72 + 12 * j, mv.vector)
    edit(data, o + 144, mv.point)
    for s in range(obj["sub_count"]):
        e = obj["sub_offset"] + SUB_SIZE * s
        for j in range(6):
            edit(data, e + 12 * j, mv.point)
        for j in range(6):
            edit(data, e + 72 + 12 * j, mv.vector)
        edit(data, e + 144, mv.point)
        edit(data, e + 156, mv.point)
    if obj["marker"]:
        for j in range(5):
            edit(data, obj["marker"] + 12 * j, mv.point)
        edit(data, obj["marker"] + 60, mv.vector)


def plan_moves(col, dat_path, moves):
    dat = open(dat_path, "rb").read()
    spots = read_spots(dat_path)
    plans = []
    for m in moves:
        sid = m["id"]
        if sid == GRAFFITI_STOP:
            sys.exit("the Graffiti Stop (42) also needs its trigger moved; not supported yet")
        spot = spots[sid]
        n, right, up, width, height, flat = tag_frame(dat, spot)
        if not flat:
            sys.exit(f"tag {sid} mesh is shaped to its original wall; pick a flat tag")
        w_old = wall_contact(col, spot, n)
        if w_old is None:
            sys.exit(f"tag {sid}: no wall found behind it")
        n_new = normalize((m["normal"][0], 0.0, m["normal"][2]))
        mv = Move(w_old, n, tuple(m["wall"]), n_new)
        if not fits(col, mv.w_new, n_new, mv.vector(right), up, width, height):
            print(f"warning: tag {sid} does not sit flat/unblocked at the new wall")
        plans.append((sid, mv))
    return plans


def suggest(col, dat_path, ids):
    dat = open(dat_path, "rb").read()
    spots = read_spots(dat_path)
    for spot in spots:
        sid = spot["id"]
        if ids and sid not in ids or sid == GRAFFITI_STOP:
            continue
        n, right, up, width, height, flat = tag_frame(dat, spot)
        label = f"tag {sid:2d} {width:.0f}x{height:.0f}"
        if not flat:
            print(f"{label}: mesh not flat, skip")
            continue
        w_old = wall_contact(col, spot, n)
        if w_old is None:
            print(f"{label}: no wall behind it")
            continue
        hit = col.raycast(add(w_old, scale(n, 1)), n, 600)
        if hit is None:
            print(f"{label}: nothing across")
            continue
        dist, n_hit, flags = hit
        if abs(n_hit[1]) > 0.1:
            print(f"{label}: surface across is not vertical")
            continue
        w_new = add(w_old, scale(n, 1 + dist))
        mv = Move(w_old, n, w_new, n_hit)
        ok = fits(col, w_new, n_hit, mv.vector(right), up, width, height)
        print(f"{label}: wall {tuple(round(c, 1) for c in w_old)} -> across {dist:.0f} units at "
              f"{tuple(round(c, 1) for c in w_new)} normal ({n_hit[0]:.2f}, 0, {n_hit[2]:.2f}) "
              f"{'FITS' if ok else 'does not fit'}")


def main(argv):
    if len(argv) >= 4 and argv[1] == "suggest":
        suggest(Collision(argv[2]), argv[3], {int(a) for a in argv[4:]})
    elif len(argv) >= 7 and argv[1] == "apply":
        col = Collision(argv[2])
        moves = json.load(open(argv[3]))
        in_dir, out_dir, missions = argv[4], argv[5], argv[6:]
        os.makedirs(out_dir, exist_ok=True)
        dat_path = os.path.join(in_dir, f"mssn{missions[0]}.dat")
        plans = plan_moves(col, dat_path, moves)
        spots = read_spots(dat_path)
        dat = bytearray(open(dat_path, "rb").read())
        for sid, mv in plans:
            move_dat(dat, spots[sid], mv)
        for mission in missions:
            src = os.path.join(in_dir, f"mssn{mission}.dat")
            if open(src, "rb").read() != open(dat_path, "rb").read():
                sys.exit(f"mssn{mission}.dat differs from mssn{missions[0]}.dat")
            data = bytearray(open(os.path.join(in_dir, f"mssn{mission}.bin"), "rb").read())
            objs = list(tag_objects(data, len(spots)))
            for sid, mv in plans:
                move_bin(data, objs[sid], mv)
            open(os.path.join(out_dir, f"mssn{mission}.bin"), "wb").write(data)
            open(os.path.join(out_dir, f"mssn{mission}.dat"), "wb").write(dat)
        for sid, mv in plans:
            print(f"tag {sid}: wall {tuple(round(c, 1) for c in mv.w_old)} -> {tuple(round(c, 1) for c in mv.w_new)}")
        print(f"wrote {len(missions)} missions to {out_dir}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
