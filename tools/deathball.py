#!/usr/bin/env python3
"""The Chapter 5 Death Ball rounds moved to the VS Ball Hog maps (docs/rivals.md "Death Ball rounds").

As flagbattle.py: per round a file per pool level, its own level (the Expo Stadium, 32) = the vanilla file.
A VS map's file = the round's own file on the map (vsmap.battle): the map's stage, start points, cans, pause
map, its lap lists (+204: the ball lap rule, nodes 116 / condition 41) and ball spawn (+276, node 122), and
a copy of the map's route 0 for each of the round's AI slots, as the file's only routes (slot k's at k - 1: 7
routes crashed, IG59s2; the Ball Hog CPUs' routes 1 / 2 crashed, IG59t), its behaviour (96 / 99) -> the round's
own route's for that slot (8 the rivals, 11 Jazz).

Usage:
  deathball.py build <spec.json>   {"name": "DB1", "round": "0511", "host": "2311", "as": "0573", "quicksave": true}
    (entered from the round's own entrance, BATTLES)
"""
import os
import struct
import sys
from collections import Counter

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import tagbattle  # noqa: E402
import vsmap  # noqa: E402
from battle_blocks import ROUTES, ROUTE_NODE, read  # noqa: E402
from mission_header import stage_of  # noqa: E402
from events import nodes  # noqa: E402

# the rounds and their entrance (mission, exit record: (251, round)); not 0515 (0510 exit 0), the practice vs
# Jazz: talks and Jazz's route set from its +388 block, which the other level's file switches off
BATTLES = {"0511": ("0510", 1), "0512": ("0510", 2), "0513": ("0510", 3)}
OWN = 32   # (the Future Site of Rokkaku Expo Stadium)
VS_HOSTS = {53: "2321", 54: "2311"}   # (stage -> its Ball Hog vs 2 CPUs file)
NAMES = {53: "Sewage Regulatory District", 54: "Secondary Stadium"}   # ([D] the VS name table 0x22d804's order, rivals.md TB2)
CPU_ROUTE = 0   # (the map file's route 0, plain sections: IG59t, user: only variant I (every slot on it) didn't crash;
#                the Ball Hog CPUs' routes 1 / 2 (group entries + plain sections) crashed after the intro scene)
# test (rando spec "dball_diag", never a release; IG59r: the rounds crashed after their intro scene in the Sewage
# Regulatory District, user): round 1's pool = these variants (in the old battle_cycle test spec's order, removed 2026-11-12), each without one suspect
DIAG = False
# (IG59s2, user: only C (no routes) didn't crash; A / B / D / E with 7 routes in the file did: IG59t's files have only
# the 3 copies, "route_table"; IG59t: only I worked, F / G / H (routes 1 / 2) crashed -> every slot on route 0)
DIAG_VARIANTS = [("2321", {}),                   # F: the Sewage Regulatory District, 3 routes (the release file)
                 ("2311", {}),                   # G: the Secondary Stadium, the same
                 ("2321", {"retag": False}),     # H: F with the map CPU's behaviour kept (41)
                 ("2321", {"cpu_route": 0})]     # I: F with every slot on the map's route 0 (plain sections)
DIAG_ROUND = "0511"
DIAG_OF = {}   # (file -> its variant)


def levels():
    """The pool, in rd_tagb's file order: the stadium, then the VS maps."""
    return [OWN] + sorted(VS_HOSTS)


def host_of(st):
    return VS_HOSTS[st]


def route_nodes(d, r):
    """The +0xb0 offsets of route r's nodes (its plain sections)."""
    o, _ = struct.unpack_from("<2I", d, ROUTES)
    sl, sc = struct.unpack_from("<2I", d, o + 16 * r)
    out = []
    for s in range(sc):
        g, so = struct.unpack_from("<2I", d, sl + 8 * s)
        if not g:
            nl, nc = struct.unpack_from("<2I", d, so + 16)
            out += [nl + ROUTE_NODE * k + 0xb0 for k in range(nc)]
    return out


def main_mode(d, r):
    """A route's behaviour: its most common non-zero +0xb0."""
    c = Counter(struct.unpack_from("<I", d, a)[0] for a in route_nodes(d, r))
    c.pop(0, None)
    return c.most_common(1)[0][0]


def set_slot_modes(d, frm, to):
    """Each AI slot k's copied route: the map CPU's behaviour frm[k] -> the battle's own for that slot, to[k]."""
    for n in nodes(d):
        k = n["args"][0]
        if n["block"] == 372 and n["type"] == 75 and k in to:
            for a in route_nodes(d, n["args"][1]):
                if struct.unpack_from("<I", d, a)[0] == frm[k]:
                    struct.pack_into("<I", d, a, to[k])


def make_file(battle, host, as_):
    var = DIAG_OF.get(as_, {})
    b = read(battle)
    m = read(host)
    slots = {n["args"][0]: n["args"][1] for n in nodes(b) if n["block"] == 372 and n["type"] == 75}
    modes = {k: main_mode(b, r) for k, r in slots.items()}
    cpu = {k: CPU_ROUTE for k in slots}
    if "cpu_route" in var:
        cpu = {k: var["cpu_route"] for k in slots}
    v = {"battle": battle, "map": host, "level_off": True, "laps": var.get("laps", True), "ball": var.get("laps", True),
         "route_table": [(k, cpu[k]) for k in sorted(slots)], "route_mode": 0, "route_from": (), "as": as_}
    if var.get("no_ai"):
        del v["route_table"]
        v["no_routes"] = True
    d, _ = vsmap.battle(v)
    if var.get("no_ai") or var.get("retag") is False:
        return d
    set_slot_modes(d, {k: main_mode(m, cpu[k]) for k in modes}, modes)
    return d


def plan():
    """[(round, entrance mission, exit, [file per levels() level])]: new files at the chapter's free level codes."""
    have = tagbattle.vanilla_missions()
    out, used = [], set()
    for b, (em, ex) in sorted(BATTLES.items()):
        free = tagbattle.free_files(b, have | used)
        assert stage_of(read(b)) == OWN, b
        files = []
        for st in levels():
            files.append(b if st == OWN else free.pop(0))
            used.add(files[-1])
        if DIAG and b == DIAG_ROUND:   # (its pool: the diagnostic variants, then the stadium)
            files = [b]
            for var in DIAG_VARIANTS:
                files.append(free.pop(0))
                used.add(files[-1])
                DIAG_OF[files[-1]] = var[1]
        out.append((b, em, ex, files))
    return out


def plan_files():
    """{new file: (round, host)} for plan()."""
    out = {}
    for b, _, _, files in plan():
        if DIAG and b == DIAG_ROUND:
            out.update({f: (b, var[0]) for f, var in zip(files[1:], DIAG_VARIANTS)})
        else:
            out.update({f: (b, host_of(st)) for st, f in zip(levels(), files) if f != b})
    return out


def build(spec_path):
    tagbattle.build_moved(spec_path, "round", BATTLES, make_file, "Death Ball round {b} in {h}")


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
