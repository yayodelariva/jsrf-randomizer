#!/usr/bin/env python3
"""Story tag battles (Taggers Tag) moved to another level (docs/rivals.md, "Tag battles").

A host file = a mission of the host level that has AI routes (a race, a Jet Flag or a VS file),
turned into the battle:
* header +32 = the battle's (6: the story tag battle mode), and +4 / +8 / +12 too (+4 = game slot
  0x19e, each character's HUD / feature mask (fn_4c960 → fn_106b90); +8 = the global HUD mask
  (object 0x1163, fn_feb30); +12 unknown): a race's (+4 0x00820000, +8 0x40000000 more) gave TB1
  a blue timer stuck at 0 and no 3-2-1 (user). +0 (the stage file, Stg<hi><lo>: loader request
  type 3) stays the host's; the host's AI routes: node behaviour 3 (race) / 101 (VS CPU) -> 5
  (the tag battles' routes; `"route_mode"` to change); the exit records (+404) = the battle's, so its win and its retry go
  where the story expects;
* the load list (+372) stays the host's (the level: cans, zones, souls, its AI slots with their
  routes and start points), but slots 1-3 become the battle's gang (node 73 / 79 char), a missing
  slot is added (node 73 + 75, on route `routes[k]` from start point `starts[k]`), and the race-only
  nodes (116 lap checkpoints, 203 the HUD; a Jet Flag host's 120 flag setup and 206 HUD) and a VS file's player 1-3 spawns (node 72 [0, k]:
  TB2's black screen with the camera on a skater, user) are overwritten with the mission's own music node (a
  no-op: an unknown action type would stop the load list, as 126 / 127);
* blocks +380 / +388 / +396 = the battle's, whole and in order (nodes run in groups that start at a
  type -1 node: TC9); the nodes tied to the battle's own level (zones, start points, radio texts,
  its street challenges' soul rewards) are switched off by an input that is never on (+388's
  become empty delays (node 87), +380's dead ANDs (condition 32): their args point at the
  battle level's tables).
The entrance: the story mission whose exit record leads into the battle is pointed at the host
file's number instead (same chapter: an exit keeps the chapter, docs/exits.md).

Usage:
  tagbattle.py build <spec.json>
    {"name": "TB1", "battle": "0371", "host": "0721", "as": "0378",
     "entrance": {"mission": "0370", "exit": 0},
     "routes": {"1": 0, "2": 1, "3": 2}, "starts": {"2": 2, "3": 3},   (optional; added slots)
     "quicksave": true}
    "plain": true = the host file copied unchanged (a control build)
"""
import heapq
import math
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import vsmap  # noqa: E402
from battle_blocks import (BATTLE_MODE, EXITS, EXIT_SIZE, LOADS, ROUTES, ROUTE_NODE, copy_block, load_requests, read, retag_routes, retarget)  # noqa: E402
from events import NODE, append, free_signals, grow_block, load_record, nodes  # noqa: E402
from mission_header import MISSION_DIR, pairs, stage_of  # noqa: E402
from routes import read_box  # noqa: E402
from test_iso import open_spec, pack_missions, write_missions  # noqa: E402

MODE = 32
MASKS = (4, 16)                      # header +4 / +8 / +12: HUD and feature masks (the battle's)
RACE_ONLY = (116, 203, 120, 206)     # load-list nodes a battle doesn't have (lap checkpoints, HUD; a Jet Flag
                                    # host's (Hikage 0726) flag setup 120 and its HUD 206 [3]: flags, score, "Flag")


def gang(battle):
    """The battle's AI characters: {slot: char} (its node 73 / 79 slots 1-3)."""
    return {n["args"][0]: n["args"][1] for n in nodes(battle) if n["type"] in (73, 79) and 1 <= n["args"][0] <= 3}


def ungate_sections(d):
    """A route section's first words are its condition (type, value), checked when the AI picks its next
    section (fn_a71a0 -> fn_a6400): 0 = always, 1 = the Jet Flag's flags taken so far (flag manager 0x19b5
    +0x44) == value, 2 / 3 = the Death Ball's ball. Hikage 0726 / 0926's routes have 5 sections gated
    (1, 0) ... (1, 4); without the flag setup (node 120) there is no manager, the check never passes and the
    rivals stand still (IG107, user). -> (0, 0), as every race / tag battle route. Returns the sections changed."""
    o, c = struct.unpack_from("<2I", d, ROUTES)
    n = 0
    for r in range(c):
        sl, sc = struct.unpack_from("<2I", d, o + 16 * r)
        for k in range(sc):
            grouped, so = struct.unpack_from("<2I", d, sl + 8 * k)
            if not grouped and struct.unpack_from("<I", d, so)[0] == 1:
                struct.pack_into("<2I", d, so, 0, 0)
                n += 1
    return n


CUSTOM_LOOPS = {}   # host -> layouts/marks/ file: the rivals' shared loop (IG107c's Hikage loop: they stopped, no jumps / boosts)
FLAG_TOUR = ("0726",)   # hosts whose gated Jet Flag sections stay: rando.c rando_flag_count tours each rival over the flag spots
LOOP_MIN = 25   # (points closer than this to the previous are skipped: a leg shorter than BEFORE_A (15) has no box)


BACK_CLIMB = 25.0   # (a way-back move may reverse a vanilla one only if it doesn't climb more than this)
BACK_DROP = 60.0   # (a drop: onto a box at least 20 lower, within this of the upper box: skating off a ledge)


class Network:
    """A route section's boxes (a network towards a flag): per box its corners / faces, the point A the AI steers at, its
    links, its middle and its floor."""

    def __init__(self, d, section):
        self.at, self.n = struct.unpack_from("<2I", d, section + 16)
        nodes_ = [self.at + ROUTE_NODE * i for i in range(self.n)]
        self.boxes = [read_box(d, o) for o in nodes_]
        self.aim = [struct.unpack_from("<3f", d, o + 0x90) for o in nodes_]
        self.links = []
        for o in nodes_:
            lo, lc = struct.unpack_from("<2I", d, o + 0xbc)
            self.links.append(list(struct.unpack_from(f"<{lc}I", d, lo)) if lc else [])
        self.mid = [tuple((a + b) / 2 for a, b in zip(x["points"][0], x["points"][3])) for x in self.boxes]
        self.floor = [min(x["points"][0][1], x["points"][3][1]) for x in self.boxes]

    def inside(self, i, p, pad=0.0):
        """Point p is in box i (or within pad of it)."""
        b = self.boxes[i]
        return all(sum((p[k] - pt[k]) * n[k] for k in range(3)) <= pad for pt, n in zip(b["points"], b["normals"]))

    def moves(self):
        """{box: {next box: "f" a vanilla move (its point A inside the next box, or a link) / "r" a vanilla move reversed
        that doesn't climb / "d" a drop off a ledge onto a lower box next to it}}."""
        n, mid, floor = self.n, self.mid, self.floor
        moves = {u: {v: "f" for v in set(self.links[u]) | {v for v in range(n) if v != u and self.inside(v, self.aim[u], 5.0)}}
                 for u in range(n)}
        forward = {u: list(moves[u]) for u in range(n)}
        for v in range(n):
            for u in forward[v]:
                if v not in moves[u] and self.aim[v][1] <= self.aim[u][1] + BACK_CLIMB and floor[v] <= floor[u] + BACK_CLIMB:
                    moves[u][v] = "r"
        for u in range(n):
            for v in range(n):
                if v != u and v not in moves[u] and floor[v] < floor[u] - 20 and (
                        self.inside(v, (mid[u][0], mid[v][1], mid[u][2]), BACK_DROP)
                        or self.inside(u, (mid[v][0], mid[u][1], mid[v][2]), BACK_DROP)):
                    moves[u][v] = "d"
        return moves

    def ways(self, goal, moves):
        """(the boxes that reach a goal box, {box: the next one on its shortest path there})."""
        into = {i: [] for i in range(self.n)}
        for u in range(self.n):
            for v in moves[u]:
                into[v].append(u)
        dist, nxt = {g: 0.0 for g in goal}, {}
        pq = [(0.0, g) for g in goal]
        while pq:
            dd, v = heapq.heappop(pq)
            if dd > dist[v]:
                continue
            for u in into[v]:
                cost = dd + math.dist(self.mid[u], self.mid[v])
                if cost < dist.get(u, 1e18):
                    dist[u], nxt[u] = cost, v
                    heapq.heappush(pq, (cost, u))
        return set(dist), nxt

    def past(self, u, nxt):
        """Where box u aims on a move of ours: the next box's middle; past it while that is still inside this box."""
        w = nxt[u]
        aim = self.mid[w]
        for _ in range(8):
            if not self.inside(u, aim) or w not in nxt:
                break
            w = nxt[w]
            aim = self.mid[w]
        return aim


def back_nodes(d, net, spot):
    """The way-back section's nodes = the network's boxes, each aiming at the next box on its way to the box holding `spot`:
    (their offset, how many reach it)."""
    goal = [i for i in range(net.n) if net.inside(i, (spot[0], spot[1] + 15, spot[2]))]
    moves = net.moves()
    reach, nxt = net.ways(goal, moves)
    recs = []
    for u in range(net.n):
        rec = bytearray(d[net.at + ROUTE_NODE * u:net.at + ROUTE_NODE * (u + 1)])
        v = nxt.get(u)
        aim, kind = net.aim[u], 0
        if u in goal:
            aim = spot
        elif v is not None and moves[u][v] == "f":
            kind = struct.unpack_from("<i", rec, 0x9c)[0]
        elif v is not None:
            aim = net.past(u, nxt)
        struct.pack_into("<3f", rec, 0x90, *aim)
        struct.pack_into("<i", rec, 0x9c, kind)
        struct.pack_into("<I", rec, 0xb0, BATTLE_MODE)
        struct.pack_into("<2I", rec, 0xbc, 0, 0)
        recs.append(rec)
    for u, v in sorted(nxt.items()):
        struct.pack_into("<2I", recs[u], 0xbc, append(d, struct.pack("<I", v)), 1)
    return append(d, b"".join(recs)), len(reach)


def back_sections(d):
    """HB1 (user 2026-12-10, a tester saw the teleport: "don't teleport, just make 'em skate there"): every route of a
    flag-tour host (Hikage 0726) gets a **way-back section**, gate (1, flag count) (rando.c rando_flag_count's target
    after the last flag, and for a rival whose next section doesn't hold it), leading to the first flag's spot.
    [V data] 0726's section k is a network towards flag k (covering spots 0..k); none leads back to flag 0, and only
    section 4's boxes cover the rooftop (flag 4, a stepped block climbed by jump nodes from tier to tier). The way back
    = section 4's boxes, each aiming at the next box on the shortest path to the box holding spot 0 over these moves:
    a vanilla move (its point A inside the next box, or a link: aim and kind kept), a vanilla move reversed when it
    doesn't climb (aim at the next box's middle, kind 0) and a drop off a ledge onto a lower box next to it (the same).
    Links = the next box. Returns the boxes that reach spot 0, per route."""
    lp, ln = struct.unpack_from("<2I", d, pairs(d)[260][0])
    nf = min(ln, 5)
    spot = struct.unpack_from("<3f", d, lp)
    o, c = struct.unpack_from("<2I", d, ROUTES)
    out = []
    for r in range(c):
        sl, sc = struct.unpack_from("<2I", d, o + 16 * r)
        secs = [struct.unpack_from("<2I", d, sl + 8 * k) for k in range(sc)]
        net = Network(d, next(so for g, so in secs if not g and struct.unpack_from("<2I", d, so) == (1, nf - 1)))
        node_off, reach = back_nodes(d, net, spot)
        sec = append(d, struct.pack("<8I", 1, nf, 0, 0, node_off, net.n, 0, 0))
        new_list = append(d, b"".join(struct.pack("<2I", g, so) for g, so in secs) + struct.pack("<2I", 0, sec))
        struct.pack_into("<2I", d, o + 16 * r, new_list, sc + 1)
        out.append(reach)
    return out


def loop_points(name):
    pts = []
    for line in open(os.path.join(ROOT, "layouts", "marks", name)):
        if line.strip() and not line.startswith("#"):
            p = tuple(float(v) for v in line.split()[:3])
            if not pts or math.dist(p, pts[-1]) >= LOOP_MIN:
                pts.append(p)
    if math.dist(pts[0], pts[-1]) < LOOP_MIN:
        pts.pop()
    return pts


def custom_loop(d, name):
    """The 3 rivals on one shared looping route from the user's trace marks (Hikage, IG107b: the vanilla routes'
    5 ungated flag paths kept them in the first flag's alley): rivals.add_custom_route (one box per leg, linked
    in a ring, behaviour BATTLE_MODE), every node 75 pointed at it, each rival's node 73 start = a new start point
    a third of the loop apart (facing the next point). Returns the route index."""
    import rivals
    from exits import add_start_point
    pts = loop_points(name)
    r = rivals.add_custom_route(d, pts, mode=BATTLE_MODE)
    for n in nodes(d):
        if n["block"] != 372:
            continue
        if n["type"] == 75 and 1 <= n["args"][0] <= 3:
            struct.pack_into("<i", d, n["offset"] + 24, r)
        if n["type"] in (73, 79) and 1 <= n["args"][0] <= 3:
            i = (n["args"][0] - 1) * len(pts) // 3
            a, b = pts[i], pts[(i + 1) % len(pts)]
            st = add_start_point(d, *a, math.degrees(math.atan2(b[0] - a[0], b[2] - a[2])))
            struct.pack_into("<i", d, n["offset"] + 28, st)
    return r


START = 239   # load-list node: the start screen: args 0-6 the goal text per language (file offsets), 8 the mode icon


def start_screen(d, battle):
    """The start screen of the battle, not the host's (IG107, user: "Flag" and "Collect more flags than the
    Love Shockers!" on a tag battle in Hikage): the battle's node 239 texts (appended) and icon (args[8]:
    3 race, 4 Jet Flag, 6 tag battle)."""
    src = next((n for n in nodes(battle) if n["block"] == 372 and n["type"] == START), None)
    dst = next((n for n in nodes(d) if n["block"] == 372 and n["type"] == START), None)
    if not src or not dst:
        return
    for i in range(7):
        a = src["args"][i]
        txt = bytes(battle[a:battle.index(b"\0", a) + 1])
        struct.pack_into("<I", d, dst["offset"] + 20 + 4 * i, append(d, txt))
    struct.pack_into("<i", d, dst["offset"] + 20 + 4 * 8, src["args"][8])


def host_file(spec):
    battle, host = read(spec["battle"]), read(spec["host"])
    d = bytearray(host)
    chars = gang(battle)
    if "char" in spec:
        chars = {k: int(spec["char"]) for k in chars}
    struct.pack_into("<i", d, MODE, struct.unpack_from("<i", battle, MODE)[0])
    d[MASKS[0]:MASKS[1]] = battle[MASKS[0]:MASKS[1]]
    # the gang's models
    for g in sorted(set(chars.values())):
        if (2, g) not in [(kind, arg) for _, kind, arg in load_requests(d)]:
            grow_block(d, LOADS, 32, [load_record(d, 2, g)], at=0)
    # the load list: the gang in slots 1-3, the missing slots added, the race-only nodes off
    ns = [n for n in nodes(d) if n["block"] == 372]
    music = next(n for n in ns if n["type"] == 197)
    # the battle's spawn args: node 72 [k, start, mode + 1, ., ., flags] / 73 [k, char, start, ., flag, .]
    # set game slots per character k (0xed + k = args[2] - 1 for 72: a race's player 1 = the racer;
    # 0x12d + k = 72 args[5] / 73 args[4]: 1 in the battle, 0 in a race (TB1b: no G-stamina bar, no
    # spraying back, user), probably the tag battle's): host's start points, the battle's rest
    bat = {(n["type"] in (73, 79), n["args"][0]): n["args"] for n in nodes(battle) if n["type"] in (72, 73, 79)}
    for n in ns:
        if n["type"] == 72 and n["args"][0] == 0 and n["args"][1] == 0:
            struct.pack_into("<4i", d, n["offset"] + 28, *bat[(False, 0)][2:6])
        if n["type"] in (73, 79) and 1 <= n["args"][0] <= 3:
            struct.pack_into("<i", d, n["offset"] + 24, chars[n["args"][0]])
            struct.pack_into("<3i", d, n["offset"] + 32, *bat[(True, n["args"][0])][3:6])
        if (n["type"] in RACE_ONLY and n["type"] not in spec.get("keep", ())) or (n["type"] == 72 and n["args"][1] != 0):
            d[n["offset"] + 16:n["offset"] + NODE] = d[music["offset"] + 16:music["offset"] + NODE]
    have = {n["args"][0]: n for n in ns if n["type"] in (73, 79) and 1 <= n["args"][0] <= 3}
    ctl = {n["args"][0]: n for n in ns if n["type"] == 75}
    routes = {int(k): v for k, v in spec.get("routes", {}).items()}
    starts = {int(k): v for k, v in spec.get("starts", {}).items()}
    s1 = min(have)
    extra = []
    for k in (1, 2, 3):
        if k in have:
            if k in routes:
                struct.pack_into("<i", d, ctl[k]["offset"] + 24, routes[k])
            continue
        a = bytearray(d[have[s1]["offset"]:have[s1]["offset"] + NODE])
        struct.pack_into("<4i", a, 0, 0, 0, 0, 0)
        struct.pack_into("<i3i", a, 16, 73, k, chars[k], starts[k])
        b = bytearray(d[ctl[s1]["offset"]:ctl[s1]["offset"] + NODE])
        struct.pack_into("<4i", b, 0, 0, 0, 0, 0)
        struct.pack_into("<i2i", b, 16, 75, k, routes[k])
        extra += [bytes(a), bytes(b)]
    if extra:
        grow_block(d, 372, NODE, extra, at=ctl[s1]["index"] + 1)
    if spec.get("icons"):   # (the battle's HUD icon loads (13, n) the host lacks: flagbattle, 0252's Rapid 99 icon)
        lo, lc = struct.unpack_from("<2I", d, LOADS)
        have_l = [bytes(d[lo + 32 * i:lo + 32 * i + 8]) for i in range(lc)]
        bo, bc = struct.unpack_from("<2I", battle, LOADS)
        add = [bytes(battle[bo + 32 * i:bo + 32 * i + 32]) for i in range(bc)
               if struct.unpack_from("<I", battle, bo + 32 * i)[0] == 13 and bytes(battle[bo + 32 * i:bo + 32 * i + 8]) not in have_l]
        if add:
            grow_block(d, LOADS, 32, add, at=0)
    retag_routes(d, int(spec.get("route_mode", BATTLE_MODE)), spec.get("route_from"))
    if 120 not in spec.get("keep", ()) and not spec.get("flag_tour"):
        ungate_sections(d)
    if spec.get("flag_tour"):
        back_sections(d)
    if spec.get("loop"):
        custom_loop(d, spec["loop"])
    start_screen(d, battle)
    # the battle's logic and exits
    never = free_signals(d, 1, start=0xf00)[0]
    report = {h: copy_block(d, battle, h, never) for h in (380, 388, 396)}
    xo, xc = struct.unpack_from("<2I", battle, EXITS)
    xs = bytearray(battle[xo:xo + EXIT_SIZE * xc])
    for k in range(xc):   # (a record back into the battle itself, 0371's (251, 371): the new file)
        if struct.unpack_from("<i", xs, EXIT_SIZE * k + 4)[0] == int(spec["battle"]) and "as" in spec:
            struct.pack_into("<i", xs, EXIT_SIZE * k + 4, int(spec["as"]))
    struct.pack_into("<2I", d, EXITS, append(d, bytes(xs)), xc)
    return d, chars, report


# ---- the randomizer's set (rando_ingame.py, option Tag battles) ----
# the story tag battles (0812, the Zero Beat finale, is another template) and their entrance
# (mission, exit record: (251, battle))
BATTLES = {"0371": ("0370", 0), "0472": ("0470", 2), "0481": ("0480", 0), "0661": ("0660", 1),
           "0756": ("0755", 3), "0956": ("0955", 3)}
# the host levels (a file with 3 non-grouped AI routes and start points 1-3 each): stage -> file
HOSTS = {11: "0232", 12: "0721", 13: "0726", 23: "0371", 30: "0756", 31: "0661", 33: "0481", 34: "0472"}
# the VS-only maps (stage -> its Tagger's Tag vs CPU file; docs/rivals.md "VS maps from the story"): the battle's
# own file on the map (vsmap.battle, TB3c's recipe: slots 1 and 3 on the CPU line, route 1's plain sections,
# slot 2 on route 0; the map's pause map)
VS_HOSTS = {50: "2930", 51: "2940", 52: "2950"}
VS_CANS = {"2930": "2700", "2940": "2710", "2950": "2720"}   # (the parks: Graffiti Wars' cans, user 2026-12-14: 165 / 184 / 185
                                                             # cans' worth; Tagger's Tag's files have 40 / 84 / 69)
VS_LINE = {"2930": [0, 1], "2940": [1], "2950": [1, 2]}
VS_NAMES = {50: "Showa Park", 51: "Raden Park", 52: "Tsuzura Park"}
FREE_CODES = range(73, 100)   # (the new files' level codes: the chapter's free ones from 73)


def levels():
    """The pool, in rd_tagb's file order: the story hosts, then the VS maps."""
    return sorted(HOSTS) + sorted(VS_HOSTS)


def host_of(st):
    return HOSTS.get(st) or VS_HOSTS[st]


def make_file(battle, host, as_):
    """The battle in the host level as file `as_` (a VS map's: vsmap.battle; else host_file)."""
    if host in VS_LINE:
        d, _ = vsmap.battle({"battle": battle, "map": host, "route": 1, "route_sections": VS_LINE[host],
                             "slot_routes": {"2": 0}, "level_off": True, "as": as_,
                             **({"cans_src": VS_CANS[host]} if host in VS_CANS else {})})
        return d
    return host_file({"battle": battle, "host": host, "as": as_, "loop": CUSTOM_LOOPS.get(host),
                      "flag_tour": host in FLAG_TOUR})[0]


def vanilla_missions():
    return {p[4:8] for p in os.listdir(MISSION_DIR) if p.startswith("mssn") and p.endswith(".bin")}


def free_files(battle, taken, codes=FREE_CODES):
    """The battle's chapter's free file numbers, in codes' order."""
    ch = int(battle) // 100
    return [f"{ch:02d}{c:02d}" for c in codes if f"{ch:02d}{c:02d}" not in taken]


def plan_free(battles, levels_of, used, codes=FREE_CODES):
    """plan() of one kind of battle: [(battle, entrance mission, exit, [file per levels_of(battle) level])], the battle
    itself at its own level, new files at the codes free after used."""
    have, used, out = vanilla_missions(), set(used), []
    for b, (em, ex) in sorted(battles.items()):
        free = free_files(b, have | used, codes)
        own = stage_of(read(b))
        files = []
        for st in levels_of(b):
            files.append(b if st == own else free.pop(0))
            used.add(files[-1])
        out.append((b, em, ex, files))
    return out


def plan():
    """[(battle, entrance mission, exit, [file per levels() level, in order: the battle itself at its own])]"""
    have = vanilla_missions()
    out, used = [], set()
    for b, (em, ex) in sorted(BATTLES.items()):
        own = stage_of(read(b))
        out.append((b, em, ex, [b if st == own else None for st in levels()]))
    for pool in (sorted(HOSTS), sorted(VS_HOSTS)):   # (the VS maps' files after every story host's: IG57's numbers kept)
        for b, _, _, files in out:
            free = free_files(b, have | used)
            for i, st in enumerate(levels()):
                if st in pool and files[i] is None:
                    files[i] = free.pop(0)
                    used.add(files[i])
    return out


def new_files(plan_, levels_of, host_of_):
    """{new file: (battle, host)} of a plan() whose battle b is held on levels_of(b)."""
    return {f: (b, host_of_(st)) for b, _, _, files in plan_ for st, f in zip(levels_of(b), files) if f != b}


def plan_files():
    return new_files(plan(), lambda b: levels(), host_of)


def entrance(spec):
    e = spec["entrance"]
    d = read(e["mission"])
    retarget(d, e["exit"], spec["battle"], spec["as"])
    return d


def build_moved(spec_path, key, battles, make_file, text):
    """The test ISO of one battle (spec[key]) moved to spec["host"] as file spec["as"], its entrance leading there
    (flagbattle.py, racebattle.py, deathball.py)."""
    spec, name, out_dir = open_spec(spec_path)
    b, h, as_ = spec[key], spec["host"], spec["as"]
    em, ex = battles[b]
    e = read(em)
    retarget(e, ex, b, as_)
    files = {as_: make_file(b, h, as_), em: e}
    print(f"mssn{as_}: {text.format(b=b, h=h)}; mssn{em}: exit {ex} -> {as_}")
    write_missions(out_dir, files, "--force" in sys.argv)
    pack_missions(name, out_dir, files, spec.get("quicksave", True), extra=[host_dat(as_, h)])


def host_dat(as_, host):
    """(the new mission's .dat: the host's (its tags / level data))"""
    return f"Media/Mission/mssn{as_}.dat={MISSION_DIR}/mssn{host}.dat"


def build(spec_path):
    spec, name, out_dir = open_spec(spec_path)
    if spec.get("plain"):   # a control: the host file unchanged (does the host level work from the story?)
        d, g, rep = read(spec["host"]), "-", {}
    else:
        d, g, rep = host_file(spec)
    files = {spec["as"]: d, spec["entrance"]["mission"]: entrance(spec)}
    print(f"mssn{spec['as']}: battle {spec['battle']} in host {spec['host']} (gang {g}); "
          + ", ".join(f"+{h}: {len(r)} nodes, {sum(o for _, o in r)} off" for h, r in rep.items()))
    print(f"mssn{spec['entrance']['mission']}: exit {spec['entrance']['exit']} -> {spec['as']}")
    write_missions(out_dir, files, "--force" in sys.argv)
    pack_missions(name, out_dir, files, spec.get("quicksave", True), extra=[host_dat(spec["as"], spec["host"])])


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
