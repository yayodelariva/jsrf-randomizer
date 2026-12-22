"""The tables every draw reads: the vanilla files' facts and the rooms the build adds (seed-independent)."""
import os
import struct

from mission_header import MISSION_DIR
from rando.settings import PRACTICE, YOYO
from rando.missions import SET_04, SEWER_CODE, mission_names, nodes_of, nodes_or_none
from rando.prep.enemies import army_prep, kibo_prep, spot_prep
from rando.prep.clutch import clutch_prep
from rando.prep.drone_marks import drone_prep
from rando.prep.tanks import devices_prep, tanks_prep
from rando.prep.fixes import garam_start_prep, garam_void_prep, gouji_first, lesson_demo_prep, pj_intro_prep, shortcut_prep, tech_prep
from rando.prep.challenges import banner_prep, chal_prep
from rando.prep.tags import tag_variants_prep, tags_prep
from rando.prep.souls import soul_pool
from rando.prep.goals import goals_prep
from rando.prep.tutorial import tutorial_prep
from rando.prep.stats import arch_prep, trick_pools
from rando.prep.names import db_radio_prep, names_prep
from rando.prep.music import DB_MUSIC, db_music
from rando.prep.battles import tagb_prep
from rando.prep.sites import sites_prep


def can_sets(t, read):
    """The missions that share their level's spray cans (t["can_set"]: | 0x80 the Garage, kinds kept in "types")."""
    from items import cans
    from level_doc import STAGES, story_sets
    k = 0
    for stage in sorted(STAGES):
        for ms in story_sets(stage):
            ref = [c[-1] for c in cans(read(ms[0]))]
            if not ref:
                continue
            assert k < 0x80
            t["set_names"][k] = (stage, ms[0])
            for m in ms:
                if int(m) < 1000 and [c[-1] for c in cans(read(m))] == ref:
                    t["can_set"][int(m)] = k | (0x80 if stage == 0 else 0)
            k += 1


def soul_levels(t, read):
    """The levels with graffiti souls: their missions, tape and generated spots."""
    from level_doc import STAGES
    from mission_extras import souls, tape
    from randomizer import story_missions
    level = 0
    for stage in sorted(STAGES):
        ms = [m for m in story_missions(stage) if os.path.exists(os.path.join(MISSION_DIR, f"mssn{m}.bin"))]
        with_souls = [m for m in ms if souls(read(m))]
        if not with_souls:
            continue
        tp = next((tape(read(m))[1] for m in ms if tape(read(m))), None)
        t["tape"][level] = tp
        t["soul_pool"][level] = soul_pool(stage, tp)
        t["level_names"][level] = stage
        for m in with_souls:
            if int(m) < 1000:
                t["soul_set"][int(m)] = level
        level += 1


def check_goal_nodes(t):
    """The goals' recorded nodes are in the shipped file's live +380 list (GC1d)."""
    for g in t["goals"]:
        live = {n["offset"]: n for n in nodes_of(t["rooms"][f"{g['mission']:04d}"]) if n["block"] == 380}
        assert g["and_cnt"] - 4 in live and live[g["and_cnt"] - 4]["type"] == 32, g["mission"]
        assert all(f - 28 in live for f in g["first"]), g["mission"]


def setlists(t, cur):
    """The songs' own setlist codes: set_04 (the Sewage Facility) -> 108, the Death Ball races' (music_table)."""
    for m in mission_names():
        hits = [n for n in nodes_or_none(cur(m)) or () if n["type"] == 197 and n["args"][0] == SET_04]
        if hits:
            d = bytearray(cur(m))
            for n in hits:
                struct.pack_into("<i", d, n["offset"] + 20, SEWER_CODE)
            t["rooms"][m] = bytes(d)
    for m in DB_MUSIC:
        t["rooms"][m] = db_music(cur(m), m)


def practice_end(cur):
    """The Death Ball practice vs Jazz (0515): after the pass and the last radio, condition 0 [0, 120, 130] (save timer 0, reset and
    started by nodes 88 / 85 at the same signal) ended it a minute later (user: make it 0 s): where its 120 is (rando.c
    mission_practice zeroes it in game: a QOL setting since IG60, user)."""
    end = [n for n in nodes_of(cur(PRACTICE)) if n["block"] == 380 and n["type"] == 0 and n["args"][:3] == [0, 120, 130]]
    assert len(end) == 1
    return end[0]["offset"] + 24


def door_sites(t, cur):
    """Level exits' arrows (each door's guide areas in the shipped bytes, kind +156) and the moved story exits' auto-skates."""
    import exitshuffle
    from exits import GATES, GATE_SIZE
    from routes import guides
    t["guides"] = [(int(m), s, guides(cur(m))[g][0] + 156, 0) for m, s, g in exitshuffle.guide_sites()]
    t["guides"] += [(int(m), s, struct.unpack_from("<I", cur(m), GATES)[0] + GATE_SIZE * g, 1)
                    for m, s, g in exitshuffle.gate_point_sites(cur)]   # (flag 1: a pause-map label, 12 + kind / 0)
    t["skates"] = exitshuffle.skate_sites(cur)   # (Same levels: the auto-skates where a story exit moved)


def build_tables():
    """The order matters: a step that grows a node block moves it to the file's end, so every offset is kept after the last one."""
    import bosses
    import chars
    import exitshuffle
    from randomizer import CHAR_LIST, UNLOCK_TABLE, xbe_dwords
    read = lambda m: open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
    t = {"can_set": {}, "soul_set": {}, "tape": {}, "sites": [], "rooms": {}, "set_names": {}, "level_names": {},
         "fights": [], "soul_pool": {}, "tag_set": {}, "tag_levels": {}, "dats": {}}
    cur = lambda m: t["rooms"].get(m) or read(m)
    can_sets(t, read)
    soul_levels(t, read)
    tags_prep(t, read)
    tag_variants_prep(t)   # (replaces the tag missions with layout.py copies: edits before it are lost)
    garam_void_prep(t, read)   # (adds a node to 0361's block 372: before anything keeps a node offset)
    garam_start_prep(t)   # (0360's zones, +372 and +380: before any node offset is kept, too)
    # (Level exits, v0.5, first (its record / start point indices): closed doors opened, story gates out (rando.c door_exit checks
    # them), send-back zones as doors. Before goals_prep: edit_file grows +380 (the new doors' zone conditions), +396, +372, so the
    # goals' AND offsets recorded before it pointed at the old copy of +380: user 2026-12-04, GC1d: Chuo's "Win the fight" / Special
    # Challenge goals never fired, the game's AND kept its 10 inputs (S x 8: every tag) while rando.c wrote the old copy)
    for m in sorted(exitshuffle.rando_map()["edits"]):
        t["rooms"][m] = exitshuffle.edit_file(m, cur(m))
    tech_prep(t)
    pj_intro_prep(t, read)
    goals_prep(t, read)   # (first: it moves node blocks; every node offset below is the shipped file's)
    clutch_prep(t)   # (moves Chapter 7's node blocks too (the hunt's checks / radio): before any node offset is kept)
    tutorial_prep(t, read)   # (0101's +380 / +388 nodes by vanilla index: before the marks tools)
    # (the marks tools (test builds) next: they move every mission's entry / group / +388 blocks (grow_block copies a
    # block to the end) and ran last, so the offsets recorded before them (the unlock / talk sites, the banners, the
    # Noise Tank entries) pointed at the old copies: Dogenzaka's centre banner stayed vanilla in IG61 (user); their
    # own records are indices and appended data, which later grows keep)
    shortcut_prep(t, read)
    check_goal_nodes(t)
    drone_prep(t, read)
    devices_prep(t, read)
    setlists(t, cur)
    t["practice"] = practice_end(cur)
    tagb_prep(t, read)   # (vanilla-based new files; before the scans below: their gang sites and rooms)
    t["gw"] = []   # (Clutch's Graffiti Wars round (gw_prep) removed, user 2026-12-05: "make it the vanilla mission where you have to chase him")
    sites_prep(t, cur, read)
    t["unlock_table"], t["char_list"] = xbe_dwords(UNLOCK_TABLE, 14), xbe_dwords(CHAR_LIST, 24)
    t["tr_pool"] = sorted({t["char_list"][p] for p in t["unlock_table"] if p >= 0})
    t["starters"] = [i for i in range(len(chars.IDS)) if i != YOYO]
    t["names"] = [n for _, n in chars.IDS]
    arch_prep(t)
    chal_prep(t, read)
    banner_prep(t, read)
    tanks_prep(t, read)
    lesson_demo_prep(t, read)
    army_prep(t, read)
    spot_prep(t, read)
    kibo_prep(t, cur, read)
    bosses.prep(t, cur, read)   # (Bosses, v0.8: every pool boss fitted to the 4 fights, bosses.py; BS1 the bench, BS2 the row)
    t["trick_pools"] = trick_pools()
    names_prep(t, cur, read)
    db_radio_prep(t, cur)
    gouji_first(t, cur)
    door_sites(t, cur)
    return t


_TABLES = None


def tables():
    """{can_set: {m: set}, soul_set: {m: level}, tape: {level: xyz}, sites: [(m, kind, value, off)],
    rooms: {m: edited mission bytes}, node_pool, tr_pool, starters, unlock_table, char_list,
    names, set_names: {set: (stage, first mission)}, level_names: {level: stage}}"""
    global _TABLES
    _TABLES = _TABLES or build_tables()
    return _TABLES
