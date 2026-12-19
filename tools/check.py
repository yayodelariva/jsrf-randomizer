#!/usr/bin/env python3
"""Check edited mission files before they go into an ISO.

Usage:
  check.py <mssnNNNN.bin | dir> ...    check files (a dir: every mssn*.bin in it)
  check.py vanilla                     check every vanilla mission (should report nothing)

Errors are things that crash or break the game, or that a vanilla file never has;
warnings are allowed but worth a look. layout.py, combine.py and testruns.py run this
before building an ISO and stop on errors (pass --force to build anyway).

Checks:
  * every header table (docs/mission_header.md) lies inside the file;
  * every node's input / output lists lie inside the file and its signals are < 0x80000;
  * node types fit their block (conditions in +380, end types in +396, …);
  * node arguments that index a table are within that table (zones, object groups,
    souls, routes, guide areas, tag groups, can groups, start points, …);
  * route steps, guide areas, Dash lists: their box / checkpoint lists lie inside the
    file; Dash lists have at least 4 checkpoints (2 froze the game, TR1);
  * Noise Tank lists (+76 kind 15) lie inside the file, have their model load request
    (+52 (5, 15)) and save bits < 1024;
  * placed objects are from the level's own district (a Benten object in Dogenzaka
    crashed on loading, DG13); classes 15 and 19 are shared;
"""
import glob
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from events import nodes  # noqa: E402
from mission_header import stage_of, MISSION_DIR, TABLES, pairs  # noqa: E402

ON = 0x80000
# node type -> (header table, argument index) for arguments that index a table
ARG_TABLE = {
    ("action", 92): (100, 0), ("action", 93): (100, 0), ("condition", 1): (100, 2),
    ("action", 94): (132, 0), ("action", 95): (132, 0),
    ("action", 96): (148, 0), ("action", 97): (148, 0),
    ("action", 98): (140, 0), ("action", 99): (140, 0),
    ("action", 100): (164, 0), ("action", 101): (164, 0),
    ("action", 102): (156, 0), ("action", 103): (156, 0),
    ("action", 104): (212, 0), ("action", 105): (212, 0),
    ("action", 106): (180, 0), ("action", 107): (180, 0),
    ("condition", 17): (180, 0), ("condition", 18): (180, 0),
    ("action", 108): (244, 0), ("action", 109): (244, 0),
    ("action", 110): (172, 0), ("action", 111): (172, 0), ("action", 140): (172, 0),
    ("action", 112): (124, 0), ("action", 113): (124, 0),
    ("action", 114): (196, 0), ("action", 115): (196, 0),
    ("action", 122): (276, 0),
    ("action", 124): (116, 0), ("action", 125): (116, 0),
    ("action", 132): (68, 0), ("action", 133): (68, 0), ("action", 134): (68, 0),
    ("action", 135): (68, 0), ("action", 136): (68, 0), ("action", 137): (68, 0),
    ("action", 162): (92, 0), ("action", 164): (92, 0),
    ("action", 74): (60, 1),
    ("end", 230): (404, 0), ("end", 229): (404, 3),
}
WARN_ONLY = {60, 404}  # vanilla 0461: a type-74 node past its start points; 3400: end 230s past its exits
BLOCK_KIND = {372: "action", 380: "condition", 388: "action", 396: "end"}
# district of each stage (subtype // 1024 of its placed objects), docs/executable.md
DISTRICT = {10: 0, 11: 0, 12: 0, 13: 0, 20: 1, 21: 1, 22: 1, 23: 1, 24: 1,
            30: 2, 31: 2, 32: 2, 33: 2, 34: 2}
SHARED_CLASSES = {15, 19}
OBJ_SIZE = 48


def type_ok(block, t):
    if t == -1:
        return True
    if block == 380:
        return 0 <= t <= 43
    if block == 396:
        return 226 <= t <= 249
    return 44 <= t <= 239  # load list / action list (load-list stop types 126/127, 226-239)


def check_mission(data, stage=None, name=""):
    """(errors, warnings) for one mission file."""
    err, warn = [], []
    n = len(data)
    if n < 544:
        return [f"{name}: file is {n} bytes, shorter than the 544-byte header"], []
    tab = pairs(data)
    for o, (off, cnt) in tab.items():
        size = TABLES[o][1]
        if not cnt or size is None:
            continue
        if off % 4:
            err.append(f"{name}: header +{o} ({TABLES[o][0]}) offset {off} is not 4-aligned")
        if off < 544 or off > n or (size and off + size * cnt > n):
            err.append(f"{name}: header +{o} ({TABLES[o][0]}) offset {off} × {cnt} runs outside the file ({n} bytes)")
    try:
        ns = nodes(data)
    except struct.error as e:
        return err + [f"{name}: node blocks unreadable ({e})"], warn
    counts = {o: c for o, (_, c) in tab.items()}
    for nd in ns:
        where = f"{name}: node +{nd['block']}/{nd['index']} type {nd['type']}"
        for key, off, cnt in (("A", nd["a_off"], len(nd["A"])), ("B", nd["b_off"], len(nd["B"]))):
            if cnt and not (544 <= off and off + 4 * cnt <= n):
                err.append(f"{where}: list {key} at {off} runs outside the file")
            bad = [v for v in nd[key] if v & ~(ON | 0x7FFFF)]
            if bad:
                err.append(f"{where}: list {key} has invalid signals {[hex(v) for v in bad[:3]]}")
        if not type_ok(nd["block"], nd["type"]):
            err.append(f"{where}: type {nd['type']} doesn't belong in block +{nd['block']}")
        kind = BLOCK_KIND[nd["block"]]
        ref = ARG_TABLE.get((kind, nd["type"]))
        if ref:
            table, k = ref
            v = nd["args"][k]
            if not 0 <= v < counts.get(table, 0):
                (warn if table in WARN_ONLY else err).append(f"{where}: args[{k}] = {v} but {TABLES[table][0]} (+{table}) has {counts.get(table, 0)}")
    # sub-lists
    off, cnt = tab[180]
    for r in range(cnt if off + 8 * cnt <= n else 0):
        lo, lc = struct.unpack_from("<2I", data, off + 8 * r)
        if lo + 32 * lc > n:
            err.append(f"{name}: route {r} steps run outside the file")
            continue
        for i in range(lc):
            t, _, _, _, a, na, b, nb = struct.unpack_from("<IffIIIII", data, lo + 32 * i)
            if t > 9:
                err.append(f"{name}: route {r} step {i} has type {t} (0-9)")
            for lst, c in ((a, na), (b, nb)):
                if c and lst + 144 * c > n:
                    err.append(f"{name}: route {r} step {i} box list runs outside the file")
    off, cnt = tab[204]
    for li in range(cnt if off + 8 * cnt <= n else 0):
        lo, lc = struct.unpack_from("<2I", data, off + 8 * li)
        if lo + 64 * lc > n:
            err.append(f"{name}: Jet Dash list {li} runs outside the file")
        elif lc < 4:
            err.append(f"{name}: Jet Dash list {li} has {lc} checkpoints; fewer than 4 froze the game (TR1)")
    off, cnt = tab[76]
    for e in range(cnt if off + 20 * cnt <= n else 0):
        kind, _, _, lc, lo = struct.unpack_from("<5I", data, off + 20 * e)
        if kind != 15 or not lc:
            continue
        if lo + 28 * lc > n:
            err.append(f"{name}: Noise Tank list (+76 entry {e}) runs outside the file")
            continue
        base = struct.unpack_from("<I", data, lo + 24)[0] // 10
        if base + lc > 1024:
            warn.append(f"{name}: Noise Tanks use save bits {base}..{base + lc - 1}; bits from 1024 on "
                        "aren't saved (those tanks never count)")
        if not any(struct.unpack_from("<2I", data, tab[52][0] + 32 * i) == (5, 15) for i in range(tab[52][1])):
            err.append(f"{name}: Noise Tanks without the +52 load request (5, 15) for their model")
    off, cnt = tab[140]
    if stage in DISTRICT:
        for g in range(cnt if off + 8 * cnt <= n else 0):
            lo, lc = struct.unpack_from("<2I", data, off + 8 * g)
            if lo + OBJ_SIZE * lc > n:
                err.append(f"{name}: object group {g} runs outside the file")
                continue
            for i in range(lc):
                sub, cls = struct.unpack_from("<2I", data, lo + OBJ_SIZE * i + 36)
                if cls not in SHARED_CLASSES and sub // 1024 != DISTRICT[stage]:
                    err.append(f"{name}: object group {g} #{i} (class {cls}, subtype {sub}) is from district "
                               f"bank {sub // 1024}, not this level's {DISTRICT[stage]} (DG13 crashed on loading)")
    return err, warn


def check_paths(paths):
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, "mssn*.bin"))) if os.path.isdir(p) else [p]
    errors, warnings = [], []
    for f in files:
        data = open(f, "rb").read()
        e, w = check_mission(data, stage_of(data), os.path.basename(f))
        errors += e
        warnings += w
    return errors, warnings


def report(errors, warnings, force=False):
    """Print the result; exit unless it's clean or force. Used by the build tools."""
    for w in warnings:
        print("  check warning: " + w)
    if errors:
        print("\nCHECK FAILED:")
        for e in errors:
            print("  " + e)
        if not force:
            sys.exit("not building the ISO (fix the layout, or pass --force to build anyway)")
        print("--force: building anyway")


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    paths = [MISSION_DIR] if argv[1:] == ["vanilla"] else argv[1:]
    errors, warnings = check_paths(paths)
    for w in warnings:
        print("warning: " + w)
    for e in errors:
        print("ERROR: " + e)
    print(f"{len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main(sys.argv)
