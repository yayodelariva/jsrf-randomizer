"""layout.py's zones, platform / zone challenges and spray cans: the specs (see layout.py) written into a mission's .bin."""
import math
import struct

from events import ON, append, challenge_slots, enable_new_zones, free_signals, grow_block, nodes, platform_nodes, write_list
from items import CAN_LIFT, add_cans
from mission_extras import ZONE_DIR, ZONE_SIZE, set_challenges, set_zone, zones
from tagmove import cross, dot, face_up, floor_below, orient, sub

ZONE_HEIGHT = 2.0    # Shibuya Terminal platform zones: 2 above the floor the player stands on


# ---------- route challenge (platform style) ----------

PLATFORM_MARGIN = 10.0   # "size": "auto": zone reaches this far past the platform edges
PLATFORM_LIFT = 2.0      # "size": "auto": zone this far above the platform top (vanilla 2; TC8: 20 never registers)
GATE_HEIGHT, GATE_BELOW = 80.0, 20.0  # gate zones: from 20 below to 80 above the floor (DG5: 5/40 was too tight, the user had to jump)
FENCE_BELOW, FENCE_ABOVE = 5.0, 12.0  # "catch": "fence" walls around the platform surface


def platform_top(col, x, y, z):
    """(min x, max x, min z, max z, top y) of the platform the player stands on at (x, y, z).

    Flood-fills the walkable collision triangles (flat or ramps, within 40 of the
    player's height) that share vertices with the one under the player's feet.
    """
    floors = []  # walkable surfaces (flat or ramps) within 40 of the player's height
    for _, _, tris in col.models:
        for v0, v1, v2, _ in tris:
            if all(abs(p[1] - y) < 40 for p in (v0, v1, v2)):
                c = cross(sub(v1, v0), sub(v2, v0))
                length = math.sqrt(dot(c, c))
                if length > 1e-6 and c[1] / length > 0.7:
                    floors.append((v0, v1, v2))

    def inside(t):
        (x1, _, z1), (x2, _, z2), (x3, _, z3) = t
        d1 = (x - x2) * (z1 - z2) - (x1 - x2) * (z - z2)
        d2 = (x - x3) * (z2 - z3) - (x2 - x3) * (z - z3)
        d3 = (x - x1) * (z3 - z1) - (x3 - x1) * (z - z1)
        return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))

    def height_at(t):
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = t
        det = (z2 - z3) * (x1 - x3) + (x3 - x2) * (z1 - z3)
        if abs(det) < 1e-9:
            return y1
        a = ((z2 - z3) * (x - x3) + (x3 - x2) * (z - z3)) / det
        b = ((z3 - z1) * (x - x3) + (x1 - x3) * (z - z3)) / det
        return a * y1 + b * y2 + (1 - a - b) * y3

    start = next((t for t in floors if inside(t) and abs(height_at(t) - y) < 3), None)
    if start is None:
        return None
    key = lambda p: (round(p[0], 1), round(p[1], 1), round(p[2], 1))  # shared vertex in 3D
    region, verts, grew = {start}, {key(p) for p in start}, True
    while grew:
        grew = False
        for t in floors:
            if t not in region and any(key(p) in verts for p in t):
                region.add(t)
                verts |= {key(p) for p in t}
                grew = True
    pts = [p for t in region for p in t]
    platform_top.region = region  # the platform's own surface triangles (for corner heights)
    return (min(p[0] for p in pts), max(p[0] for p in pts), min(p[2] for p in pts), max(p[2] for p in pts),
            max(p[1] for p in pts))


def region_height(region, x, z):
    """Height of a platform surface (its triangles) at (x, z): the triangle containing the
    point, else the nearest triangle's plane."""
    def bary(t):
        (x1, _, z1), (x2, _, z2), (x3, _, z3) = t
        det = (z2 - z3) * (x1 - x3) + (x3 - x2) * (z1 - z3)
        if abs(det) < 1e-9:
            return None
        a = ((z2 - z3) * (x - x3) + (x3 - x2) * (z - z3)) / det
        b = ((z3 - z1) * (x - x3) + (x1 - x3) * (z - z3)) / det
        return a, b, 1 - a - b
    best = None
    for t in region:
        w = bary(t)
        if w is None:
            continue
        outside = -min(w)
        if best is None or outside < best[0]:
            best = (outside, t, w)
    _, t, w = best
    return sum(w[k] * t[k][1] for k in range(3))


def zone_corners(spec, quads, col=None):
    """Quad for a zone spec: {"player": [...], "size": 50 | "auto"} | {"corners": [...]} | {"zone": k}.

    "size": "auto" fits the zone to the real platform top under the player (collision),
    "margin" past its edges and "lift" above it (defaults 10 / 2); each corner follows the
    real surface under it, so ramps work. The game counts the player when the quad's
    surface directly above them is 0 to <10 above their feet (TH1: +0/+2/+5 count,
    +10 / -5 don't; TC7: a ramp's quad follows the ramp; TH2: a tilted quad over a flat
    platform only counts near its low edge, mid-air doesn't count). "tall" (raise one
    side) is therefore only for odd cases.
    """
    if "player" in spec and spec.get("size") == "auto":
        x, y, z = spec["player"][:3]
        top = platform_top(col, x, y, z)
        if top is None:
            raise ValueError(f"no flat platform found under {spec['player'][:3]}")
        x0, x1, z0, z1, ty = top
        m = spec.get("margin", PLATFORM_MARGIN)
        lift = spec.get("lift", PLATFORM_LIFT)
        corners = []
        for cx, cz in ((x0 - m, z1 + m), (x0 - m, z0 - m), (x1 + m, z0 - m), (x1 + m, z1 + m)):
            # follow the real surface from where the player stands to just inside each corner:
            # ramps are traced, overhangs above and surfaces far below are ignored
            px, pz = min(max(cx, x0 + 2), x1 - 2), min(max(cz, z0 + 2), z1 - 2)
            cy = region_height(platform_top.region, px, pz)  # the platform's own surface (ramps)
            corners.append((cx, cy + lift, cz))
        if spec.get("tall"):  # raise the first two corners (see docstring: not useful on flat platforms)
            corners[:2] = [(c[0], c[1] + spec["tall"], c[2]) for c in corners[:2]]
        return corners
    if "zone" in spec and spec.get("size") == "auto":
        c = quads[spec["zone"]][1]
        cx, cz = sum(p[0] for p in c) / 4, sum(p[2] for p in c) / 4
        cy = sum(p[1] for p in c) / 4 - ZONE_HEIGHT  # surface height at the quad's centre
        return zone_corners(dict(spec, player=[cx, cy, cz]), quads, col)
    if "player" in spec:
        x, y, z = spec["player"][:3]
        h = spec.get("size", 50) / 2
        y += spec.get("height", ZONE_HEIGHT)
        hi = y + spec.get("tall", 0)
        return [(x - h, hi, z + h), (x - h, hi, z - h), (x + h, y, z - h), (x + h, y, z + h)]
    if "gate" in spec:
        return gate_quad(spec, col)
    if "corners" in spec:
        return face_up([tuple(p) for p in spec["corners"]])
    return quads[spec["zone"]][1]


def gate_far_floor(col, p1, p2):
    """Height for a gate's/can line's far end: the first point is where the player stood
    (QS reading, trusted); the far end follows the floor (slopes) when there is one
    within 150 of the first point's height, else keeps its own height."""
    f = floor_below(col, (p2[0], max(p1[1], p2[1]) + 20, p2[2]))
    return f[1] if f and abs(f[1] - p1[1]) < 150 else p2[1]


def gate_quad(spec, col=None):
    """A vertical zone ("gate") between two floor points: {"gate": [[x, y, z], [x, y, z]],
    "facing": QS angle of the direction you pass it, "height": 40, "below": 5}. Counts
    when passed in that direction (see "both")."""
    (x1, y1, z1), (x2, y2, z2) = [p[:3] for p in spec["gate"]]
    if col is not None and spec.get("follow_floor", True):
        y2 = gate_far_floor(col, (x1, y1, z1), (x2, y2, z2))
        f1 = floor_below(col, (x1, y1 + 20, z1))  # the street at the wall end can be lower than the reading
        if f1 and abs(f1[1] - y1) < 60:
            y1 = min(y1, f1[1])
    h, b = spec.get("height", GATE_HEIGHT), spec.get("below", GATE_BELOW)
    q = [(x1, y1 - b, z1), (x2, y2 - b, z2), (x2, y2 + h, z2), (x1, y1 + h, z1)]
    if "facing" not in spec:
        raise ValueError("a gate needs \"facing\": the QS angle of the direction you pass it")
    a = math.radians(spec["facing"])
    return orient(q, (-math.sin(a), 0, -math.cos(a)))  # the movement must go against the normal


def sized_gate(p, col=None):
    """A gate spec with "size_cans": [columns, rows] (e.g. [3, 1.5]): the gate becomes
    columns x 20 wide (centred between its two points, along their line) and rows x 20
    tall, and its cans sit at the cell centres (columns cans per row), so the zone
    matches the cans (to-do 6). Its height is the floor under the centre (when one is
    within 60 below): a gate from a wall reading (a tag) floated above the street and
    never counted (GS1: zone bottom 2 above the floor)."""
    nw, nh = p["size_cans"]
    (x1, y1, z1), (x2, y2, z2) = [q[:3] for q in p["gate"]]
    cx, cy, cz = (x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2
    if col is not None:
        f = floor_below(col, (cx, cy + 20, cz))
        if f and -60 < f[1] - cy < 20:
            cy = f[1]
    L = math.dist((x1, z1), (x2, z2)) or 1.0
    ux, uz = (x2 - x1) / L, (z2 - z1) / L
    w = nw * CAN_SPACING
    gate = [[cx - ux * w / 2, cy, cz - uz * w / 2], [cx + ux * w / 2, cy, cz + uz * w / 2]]
    inset = CAN_SPACING / 2
    cans_line = [[gate[0][0] + ux * inset, cy, gate[0][2] + uz * inset],
                 [gate[1][0] - ux * inset, cy, gate[1][2] - uz * inset]]
    out = dict(p, gate=gate, height=nh * CAN_SPACING, follow_floor=False)
    out.pop("size_cans")
    out["_cans_line"] = cans_line
    return out


def zone_group(spec, quads, col=None):
    """All quads that count as one platform/checkpoint: the zone itself, plus
    "catch": "fence" (4 inward walls along its edges, so walking/grinding/riding onto
    the platform also counts; "fence_below" / "fence_above", default 5 / 12 around the
    platform surface) and, for a gate, "both": true (the reverse direction too)."""
    q = zone_corners(spec, quads, col)
    out = [q]
    if spec.get("both"):
        out.append([q[0], q[3], q[2], q[1]])
    if spec.get("catch") == "fence":
        lift = spec.get("lift", PLATFORM_LIFT if spec.get("size") == "auto" else spec.get("height", ZONE_HEIGHT))
        below, above = spec.get("fence_below", FENCE_BELOW), spec.get("fence_above", FENCE_ABOVE)
        cx, cz = sum(p[0] for p in q) / 4, sum(p[2] for p in q) / 4
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]
            if math.dist((a[0], a[2]), (b[0], b[2])) < 1:
                continue
            wall = [(a[0], a[1] - lift - below, a[2]), (b[0], b[1] - lift - below, b[2]),
                    (b[0], b[1] - lift + above, b[2]), (a[0], a[1] - lift + above, a[2])]
            out.append(orient(wall, ((a[0] + b[0]) / 2 - cx, 0, (a[2] + b[2]) / 2 - cz)))
    return out


def set_platform_challenge(data, spec, col=None):
    """Rewire a level's platform-style route challenge to the given platforms.

    spec: {"platforms": [zone spec, ...], "ground": zone spec (optional)}. Uses the
    level's existing platform nodes (Shibuya Terminal: 13); their zones get the new
    quads, the completion node requires exactly these platforms and touching the
    ground zone resets exactly them.
    """
    pc = platform_nodes(data)
    if pc is None:
        raise ValueError("this level's route challenge is not platform style")
    plats = spec["platforms"]
    if not plats:
        raise ValueError("a platform challenge needs at least one platform")
    if any(p.get("catch") or p.get("both") for p in plats) or spec.get("catch") or spec.get("ordered"):
        raise ValueError("\"catch\", \"both\" and \"ordered\" need slot_platform_challenges")
    quads = zones(data)
    new = [zone_corners(p, quads, col) for p in plats]
    have = pc["zone_nodes"]
    extra = len(plats) - len(have)
    if extra > 0:
        # more platforms than the level has nodes: new zones + new "player in zone" nodes
        # (copies of the first platform node with their own zone and a fresh flag)
        first_zone = grow_block(data, ZONE_DIR, ZONE_SIZE, [b"\0" * ZONE_SIZE] * extra)
        new_flags = free_signals(data, extra, start=max(pc["flags"]) + 8)  # next to the vanilla flags
        tmpl = bytes(data[have[0]["offset"]:have[0]["offset"] + 84])
        recs = []
        for k in range(extra):
            rec = bytearray(tmpl)
            b_list = append(data, struct.pack("<I", new_flags[k] | ON))
            struct.pack_into("<2I", rec, 8, b_list, 1)
            struct.pack_into("<i", rec, 28, first_zone + k)
            recs.append(bytes(rec))
        # insert right after the last platform node, inside the challenge's node group
        # (before the AND node); appending at the end of the block put them in another
        # group that never runs (TC9)
        blk_off = struct.unpack_from("<I", data, 380)[0]
        last = max(n["index"] for n in pc["zone_nodes"])
        grow_block(data, 380, 84, recs, at=last + 1)
        pc = platform_nodes(data)  # node offsets changed
        have = pc["zone_nodes"] + [n for n in nodes(data) if n["block"] == 380 and n["type"] == 1
                                   and len(n["B"]) == 1 and (n["B"][0] & 0x7FFFF) in new_flags]
    used = have[:len(plats)]
    for node, corners in zip(used, new):
        set_zone(data, node["args"][2], corners)
    flags = [next(v & 0x7FFFF for v in n["B"] if v & ON) for n in used]
    head = [v for v in pc["and_node"]["A"] if (v & 0x7FFFF) not in pc["flags"]]
    write_list(data, pc["and_node"], "A", head + [f | ON for f in flags])
    if pc["reset_node"]:
        ground = spec.get("ground")
        if ground == "off":  # no fall reset: the ground node switches nothing
            write_list(data, pc["reset_node"], "B", [])
        else:
            write_list(data, pc["reset_node"], "B", flags)
            if ground:
                set_zone(data, pc["reset_node"]["args"][2], zone_corners(ground, quads, col))


def set_zone_challenge(data, spec, col=None, slots=None):
    """Turn street challenge `slot` (1-4) into "stand in this zone" (event node type 1).

    spec: {"slot": 1-4, "zone_index": k, "zone": zone spec}. The challenge node keeps its
    active/done/reward wiring; its type becomes 1 (player in zone k) and zone k gets the
    given quad. (Pick a zone index no other node uses, e.g. a platform zone the route
    challenge doesn't need.)
    Test options: "new_zone": true appends a new zone instead of zone_index;
    "new_node": true inserts a new type-1 node with the slot's wiring right after the
    slot's own node (which is left as it is) instead of converting it.
    """
    active, _ = slots or challenge_slots(data)
    want = active[spec["slot"] - 1] | ON
    node = next((n for n in nodes(data) if n["block"] == 380 and want in n["A"]
                 and n["type"] in (34, 6, 3, 1) and n["args"][0] == 0), None)
    if node is None:
        raise ValueError(f"no challenge node for slot {spec['slot']}")
    zone_index = spec.get("zone_index")
    if spec.get("new_zone"):
        zone_index = grow_block(data, ZONE_DIR, ZONE_SIZE, [b"\0" * ZONE_SIZE])
    count = struct.unpack_from("<I", data, ZONE_DIR + 4)[0]
    if zone_index >= count:  # pad the zone table with empty zones up to this index
        grow_block(data, ZONE_DIR, ZONE_SIZE, [b"\0" * ZONE_SIZE] * (zone_index + 1 - count))
    corners = zone_corners(spec["zone"], zones(data), col)
    set_zone(data, zone_index, corners)
    args = struct.pack("<16i", 0, 1, zone_index, *([0] * 13))
    if spec.get("new_node"):
        rec = bytearray(data[node["offset"]:node["offset"] + 84])  # same input/output lists
        struct.pack_into("<i", rec, 16, 1)
        rec[20:84] = args
        grow_block(data, 380, 84, [bytes(rec)], at=node["index"] + 1)
    else:
        struct.pack_into("<i", data, node["offset"] + 16, 1)
        data[node["offset"] + 20:node["offset"] + 84] = args


def build_platform_challenge(data, spec, slots=None, col=None):
    """Make street challenge `slot` (1-5) a platform challenge on existing zones.

    spec: {"slot": 4, "zones": [6, 7, ...] (existing zone indices) and/or "platforms":
    [zone specs, e.g. {"player": [...], "size": "auto"} or gates] (new zones), "ground":
    zone index or zone spec (optional; touching it resets the platforms), "catch":
    "fence" (every platform also counts when entered sideways, see zone_group),
    "ordered": true (platforms/gates must be reached in the listed order: a race)}.
    Builds, inside the challenge node group: one type-1 node per platform zone (inputs
    "-0xa2, +active, -done", output: its own new flag), a ground node (switches all the
    flags off) and turns the slot's own challenge node into the AND node (type 32:
    inputs + all flags, outputs: the slot's done + reward, as before). Used for extra
    platform challenges and for moving the platform logic to another level.
    """
    active, done = slots or challenge_slots(data)
    s = spec["slot"] - 1
    act, dn = active[s] | ON, done[s]
    node = next((n for n in nodes(data) if n["block"] == 380 and act in n["A"]
                 and n["type"] not in (-1,) and n["args"][0] == 0), None)
    if node is None:
        raise ValueError(f"no challenge node for slot {spec['slot']}")
    head = [0xA2, act, dn]  # -0xa2, +active, -done (as every challenge node)
    groups = [[z] for z in spec.get("zones", [])]  # zones per platform (all set its flag)
    quads, pending = zones(data), []  # pending: (group, quads to add as new zones)
    if spec.get("catch"):  # fences around existing zones too
        for g in groups:
            pending.append((g, zone_group({"zone": g[0], "catch": spec["catch"]}, quads, col)[1:]))
    can_specs = []
    for p in spec.get("platforms", []):  # platforms as spots: each gets new zones (enabled later)
        if "size_cans" in p and "gate" in p:
            p = sized_gate(p, col)
        if spec.get("catch") and "catch" not in p:
            p = dict(p, catch=spec["catch"])
        groups.append([])
        qs = zone_group(p, quads, col)
        pending.append((groups[-1], qs))
        if p.get("cans"):  # visible markers: a row along a gate, an outline around a platform
            c = p["cans"] if isinstance(p["cans"], dict) else {}
            if "gate" in p:  # the whole gate face by default ("fill": false = only the bottom row)
                fill = c.get("fill", True) and p.get("height", GATE_HEIGHT) - CAN_TOP_GAP
                line = p.get("_cans_line") or [q[:3] for q in p["gate"]]
                can_specs.append(dict(c, line=line, fill=fill or 0))
            else:
                lift = p.get("lift", PLATFORM_LIFT if p.get("size") == "auto" else p.get("height", ZONE_HEIGHT))
                # inside the platform: past the zone's margin, 5 in from the real edge
                inset = (p.get("margin", PLATFORM_MARGIN) if p.get("size") == "auto" else 0) + 5
                can_specs.append(dict(c, outline=inset_quad([(q[0], q[1] - lift, q[2]) for q in qs[0]], inset)))
    total = sum(len(qs) for _, qs in pending)
    if total:
        first = grow_block(data, ZONE_DIR, ZONE_SIZE, [b"\0" * ZONE_SIZE] * total)
        for g, qs in pending:
            for q in qs:
                set_zone(data, first, q)
                g.append(first)
                first += 1
    if isinstance(spec.get("ground"), dict):  # a ground area as a spot -> new zone
        g = grow_block(data, ZONE_DIR, ZONE_SIZE, [b"\0" * ZONE_SIZE])
        set_zone(data, g, zone_corners(spec["ground"], zones(data), col))
        spec = dict(spec, ground=g)
    flags = free_signals(data, len(groups), start=0x250)
    a_list = append(data, struct.pack(f"<{len(head)}I", *head))
    recs = []
    for k, (g, f) in enumerate(zip(groups, flags)):
        inputs = a_list, len(head)
        if spec.get("ordered") and k:  # checkpoint route: needs the previous one first
            inputs = append(data, struct.pack(f"<{len(head) + 1}I", *head, flags[k - 1] | ON)), len(head) + 1
        out = append(data, struct.pack("<I", f | ON))
        for z in g:
            rec = bytearray(84)
            struct.pack_into("<4i", rec, 0, *inputs, out, 1)
            struct.pack_into("<4i", rec, 16, 1, 0, 1, z)
            recs.append(bytes(rec))
    if spec.get("ground") is not None:
        rec = bytearray(84)
        struct.pack_into("<4i", rec, 0, a_list, len(head),
                         append(data, struct.pack(f"<{len(flags)}I", *flags)), len(flags))
        struct.pack_into("<4i", rec, 16, 1, 0, 1, spec["ground"])
        recs.append(bytes(rec))
    # the slot's node becomes the AND node (its output list = done + reward is kept)
    struct.pack_into("<i", data, node["offset"] + 16, 32)
    data[node["offset"] + 20:node["offset"] + 84] = b"\0" * 64
    write_list(data, node, "A", head + [f | ON for f in flags])
    grow_block(data, 380, 84, recs, at=node["index"])  # platform nodes go before the AND
    return can_specs
# ---------- spray cans ----------

CAN_SPACING = 20.0
CAN_TOP_GAP = 10.0  # a filled gate's top can row stays this far under the gate's top


def can_spots(spec, col):
    """Floor points for a can spec: {"pos"/"player": [x, y, z]} (one can),
    {"line": [[x,y,z], [x,y,z]], "spacing": 20} (a row; the far end follows the floor)
    or {"outline": [[x,y,z] x 3-4]} (around a quad's edges, e.g. a platform or a
    trigger area; points at floor height)."""
    step = spec.get("spacing", CAN_SPACING)

    def row(a, b, last=True):
        n = max(1, round(math.dist((a[0], a[2]), (b[0], b[2])) / step))
        return [tuple(a[k] + (b[k] - a[k]) * i / n for k in range(3)) for i in range(n + (1 if last else 0))]

    if "line" in spec:
        (x1, y1, z1), (x2, y2, z2) = [p[:3] for p in spec["line"]]
        return row((x1, y1, z1), (x2, gate_far_floor(col, (x1, y1, z1), (x2, y2, z2)), z2))
    if "outline" in spec:
        q = [tuple(p[:3]) for p in spec["outline"]]
        q = [p for i, p in enumerate(q) if math.dist(p, q[i - 1]) > 1]  # drop a triangle's mid-edge corner duplicate
        return [p for i in range(len(q)) for p in row(q[i], q[(i + 1) % len(q)], last=False)]
    p = spec.get("player") or spec["pos"]
    return [tuple(p[:3])]


def inset_quad(q, d):
    """Quad corners moved d toward the quad's centre (along each corner's diagonal, scaled
    so straight edges move about d)."""
    cx, cz = sum(p[0] for p in q) / len(q), sum(p[2] for p in q) / len(q)
    out = []
    for x, y, z in q:
        r = math.hypot(x - cx, z - cz)
        k = max(0.0, (r - d * math.sqrt(2)) / r) if r else 0.0
        out.append((cx + (x - cx) * k, y, cz + (z - cz) * k))
    return out


def place_cans(data, specs, col):
    """Add spray cans (UNTESTED in-game; format in tools/items.py). Each spec: a can_spots
    shape plus "kind" ("yellow" default, "blue", "health", "health2" or 0-3) and "height"
    (above the floor, default 7 like vanilla cans). A "line" with "fill": h gets rows of
    cans every "row_spacing" (default 20) up to h above the floor (a gate's whole face)."""
    for spec in specs:
        lift = spec.get("height", CAN_LIFT)
        points = []
        for x, y, z in can_spots(spec, col):  # floor heights; snap to a floor just below if close
            fl = floor_below(col, (x, y + 10, z))
            fy = fl[1] if fl and y - 25 < fl[1] <= y + 10 else y
            points.append((x, fy + lift, z))
        if spec.get("fill"):  # stack rows up to "fill" above the floor ("row_spacing", default 20)
            step = spec.get("row_spacing", CAN_SPACING)
            rows = int((spec["fill"] - lift) // step) + 1
            points = [(x, y + k * step, z) for k in range(rows) for x, y, z in points]
        add_cans(data, points, spec.get("kind", "yellow"))


# ---------- a layout's edits in one mission ----------

def event_zone_corners(data, z):
    """Event zone edit z's 4 corners."""
    quads = zones(data)
    if "player" in z:  # square zone of "size" centred on a QS reading, 2 above the feet
        x, y, zz = z["player"][:3]
        h = z.get("size", 50) / 2
        y += z.get("height", ZONE_HEIGHT)
        corners = [(x - h, y, zz + h), (x - h, y, zz - h), (x + h, y, zz - h), (x + h, y, zz + h)]
    elif "corners" in z:
        corners = face_up([tuple(p) for p in z["corners"]])
    else:
        corners = quads[z["copy"] if "copy" in z else z["index"]][1]
    if "move" in z:
        corners = [tuple(p[k] + z["move"][k] for k in range(3)) for p in corners]
    return corners


def edit_challenges(data, layout, col):
    """The zones, street / platform / zone challenges; returns the can specs of platforms and gates with "cans"."""
    if "challenges" in layout:
        set_challenges(data, layout["challenges"])
    for z in layout.get("zones", []):
        set_zone(data, z["index"], event_zone_corners(data, z))
    if "platform_challenge" in layout:
        set_platform_challenge(data, layout["platform_challenge"], col)
    platform_cans = []
    if layout.get("zone_challenges") or layout.get("slot_platform_challenges"):
        slots = challenge_slots(data)  # before any challenge node changes type
        for zc in layout.get("zone_challenges", []):
            set_zone_challenge(data, zc, col, slots)
        for spc in layout.get("slot_platform_challenges", []):
            platform_cans += build_platform_challenge(data, spc, slots, col)
    if any(k in layout for k in ("zones", "platform_challenge", "zone_challenges", "slot_platform_challenges")):
        enable_new_zones(data)  # new zones need a type-92 "enable zone" node
    return platform_cans


def edit_cans(data, layout, platform_cans, col):
    """The layout's cans, the platforms', the zones' outlines; returns the specs placed."""
    specs = list(layout.get("cans", [])) + platform_cans
    for z in layout.get("zones", []):  # trigger areas outlined with cans
        if z.get("cans"):
            c = z["cans"] if isinstance(z["cans"], dict) else {}
            q = zones(data)[z["index"]][1]
            specs.append(dict(c, outline=[(p[0], p[1] - ZONE_HEIGHT, p[2]) for p in q]))
    if specs:
        place_cans(data, specs, col)
    return specs
