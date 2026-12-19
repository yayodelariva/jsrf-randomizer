#!/usr/bin/env python3
"""Story races moved to the VS race maps (docs/rivals.md "Races"; user, 2026-11-11: "races should pull a racing map from
the pool, vs mode has all of them and ai routes for them as well").

As deathball.py: per race a file per pool map, its own level = the vanilla file. A map's file = the race's own file on
the map (vsmap.battle): the map's stage, start points, cans, pause map, stage loads and placed-object groups, its lap
lists (+204: checkpoints, nodes 116) and a copy of the map's CPU route (route 1 of its Race vs CPU file 21x0) for each
of the race's AI slots (slot k's at k - 1), its behaviour (the VS CPU's) -> the race's own route's for that slot.
The race's logic (+380 / +388 / +396, the battle level's own nodes off as the other battles), exits (its retry -> the
new file), characters and start screen stay.

Usage:
  racebattle.py build <spec.json>   {"name": "RC1", "race": "0112", "host": "2130", "as": "0173", "quicksave": true}
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import tagbattle  # noqa: E402
import vsmap  # noqa: E402
from deathball import main_mode, set_slot_modes  # noqa: E402
from battle_blocks import EXITS, EXIT_SIZE, LOADS, read  # noqa: E402
from mission_header import stage_of  # noqa: E402
from events import append, nodes  # noqa: E402

# the story races (not the Death Ball rounds: deathball.py) and their entrance (mission, exit record: (251, race))
BATTLES = {"0112": ("0110", 3), "0232": ("0230", 3), "0721": ("0720", 3), "0921": ("0920", 3),
           "0666": ("0665", 1), "0766": ("0765", 1), "0866": ("0865", 1), "0966": ("0965", 1),
           "0671": ("0670", 2), "0771": ("0770", 2), "0871": ("0870", 2), "0971": ("0970", 2),
           "0746": ("0745", 1), "0846": ("0845", 1), "0946": ("0945", 1)}
# stage -> its Race vs CPU file (rivals.md "The VS-mode maps as hosts": slot 1 on route 1)
VS_HOSTS = {11: "2130", 23: "2140", 32: "2100", 33: "2150", 53: "2120", 54: "2110"}
VS_ROUTE = 1
# stage -> another VS file of the stage whose stage-object set (load kind 6, Media\StgObj) the races take: the map's Race
# vs CPU file has none (VS-only files load none, rivals.md), so a moved race kept its own level's (0232: Chuo's (6, 9)) on
# the Secondary Stadium; the Death Ball rounds there load the stage's (6, 6) (its Ball Hog file 2311) and work. User,
# 2026-11-26: v0.2 crashed at the race map screen's A, 0232 (Poison Jam, Ch2) on the Secondary Stadium (seeds 125d76d7, acfe6390)
STAGE_OBJ_FROM = {54: "2311"}
NAMES = {53: "Sewage Regulatory District", 54: "Secondary Stadium"}   # (the VS-only maps; the others: level_doc.STAGES)
# (test only, spec "stadium_test", SS2 2026-12-09: the Secondary Stadium races black-screened (a tester, v0.7: 0721 -> 0799,
# a broken object in the draw). The stadium files that work (the Death Ball rounds, 2311) load (16, 0) and no (7, n); the
# moved races (7, 1) and no (16, 0). One variant per race: A = drop 7 + add 16 (the Death Ball's), B = add 16, C = drop 7)
STADIUM_TEST = {}
STADIUM_VARIANTS = {"A": (True, True), "B": (False, True), "C": (True, False), "V": (False, False)}   # (drop (7, n), add (16, 0);
# V = v0.7's loads, SS2b: the tester's crash setup again, to test the cutscene skip (user: SS2's C + skip worked))
# (header +8, the global HUD mask: 0x40000000 = the race timer (fn_ff390: gauge +0x128, Test Runs' too); kept: off (IG109b)
# the finish showed a white 0:00:00, its time read from that gauge; user: "bring the timer back")
FREE_CODES = list(range(73, 100)) + list(range(50, 73)) + list(range(11, 50))   # (Ch 7 / 9 need more than 73-99)


def levels():
    """Every stage a race can be held on (the VS race maps + Dogenzaka, the Ch1 / Ch7 / Ch9 races' own)."""
    return sorted(set(VS_HOSTS) | {12})


def levels_of(race):
    """The race's pool, in rd_tagb's file order: its own level (the vanilla file) and every VS race map on another stage."""
    own = stage_of(read(race))
    return [st for st in levels() if st == own or st in VS_HOSTS]


def host_of(st):
    return VS_HOSTS[st]


def make_file(race, host, as_):
    b, m = read(race), read(host)
    slots = {n["args"][0]: n["args"][1] for n in nodes(b) if n["block"] == 372 and n["type"] == 75}
    modes = {k: main_mode(b, r) for k, r in slots.items()}
    v = {"battle": race, "map": host, "level_off": True, "laps": True, "stage_loads": True,
         "route_table": [(k, VS_ROUTE) for k in sorted(slots)], "route_mode": 0, "route_from": (), "as": as_,
         "map_spawns": True, "story_particles": True}
    d, _ = vsmap.battle(v)
    stage_obj(d, stage_of(m))
    if stage_of(m) == 54:   # (SS3: every stadium race = variant A, the Death Ball's loads; SS2 ✔ A, B and C, user 2026-12-09)
        stadium_loads(d, *STADIUM_VARIANTS[STADIUM_TEST.get(race, "A")])
    win_home(d, race, as_)
    set_slot_modes(d, dict.fromkeys(modes, main_mode(m, VS_ROUTE)), modes)
    return d


def stadium_loads(d, drop7, add16):
    """STADIUM_TEST: the load list without kind 7 / with 2311's (16, 0) record (a new list at the file's end)."""
    lo, lc = struct.unpack_from("<2I", d, LOADS)
    recs = [bytes(d[lo + 32 * i:lo + 32 * i + 32]) for i in range(lc)]
    if drop7:
        recs = [r for r in recs if struct.unpack_from("<I", r)[0] != 7]
    if add16 and not any(struct.unpack_from("<I", r)[0] == 16 for r in recs):
        src = read("2311")
        so, sc = struct.unpack_from("<2I", src, LOADS)
        recs.append(next(bytes(src[so + 32 * i:so + 32 * i + 32]) for i in range(sc) if struct.unpack_from("<I", src, so + 32 * i)[0] == 16))
    struct.pack_into("<2I", d, LOADS, append(d, b"".join(recs)), len(recs))


def stage_obj(d, st):
    """The stage's own stage-object set (load kind 6) for a map whose race file has none (STAGE_OBJ_FROM)."""
    if st not in STAGE_OBJ_FROM:
        return
    src = read(STAGE_OBJ_FROM[st])
    so, sc = struct.unpack_from("<2I", src, LOADS)
    arg = next(struct.unpack_from("<I", src, so + 32 * i + 4)[0] for i in range(sc) if struct.unpack_from("<I", src, so + 32 * i)[0] == 6)
    lo, lc = struct.unpack_from("<2I", d, LOADS)
    hit = [i for i in range(lc) if struct.unpack_from("<I", d, lo + 32 * i)[0] == 6]
    assert len(hit) == 1, "a race file with no stage-object load"
    struct.pack_into("<I", d, lo + 32 * hit[0] + 4, arg)


def win_home(d, race, as_):
    """The challengers' races (Jazz x66, Soda x71, Cube x46) win and retry through one record, (251, race, -1): the
    win reloads the race's own level. In the moved file vsmap.battle pointed it at the new file (the VS map): the win
    (end 229, its record args[3]) gets its own copy, still the vanilla race (its own level)."""
    xo, xc = struct.unpack_from("<2I", d, EXITS)
    for n in nodes(d):
        if n["block"] != 396 or n["type"] != 229:
            continue
        k = n["args"][3]
        if struct.unpack_from("<i", d, xo + EXIT_SIZE * k + 4)[0] != int(as_):
            continue
        rec = bytearray(d[xo + EXIT_SIZE * k:xo + EXIT_SIZE * (k + 1)])
        struct.pack_into("<i", rec, 4, int(race))
        xs = bytes(d[xo:xo + EXIT_SIZE * xc]) + bytes(rec)
        xo = append(d, xs)
        struct.pack_into("<2I", d, EXITS, xo, xc + 1)
        struct.pack_into("<i", d, n["offset"] + 20 + 12, xc)
        xc += 1


def plan():
    """[(race, entrance mission, exit, [file per levels_of(race) level])]: new files at the chapter's free level codes
    after every other battle's."""
    import deathball
    import flagbattle
    used = {f for mod in (tagbattle, flagbattle, deathball) for _, _, _, files in mod.plan() for f in files}
    return tagbattle.plan_free(BATTLES, levels_of, used, FREE_CODES)


def plan_files():
    return tagbattle.new_files(plan(), levels_of, host_of)


def build(spec_path):
    tagbattle.build_moved(spec_path, "race", BATTLES, make_file, "race {b} on {h}")


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
