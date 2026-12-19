#!/usr/bin/env python3
"""Decode / edit the event graph of a JSRF mission .bin (see docs/challenges_tapes.md).

Four header blocks (+372, +380, +388, +396; u32 offset, u32 count) hold 84-byte nodes:
  +0  u32 offset of input list A    +4  u32 length of A
  +8  u32 offset of output list B   +12 u32 length of B
  +16 i32 type                      +20... arguments (type-specific)
List entries are u32 signals: id | 0x80000. In A, 0x80000 = the signal must be on,
without = must be off. In B, 0x80000 = switch it on, without = switch it off.
A node acts (its type's condition, e.g. type 1 = player in event zone args[2]) when
all its inputs hold, then applies its outputs.

Street challenges: each level has 5 "active" signals (challenge slot 1-5) and 5
"done" signals 0x500 above them (Shibuya Terminal 0x103.. / 0x603.., Dogenzaka
0x153.. / 0x653.., Rokkaku-dai 0x1a3.. / 0x6a3..: +0x50 per level, step 8). Challenge
nodes require "-0xa2, +active, -done" and switch "+done" and a reward signal
(0x1d8, 0x228, 0x278, 0x2c8, 0x318 for slots 1-5, same in every level).

Usage:
  events.py <mssnNNNN.bin> [type ...]      dump nodes (optionally only these types)
"""
import os
import struct
import sys

BLOCKS = (372, 380, 388, 396)
NODE = 84
ON = 0x80000


def nodes(data):
    """[dict(block, index, offset, type, args, A, B, a_off, b_off)] for every node."""
    out = []
    for h in BLOCKS:
        off, cnt = struct.unpack_from("<2I", data, h)
        for k in range(cnt):
            o = off + NODE * k
            w = struct.unpack_from("<21i", data, o)
            A = list(struct.unpack_from(f"<{w[1]}I", data, w[0])) if w[1] else []
            B = list(struct.unpack_from(f"<{w[3]}I", data, w[2])) if w[3] else []
            out.append(dict(block=h, index=k, offset=o, type=w[4], args=list(w[5:21]), A=A, B=B,
                            a_off=w[0], b_off=w[2]))
    return out


def sig(v):
    return ("+" if v & ON else "-") + hex(v & 0x7FFFF)


def challenge_slots(data):
    """(active ids, done ids) of the level's 5 street challenges, from its grind node."""
    for n in nodes(data):
        if n["block"] == 380 and n["type"] == 34 and n["args"][1] == 19:
            active = next(v & 0x7FFFF for v in n["A"] if v & ON)
            return [active + 8 * k for k in range(5)], [active + 0x500 + 8 * k for k in range(5)]
    raise ValueError("no grind-combo challenge node found")


def write_list(data, node, which, values, append_ok=True):
    """Replace a node's input ("A") or output ("B") list; in place if it fits, else appended."""
    key, cnt_off, ptr_off = (("A", 4, 0) if which == "A" else ("B", 12, 8))
    old_len = len(node[key])
    if len(values) <= old_len:
        base = node["a_off" if which == "A" else "b_off"]
    else:
        if not append_ok:
            raise ValueError("list does not fit")
        while len(data) % 4:
            data.append(0)
        base = len(data)
        data.extend(b"\0" * 4 * len(values))
        struct.pack_into("<I", data, node["offset"] + ptr_off, base)
    struct.pack_into(f"<{len(values)}I", data, base, *values)
    struct.pack_into("<I", data, node["offset"] + cnt_off, len(values))
    node[key] = list(values)


def append(data, blob):
    while len(data) % 4:
        data.append(0)
    off = len(data)
    data.extend(blob)
    return off


def node(inputs, outputs, kind, args, data):
    """A new event node's record (84 bytes), its signal lists appended to data."""
    rec = bytearray(NODE)
    a = append(data, struct.pack(f"<{len(inputs)}I", *inputs)) if inputs else 0
    b = append(data, struct.pack(f"<{len(outputs)}I", *outputs)) if outputs else 0
    struct.pack_into("<5i", rec, 0, a, len(inputs), b, len(outputs), kind)
    struct.pack_into(f"<{len(args)}i", rec, 20, *args)
    return bytes(rec)


def grow_block(data, header, record_size, extra, at=None):
    """Copy a header block (u32 offset, u32 count) to the end of the file with extra records.

    Nothing but the header points into the node blocks or the zone table (checked on
    Shibuya Terminal, Dogenzaka), so the old copy is simply left unused. `at` inserts
    the records before that index instead of at the end: event nodes run in groups that
    start at a type -1 node, so new nodes must go inside the right group (TC9: nodes
    appended after the block's last group never ran). Returns the first new index.
    """
    off, count = struct.unpack_from("<2I", data, header)
    at = count if at is None else at  # insert the extra records before record `at`
    old = bytes(data[off:off + record_size * count])
    blob = old[:record_size * at] + b"".join(extra) + old[record_size * at:]
    new = append(data, blob)
    struct.pack_into("<2I", data, header, new, count + len(extra))
    return at



def conditions_at(data):
    """Where new conditions go in block +380: after the first group's marker (a type -1 node), if it starts with one."""
    first = next((n for n in nodes(data) if n["block"] == 380), None)
    return 1 if first and first["type"] == -1 else 0


def rewards_at(data):
    """Where new actions go in block +388: before the first reward node (140)."""
    return next((n["index"] for n in nodes(data) if n["block"] == 388 and n["type"] == 140), 0)


def load_record(data, kind, arg):
    """A new load request (header +52, 32 bytes): a copy of the mission's first one for (kind, arg)."""
    off, count = struct.unpack_from("<2I", data, 52)
    rec = bytearray(data[off:off + 32]) if count else bytearray(32)
    struct.pack_into("<2I", rec, 0, kind, arg)
    struct.pack_into("<I", rec, 12, 0)
    struct.pack_into("<I", rec, 20, 0)
    return bytes(rec)


RADIO = 191


def radio_text(text):
    """A radio message's string, in the highlight colour."""
    return f"$c5{text}$c1$r$e$r\0".encode()


def radio_node(data, show, text, src=None):
    """A radio message (bytes: radio_text) shown when signal `show` comes on. A copy of a message node of mission src (its
    speaker and timing; default data's own first one, else Dogenzaka 0620's) with the 7 language strings replaced."""
    src = data if src is None else src
    tmpl = next((n for n in nodes(src) if n["type"] == RADIO and n["block"] == 388), None)
    if tmpl is None:
        from mission_header import MISSION_DIR
        with open(os.path.join(MISSION_DIR, "mssn0620.bin"), "rb") as f:
            src = f.read()
        tmpl = next(n for n in nodes(src) if n["type"] == RADIO and n["block"] == 388)
    s = append(data, text)
    msg = bytearray(src[tmpl["offset"]:tmpl["offset"] + NODE])
    struct.pack_into("<4I", msg, 0, append(data, struct.pack("<I", show | ON)), 1, append(data, struct.pack("<I", show)), 1)
    struct.pack_into("<7i", msg, 20, *([s] * 7))
    return bytes(msg)


def free_signals(data, n, start=8):
    """n signal ids (bank 0) from `start` up whose slot (id >> 3) no node of this mission
    uses in any bank."""
    used = {v & 0x7FFFF for nd in nodes(data) for v in nd["A"] + nd["B"]}
    slots = {v >> 3 for v in used}
    out, k = [], max(1, start >> 3)
    while len(out) < n:
        if k not in slots:
            out.append(k << 3)
        k += 1
    return out


ENABLE_ZONE, DISABLE_ZONE = 92, 93   # action node types (block +372): register / unregister zone args[0]


def enable_new_zones(data):
    """Make sure every zone used by a "player in zone" node (type 1) is enabled.

    The game only detects zones registered by an action node of type 92 ("enable zone
    args[0]"; found in the executable: node switch case 32, code 0x598fe, registers the
    zone with the zone manager). Each vanilla zone has one, in block +372. For zones
    without one (new zones), a copy of the level's last type-92 node is inserted right
    after it, in the same node group. Returns the zones that were enabled.
    """
    ns = nodes(data)
    enabled = {n["args"][0] for n in ns if n["type"] == ENABLE_ZONE}
    wanted = sorted({n["args"][2] for n in ns if n["block"] == 380 and n["type"] == 1} - enabled)
    if not wanted:
        return []
    last = max((n for n in ns if n["type"] == ENABLE_ZONE and n["block"] == 372), key=lambda n: n["index"])
    tmpl = bytes(data[last["offset"]:last["offset"] + NODE])
    recs = []
    for z in wanted:
        rec = bytearray(tmpl)
        struct.pack_into("<i", rec, 20, z)
        recs.append(bytes(rec))
    grow_block(data, 372, NODE, recs, at=last["index"] + 1)
    return wanted


def platform_nodes(data):
    """The route challenge built from zone nodes (Shibuya Terminal style), or None:
    dict(zone_nodes, reset_node, and_node, active, done)."""
    active, done = challenge_slots(data)
    act, dn = active[4], done[4]
    ns = nodes(data)
    route = [n for n in ns if (act | ON) in n["A"] and n["block"] == 380]
    and_node = next((n for n in route if n["type"] == 32), None)
    if and_node is None:
        return None
    flags = [v & 0x7FFFF for v in and_node["A"] if v & ON and (v & 0x7FFFF) != act]
    zone_nodes = [n for n in route if n["type"] == 1 and any((f | ON) in n["B"] for f in flags)]
    reset = next((n for n in route if n["type"] == 1 and n["B"] and all(not v & ON for v in n["B"])), None)
    return dict(zone_nodes=zone_nodes, reset_node=reset, and_node=and_node, active=act, done=dn, flags=flags)


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    data = open(argv[1], "rb").read()
    types = {int(t) for t in argv[2:]}
    for n in nodes(data):
        if types and n["type"] not in types:
            continue
        print(f"{n['block']}[{n['index']:3d}] type {n['type']:4d} args {n['args'][:4]} "
              f"in {[sig(v) for v in n['A']]} out {[sig(v) for v in n['B']]}")
    try:
        a, d = challenge_slots(data)
        print("challenge active signals", [hex(x) for x in a], "done", [hex(x) for x in d])
    except ValueError:
        pass


if __name__ == "__main__":
    main(sys.argv)
