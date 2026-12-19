"""The tables into the payload's rd_* symbols."""
import os
import struct

from mission_header import MISSION_DIR
from build_options import OPTIONS
from rando.settings import F_DBALL, F_FLAGB, F_RACES, F_TAGB, RD_BB_SHEETS, RD_GANG_KEYS, RD_POOL, RD_TAGB, SOUL_POOL
from rando.rng import FP_LEN, fnv1a
from rando.missions import CHAR_ICON, mission_ids
from rando.prep.enemies import ARMY_N, KIBO_N, SPOT_N, ring
from rando.prep.clutch import CLUTCH_ROOM
from rando.prep.drone_marks import marks_tool
from rando.prep.challenges import CHAL_RANGES, CHAL_RANGES_NORMAL, chal_ranges
from rando.prep.tags import TAG_BARS, TAG_IDS
from rando.prep.souls import chapter_flags, soul_gates, soul_order
from rando.prep.tutorial import TUTORIAL_LESSONS
from rando.prep.stats import trick_bank
from rando.prep.chapter8 import CH8_RADIO_DELAY, ch8_files, stage_tour_list
from rando.tables import tables
from rando.battles import gw_forced
from rando.exits import slot_kinds
from rando.stats import RD_BAR_KEYS, bar_prep
from rando.mission import mission_file

RD_FPS = 512   # (rando.c rd_fps; 320 before the races)


def fill_switches(put, t):
    """The spec's switches."""
    for flag, v in OPTIONS.c_flags().items():
        put(flag, struct.pack("<I", v))
    put("rd_sky_parts", struct.pack("<I", int(OPTIONS.value("sky_parts"))))
    if OPTIONS.on("no_kibo"):
        put("rd_kibo_row", struct.pack("<I", 0))
    if OPTIONS.on("stage_tour"):
        put("rd_stage_list", struct.pack("<8H", *stage_tour_list(t)))
    put("rd_marks_on", struct.pack("<I", int(marks_tool())))   # (the drone / trace tool: Position marks + its row On at boot)
    put("rd_kill", struct.pack("<I", 0 if OPTIONS.value("quicksave") else 1))   # (LT + Back on the plain XBE; the QS XBE has its own)


def fill_billboards(put, t):
    """The billboards' places and sheets."""
    import stage_tex
    bb = stage_tex.billboard_sites()
    assert len(bb) < 48   # (rando.c RD_BB)
    put("rd_bb", b"".join(struct.pack("<4BI", st, k, sh, 0, o) for st, k, o, sh in bb) + struct.pack("<4BI", 0xFF, 0, 0, 0, 0))
    nb = len(stage_tex.BILLBOARDS)
    assert nb <= RD_BB_SHEETS, nb
    put("rd_bb_id", struct.pack(f"<{nb}I", *(tid for tid, _, _ in stage_tex.BILLBOARDS)))
    put("rd_bb_size", struct.pack(f"<{nb}I", *(stage_tex.data_size(stage_tex.find(tid)[1]) for tid, _, _ in stage_tex.BILLBOARDS)))
    put("rd_bb_w", struct.pack(f"<{nb}I", *(stage_tex.find(tid)[1][5] for tid, _, _ in stage_tex.BILLBOARDS)))
    put("rd_bb_n", struct.pack("<I", stage_tex.VARIANTS))


def fill_battles(put, t):
    """Jet Tech runs, the moved battles, the gangs' encounters, SPOILER.TXT's names."""
    put("rd_practice", struct.pack("<I", t["practice"]))
    tech = sorted(t["jet_tech"].items())
    assert len(tech) < 16
    put("rd_tech", b"".join(struct.pack("<HHI", int(m), 0, v) for m, v in tech) + struct.pack("<HHI", 0xFFFF, 0, 0))
    tb = b"".join(struct.pack("<6H12H", b, em, ex, files.index(b), feat, len(files), *files, *([0] * (12 - len(files))))
                  for b, em, ex, files, feat in t["tagb"])
    put("rd_tagb", tb + struct.pack("<6H12H", 0xFFFF, *([0] * 17)))
    gk = sorted(t["gang_keys"].items())
    assert len(gk) < RD_GANG_KEYS
    put("rd_gang_keys", b"".join(struct.pack("<2HB3x", m, e, c) for (m, c), e in gk) + struct.pack("<2HB3x", 0xFFFF, 0, 0))


def fill_bosses(put, t):
    """The enemy rows: drone marks, bosses, the Chuo / spotlight / Kibo fights, the cop fights."""
    put("rd_drones", b"".join(struct.pack("<2H3I4HI", *e) for e in t["drones"]) + struct.pack("<2H3I4HI", 0xFFFF, *([0] * 9)))
    a = t["army"]
    if t.get("bosses"):
        import bosses
        put("rd_bs", bosses.pack(t["bosses"]))
        put("rd_bs_n", struct.pack("<I", len(t["bosses"])))
    if OPTIONS.on("boss_bench"):
        put("rd_boss_bench", struct.pack("<I", 1))
    put("rd_army", struct.pack(f"<2H2I{ARMY_N}B4B2xI", a["mission"], a["group"], a["list"], a["count"], *a["tanks"],
                               *(a["keep"] + [0] * (4 - len(a["keep"]))), len(a["keep"])))
    put("rd_spot", b"".join(struct.pack("<2H2I12B4B2I", a["mission"], a["group"], a["list"], a["count"],
                                         *(a["lights"] + [0] * (SPOT_N - len(a["lights"]))),
                                         *(a["keep"] + [0] * (4 - len(a["keep"]))), len(a["keep"]), len(a["lights"]))
                            for a in t["spot"]))
    k = t["kibo"]
    put("rd_kibo", struct.pack(f"<2H4I4II{KIBO_N}H{KIBO_N}H", k["mission"], len(k["spots"]), *k["lists"], *k["spawn"], k["final"],
                               *(k["heli"] + [0] * (KIBO_N - len(k["heli"]))), *(k["jet"] + [0] * (KIBO_N - len(k["jet"])))))
    fl = b"".join(struct.pack("<HHII", m, n, room, lr) for m, n, room, lr in sorted(t["fights"]))
    assert len(t["fights"]) < 128
    put("rd_fights", fl + struct.pack("<HHII", 0xFFFF, 0, 0, 0))
    import fights as F
    kf = bytearray([0xFF] * 32 * 6)
    for k, files in F.KIND_FILES.items():
        assert len(files) <= 6
        kf[6 * k:6 * k + len(files)] = bytes(files)
    put("rd_kind_files", kf)
    put("rd_ring", b"".join(struct.pack("<2f", *ring(size, q)) for size in range(6) for q in range(5)))


def fill_clutch(put, t):
    """Chapter 7's Clutch hunt."""
    put("rd_clutch", struct.pack(f"<I48B48B", len(t["clutch"]), *(t["clutch"] + [0] * (48 - len(t["clutch"]))),
                                 *(t["clutch_lvl"] + [0] * (48 - len(t["clutch_lvl"]))))
                      + b"".join(n.encode().ljust(24, b"\0") for n in t["clutch_names"]).ljust(16 * 24, b"\0")
                      + b"".join(struct.pack("<2H2I", m, kind, at, slot) for m, at, slot, kind in t["clutch_msg"]).ljust(8 * 12, b"\0")
                      + bytes(t["clutch_slv"] + [0] * (48 - len(t["clutch_slv"])))
                      + b"".join(x.ljust(CLUTCH_ROOM, b"\0") for x in t["clutch_radio"]))
    put("rd_gw", struct.pack("<I", len(t["gw"])) + b"".join(struct.pack("<2H4I", *g) for g in t["gw"]))
    put("rd_gw_force", struct.pack("<I", 1 + gw_forced() if OPTIONS.value("gw_map") else 0))
    put("rd_chunt", b"".join(struct.pack("<H2B8B4I", h["mission"], h["level"], len(h["ids"]),
                                         *(h["ids"] + [255] * (8 - len(h["ids"]))), h["far"], h["close"], h["one"], h["got"])
                             for h in t["chunt"]))


def fill_exits(put, t):
    """Level exits: the whole-game map's doors."""
    import exitshuffle   # (Level exits, v0.5: the fixed whole-game map; rando.c rando_map / door_exit)
    rm = exitshuffle.rando_map()
    assert len(rm["slots"]) <= 48 and len(rm["exits"]) < 320 and len(rm["routes"]) < 16 and len(rm["gates"]) < 16
    put("rd_slots", b"".join(struct.pack("<8B8H8H", d["stage"], d["usable"], d["shut"], d["single"], d["vpair"], d["open"], 0, 0,
                                         *[a[0] for a in d["arrive"]], *[a[1] for a in d["arrive"]])
                             for d in rm["slots"]))
    assert len(t["guides"]) < 1024
    put("rd_guides", b"".join(struct.pack("<H2BI", m, s, fl, off) for m, s, off, fl in t["guides"]) + struct.pack("<H2BI", 0xFFFF, 0, 0, 0))
    put("rd_guide_kind", bytes(exitshuffle.GUIDE_KIND.get(i, 23) for i in range(64)))
    put("rd_slot_kind", bytes(slot_kinds().get(i, 0xFF) for i in range(48)))
    assert len(rm["stories"]) < 4 and len(t["skates"]) < 256
    put("rd_stories", b"".join(struct.pack("<4B4I", ci, v, 0, 0, sig, typ, to, sp) for ci, v, sig, typ, to, sp in rm["stories"])
        + struct.pack("<4B4I", 0xFF, 0, 0, 0, 0, 0, 0, 0))
    bt = exitshuffle.bounce_targets()
    put("rd_bounce", b"".join(struct.pack("<3f", *p) for row in bt + [[(0.0, 0.0, 0.0)] * 8] * (48 - len(bt)) for p in row))
    lbl = exitshuffle.door_labels()
    assert len(lbl) <= 48 and all(len(x) < 14 for x in lbl) and all(len(x) < 12 for x in exitshuffle.SHORT_NAMES.values())
    put("rd_door_lbl", b"".join(x.encode().ljust(14, b"\0") for x in lbl))
    put("rd_lvl_name", b"".join(exitshuffle.SHORT_NAMES.get(i, "").encode().ljust(12, b"\0") for i in range(64)))
    so = exitshuffle.skate_out_targets()
    put("rd_skate_out", b"".join(struct.pack("<3f", *p) for row in so + [[(0.0, 0.0, 0.0)] * 8] * (48 - len(so)) for p in row))
    put("rd_skates", b"".join(struct.pack("<H2B2I", m, v, h, off, val) for m, v, h, off, val in t["skates"])
        + struct.pack("<H2B2I", 0xFFFF, 0, 0, 0, 0))
    put("rd_routes", b"".join(struct.pack("<4B", ci, a, b, 0) for ci, a, b in rm["routes"]) + struct.pack("<4B", 0xFF, 0, 0, 0))
    assert all(len(g) <= 3 for _, _, _, g in rm["gates"])
    put("rd_gates", b"".join(struct.pack("<4B3I", ci, a, b, len(g), *(g + [0] * (3 - len(g)))) for ci, a, b, g in rm["gates"])
        + struct.pack("<4B3I", 0xFF, 0, 0, 0, 0, 0, 0))
    put("rd_slot_n", struct.pack("<I", len(rm["slots"])))
    put("rd_tokyo", struct.pack("<H2B3I", rm["tokyo"][2], rm["tokyo"][0], rm["tokyo"][1], rm["tokyo"][4], rm["tokyo"][5], 1))
    put("rd_map_levels", b"".join(bytes(l + [0xFF] * (16 - len(l))) for l in rm["levels"]))
    put("rd_door_ex", b"".join(struct.pack("<H2B2H2BHI", m, k, door, vm, vsp, vt, int(push), 0, sig[0])
                               for m, k, door, vm, vsp, vt, sig, push in rm["exits"])
        + struct.pack("<H2B2H2BHI", 0xFFFF, 0, 0, 0, 0, 0, 0, 0, 0))


def fill_characters(put, t):
    """Who can be whom, where, and the lines that name them."""
    sites = bytearray()
    for m, kind, value, off in sorted(t["sites"]):
        sites += struct.pack("<HBBI", m, kind, value, off)
    sites += struct.pack("<HBBI", 0xFFFF, 0, 0, 0)
    pool = lambda p: bytes(p) + b"\xff" * (RD_POOL - len(p))
    names = b"".join(n.encode("latin-1")[:15].ljust(16, b"\0") for n in t["names"])
    put("rd_char_icon", bytes(CHAR_ICON))
    put("rd_sites", sites)
    put("rd_node_pool", pool(t["node_pool"]))
    put("rd_tr_pool", pool(t["tr_pool"]))
    put("rd_starters", pool(t["starters"]))
    put("rd_unlock_table", struct.pack("<14i", *t["unlock_table"]))
    put("rd_char_list", struct.pack("<24i", *t["char_list"]))
    put("rd_names", names)
    put("rd_nt_sites", b"".join(struct.pack("<2HI", *e) for e in t["nt_sites"]) + struct.pack("<2HI", 0xFFFF, 0, 0))
    put("rd_nt_talks", b"".join(struct.pack("<4H", *e) for e in t["nt_talks"]) + struct.pack("<4H", 0xFFFF, 0, 0, 0))
    put("rd_nt_txt", t["nt_txt"])
    put("rd_nt_scenes", b"".join(struct.pack("<2I", *e) for e in t["nt_scenes"]) + struct.pack("<2I", 0, 0))


def fill_cans_souls(put, t):
    """The spray cans, graffiti souls and tape."""
    so_ = soul_order()
    assert len(so_) < 256
    put("rd_soul_ids", bytes(so_) + b"\xff")
    put("rd_ch_souls", bytes(soul_gates()))
    put("rd_ch_flags", b"".join(struct.pack("<HH", c, f) for c, f in chapter_flags()) + struct.pack("<HH", 0xFFFF, 0))
    can = bytearray([0xFF] * 1000)
    for m, s in t["can_set"].items():
        can[m] = s
    soul = bytearray([0xFF] * 1000)
    for m, s in t["soul_set"].items():
        soul[m] = s
    tape_ = bytearray(64 * 16)
    for lv, p in t["tape"].items():
        if p is not None:
            struct.pack_into("<4f", tape_, 16 * lv, *p, 1.0)
    put("rd_can_set", can)
    put("rd_soul_set", soul)
    put("rd_tape", tape_)
    sp = bytearray(16 * SOUL_POOL * 12)
    spn = bytearray(16)
    for lv, ps in t["soul_pool"].items():
        spn[lv] = len(ps)
        for i, p in enumerate(ps):
            struct.pack_into("<3f", sp, 12 * (SOUL_POOL * lv + i), *p)
    put("rd_soul_pool", sp)
    put("rd_soul_pool_n", spn)


def fill_tags(put, t):
    """The graffiti spots."""
    ts = bytearray([0xFF] * 1000)
    for m, lv in t["tag_set"].items():
        ts[m] = lv
    put("rd_tag_set", ts)
    tl = bytearray(16 * (4 + TAG_IDS))
    for lv, L in t["tag_levels"].items():
        struct.pack_into("<4B", tl, (4 + TAG_IDS) * lv, len(L["ids"]), L["ng"], L["save"], 0)
        tl[(4 + TAG_IDS) * lv + 4:(4 + TAG_IDS) * lv + 4 + len(L["ids"])] = bytes(L["ids"])
    put("rd_tag_levels", tl)
    tv = bytearray(16 * TAG_IDS)
    for lv, L in t["tag_levels"].items():
        for q, gid in enumerate(L["ids"]):
            for c in L.get("var", {}).get(gid, []):
                tv[TAG_IDS * lv + q] |= 1 << c
    put("rd_tag_var", tv)
    tb = bytearray(16 * TAG_IDS * 2)
    for lv, L in t["tag_levels"].items():
        for q, gid in enumerate(L["ids"]):
            for (st, ch), ids in TAG_BARS.items():
                if st == L["stage"] and gid in ids:
                    struct.pack_into("<H", tb, 2 * (TAG_IDS * lv + q), struct.unpack_from("<H", tb, 2 * (TAG_IDS * lv + q))[0] | 1 << ch)
    put("rd_tag_bar", tb)


def fill_tutorial(put, t):
    """The Garage tutorial."""
    steps = b"".join(struct.pack("<I4B", *st) for st in t["tut_steps"]) + bytes(8)   # (8 bytes each)
    put("rd_tut_steps", steps)
    tx = bytearray()
    for slot, room, tmpl in t["tut_texts"]:
        tx += struct.pack("<IHH", slot, room, len(tmpl)) + tmpl + b"\0" * (-len(tmpl) % 4)
    tx += bytes(4)
    assert len(tx) <= 2048
    put("rd_tut_texts", tx)


def fill_stats(put, t):
    """The stat archetypes, the Garage's bars, the tricks."""
    offs = t["arch_offs"]
    put("rd_arch_offs", struct.pack(f"<{len(offs)}H", *[o for o, _ in offs]) + b"\xff\xff")
    av = bytearray(16 * 96 * 4)
    for a, (_, _, vals) in enumerate(t["arch_types"]):
        struct.pack_into(f"<{len(vals)}I", av, 4 * 96 * a, *vals)
    put("rd_arch_vals", av)
    put("rd_arch_own", bytes(t["arch_own"]))
    put("rd_arch_block", struct.pack("<24I", *t["arch_block"]))
    put("rd_arch_check", struct.pack("<24I", *t["arch_check"]))
    put("rd_arch_count", struct.pack("<I", len(t["arch_types"])))
    bp = bar_prep()
    put("rd_bar_off", struct.pack("<I", bp["off"]))
    put("rd_bar_stat", bytes(bp["stat"]) + b"\0")
    put("rd_bar_stat2", bytes(bp["stat2"]) + b"\xff")
    put("rd_bar_n", bytes(len(k) for k in bp["keys"]) + b"\0")
    pk = lambda rows: b"".join(struct.pack(f"<{RD_BAR_KEYS}I", *(k + [0] * (RD_BAR_KEYS - len(k)))) for k in rows)
    put("rd_bar_key", pk(bp["keys"]))
    put("rd_bar_key2", pk(bp["keys2"]))
    put("rd_bar_val", pk(bp["vals"]))
    put("rd_bar_check", struct.pack("<2I", *bp["check"]))
    put("rd_trick_pool", bytes(t["trick_pools"][0] + t["trick_pools"][1]))
    put("rd_trick_n", struct.pack("<I", sum(map(len, t["trick_pools"]))))
    put("rd_trick_nx", struct.pack("<I", len(t["trick_pools"][0])))
    put("rd_trick_idx", trick_bank()[1])
    put("rd_trick_drop", trick_bank()[2])


def fill_goals(put, t):
    """The main goals, their banners, the switches' and tanks' records."""
    gl = b""
    for g in t["goals"]:
        ids = (g["ids"] + [0] * 8)[:8]
        gl += struct.pack("<9I8I8I2I9II8B4I5I2I3I", g["mission"], len(g["ids"]), g["and_a"], g["and_cnt"], g["msg_in"], g["text"],
                          g["S"], g["X"], g["tape"], *g["T"], *ids, g["row_va"], g["row_ptr"], g["D"],
                          *(g["tin"] + [0] * 8)[:8], g["main"], *g["ck"], *(g["first"] + [0, 0])[:2], g["armed"], g["unl"], len(g["fights"]),
                          *(g["fights"] + [0] * 4)[:4], *g["gate"], g["ns"], g["stopf"], g["sp"])
    assert len(t["goals"]) < 12
    put("rd_goals", gl + struct.pack("<I", 0xFFFF))
    put("rd_banners", b"".join(struct.pack("<HH2I", m, k, a, sl) for m, k, a, sl in t["banners"]) + struct.pack("<H", 0xFFFF))
    put("rd_tanks", b"".join(struct.pack("<2H6I4I6I", e["mission"], e["stage"], e["entry"], e["list"], e["n"], e["pool"], e["base"],
                                          e["room"], *e["conds"], e["mix"], e["sw_entry"], e["sw_list"], e["sw_pool"], e["sw_room"], e["sw_base"])
                                          for e in t["tanks"]) + struct.pack("<2H16I", 0xFFFF, *([0] * 17)))


def fill_challenges(put, t):
    """The street challenges."""
    put("rd_chals", b"".join(struct.pack("<HH5I", m, st, *offs) for m, st, offs in t["chals"]) + struct.pack("<H", 0xFFFF))
    van, row, ptr = bytearray(48 * 20), bytearray(48 * 20), bytearray(48 * 20)
    for st, c in t["chal_stages"].items():
        struct.pack_into("<5I", van, 20 * st, *c["van"])
        if c["row"]:
            struct.pack_into("<5I", row, 20 * st, *c["row"])
            struct.pack_into("<5I", ptr, 20 * st, *c["ptr"])
    put("rd_chal_van", bytes(van))
    put("rd_chal_row", bytes(row))
    put("rd_chal_ptr", bytes(ptr))
    lo_, hi_ = bytearray(2 * 48 * 5), bytearray(2 * 48 * 5)   # (rando.c rd_chal_lo / hi [Difficulty][stage][kind])
    assert set(CHAL_RANGES_NORMAL) == set(CHAL_RANGES)
    for d, st in ((d, st) for d in (0, 1) for st in t["chal_stages"]):
        rg = chal_ranges(st, d == 1)
        if rg:
            assert all(0 < lo <= hi < 256 for lo, hi in rg[:4]) and (rg[4] == (0, 0) or 0 < rg[4][0] <= rg[4][1] < 256), (st, rg)
            assert bool(rg[4][1]) == bool(t["chal_stages"][st]["van"][4]), (st, "points 2 range vs the level's 5th challenge")
            assert d == 1 or rg[4] == (0, 0) or rg[4][0] >= rg[3][1], (st, "Normal: points 2 not below points")
            lo_[240 * d + 5 * st:240 * d + 5 * st + 5] = bytes(lo for lo, _ in rg)
            hi_[240 * d + 5 * st:240 * d + 5 * st + 5] = bytes(hi for _, hi in rg)
    put("rd_chal_lo", bytes(lo_))
    put("rd_chal_hi", bytes(hi_))


def fill_chapter8(put, t):
    """Chapter 8 Custom."""
    if "ch8_fb" in t:
        put("rd_fb_picks", t["ch8_fb"])
        put("rd_fb_words", t["ch8_words"])
        put("rd_fb_n", struct.pack("<I", len(t["ch8_fb"]) // 32))
        put("rd_ch8_nav", struct.pack("<2I", *t["ch8_nav"]))
        put("rd_ch8_air", struct.pack("<2I", *t["ch8_air"]))
    if OPTIONS.on("fight_bench"):
        assert t["ch8_park"][2] == min(t["ch8_fb"][32 * k + 21 + i] for k in range(len(t["ch8_fb"]) // 32) for i in range(t["ch8_fb"][32 * k + 20]))   # (the same entry numbers as 0812's)
        put("rd_fb_park", struct.pack("<2I", *t["ch8_park"][:2]))
        put("rd_fb_and2", struct.pack("<2I", *t["ch8_and2"]))
    put("rd_ch8_group", struct.pack("<I", t["ch8_group"]))
    put("rd_ch8_never", struct.pack("<I", t["ch8_never"]))
    put("rd_ch8_and", struct.pack("<2I", t["ch8_and"], t["ch8_and_n"]))
    put("rd_ch8_radio", struct.pack("<I", t["ch8_radio"]))
    put("rd_ch8_radio_delay", struct.pack("<I", CH8_RADIO_DELAY))
    put("rd_ch8_n", struct.pack("<I", t["ch8_n"]))
    put("rd_ch8_files", bytes(ch8_files()))
    put("rd_ch8_nfiles", struct.pack("<I", len(ch8_files())))


def fill_files(put, t):
    """The mission files' fingerprints."""
    fps = b"".join(struct.pack("<HHI", m, 0, fnv1a(mission_file(f"{m:04d}")[:FP_LEN]))
                   for m in sorted(mission_ids() + [int(f) for f in t["tagb_files"]]))
    assert len(fps) < 8 * RD_FPS
    put("rd_fps", fps + struct.pack("<HHI", 0xFFFF, 0, 0))



RD_SP_TXT = 1600   # (rando.c struct rd_sp)
RD_SP_SIZE = 2 * (64 + 12 + 16) + 14 + 12 + 13 * RD_TAGB + 16 + 16 + 16 * 24 + 12 + RD_SP_TXT
SP_STATS = ("health", "cans", "spray_delay", "g_stamina", "accel", "uphill", "steer_slow", "turn_rate", "grind_magnet")   # (rando.c sp_arch's labels, in order)


def spoiler_table(t):
    """rando.c rd_sp (SPOILER.TXT, v0.9): the names the game's spoiler log needs and the build knows: the levels' full
    names (stage / VS map id < 64), the Test Run areas, the goals' stages, the battles' venues (per rd_tagb entry its own
    stage, then the venue of each of its files), per soul level its stage and soul ids, the archetypes and lessons."""
    from level_doc import STAGES as LEVELS
    from mission_extras import souls
    from mission_header import stage_of
    from randomizer import AREA_STAGES
    import deathball
    import flagbattle
    import racebattle
    import tagbattle
    txt = bytearray(b"\0")
    def name(x):
        o = len(txt)
        txt.extend(x.encode("latin-1") + b"\0")
        return o
    vs = {**tagbattle.VS_NAMES, **flagbattle.NAMES, **deathball.NAMES, **racebattle.NAMES}
    lvl = [0] * 64
    for st in range(64):
        n = LEVELS[st][1] if st in LEVELS else vs.get(st)
        if n:
            lvl[st] = name(n)
    lesson = [name(x) for x in TUTORIAL_LESSONS]
    arch = [name(a[0]) for a in t["arch_types"][:16]]
    arch += [0] * (16 - len(arch))
    goal_stage = [g["stage"] for g in t["goals"]][:12]
    goal_stage += [0xFF] * (12 - len(goal_stage))
    mods = {F_TAGB: tagbattle, F_FLAGB: flagbattle, F_DBALL: deathball, F_RACES: racebattle}
    venue = []
    for b, em, ex, files, feat in t["tagb"]:
        mod = mods[feat]
        lv = mod.levels_of(f"{b:04d}") if hasattr(mod, "levels_of") else mod.levels()
        assert len(files) <= 12 and all(x < 64 for x in lv[:len(files)])
        row = [stage_of(mission_file(f"{b:04d}"))] + list(lv[:len(files)])
        venue.append(row + [0xFF] * (13 - len(row)))
    venue += [[0xFF] * 13] * (RD_TAGB - len(venue))
    soul_n, soul_stage, soul_ids = [0] * 16, [0xFF] * 16, [[0xFF] * 24 for _ in range(16)]
    for lv, stage in sorted(t["level_names"].items()):
        m = min(mm for mm, l in t["soul_set"].items() if l == lv)
        recs = souls(open(os.path.join(MISSION_DIR, f"mssn{m:04d}.bin"), "rb").read())
        assert lv < 16 and len(recs) <= 16
        soul_n[lv], soul_stage[lv] = len(recs), stage
        soul_ids[lv][:len(recs)] = [min(r[1], 255) for r in recs]
    import chars
    at = {o: i for i, (o, _) in enumerate(t["arch_offs"])}
    stat = [at.get(chars.STATS[k][0], 0xFF) for k in SP_STATS]
    fmask = sum(1 << k for k, name in enumerate(SP_STATS) if chars.STATS[name][1] == "f")
    stat += [0xFF] * (10 - len(stat)) + [fmask & 0xFF, fmask >> 8]
    assert len(txt) <= RD_SP_TXT, len(txt)
    blob = struct.pack("<64H12H16H", *lvl, *lesson, *arch) + bytes(list(AREA_STAGES) + goal_stage + sum(venue, [])
                                                                    + soul_n + soul_stage + sum(soul_ids, []) + stat) + bytes(txt).ljust(RD_SP_TXT, b"\0")
    assert len(blob) == RD_SP_SIZE, (len(blob), RD_SP_SIZE)
    return blob


FILLS = (
    fill_switches, fill_billboards, fill_battles, fill_bosses, fill_clutch, fill_exits, fill_characters,
    fill_cans_souls, fill_tags, fill_tutorial, fill_stats, fill_goals, fill_challenges, fill_chapter8, fill_files)


def fill(syms, buf, base):
    """Write the tables into the linked section (buf at address base) / a native library's globals."""
    t = tables()

    def put(sym, blob):
        if sym in syms:
            o = syms[sym] - base
            buf[o:o + len(blob)] = blob
    for part in FILLS:
        part(put, t)
    if "rd_sp" in syms:
        put("rd_sp", spoiler_table(t))
