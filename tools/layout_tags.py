"""layout.py's tags: where each one goes (plan_tag) and the .dat / .bin edits of a story tag set (build_set)."""
import math
import os
import struct
import sys

from mission_bin import SUB_SIZE, tag_objects
from mission_dat import HEADER_SIZE, read_spots
from mission_header import MISSION_DIR
from tagcount import add_tag, list_capacity, remove_tags, retype_tag, set_groups
from tagmove import (Move, add, cross, dot, fits, floor_below, move_bin, move_dat, normalize, scale, sub, tag_frame,
                     wall_contact)

# Distances in front of a flat wall used by the game's own flat tags (16, 17, 23, 25-27).
POS_FRONT = 1.0
MESH_FRONT = 0.433
SUB_FRONT = (POS_FRONT + 5, POS_FRONT - 5)   # sub-marker +144 / +156
MARKER_FRONT = 5.0
# Mission 0110 only: Graffiti Stop tutorial cutscene trigger boxes (6 points + 2 rotations).
TUTORIAL_STAGE, TUTORIAL_MISSION = 12, "0110"   # only known for Dogenzaka Hill
TUTORIAL_BOXES = (110620, 110988)
TUTORIAL_OFF_DROP = -20000.0   # "tutorial": "off" moves the boxes this far down, out of the level
# "player": QS mod readout (x, y, z, angle) of where the player stands: feet position in game
# coordinates (verified on the Graffiti Stop). A wall tag's bottom goes this far above the feet.
PLAYER_TAG_HEIGHT = 5.0
PLAYER_WALL_REACH = 60.0


def blender_to_game(b):
    return (b[0], b[2], -b[1])


def spot_point(entry, key):
    if "blender" in entry:
        return blender_to_game(entry["blender"])
    if "player" in entry:
        x, y, z = entry["player"][:3]
        return (x, y if key == "floor" else y + entry.get("height", PLAYER_TAG_HEIGHT), z)
    return tuple(entry[key])


# ---------- finding walls and floors ----------

def find_wall(col, point, reach=15.0):
    """Nearest vertical wall to point within reach: (contact point, normal facing out of the wall).

    A point on a wall surface works (Blender cursor), and so does a point in front of
    it (player position): the wall face whose plane is closest to the point wins.
    """
    best = None
    for k in range(72):
        a = math.radians(k * 5)
        d = (math.sin(a), 0.0, math.cos(a))
        hit = col.raycast(sub(point, scale(d, 20)), d, 20 + reach, front_only=True)
        if hit is None:
            continue
        t, n, _ = hit
        if abs(n[1]) > 0.1 or dot(n, d) > -0.5:
            continue
        contact = add(sub(point, scale(d, 20)), scale(d, t))
        dist = abs(dot(sub(point, contact), normalize((n[0], 0.0, n[2]))))
        if best is None or dist < best[0]:
            best = (dist, contact, n)
    if best is None or best[0] > reach:
        return None
    dist, contact, n = best
    n = normalize((n[0], 0.0, n[2]))
    # foot of the perpendicular from the point onto that wall plane
    return add(point, scale(n, -dot(sub(point, contact), n))), n


def facing_wall(col, point, angle, reach):
    """Wall the player looks at: QS mod angle in degrees, 0 = +Z, 90 = +X (calibrated on
    10 readings taken facing walls). Returns (contact point, normal) or None."""
    a = math.radians(angle)
    d = (math.sin(a), 0.0, math.cos(a))
    hit = col.raycast(point, d, reach, front_only=True)
    if hit is None or abs(hit[1][1]) > 0.1:
        return None
    return add(point, scale(d, hit[0])), normalize((hit[1][0], 0.0, hit[1][2]))


def floor_fits(col, point, half=17.5):
    for dx in (-half, 0, half):
        for dz in (-half, 0, half):
            f = floor_below(col, (point[0] + dx, point[1] + 5, point[2] + dz))
            if f is None or abs(f[1] - point[1]) > 2:
                return False
    return True


def mesh_wall(dat, spot, n):
    """Wall point behind a tag taken from its mesh (front-most vertex minus the usual gap)."""
    nrow = spot["normal"]
    z = max(struct.unpack_from("<f", dat, spot["offset"] + HEADER_SIZE + k * spot["vsize"] + 12)[0]
            for k in range(spot["verts"]))
    return add(spot["pos"], scale(n, z * math.sqrt(dot(nrow, nrow)) - MESH_FRONT))


# ---------- snapping a curved tag onto a flat wall ----------

def flatten_dat(dat, spot, w, n):
    """Flatten the mesh of a moved spot (matrix already transformed) onto its new wall."""
    o = spot["offset"]
    m = list(struct.unpack_from("<16f", dat, o + 16))
    nrow = m[8:11]
    nlen = math.sqrt(dot(nrow, nrow))
    pos = m[12:15]
    pos = add(pos, scale(n, POS_FRONT - dot(sub(pos, w), n)))
    struct.pack_into("<3f", dat, o + 64, *pos)
    z = -(POS_FRONT - MESH_FRONT) / nlen
    for k in range(spot["verts"]):
        struct.pack_into("<f", dat, o + HEADER_SIZE + k * spot["vsize"] + 12, z)
    struct.pack_into("<f", dat, o + 120, z)  # bounding sphere centre z
# Spray layout of the game's flat wall tags, in the tag frame (x across, y up from the
# tag bottom, z out of the wall), per size class. Measured on flat tags 25 (SS),
# 17 (S), 16/23 (M) and 20 (L); XL extrapolated from L.
#   path:  half-width of the 5-point spray path (at y 0, z MARKER_FRONT)
#   box_x: half-width of the tag object's spray box; box_y: its bottom/top; depth: how far out
#   subs:  x of each sub-marker (its own box is x +/- 30, same y and depth)
#   scale: height scale of the box frame matrices (see write_spray)
SPRAY_CLASSES = {
    0: dict(path=5, box_x=30, box_y=(-15.0, 25.0), depth=40.0, subs=[0], scale=1.0),
    1: dict(path=10, box_x=30, box_y=(-10.2, 29.8), depth=45.1, subs=[0], scale=1.0),
    2: dict(path=26, box_x=47, box_y=(-5.0, 35.0), depth=40.0, subs=[17, 0, -17], scale=1.0),
    3: dict(path=48, box_x=70, box_y=(-5.5, 42.5), depth=40.0, subs=[40, 24, 8, -8, -24, -40], scale=1.2),
    4: dict(path=96, box_x=118, box_y=(-5.5, 42.5), depth=40.0, subs=[72 - 16 * j for j in range(10)],
            scale=1.2),
}
SUB_HALF = 30
# The spray box must contain the player: on every flat vanilla tag its bottom sits about
# 5 below the ground in front of the tag (L3: a box above the ground was unsprayable).
BOX_BELOW_GROUND = 5.0
GROUND_SEARCH = 60.0


class Frame:
    """Tag frame on a wall: origin = bottom-centre on the wall, axes right / up / out."""

    def __init__(self, origin, right, normal, up=(0.0, 1.0, 0.0)):
        self.o, self.r, self.n = origin, normalize(right), normalize(normal)
        self.u = normalize(up)

    def world(self, x, y, z):
        return add(self.o, add(scale(self.r, x), add(scale(self.u, y), scale(self.n, z))))

    def local(self, p):
        d = sub(p, self.o)
        return (dot(d, self.r), dot(d, self.u), dot(d, self.n))


def put(data, offset, p, copies=1):
    for j in range(copies):
        struct.pack_into("<3f", data, offset + 12 * j, *p)


def get(data, offset):
    return struct.unpack_from("<3f", data, offset)


def read_spray(data, obj, frame):
    """Spray data of a tag in its own frame (for copying it to another tag)."""
    subs = [(frame.local(get(data, e)), frame.local(get(data, e + 36)), frame.local(get(data, e + 144)),
             frame.local(get(data, e + 156)))
            for e in (obj["sub_offset"] + SUB_SIZE * k for k in range(obj["sub_count"]))]
    return dict(box=(frame.local(get(data, obj["offset"])), frame.local(get(data, obj["offset"] + 36))),
                center=frame.local(get(data, obj["offset"] + 144)), subs=subs,
                scale=get(data, obj["offset"] + 72 + 48)[1],
                path=[frame.local(get(data, obj["marker"] + 12 * j)) for j in range(5)] if obj["marker"] else None)


def class_spray(cls, height, count):
    c = SPRAY_CLASSES[cls]
    (y0, y1), d = c["box_y"], c["depth"]
    xs = c["subs"] if len(c["subs"]) == count else [c["box_x"] * (1 - 2 * (k + 0.5) / count) for k in range(count)]
    return dict(box=((-c["box_x"], y0, 0.0), (c["box_x"], y1, d)),
                center=(0.0, height / 2, POS_FRONT + 10), scale=c["scale"],
                subs=[((x - SUB_HALF, y0, 0.0), (x + SUB_HALF, y1, d), (x, height / 2, SUB_FRONT[0]),
                       (x, height / 2, SUB_FRONT[1])) for x in xs],
                path=[(c["path"] * (k / 2 - 1), 0.0, MARKER_FRONT) for k in range(5)])


def ground_in_front(col, frame, width):
    """Lowest ground height (relative to the tag bottom) 10-30 units in front of the tag, or None."""
    heights = []
    for x in (-width / 2, 0, width / 2):
        for z in (10, 20, 30):
            hit = col.raycast(frame.world(x, 40, z), (0, -1, 0), 40 + GROUND_SEARCH)
            if hit:
                heights.append(40 - hit[0])
    return min(heights) if heights else None


def fit_box_to_ground(spray, ground):
    """Lower the spray boxes so their bottom is BOX_BELOW_GROUND below the ground."""
    y0 = min(spray["box"][0][1], ground - BOX_BELOW_GROUND)
    low = lambda c: (c[0], min(c[1], y0), c[2])
    spray["box"] = (low(spray["box"][0]), spray["box"][1])
    spray["subs"] = [(low(c1), c2, f, b) for c1, c2, f, b in spray["subs"]]
    return spray


def write_frame_rows(data, offset, frame, s):
    """The two 3x3 matrices after each spray box: (-right, -s*up, -out) and (right, s*up, out).

    The game reads the box in this frame. On every flat vanilla tag the rows match this
    exactly; curved tags have them tilted to their wall, so they must be rebuilt (L2:
    keeping tag 4's tilted rows put its spray range out of reach).
    """
    rows = [scale(frame.r, -1), scale(frame.u, -s), scale(frame.n, -1), frame.r, scale(frame.u, s), frame.n]
    for j, row in enumerate(rows):
        put(data, offset + 12 * j, row)


def write_spray(data, obj, frame, spray, path_world=None, box_frame=None):
    """Write spray boxes, frames, centre, sub-markers and path (local spray layout) into a tag's .bin data.

    box_frame (default: frame) is the frame of the spray boxes; for a tilted tag it stays
    upright like on vanilla tags with tilted graffiti (6, 9, 19, 33, 37), while marker
    points and the path follow the tilted tag frame.
    """
    bf = box_frame or frame
    write_frame_rows(data, obj["offset"] + 72, bf, spray["scale"])
    put(data, obj["offset"], bf.world(*spray["box"][0]), 3)
    put(data, obj["offset"] + 36, bf.world(*spray["box"][1]), 3)
    put(data, obj["offset"] + 144, frame.world(*spray["center"]))
    subs = spray["subs"]
    if len(subs) != obj["sub_count"]:
        raise ValueError(f"spray data has {len(subs)} sub-markers, tag needs {obj['sub_count']}")
    for k, (c1, c2, front, back) in enumerate(subs):
        e = obj["sub_offset"] + SUB_SIZE * k
        write_frame_rows(data, e + 72, bf, spray["scale"])
        put(data, e, bf.world(*c1), 3)
        put(data, e + 36, bf.world(*c2), 3)
        put(data, e + 144, frame.world(*front))
        put(data, e + 156, frame.world(*back))
    if obj["marker"]:
        pts = path_world or [frame.world(*p) for p in spray["path"]]
        for j, p in enumerate(pts):
            put(data, obj["marker"] + 12 * j, p)


# ---------- Graffiti Stop extras ----------

def stop_spawn_entries(orig_bin, stop_pos_bytes):
    """Offsets of the 44-byte character-spawn entries (position + angle) of the Graffiti Stop."""
    hits, i = [], orig_bin.find(stop_pos_bytes)
    while i >= 0:
        hits.append(i)
        i = orig_bin.find(stop_pos_bytes, i + 1)
    return hits


def edit(data, offset, fn):
    struct.pack_into("<3f", data, offset, *fn(struct.unpack_from("<3f", data, offset)))


def move_stop_extras(data, obj, mv, spawn_offsets, yaw_units, tutorial):
    """Move the Graffiti Stop's trigger and spawn entries with mv; tutorial is the move
    for the mission-0110 tutorial cutscene boxes (None = leave them)."""
    if obj["trigger_box"]:
        t = obj["trigger_box"]
        for j in range(6):
            edit(data, t + 12 * j, mv.point)
        for j in range(6):
            edit(data, t + 72 + 12 * j, mv.vector)
    if obj["trigger_matrix"]:
        t = obj["trigger_matrix"]
        for row in range(3):
            edit(data, t + 16 * row, mv.vector)
        edit(data, t + 48, mv.point)
    for o in spawn_offsets:
        edit(data, o, mv.point)
        if yaw_units:  # angle as signed 32-bit, 65536 = 360 degrees (direction unverified)
            a = struct.unpack_from("<i", data, o + 16)[0]
            struct.pack_into("<i", data, o + 16, a + yaw_units)
    if tutorial:
        for base in TUTORIAL_BOXES:
            for j in range(6):
                edit(data, base + 12 * j, tutorial.point)
            for j in range(6):
                edit(data, base + 72 + 12 * j, tutorial.vector)


class Shift:
    """Plain translation (used to send the tutorial trigger out of reach)."""

    def __init__(self, offset):
        self.offset = offset

    def point(self, p):
        return add(p, self.offset)

    def vector(self, v):
        return v


class YawMove(Move):
    def __init__(self, w_old, w_new, degrees):
        self.w_old, self.w_new = w_old, w_new
        a = math.radians(degrees)
        c, s = math.cos(a), math.sin(a)
        self.rot = lambda v: (c * v[0] + s * v[2], v[1], -s * v[0] + c * v[2])


def rotate_about(v, axis, degrees):
    """Rodrigues rotation of vector v about unit axis."""
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return add(add(scale(v, c), scale(cross(axis, v), s)), scale(axis, dot(axis, v) * (1 - c)))


class FloorMove:
    """Lays a wall tag flat on a floor (user, 2026-11-21: the prototype's floor tags where the level has no floor tag
    to clone): its wall normal turned up (90 degrees about normal x up), then turned about Y so its right points along
    `want_right`; x -> R(x - w_old) + w_new. The spray boxes / path turn with it (in front of the wall -> above the floor)."""

    def __init__(self, w_old, n_old, w_new, right_old, want_right):
        self.w_old, self.w_new = w_old, w_new
        axis = normalize(cross(normalize((n_old[0], 0.0, n_old[2])), (0.0, 1.0, 0.0)))
        r = rotate_about(right_old, axis, 90)
        a = math.atan2(want_right[0], want_right[2]) - math.atan2(r[0], r[2])
        c, sn = math.cos(a), math.sin(a)
        self.rot = lambda v: (lambda w: (c * w[0] + sn * w[2], w[1], -sn * w[0] + c * w[2]))(rotate_about(v, axis, 90))

    def point(self, p):
        return add(self.rot(sub(p, self.w_old)), self.w_new)

    def vector(self, v):
        return self.rot(v)


class TiltMove(Move):
    """A move followed by a tilt in the wall plane about the tag's new bottom-centre.

    Positive degrees raise the tag's right end (rotation about right x up).
    """

    def __init__(self, base, right, up, degrees):
        self.base, self.w_new = base, base.w_new
        self.axis = normalize(cross(normalize(right), normalize(up)))
        self.degrees = degrees

    def vector(self, v):
        return rotate_about(self.base.vector(v), self.axis, self.degrees)

    def point(self, p):
        return add(self.w_new, rotate_about(sub(self.base.point(p), self.w_new), self.axis, self.degrees))


def slope_along_wall(col, w, right, normal, width):
    """Ground slope along the wall under a tag, in degrees (+ = ground rises towards the tag's right)."""
    for span in (width, width / 2, width / 4):  # narrower if an end has no ground
        ys = []
        for x in (-span / 2, span / 2):
            p = add(add(w, scale(right, x)), add(scale(normal, 4), (0, 40, 0)))
            hit = col.raycast(p, (0, -1, 0), 120)
            if hit is None:
                break
            ys.append(p[1] - hit[0])
        if len(ys) == 2:
            return math.degrees(math.atan2(ys[1] - ys[0], span))
    return None


def position_map(ref_spots, spots):
    """Reference tag index -> index in another set (same spot within 3 units), else None."""
    out = {}
    for r in ref_spots:
        best = min(spots, key=lambda s: math.dist(s["pos"], r["pos"]), default=None)
        out[r["id"]] = best["id"] if best and math.dist(best["pos"], r["pos"]) < 3 else None
    return out


# ---------- one tag's move ----------

PLACED = ("wall", "blender", "player", "floor", "floor_tag")   # the keys that give a tag a new spot


def rounded(p):
    return tuple(round(c, 1) for c in p)


def tag_plan(mv, plane=None, rotate=0, spray=None, path=None, frames=None, tutorial=None, stop=False):
    """One tag's move and spray data, in reference-set numbering."""
    return dict(mv=mv, plane=plane, rotate=rotate, spray=spray, path=path, frames=frames, tutorial=tutorial, stop=stop)


class Tagger:
    """Plans a layout's tags on a story tag set's files: one method per kind of tag."""

    def __init__(self, dat, ref_bin, spots, col, stage, problems):
        self.dat, self.bin, self.spots, self.col, self.stage, self.problems = dat, ref_bin, spots, col, stage, problems
        self.objs = list(tag_objects(ref_bin, len(spots)))

    def plan(self, entry, sid):
        if self.objs[sid]["trigger_box"]:
            return self.stop(entry, sid)
        return self.floor_tag(entry, sid) if "floor_tag" in entry else self.wall_tag(entry, sid)

    def contact(self, spot, n):
        """The wall point behind a tag."""
        return wall_contact(self.col, spot, n) or mesh_wall(self.dat, spot, n)

    def vanilla_frame(self, sid):
        s = self.spots[sid]
        n, right = tag_frame(self.dat, s)[:2]
        return Frame(self.contact(s, n), right, n)

    # -- Graffiti Stop: floor tag with a Start-menu trigger

    def stop(self, entry, sid):
        w_old = floor_below(self.col, self.spots[sid]["pos"])
        placed = any(k in entry for k in ("floor", "blender", "player"))
        target = spot_point(entry, "floor") if placed else w_old
        w_new = floor_below(self.col, target)
        if w_new is None or w_old is None:
            sys.exit(f"tag {sid}: no floor found under {target}")
        if placed and not floor_fits(self.col, w_new):
            self.problems.append(f"tag {sid}: floor is not flat under the Graffiti Stop")
        rotate, tut = entry.get("rotate", 0), entry.get("tutorial", "follow")
        mv = YawMove(w_old, w_new, rotate)
        print(f"tag {sid} (Graffiti Stop): floor {rounded(w_old)} -> {rounded(w_new)}, rotate {rotate}"
              + (f", tutorial trigger: {tut if isinstance(tut, str) else 'own spot'}" if self.stage == TUTORIAL_STAGE else ""))
        return tag_plan(mv, rotate=rotate, tutorial=self.tutorial_move(entry, sid, w_old, mv), stop=True)

    def tutorial_move(self, entry, sid, w_old, mv):
        """How the Graffiti Stop tutorial's trigger boxes move (None: they stay)."""
        tut = entry.get("tutorial", "follow")
        if self.stage != TUTORIAL_STAGE:
            if "tutorial" in entry:
                self.problems.append(f"tag {sid}: \"tutorial\" is only known for Dogenzaka Hill; ignored")
            return None
        if tut == "follow":
            return mv
        if tut == "stay":
            return None
        if tut == "off":
            return Shift((0.0, TUTORIAL_OFF_DROP, 0.0))
        if not isinstance(tut, dict):
            sys.exit(f"tag {sid}: tutorial must be follow, stay, off or a spot, not {tut!r}")
        t_new = floor_below(self.col, spot_point(tut, "floor"))
        if t_new is None:
            sys.exit(f"tag {sid}: no floor found under the tutorial spot")
        return YawMove(w_old, t_new, tut.get("rotate", 0))

    # -- a tag lying on the floor (user, 2026-11-21: the prototype's floor tags)

    def floor_tag(self, entry, sid):
        spot = self.spots[sid]
        n_old, right, up, width, height, flat = tag_frame(self.dat, spot)
        target = tuple(entry["floor_tag"])
        fl = floor_below(self.col, (target[0], target[1] + 5, target[2]))
        if fl and abs(fl[1] - target[1]) < 15:
            target = (fl[0], fl[1] + 0.5, fl[2])
        want = normalize((entry["right"][0], 0.0, entry["right"][2]))
        if abs(normalize(spot["normal"])[1]) > 0.7:   # cloned from a floor tag: moved flat, turned about Y
            mv = YawMove(tuple(spot["pos"]), target,
                         math.degrees(math.atan2(want[0], want[2]) - math.atan2(right[0], right[2])))
            how = "a floor tag moved"
        else:   # a wall tag laid on the floor
            mv = FloorMove(self.contact(spot, n_old), n_old, target, right, want)
            how = "a wall tag laid flat (its spray data turned with it: untested)"
        print(f"tag {sid} ({width:.0f}x{height:.0f}): floor tag at {rounded(target)}, {how}")
        return tag_plan(mv)

    # -- wall tags

    def new_wall(self, entry, sid):
        """(point, normal) of the wall the entry puts the tag on."""
        target = spot_point(entry, "wall")
        if "normal" in entry:
            return target, normalize((entry["normal"][0], 0.0, entry["normal"][2]))
        reach = PLAYER_WALL_REACH if "player" in entry else 15.0
        found = None
        if "player" in entry and len(entry["player"]) > 3:
            found = facing_wall(self.col, target, entry["player"][3], reach)
        found = found or find_wall(self.col, target, reach)
        if found is None:
            sys.exit(f"tag {sid}: no wall within {reach:.0f} units of {rounded(target)}")
        return found

    def tilt(self, entry, sid, wall, right, normal, width):
        """The tag's tilt along a slope, in degrees ("auto": measured)."""
        tilt = entry.get("tilt", 0)
        if tilt != "auto":
            return tilt
        tilt = slope_along_wall(self.col, wall, right, normal, width)
        if tilt is None:
            self.problems.append(f"tag {sid}: could not measure the slope (no ground at an end); not tilted")
            return 0
        return 0 if abs(tilt) < 1 else tilt

    def wall_tag(self, entry, sid):
        spot = self.spots[sid]
        n_old, right, up, width, height, flat = tag_frame(self.dat, spot)
        w_old = self.contact(spot, n_old)
        w_new, n_new = self.new_wall(entry, sid)
        mv = Move(w_old, n_old, w_new, n_new)
        if entry.get("slide"):  # nudge along the wall, + = the tag's right
            w_new = add(w_new, scale(normalize(mv.vector(right)), entry["slide"]))
            mv = Move(w_old, n_old, w_new, n_new)
        tilt = self.tilt(entry, sid, w_new, normalize(mv.vector(right)), n_new, width)
        if tilt:
            mv = TiltMove(mv, mv.vector(right), (0.0, 1.0, 0.0), tilt)
        r_new, u_new = normalize(mv.vector(right)), normalize(mv.vector((0.0, 1.0, 0.0)))
        if not fits(self.col, w_new, n_new, r_new, u_new, width, height):
            self.problems.append(f"tag {sid}: {width:.0f}x{height:.0f} does not sit flat on the wall "
                                 f"at {rounded(w_new)} or something blocks it")
        frame = Frame(w_new, r_new, n_new, u_new)
        box_frame = Frame(w_new, (r_new[0], 0.0, r_new[2]), n_new) if tilt else None
        spray, how = self.spray(entry, sid, frame, width, height, tilt)
        path = custom_path(entry, sid)
        print(f"tag {sid} ({width:.0f}x{height:.0f}{', flattened' if not flat else ''}): wall "
              f"{rounded(w_old)} -> {rounded(w_new)} "
              f"facing ({n_new[0]:.2f}, 0, {n_new[2]:.2f})" + (f", tilted {tilt:.1f}°" if tilt else "") +
              f"; spray data {how}{', custom path' if path else ''}")
        return tag_plan(mv, None if flat else (w_new, n_new), spray=spray, path=path, frames=(frame, box_frame))

    def spray(self, entry, sid, frame, width, height, tilt):
        """(the tag's new spray data or None, what was done)."""
        if "spray_from" in entry:
            return self.copied_spray(entry["spray_from"], sid, height)
        if entry.get("keep_spray", False):
            return None, "kept"
        # rebuilt by default: a tag's own spray data is tied to its vanilla spot's approach
        spray, how = class_spray(self.spots[sid]["count"], height, self.objs[sid]["sub_count"]), "rebuilt for its class"
        if "player" in entry:  # where the player actually stands (ledge, curb, rail...)
            ground = entry["player"][1] - frame.o[1]
            spray["path"] = [(x, ground + PLAYER_TAG_HEIGHT, z) for x, _, z in spray["path"]]
        else:
            ground = ground_in_front(self.col, frame, width)
        if ground is None:
            self.problems.append(f"tag {sid}: no ground within {GROUND_SEARCH:.0f} units below the tag in front; "
                                 "if it is reached from a rail or ledge use spray_from or path")
        else:
            spray = fit_box_to_ground(spray, ground)
            how += f", box bottom {spray['box'][0][1]:.1f} (ground {ground:.1f})"
        if tilt:
            stretch_boxes(spray, tilt)
            how += ", upright boxes stretched for the slope"
        return spray, how

    def copied_spray(self, ref, sid, height):
        obj = self.objs[sid]
        spray, how = read_spray(self.bin, self.objs[ref], self.vanilla_frame(ref)), f"copied from tag {ref}"
        if len(spray["subs"]) != obj["sub_count"]:
            own = class_spray(self.spots[sid]["count"], height, obj["sub_count"])
            (x0, y0, z0), (x1, y1, z1) = spray["box"]
            own["subs"] = [((a[0], y0, z0), (b[0], y1, z1), f, k) for a, b, f, k in own["subs"]]
            spray = dict(own, box=spray["box"], center=spray["center"], path=spray["path"])
            how += " (sub-markers from its class: different count)"
        return spray, how


def stretch_boxes(spray, tilt):
    """Upright spray boxes must cover the slope across their width."""
    grow = abs(math.tan(math.radians(tilt)))

    def taller(c1, c2):
        extra = grow * max(abs(c1[0]), abs(c2[0]))
        return (c1[0], c1[1] - extra, c1[2]), (c2[0], c2[1] + extra, c2[2])
    spray["box"] = taller(*spray["box"])
    spray["subs"] = [(*taller(c1, c2), f, b) for c1, c2, f, b in spray["subs"]]


def custom_path(entry, sid):
    """The entry's own spray path (5 points), or None."""
    if "path" not in entry and "path_blender" not in entry:
        return None
    pts = entry.get("path") or [blender_to_game(p) for p in entry["path_blender"]]
    if len(pts) != 5:
        sys.exit(f"tag {sid}: a spray path needs exactly 5 points")
    return [tuple(p) for p in pts]


# ---------- a story tag set ----------

class TagSet:
    """One story tag set (missions with identical .dat) and the layout's edits to it."""

    def __init__(self, missions, layout, ref_spots):
        self.missions, self.first, self.layout, self.problems = missions, missions[0], layout, []
        path = os.path.join(MISSION_DIR, f"mssn{self.first}.dat")
        self.dat = open(path, "rb").read()
        self.idmap = position_map(ref_spots, read_spots(path))          # reference vanilla id -> this set's id
        self.bins = {m: bytearray(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()) for m in missions}
        self.capacity = {m: list_capacity(b) for m, b in self.bins.items()}
        self.new_ids = {}

    def mapped(self, ref_id, what):
        k = self.idmap.get(ref_id)
        if k is None:
            self.problems.append(f"mssn{self.first} set: reference tag {ref_id} is not in this set; {what} skipped")
        return k

    def retype(self):
        for e in [e for e in self.layout["tags"] if "retype" in e]:
            t, c = self.mapped(e["id"], "retype"), self.mapped(e["retype"], "retype")
            if t is not None and c is not None:
                self.dat = retype_tag(self.dat, self.bins, t, c)
        if self.layout.get("pad_bin"):  # test only: grow every .bin with unused zero bytes
            for b in self.bins.values():
                b.extend(b"\0" * self.layout["pad_bin"])

    def add_new(self, verbose):
        for e in [e for e in self.layout["tags"] if "new" in e]:
            if not any(k in e for k in PLACED):
                sys.exit(f"new tag {e['new']}: give a spot (wall / blender / player)")
            c = self.mapped(e["clone"], f"new tag {e['new']}")
            if c is None:
                continue
            self.dat, idx, gid = add_tag(self.dat, self.bins, c, e.get("group"), e.get("gid"), self.capacity)
            self.new_ids[e["new"]] = idx
            if verbose:
                print(f"new tag {e['new']!r}: clone of tag {e['clone']} -> tag {idx} (own id {gid})")

    def number(self, key):
        """This set's number of a reference tag or a new tag (None: not in it)."""
        kind, k = key
        return (self.idmap if kind == "id" else self.new_ids).get(k)

    def plan(self, spots, col, stage):
        """The reference set's plans: every move, worked out once."""
        tagger = Tagger(self.dat, bytes(self.bins[self.first]), spots, col, stage, self.problems)
        plans = []
        for entry in self.layout["tags"]:
            key = ("new", entry["new"]) if "new" in entry else ("id", entry["id"])
            sid = self.number(key)
            placed = any(k in entry for k in PLACED)
            if not placed and not (tagger.objs[sid]["trigger_box"] and "tutorial" in entry):
                continue  # no new spot: only options such as "group"
            plans.append(dict(tagger.plan(entry, sid), key=key))
        return plans

    def move(self, plans, spots):
        todo = []
        self.dat = bytearray(self.dat)
        for plan in plans:
            sid = self.number(plan["key"])
            if sid is None:
                self.problems.append(f"mssn{self.first} set: {plan['key'][1]} not in this set; move skipped")
                continue
            todo.append((sid, plan))
            move_dat(self.dat, spots[sid], plan["mv"])
            if plan["plane"]:
                flatten_dat(self.dat, spots[sid], *plan["plane"])
        for mission in self.missions:
            self.bins[mission] = moved_bin(bytes(self.bins[mission]), todo, len(spots), mission)

    def regroup(self, verbose):
        groups = {}
        for e in self.layout["tags"]:
            if "group" in e and "new" not in e:
                k = self.mapped(e["id"], "group change")
                if k is not None:
                    groups[k] = e["group"]
        if groups:
            set_groups(self.bins, groups, self.capacity)
            if verbose:
                print("groups changed: " + ", ".join(f"tag {k} -> group {g}" for k, g in sorted(groups.items())))

    def remove(self, verbose):
        """Returns {old number: new number} of the tags left."""
        if not self.layout.get("remove"):
            return {}
        gone = [k for k in (self.mapped(r, "removal") for r in self.layout["remove"]) if k is not None]
        self.dat, renumber = remove_tags(bytes(self.dat), self.bins, gone, self.capacity)
        if verbose:
            shifted = {old: new for old, new in renumber.items() if old != new}
            print(f"removed tags {sorted(self.layout['remove'])}; {len(renumber)} tags left; renumbered: " +
                  ", ".join(f"{o}->{n}" for o, n in sorted(shifted.items())))
        return renumber


def moved_bin(orig, todo, count, mission):
    """A mission's .bin with the planned moves ([(tag, plan)])."""
    data = bytearray(orig)
    objs = list(tag_objects(data, count))
    for sid, plan in todo:
        move_bin(data, objs[sid], plan["mv"])
        if plan["spray"]:
            write_spray(data, objs[sid], plan["frames"][0], plan["spray"], plan["path"], plan["frames"][1])
        elif plan["path"]:
            for j, p in enumerate(plan["path"]):
                put(data, objs[sid]["marker"] + 12 * j, p)
        if plan["stop"]:
            # character-spawn entries: same x and z as the trigger matrix position (y is the
            # floor height), all located before the tag tables
            tm = objs[sid]["trigger_matrix"]
            marker_base = min(o["marker"] for o in objs if o["marker"])
            spawn = [o for o in stop_spawn_entries(orig, orig[tm + 48:tm + 52])
                     if o < marker_base and orig[o + 8:o + 12] == orig[tm + 56:tm + 60]]
            move_stop_extras(data, objs[sid], plan["mv"], spawn, round(plan["rotate"] * 65536 / 360),
                             tutorial=plan["tutorial"] if mission == TUTORIAL_MISSION else None)
    return data


def build_set(missions, layout, ref_spots, col, out_dir, stage, plans=None):
    """Apply the layout to one story tag set (missions with identical .dat) and write its files: (plans, problems, numbering).

    The first (reference) set is called with plans=None: it works out the plans; other sets map reference numbers by position.
    """
    reference = plans is None
    ts = TagSet(missions, layout, ref_spots)
    ts.retype()
    ts.add_new(reference)
    src_dir = os.path.join(out_dir, "base", f"set_{ts.first}")
    os.makedirs(src_dir, exist_ok=True)
    dat_path = os.path.join(src_dir, f"mssn{ts.first}.dat")
    open(dat_path, "wb").write(ts.dat)
    spots = read_spots(dat_path)
    if reference:
        plans = ts.plan(spots, col, stage)
    ts.move(plans, spots)
    ts.regroup(reference)
    renumber = ts.remove(reference)
    for m in missions:
        open(os.path.join(out_dir, f"mssn{m}.bin"), "wb").write(ts.bins[m])
        open(os.path.join(out_dir, f"mssn{m}.dat"), "wb").write(ts.dat)
    return plans, ts.problems, {"missions": missions, "new_tags": ts.new_ids,
                                "reference_to_set": {str(k): v for k, v in ts.idmap.items()},
                                "renumber": {str(k): v for k, v in renumber.items()}}
