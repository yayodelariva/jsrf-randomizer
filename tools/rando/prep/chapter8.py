"""Build time: Chapter 8 Custom."""
import math
import os
import struct

from events import ON, append, free_signals, grow_block, node, radio_node, radio_text, write_list
from mission_header import MISSION_DIR
from build_options import OPTIONS
from rando.settings import LOAD_DIR
from rando.missions import NEVER, RADIO_FROM, nodes_of, win_spot

CH8_MISSION = "0812"
CH8_FILES = (11, 10, 12, 18)   # (FB3: Barricad 17 out: no boss or 0812 prop fetches it, FB2 all-b ✔ 2026-12-01, 905 KB back; (the claw guy, the flame chick, the Terror Drone; not KIND_FILES[12]'s Hayashi, 571 KB: [D] only his own class reads it, 0xdcbf5; user: IG78 ran out of memory)
# first placement, by the stage's ground-level start points (user can mark better ones): (claw guy path, flame chick nodes, drone line)
# (the claw guy: the user's 8 marks, height too. His records are claw targets that must lie on a surface, as vanilla 0816's do: the wall ones moved onto
# the wall + 1 unit in (a mark is the skater's spot, 3-7 off it). Order 1 2 3 4 5 7 8 6: every leg clear of the stage's collision; the marks' 8 -> 1 isn't. enemies.md)
CH8_ARM = ((925.0, -2.0, -532.0), (1070.8, 71.7, -679.9), (968.4, -2.0, -1027.7), (837.1, 82.8, -897.9), (726.0, 152.0, -443.8), (523.0, -2.0, -635.0), (700.0, 130.0, -819.4), (684.0, 70.0, -646.0))
# (the flame chick and the drone: the user's marks in 0812, x y z, marks-Update.png)
CH8_FIRE = ((17.0, -2.0, -806.0), (17.0, -1.0, -1005.0), (215.0, 0.0, -1018.0), (215.0, 0.0, -819.0), (413.0, -2.0, -811.0), (418.0, -1.0, -1001.0))
# (one entry a drone, as the Drone marks tool's: the user's marks, DRONES.png; the 1st's last point chosen off the line, its legs clear, so it comes back on a line of its own; the 2nd has 3 points, the 4th repeats its first, as the tool's drones cycle theirs)
CH8_DRONES = (((926.0, -2.0, -394.0), (930.0, -2.0, -134.0), (933.0, -2.0, 78.0), (1000.0, -2.0, -150.0)),
              ((565.0, -2.0, 40.0), (312.0, -2.0, 98.0), (146.0, -2.0, 127.0), (565.0, -2.0, 40.0)))
CH8_RADIO_DELAY = 30   # (seconds after Gouji's first radio's 3 s; a spare 2.5 s)
CH8_RADIO_TEXT = "Take out every last one$nof them!"
CH8_ONLY_FILES = {"arm": (11, 17, 18), "fire": (10, 17, 18), "drone": (12, 1, 17, 18)}   # (drone: Hayashi's file back, as 0514)


def stage_tour_list(t):
    """The stage tour (spec "stage_tour", user), stages 50 51 41 52 54 53 28 40: the story's own missions, and on a VS stage a shipped battle
    file on it (Tag battles / Death Ball: an unchanged VS file draws black, user IG95, as TB2v)."""
    import fights as F
    out = []
    for st, own in ((50, None), (51, None), (41, 880), (52, None), (54, None), (53, None), (28, 596), (40, 890)):
        out.append(own or int(next(f for f in sorted(t["tagb_files"]) if F.stage_of(t["rooms"][f]) == st)))
    return out


def ch8_fire():
    """The flame chick's route: CH8_FIRE, or a test spec's."""
    if OPTIONS.on("ch8_fire_fall"):   # (test only, IG88: she spawns on the far record and walks ~70000, ~10.5 minutes at 1.85 a frame, to the one nearest the player, with no floor: enemies.md "Falling")
        return ((5000.0, -2.0, 75000.0), (5000.0, -2.0, 5000.0))
    if OPTIONS.on("ch8_fire_oob"):   # (test only, user: the flame chick's whole route far outside the map, no floor under her: does it crash the game?)
        return tuple((5000.0 + x, -2.0, 5000.0 + z) for x, z in ((0, 0), (0, 100), (0, 200), (0, 300)))
    return CH8_FIRE


def ch8_files():
    only = OPTIONS.value("ch8_only")
    return CH8_ONLY_FILES[only] if only else CH8_FILES


def ch8_entries(d, read, arm_pts, ring, drones):
    """The claw guy's, the flame chick's and the Terror Drones' entries for d: {"arm", "fire", "drone": 20 bytes an entry}."""
    import fights as F
    arm_area = next(bytes(read("0816")[e["area"]:e["area"] + F.AREA]) for e in F.entries(read("0816")) if e["kind"] == 11)
    fire_area = next(bytes(read("0872")[e["area"]:e["area"] + F.AREA]) for e in F.entries(read("0872")) if e["kind"] == 10)
    def dist(a, b):
        return math.hypot(a[0] - b[0], a[-1] - b[-1])
    arm = b"".join(struct.pack("<6f", *p, 0.0, math.dist(p, arm_pts[(i + 1) % len(arm_pts)]), 0.0) for i, p in enumerate(arm_pts))
    # (no duplicate records, and a huge distance from the last back to the first: fn_d8440's step doesn't wrap, so going forward from the last
    # record her index runs off the list. user saw her at the drone, the bytes after her list; with this the shorter way is never over the end. enemies.md)
    ring = list(ring)
    fire = bytearray()
    for i, p in enumerate(ring):
        pts = [(p[0] + dx, p[1], p[2] + dz) for dx, dz in ((80, 0), (-80, 0), (0, 80), (0, -80))]
        off = append(d, b"".join(struct.pack("<3f", *q) for q in pts))
        fire += struct.pack("<4fII", p[0], p[1], p[2], dist(p, ring[i + 1]) if i + 1 < len(ring) else 1000000.0, len(pts), off)
    return {"arm": struct.pack("<5I", 11, 0, append(d, arm_area), len(arm_pts), append(d, arm)),
            "fire": struct.pack("<5I", 10, 0, append(d, fire_area), len(ring), append(d, bytes(fire))),
            "drone": b"".join(struct.pack("<5I", 12, 5, 0, len(r), append(d, b"".join(struct.pack("<3f", *p) for p in r))) for r in drones)}


def ch8_park(t, read):
    """The fight bench's variation "park" (FB14, test only): the Zero Beat fight with Gouji's tower in Raden Park (ch8_pool.PARK):
    0812's file on the VS map as the Tag battles row's (vsmap.battle, TB3c's recipe) under a free Chapter 8 number, with every pool
    entry; rando.c rando_exit sends the Garage's exit to 0812 there, mission_ch8 writes the pick. Its scenes (Shibuya's) are off;
    the win leaves to 0811, at that file's start point 0."""
    import ch8_pool as P
    import fights as F
    import vsmap
    from tagbattle import VS_CANS, VS_LINE
    have = {p[4:8] for p in os.listdir(MISSION_DIR) if p.startswith("mssn") and p.endswith(".bin")} | set(t["rooms"])
    f = next(f"08{c:02d}" for c in range(93, 10, -1) if f"08{c:02d}" not in have)
    d, _ = vsmap.battle({"battle": CH8_MISSION, "map": P.PARK_MAP, "route": 1, "route_sections": VS_LINE[P.PARK_MAP], "slot_routes": {"2": 0},
                         "level_off": True, "as": f, "cans_src": VS_CANS[P.PARK_MAP]})
    so = struct.unpack_from("<I", d, 60)[0]   # (the player on the deck)
    x, y, z, deg = P.PARK_START
    ang = round(deg / 360 * 65536)
    struct.pack_into("<3f3i", d, so + 8, x, y, z, 0, ang - 65536 if ang > 32767 else ang, 0)
    tower = F.entries(d)[0]
    assert tower["kind"] == 21
    struct.pack_into("<3f", d, tower["list"], *P.PARK_TOWER)
    never = free_signals(d, 1, start=NEVER)[0] | ON
    for n in nodes_of(d):   # (the entry scenes 97 / 119 / 120)
        if n["block"] == 372 and n["type"] == 227:
            write_list(d, n, "A", [never])
    # (the loads: no scenes, cars or pedestrians; free slots for the pick's enemy files)
    lo, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    recs = [bytes(d[lo + 32 * k:lo + 32 * k + 32]) for k in range(cnt)]
    recs = [r for r in recs if struct.unpack_from("<I", r)[0] not in (7, 9, 12)]
    recs = [r for k, r in enumerate(recs) if r[:8] not in [q[:8] for q in recs[:k]]]   # (0812's two pause map sets are both the park's now)
    struct.pack_into("<2I", d, LOAD_DIR, append(d, b"".join(recs) + bytes(32 * 8)), len(recs))
    F.build_nav(d, [{"lo": P.PARK.grid[0], "hi": P.PARK.grid[1]}])
    d = bytearray(win_spot(bytes(d), read(P.PARK_MAP)))
    xo = struct.unpack_from("<I", d, 404)[0]
    assert struct.unpack_from("<3i", d, xo) == (253, 811, -1)
    struct.pack_into("<i", d, xo + 8, 0)
    t["rooms"][f] = bytes(d)
    t["dats"][f] = os.path.join(MISSION_DIR, f"mssn{P.PARK_MAP}.dat")
    t["tagb_files"][f] = CH8_MISSION   # (its gang: the seed's Zero Beat stand-ins)
    t["ch8_park"] = (int(f),)


def ch8_park_enemies(t, read):
    """The park's enemies, after the scans (from ch8_prep): the Fights row would take its cops for a story fight's and swap them."""
    import ch8_pool as P
    import fights as F
    f = f"{t['ch8_park'][0]:04d}"
    d = bytearray(t["rooms"][f])
    es = ch8_entries(d, read, P.PARK_ARM, P.PARK_FIRE, P.PARK_DRONES)
    es = [e[o:o + 20] for e in es.values() for o in range(0, len(e), 20)]
    es += P.tank_entries(d, read, append, P.PARK) + [P.akumu_entry(d, read, append, P.PARK)] + P.extra_entries(d, read, append, P.PARK)
    es += P.ground_entries(d, read, append, P.PARK)
    assert len(es) == len(P.KEYS)
    first = grow_block(d, 76, 20, es)
    g = grow_block(d, 92, 8, [struct.pack("<2I", append(d, struct.pack(f"<{len(es)}I", *range(first, first + len(es)))), 0)])
    F.spawn_node(d, g, extra_ins=(0x2d1,))
    s = free_signals(d, 1, start=F.SPAWNED_BASE)[0]   # (the win: the group beaten too, as ch8_prep's)
    grow_block(d, 380, 84, [node([s], [s | ON], 13, [0, g], d)])
    s2 = ch8_drones(d, g, first)
    win = next(n for n in nodes_of(d) if n["block"] == 380 and n["type"] == 32 and (0x4a8 | ON) in n["B"])
    n = len(win["A"]) + 1
    write_list(d, win, "A", [*win["A"], s | ON, s2 | ON])   # (the last: only the fight with the 2 drones counts it, rando.c fight_bench_park)
    struct.pack_into("<I", d, win["offset"] + 4, n)
    t["rooms"][f] = bytes(d)
    t["ch8_park"] = (int(f), g, first)


def ch8_drones(d, g, first):
    """Two Terror Drones one after the other (FB15, user 2026-12-16: fight 9 averaged 51 FPS, fights with 6-7 other extras 59-60): groups
    g + 1 (the first drone, spawned at load) and g + 2 (the second, spawned once the first is beaten), both count 0 in the file;
    rando.c ch8_drones moves the pick's two drones into them. Returns the signal "the second is beaten": the win's last input,
    counted only by that fight. (Condition 13 is false for a group not spawned yet: its runtime list is 0.)"""
    import fights as F
    from ch8_pool import KEYS
    g1, g2 = (grow_block(d, 92, 8, [struct.pack("<2I", append(d, struct.pack("<I", first + KEYS.index(k))), 0)]) for k in ("drone1", "drone2"))
    assert (g1, g2) == (g + 1, g + 2)
    def beaten(k, s):
        grow_block(d, 380, 84, [node([s], [s | ON], 13, [0, k], d)])
    F.spawn_node(d, g1, extra_ins=(0x2d1,))
    s1 = free_signals(d, 1, start=F.SPAWNED_BASE)[0]
    beaten(g1, s1)
    F.spawn_node(d, g2, extra_ins=(s1 | ON, 0x2d1))
    s2 = free_signals(d, 1, start=F.SPAWNED_BASE)[0]
    beaten(g2, s2)
    return s2


def ch8_prep(t, cur, read):
    """Chapter 8 "Custom": the Zero Beat fight also has a claw guy, a flame chick and a Terror Drone (user). 0812 gets their entries in
    a group of its own, count 0, spawned at load (fights.spawn_node), and 6 more free load slots; rando.c mission_ch8 turns them on.
    They aren't needed for the win."""
    import fights as F
    from fights import spawn_node
    d = bytearray(cur(CH8_MISSION))
    only = OPTIONS.value("ch8_only")
    es = ch8_entries(d, read, CH8_ARM, ch8_fire(), CH8_DRONES)
    es = [es[only]] if only else list(es.values())
    es = [e[o:o + 20] for e in es for o in range(0, len(e), 20)]   # (each drone an entry of its own)
    pooled = not only   # (every build since FB13, user 2026-12-15: the seed picks one of ch8_pool.POOL's fights; the bench (FIGHT_BENCH) by hand)
    if pooled:   # (the pool's entries after these 4 (arm, fire, drone 1, drone 2), ch8_pool.KEYS order)
        import ch8_pool as P
        es += P.tank_entries(d, read, append) + [P.akumu_entry(d, read, append)] + P.extra_entries(d, read, append) + P.ground_entries(d, read, append)
        # (Hayashi's and the squads' movement grid, FB12: mission_ch8 makes a traffic node (372 / 166), which Chapter 8 Custom turns off
        # anyway, its switch-on node (160): growing block 372 would leave the Zero Beats' recorded sites (372 / 73) in the old copy)
        idx = F.build_nav(d, [{"lo": P.GRID[0], "hi": P.GRID[1]}], switch=False)[0]
        t["ch8_nav"] = (next(n["offset"] for n in nodes_of(d) if n["block"] == 372 and n["type"] == 166), idx)
        assert len(es) == len(P.KEYS)
    first = grow_block(d, 76, 20, es)
    if pooled:   # (per pick 32 bytes: name[12], file count, files[7], entry count, entries[11]; rando.c struct fb_pick)
        fb = bytearray()
        for name, keys, files, words in P.POOL:
            ents = [first + P.KEYS.index(k) for k in keys]
            assert len(name) < 12 and len(files) <= 7 and len(ents) <= 11 and max(ents) < 256 and len(words) < 48, name
            fb += name.encode().ljust(12, b"\0")[:12] + bytes([len(files), *files]).ljust(8, b"\0") + bytes([len(ents), *ents]).ljust(12, b"\0")
        t["ch8_fb"] = bytes(fb)
        t["ch8_air"] = (first + P.KEYS.index("jet0"), first + P.KEYS.index("heli0"))
        t["ch8_words"] = b"".join(p[3].encode().ljust(48, b"\0") for p in P.POOL)
    g = grow_block(d, 92, 8, [struct.pack("<2I", append(d, struct.pack(f"<{len(es)}I", *range(first, first + len(es)))), 0)])
    t["ch8_n"] = len(es)
    spawn_node(d, g, extra_ins=(0x2d1,))   # (not after the win, as the fight's own nodes)
    off, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    grow_block(d, LOAD_DIR, 32, [bytes(32)] * max(len(ch8_files()), 8), at=cnt)
    struct.pack_into("<I", d, LOAD_DIR + 4, cnt)
    t["ch8_never"] = append(d, struct.pack("<I", NEVER | 0x80000))   # (a list of one signal no node sets: the cars' nodes, below)
    assert not any((v & 0x7FFFF) == NEVER for n in nodes_of(d) for v in n["A"] + n["B"])
    # (user: the goal needs every extra enemy beaten too: condition 13 on their group, a latch; the win's AND gets it in a list of its own, mission_ch8 turns it on)
    s = free_signals(d, 1, start=F.SPAWNED_BASE)[0]
    grow_block(d, 380, 84, [node([s], [s | ON], 13, [0, g], d)])
    s2 = ch8_drones(d, g, first) | ON if pooled else 0
    win = next(n for n in nodes_of(d) if n["block"] == 380 and n["type"] == 32 and (0x4a8 | ON) in n["B"])
    t["ch8_and"] = append(d, struct.pack(f"<{len(win['A']) + 2}I", *win["A"], s | ON, s2))   # (s2: past the count, but for the fight with the 2 drones)
    t["ch8_and_n"] = len(win["A"]) + 1
    # (the bench's variation "no Zero Beats": the same without their two "beaten" signals)
    solo = [v for v in win["A"] if v not in (0x640 | ON, 0x648 | ON)]
    assert len(solo) == len(win["A"]) - 2
    t["ch8_and2"] = (append(d, struct.pack(f"<{len(solo) + 2}I", *solo, s | ON, s2)), len(solo) + 1)
    # (user: DJ K tells the player, after Gouji's radios: they end ~30.5 s after the fight starts (user, frames 6167 to 8000). Node 87's timer is one for the mission, so ours starts
    # when node 19's 3 s are over (-0x380) and runs CH8_RADIO_DELAY more; the file's input is the never list, mission_ch8 gives it the real one)
    dn, show = free_signals(d, 2, start=F.SPAWNED_BASE)
    at = next(n["index"] for n in nodes_of(d) if n["block"] == 388 and n["type"] == 140)
    msg = radio_node(d, show, radio_text(CH8_RADIO_TEXT), read(RADIO_FROM))
    delay = struct.pack("<4Ii16i", t["ch8_never"], 1, append(d, struct.pack("<2I", dn | ON, show | ON)), 2, 87, CH8_RADIO_DELAY, *([0] * 15))
    grow_block(d, 388, 84, [delay, msg], at=at)
    t["ch8_radio"] = append(d, struct.pack("<4I", 0x378 | ON, 0x380, dn, 0x2d1))
    t["rooms"][CH8_MISSION] = bytes(d)
    t["ch8_group"] = g
    if OPTIONS.on("fight_bench"):
        ch8_park_enemies(t, read)
