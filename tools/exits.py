#!/usr/bin/env python3
"""Level exits / transitions (mission header +404, 68-byte records; docs/mission_header.md).

Record: i32 type, i32 mission, i32 entry point, 14 x 0.
  * 252: go to level `mission` % 100 of the current chapter (e.g. 610 from Chapter 6 =
    mssn0610; docs/exits.md) at its start point `entry` (header +60
    of that mission): a level exit, taken by end node 230 [k] (k = record index);
  * 251: (own mission, -1): the next chapter, taken by every chapter-end node 229
    (args[3] = k);
  * 254: (0, 0), meaning unknown.

Usage:
  exits.py <mission>        e.g. exits.py 0620: its exit records and the end nodes using them
  exits.py stats            record types over all missions
  exits.py chain            every mission: exit -> target, the end node, the signal and the zone
  exits.py build <spec.json> [--force]
      {"name": "EX2",
       "exits": [{"mission": "0620", "index": 0, "to": "3011", "entry": 0}],
       "new_exits": [{"mission": "0620", "gate": {"player": [x, y, z, a]}, "to": "0655",
                      "arrive": {"player": [x, y, z, a]}}]}
      exits: repoint exit `index` of `mission` to mission `to` at
        its start point `entry`, or at a new start point "arrive" (a QS reading) added
        to `to`; "type": 252 (default, plain) or 253 (loading screen + progress call);
        "label": "Hikage" relabels the guide arrow(s) pointing at that exit (+196 areas
        whose target is within 400 of the exit's zone; names as layout "guides");
        **Only the last two digits of `to` count** (the level): the game keeps the current
        chapter (EX2: 0310 from 0620 loaded 0610; Test Run 3012 loaded the missing 0612 and
        froze). `to` must be in the same chapter; --force builds anyway, and
        "patch": ["cross_chapter"] (a **code patch**, tools/xbe_patch.py) makes exits
        with a full mission number load that chapter.
      new_exits: a new exit through a new gate zone (QS reading facing the way you pass
        it, wall to wall; "width" to narrow). A mission has at most 20 zones.
      mark: [{"mission": "0210", "index": 0}]: make an exit easy to find: guide arrows
        (+196, no label) pointing at its zone from anywhere in the level except in and
        next to the level's own arrow areas (overlapping areas keep the first arrow
        shown: EX3), and a grid of yellow cans on the zone's face (every "spacing", 30).
        Several marks in one mission: each spot points at the nearest marked exit.
      open: [{"mission": "0310", "index": 0}]: open a closed entrance: its node 74
        (auto-skate back = the bounce) stops switching the exit's signal off, so the
        exit fires (as in the chapters where it's open); an end 230 that also needs the
        signal off (Skyscraper Ch6 / 7 / 9 Tokyo Line) loses that input.
      move_zone: [{"mission": "0310", "index": 0, "gate": {"player": [x, y, z, angle], "width": 200}}]:
        move exit 0's zone to a new gate (experiment: does a closed entrance's bounce
        follow its zone? to-do 23).
      debug: [{"mission": "0230", "index": 4}]: to-do 24 diagnostic, a one-time radio
        ("text", default "EXIT ZONE HIT") when the exit's zone signal comes on.
      unblock: [{"mission": "0310", "kind": 15}]: move the header +236 gate point(s) of that
        kind 100000 down (experiment: are these the closed-entrance push-backs? to-do 23).
      Builds an ISO (QS XBE unless "quicksave": false) and copies it to the share.
"""
import glob
import os
import struct
import sys
from collections import Counter

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from events import ON, enable_new_zones, free_signals, grow_block, node, nodes, write_list  # noqa: E402
from mission_header import MISSION_DIR  # noqa: E402
from test_iso import base_xbe, pack_missions, write_missions  # noqa: E402

EXITS, SIZE = 404, 68


def loaded_mission(source, to):
    """The mission an exit of `source` to `to` really loads: the exit code (0x53fb0 ->
    [mission+0x54]) only replaces the level; 0x53a42 loads (chapter [mission+0x4c],
    level), and the file name keeps the last two digits of each (0x30530)."""
    return f"{int(source) // 100 % 100:02d}{int(to) % 100:02d}"


def exits(data):
    off, cnt = struct.unpack_from("<2I", data, EXITS)
    return [struct.unpack_from("<3i", data, off + SIZE * k) for k in range(cnt)]


def triggers(data):
    """{exit index: [(signal, [zone indices that set it], end node index)]}"""
    from mission_extras import zones
    ns = nodes(data)
    zs = zones(data)
    out = {}
    for n in ns:
        if n["block"] != 396 or n["type"] not in (229, 230):
            continue
        k = n["args"][3] if n["type"] == 229 else n["args"][0]
        sigs = [v & 0x7FFFF for v in n["A"] if v & 0x80000]
        src = []
        for s in sigs:
            for c in ns:
                if c["block"] == 380 and c["type"] == 1 and (s | 0x80000) in c["B"]:
                    z = c["args"][2]
                    if 0 <= z < len(zs):
                        q = zs[z][1]
                        mid = tuple(sum(p[j] for p in q) / 4 for j in range(3))
                        src.append(f"zone {z} at ({mid[0]:.0f}, {mid[1]:.0f}, {mid[2]:.0f})")
        out.setdefault(k, []).append((n["type"], sigs, src))
    return out


def exit_zones(data, k):
    """Zone indices whose condition 1 feeds an end node (229 / 230) taking exit k."""
    ns = nodes(data)
    sigs = {v & 0x7FFFF for n in ns if n["block"] == 396 and
            ((n["type"] == 230 and n["args"][0] == k) or (n["type"] == 229 and n["args"][3] == k))
            for v in n["A"] if v & 0x80000}
    return [c["args"][2] for c in ns if c["block"] == 380 and c["type"] == 1 and
            any((s | 0x80000) in c["B"] for s in sigs)]


def box_bounds(b):
    """Axis-aligned (lo, hi) of a read_box() box (any yaw): the 8 corners where its planes meet."""
    import itertools
    P, N = b["points"], b["normals"]
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    pts = []
    for planes in itertools.product((0, 3), (1, 4), (2, 5)):
        m = [N[t] for t in planes]
        r = [sum(a * c for a, c in zip(N[t], P[t])) for t in planes]
        dm = det(m)
        if abs(dm) > 1e-9:
            pts.append([det([[r[i] if j == c else m[i][j] for j in range(3)] for i in range(3)]) / dm
                        for c in range(3)])
    return [min(p[c] for p in pts) for c in range(3)], [max(p[c] for p in pts) for c in range(3)]


def mark_exits(data, ks, spacing=30, cell=500, margin=30, pad=1500):
    """Make exits ks easy to find: a grid of yellow cans on each zone's face, and guide
    arrows pointing at the nearest marked zone from anywhere in the level.

    The game only swaps the arrow when the player leaves every guide area
    (0x80db2: [player+0x398] = shown; it is set again only after the tracker reports
    "outside"), so the arrow areas must not overlap the level's own (vanilla exits) or
    each other: the level (its zones and guide areas + pad) is cut along every existing
    guide area's edges + margin (30: a gap of ~10 frames at boost speed; EX3b's 500-cells
    left gaps up to ~580, too large), the cells inside an area + margin are left out, the
    others point at the nearest marked zone (with several, the cuts also run every
    `cell` and a cell next to one pointing elsewhere is left out, so you leave one area
    before entering the next), and each row's runs of cells become one area. Returns [(k, zone, centre, cans)], areas added."""
    import math
    from items import add_cans
    from mission_extras import zones
    from routes import add_guides, guides
    zs = zones(data)
    targets, out = [], []
    for k in ks:
        for z in exit_zones(data, k):
            q = zs[z][1]
            mid = [sum(p[j] for p in q) / 4 for j in range(3)]
            nu = max(1, int(math.dist(q[0], q[1]) // spacing))
            nv = max(1, int(math.dist(q[1], q[2]) // spacing))
            pts = []
            for i in range(nu + 1):
                for j in range(nv + 1):
                    u, v = i / nu, j / nv
                    top = [q[0][c] + (q[1][c] - q[0][c]) * u for c in range(3)]
                    bot = [q[3][c] + (q[2][c] - q[3][c]) * u for c in range(3)]
                    pts.append(tuple(bot[c] + (top[c] - bot[c]) * v for c in range(3)))
            add_cans(data, pts, "yellow")
            targets.append(mid)
            out.append((k, z, mid, len(pts)))
    taken = [box_bounds(b) for _, b, _, _ in guides(data)]
    xs = [p[0] for _, q in zs for p in q] + [v for lo, hi in taken for v in (lo[0], hi[0])]
    zz = [p[2] for _, q in zs for p in q] + [v for lo, hi in taken for v in (lo[2], hi[2])]
    ys = [p[1] for _, q in zs for p in q]
    x0, x1, z0, z1 = min(xs) - pad, max(xs) + pad, min(zz) - pad, max(zz) + pad
    yc, h = (min(ys) + max(ys)) / 2, max(ys) - min(ys) + 8000
    # the cuts: every taken area's edges (+ margin), and with several targets a line
    # every `cell` so the nearest-target regions can be told apart
    def cuts(lo_, hi_, edges):
        c = {lo_, hi_} | {v for v in edges if lo_ < v < hi_}
        if len(targets) > 1:
            c |= {lo_ + cell * k for k in range(1, int((hi_ - lo_) // cell) + 1) if lo_ + cell * k < hi_}
        return sorted(c)
    cx_ = cuts(x0, x1, [v for lo, hi in taken for v in (lo[0] - margin, hi[0] + margin)])
    cz_ = cuts(z0, z1, [v for lo, hi in taken for v in (lo[2] - margin, hi[2] + margin)])
    nx, nz = len(cx_) - 1, len(cz_) - 1

    def owner(i, j):
        mx, mz = (cx_[i] + cx_[i + 1]) / 2, (cz_[j] + cz_[j + 1]) / 2
        if any(lo[0] - margin < mx < hi[0] + margin and lo[2] - margin < mz < hi[2] + margin for lo, hi in taken):
            return None
        return min(range(len(targets)), key=lambda t: math.dist((mx, mz), (targets[t][0], targets[t][2])))
    own = [[owner(i, j) for j in range(nz)] for i in range(nx)]

    def kept(i, j):
        o = own[i][j]
        return o is not None and all(own[a][b] in (o, None) for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1)
                                     if 0 <= a < nx and 0 <= b < nz)
    specs = []
    for j in range(nz):
        i = 0
        while i < nx:
            if not kept(i, j):
                i += 1
                continue
            s0 = i
            while i < nx and kept(i, j) and own[i][j] == own[s0][j]:
                i += 1
            specs.append({"box": {"lo": [cx_[s0], yc - h / 2, cz_[j]], "hi": [cx_[i], yc + h / 2, cz_[j + 1]]},
                          "target": targets[own[s0][j]], "label": "blank"})
    if specs:
        add_guides(data, specs)
    return out, len(specs)


GATES, GATE_SIZE = 236, 16   # (kind, x, y, z): one point per level exit, kind = a connection id


def gate_points(data):
    off, cnt = struct.unpack_from("<2I", data, GATES)
    return [(struct.unpack_from("<i", data, off + GATE_SIZE * k)[0],
             struct.unpack_from("<3f", data, off + GATE_SIZE * k + 4)) for k in range(cnt)]


def move_gate_points(data, kind, dy=-100000.0):
    off, cnt = struct.unpack_from("<2I", data, GATES)
    moved = []
    for k, (kd, (x, y, z)) in enumerate(gate_points(data)):
        if kd == kind:
            struct.pack_into("<f", data, off + GATE_SIZE * k + 8, y + dy)
            moved.append((k, (round(x), round(y), round(z))))
    return moved


def relabel_guides(data, k, label):
    """Set the label of the guide arrows that point at exit k's zone(s). Returns their count."""
    import math
    from mission_extras import zones
    from routes import guide_kind, guides
    zs = zones(data)
    mids = [[sum(p[j] for p in zs[z][1]) / 4 for j in range(3)] for z in exit_zones(data, k)]
    kind = guide_kind({"label": label})
    n = 0
    for off, _, target, _ in guides(data):
        if any(math.dist((target[0], target[2]), (m[0], m[2])) < 400 for m in mids):
            struct.pack_into("<I", data, off + 144 + 12, kind)
            n += 1
    return n


def start_points(data):
    off, cnt = struct.unpack_from("<2I", data, 60)
    return [struct.unpack_from("<2i3fii", data, off + 44 * k) for k in range(cnt)]


def chain(data):
    lines = []
    tr = triggers(data)
    for k, (t, m, e) in enumerate(exits(data)):
        what = {252: f"go to mssn{m:04d} start point {e}", 251: f"next chapter (mssn{m:04d})",
                253: f"go to mssn{m:04d} start point {e} (loading screen, saves progress)",
                254: "leave the mission (menu?)", 255: "save / ending", 257: "back to the previous mission"
                }.get(t, f"type {t} ({m}, {e})")
        if t in (252, 253):
            try:
                sp = start_points(open(os.path.join(MISSION_DIR, f"mssn{m:04d}.bin"), "rb").read())[e]
                what += f" = ({sp[2]:.0f}, {sp[3]:.0f}, {sp[4]:.0f})" if sp[0] != 1 else " (camera-only point)"
            except (OSError, IndexError):
                what += " (target start point missing!)"
        how = "; ".join(f"end {ty} on {' '.join(hex(s) for s in sg)}" + (f" <- {', '.join(src)}" if src else "")
                        for ty, sg, src in tr.get(k, [])) or "no end node"
        lines.append(f"exit {k}: {what}   <- {how}")
    return lines


def chain_all():
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn*.bin"))):
        data = open(f, "rb").read()
        ls = chain(data)
        if ls:
            print(os.path.basename(f)[4:8])
            for line in ls:
                print("  " + line)


START_DIR, START_SIZE = 60, 44


def add_start_point(data, x, y, z, deg, walk=None):
    """Append a start point to header +60 (kind 0: position + facing; with `walk` kind 2: arriving there skates you
    in to that point, as the vanilla door arrivals); returns its index."""
    a = int(round(deg * 65536 / 360))
    rec = struct.pack("<2i3fii4f", 2 if walk else 0, 0, x, y, z, 0, a, 0, *(walk or (0, 0, 0)))
    return grow_block(data, START_DIR, START_SIZE, [rec])


def add_exit_gate(data, stage, gate, record):
    """A new level exit: a gate zone (from a QS reading, wall to wall, crossed facing its
    angle), its enable node (type 92), condition 1 [0, 1, zone] -> +S, end 230 [k] on +S,
    exit record k. Returns (zone, k, S)."""
    from level_doc import stage_file
    from mission_extras import ZONE_DIR, ZONE_SIZE, zones
    from tagmove import Collision
    from testruns import checkpoint_from_spec
    if len(zones(data)) >= 20:
        raise ValueError("this mission already has 20 event zones (the game's limit)")
    q, _, _ = checkpoint_from_spec(gate, Collision(stage_file(stage)))
    z = grow_block(data, ZONE_DIR, ZONE_SIZE, [struct.pack("<12f", *[v for c in q for v in c])])
    k = grow_block(data, EXITS, SIZE, [record])
    s = free_signals(data, 1, start=0x8a0)[0]
    cond = node([], [s | ON], 1, [0, 1, z], data)
    last = max((n["index"] for n in nodes(data) if n["block"] == 380 and n["type"] == 1), default=-1)
    grow_block(data, 380, 84, [cond], at=last + 1)
    end = node([s | ON], [], 230, [k], data)
    grow_block(data, 396, 84, [end])
    enable_new_zones(data)
    return z, k, s


def closed_entrance_nodes(data, k):
    """The node-74 "push-backs" on exit k: action 74 [0, start] nodes driven by the exit
    zone's signal that also switch that signal off (outputs). A closed entrance (EX3,
    GATE2b): crossing the zone runs 74 (auto-skate to the start point's walk-to point =
    the bounce) and clears the signal before end 230 (blocks run 372, 380, 388, 396), so
    the exit never fires. Open exits (Shibuya Ch4) have the same 74 without outputs."""
    zs = set(exit_zones(data, k))
    sigs = {x & 0x7FFFF for n in nodes(data) if n["block"] == 380 and n["type"] == 1 and n["args"][2] in zs
            for x in n["B"]}
    return [n for n in nodes(data) if n["block"] == 388 and n["type"] == 74 and n["B"]
            and any((x & 0x7FFFF) in sigs for x in n["A"]) and all((x & 0x7FFFF) in sigs for x in n["B"])]


def open_entrance(data, k):
    """Remove the push-back on exit k (its node 74 keeps the auto-skate point but no
    longer cancels the exit). Skyscraper Ch6 / 7 / 9's Tokyo Line exit has a second lock:
    its end 230 needs the signal on *and* off (inputs +0x18, -0x18; Ch8's has only +0x18),
    so it never fires and the auto-skate repeats (GATE3 soft-lock); the "off" input of an
    exit signal is dropped too. Returns the nodes changed."""
    ns = closed_entrance_nodes(data, k)
    sigs = {x & 0x7FFFF for n in ns for x in n["B"]}
    for n in ns:
        struct.pack_into("<I", data, n["offset"] + 12, 0)
    for n in nodes(data):
        if n["block"] == 396 and n["type"] == 230 and n["args"][0] == k:
            keep = [x for x in n["A"] if x & 0x80000 or x not in sigs]
            if len(keep) < len(n["A"]):
                write_list(data, n, "A", keep)
                ns.append(n)
    return ns


def debug_exit(data, k, text):
    """To-do 24 diagnostic: a one-time radio message when exit k's zone signal comes on
    (an AND node on the signal, right after the zone's own node). On a working exit the
    mission ends that frame; on a miss, the message = the zone counted but the exit
    didn't fire, no message = the zone wasn't detected."""
    from fights import message_nodes
    ns = nodes(data)
    sigs = sorted({v & 0x7FFFF for n in ns if n["block"] == 396 and n["type"] == 230 and n["args"][0] == k
                   for v in n["A"] if v & ON})
    zone_nodes = [n for n in ns if n["block"] == 380 and n["type"] == 1 and any((x & 0x7FFFF) in sigs for x in n["B"])]
    if not zone_nodes:
        sys.exit(f"exit {k}: no zone feeds it")
    cond = bytearray(84)
    struct.pack_into("<i", cond, 16, 32)   # condition 32: AND (true while the inputs hold)
    message_nodes(data, bytes(cond), text, zone_nodes[0]["index"] + 1, extra_ins=[s | ON for s in sigs])
    return sigs


def move_exit_zone(data, stage, k, gate):
    """Put exit k's (first) zone somewhere else: a new gate quad from a QS reading (as
    new_exits). Experiment for to-do 23: does the closed-entrance bounce follow the zone?"""
    from level_doc import stage_file
    from mission_extras import ZONE_DIR, zones
    from tagmove import Collision
    from testruns import checkpoint_from_spec
    from mission_header import pairs
    z = exit_zones(data, k)[0]
    q, _, _ = checkpoint_from_spec(gate, Collision(stage_file(stage)))
    off, _ = pairs(data)[ZONE_DIR]
    from mission_extras import ZONE_SIZE
    struct.pack_into("<12f", data, off + ZONE_SIZE * z, *[v for c in q for v in c])
    return z, q


def build(spec_path, force=False):
    import json
    from mission_header import stage_of
    root = os.path.dirname(TOOLS)
    spec = json.load(open(spec_path))
    name = spec["name"]
    out_dir = os.path.join(root, "out", "layouts", name)
    os.makedirs(out_dir, exist_ok=True)
    files = {}

    def load(m):
        m = f"{int(m):04d}"
        if m not in files:
            files[m] = bytearray(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        return m, files[m]

    patches = spec.get("patch", [])

    def target(ex, src):
        real = loaded_mission(src, ex["to"])
        if "cross_chapter" in patches and int(ex["to"]) >= 100:
            real = f"{int(ex['to']):04d}"
        if real != f"{int(ex['to']):04d}":
            msg = (f"mssn{src} -> {int(ex['to']):04d}: an exit keeps the chapter, so the game would load "
                   f"mssn{real}" + ("" if os.path.exists(os.path.join(MISSION_DIR, f"mssn{real}.bin"))
                                     else " (doesn't exist: black-screen freeze)"))
            if not force:
                sys.exit(msg + "; use a mission of the same chapter (or --force)")
            print("warning: " + msg)
        to, tdata = load(ex["to"])
        if "arrive" in ex:
            x, y, z, a = ex["arrive"]["player"][:4]
            entry = add_start_point(tdata, x, y, z, a)
            print(f"mssn{to}: new start point {entry} at ({x}, {y}, {z}) facing {a}")
        else:
            entry = ex.get("entry", 0)
            if not 0 <= entry < struct.unpack_from("<I", tdata, 64)[0]:
                sys.exit(f"mssn{to} has no start point {entry}")
        return struct.pack("<3i14i", ex.get("type", 252), int(to), entry, *([0] * 14))

    for ex in spec.get("exits", []):
        m, d = load(ex["mission"])
        off, cnt = struct.unpack_from("<2I", d, EXITS)
        k = ex["index"]
        if not 0 <= k < cnt:
            sys.exit(f"mssn{m} has {cnt} exits, no exit {k}")
        old = struct.unpack_from("<3i", d, off + SIZE * k)
        rec = target(ex, m)
        d[off + SIZE * k:off + SIZE * (k + 1)] = rec
        print(f"mssn{m} exit {k}: {old} -> {struct.unpack_from('<3i', rec)}")
        if "label" in ex:
            n = relabel_guides(d, k, ex["label"])
            print(f"mssn{m} exit {k}: {n} guide arrow(s) relabelled {ex['label']!r}" if n else
                  f"warning: mssn{m} exit {k}: no guide arrow points at it")
    for ex in spec.get("new_exits", []):
        m, d = load(ex["mission"])
        rec = target(ex, m)
        z, k, s = add_exit_gate(d, stage_of(d), ex["gate"], rec)
        print(f"mssn{m}: new exit {k} -> {struct.unpack_from('<3i', rec)} through new zone {z} (signal {s:#x})")
    for op in spec.get("open", []):
        m, d = load(op["mission"])
        ns = open_entrance(d, op["index"])
        if not ns:
            sys.exit(f"mssn{m} exit {op['index']}: no push-back node (not a closed entrance)")
        ends = [n for n in ns if n["type"] == 230]
        print(f"mssn{m} exit {op['index']}: opened (node 74 {[n['args'][:2] for n in ns if n['type'] == 74]} no longer cancels it"
              + (", end 230's 'signal off' input dropped)" if ends else ")"))
    for mz in spec.get("move_zone", []):
        m, d = load(mz["mission"])
        z, q = move_exit_zone(d, stage_of(d), mz["index"], mz["gate"])
        print(f"mssn{m} exit {mz['index']}: zone {z} moved to " + ", ".join(f"({c[0]:.0f}, {c[1]:.0f}, {c[2]:.0f})" for c in q))
    for ub in spec.get("unblock", []):
        m, d = load(ub["mission"])
        moved = move_gate_points(d, ub["kind"])
        if not moved:
            sys.exit(f"mssn{m} has no +236 gate point of kind {ub['kind']}: {gate_points(d)}")
        print(f"mssn{m}: gate point(s) kind {ub['kind']} moved away: {moved}")
    for dbg in spec.get("debug", []):
        m, d = load(dbg["mission"])
        n = debug_exit(d, dbg["index"], dbg.get("text", "EXIT ZONE HIT"))
        print(f"mssn{m} exit {dbg['index']}: radio on its signal(s) {[hex(x) for x in n]}")
    marks = {}
    for mk in spec.get("mark", []):
        marks.setdefault(mk["mission"], []).append(mk)
    for m, mks in marks.items():
        m, d = load(m)
        zs, areas = mark_exits(d, [mk["index"] for mk in mks], mks[0].get("spacing", 30))
        for k, z, mid, n in zs:
            print(f"mssn{m} exit {k}: {n} cans at zone {z} ({mid[0]:.0f}, {mid[1]:.0f}, {mid[2]:.0f})")
        print(f"mssn{m}: {areas} guide areas (arrows to the marked exits, clear of the level's own)")
    make_iso(name, spec, files, out_dir, force)


def make_iso(name, spec, files, out_dir, force=False):
    """Write the edited missions, check them, patch the XBE (spec "patch"; spec "xbe", else
    the QS XBE unless spec "quicksave" is false; the main-menu label = spec "label" or the
    name, on both XBEs), build out/JSRF_<name>.xiso.iso and copy it to the share."""
    patches = list(spec.get("patch", []))
    if not spec.get("quicksave", True) and not spec.get("xbe") and not spec.get("intro") and "skip_intro" not in patches:
        patches.append("skip_intro")   # the QS XBE skips the boot logos; do the same on the plain one
    if not spec.get("quicksave", True) and not spec.get("xbe") and spec.get("cutscenes") != "vanilla" \
            and "skip_cutscenes" not in patches:
        patches.append("skip_cutscenes")   # as the QS XBE: every cutscene skippable with A
    if not spec.get("quicksave", True) and not spec.get("xbe") and "kill_combo" not in patches:
        patches.append("kill_combo")   # as the QS XBE: LT + Back = back to the main menu
    if files:
        write_missions(out_dir, dict(sorted(files.items())), force)
    qs = spec.get("quicksave", True)
    xbe = spec.get("xbe") or base_xbe(qs)
    label = spec.get("label", name)   # the ISO name on the main menu (both XBEs)
    if not qs and label and not spec.get("xbe"):
        patches.append(("menu_label", label))
    if patches:
        from xbe_patch import patch_file
        xbe = patch_file(xbe, os.path.join(out_dir, "default.xbe"), patches)
        print(f"code patch: {', '.join(p if isinstance(p, str) else p[0] for p in patches)} (default.xbe)")
    if qs and label:
        from menu_label import label_xbe
        lab = os.path.join(out_dir, "default_label.xbe")
        open(lab, "wb").write(label_xbe(open(xbe, "rb").read(), label))
        xbe = lab
    pack_missions(name, out_dir, sorted(files), qs, xbe,
                  [f"{iso_path}={local}" for iso_path, local in spec.get("extra_files", {}).items()])


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2], "--force" in argv)
    if len(argv) != 2:
        sys.exit(__doc__)
    if argv[1] == "stats":
        c = Counter()
        for f in glob.glob(os.path.join(MISSION_DIR, "mssn*.bin")):
            c.update(t for t, _, _ in exits(open(f, "rb").read()))
        print(dict(sorted(c.items())))
        return
    if argv[1] == "chain":
        return chain_all()
    data = open(os.path.join(MISSION_DIR, f"mssn{int(argv[1]):04d}.bin"), "rb").read()
    for line in chain(data):
        print(line)
    return
    users = {}
    for n in nodes(data):
        if n["block"] == 396 and n["type"] in (229, 230):
            k = n["args"][3] if n["type"] == 229 else n["args"][0]
            users.setdefault(k, []).append(f"end {n['type']} (in {', '.join(hex(v) for v in n['A'])})")
    for k, (t, m, e) in enumerate(exits(data)):
        what = {252: f"go to mssn{m:04d} start point {e}", 251: f"next chapter (mssn{m:04d})"}.get(t, f"type {t} ({m}, {e})")
        print(f"exit {k}: {what}   <- {'; '.join(users.get(k, ['unused']))}")


if __name__ == "__main__":
    main(sys.argv)
