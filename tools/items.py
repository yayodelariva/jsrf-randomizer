#!/usr/bin/env python3
"""Spray cans and placed objects of a JSRF mission .bin.

**Spray cans** (found from the user's QS readings at a yellow and a health can in
Dogenzaka Hill, DG3 session): header +132 / +136 = offset / count of a table of
8-byte (list offset, count) can groups (every level has 1 group, stage 32 has 2;
62-620 cans per level). Can (16 bytes): x, y, z (floats; the can floats about 6-8
above the player's feet), u32 kind:
  0 = yellow (1 can; confirmed at Dogenzaka (967.9, 17.9, 901.2)),
  1 = blue (5 cans; confirmed: the row of 6 at (2609.8, -988.1, -711.7)),
  2 = health (confirmed at (769.6, -98.8, -71.8)),
  3 = health as well (confirmed, DG4: looks the same as kind 2 side by side; what
      differs is unknown). The "unused green" can is not in any level's list.
Only the header points at the table, so a group's list can be copied to the end of
the file with extra cans (UNTESTED in-game).

Placed objects (props, NPCs, ...): header +140 / +144 = offset / count of 8-byte
(list offset, count) object groups; an action node of type 98 spawns group args[0].
Object (48 bytes): position xyz, rotation 3 x i32 (16-bit angle units), scale xyz,
u32 subtype, u32 class, u32 0. Class 7 = generic props (model bank = subtype // 1024);
Dogenzaka class 7 kind 16 = pushable fence (seen in-game, DG3).

Usage:
  items.py <mssnNNNN.bin>        list the cans (and object groups)
  items.py map                   write docs/levels/cans.md + out/levels/cans.json (every level)
  (library) cans(data), add_cans(data, points, kind)
  (library) can_list(data), add_cans(data, points, kind)
"""
import struct
import sys

from events import ON, append, free_signals, grow_block, node, nodes, radio_node, radio_text, rewards_at  # noqa: E402

CAN_DIR = 132
CAN_SIZE = 16
CAN_KINDS = {"yellow": 0, "blue": 1, "health": 2, "health2": 3}  # kind 3 = health too (DG4)
CAN_LIFT = 7.0     # cans float about this far above the floor (user readings: +6.2, +8.3)
OBJ_DIR = 140
OBJ_SIZE = 48
SPAWN_GROUP = 98   # action node: spawn object group args[0] (code 0x59c11)


def can_groups(data):
    """[(pointer field offset, list offset, count)] of the can groups."""
    off, cnt = struct.unpack_from("<2I", data, CAN_DIR)
    return [(off + 8 * k,) + struct.unpack_from("<2I", data, off + 8 * k) for k in range(cnt)]


def cans(data):
    """[(group, index, x, y, z, kind)] of every can."""
    out = []
    for g, (_, lo, lc) in enumerate(can_groups(data)):
        for i in range(lc):
            x, y, z, k = struct.unpack_from("<3fI", data, lo + CAN_SIZE * i)
            out.append((g, i, x, y, z, k))
    return out


def kind_of(kind):
    return CAN_KINDS[kind] if isinstance(kind, str) else int(kind)


def add_cans(data, points, kind=0, group=0):
    """Append cans of `kind` (0-3 or "yellow"/"blue"/"health"/"green") at the given
    points (can positions). The group's list is copied to the end of the file with
    the new cans after it and its pointer updated. Returns the first new index."""
    f, lo, lc = can_groups(data)[group]
    old = bytes(data[lo:lo + CAN_SIZE * lc])
    recs = b"".join(struct.pack("<3fI", *p, kind_of(kind)) for p in points)
    while len(data) % 4:
        data.append(0)
    new = len(data)
    data.extend(old + recs)
    struct.pack_into("<2I", data, f, new, lc + len(points))
    return lc


def add_objects(data, objs, group=0):
    """Append placed objects to object group `group` (copied to the end of the file;
    groups can grow, see object_lists). objs: dicts with "class", "subtype", "pos",
    optional "rot" (3 x i32 in 1/65536 turns, default (-32767,)*3 as vanilla's
    unrotated class-5 objects, or "yaw" in degrees) and "scale"."""
    f, lo, lc = object_lists(data)[group]
    old = bytes(data[lo:lo + OBJ_SIZE * lc])
    recs = b""
    for o in objs:
        if "yaw" in o:
            rot = (0, int(round(o["yaw"] / 360 * 65536)) & 0xFFFF, 0)
        else:
            rot = tuple(o.get("rot", (-32767, -32767, -32767)))
        recs += struct.pack("<3f3i3f3I", *o["pos"][:3], *rot, *o.get("scale", (1.0, 1.0, 1.0)),
                            o["subtype"], o["class"], 0)
    while len(data) % 4:
        data.append(0)
    new = len(data)
    data.extend(old + recs)
    struct.pack_into("<2I", data, f, new, lc + len(objs))
    return lc


def object_lists(data):
    """[(pointer field offset, list offset, count)] of every object group.

    Header +140 / +144 = offset / count of the group table: 8-byte (list offset, count)
    pairs. An action node spawns a whole group (code 0x59c11; handles are allocated
    per object at spawn time, so groups can grow).
    """
    off, cnt = struct.unpack_from("<2I", data, OBJ_DIR)
    out = []
    for k in range(cnt):
        lo, lc = struct.unpack_from("<2I", data, off + 8 * k)
        out.append((off + 8 * k, lo, lc))
    return out


def objects(data, lo, lc):
    return [struct.unpack_from("<3f3i3f3i", data, lo + OBJ_SIZE * i) for i in range(lc)]


def spawned_groups(data):
    """Object group indices spawned unconditionally at level load (type-98 nodes, no inputs)."""
    return {n["args"][0] for n in nodes(data) if n["type"] == SPAWN_GROUP and not n["A"]}


CAN_VALUE = {0: 1, 1: 5}   # spray cans a pickup gives (yellow 1, blue 5; health 0)


def spray_total(rows):
    """Spray cans of a can list ([..., kind, ...] rows as level_map's: kind at [2])."""
    return sum(CAN_VALUE.get(r[2], 0) for r in rows)


def level_map():
    """{stage: {mission set: [(group, index, kind, x, y, z)]}} of every can in every
    story mission set of every level."""
    from level_doc import MISSION_DIR, STAGES, story_sets
    out = {}
    for st in sorted(STAGES):
        for ms in story_sets(st):
            data = open(f"{MISSION_DIR}/mssn{ms[0]}.bin", "rb").read()
            out.setdefault(st, {})[",".join(ms)] = [(g, i, k, round(x, 1), round(y, 1), round(z, 1))
                                                   for g, i, x, y, z, k in cans(data)]
    return out


def write_map():
    import json, os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from level_doc import STAGES
    m = level_map()
    os.makedirs(f"{root}/out/levels", exist_ok=True)
    json.dump({str(k): v for k, v in m.items()}, open(f"{root}/out/levels/cans.json", "w"), indent=0)
    names = {v: k for k, v in CAN_KINDS.items()}
    lines = ["# Spray cans per level", "",
             "Generated by `tools/items.py map`; every can's position: `out/levels/cans.json`",
             "(`{stage: {missions: [[group, index, kind, x, y, z], ...]}}`). Format and kinds:",
             "`tools/items.py`, `docs/executable.md`. Kinds: 0 yellow (1 can), 1 blue (5 cans), 2 health",
             "(all three confirmed in-game), 3 health too (looks the same; difference unknown).",
             "Missions with the same cans are one row; every mission",
             "of a set has identical cans (checked).", "",
             "**Spray cans** = what collecting every can gives: yellow + 5 x blue.", "",
             "| Stage | Level | Missions | Yellow | Blue | Health | Health (kind 3) | Pickups | Spray cans |",
             "|---|---|---|---|---|---|---|---|---|"]
    for st, sets in m.items():
        for ms, rows in sets.items():
            c = [sum(1 for r in rows if r[2] == k) for k in range(4)]
            lines.append(f"| {st} | {STAGES[st][1]} | {ms.split(',')[0]}… ({len(ms.split(','))}) | "
                         + " | ".join(map(str, c)) + f" | {len(rows)} | {spray_total(rows)} |")
    open(f"{root}/docs/levels/cans.md", "w").write("\n".join(lines) + "\n")
    print("wrote docs/levels/cans.md and out/levels/cans.json")


def main(argv):
    if len(argv) == 2 and argv[1] == "map":
        return write_map()
    if len(argv) != 2:
        sys.exit(__doc__)
    data = open(argv[1], "rb").read()
    names = {v: k for k, v in CAN_KINDS.items()}
    for g, i, x, y, z, k in cans(data):
        print(f"can group {g} #{i}: {names.get(k, k)} at ({x:.1f}, {y:.1f}, {z:.1f})")
    for f, lo, lc in object_lists(data):
        print(f"object group at {lo}: {lc} objects")


if __name__ == "__main__":
    main(sys.argv)


# ---------- the stadium ball (Chapter 5 races, multiplayer ball modes) ----------

BALL_DIR, BALL_SIZE, SET_BALL = 276, 16, 122
BALL_LIFT = 10.0  # vanilla: 10 above the floor (race 0511 ball 1474, -30, 9 / floor -40)


def add_ball(data, pos):
    """Give a mission the ball: header +276 / +280 = offset / count of 16-byte entries
    (x, y, z, 0); action type 122 resets the ball manager (0x1eb938) and puts game object
    0x50 (the ball) at entry args[0] (code 0x5a43a, 0x14a40 -> 0x851a0; skipped if that
    object does not exist). Writes one entry and a type-122 node (a copy of the
    first no-input type-98 node of block +372, so it runs at level load). Works in
    Dogenzaka and 99th Street (BALL1): grab, throw, bounce."""
    struct.pack_into("<2I", data, BALL_DIR, append(data, struct.pack("<3fI", *pos[:3], 0)), 1)
    tmpl = next(n for n in nodes(data) if n["block"] == 372 and n["type"] == SPAWN_GROUP and not n["A"])
    rec = bytearray(data[tmpl["offset"]:tmpl["offset"] + 84])
    struct.pack_into("<i", rec, 16, SET_BALL)
    rec[20:84] = b"\0" * 64
    grow_block(data, 372, 84, [bytes(rec)], at=tmpl["index"] + 1)


# ---------- ball lap challenge (the Chapter 5 race rule in any level) ----------

DASH_DIR, LOAD_DASH, BALL_RESULT = 204, 116, 41


def add_lap_lists(data, checkpoints):
    """Give a mission Jet Dash style lap lists (header +204): two lists with the same
    gates (list 0 tracked, list 1 not, as vanilla type-116 nodes [0, 1] and [1, 0]) and
    the two type-116 nodes at level load. checkpoints: [(4 corners, point)]."""
    blob = b"".join(struct.pack("<15fI", *[v for c in q for v in c], *p, 0) for q, p in checkpoints)
    lo = append(data, blob)
    table = append(data, struct.pack("<4I", lo, len(checkpoints), lo, len(checkpoints)))
    struct.pack_into("<2I", data, DASH_DIR, table, 2)
    tmpl = next(n for n in nodes(data) if n["block"] == 372 and n["type"] == SPAWN_GROUP and not n["A"])
    recs = []
    for args in ((0, 1), (1, 0)):
        rec = bytearray(data[tmpl["offset"]:tmpl["offset"] + 84])
        struct.pack_into("<i", rec, 16, LOAD_DASH)
        rec[20:84] = struct.pack("<16i", *args, *([0] * 14))
        recs.append(bytes(rec))
    grow_block(data, 372, 84, recs, at=tmpl["index"] + 1)


def set_condition(data, slot, slots, kind, args):
    """Street challenge `slot`'s node (+active in, +done out) gets another condition; its wiring stays. Returns the node."""
    active, done = slots
    a, d = active[slot - 1] | ON, done[slot - 1] | ON
    n = next((n for n in nodes(data) if n["block"] == 380 and a in n["A"] and d in n["B"]), None)
    if n is None:
        raise ValueError(f"no block +380 node completes challenge {slot} (needs +active in, +done out)")
    struct.pack_into("<i", data, n["offset"] + 16, kind)
    data[n["offset"] + 20:n["offset"] + 84] = struct.pack("<16i", *args, *([0] * (16 - len(args))))
    return n


def set_ball_challenge(data, slot, slots):
    """Street challenge `slot` (1-5) completes when the player has carried the ball
    round the lap: its node becomes condition type 41 with args [1, 0] (ball manager
    0x1eb938 -> 0x14ca0: ball held, laps since the grab ≥ the lap, holder = player 0),
    as in the Chapter 5 races (0511-0513). Keeps the node's active / done / reward
    wiring. Needs add_ball and add_lap_lists in the same mission."""
    return set_condition(data, slot, slots, BALL_RESULT, [1, 0])


LAP_COUNT = 19


def set_lap_challenge(data, slot, slots, laps=1):
    """Street challenge `slot` completes after `laps` laps of the mission's lap lists
    (+204, add_lap_lists): its node becomes condition 19 [0, laps] (the player's lap
    counter, as the Jet Dash Test Runs). Keeps the node's active / done / reward wiring.
    The lap counts when the LAST gate is passed after the others; passing the last gate
    first counts -1 (BALL3), so the finish gate must be away from where you start."""
    return set_condition(data, slot, slots, LAP_COUNT, [0, laps])


def add_ball_debug(data, after):
    """Diagnostic radio messages, each shown once (BALL3):
    "GATES: LAP COUNTED" = condition 19 [0, 1], the lap tracker counted a lap (all
    gates in order, ball or not); "BALL LAP DONE" = condition 41 [1, 0] with no
    challenge needed, the ball manager's held-lap check passed. The conditions go after
    block +380 node `after` (same group as the challenge node), the messages before the
    first reward node (type 140) in block +388, copied from the mission's first radio
    message (args 7-15 = speaker / timing) with all 7 language strings replaced."""
    sigs = free_signals(data, 4, start=0x700)
    conds, msgs = [], []
    for (ctype, args, text), (show, done) in zip(
            ((LAP_COUNT, (0, 1), "GATES: LAP COUNTED"), (BALL_RESULT, (1, 0), "BALL LAP DONE")),
            (sigs[0:2], sigs[2:4])):
        conds.append(node([done], [show | ON, done | ON], ctype, args, data))
        msgs.append(radio_node(data, show, radio_text(text)))
    grow_block(data, 380, 84, conds, at=after + 1)
    grow_block(data, 388, 84, msgs, at=rewards_at(data))


# ---------- portals (header +108): seamless teleports ----------

PORTAL_DIR, PORTAL_SIZE = 108, 64


def add_portals(data, portals):
    """Append portals: [(4 corners, (dx, dy, dz))]. A portal is registered at mission
    init (0x519aa, manager 0x20cc58, no node). When the player's movement crosses the
    quad against its normal (triangles P0 P3 P2 / P0 P2 P1, as event zones), the vector
    is added to the player's position and history (0x80407): a seamless teleport.
    Vanilla Dogenzaka has 4 (±1306.7 in y). UNTESTED."""
    recs = [struct.pack("<15fI", *[v for c in q for v in c], *vec, 0) for q, vec in portals]
    return grow_block(data, PORTAL_DIR, PORTAL_SIZE, recs)
