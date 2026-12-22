"""The spoiler text of a seed."""
import os
import struct

from level_doc import STAGES as LEVELS
from mission_header import MISSION_DIR
from rando.settings import (
    CAN_DIR, FEATURES, F_ARCH, F_BILLBOARDS, F_BOSSES, F_BOSSPOOL, F_CANS, F_CHAL, F_CLUTCH, F_DBALL, F_DEVICES,
    F_EXITS, F_FIGHTS, F_FLAGB, F_GANGS, F_GOALS, F_GRAFFITI, F_KIBO, F_MINIBOSS, F_MUSIC, F_OUTFITS, F_PARTICLES,
    F_PEOPLE, F_RACES, F_SKIPTUT, F_SKY, F_SOULS, F_SPOT, F_STARTER, F_SWITCHES, F_TAGB, F_TAGS, F_TANKS, F_TAPE,
    F_TRAFFIC, F_TRAILS, F_TRICKS, F_TUTORIAL, F_UNLOCKS, GANGS, OPT_NAMES, PAGES, ROWS, SITE_RIVAL, SITE_SPOT,
    SITE_UNLOCK, settings_code)
from rando.prep.enemies import ARMY, ARMY_CARS, ARMY_CAR_SRC, ARMY_TANKS, KIBO, KIBO_VANILLA, SPOT, SPOT_SIDES
from rando.prep.tanks import SWITCH_MAX, SWITCH_POOL, SWITCH_SETS, SWITCH_WORTH, frz_secs, switch_marks
from rando.prep.tags import TAG_CLASSES
from rando.prep.goals import UNLOCK_GOALS
from rando.prep.tutorial import TUTORIAL_LESSONS
from rando.prep.chapter8 import CH8_MISSION
from rando.prep.music import DB_SONGS, MUSIC_CHAPTERS, MUSIC_VANILLA, XMUS, XMUS_ID
from rando.tables import tables
from rando.battles import graffiti_pick, tagb_pick
from rando.characters import crew_char, crew_swap, gang_pick, start_swaps, starter, starter_swap, unlock_map
from rando.enemies import BS_BIG, army_pick, boss_picks, kibo_pick, spot_pick
from rando.clutch import clutch_soul
from rando.switches import switch_pick, switch_plan, tank_plan
from rando.chapter8 import ch8_pick
from rando.goals import chal_values, goal, goal_text, hard
from rando.tags import tag_plan
from rando.souls import soul_custom, soul_plan
from rando.people import people_mix
from rando.colours import (
    PT_GROUPS, SKY_STAGES, bb_variant, enemy_colour, fire_colour, particle_colours, sky_name, sky_part, sky_stage,
    trail_colour)
from rando.tutorial import tutorial_pick, tutorial_values
from rando.stats import arch_pick, grind_sets, stat_mix, trick_ids, trick_name
from rando.music import bgm_names, db_songs, garage_song, music_table
from rando.mission import apply, mission_file, testrun_table


def on(opt, f):
    """Row f is there (older runs have fewer rows) and not Off / Vanilla."""
    return len(opt) > f and opt[f]


def settings_lines(out, seed, opt):
    out += [f"JSRF in-game randomizer: seed {seed:08x}, settings {settings_code(opt)}", ""]   # (lower case, as in game)
    for page, fs in PAGES:
        out += [f"  {page}:"] + [f"    {ROWS[i]:20} {OPT_NAMES[i][opt[i]]}" for i in fs]
    out.append("")


def looks(out, seed, opt):
    nm = tables()["names"]
    out.append(f"Starting character: {nm[starter(seed)] if opt[F_STARTER] else 'Yoyo'}")
    out.append(f"Outfits: {'random (seeded)' if opt[F_OUTFITS] else 'vanilla'}")
    if opt[F_OUTFITS]:
        import recolour
        for f, k in recolour.ENEMY_FILES.items():
            out.append(f"  {f}: " + ", ".join(f"{n} {enemy_colour(seed, k, i):06x}" for i, n in enumerate(recolour.enemy_rows(f)))
                       + (f", Fire {fire_colour(seed):06x}" if f == "Fire" else ""))
    if opt[F_BILLBOARDS]:   # (rando.c rando_bb_variant: one of the build's variants per billboard sheet)
        import stage_tex
        out.append("Billboards: " + ", ".join(f"sheet {tid:08x} variant {bb_variant(seed, i)}"
                                               for i, (tid, _, _) in enumerate(stage_tex.BILLBOARDS)))


def crew(out, seed, opt):
    nm = tables()["names"]
    mp = unlock_map(seed, opt)
    sw = starter_swap(seed, opt)
    if sw is not None:
        out.append(f"Yoyo starts locked and takes the starter's unlock ({nm[sw]})")
    if crew_char(seed, opt, 2) is not None:
        out.append(f"Roboy's part (the Garages, the move tutorials; visual): {nm[crew_char(seed, opt, 2)]}")
    for k, who in ((0, "Corn"), (1, "Gum")):   # (the crew, rando.c crew_char)
        x = crew_char(seed, opt, k)
        if x is not None:
            tk = "Yoyo" if starter(seed) == k + 1 else who
            out.append(f"{who}'s part (Garage tutorial, opening, finale): {nm[x]}, unlocked at New Game in {who}'s place"
                       + (f"; {tk} takes {nm[x]}'s unlock" + (" (Yoyo starts locked)" if tk == "Yoyo" else "")
                          if crew_swap(seed, opt, k) is not None else ""))


def unlocks(out, seed, opt):
    t = tables()
    nm = t["names"]
    mp = unlock_map(seed, opt)
    if not (opt[F_UNLOCKS] or start_swaps(seed, opt)):
        return
    out += ["", "Character unlocks (story / in-level challenges):"]
    for c in t["node_pool"]:
        ms = sorted({m for m, k, v, _ in t["sites"] if k == SITE_UNLOCK and v == c})
        sw = opt[F_UNLOCKS] and mp[c] != c
        rival = sw and any(k == SITE_RIVAL and v == c for _, k, v, _ in t["sites"])
        spot = sw and any(k == SITE_SPOT and v == c for _, k, v, _ in t["sites"])
        how = ", ".join(x for x, on in (("races", rival), ("at the talk spot", spot)) if on)
        out.append(f"  {nm[c]}'s challenge -> unlocks {nm[mp[c]]}"
                   + (f" ({how} as {nm[mp[c]]})" if how else "") + f"  (missions {', '.join('%04d' % m for m in ms)})")


def test_runs(out, seed, opt):
    t = tables()
    nm = t["names"]
    if not (opt[F_UNLOCKS] or start_swaps(seed, opt)):
        return
    from randomizer import AREA_STAGES
    out += ["", "Test Run unlocks (Jet rank in every Test Run of the level):"]
    new = testrun_table(seed, opt)
    for L, (p, q) in enumerate(zip(t["unlock_table"], new)):
        if p >= 0:
            out.append(f"  {LEVELS[AREA_STAGES[L]][1]:40} {nm[t['char_list'][p]]:14} -> {nm[t['char_list'][q]]}")


def music(out, seed, opt):
    if not opt[F_MUSIC]:
        return
    nmb = bgm_names()
    mt = music_table(seed, opt)
    out += ["", "Music (each chapter's side A / side B setlists):"]
    for k, ch in enumerate(MUSIC_CHAPTERS):
        out.append(f"  {ch:16} {nmb[mt[2 * k]]:10} / {nmb[mt[2 * k + 1]]:10}   (vanilla "
                   f"{nmb[MUSIC_VANILLA[2 * k]]} / {nmb[MUSIC_VANILLA[2 * k + 1]]})")
    out.append(f"  Sewage (set_04)  {nmb[mt[16]]}   (both Sewage Facility levels, every chapter)")
    for k, (song, new) in enumerate(zip(DB_SONGS, db_songs(seed, opt))):
        out.append(f"  Death Ball {k + 1}     {nmb[new]:10}   (vanilla {nmb[song]}{'; the fight after it too' if k == 2 else ''})")
    out.append("  (the debug line's BGM numbers: " + ", ".join(f"{b} {nmb[b]}" for b in sorted(set(MUSIC_VANILLA[:16]) | {26})) + ")")
    out.append(f"  Garage song      {nmb[garage_song(seed, opt)]}   (vanilla g_park)")
    xm = sorted(set(b for b in mt if b >= XMUS_ID))
    if xm:
        out.append("  Expanded music setlists in this seed (if installed; the debug line's BGM numbers):")
        out += [f"    {b} {XMUS[b - XMUS_ID][0]:10} {XMUS[b - XMUS_ID][1]}" for b in xm]


def spray_cans(out, seed, opt):
    from items import CAN_VALUE
    t = tables()
    if not opt[F_CANS]:
        return
    out += ["", "Spray cans (spray-can total vanilla -> now; health pickups):"]
    for s, (stage, m0) in sorted(t["set_names"].items()):
        m = int(m0)
        if t["can_set"].get(m) is None:
            continue
        v = mission_file(m0)
        a = apply(seed, opt, v, m)
        kinds = lambda d: [d[lo + 16 * i + 12] for g in range(struct.unpack_from("<I", d, CAN_DIR + 4)[0])
                           for lo, lc in [struct.unpack_from("<2I", d, struct.unpack_from("<I", d, CAN_DIR)[0] + 8 * g)]
                           for i in range(lc)]
        kv, ka = kinds(v), kinds(a)
        tot = lambda ks: sum(CAN_VALUE.get(k, 0) for k in ks)
        hp = lambda ks: sum(k in (2, 3) for k in ks)
        out.append(f"  {LEVELS[stage][1]:40} (mssn{m0}): {tot(kv)} -> {tot(ka)} cans, health {hp(kv)} -> {hp(ka)}")


def souls_tape(out, seed, opt):
    from mission_extras import souls
    t = tables()
    if not (opt[F_SOULS] or opt[F_TAPE]):
        return
    out += ["", "Graffiti souls / tape (record k now at record perm[k]'s spot):"]
    for lv, stage in sorted(t["level_names"].items()):
        m = min(mm for mm, l in t["soul_set"].items() if l == lv)
        n = len(souls(open(os.path.join(MISSION_DIR, f"mssn{m:04d}.bin"), "rb").read()))
        perm, tk = soul_plan(seed, opt, lv, n)
        line = f"  {LEVELS[stage][1]:40} souls {perm}"
        if opt[F_SOULS] == 2:
            pool, idx = t["soul_pool"].get(lv, []), soul_custom(seed, lv)
            line = f"  {LEVELS[stage][1]:40} souls at new spots " + ", ".join(
                f"{k}: ({', '.join(str(round(c)) for c in pool[idx[k]])})" for k in range(min(n, len(idx))))
        if tk >= 0:
            line += f"; the tape swaps with soul record {tk}"
        out.append(line)


def tags(out, seed, opt):
    t = tables()
    if not opt[F_TAGS]:
        return
    out += ["", "Tags per chapter (own ids shown; the rest left out; they stay sprayed, as vanilla: Chapter 7 adds new ones and unsprays some once):"]
    for lv, L in sorted(t["tag_levels"].items()):
        chs = sorted({mm // 100 for mm, l in t["tag_set"].items() if l == lv})
        for ch in chs:
            if L["ng"] == 2 and ch < (8 if L["stage"] == 24 else 7):   # (the small levels' tags first show in Chapter 7, the FRZ's in 8: node 132 [0])
                continue
            plan, size = tag_plan(seed, opt, lv, ch)
            on = sorted(g for g, k in plan.items() if k is not None)
            rs = [f"{g}->{TAG_CLASSES[size[g]]}" for g in on if size.get(g) is not None]
            out.append(f"  {LEVELS[L['stage']][1]:40} Chapter {ch}: {len(on)} of {len(L['ids'])} tags {on}"
                       + (f"; resized {', '.join(rs)}" if rs else ""))


def goals(out, seed, opt):
    t = tables()
    nm = t["names"]
    mp = unlock_map(seed, opt)
    if not opt[F_GOALS]:
        return
    out += ["", "Main goals (story missions ending on 'spray every tag', + the Chapter 3 sewer switches):"]
    for g in t["goals"]:
        kind, k, nog = goal(seed, opt, g)
        line = f"  mssn{g['mission']:04d}  {LEVELS[g['stage']][1]}: "
        what = "spray the switches" if g["main"] else "spray every tag"
        if kind == "graffiti":
            line += f"{what} (vanilla)"
        elif nog:
            line += f"no {'switches' if g['main'] else 'graffiti'} needed: {goal_text(g, kind, k, True, True)}"
        else:
            line += f"{what}, then: {goal_text(g, kind, k, False).lower()}   (GG-notebook: \"{goal_text(g, kind, k, True)}\")"
        if kind == "unlock":   # (who that is in this seed: the vanilla character's challenge -> its unlock)
            c = UNLOCK_GOALS[f"{g['mission']:04d}"][1]
            line += f"   [{nm[c]}'s challenge: unlocks {nm[mp[c]] if opt[F_UNLOCKS] else nm[c]}]"
        out.append(line)


def tricks(out, seed, opt):
    nm = tables()["names"]
    if not opt[F_TRICKS]:
        return
    out += ["", "Air and grind tricks (press 1-4: forward / backward):"]
    for c, name in enumerate(nm):
        v = [trick_name(i) for i in trick_ids(seed, c)]
        out.append(f"  {name}")
        for b, lo in (("X", 0), ("Y", 8)):
            out.append(f"    {b}: " + " | ".join(f"{v[lo + 2 * k]} / {v[lo + 2 * k + 1]}" for k in range(4)))
        g = grind_sets(seed, c)
        out.append(f"    Grind sets (0-5, per stance): first press {g[0]}, {g[1]}; other button {g[2]}, {g[3]}; grind start {g[4]}, {g[5]}")


def challenges(out, seed, opt):
    t = tables()
    if not opt[F_CHAL]:
        return
    out += ["", f"Street challenges ({'Hard' if hard(opt) else 'Normal'} ranges; vanilla in brackets):"]
    for st, c in sorted(t["chal_stages"].items()):
        if not c["row"]:
            continue
        v = chal_values(seed, st, opt)
        if v is None:
            out.append(f"  {LEVELS[st][1]:40} vanilla (no ranges yet)")
            continue
        out.append(f"  {LEVELS[st][1]:40} " + ", ".join(
            f"{lab} {a} ({b})" for lab, a, b in zip(("grind combo x", "air combo x", "tricks", "points", "points 2"),
                                                    v, c["van"]) if a))


def tutorial(out, seed, opt):
    t = tables()
    if opt[F_SKIPTUT]:
        out += ["", "Garage tutorial: skipped (a new game starts in the Garage, after it)"]
    elif opt[F_TUTORIAL] and tutorial_pick(seed):
        n = tutorial_pick(seed)
        out += ["", f"Garage tutorial: Roboy's lesson mssn{3400 + n} ({TUTORIAL_LESSONS[n - 1]}), then the opening's cutscenes and the Garage, ready for Dogenzaka Hill"]
    elif opt[F_TUTORIAL]:
        v = dict(zip(t["tut_names"], tutorial_values(seed)))
        out += ["", "Garage tutorial: jump %(jump_1)d, then %(jump_2)d times; grind %(grind_1)d s, then %(grind_2)d s; "
                "collect %(cans)d cans; spray %(tags)d tag(s); boost %(boosts)d time(s)" % v]


def stats(out, seed, opt):
    t = tables()
    nm = t["names"]
    if opt[F_ARCH] == 2:
        import chars
        show = ("health", "cans", "spray_delay", "g_stamina", "accel", "uphill", "steer_slow", "turn_rate", "grind_magnet")
        at = {o: (i, typ) for i, (o, typ) in enumerate(t["arch_offs"])}
        out += ["", "Stats (random per stat; " + ", ".join(show) + "):"]
        for c, name in enumerate(nm):
            vals = stat_mix(seed, c)
            if vals:
                row = []
                for k in show:
                    i, typ = at[chars.STATS[k][0]]
                    x = struct.unpack("<" + typ, struct.pack("<I", vals[i]))[0]
                    row.append(f"{x:.4g}" if typ == "f" else str(x))
                out.append(f"  {name:14} " + " ".join(row))
    elif opt[F_ARCH]:
        out += ["", "Archetypes (stats given):"]
        for c, name in enumerate(nm):
            a = arch_pick(seed, c)
            if a >= 0:
                out.append(f"  {name:14} plays like {t['arch_types'][a][0]}")


def colours(out, seed, opt):
    nm = tables()["names"]
    if on(opt, F_PARTICLES):
        out += ["", "Particles: " + ", ".join(f"{g} {c:06x}" for g, c in zip(PT_GROUPS, particle_colours(seed, opt[F_PARTICLES])))]
    if opt[F_TRAILS]:
        out += ["", "Trails: " + ", ".join(f"{name} {trail_colour(seed, c):06x}" for c, name in enumerate(nm))]


def fights(out, seed, opt):
    t = tables()
    if not opt[F_FIGHTS]:
        return
    import fights as F
    out += ["", "Fights (foot units; yellow / blue cans back after 10 s in these but 0750, and in the FRZ boss fight 0751, rando.c fight_cans):"]
    for m, *_ in sorted(t["fights"]):
        a = mission_file("%04d" % m)
        b = apply(seed, [0] * F_FIGHTS + [opt[F_FIGHTS]] + [0] * (len(FEATURES) - F_FIGHTS - 1), a, m)
        size = lambda e: e["records"][0][6] if e["kind"] in (0, 3, 4, 5) and e["records"] else e["count"]
        ch = [f"{F.KINDS.get(e0['kind'], e0['kind'])} x{size(e0)} -> {F.KINDS.get(e1['kind'], e1['kind'])} x{size(e1)}"
              for e0, e1 in zip(F.entries(a), F.entries(b)) if (e0["kind"], e0["count"], e0["list"]) != (e1["kind"], e1["count"], e1["list"])
              or size(e0) != size(e1)]
        if ch:
            out.append(f"  mssn{m:04d}: " + "; ".join(ch))


def traffic(out, seed, opt):
    if not opt[F_TRAFFIC]:
        return
    from traffic import cars, routes, type_name
    out += ["", "Traffic (every mission of a level has the same cars):"]
    for m, level in ((110, "Dogenzaka Hill"), (120, "Shibuya Terminal"), (230, "Chuo Street"), (480, "Highway Zero")):
        a = mission_file("%04d" % m)
        b = apply(seed, [0] * F_TRAFFIC + [opt[F_TRAFFIC]], a, m)
        for (r, rc), (_, nc) in zip(routes(cars(a)).items(), routes(cars(b)).items()):
            sp = f"speed {rc[0][2]:g} -> {nc[0][2]:g}, " if opt[F_TRAFFIC] == 2 else ""
            out.append(f"  {level:16} route {r:#x}: {sp}cars " + " ".join(type_name(c[4]) for c in nc))


def people(out, seed, opt):
    if not on(opt, F_PEOPLE):
        return
    from mission_header import stage_of as people_stage
    out += ["", "Pedestrians (each level's mix: standing people -> dogs / cats / pigeons, walkers running, pigeons -> cats / dogs / people,",
            "dogs and cats -> people; in %):"]
    seen = set()
    for p in sorted(os.listdir(MISSION_DIR)):
        if not (p.startswith("mssn") and p.endswith(".bin")) or int(p[4:8]) >= 1000:
            continue
        d = mission_file(p[4:8])
        if len(d) < 164 or not struct.unpack_from("<I", d, 160)[0]:
            continue
        st = people_stage(d)
        if st in seen or st not in LEVELS:
            continue
        seen.add(st)
        dog, cat, pig, run, p_cat, p_dog, p_man, back = people_mix(seed, st)
        out.append(f"  {LEVELS[st][1]:40} dogs {dog:2}  cats {cat - dog:2}  pigeons {pig - cat:2} (one-spot people)  runners {run:2}"
                   f"  | pigeons -> cats {p_cat:2}, dogs {p_dog - p_cat:2}, people {p_man - p_dog:2}  | dogs / cats -> people {back:2}")


def skyboxes(out, seed, opt):
    if not on(opt, F_SKY):
        return
    mixed = opt[F_SKY] == 2
    out += ["", "Skyboxes (each stage's sky, Stg<ab>_t.bin / _t.dat, from another stage" + ("; Random: sky + backdrop, atlas 21 (light), atlas 22 each from its own" if mixed else "") + "):"]
    for st in SKY_STAGES:
        src = sky_stage(seed, opt, st)
        line = f"  {sky_name(st):44} sky of {sky_name(src)}"
        if mixed:
            line += f", atlas 21 of {sky_name(sky_part(seed, opt, st, 1))}, atlas 22 of {sky_name(sky_part(seed, opt, st, 2))}"
        out.append(line)


def gangs(out, seed, opt):
    if not on(opt, F_GANGS):
        return
    import chars
    from mission_header import stage_of
    cn = [n for _, n in chars.IDS]
    out += ["", "Rival gangs (one character for the whole gang" + ("; each gang its own stand-in of the character unlocks" if opt[F_UNLOCKS] else "") + "):"]
    for m, v in sorted(GANGS.items()):
        out.append(f"  mssn{m}  Chapter {int(m) // 100}  {LEVELS.get(stage_of(mission_file(m)), (0, "Shibuya Terminal (the finale's tower)"))[1]:40} {cn[v]} -> {cn[gang_pick(seed, int(m), v, opt)]}")


def tag_battles(out, seed, opt):
    t = tables()
    if not on(opt, F_TAGB):
        return
    import tagbattle
    from mission_header import stage_of
    lv = tagbattle.levels()
    out += ["", "Tag battles (the level each story tag battle is held in):"]
    for b, em, ex, files, feat in t["tagb"]:
        if feat != F_TAGB:
            continue
        i = tagb_pick(seed, b)
        out.append(f"  mssn{b:04d}  Chapter {b // 100}  {LEVELS[stage_of(mission_file(f'{b:04d}'))][1]:40} -> "
                   f"{LEVELS[lv[i]][1] if lv[i] in LEVELS else tagbattle.VS_NAMES[lv[i]]}" + (" (vanilla)" if files[i] == b else f" (mssn{files[i]:04d})"))


def battles(out, seed, opt):
    t = tables()
    import deathball
    import flagbattle
    from mission_header import stage_of
    import racebattle
    for feat, mod, what in ((F_FLAGB, flagbattle, "Flag battles (the level each story flag battle is held in)"),
                            (F_DBALL, deathball, "Death Ball (the level each Chapter 5 round is held in)"),
                            (F_RACES, racebattle, "Races (the map each story race is held on)")):
        if len(opt) <= feat or not opt[feat]:
            continue
        out += ["", what + ":"]
        for b, em, ex, files, f_ in t["tagb"]:
            if f_ != feat:
                continue
            lv = mod.levels_of(f"{b:04d}") if hasattr(mod, "levels_of") else mod.levels()
            i = tagb_pick(seed, b)
            out.append(f"  mssn{b:04d}  Chapter {b // 100}  {LEVELS[stage_of(mission_file(f'{b:04d}'))][1]:40} -> "
                       f"{LEVELS[lv[i]][1] if lv[i] in LEVELS else mod.NAMES[lv[i]]}" + (" (vanilla)" if files[i] == b else f" (mssn{files[i]:04d})"))


def exits(out, seed, opt):
    if on(opt, F_EXITS) == 1:   # (Level exits Per chapter: each chapter's reshuffled doors)
        import exitshuffle
        out += ["", "Level exits (per chapter: these doors lead both ways in that chapter, every other door as vanilla; "
                "[n] = the debug line's EX numbers):"]
        out += exitshuffle.chapter_lines(seed)
    if on(opt, F_EXITS) in (2, 3):   # (Level exits Fixed map, v0.5: one map for the whole game, each link once; Same levels: the same, each level's vanilla destinations on shuffled doors)
        import exitshuffle
        out += ["", "Level exits (" + ("same levels: each level keeps its vanilla destinations, its doors shuffled; " if opt[F_EXITS] == 3 else "")
                + "one map for the whole game; each link leads both ways from the chapter shown; "
                "[n] = the debug line's EX numbers; a door without an open link, or whose story gate is shut, brings you back):"]
        out += exitshuffle.map_lines(seed, mode=opt[F_EXITS])


def graffiti(out, seed, opt):
    if not on(opt, F_GRAFFITI):
        return
    ids = graffiti_pick(seed)
    out += ["", "Your graffiti (New Game; Roboy's picker numbers, design id + 1): "
            + ", ".join(f"{sz} No. {i + 1:03d}" for sz, i in zip(("SS", "S", "M", "L", "XL"), ids))]


def noise_tanks(out, seed, opt):
    t = tables()
    if not on(opt, F_TANKS):
        return
    g, total, plans = tank_plan(seed)
    out += ["", f"Noise Tanks (Chapter 6 cleanup): destroy {g} of {total} (vanilla 200 of 411); radio at {g // 2}, "
                f"{g * 3 // 4}, {g - 10}:"]
    for e, pl in zip(t["tanks"], plans):
        if e["mix"]:
            kv = sum(1 for c in pl if c < e["n"])
            out.append(f"  mssn{e['mission']:04d} {LEVELS[e['stage']][1]:22} {len(pl):3} tanks: {len(pl)} of the {e['n']} vanilla "
                       f"+ {e['pool']} marked spots ({kv} vanilla, {len(pl) - kv} marked; save bits {e['base']}-{e['base'] + e['room'] - 1})")
            continue
        out.append(f"  mssn{e['mission']:04d} {LEVELS[e['stage']][1]:22} {e['n'] + len(pl):3} tanks: the vanilla {e['n']} + "
                   f"{len(pl)} of {e['pool']} marked spots (save bits {e['base']}-{e['base'] + e['n'] + e['room'] - 1})")
    for e in t["tanks"]:
        if e["sw_room"]:
            pl, before = switch_plan(seed, e)
            out.append(f"  mssn{e['mission']:04d} {LEVELS[e['stage']][1]:22} {len(pl)} switch(es) of {e['sw_pool']} marks, each worth {SWITCH_WORTH} tanks"
                       + (f" (save bits from {e['sw_base'] + SWITCH_WORTH * before}): " if pl else "")
                       + "; ".join(" ".join(f"{v:g}" for v in switch_marks(e["stage"])[c][:3]) for c in pl))


def chuo_tanks(out, seed, opt):
    t = tables()
    if not on(opt, F_BOSSES):
        return
    import fights as F
    a = t["army"]
    es = F.entries(mission_file(ARMY))
    ks = army_pick(seed)
    nt = sum(k < ARMY_TANKS for k in ks)
    out += ["", f"Chuo Tanks: Chuo Street's tank fight (mssn{ARMY}, Chapter 2): "
            + (f"a tank fight, {nt} of {ARMY_TANKS} tanks:" if nt else f"a car fight, {len(ks)} of {ARMY_CARS} golden rhino cars:")]
    for k in ks:
        x, y, z = struct.unpack_from("<3f", mission_file(ARMY), es[a["tanks"][k]]["list"])
        if k < ARMY_TANKS:
            out.append(f"  tank {k + 1:2} ({'vanilla' if k < 6 else 'new'}): ({x:.0f}, {y:.0f}, {z:.0f})")
        else:
            out.append(f"  car  {k - ARMY_TANKS + 1:2} (mssn{ARMY_CAR_SRC}'s loop): starts at ({x:.0f}, {y:.0f}, {z:.0f})")


def bosses(out, seed, opt):
    t = tables()
    if not on(opt, F_BOSSPOOL):
        return
    import bosses
    out += ["", "Bosses (" + ("shuffled: no boss twice" if opt[F_BOSSPOOL] == 1 else "random: repeats possible") + "):"]
    where = {231: "Chuo Street, Chapter 2 (after the tanks)", 514: "the stadium, Chapter 5 (after the races)",
             751: "the Fortified Residential Zone tower, Chapter 7", 890: "the final fight, Chapter 8",
             451: "Hikage Street, Chapter 4 (the Terror Drone)"}
    for f, p in sorted(list(zip(t["bosses"], boss_picks(seed, opt)))[:BS_BIG], key=lambda x: x[0]["m"]):   # (story order)
        p = f["vanilla"] if p is None else p
        out.append(f"  mssn{f['m']:04d} {where.get(f['m'], ''):48} {bosses.NAMES[p]}" + (" (vanilla)" if p == f["vanilla"] else ""))


def mini_bosses(out, seed, opt):
    t = tables()
    if not on(opt, F_MINIBOSS):
        return
    import bosses
    out += ["", "Mini bosses (Hayashi's fights: " + " / ".join(bosses.NAMES[p] for p in bosses.MINI_POOL) + "):"]
    where = {122: "Shibuya Terminal, Chapter 1 (the cop fight)", 251: "99th Street, Chapter 2",
             241: "Rokkaku-dai Heights, Chapter 2 (round 2)", 471: "SDPP, Chapter 4 (after the entrance's cops)"}
    for f, p in list(zip(t["bosses"], boss_picks(seed, opt)))[BS_BIG:]:
        out.append(f"  mssn{f['m']:04d} {where.get(f['m'], ''):48} {bosses.NAMES[p]}" + (" (vanilla)" if p == f["vanilla"] else ""))


def clutch(out, seed, opt):
    t = tables()
    if not on(opt, F_CLUTCH):
        return
    sid = clutch_soul(seed)
    where = LEVELS[t["clutch_where"][sid]][1]
    out += ["", f"Chapter 7: Clutch (Chapter 7's start, mssn0700 / 0796) asks for default soul No. {sid + 1:03d} ({where}) instead of 40 souls"]
    mp = unlock_map(seed, opt)
    out.append(f"  then the chase: {t['names'][mp[20]]} in Clutch's place")


def chapter8(out, seed, opt):
    zb = ch8_pick(seed, opt)
    if zb is not None:
        import ch8_pool
        out += ["", f"Chapter 8: the Zero Beat fight (mssn{CH8_MISSION}) also has {ch8_pool.POOL[zb][3]}"]


def spotlights(out, seed, opt):
    t = tables()
    if not on(opt, F_SPOT):
        return
    import fights as F
    sd = mission_file(SPOT)
    es = F.entries(sd)
    for side, (a, (_, name)) in enumerate(zip(t["spot"], SPOT_SIDES)):
        ks = spot_pick(seed, side)
        out += ["", f"99th Spotlights: 99th Street's spotlight fight (mssn{SPOT}, Chapter 2), {name}: {len(ks)} of {len(a['lights'])} lights:"]
        for k in ks:
            x, y, z = struct.unpack_from("<3f", sd, es[a["lights"][k]]["list"])
            out.append(f"  light {k + 1:2} ({'vanilla' if k < a['vanilla'] else 'new'}): ({x:.0f}, {y:.0f}, {z:.0f})")


def kibo(out, seed, opt):
    t = tables()
    if not on(opt, F_KIBO):
        return
    ks = kibo_pick(seed)
    spots = t["kibo"]["spots"]
    out += ["", f"Kibo Helicopters: Kibogaoka Hill's helicopter fight (mssn{KIBO}, Chapter 4): {len(ks)} of {len(spots)} spots:"]
    for k, jet in ks:
        x, y, z = spots[k]
        out.append(f"  {'jet ' if jet else 'heli'} at {'vanilla heli ' + str(k + 1) if k < KIBO_VANILLA else 'new spot ' + str(k - KIBO_VANILLA + 1)}"
                   f" ({x:.0f}, {y:.0f}, {z:.0f})")


def devices(out, seed, opt):
    if not (any(len(opt) > f and opt[f] for f in (F_SWITCHES, F_DEVICES))):
        return
    import fights as F
    names = {(360, 0): "Sewer switches (mssn0360, Chapter 3)",
             (750, 0): "Fortified Residential Zone blue devices (mssn0750, Chapter 7)",
             (750, 1): "Fortified Residential Zone red devices (mssn0750, Chapter 7)"}
    for sm, entry, total, feat, key in SWITCH_SETS:
        if not opt[feat]:
            continue
        pool = SWITCH_POOL.get((sm, entry), total)
        n, keep = switch_pick(seed, key, SWITCH_MAX.get((sm, entry), total), feat, pool)
        clock = f", timer {frz_secs(n, opt) // 60}:{frz_secs(n, opt) % 60:02d}" if sm == 750 else ""
        src = f"of all {pool} spots (blue and red)" if pool != total else f"of the vanilla {total}"
        out += ["", f"{names[(sm, entry)]}: spray {n} {src}{clock}:"]
        es = F.entries(mission_file(f"{sm:04d}"))
        recs = es[entry]["records"] + (es[1 - entry]["records"] if pool != total else [])
        out += [f"  switch {k}: ({recs[k][0]:.0f}, {recs[k][1]:.0f}, {recs[k][2]:.0f})" for k in keep]


SECTIONS = (
    settings_lines, looks, crew, unlocks, test_runs, music, spray_cans, souls_tape, tags, goals, tricks, challenges,
    tutorial, stats, colours, fights, traffic, people, skyboxes, gangs, tag_battles, battles, exits, graffiti,
    noise_tanks, chuo_tanks, bosses, mini_bosses, clutch, chapter8, spotlights, kibo, devices)


def spoiler(seed, opt):
    """The whole text: each section adds its lines (none when its row is Off / Vanilla)."""
    out = []
    for section in SECTIONS:
        section(out, seed, opt)
    return "\n".join(out) + "\n"
