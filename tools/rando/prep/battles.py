"""Build time: tag / flag battles, races, Death Ball and the Graffiti Wars round."""
import os
import struct

from mission_header import MISSION_DIR
from build_options import OPTIONS
from rando.settings import F_DBALL, F_FLAGB, F_RACES, F_TAGB, RD_TAGB
from rando.missions import NEVER, SET_04, SEWER_CODE, win_spot
from rando.prep.chapter8 import ch8_park
from rando.prep.music import db_music


def tagb_prep(t, read):
    """The story tag battles in other levels: per battle a new file per host level (tagbattle.plan:
    the battle's logic, exits, header masks and spawn args in the host's level, routes, AI starts; on a
    VS map the battle's own file on the map, tagbattle.make_file), shipped as rooms with the host's .dat; rando.c rd_tagb (rando_exit points the battle's entrance
    at the seed's file). The Sewage set_04 music code as the other files' (SEWER_CODE)."""
    import deathball
    import flagbattle
    import tagbattle
    from events import nodes
    t["tagb"], t["tagb_files"] = [], {}
    import racebattle
    for mod, feat in ((tagbattle, F_TAGB), (flagbattle, F_FLAGB), (deathball, F_DBALL), (racebattle, F_RACES)):   # (the flag battles, the Death Ball rounds, the races: the same table)
        pf = mod.plan_files()
        for b, em, ex, files in mod.plan():
            t["tagb"].append((int(b), int(em), ex, [int(f) for f in files], feat))
            for f in files:
                if f == b:
                    continue
                b_, h = pf[f]
                d = mod.make_file(b, h, f)
                for n in nodes(d):
                    if n["type"] == 197 and n["args"][0] == SET_04:
                        struct.pack_into("<i", d, n["offset"] + 20, SEWER_CODE)
                d = bytearray(db_music(d, b))
                t["rooms"][f] = bytes(d)
                t["dats"][f] = os.path.join(MISSION_DIR, f"mssn{h}.dat")
                t["tagb_files"][f] = b
    assert len(t["tagb"]) < RD_TAGB
    # (Death Ball round 3 in another level: its win's end 227 [67] plays e067, the stadium's scene, and black-screened
    # there with the music on (user, IG63, the Sewage Regulatory District 0577): the moved files exit at once to 0514
    # (the Terror Drone fight). IG64-65 also played e067 at 0514's load (story flag 0x4f9, trchallenge.jet_scene) and
    # still crashed at the finish (user, IG65, seed 8b8b8267); IG66 with 0514 vanilla too (user): so the exit, a 230
    # there: now the 229 rounds 1 / 2 leave by (round3_exit); 0514 stays vanilla (no win scene in a moved round 3))
    moved = [f for f, b in t["tagb_files"].items() if b == ROUND3]
    for f in moved:
        t["rooms"][f] = round3_exit(t["rooms"][f])
    for f, b in t["tagb_files"].items():   # (after round3_exit: its new 229 too)
        t["rooms"][f] = win_spot(t["rooms"][f], read(os.path.basename(t["dats"][f])[4:8]))
    win_next(t, read)
    if OPTIONS.on("fight_bench"):
        ch8_park(t, read)


def gw_prep(t, read):
    """Clutch souls, the round (user, 2026-11-13: after the hand-in, Graffiti Wars on a random one of the 3 VS maps vs
    the character in Clutch's place, 1 minute; win -> on toward the FRZ, lose -> retry): gwbattle.make_file per map as
    a new Chapter 7 file (the highest free codes), shipped as a room with the map's .dat and scanned with the tag
    battles' files (its CPU, node 73 [1, 20], is a rival site: the seed's pick). rando.c: mission_clutch points 0700's
    hand-in exit (6, (251, 701)) at the seed's file and drops its +0x79 (the hiding cycle never starts), and makes the
    cycle's timer nodes inert; gw_frame sets W / L at time-up from the tag scores."""
    import gwbattle
    have = {p[4:8] for p in os.listdir(MISSION_DIR) if p.startswith("mssn") and p.endswith(".bin")} | set(t["rooms"])
    free = [f"07{c:02d}" for c in range(99, 10, -1) if f"07{c:02d}" not in have]   # (73-99 are the other battles')
    assert len(free) >= len(gwbattle.MAPS)
    t["gw"] = []
    # (GW14, user: the win's spawn in Kibogaoka = their reading, inside Clutch's talk spot 0 (box x 119-219, z -210..-110):
    # a new start point in 0740, the rounds' exit 0 -> it; rando.c gw_talk pulls RT there for the join's talk)
    from trchallenge import player_start
    kg = bytearray(t["rooms"].get("0740") or read("0740"))
    k740 = player_start(kg, GW_WIN_SPAWN)
    t["rooms"]["0740"] = bytes(kg)
    for gmap, f in zip(gwbattle.MAPS, free):
        d, sig = gwbattle.make_file(gmap, f)
        xo = struct.unpack_from("<I", d, 404)[0]
        assert struct.unpack_from("<3i", d, xo) == gwbattle.WIN_EXIT
        struct.pack_into("<i", d, xo + 8, k740)
        t["rooms"][f] = bytes(d)
        t["dats"][f] = os.path.join(MISSION_DIR, f"mssn{gmap}.dat")
        t["tagb_files"][f] = "0743"   # (Clutch's encounter: no gang there)
        t["gw"].append((int(f), int(gmap), sig["W"], sig["L"], sig["G"], sig["T"]))


GW_WIN_SPAWN = (124.5, 120.0, -162.2, 89.1)   # (the round's win -> Kibogaoka 0740 here: user's QS reading, x y z angle)
ROUND3, ROUND3_SCENE = "0513", 67


def round3_exit(data):
    """A moved Death Ball round 3: its win's scene end 227 [67] (on +0x640 -0x648, out +0x648) becomes the
    chapter-end exit 229 [0, 6, 15, 0, 10] (record 0: 251 -> 0514), as rounds 1 / 2 leave their moved files (their
    win's 229, ✔ IG59u); the vanilla exit after it (230 on +0x648) waits for NEVER. (IG64-66 made it a 230 [0]:
    still a black screen at the finish in 0577, user)"""
    from events import nodes, write_list, ON
    d = bytearray(data)
    ns = [n for n in nodes(d) if n["block"] == 396]
    win = next(n for n in ns if n["type"] == 227 and n["args"][0] == ROUND3_SCENE)
    ex = next(n for n in ns if n["type"] == 230 and n["A"] == [0x648 | ON])
    struct.pack_into("<6i", d, win["offset"] + 16, 229, 0, 6, 15, 0, 10)   # (args[3] = the record)
    write_list(d, ex, "A", [NEVER | ON])
    return bytes(d)


def win_next(t, read):
    """After a win the next mission loads the battle's own level (exit 251, the level, -1). Start point -1 leaves the player where
    they finished the fight (vanilla too, user): in a moved battle a place in the host's level, out of bounds in the next (user,
    IG75, seed 17d1b5ce: 0472 in Sky Dinosaurian Square, x 2400 in the Skyscraper District's map). Such an exit now names start
    point 0, the next mission's Graffiti Stop (user; checked here). 251 honours a start point: vanilla (251, 472, 0), game slot 0x4d."""
    from events import nodes
    from exits import EXITS, SIZE, exits, loaded_mission
    from mission_bin import tag_objects
    for f, b in t["tagb_files"].items():
        van = read(b)
        for n in nodes(van):
            if n["block"] != 396 or n["type"] != 229:
                continue
            rec = n["args"][3]
            kind, m, entry = exits(van)[rec]
            if kind != 251 or entry != -1:
                continue
            d = read(loaded_mission(b, m))
            xyz = struct.unpack_from("<3f", d, struct.unpack_from("<I", d, 60)[0] + 8)
            stops = [struct.unpack_from("<3f", d, o["trigger_matrix"] + 48) for o in tag_objects(d) if o["trigger_box"]]
            # (a challenger's race won goes back into the vanilla race file (racebattle.win_home): its start point 0, the race's start)
            assert m == int(b) or any(sum(abs(a - c) for a, c in zip(xyz, p)) < 8 for p in stops), (b, m, xyz, stops)
            mv = bytearray(t["rooms"][f])
            rec = next(k["args"][3] for k in nodes(mv) if k["block"] == 396 and k["type"] == 229 and k["index"] == n["index"])   # (racebattle.win_home moves it)
            eo = struct.unpack_from("<I", mv, EXITS)[0] + SIZE * rec
            assert struct.unpack_from("<3i", mv, eo) == (kind, m, -1), (f, b)
            struct.pack_into("<i", mv, eo + 8, 0)
            t["rooms"][f] = bytes(mv)
