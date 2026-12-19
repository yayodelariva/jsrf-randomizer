#!/usr/bin/env python3
"""Mystery tape and street challenges in a JSRF mission .bin (see docs/challenges_tapes.md).

Graffiti souls: header +172 = offset, +176 = count (8 per level) of 48-byte records.

Mystery tape: header +268 = offset of a 16-byte record (x, y, z, u32 0), +272 = count
(1 in every story mission of a level, 0 elsewhere). Same position in all of a level's
story missions.

Street challenges 1-4 are condition records (84 bytes) in the mission's event script:
  +0 u32 script pointer, +4 3, +8 u32 script pointer, +12 n, +16 type, +20 0, +24 value, +28 ...
  grind combo:  type 34, value 19, +28 float = combo length to reach
  air combo:    type 34, value 20, +28 float = combo length - 1 ("more than")
  tricks:       type 6,  value = number of tricks
  score:        type 3,  value = points
The 5th (special route) challenge is defined elsewhere (not found yet). Displayed names
come from a table in default.xbe (offset 2172248, 6 text pointers per level).

Usage:
  mission_extras.py <mssnNNNN.bin>     print tape and challenge values
"""
import struct
import sys

TAPE_DIR = 268
RECORD = 84
SOUL_DIR = 172      # header: offset / count of the graffiti soul records
SOUL_SIZE = 48
ZONE_DIR = 100      # header: offset / count of the event zone quads (4 corners each)
ZONE_SIZE = 48


def tape(data):
    """(offset, (x, y, z)) of the mission's mystery tape, or None."""
    off, count = struct.unpack_from("<2I", data, TAPE_DIR)
    if not count:
        return None
    return off, struct.unpack_from("<3f", data, off)


def set_tape(data, pos):
    t = tape(data)
    if t is None:
        raise ValueError("this mission has no mystery tape")
    struct.pack_into("<3f", data, t[0], *pos)


def souls(data):
    """[(record offset, id, soul point A, point B, point C)] of the level's graffiti souls.

    Record (48 bytes): A xyz, u32 id, B xyz, u32 0, C xyz, u32 0. A is the soul (found
    from the user's QS readings at two Shibuya Terminal souls), B usually 13 from A
    (facing?), C often 150-200 away and higher (camera?). Every level has 8; Shibuya
    Terminal spawns 3 of them by default.
    """
    off, count = struct.unpack_from("<2I", data, SOUL_DIR)
    out = []
    for k in range(count):
        o = off + SOUL_SIZE * k
        out.append((o, struct.unpack_from("<I", data, o + 12)[0], struct.unpack_from("<3f", data, o),
                    struct.unpack_from("<3f", data, o + 16), struct.unpack_from("<3f", data, o + 32)))
    return out


def move_soul(data, index, pos):
    """Move soul record `index` so its soul point A is at pos; B and C move with it."""
    o, _, a, _, _ = souls(data)[index]
    d = [pos[k] - a[k] for k in range(3)]
    for f in (0, 16, 32):
        p = struct.unpack_from("<3f", data, o + f)
        struct.pack_into("<3f", data, o + f, *(p[k] + d[k] for k in range(3)))


def zones(data):
    """[(offset, [4 corner points])] of the mission's event zone quads.

    Used by script condition nodes (type 1, parameter = quad index). Shibuya Terminal:
    0 = fall-out plane (y -10221), 6-18 = the 13 platform tops of its route challenge,
    19 = the ground (touching it fails "not to fall down").
    """
    off, count = struct.unpack_from("<2I", data, ZONE_DIR)
    return [(off + ZONE_SIZE * k, [struct.unpack_from("<3f", data, off + ZONE_SIZE * k + 12 * j) for j in range(4)])
            for k in range(count)]


def set_zone(data, index, corners):
    o = zones(data)[index][0]
    for j, p in enumerate(corners):
        struct.pack_into("<3f", data, o + 12 * j, *p)


def challenges(data):
    """{"grind" | "air" | "tricks" | "score" | "special_score": (node offset, value)}.

    Found through the event graph: challenge slot k's node is the block-+380 node that
    switches on slot k's "done" signal (events.challenge_slots). "special_score" is a
    5th challenge that is a 2nd score target (stages 21, 23). (The old byte scan
    required pointers above 0x10000 and missed small files: stages 21, 23, 31.)
    """
    from events import ON, challenge_slots, nodes
    try:
        _, done = challenge_slots(data)
    except ValueError:
        return {}
    out = {}
    for n in nodes(data):
        if n["block"] != 380:
            continue
        slot = next((k for k, d in enumerate(done) if (d | ON) in n["B"]), None)
        if slot is None:
            continue
        o, t, a = n["offset"], n["type"], n["args"]
        if slot == 4:
            if t == 3:
                out["special_score"] = (o, a[1])
        elif t == 34 and a[1] == 19:
            out["grind"] = (o, round(struct.unpack_from("<f", data, o + 28)[0]))
        elif t == 34 and a[1] == 20:
            out["air"] = (o, round(struct.unpack_from("<f", data, o + 28)[0]) + 1)
        elif t == 6:
            out["tricks"] = (o, a[1])
        elif t == 3:
            out["score"] = (o, a[1])
    return out


def set_challenges(data, values):
    """Set street challenge targets, e.g. {"grind": 15, "air": 5, "tricks": 40, "score": 120000}."""
    found = challenges(data)
    for key, v in values.items():
        if key not in found:
            raise ValueError(f"no {key} challenge in this mission")
        o = found[key][0]
        if key == "grind":
            struct.pack_into("<f", data, o + 28, float(v))
        elif key == "air":
            struct.pack_into("<f", data, o + 28, float(v - 1))
        else:
            struct.pack_into("<i", data, o + 24, int(v))


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    data = open(argv[1], "rb").read()
    t = tape(data)
    print("mystery tape:", f"@{t[0]} ({t[1][0]:.1f}, {t[1][1]:.1f}, {t[1][2]:.1f})" if t else "none")
    for k, (o, v) in challenges(data).items():
        print(f"{k}: {v} (record @{o})")
    for k, (o, c) in enumerate(zones(data)):
        lo = [min(p[i] for p in c) for i in range(3)]
        hi = [max(p[i] for p in c) for i in range(3)]
        print(f"zone {k}: x {lo[0]:.0f}..{hi[0]:.0f}  y {lo[1]:.0f}..{hi[1]:.0f}  z {lo[2]:.0f}..{hi[2]:.0f}")
    for k, (o, sid, a, b, c) in enumerate(souls(data)):
        print(f"soul {k}: id {sid:#x} at ({a[0]:.1f}, {a[1]:.1f}, {a[2]:.1f})")


if __name__ == "__main__":
    main(sys.argv)
