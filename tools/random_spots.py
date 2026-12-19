#!/usr/bin/env python3
"""Write a layout that replaces a level's tags with N copies of one tag at random walls.

Usage:
  random_spots.py <stage> <template tag> <count> <layout name> [--seed N] [--group G]
                  [--keep id,id,...] [--apart 250] [--reach 300] [--heights 5,25,45]

--heights: tag bottom heights above the ground to choose from (default 5);
--apart: minimum distance between new tags; --reach: max horizontal distance from a
place the player can stand (line of sight still required).

Every other tag except Graffiti Stops (and --keep) is removed. Spots are random
points on collision walls that pass the editor's checks: the tag's whole rectangle
sits flat on the wall with nothing in front, the ground in front is walkable
level across the tag's width), the spot is **reachable**: the ground 20 in front of
it can be seen at waist height, with no collision in between, from a vanilla spray
path point or Graffiti Stop (places the player can stand in a normal playthrough)
within 300 units horizontally and 30 vertically, and spots are at least 250 apart and
150 from Graffiti Stops. (ST1 used "within 400 of a vanilla tag" instead: 8 of its 10
spots were out of bounds; this rule rejects exactly 8 of them.) Output:
layouts/<name>.json.
"""
import json
import math
import os
import random
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from layout_tags import PLAYER_TAG_HEIGHT
from level_doc import MISSION_DIR, stage_file, story_sets
from mission_bin import tag_objects
from mission_dat import read_spots
from tagmove import Collision, add, cross, dot, fits, normalize, scale, sub, tag_frame

ROOT = os.path.dirname(TOOLS)
MIN_APART = 250.0
STOP_CLEARANCE = 150.0
REACH_H, REACH_V, WAIST = 300.0, 30.0, 20.0


def anchors(col, data, spots, objs):
    """Waist-height points where the player can stand: vanilla spray paths and Graffiti Stops."""
    pts = []
    for o in objs:
        if o["marker"]:
            pts += [struct.unpack_from("<3f", data, o["marker"] + 12 * j) for j in range(5)]
        if o["trigger_box"]:
            pts.append(spots[o["idx"]]["pos"])
    out = []
    for p in pts:
        g = ground_below(col, p)
        if g is not None:
            out.append((p[0], g + WAIST, p[2]))
    return out


def reachable(col, w, n, anchor_pts, reach_h=REACH_H):
    f = add(w, scale(n, 20))
    g = ground_below(col, f)
    if g is None:
        return False
    F = (f[0], g + WAIST, f[2])
    for A in anchor_pts:
        if math.hypot(A[0] - F[0], A[2] - F[2]) > reach_h or abs(A[1] - F[1]) > REACH_V:
            continue
        d = sub(F, A)
        length = math.sqrt(dot(d, d))
        if length < 1 or col.raycast(A, scale(d, 1 / length), length - 1) is None:
            return True
    return False


def triangles(col, smallest):
    """(area, its 3 corners, its normal) of every collision triangle of at least that area."""
    for _, _, tris in col.models:
        for v0, v1, v2, flags in tris:
            c = cross(sub(v1, v0), sub(v2, v0))
            area = math.sqrt(dot(c, c)) / 2
            if area >= smallest:
                yield area, v0, v1, v2, normalize(c)


def walls(col):
    """Front-facing vertical wall triangles with their area (for area-weighted sampling)."""
    return [(area, v0, v1, v2, normalize((n[0], 0.0, n[2]))) for area, v0, v1, v2, n in triangles(col, 50) if abs(n[1]) <= 0.05]


def ground_below(col, p):
    hit = col.raycast(add(p, (0, 30, 0)), (0, -1, 0), 120)
    return None if hit is None else p[1] + 30 - hit[0]


def try_spot(col, tri, rng, width, height, heights=(PLAYER_TAG_HEIGHT,)):
    _, v0, v1, v2, n = tri
    a, b = rng.random(), rng.random()
    if a + b > 1:
        a, b = 1 - a, 1 - b
    p = add(v0, add(scale(sub(v1, v0), a), scale(sub(v2, v0), b)))
    right = (n[2], 0.0, -n[0])
    g = ground_below(col, add(p, scale(n, 20)))
    if g is None:
        return None
    w = (p[0], g + rng.choice(heights), p[2])
    hit = col.raycast(add(w, scale(n, 10)), scale(n, -1), 12, front_only=True)
    if hit is None or dot(hit[1], n) < 0.99:
        return None
    w = add(w, scale(n, 10 - hit[0]))
    for x in (-width / 2, width / 2):  # level, walkable ground across the width
        ge = ground_below(col, add(add(w, scale(right, x)), scale(n, 20)))
        if ge is None or abs(ge - g) > 3:
            return None
    if not fits(col, w, n, right, (0.0, 1.0, 0.0), width, height):
        return None
    return w, n


def main(argv):
    if len(argv) < 5:
        sys.exit(__doc__)
    stage, template, count, name = int(argv[1]), int(argv[2]), int(argv[3]), argv[4]
    opts = dict(zip(argv[5::2], argv[6::2]))
    rng = random.Random(int(opts.get("--seed", 1)))
    group = int(opts.get("--group", 0))
    keep = {int(k) for k in opts.get("--keep", "").split(",") if k}
    apart = float(opts.get("--apart", MIN_APART))
    reach_h = float(opts.get("--reach", REACH_H))
    heights = [float(h) for h in opts.get("--heights", str(PLAYER_TAG_HEIGHT)).split(",")]

    sets = story_sets(stage)
    m0 = sets[0][0]
    dat = open(os.path.join(MISSION_DIR, f"mssn{m0}.dat"), "rb").read()
    spots = read_spots(os.path.join(MISSION_DIR, f"mssn{m0}.dat"))
    bin_data = open(os.path.join(MISSION_DIR, f"mssn{m0}.bin"), "rb").read()
    objs = list(tag_objects(bin_data, len(spots)))
    stops = [s for s, o in zip(spots, objs) if o["trigger_box"]]
    width, height = tag_frame(dat, spots[template])[3:5]
    col = Collision(stage_file(stage))
    tris = walls(col)
    anchor_pts = anchors(col, bin_data, spots, objs)
    total = sum(t[0] for t in tris)

    chosen, tries = [], 0
    while len(chosen) < count and tries < 200000:
        tries += 1
        r = rng.random() * total
        for tri in tris:
            r -= tri[0]
            if r <= 0:
                break
        spot = try_spot(col, tri, rng, width, height, heights)
        if spot is None:
            continue
        w, n = spot
        if any(math.dist(w, c[0]) < apart for c in chosen) or \
                any(math.dist(w, s["pos"]) < STOP_CLEARANCE for s in stops):
            continue
        if not reachable(col, w, n, anchor_pts, reach_h):
            continue
        chosen.append((w, n))
    if len(chosen) < count:
        sys.exit(f"only found {len(chosen)} spots after {tries} tries")

    tags = [{"new": f"r{k + 1}", "clone": template, "group": group,
             "wall": [round(c, 3) for c in w], "normal": [round(n[0], 4), 0, round(n[2], 4)]}
            for k, (w, n) in enumerate(chosen)]
    remove = [s["id"] for s, o in zip(spots, objs) if not o["trigger_box"] and s["id"] not in keep]
    layout = {"name": name, "stage": stage, "seed": int(opts.get("--seed", 1)),
              "options": {"apart": apart, "reach": reach_h, "heights": heights},
              "note": f"{count} copies of tag {template} at random walls (tools/random_spots.py)",
              "tags": tags, "remove": remove}
    path = os.path.join(ROOT, "layouts", f"{name}.json")
    json.dump(layout, open(path, "w"), indent=1)
    print(f"{len(chosen)} spots after {tries} tries -> {path}")
    for t in tags:
        print(f"  {t['new']}: wall {t['wall']} facing {t['normal']}")


if __name__ == "__main__":
    main(sys.argv)
