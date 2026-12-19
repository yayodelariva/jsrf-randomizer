"""Build time: the marks tools' rooms (Terror Drone, traces, fire; test only)."""
import struct

from build_options import OPTIONS
from rando.settings import LOAD_DIR
from rando.missions import LOAD_ROOM, mission_ids

DRONES = 8        # (rando.c rd_drones: preview drones a mission)
RD_DRONES = 1000  # (rando.c rd_drones: one row a mission)
DRONE_FILES = (12, 18)   # (fights.KIND_FILES[12]: the Terror Drone's enemy files; Hayashi 1 and Barricad 17 never fetched, KIND_FILES audit)
RD_MARKS = 128     # (rando.c RD_MARKS: a trace's Noise Tanks a mission at most)
TRACE_BASE = 2000  # (rando.c TRACE_BASE: the trace tanks' save bits, past the field's 1024)
FIRE_NODES = 16    # (rando.c FIRE_NODES: a Fire route's nodes)
FIRE_FILES = (10, 18)   # (fights.KIND_FILES[10])


def marks_tool():
    """A mark tool build: one of the specs "drone_marks", "trace_marks", "fire_marks"."""
    return any(OPTIONS.on(k) for k in ("drone_marks", "trace_marks", "fire_marks"))


def drone_prep(t, read):
    """Drone marks (Debugging Settings, spec "drone_marks", user: the Terror Drone's footprint, its legs included, seen in
    game): every mission gets 8 kind-12 entries (mode 5, 4 waypoints each, zero), a group of them with count 0 that a
    node spawns at load (fights.spawn_node), and a spare load list (the list + LOAD_ROOM + 4 slots). rando.c
    mission_drones (at load, after rando_apply) makes the mission's drone marks into drones (Back + A starts one, Back + X
    adds its next waypoint, up to 4; one point: it stands there), sets the group's count and moves the load list there
    with the drone's files.
    Trace marks (spec "trace_marks", user: Noise Tanks along a grind or a jump): + a Noise Tank entry (kind 15, mode 5,
    count 0, RD_MARKS 28-byte records, the first's flags TRACE_BASE * 10: save bits from 1024 up, never saved) in a group
    of its own (count 0, spawned at load); mission_drones writes the mission's trace marks there and loads Noise (15).
    Fire marks (spec "fire_marks", user: the Fire boss's spawn and route): + a Fire entry (kind 10, mode 0, 0872's area
    block, count 0, 2 * FIRE_NODES - 2 24-byte records) in its own group (count 0, spawned at load) and room for 4
    points a node; mission_drones writes the route (the nodes there and back) and loads Fire's files (10, 17, 18)."""
    t["drones"] = []
    if not marks_tool():
        return
    import fights as F
    src = read("0872")
    fire_area = next(bytes(src[e["area"]:e["area"] + F.AREA]) for e in F.entries(src) if e["kind"] == 10)
    from events import append, grow_block
    from fights import spawn_node
    for mi in mission_ids():
        m = f"{mi:04d}"
        d = bytearray(t["rooms"].get(m) or read(m))
        es = [struct.pack("<5I", 12, 5, 0, 4, append(d, bytes(48))) for _ in range(DRONES)]
        first = grow_block(d, 76, 20, es)
        g = grow_block(d, 92, 8, [struct.pack("<2I", append(d, struct.pack(f"<{DRONES}I", *range(first, first + DRONES))), 0)])
        spawn_node(d, g)
        recs = bytearray(28 * RD_MARKS)
        struct.pack_into("<I", recs, 24, TRACE_BASE * 10)
        te = grow_block(d, 76, 20, [struct.pack("<5I", 15, 5, 0, 0, append(d, bytes(recs)))])
        tg = grow_block(d, 92, 8, [struct.pack("<2I", append(d, struct.pack("<I", te)), 0)])
        spawn_node(d, tg)
        fe = grow_block(d, 76, 20, [struct.pack("<5I", 10, 0, append(d, fire_area), 0, append(d, bytes(24 * (2 * FIRE_NODES - 2))))])
        fg = grow_block(d, 92, 8, [struct.pack("<2I", append(d, struct.pack("<I", fe)), 0)])
        spawn_node(d, fg)
        fp = append(d, bytes(48 * FIRE_NODES))
        cnt = struct.unpack_from("<I", d, LOAD_DIR + 4)[0]
        n = cnt + LOAD_ROOM + len(DRONE_FILES) + 1 + len(FIRE_FILES)
        t["drones"].append((mi, g, first, append(d, bytes(32 * n)), n, tg, te, fg, fe, fp))
        t["rooms"][m] = bytes(d)
    assert len(t["drones"]) <= RD_DRONES
