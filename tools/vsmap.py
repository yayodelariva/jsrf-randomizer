#!/usr/bin/env python3
"""VS-only maps (stages 50-54) from the story: test builds (docs/rivals.md "VS maps from the story").

A VS file run from the story (TB2v: 2940 unchanged, Raden Park) loads, its map screen shows, the skaters
can be heard and the HUD works, but the world is black. A variant here is a base mission file with another
stage put under it (header +0 = Stg<hi><lo>, the loader's type-3 request), that stage's start points (+60)
copied in, the .dat of the stage's own mission, the AI skaters removed (their routes belong to the base's
stage: node 73 / 75 overwritten by the file's music node, a no-op), the out-of-bounds planes' enables (108)
likewise and start / respawn points (74) past the new list -> 0. Each variant is entered from a Chapter 3 Garage (0300) level exit (type 252, same chapter).

Usage:
  vsmap.py build <spec.json>
    {"name": "VS1", "quicksave": true,
     "variants": [{"as": "0378", "base": "2940", "stage_of": "0371", "exit": 1},
                  {"as": "0379", "base": "0371", "stage_of": "2940", "exit": 2}]}
  a variant's edits (VS2): "header" {"20": 0, ...} header words; "loads" {"14": 2} a load request kind's arg;
  "drop_loads" [16] (the request becomes a copy of the first); "drop_nodes" [203, 94] load-list node types
  off; "one_player": true = node 72 [0, k > 0] off
  a battle variant (TB3): {"as": "0379", "battle": "0371", "map": "2940", "route": 0, "exit": 1,
    "entrances": [["0370", 0]]}: the story battle file on the VS map (`battle`); "route_sections": [1] = only
    those plain sections of the route (`copy_sections`, + "node_fields", "area_from"); "slot_routes" {"2": 0}:
    AI slot 2 on the map's route 0 instead (TB3c); the pause map (load kind 15) = the map's; "level_off": true =
    the battle level's +148 groups, enemies, tag groups, traffic and its blocks' own-level nodes off too (the
    randomizer's Tag battles files, tagbattle.make_file); "laps" / "ball": the map's lap lists (+204) / ball (+276)
    (deathball); "flags": true = the map's Jet Flag flags (flagbattle);
    "route_mode" / "route_from": the copied routes' AI behaviour (default 5, from 3 / 101); "route_src": the routes
    from another mission; "no_routes": none (the rivals' 75 off); "route_table" [[slot, route], ...]: the
    table = only those copies (slot k's at k - 1); "stage_loads": the map file's stage loads (a story stage)
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import rivals  # noqa: E402
from battle_blocks import (EXITS, EXIT_SIZE, copy_block, load_requests, music_node, read, retag_routes, retarget,  # noqa: E402
                           switch_off, take_lists, take_table)
from events import NODE, append, free_signals, grow_block, nodes  # noqa: E402
from mission_header import MISSION_DIR  # noqa: E402
from test_iso import open_spec, pack_missions, write_missions  # noqa: E402

STARTS, START_SIZE, LOADS = 60, 44, 52
GARAGE = "0300"
AI_NODES = (73, 75)
OFF_NODES = AI_NODES + (108,)   # (+ the out-of-bounds planes' enables: the base's stage's)


def take_stage(d, src):
    """src's stage (header +0: Stg<hi><lo>) and its start points; returns their count."""
    d[0:4] = src[0:4]
    return take_table(d, src, STARTS, START_SIZE)


def clamp_start(d, n, count):
    """A start / respawn point (node 74) the new stage's list lacks -> 0."""
    if n["type"] == 74 and n["args"][1] >= count:
        struct.pack_into("<i", d, n["offset"] + 24, 0)


def variant(v):
    d, src = read(v["base"]), read(v["stage_of"])
    sn = take_stage(d, src)
    for k, val in v.get("header", {}).items():   # (header words, e.g. +20 / +24 / +28 as a story file's: 0)
        struct.pack_into("<I", d, int(k), val)
    first = bytes(d[load_requests(d)[0][0]:][:32])
    for at, kind, _ in load_requests(d):   # (load requests: "loads" {kind: arg} sets, "drop_loads" [kind] -> a copy of the first)
        if str(kind) in v.get("loads", {}):
            struct.pack_into("<I", d, at + 4, v["loads"][str(kind)])
        if kind in v.get("drop_loads", []):
            d[at:at + 32] = first
    ns = nodes(d)
    music = music_node(ns)
    off_types = OFF_NODES + tuple(v.get("drop_nodes", []))
    off = 0
    for n in ns:
        clamp_start(d, n, sn)
        extra_spawn = v.get("one_player") and n["type"] == 72 and n["args"][1] > 0   # (a VS file's players 2-4)
        if n["block"] == 372 and (n["type"] in off_types or extra_spawn):
            assert music is not None, "no music node to copy"
            switch_off(d, n, music)
            off += 1
    return d, off


BATTLE_OFF = (98, 92, 104, 114, 118, 110, 108)   # (the battle level's placed objects, zones, camera box, guide, tape, souls, out of bounds)
LEVEL_OFF = (96, 102, 133, 166)   # (+ "level_off": its +148 groups, enemies / NPCs, tag groups, traffic: the other battles')
CANS, OBJ_GROUPS = 132, 140
LAPS, BALL, FLAGS = 204, 276, 260   # (lap lists: 64-byte checkpoints, nodes 116; ball spawns: 16 bytes, node 122; flag lists)
AREAS = 116   # (96-byte areas, node 124 registers one)
MAP_NODES = (98, 124)   # (the map's placed-object spawns / area registrations: vsmap.battle "map_spawns")
PORTALS = 108   # (64-byte quads + shift vector: docs/mission_header.md)
OOB, OOB_SIZE, OOB_QUAD = 244, 48, 48   # (out-of-bounds planes: entries, each a quad list; tools/oobplanes.py)


def copy_sections(d, src, r, keep, v):
    """Route r of src, only its plain sections `keep` (no predecessors), as a new route of d; options:
    "node_fields" {offset: u32} set in every node; "area_from": a mission whose route 0's first area is
    copied, moved by (src's start 1 - that mission's start 1)."""
    from rivals import AREA, NODE as RNODE, ROUTE_SIZE, ROUTES as RT
    off, _ = struct.unpack_from("<2I", src, RT)
    a, na, b, nb = struct.unpack_from("<4I", src, off + ROUTE_SIZE * r)
    secs = []
    for j in keep:
        w0, p = struct.unpack_from("<2I", src, a + 8 * j)
        assert not w0, f"section {j} is grouped"
        w = list(struct.unpack_from("<8I", src, p))
        blob = bytearray(src[w[4]:w[4] + RNODE * w[5]])
        for i in range(w[5]):
            lo_l, n_l = struct.unpack_from("<2I", blob, RNODE * i + 188)
            struct.pack_into("<I", blob, RNODE * i + 188, append(d, src[lo_l:lo_l + 4 * n_l]) if n_l else 0)
            for fo, val in v.get("node_fields", {}).items():
                struct.pack_into("<I", blob, RNODE * i + int(fo), val)
        w[4] = append(d, bytes(blob))
        links = list(struct.unpack_from(f"<{w[7]}I", src, w[6])) if w[7] and "area_from" not in v else []
        w[6], w[7] = append(d, struct.pack(f"<{max(len(links), 1)}I", *(links or [0]))), len(links)   # ([D] the route's area indices: rivals.copy_route)
        secs.append(struct.pack("<2I", 0, append(d, struct.pack("<8I", *w))))
    areas = []
    if "area_from" not in v:   # (the route's own areas, which the sections' lists index: 2930's route 1 has 2)
        for j in range(nb):
            w0, q = struct.unpack_from("<2I", src, b + 8 * j)
            areas.append(struct.pack("<2I", w0, append(d, src[q:q + AREA])))
    else:
        m = read(v["area_from"])
        mo, _ = struct.unpack_from("<2I", m, RT)
        _, _, mb, mnb = struct.unpack_from("<4I", m, mo)
        assert mnb, "no area"
        _, q = struct.unpack_from("<2I", m, mb)
        corners = list(struct.unpack_from("<24f", m, q))
        ms, mso = struct.unpack_from("<2I", m, STARTS)[0], struct.unpack_from("<2I", src, STARTS)[0]
        delta = [struct.unpack_from("<f", src, mso + START_SIZE + 8 + 4 * c)[0]
                 - struct.unpack_from("<f", m, ms + START_SIZE + 8 + 4 * c)[0] for c in range(3)]
        corners = [corners[i] + delta[i % 3] for i in range(24)]
        areas.append(struct.pack("<2I", 0, append(d, struct.pack("<24f", *corners) + bytes(AREA - 96))))
    sl = append(d, b"".join(secs))
    al = append(d, b"".join(areas)) if areas else sl
    return grow_block(d, RT, ROUTE_SIZE, [struct.pack("<4I", sl, len(secs), al, len(areas))])


def take_cans(d, src, v):
    """The map's cans, or another mission's of the stage ("cans_src": tagbattle.VS_CANS)."""
    cs = read(v["cans_src"]) if "cans_src" in v else src
    assert cs[0:4] == src[0:4]
    take_lists(d, cs, CANS, 16)


def take_routes(d, src, v):
    """The AI routes from the map (or "route_src", another mission of the stage: flagbattle's Skyscraper, 0472's):
    (the route of every AI slot or None, {slot: its own route})."""
    rs = read(v["route_src"]) if "route_src" in v else src
    r = None
    slot_route = {}
    if "route_table" in v:   # (the route table = only these copies, slot k's at k - 1 as vanilla: no mission has more than
        struct.pack_into("<2I", d, 220, 0, 0)   # 3 routes; IG59s2's Death Ball rounds with 7 crashed, user)
        for k, how in v["route_table"]:
            slot_route[int(k)] = rivals.copy_route(d, rs, int(how))
    elif v.get("no_routes"):   # (a stage no mission has routes for: the rivals' route nodes 75 off, flagbattle's test levels)
        pass
    elif "route_sections" in v:   # (only these plain sections of the map's route, as one route: TB3b, the CPU's own line)
        r = copy_sections(d, rs, int(v.get("route", 0)), v["route_sections"], v)
    else:
        r = rivals.copy_route(d, rs, int(v.get("route", 0)))
    for k, how in v.get("slot_routes", {}).items():   # (another route for some AI slots: {"2": 0} = the map's route k, whole)
        slot_route[int(k)] = rivals.copy_route(d, rs, int(how))
    retag_routes(d, int(v.get("route_mode", 5)), v.get("route_from"))
    return r, slot_route


def take_flags(d, src, v):
    """A Jet Flag battle: the map's flags (+260 entry 0's list), or "flags_src"'s; flagbattle."""
    fs = read(v["flags_src"]) if "flags_src" in v else src
    fo, _ = struct.unpack_from("<2I", fs, FLAGS)
    fl, fn = struct.unpack_from("<2I", fs, fo)
    do, _ = struct.unpack_from("<2I", d, FLAGS)
    struct.pack_into("<2I", d, do, append(d, bytes(fs[fl:fl + 16 * fn])), fn)


def take_pause_map(d, src):
    """The map's map-data set (load kind 15); TB3b showed the battle level's label and no 3D map."""
    maps = [arg for _, kind, arg in load_requests(src) if kind == 15]
    for at, kind, _ in load_requests(d):
        if maps and kind == 15:
            struct.pack_into("<I", d, at + 4, maps[0])


def take_stage_loads(d, src, v):
    """A story stage: its objects / effects / pause map / other stage loads (6, 14, 15, 7 ...) = the map file's."""
    kinds = {kind: bytes(src[at:at + 32]) for at, kind, _ in load_requests(src)}
    kinds = {k: rec for k, rec in kinds.items() if k not in (1, 2, 10, 11, 12, 13, 16) + ((14,) if v.get("story_particles") else ())}
    # (14: the particle set, arg 5 = the VS Effect\ptcl00, else the story ptcl_ply; "story_particles" keeps the battle's
    # own (story) one: the story stage's effects (Chuo's sun glare) drew as a white square from ptcl00, user IG109d; IG109e ✔)
    for at, k, _ in load_requests(d):
        if k in kinds:
            d[at:at + 32] = kinds.pop(k)
    if kinds:
        grow_block(d, LOADS, 32, list(kinds.values()))
    # (the placed-object groups: the map file's (the right district bank: the battle level's crashed the load, DG13; its
    # spawns 98 are off))
    take_lists(d, src, OBJ_GROUPS, 48)


def battle_nodes_off(d, v, starts, r, slot_route):
    """The battle level's own load-list extras off, the rivals on their routes; returns the number switched off."""
    ns = nodes(d)
    music = music_node(ns)
    off = 0
    off_types = BATTLE_OFF + (LEVEL_OFF if v.get("level_off") else ()) + ((MAP_NODES[1],) if v.get("map_spawns") else ())
    for n in ns:
        clamp_start(d, n, starts)
        if n["block"] != 372:
            continue
        if n["type"] == 75 and (r is not None or n["args"][0] in slot_route):
            struct.pack_into("<i", d, n["offset"] + 24, slot_route.get(n["args"][0], r))
        elif n["type"] == 75 or n["type"] in off_types:
            switch_off(d, n, music)
            off += 1
    return off


def add_map_spawns(d, src, first):
    """The map's own placed-object spawns 98 [group] and area registrations 124 [area] (no lists), at load-list place
    `first` (where the battle's first 98 was): its object groups (take_stage_loads) and +116 areas are the map's."""
    mine = [n for n in nodes(src) if n["block"] == 372 and n["type"] in MAP_NODES]
    assert all(n["A"] == [] and n["B"] == [] for n in mine)
    if mine:
        grow_block(d, 372, NODE, [bytes(src[n["offset"]:n["offset"] + NODE]) for n in mine], at=first)


def take_out_of_bounds(d, src, v):
    """The map's out-of-bounds planes (+244: 48-byte entries, each a list of 48-byte quads) and their registrations (108 [k],
    no lists), before the music node (BATTLE_OFF turned the battle level's own off): without them a moved battle had
    no void-out at all (user 2026-12-02, a tester: Beat's race on The Bottom Point, the water didn't return him: an
    endless fall)."""
    oo, on = struct.unpack_from("<2I", src, OOB)
    if not on or v.get("no_oob"):
        struct.pack_into("<2I", d, OOB, 0, 0)   # (a map with no planes: none of the battle level's either)
        return
    ents = bytearray(src[oo:oo + OOB_SIZE * on])
    for k in range(on):
        ql, qn = struct.unpack_from("<2I", ents, OOB_SIZE * k + 4)
        struct.pack_into("<I", ents, OOB_SIZE * k + 4, append(d, bytes(src[ql:ql + OOB_QUAD * qn])) if qn else 0)
    struct.pack_into("<2I", d, OOB, append(d, bytes(ents)), on)
    regs = [n for n in nodes(src) if n["block"] == 372 and n["type"] == 108]
    assert all(n["A"] == [] and n["B"] == [] and 0 <= n["args"][0] < on for n in regs)
    if not regs:
        return
    # (one 108 [k] per plane, as the story files of the stage (0746: 0-7); the VS race file 2140 registers 0, 1 and 2 six
    # times, so its edge voids 3-7 never)
    recs = [bytearray(src[regs[0]["offset"]:regs[0]["offset"] + NODE]) for _ in range(on)]
    for k, rec in enumerate(recs):
        struct.pack_into("<i", rec, 20, k)   # (args[0] = +20)
    music = music_node(nodes(d))
    grow_block(d, 372, NODE, [bytes(rec) for rec in recs], at=music["index"] if music else 0)


def own_exits(d, battle, as_):
    """An exit record back into the battle itself, 0371's (251, 371): the new file."""
    xo, xc = struct.unpack_from("<2I", d, EXITS)
    for k in range(xc):
        if struct.unpack_from("<i", d, xo + EXIT_SIZE * k + 4)[0] == int(battle):
            struct.pack_into("<i", d, xo + EXIT_SIZE * k + 4, int(as_))


def battle(v):
    """A story battle file on a VS map (VS1: a story file draws there, a VS file doesn't): v["battle"]'s
    file with v["map"]'s stage, start points, cans and AI route v["route"] (copied, its nodes set to the
    battles' behaviour 5) for every AI slot; the battle level's own load-list extras off."""
    d, src = read(v["battle"]), read(v["map"])
    starts = take_stage(d, src)
    take_cans(d, src, v)
    # (the portals = the map's: registered at mission init, no node; without the map's half of the Bottom Point was gone
    # (its two halves 1587 apart; user, IG109c ✔))
    take_table(d, src, PORTALS, 64)
    if v.get("map_spawns"):   # (the +116 areas (manager 0x1ebabc; node 124): the map's, the battle's own 124s off. Every Chuo
        take_table(d, src, AREAS, 96)   # mission has one, the moved races had none; not the white square (that was the particles), kept: the map's own)
    r, slot_route = take_routes(d, src, v)
    if v.get("laps"):   # (a race / Death Ball round: the map's lap lists)
        take_lists(d, src, LAPS, 64)
    if v.get("ball"):
        take_table(d, src, BALL, 16)
    if v.get("flags"):
        take_flags(d, src, v)
    take_pause_map(d, src)
    if v.get("stage_loads"):
        take_stage_loads(d, src, v)
    ns = nodes(d)   # (before battle_nodes_off: the battle's first object spawn 98)
    spawns = next((n["index"] for n in ns if n["block"] == 372 and n["type"] == 98), None)
    off = battle_nodes_off(d, v, starts, r, slot_route)
    if v.get("map_spawns"):
        add_map_spawns(d, src, music_node(ns)["index"] if spawns is None else spawns)
    take_out_of_bounds(d, src, v)
    if v.get("level_off"):   # (the battle level's zones / challenges / radio in its blocks off, as tagbattle.host_file)
        b, never = read(v["battle"]), free_signals(d, 1, start=0xf00)[0]
        for h in (380, 388, 396):
            copy_block(d, b, h, never)
    if "as" in v:
        own_exits(d, v["battle"], v["as"])
    return d, off


def garage(spec):
    d = read(GARAGE)
    xo, xc = struct.unpack_from("<2I", d, EXITS)
    for v in spec["variants"]:
        k = int(v["exit"])
        assert k < xc and struct.unpack_from("<i", d, xo + EXIT_SIZE * k)[0] == 252, k
        struct.pack_into("<2i", d, xo + EXIT_SIZE * k + 4, int(v["as"]) % 100 + 300, 0)
    return d


def build(spec_path):
    spec, name, out_dir = open_spec(spec_path)
    files, dats = {GARAGE: garage(spec)}, {}
    for v in spec["variants"]:
        if "battle" in v:
            d, off = battle(v)
            dats[v["as"]] = os.path.join(MISSION_DIR, f"mssn{v['map']}.dat")
            print(f"mssn{v['as']}: battle {v['battle']} on {v['map']}'s map (route {v.get('route', 0)}), {off} nodes off; Garage exit {v['exit']}")
            for em, ex in v.get("entrances", []):   # (the battle's own entrance too)
                e = files.get(em) or read(em)
                retarget(e, ex, v["battle"], v["as"])
                files[em] = e
        else:
            d, off = variant(v)
            dats[v["as"]] = os.path.join(MISSION_DIR, f"mssn{v['stage_of']}.dat")
            print(f"mssn{v['as']}: {v['base']} on {v['stage_of']}'s stage, {off} AI nodes off; Garage exit {v['exit']}")
        files[v["as"]] = d
    write_missions(out_dir, files, "--force" in sys.argv)
    pack_missions(name, out_dir, files, spec.get("quicksave", True),
                  extra=[f"Media/Mission/mssn{m}.dat={p}" for m, p in dats.items()])


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        build(argv[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
