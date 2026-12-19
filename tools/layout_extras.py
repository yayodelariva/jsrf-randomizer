"""layout.py's extra tapes, graffiti souls, tag groups shown at load and portals, written into a mission's .bin."""
import math
import struct

from events import ON, append, grow_block, nodes
from items import (BALL_LIFT, add_ball, add_ball_debug, add_cans, add_lap_lists, add_objects, add_portals, set_ball_challenge,
                   set_lap_challenge)
from layout_tags import spot_point
from mission_extras import SOUL_DIR, SOUL_SIZE, move_soul, souls
from rails import crossing, rails
from tagmove import floor_below, normalize
from testruns import MIN_CHECKPOINTS, checkpoint_from_spec, gate_frame

SOUL_HEIGHT = 9.0    # Shibuya Terminal soul 7: 9 above the player reading next to it
TAPE_HEIGHT = 10.0   # vanilla Shibuya Terminal tape: 10 above the player reading next to it
TELEPORT_LIFT = 20.0  # TP1 (vector = to - reading) put the player under the floor


def teleport_vector(col, pt, ends, to, lift=TELEPORT_LIFT, samples=9):
    """The portal shift for a gate (pt = its floor point, ends = its two floor ends) to
    `to`. The floor across the gate can be lower than at the reading (TP1: a strip 10
    above the floor beside it), so the shift starts from the lowest gate floor and adds
    `lift`: the player arrives a little above the exit floor and drops onto it. Warns
    where the shifted gate line has no floor (the player would fall through)."""
    floors, holes = [], []
    for i in range(samples):
        s = i / (samples - 1)
        p = tuple(ends[0][k] + (ends[1][k] - ends[0][k]) * s for k in range(3))
        f = floor_below(col, (p[0], pt[1] + 20, p[2]))
        floors.append(f[1] if f else pt[1])
    low = min(floors + [pt[1]])
    f = floor_below(col, (to[0], to[1] + 20, to[2]))
    ty = f[1] if f else to[1]
    vec = (to[0] - pt[0], ty - low + lift, to[2] - pt[2])
    for i in range(samples):
        s = i / (samples - 1)
        p = tuple(ends[0][k] + (ends[1][k] - ends[0][k]) * s for k in range(3))
        q = (p[0] + vec[0], floors[i] + vec[1], p[2] + vec[2])
        f = floor_below(col, (q[0], q[1] + 20, q[2]))
        if f is None or q[1] < f[1] - 1:
            holes.append(round(s * 100))
    print(f"  teleport: shift ({vec[0]:.1f}, {vec[1]:.1f}, {vec[2]:.1f}), gate floor {low:.1f}..{max(floors):.1f}, "
          f"exit floor {ty:.1f}, lift {lift}")
    if holes:
        print(f"  teleport WARNING: no floor at the exit for {len(holes)}/{samples} points across the gate "
              f"(at {holes} % from one end): crossing there drops you through; narrow the gate (\"width\")")
    return vec


def add_tapes(data, recs):
    """Extra mystery tapes (user, 2026-11-21: the prototype's tape spots as real tapes): recs = [[x, y, z, L], ...]
    appended to the tape table (header +268 / +272: the mission sizes its tape-object array [+0x234] from the count)
    and one action node 118 [k] (spawn tape record k) each, right after the mission's own 118. L = the tape's save flag
    (bank 3): the tape shows only while it is off (fn_43710 +0x60), so a fresh L shows it in any save. Missions
    without a tape are left alone. Returns the number added."""
    off, n = struct.unpack_from("<2I", data, 268)
    t = next((nd for nd in nodes(data) if nd["type"] == 118), None)
    if not n or t is None or not recs:
        return 0
    new = append(data, bytes(data[off:off + 16 * n]) + b"".join(struct.pack("<3fI", x, y, z, int(L)) for x, y, z, L in recs))
    struct.pack_into("<2I", data, 268, new, n + len(recs))
    tmpl = bytes(data[t["offset"]:t["offset"] + 84])
    extra = []
    for k in range(n, n + len(recs)):
        r = bytearray(tmpl)
        struct.pack_into("<i", r, 20, k)
        extra.append(bytes(r))
    grow_block(data, t["block"], 84, extra, at=t["index"] + 1)
    return len(recs)


def spawn_tag_group(data, group):
    """Insert an action node 132 [group] (spawn that tag group) as block +372's second node, as the levels have it
    (user, 2026-11-21: the Garage's Chapter 9 file 0900 spawns none)."""
    tmpl = next(n for n in nodes(data) if n["block"] == 372 and n["type"] not in (-1, 72) and not n["A"] and not n["B"])
    rec = bytearray(data[tmpl["offset"]:tmpl["offset"] + 84])
    struct.pack_into("<4i", rec, 0, 0, 0, 0, 0)
    struct.pack_into("<17i", rec, 16, 132, group, *([0] * 15))
    grow_block(data, 372, 84, [bytes(rec)], at=1)
# ---------- extra graffiti souls ----------

# Soul ids no mission file places and the new-game list doesn't give: candidates for
# extra souls (ids are global, 0-255; designs exist for 0-139; some of these may be
# given by other means, e.g. Test Runs, so the design can turn up twice).
# In-game: they are the rival gangs' graffiti (Poison Jam, Immortals, Zero Beat, ...),
# normally unlocked with those characters; a soul gives them early.
SPARE_SOUL_IDS = (13, 19, 24, 32, 47, 52, 65, 74, 77, 88, 89, 90, 117, 119, 124)
# Graffiti picker number (Roboy's menu) = soul id + 1. Sizes: SS 0-27, S 28-55, M 56-83,
# L 84-111, XL 112-139. The 15 spare ids are the rival gangs' designs (user, in-game).
GANG_SOULS = {
    "Immortals":  {"SS": 13, "S": 32, "M": 65, "L": 88, "XL": 117},
    "Zero Beat":  {"SS": 19, "S": 47, "M": 74, "L": 89, "XL": 119},
    "Poison Jam": {"SS": 24, "S": 52, "M": 77, "L": 90, "XL": 124},
}
_BLANK_WARNED = set()  # ids >= 140 already reported


def group_objects(specs):
    """{object group: [object specs]} for the layout's "objects" (default group 0)."""
    out = {}
    for o in specs:
        out.setdefault(o.get("group", 0), []).append(o)
    return out


def soul_id(spec):
    """A soul spec's id: "id" (0-255), "picker" (the graffiti picker number, = id + 1)
    or "gang" + "size" (e.g. "Poison Jam", "XL")."""
    if "picker" in spec:
        return spec["picker"] - 1
    if "gang" in spec:
        gang = next((g for g in GANG_SOULS if g.lower() == spec["gang"].lower()), None)
        if gang is None:
            raise ValueError(f"unknown gang {spec['gang']!r} (known: {', '.join(GANG_SOULS)})")
        return GANG_SOULS[gang][spec["size"].upper()]
    return spec["id"]
SPAWN_SOUL, UNLOCK_SOUL = 110, 140  # action node types: spawn soul record args[0] / unlock it (challenge reward)


def add_soul(data, pos, spec, slots=None):
    """Add a graffiti soul record (UNTESTED in-game; see docs/executable.md "Graffiti souls").

    A soul shows only while its id is "available" and not yet collected (save bitfields).
    Vanilla: free-standing souls are made available at new game (fixed id list in the
    executable); challenge-reward souls by a type-140 node when the challenge is done
    (it unlocks the id and plays the reveal; camera at the record's point C). Every soul
    record also has a type-110 node (spawn at level load). A new soul gets: a record
    (reveal camera "camera": [x, y, z], default 150 behind the reading's facing and 60
    up), a type-110 node and a type-140 node that unlocks it on the first visit ("unlock": "visit", default) or when
    challenge slot k is done ("unlock": {"slot": k}).
    """
    sid = soul_id(spec)
    if not 0 <= sid < 256:  # the save's soul bitfields hold 256 ids (0x39e10/0x39e80 check id < 256)
        raise ValueError(f"soul id {sid}: the game only tracks ids 0-255")
    if sid >= 140 and sid not in _BLANK_WARNED:
        _BLANK_WARNED.add(sid)
        print(f"soul id {sid}: no graffiti design (designs are 0-139); collecting it only "
              "sets its save bits and counts toward the soul total (SS2)")
    have = souls(data)
    if any(s[1] == sid for s in have):
        raise ValueError(f"soul id {sid} is already in this level")
    # record: A (soul) xyz, id, B xyz (A + 13 along the reveal direction), 0, C xyz
    # (reveal camera; vanilla reward souls: ~200 out and 0-200 up), 0
    if "camera" in spec:
        cam = tuple(spec["camera"][:3])
    else:  # behind the player's reading (its facing angle), up 60
        ang = math.radians((spec.get("player") or [0, 0, 0, 0])[3] if len(spec.get("player", [])) > 3 else 0)
        cam = (pos[0] - 150 * math.sin(ang), pos[1] + 60, pos[2] - 150 * math.cos(ang))
    d = normalize((cam[0] - pos[0], 0.0, cam[2] - pos[2]))
    rec = struct.pack("<3fI3fI3fI", *pos, sid, *(pos[k] + 13 * d[k] for k in range(3)), 0, *cam, 0)
    index = grow_block(data, SOUL_DIR, SOUL_SIZE, [bytes(rec)])
    ns = nodes(data)
    spawn = max((n for n in ns if n["block"] == 372 and n["type"] == SPAWN_SOUL), key=lambda n: n["index"])
    node = bytearray(data[spawn["offset"]:spawn["offset"] + 84])
    struct.pack_into("<i", node, 20, index)
    grow_block(data, 372, 84, [bytes(node)], at=spawn["index"] + 1)
    ns = nodes(data)
    unlock = max((n for n in ns if n["type"] == UNLOCK_SOUL), key=lambda n: n["index"])
    node = bytearray(data[unlock["offset"]:unlock["offset"] + 84])
    how = spec.get("unlock", "visit")
    if how == "visit":
        inputs = [0xA2]                          # -0xa2, as the spawn nodes
    else:
        if slots is None:
            raise ValueError("no challenge slots found for \"unlock\": {\"slot\": k}")
        inputs = [slots[1][how["slot"] - 1] | ON]  # that challenge's "done" signal
    struct.pack_into("<4I", node, 0, append(data, struct.pack(f"<{len(inputs)}I", *inputs)), len(inputs), 0, 0)
    struct.pack_into("<i", node, 20, index)
    grow_block(data, unlock["block"], 84, [bytes(node)], at=unlock["index"] + 1)
    return index


def edit_souls(data, layout, slots):
    """The layout's souls: new ones added, the level's own moved."""
    for sl in layout.get("souls", []):
        pos = floating(sl, SOUL_HEIGHT)
        if sl.get("new"):
            add_soul(data, pos, sl, slots)
        else:
            move_soul(data, sl["index"], pos)


def edit_objects(data, layout):
    """The placed objects and the stadium ball (header +276, node type 122)."""
    for grp, objs in group_objects(layout.get("objects", [])).items():
        add_objects(data, objs, grp)
    if "ball" in layout or "ball_challenge" in layout:
        b = layout.get("ball") or layout["ball_challenge"]["ball"]
        bx, by, bz = b["player"][:3] if "player" in b else b["pos"][:3]
        add_ball(data, (bx, by + (BALL_LIFT if "player" in b else 0), bz))


def floating(spec, height):
    """A tape / soul's point: "player" (a QS reading) + its height over the player, else its own point."""
    if "player" in spec:
        x, y, z = spec["player"][:3]
        return (x, y + spec.get("height", height), z)
    return tuple(spot_point(spec, "pos"))


# ---------- portals and laps ----------

def plan_portals(layout, stage, col):
    """The portals (header +108), the same for every mission: ([(gate, vector)], the cans round their gates)."""
    portals, frame = [], []
    for tp in layout.get("teleports", []):
        q, pt, ends = checkpoint_from_spec(tp["from"], col)
        vec = teleport_vector(col, pt, ends, tuple(tp["to"][:3]), tp.get("lift", TELEPORT_LIFT))
        portals.append((q, vec))
        hits = crossing(rails(stage), q)
        if hits:  # TP2: grinding through a portal snaps you back onto the rail
            print(f"  teleport WARNING: rail(s) {sorted({h[0] for h in hits})} run through the gate; "
                  "grinding through it won't teleport (tools/rails.py)")
        if tp.get("cans", True):
            frame += gate_frame(ends, col)
    return portals, frame


def plan_lap(layout, col):
    """The ball / lap challenge's gates, the same for every mission: ([(gate, point)] or None, the cans round them)."""
    bc = layout.get("ball_challenge") or layout.get("lap_challenge")
    if bc is None:
        return None, []
    if "ball_challenge" in layout and "ball" not in layout and "ball" not in bc:
        raise ValueError("\"ball_challenge\" needs a ball: \"ball\": {\"player\": [...]} (top level or inside)")
    if len(bc["checkpoints"]) < MIN_CHECKPOINTS:
        raise ValueError(f"a ball lap needs at least {MIN_CHECKPOINTS} checkpoints (2 froze the game in TR1)")
    lap, frame = [], []
    for c in bc["checkpoints"]:
        q, pt, ends = checkpoint_from_spec(c, col)
        lap.append((q, pt))
        if bc.get("cans", True):
            frame += gate_frame(ends, col)
    return lap, frame


def edit_lap(data, layout, lap, lap_cans, slots, name):
    """The ball / lap challenge: lap lists (header +204) + the slot's node -> condition 41."""
    if struct.unpack_from("<2I", data, 204)[1]:  # its own race laps (0112, 0721, 0921)
        print(f"  {name}: has vanilla race lap lists (header +204), ball lap not added")
        return
    add_lap_lists(data, lap)
    lc = layout.get("ball_challenge") or layout["lap_challenge"]
    if lap_cans:
        add_cans(data, lap_cans, lc.get("can_kind", "yellow"))
    if "ball_challenge" in layout:
        node = set_ball_challenge(data, lc["slot"], slots)
    else:
        node = set_lap_challenge(data, lc["slot"], slots, lc.get("laps", 1))
    if lc.get("debug"):
        add_ball_debug(data, node["index"])


class Courses:
    """The layout's portals and lap gates: worked out once, written into every mission."""

    def __init__(self, layout, stage, col):
        self.layout = layout
        self.portals, self.portal_cans = plan_portals(layout, stage, col)
        self.lap, self.lap_cans = plan_lap(layout, col)

    def edit(self, data, slots, name):
        if self.portals:
            add_portals(data, self.portals)
            if self.portal_cans:
                add_cans(data, self.portal_cans, self.layout.get("teleport_can_kind", "blue"))
        if self.lap:
            edit_lap(data, self.layout, self.lap, self.lap_cans, slots, name)
