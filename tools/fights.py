#!/usr/bin/env python3
"""Fights: the enemies of a mission and the nodes that spawn / check them (docs/fights.md).

Data (mission header):
  +52  load requests (5, file) load Media/Enemy/<file>.bin (enemies.md);
  +76  enemy entries, 20 bytes: kind, mode, area, count, records;
  +92  groups: (list, count) of +76 entry indices;
nodes:
  action 162 [g, 1] spawns group g, 164 [g] removes it;
  condition 13 [?, g] (and 10, 14, 15, 30) tests whether group g is beaten.

Usage:
  fights.py <mission>       e.g. fights.py 0113: entries, groups, spawn / defeat nodes
  fights.py all             one line per mission that has enemies
  fights.py build <spec.json> [--force]      edit fights into an ISO (docs/fights.md):
    {"name": "FT1", "missions": {"0620": {
       "edit":   [{"entry": 0, "size": 3, "pos": [x, y, z], "yaw": 90}],
       "remove": [1],
       "add":    [{"from": "0113", "entry": 0, "size": 5, "pos": [x, y, z], "yaw": 100,
                   "group": "new"}],
       "beaten_message": "COPS BEATEN",
       "nav":    {"from": "0113", "entry": 0},
       "persist": true}}}
    edit: squad size (1-5), position / facing of an entry's first record;
    remove: take entries out of their groups (they don't spawn or count);
    add: copy a vanilla entry (kind, mode, territory block, records: the whole span up to
         the source's next structure, so vehicle paths come whole) from mission "from",
         optionally moved ("pos": every record / path point shifted with the first) /
         resized, into group g or a "new" group that spawns when the level loads (+ the
         kind's enemy files: KIND_FILES);
    beaten_message: a one-time radio message when the new group is beaten (condition 13).
    nav: copy a +84 enemy movement grid (cells around a fight area; without one the cops
         stand still: FT1) and switch it on at load (action 160 [k]). Vanilla grids:
         0113 (Dogenzaka, 16 cells), 0122 (Shibuya Terminal, 3), 0251 (1).
         Or build one: {"cells": [{"lo": [x, y, z], "hi": [x, y, z]}, ...]} (world boxes;
         cells that touch / overlap get linked through the middle of the shared part),
         or {"box": {"centre": [x, y, z], "size": [w, h, d]}} for a single cell.
    files: the enemy files to load instead of the kinds' KIND_FILES (e.g. [0, 17, 18])
    copy_loads: load request types to bring from the added entries' source missions (default
         none: types 2 / 13 crashed together in EN1-EN5; [13] alone is being tested)
    persist: the new group stays gone once beaten (default: it respawns on every level
         entry). Beating it sets a bank-3 save flag (true = id 150, or give an id; free
         ids 97-157: use a different one per persistent group); the spawn node needs it off.
    cans: marker cans per mission, [{"kind": 4 (big green), "points": [[x, y, z], ...]} or
         {"kind": 4, "ring": {"centre": [x, y, z], "radius": r, "n": count}}] (ring at y + CAN_LIFT).
  Spec-level XBE patches (applied to a copy of the XBE):
    "akumu": {"hide_on_death": true, "radius": 400}: hide his body after the defeat (state 28);
         his leash (vanilla 200, a sphere around his record point).
    "xbe_patches": [{"va": "0xce2ba", "old": "<hex>", "new": "<hex>"}] (checked against "old").
"""
import glob
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from events import (ON, append, conditions_at, free_signals, grow_block, load_record, node, nodes, radio_node,  # noqa: E402
                    radio_text, rewards_at)
from mission_header import stage_of, MISSION_DIR, pairs  # noqa: E402
from test_iso import base_xbe, build_missions, mission_cli  # noqa: E402

LOADS, SPAWNS, GROUPS = 52, 76, 92
ENTRY, RECORD = 20, 28
# kind -> name (enemy file of the same number where there is one; enemies.md)
KINDS = {0: "Keikan (cops)", 1: "Hayashi", 2: "Patcar", 3: "Zako", 4: "Armed", 5: "Kigurumi",
         6: "Heli", 7: "Harrier", 8: "Tank", 9: "Benz", 10: "Fire", 11: "Arm", 12: "Robo",
         13: "Train", 15: "Noise Tank", 16: "Light", 17: "Barricade", 19: "Akumu",
         20: "LastStage", 21: "Tower", 22: "Switch", 23: "Manikin", 24: "kind 24 (Zako)",
         25: "kind 25 (Zako/Kigurumi)", 26: "kind 26 (cops)", 27: "kind 27 (cops)", 28: "kind 28 (cops)"}
SQUAD_KINDS = {0, 3, 4, 5, 14, 28}       # default parser 0xc07b0: record 0 = position, rotation, squad size
ONE_KINDS = {1, 2, 6, 7, 8, 9, 10, 11, 12}   # parsers 0xc0880 / 0xc08f0 / 0xc0980: 1 enemy, records = path
PROP_KINDS = {17, 20, 21, 23, 26}             # parser 0xc0a60: not counted as enemies (barricades, ...)
STAGE_BOUND = {13: "Train", 20: "LastStage", 27: "kind 27",   # one 4-byte zero record, no position:
               28: "kind 28 (A.KU.MU demons)"}
# tied to their own stage, hang / crash elsewhere (EN1c, EN5); kind 28 loads only with the cops' (EN4i) or + Akumu's file (EN4j) and
# then the demons die at once; with LastStage's file 20 it crashes (EN4g / EN4k)
SPAWN, REMOVE = 162, 164


def members(e):
    """How many enemies an entry adds to its group's beaten count (0xc0b30 parsers)."""
    if e["kind"] in SQUAD_KINDS:
        return min(5, e["records"][0][6]) if e["records"] else 0
    if e["kind"] in ONE_KINDS:
        return 1
    if e["kind"] in PROP_KINDS:
        return 0
    return e["count"]
DEFEAT = {10: "all of group gone", 13: "all of group beaten", 14: "every group beaten",
          15: "some of group not flagged", 30: "some of group fails c06a0"}


def entries(data):
    off, cnt = pairs(data)[SPAWNS]
    out = []
    for e in range(cnt):
        kind, mode, area, count, lo = struct.unpack_from("<5I", data, off + ENTRY * e)
        recs = []
        for i in range(count if kind in SQUAD_KINDS or kind in (15, 17, 21, 22, 23, 24, 25, 26) else 0):
            if lo + RECORD * (i + 1) <= len(data):
                v = struct.unpack_from("<3f3iI", data, lo + RECORD * i)
                recs.append(v)
        out.append({"index": e, "kind": kind, "mode": mode, "area": area, "count": count, "list": lo,
                    "records": recs})
    return out


def groups(data):
    off, cnt = pairs(data)[GROUPS]
    out = []
    for g in range(cnt):
        lo, n = struct.unpack_from("<2I", data, off + 8 * g)
        out.append(list(struct.unpack_from(f"<{n}I", data, lo)) if n else [])
    return out


def loads(data):
    off, cnt = pairs(data)[LOADS]
    return [struct.unpack_from("<2I", data, off + 32 * i)[1] for i in range(cnt)
            if struct.unpack_from("<I", data, off + 32 * i)[0] == 5]


def sig(lst):
    return " ".join(("+" if v & 0x80000 else "-") + hex(v & 0x7FFFF) for v in lst)


def show(m):
    data = open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
    print(f"mssn{m} (stage {stage_of(data)}); enemy files loaded: {loads(data)}")
    for e in entries(data):
        name = KINDS.get(e["kind"], f"kind {e['kind']}")
        line = f"  entry {e['index']}: {name}, mode {e['mode']}, {e['count']} record(s)"
        if e["kind"] in SQUAD_KINDS and e["records"]:
            r = e["records"][0]
            line += f": squad of {r[6]} at ({r[0]:.1f}, {r[1]:.1f}, {r[2]:.1f}) facing {r[4] * 360 / 65536:.0f}°"
        elif e["records"]:
            r = e["records"][0]
            line += f", first at ({r[0]:.1f}, {r[1]:.1f}, {r[2]:.1f}) flags {r[6]}"
        print(line)
    for g, members in enumerate(groups(data)):
        print(f"  group {g}: entries {members}")
    for n in nodes(data):
        t, a = n["type"], n["args"]
        if n["block"] in (372, 388) and t in (SPAWN, REMOVE):
            what = f"spawn group {a[0]}" if t == SPAWN else f"remove group {a[0]}"
            print(f"  node +{n['block']}/{n['index']}: {what}   in [{sig(n['A'])}] out [{sig(n['B'])}]")
        elif n["block"] == 380 and t in DEFEAT:
            print(f"  node +380/{n['index']}: condition {t} [{a[0]}, {a[1]}] {DEFEAT[t]} (group {a[1]})"
                  f"   in [{sig(n['A'])}] out [{sig(n['B'])}]")


def survey():
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn*.bin"))):
        data = open(f, "rb").read()
        es = entries(data)
        if not es:
            continue
        m = os.path.basename(f)[4:8]
        kinds = {}
        for e in es:
            n = KINDS.get(e["kind"], str(e["kind"])).split(" (")[0]
            size = e["count"] if e["kind"] in PROP_KINDS else members(e)
            kinds[n] = kinds.get(n, 0) + size
        defeats = sum(1 for n in nodes(data) if n["block"] == 380 and n["type"] in DEFEAT)
        print(f"{m} stage {stage_of(data):2d}: " + ", ".join(f"{k} {v}" for k, v in kinds.items())
              + f"; {len(groups(data))} groups, {defeats} defeat checks")


# kind -> enemy files (+52 load requests (5, n)) a mission needs for it (from vanilla missions)
# (the files loaded next to each kind in the vanilla missions: the old KIND_FILES, until FB2)
KIND_FILES_VANILLA = {0: [0, 17, 18], 1: [0, 1, 17, 18], 2: [2, 18], 3: [3, 18], 4: [0, 4, 17, 18],
                      5: [3, 5, 17, 18], 6: [6, 17, 18], 7: [7, 17, 18], 8: [0, 1, 8, 17, 18], 9: [9, 17, 18],
                      10: [10, 17, 18], 11: [11, 17, 18], 12: [1, 12, 17, 18], 13: [13, 18], 15: [15],
                      16: [0, 1, 16, 17, 18], 17: [17], 19: [0, 18, 19], 20: [0, 18, 19, 20], 21: [21],
                      22: [22], 23: [23], 24: [3, 18], 25: [3, 5, 18], 26: [0, 17, 18], 27: [0, 17, 18],
                      28: [0, 18, 19, 20]}
# the files each kind's code fetches (fn_25700(5, n) from its loader and class; enemies.md "Which enemy files each kind
# really fetches", 2026-11-30), + Effect 18 (33 KB) for every kind but the props; stage-bound kinds 20 / 27 / 28 keep
# their vanilla lists (never placed elsewhere). FB2 tests it (Armed / Hayashi without Keikan, no Barricad for bosses)
KIND_FILES = {0: [0, 18], 1: [1, 18], 2: [2, 18], 3: [3, 18], 4: [4, 18], 5: [5, 18], 6: [6, 18], 7: [7, 18],
              8: [8, 18], 9: [9, 18], 10: [10, 18], 11: [11, 18], 12: [12, 18], 13: [13, 18], 15: [15, 18],
              16: [16, 18], 17: [17], 19: [18, 19], 20: [0, 18, 19, 20], 21: [21], 22: [22], 23: [23],
              24: [3, 18], 25: [3, 5, 18], 26: [17, 18], 27: [0, 17, 18], 28: [0, 18, 19, 20]}
AREA = 48
RECORD_FIRE = 24   # (kind 10: x, y, z, the length to the next, n points, their offset; enemies.md)
SPAWNED_BASE = 0x810   # signal slots searched from here for the new groups' spawn-once signals


def yaw_units(deg):
    return int(round(deg * 65536 / 360)) & 0xFFFF if deg >= 0 else -int(round(-deg * 65536 / 360))


def load_requests(data):
    off, cnt = pairs(data)[LOADS]
    return [struct.unpack_from("<2I", data, off + 32 * i) for i in range(cnt)]


def add_loads(data, files):
    """Add load requests the mission lacks. files: enemy file numbers (type 5) or (type, n)
    pairs: 5 = Media/Enemy file, 9 = event (cutscene) e0nn; 13 (probably a sound bank: the
    enemy banks fit at n + 15 in the 57-name table 0x1ebe00, not all) and 2 (stage-relative?)
    are unclear: copying them between missions crashed (EN1-EN5)."""
    want = [f if isinstance(f, tuple) else (5, f) for f in files]
    have = set(load_requests(data))
    new, added = [], []
    for t, n in want:
        if (t, n) in have or (t, n) in added:
            continue
        new.append(load_record(data, t, n))
        added.append((t, n))
    if new:
        grow_block(data, LOADS, 32, new, at=0)
    return added


# record stride per kind, to move a whole copied entry (every record / path point's x, y, z)
STRIDE = {**{k: 28 for k in (0, 3, 4, 5, 14, 15, 17, 21, 22, 23, 24, 25, 26, 27, 28)},
          **{k: 24 for k in (6, 7, 8, 9, 10, 11)}, 16: 32, 12: 12, 19: 16}
COPY_LOADS = ()   # load request types an added entry brings from its source mission. Not 2 /
                  # 13: EN1-EN5 copied them and every one crashed ("there's a problem with the
                  # disc" = a file that doesn't exist: they're stage-relative or numbered
                  # differently); the enemy files (KIND_FILES) alone worked for the cops (FT1)


def record_span(src, lo):
    """Bytes from lo to the next structure the source mission's header or entries point at
    (path kinds' lists are longer than count x 28)."""
    refs = {off for off, _ in pairs(src).values()}
    for e in entries(src):
        refs |= {e["list"], e["area"]}
    return min([r for r in refs if r > lo] + [lo + 4096]) - lo


def set_group(data, g, members):
    off, cnt = pairs(data)[GROUPS]
    lo = append(data, struct.pack(f"<{len(members)}I", *members)) if members else 0
    struct.pack_into("<2I", data, off + 8 * g, lo, len(members))


def message_nodes(data, cond, text, after, extra_ins=()):
    """A one-time radio message when condition `cond` (84-byte record without lists) holds
    (and the signals `extra_ins` hold)."""
    show, done = free_signals(data, 2, start=0x880)
    a = append(data, struct.pack(f"<{1 + len(extra_ins)}I", done, *extra_ins))
    b = append(data, struct.pack("<2I", show | ON, done | ON))
    rec = bytearray(cond)
    struct.pack_into("<4I", rec, 0, a, 1 + len(extra_ins), b, 2)
    grow_block(data, 380, 84, [bytes(rec)], at=after)
    grow_block(data, 388, 84, [radio_node(data, show, radio_text(text))], at=rewards_at(data))


PERSIST_DEFAULT = 150   # bank-3 save flag ids 97-157 are unused by every mission (and the XBE tables)


def spawn_node(data, g, extra_ins=()):
    """Spawn group g once at level load: action 162 [g, 1] in -S -0x191 out +S in block
    +388 before the reward nodes (as the Noise Tank spawner, which worked: NT1b)."""
    s = free_signals(data, 1, start=SPAWNED_BASE)[0]
    grow_block(data, 388, 84, [node([s, 0x191, *extra_ins], [s | ON], SPAWN, [g, 1], data)], at=rewards_at(data))
    return s


NAV, NAV_SIZE, CELL, LINK, TRANSFORM = 84, 12, 44, 16, 64
SET_NAV = 160


def add_nav(data, src, k):
    """Copy +84 movement grid k of `src`: (cell count, cells, 4x4 transform); cell, 44 bytes:
    local box min / max, centre xyz, link count, link list, a float; link, 16 bytes: (cell
    index, portal point xyz). Adds load-list action 160 [new index] after the player spawn."""
    n, a, b = struct.unpack_from("<3I", src, pairs(src)[NAV][0] + NAV_SIZE * k)
    cells = bytearray(src[a:a + CELL * n])
    for i in range(n):
        cnt, lo = struct.unpack_from("<2i", cells, CELL * i + 36)
        struct.pack_into("<i", cells, CELL * i + 40, append(data, src[lo:lo + LINK * cnt]) if cnt else 0)
    rec = struct.pack("<3I", n, append(data, bytes(cells)), append(data, src[b:b + TRANSFORM]))
    idx = grow_block(data, NAV, NAV_SIZE, [rec])
    at = next((x["index"] + 1 for x in nodes(data) if x["block"] == 372 and x["type"] == 72), 0)
    grow_block(data, 372, 84, [node([], [], SET_NAV, [idx], data)], at=at)
    return idx, n


def build_nav(data, cells, switch=True):
    """A new +84 grid from axis-aligned world boxes (identity transform, as 0122 / 0251):
    each cell = (lo, hi, a point inside, links, 1.0); cells that touch or overlap (within
    5) are linked through the centre of the shared region, 30 above its floor. Switched
    on at load like a copied grid (a new +372 node; `switch` False: none, the caller turns the
    grid on itself: ch8_prep). Returns (index, cell count, link count)."""
    boxes = []
    for c in cells:
        if "box" in c or "centre" in c:
            b = c.get("box", c)
            (x, y, z), (w, h, d) = b["centre"], b["size"]
            boxes.append(((x - w / 2, y - 20, z - d / 2), (x + w / 2, y - 20 + h, z + d / 2)))
        else:
            boxes.append((tuple(c["lo"]), tuple(c["hi"])))
    links = {i: [] for i in range(len(boxes))}
    for i, (alo, ahi) in enumerate(boxes):
        for j, (blo, bhi) in enumerate(boxes):
            if i == j:
                continue
            lo = [max(alo[k], blo[k]) for k in range(3)]
            hi = [min(ahi[k], bhi[k]) for k in range(3)]
            if all(lo[k] <= hi[k] + 5 for k in range(3)):
                links[i].append((j, ((lo[0] + hi[0]) / 2, min(lo[1], hi[1]) + 30, (lo[2] + hi[2]) / 2)))
    recs = []
    for i, (lo, hi) in enumerate(boxes):
        inside = ((lo[0] + hi[0]) / 2, lo[1] + 30, (lo[2] + hi[2]) / 2)
        ll = append(data, b"".join(struct.pack("<i3f", j, *p) for j, p in links[i])) if links[i] else 0
        recs.append(struct.pack("<9f2if", *lo, *hi, *inside, len(links[i]), ll, 1.0))
    ident = struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    rec = struct.pack("<3I", len(boxes), append(data, b"".join(recs)), append(data, ident))
    idx = grow_block(data, NAV, NAV_SIZE, [rec])
    if switch:
        rec = node([], [], SET_NAV, [idx], data)
        at = next((x["index"] + 1 for x in nodes(data) if x["block"] == 372 and x["type"] == 72), 0)
        grow_block(data, 372, 84, [rec], at=at)
    return idx, len(boxes), sum(len(v) for v in links.values())


def set_size(buf, record, size):
    """The size (1-5) of the squad record at `record`."""
    struct.pack_into("<I", buf, record + 24, max(1, min(5, size)))


def edit_entries(m, data, edits):
    """"edit": the entries' size, position and facing."""
    es = entries(data)
    for ed in edits:
        e = es[ed["entry"]]
        lo = e["list"]
        if "size" in ed:
            if e["kind"] not in SQUAD_KINDS:
                raise ValueError(f"mssn{m} entry {ed['entry']} isn't a squad (kind {e['kind']})")
            set_size(data, lo, ed["size"])
        if "pos" in ed:
            struct.pack_into("<3f", data, lo, *ed["pos"])
        if "yaw" in ed:
            struct.pack_into("<i", data, lo + 16, yaw_units(ed["yaw"]))
        print(f"mssn{m}: entry {ed['entry']} edited {ed}")


def remove_entries(m, data, removed):
    """"remove": the entries out of every group."""
    gs = groups(data)
    for r in removed:
        for g, members in enumerate(gs):
            if r in members:
                members.remove(r)
                set_group(data, g, members)
                print(f"mssn{m}: entry {r} removed from group {g} (now {members})")


def shift_points(recs, stride, delta):
    """Every position (3 floats each `stride` bytes) moved by delta; NaN / huge = not a position."""
    for o in range(0, len(recs) - 11, stride):
        v = struct.unpack_from("<3f", recs, o)
        if all(abs(x) < 1e5 for x in v):
            struct.pack_into("<3f", recs, o, *(x + dx for x, dx in zip(v, delta)))


def copy_fire_points(data, src, recs, n, delta):
    """Fire: each 24-byte record's +0x10 / +0x14 = n points (12 bytes each) at a file offset, which the mission loader
    relocates (0x4dcb4); without its own copy it read the new file's bytes there (EN3 / EN6a: out of bounds). The points
    copied, moved with the records."""
    for o in range(0, RECORD_FIRE * n, RECORD_FIRE):
        k, p = struct.unpack_from("<2I", recs, o + 16)
        pts = bytearray(src[p:p + 12 * k])
        for j in range(k):
            v = struct.unpack_from("<3f", pts, 12 * j)
            struct.pack_into("<3f", pts, 12 * j, *(x + dx for x, dx in zip(v, delta)))
        struct.pack_into("<I", recs, o + 20, append(data, bytes(pts)) if k else 0)


def add_entry(m, data, ad):
    """One "add": a copy of another mission's entry. Returns (its index, its kind, the source mission's bytes)."""
    src = open(os.path.join(MISSION_DIR, f"mssn{int(ad['from']):04d}.bin"), "rb").read()
    se = entries(src)[ad["entry"]]
    if se["kind"] in STAGE_BOUND and not ad.get("force"):
        raise ValueError(f"mssn{ad['from']} entry {ad['entry']} is {STAGE_BOUND[se['kind']]}: "
                         "stage-bound, crashes outside its own stage (enemies.md); \"force\": true to try")
    squad = se["kind"] in SQUAD_KINDS
    n = 1 if squad else se["count"]
    recs = bytearray(src[se["list"]:se["list"] + (RECORD if squad else record_span(src, se["list"]))])
    delta = (0.0, 0.0, 0.0)
    if "pos" in ad and len(recs) >= 12:   # (the whole entry: every record / path point by the first one's offset)
        delta = [a - b for a, b in zip(ad["pos"], struct.unpack_from("<3f", recs, 0))]
        shift_points(recs, STRIDE.get(se["kind"]) or len(recs), delta)
    if "yaw" in ad:
        struct.pack_into("<i", recs, 16, yaw_units(ad["yaw"]))
    if "size" in ad and squad:
        set_size(recs, 0, ad["size"])
    if se["kind"] == 10:
        copy_fire_points(data, src, recs, n, delta)
    area = append(data, src[se["area"]:se["area"] + AREA]) if se["area"] else 0
    lo = append(data, bytes(recs))
    idx = grow_block(data, SPAWNS, ENTRY, [struct.pack("<5I", se["kind"], se["mode"], area, n, lo)])
    return idx, se["kind"], src


def add_entries(m, data, ms):
    """"add": the new entries, in their groups. Returns ({wave: its entries}, {wave: its radio message}, the kinds
    added, the sources' load requests to copy)."""
    waves, wave_msg, kinds, extra_loads = {}, {}, set(), []   # (new groups: "wave" label -> entries)
    for ad in ms.get("add", []):
        idx, kind, src = add_entry(m, data, ad)
        kinds.add(kind)
        extra_loads.extend(r for r in load_requests(src) if r[0] in ms.get("copy_loads", COPY_LOADS))
        g = ad.get("group", "new")
        if g == "new":
            w = ad.get("wave")
            waves.setdefault(w, []).append(idx)
            if ad.get("beaten_message"):
                wave_msg[w] = ad["beaten_message"]
        else:
            gs = groups(data)
            set_group(data, g, gs[g] + [idx])
        print(f"mssn{m}: added entry {idx} ({KINDS.get(kind, kind)}, from mssn{int(ad['from']):04d} "
              f"entry {ad['entry']}) to group {g}")
    if ms.get("beaten_message"):
        wave_msg.setdefault(None, ms["beaten_message"])
    return waves, wave_msg, kinds, extra_loads


def add_wave(m, data, members, message, persist):
    """A new group of the entries `members`, spawned at load; message: a radio once it's beaten; persist (True or a
    bank-3 flag id): it stays gone once beaten."""
    g = grow_block(data, GROUPS, 8, [struct.pack("<2I", append(data, struct.pack(
        f"<{len(members)}I", *members)), len(members))])
    flag = None
    if persist:
        flag = (PERSIST_DEFAULT if persist is True else int(persist)) * 8 + 3
    s = spawn_node(data, g, [flag] if flag else [])
    print(f"mssn{m}: new group {g} = entries {members}, spawned at load (signal {s:#x})")
    if message:
        message_nodes(data, node([], [], 13, [0, g], data), message, conditions_at(data), [flag] if flag else [])
        print(f"mssn{m}: radio message \"{message}\" when group {g} is beaten")
    if flag:   # (after the message condition, so the message still shows the first time)
        grow_block(data, 380, 84, [node([flag], [flag | ON], 13, [0, g], data)], at=conditions_at(data) + (1 if message else 0))
        print(f"mssn{m}: group {g} stays gone once beaten (bank-3 save flag {flag >> 3} = signal {flag:#x})")


def set_nav(m, data, nv):
    """"nav": a movement grid, new ("cells" / "box") or another mission's ("from", "entry")."""
    if "cells" in nv or "box" in nv:
        idx, n, nl = build_nav(data, nv.get("cells") or [nv["box"]])
        print(f"mssn{m}: new movement grid {idx} ({n} cells, {nl} links) switched on at load")
        return
    src = open(os.path.join(MISSION_DIR, f"mssn{int(nv['from']):04d}.bin"), "rb").read()
    idx, n = add_nav(data, src, nv.get("entry", 0))
    print(f"mssn{m}: movement grid {idx} ({n} cells, from mssn{int(nv['from']):04d}) switched on at load")


def marker_cans(m, data, cs):
    """"cans": {"kind": 4, "points": [...]} or {"ring": {centre, radius, n}}."""
    import math
    from items import CAN_LIFT, add_cans
    pts = [tuple(p) for p in cs.get("points", [])]
    if "ring" in cs:
        r = cs["ring"]
        cx, cy, cz = r["centre"]
        pts += [(cx + r["radius"] * math.cos(2 * math.pi * i / r["n"]), cy + CAN_LIFT,
                 cz + r["radius"] * math.sin(2 * math.pi * i / r["n"])) for i in range(r["n"])]
    add_cans(data, pts, cs.get("kind", 4))
    print(f"mssn{m}: {len(pts)} cans of kind {cs.get('kind', 4)} added")


def edit_mission(m, ms, data):
    """The fight edits ms (see the usage) in mission m's bytes, in place."""
    edit_entries(m, data, ms.get("edit", []))
    remove_entries(m, data, ms.get("remove", []))
    waves, wave_msg, kinds, extra_loads = add_entries(m, data, ms)
    for w, members in waves.items():   # (each wave its own group, spawn node and message; persist: the default wave)
        add_wave(m, data, members, wave_msg.get(w), ms.get("persist") if w is None else None)
    if ms.get("nav"):
        set_nav(m, data, ms["nav"])
    for cs in ms.get("cans") or []:
        marker_cans(m, data, cs)
    for o, v in (ms.get("header") or {}).items():   # {"+32": 2}: raw u32 header words (EN6e)
        struct.pack_into("<I", data, int(str(o).lstrip("+")), int(v))
        print(f"mssn{m}: header {o} = {v}")
    files = sorted(ms.get("files") or {f for k in kinds for f in KIND_FILES.get(k, [])}) + extra_loads
    added = add_loads(data, files)
    if added:
        print(f"mssn{m}: enemy files added: {added}")


AKUMU_HIDE = (0xce2ba, "8188a40000002020" + "0000", "8188a40000002020" + "0002")   # state 28: +0xa4 |= 0x2020 -> 0x2002020
AKUMU_LEASH_CMP = 0xce835   # fcomp [0x1ca598] (200.0, shared): the distance from home (actor +0x80) is compared with
AKUMU_LEASH_PUSH = 0xce861  # push 200.0: ... and the position is clamped to home + this * direction (enemies.md)


def xbe_patches(spec):
    """[(va, old bytes, new bytes)] from the spec's "xbe_patches" ([{"va", "old", "new"}], hex) and "akumu"
    ({"hide_on_death": true, "radius": 400}: his leash, vanilla 200, a sphere around his record point)."""
    out = [(int(str(p["va"]), 16), bytes.fromhex(p["old"]), bytes.fromhex(p["new"]))
           for p in spec.get("xbe_patches", [])]
    ak = spec.get("akumu") or {}
    if ak.get("hide_on_death"):
        va, o, n = AKUMU_HIDE
        out.append((va, bytes.fromhex(o), bytes.fromhex(n)))
    if ak.get("radius"):
        # the compare reads the push's own immediate, so one value sets both
        out.append((AKUMU_LEASH_CMP, bytes.fromhex("d81d98a51c00"),
                    b"\xd8\x1d" + struct.pack("<I", AKUMU_LEASH_PUSH + 1)))
        out.append((AKUMU_LEASH_PUSH, bytes.fromhex("6800004843"), b"\x68" + struct.pack("<f", float(ak["radius"]))))
    return out


def patch_xbe(src, patches, dst):
    from xbe import Xbe
    x = Xbe(src)
    data = bytearray(open(src, "rb").read())
    for va, old, new in patches:
        o = x.va2off(va)
        if data[o:o + len(old)] != old:
            raise SystemExit(f"xbe patch at {va:#x}: expected {old.hex()}, found {data[o:o + len(old)].hex()}")
        data[o:o + len(new)] = new
        print(f"xbe {va:#x}: {old.hex()} -> {new.hex()}")
    open(dst, "wb").write(data)
    return dst


def spec_xbe(spec, out_dir):
    """The XBE of a spec with code patches (else None: the plain one)."""
    patches = xbe_patches(spec)
    if not patches:
        return None
    return patch_xbe(base_xbe(spec.get("quicksave", True)), patches, os.path.join(out_dir, "default.xbe"))


def build(spec_path):
    build_missions(spec_path, edit_mission, spec_xbe)


def main(argv):
    mission_cli(argv, __doc__, build, show, survey)


if __name__ == "__main__":
    main(sys.argv)
