#!/usr/bin/env python3
"""Chapter 6 Noise Tanks: the destroy-N goal and where the tanks are.

Usage:
  tanks.py                        tanks per level (missions, count, save bits)
  tanks.py <stage>                every tank of a level (index, position, yaw, flags)
  tanks.py build <spec.json> [--force] [--no-copy]

How the game does it (docs/noise_tanks.md):
  * A tank is an enemy-type spawn: header +76 entry (u32 kind 15, 5, 0, count, list
    offset) of 28-byte records (x, y, z floats; rotation x, y, z i32, 65536 = 360°;
    u32 flags). Header +92 groups list +76 entries; action 162 [group, 1] spawns a group
    (loader table 0x215d68[kind]; kind 15 = 0xe7d70). Tanks sit on the floor (y = floor).
  * The model is Media\\Enemy\\Noise.bin, loaded by the header +52 load request (5, 15)
    (+52 entries = cut_start(kind, arg) at mission load; kind 5 = enemy file, 0x1ec310
    names: 15 Noise, 17 Barricad, 8 Tank, ...).
  * Each destroyed tank sets one bit of a 1024-bit save field (save_state +0x2a1c,
    0x3a550); tank k of a level uses bit base + k, base = first record's flags // 10.
    Destroyed tanks never come back (0x3a580 at spawn). Flags bit 0 picks one of two
    models; flags == 0 adds an effect (resource (5, 18)).
  * Condition 31 [n]: bits set >= n (0x3a5c0 counts all 1024). Vanilla, in 0610 0615
    0620 0630 0655: [200] ends the chapter (-> end node 229), [100] [150] [190] trigger
    the radio messages (action 191, args = string offsets JP, EN, -, -).

Spec (layouts/NT*.json):
  {
    "name": "NT1_goal20",
    "goal": 20,                         Chapter 6 target (vanilla 200)
    "milestones": [10, 15, 18],         optional; default goal/2, 3*goal/4, goal - 10
                                        (goal - goal/10 below 50); the 3rd message's
                                        "10 more to go" text is rewritten to match
    "levels": {
      "12": {                           stage number (docs/levels/README.md)
        "keep": true,                   keep the vanilla tanks (default true)
        "remove": [0, 5],               vanilla tank indices (tanks.py 12)
        "move": [{"index": 3, "player": [x, y, z, a]}],
        "add": [{"player": [x, y, z, a]}, {"pos": [x, y, z], "yaw": 90, "flags": 1}]
      },
      "13": {"add": [...]}              a level without tanks gets them (+52, +76, +92,
                                        an action-162 node); Chapter 6 still ends only
                                        in the 5 vanilla tank levels
    },
    "quicksave": true
  }
"player" = QS reading (tank on the spot, facing the reading's angle, "height" to lift).
Save bits are assigned per level (vanilla bases kept when they fit, >= 16, < 1024).
"""
import glob
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from events import (ON, append, conditions_at, free_signals, grow_block, load_record, node, nodes, rewards_at,  # noqa: E402
                    sig)
from level_doc import STAGES  # noqa: E402
from mission_header import MISSION_DIR, stage_of  # noqa: E402
from test_iso import open_spec, pack_missions, write_missions  # noqa: E402

LOADS, SPAWNS, SPAWN_GROUPS = 52, 76, 92
LOAD_SIZE, SPAWN_SIZE, TANK_SIZE = 32, 20, 28
NOISE = 15             # +76 kind / enemy file index of the Noise Tanks
LOAD_ENEMY = 5         # +52 load request kind: Media\Enemy\<0x1ec310[arg]>.bin
SPAWN_NODE = 162       # action: spawn +92 group args[0]
COUNT_COND = 31        # condition: save bits set >= args[0]
MESSAGE = 191          # action: radio message, args = string offsets (JP, EN, -, -)
CHAPTER_DONE = 0x191   # set by the chapter's end node; vanilla spawn nodes need it off
MIN_BIT, MAX_BIT = 16, 1024  # bits 0-9 are used by enemy kind 22 (0360, 0750)
VANILLA_GOAL = 200
SEWER_SWITCHES = 10  # mission 0360 kind-22 flags-2 objects, save bits 0-9, counted by condition 31
SPAWNED = 0x808        # spawn-once signal of added tanks: its slot is used by no vanilla mission
FULLWIDTH = {str(d): bytes([0x82, 0x4F + d]) for d in range(10)}  # Shift-JIS ０-９


def ch6_missions(stage):
    """Chapter 6 story missions of a stage (06xx, not the 0600 / 069x menu files)."""
    out = []
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn06*.bin"))):
        m = os.path.basename(f)[4:8]
        if m != "0600" and not m.startswith("069") and stage_of(open(f, "rb").read()) == stage:
            out.append(m)
    return out


def tank_entry(data):
    """(+76 entry offset, count, list offset) of the mission's Noise Tank spawn, or None."""
    off, cnt = struct.unpack_from("<2I", data, SPAWNS)
    for e in range(cnt):
        kind, _, _, n, lo = struct.unpack_from("<5I", data, off + SPAWN_SIZE * e)
        if kind == NOISE:
            return off + SPAWN_SIZE * e, n, lo
    return None


def tanks(data):
    """[(x, y, z, rx, ry, rz, flags)] of the mission's tanks."""
    t = tank_entry(data)
    if t is None:
        return []
    _, n, lo = t
    return [struct.unpack_from("<3f3iI", data, lo + TANK_SIZE * i) for i in range(n)]


def base_bit(recs):
    return recs[0][6] // 10 if recs else None


def levels():
    """{stage: [missions]} of the levels with vanilla tanks."""
    out = {}
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn06*.bin"))):
        d = open(f, "rb").read()
        if tank_entry(d):
            out.setdefault(stage_of(d), []).append(os.path.basename(f)[4:8])
    return out


def count_nodes(data):
    """The condition-31 nodes, highest target first (vanilla: 200, 190, 150, 100)."""
    return sorted((n for n in nodes(data) if n["block"] == 380 and n["type"] == COUNT_COND),
                  key=lambda n: -n["args"][0])


def yaw_units(deg):
    u = int(round(deg / 360 * 65536)) % 65536
    return u - 65536 if u > 32767 else u


def tank_record(spec, flags):
    if "player" in spec:
        x, y, z = spec["player"][:3]
        pos = (x, y + spec.get("height", 0.0), z)
        yaw = spec.get("yaw", spec["player"][3] if len(spec["player"]) > 3 else 0.0)
    else:
        pos, yaw = tuple(spec["pos"]), spec.get("yaw", 0.0)
    return [*pos, 0, yaw_units(yaw), 0, spec.get("flags", flags)]


def plan_level(stage, lspec):
    """The level's new tank records (flags of record 0 still to get the base)."""
    van = levels()
    recs = []
    if stage in van and lspec.get("keep", True):
        recs = [list(r) for r in tanks(open(os.path.join(MISSION_DIR, f"mssn{van[stage][0]}.bin"), "rb").read())]
        for mv in lspec.get("move", []):
            new = tank_record(mv, recs[mv["index"]][6])
            if "player" in mv and "yaw" not in mv and len(mv["player"]) < 4:
                new[3:6] = recs[mv["index"]][3:6]
            recs[mv["index"]] = new
        gone = set(lspec.get("remove", []))
        recs = [r for i, r in enumerate(recs) if i not in gone]
    for a in lspec.get("add", []):
        recs.append(tank_record(a, 0))
    return recs


def assign_bits(counts, vanilla_base):
    """{stage: base}: keep the vanilla base when the range fits, else first fit."""
    used, bases = [], {}

    def free(lo, n):
        return lo >= MIN_BIT and lo + n <= MAX_BIT and all(lo + n <= a or lo >= b for a, b in used)

    for s in sorted(counts, key=lambda s: (s not in vanilla_base, vanilla_base.get(s, 0))):
        n, b = counts[s], vanilla_base.get(s)
        if b is None or not free(b, n):
            b = next((lo for lo in [MIN_BIT] + [e for _, e in sorted(used)] if free(lo, n)), None)
            if b is None:
                raise ValueError(f"no room for {n} tanks of stage {s} in the {MAX_BIT}-bit save field")
        used.append((b, b + n))
        bases[s] = b
    return bases


def write_tanks(data, recs, base):
    """Point the mission's tank entry at a new list (appended), record 0 carrying base."""
    recs = [list(r) for r in recs]
    recs[0][6] = base * 10 + (recs[0][6] & 1)
    blob = b"".join(struct.pack("<3f3iI", *r) for r in recs)
    lo = append(data, blob)
    o = tank_entry(data)[0]
    struct.pack_into("<2I", data, o + 12, len(recs), lo)


def add_tank_spawner(data, recs, base):
    """Give a mission without tanks a Noise Tank spawn: +52 load request (5, 15),
    +76 entry, +92 group, action 162 [group, 1] in -S -0x191, out +S (block +388,
    before the challenge reward nodes, which run every frame). Returns S."""
    grow_block(data, LOADS, LOAD_SIZE, [load_record(data, LOAD_ENEMY, NOISE)], at=0)
    recs = [list(r) for r in recs]
    recs[0][6] = base * 10 + (recs[0][6] & 1)
    lo = append(data, b"".join(struct.pack("<3f3iI", *r) for r in recs))
    entry = grow_block(data, SPAWNS, SPAWN_SIZE, [struct.pack("<5I", NOISE, 5, 0, len(recs), lo)])
    group = grow_block(data, SPAWN_GROUPS, 8, [struct.pack("<2I", append(data, struct.pack("<I", entry)), 1)])
    sig = SPAWNED
    grow_block(data, 388, 84, [node([sig, CHAPTER_DONE], [sig | ON], SPAWN_NODE, [group, 1], data)], at=rewards_at(data))
    return sig


EXITS, EXIT_SIZE = 404, 68   # header +404: level exits / transitions (docs/mission_header.md)
NEXT_CHAPTER = 251          # exit type of every Chapter 6 end: (251, own mission, -1)
CHAPTER_END, END_SIG = 229, 0x380


def add_chapter_end(data, mission, goal, armed):
    """Let Chapter 6 end in a level that has no vanilla tank end: condition 31 [goal]
    in +armed -> +S, end node 229 [0, start point 0, 11, R, 10] in +S -> -S +0x191,
    as the vanilla tank missions. R = a new +404 record (251, mission, -1), the record
    every vanilla Chapter 6 end uses. S = 0x380 if the mission doesn't use it."""
    used = {(v & 0x7FFFF) >> 3 for n in nodes(data) for v in n["A"] + n["B"]}
    sig = END_SIG if (END_SIG >> 3) not in used else free_signals(data, 1, start=0x900)[0]
    rec = struct.pack("<3i14i", NEXT_CHAPTER, int(mission), -1, *([0] * 14))
    r = grow_block(data, EXITS, EXIT_SIZE, [rec])
    grow_block(data, 380, 84, [node([armed | ON], [sig | ON], COUNT_COND, [goal], data)], at=conditions_at(data))
    grow_block(data, 396, 84, [node([sig | ON], [sig, CHAPTER_DONE | ON], CHAPTER_END, [0, 0, 11, r, 10], data)])
    return r


def message_text(left):
    jp = b"\x81E\x81E\x81E$c5\x83\x89\x83X\x83g" + b"".join(FULLWIDTH[c] for c in str(left)) + b"$c1\x81E\x81E\x81E$r$e$r\0"
    en = f"$c5{left} more to go$c1...$r$e$r\0".encode()
    return jp, en


def set_goal(data, goal, milestones):
    """Condition-31 targets: [goal, m3, m2, m1]; the m3 message says goal - m3 left."""
    cs = count_nodes(data)
    if len(cs) != 4:
        raise ValueError(f"expected 4 condition-31 nodes, found {len(cs)}")
    targets = [goal] + sorted(milestones, reverse=True)
    for n, t in zip(cs, targets):
        struct.pack_into("<i", data, n["offset"] + 20, t)
    last = cs[1]
    sig = next(v for v in last["B"] if v & ON and v not in last["A"] and (v & 0x7FFFF) in
               {s & 0x7FFFF for n in nodes(data) if n["type"] == MESSAGE for s in n["A"]})
    msg = next(n for n in nodes(data) if n["type"] == MESSAGE and sig in n["A"])
    left = goal - targets[1]
    if left != 10:
        jp, en = message_text(left)
        struct.pack_into("<2i", data, msg["offset"] + 20, append(data, jp), append(data, en))
    return targets


def default_milestones(goal):
    """Vanilla 100 / 150 / 190 of 200: half, three quarters, 10 left (fewer below 50)."""
    left = 10 if goal >= 50 else max(1, goal // 10)
    ms = [goal // 2, goal * 3 // 4, goal - left]
    return [min(max(1, m), max(1, goal - 1)) for m in ms]


def build(spec_path, force=False, copy=True):
    spec, name, out_dir = open_spec(spec_path)
    van = levels()
    lspecs = {int(k): v for k, v in spec.get("levels", {}).items()}
    plans = {s: plan_level(s, lspecs.get(s, {})) for s in sorted(set(van) | set(lspecs))}
    plans = {s: r for s, r in plans.items() if r or s in van}
    vbase = {s: base_bit(tanks(open(os.path.join(MISSION_DIR, f"mssn{ms[0]}.bin"), "rb").read()))
             for s, ms in van.items()}
    bases = assign_bits({s: len(r) for s, r in plans.items() if r}, vbase)
    files = {}

    def load(m):
        if m not in files:
            files[m] = bytearray(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        return files[m]

    total = 0
    for s, recs in plans.items():
        label = STAGES.get(s, (None, f"stage {s}"))[1]
        if s in van:
            for m in van[s]:
                d = load(m)
                if not recs:  # every tank removed: spawn none
                    struct.pack_into("<I", d, tank_entry(d)[0] + 12, 0)
                elif s in lspecs or bases[s] != vbase[s]:
                    write_tanks(d, recs, bases[s])
            print(f"{label}: {len(recs)} tanks, save bits {bases.get(s, '-')}..{bases.get(s, 0) + len(recs) - 1}"
                  f" ({', '.join(van[s])})")
        else:
            ms = ch6_missions(s)
            if not ms:
                raise ValueError(f"stage {s} has no Chapter 6 mission")
            for m in ms:
                sig = add_tank_spawner(load(m), recs, bases[s])
                if lspecs.get(s, {}).get("end"):
                    add_chapter_end(load(m), m, spec.get("goal", VANILLA_GOAL), sig)
            print(f"{label}: {len(recs)} new tanks, save bits {bases[s]}..{bases[s] + len(recs) - 1}"
                  f" ({', '.join(ms)}; spawn signal {sig:#x})"
                  + ("; Chapter 6 can end here" if lspecs.get(s, {}).get("end") else ""))
        total += len(recs)
    goal = spec.get("goal", VANILLA_GOAL)
    ms = spec.get("milestones") or (default_milestones(goal) if goal != VANILLA_GOAL else [100, 150, 190])
    if len(ms) != 3 or not all(0 < m <= goal for m in ms):
        raise ValueError(f"milestones {ms}: need 3 values between 1 and the goal")
    for s, mlist in van.items():
        for m in mlist:
            if count_nodes(load(m)):
                t = set_goal(load(m), goal, ms)
    print(f"goal {t[0]}, messages at {sorted(t[1:])}; {total} tanks in all")
    print(f"  note: the 10 Chapter 3 sewer switches (0360) also count, so a save that sprayed them "
          f"needs only {max(0, t[0] - SEWER_SWITCHES)} tanks")
    if goal > total:
        print(f"WARNING: goal {goal} > {total} tanks: Chapter 6 can't be finished")
    write_missions(out_dir, files, force)
    pack_missions(name, out_dir, sorted(files), spec.get("quicksave", True), copy=copy)


def main(argv):
    if len(argv) > 2 and argv[1] == "build":
        return build(argv[2], force="--force" in argv, copy="--no-copy" not in argv)
    van = levels()
    if len(argv) > 1:
        s = int(argv[1])
        if s not in van:
            sys.exit(f"stage {s} has no vanilla tanks ({sorted(van)})")
        recs = tanks(open(os.path.join(MISSION_DIR, f"mssn{van[s][0]}.bin"), "rb").read())
        base = base_bit(recs)
        print(f"{STAGES[s][1]} ({', '.join(van[s])}): {len(recs)} tanks, save bits {base}..{base + len(recs) - 1}")
        for i, r in enumerate(recs):
            print(f"  {i:3d}  {r[0]:9.1f} {r[1]:8.1f} {r[2]:9.1f}  rot {r[3]:6d} {r[4]:6d} {r[5]:6d}  flags {r[6]}")
        return
    total = 0
    for s, ms in van.items():
        recs = tanks(open(os.path.join(MISSION_DIR, f"mssn{ms[0]}.bin"), "rb").read())
        d = open(os.path.join(MISSION_DIR, f"mssn{ms[0]}.bin"), "rb").read()
        goal = [n["args"][0] for n in count_nodes(d)]
        print(f"{s:3d} {STAGES[s][1]:22s} {', '.join(ms)}  {len(recs):3d} tanks  bits {base_bit(recs)}.."
              f"{base_bit(recs) + len(recs) - 1}  condition 31 targets {goal}")
        total += len(recs)
    print(f"{total} tanks in all")


if __name__ == "__main__":
    main(sys.argv)
