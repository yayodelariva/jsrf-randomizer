"""The settings: their numbers (rando.c's F_*), rows, values, defaults, pages and codes; the numbers shared by the tables."""
import os
from build_options import OPTIONS

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)

F_STARTER, F_UNLOCKS, F_BILLBOARDS, F_OUTFITS, F_CANS, F_SOULS, F_TAPE, F_TUTORIAL, F_FIGHTS, F_ARCH, F_TRAILS, \
    F_GOALS, F_TAGS, F_MUSIC, F_CHAL, F_TRICKS, F_DROPS, F_BOSSES, F_SKIPTUT, F_TRAFFIC, F_SWITCHES, F_GANGS, F_TAGB, F_DEVICES, F_TANKS, F_GRAFFITI, F_FLAGB, F_DBALL, F_PRACTICE, F_FASTJET, F_SKIPCUT, F_EXITMENU, F_CH8, F_PEOPLE, F_SKY, F_TANKHUD, F_RACES, F_PARTICLES, F_SPOT, F_CLUTCH, F_XMUSIC, F_STREAMER, F_DIFF, F_EXITS, F_BOSSPOOL, F_MINIBOSS, F_IGT, F_KIBO, F_SAVEANY = range(49)   # (F_BOSSPOOL: the Bosses row, v0.8; F_BOSSES = Chuo Tanks; F_MINIBOSS: Mini bosses, v0.8)
# (F_BOSSES: Enemy fights (user, IG60l), in Story Test Runs' old slot (removed, IG60b; slot 2, Test Run unlocks, too: now
# F_BILLBOARDS): older runs read it as Vanilla)
YOYO = 6   # (the vanilla starter, id 6)
FEATURES = ("starter", "unlocks", "billboards", "outfits", "cans", "souls", "tape", "tutorial", "fights",
            "archetypes", "trails", "goals", "tags", "music", "challenges", "tricks", "drops", "enemy_fights", "skip_tutorial", "traffic", "switches", "gangs", "tagbattles", "devices", "tanks", "graffiti", "flagbattles", "deathball", "practice_skip", "fast_jet_tech", "skip_cutscenes", "exit_menu", "chapter8", "pedestrians", "skyboxes", "tank_counter", "races", "particles", "spotlights", "clutch", "expanded_music", "streamer_mode", "difficulty", "exits", "bosses", "mini_bosses", "igt_timer", "kibo_helicopters", "save_anywhere")
ROWS = ("Starter", "Character unlocks", "Billboards", "Outfits", "Spray cans", "Souls", "Tape", "Tutorial",
        "Cop fights", "Stat archetypes", "Trails", "Main goals", "Tags", "Music",
        "Street challenges", "Air and grind tricks", "Cop drops", "Chuo Tanks", "Skip Garage tutorial", "Traffic", "Sewer switches", "Rival gangs", "Tag battles", "FRZ devices", "Noise Tanks", "Your graffiti", "Flag battles", "Death Ball", "Jazz practice skip", "Fast Jet Tech", "Skippable cutscenes", "Exit to main menu", "Chapter 8", "Pedestrians", "Skyboxes", "Noise Tank counter", "Races", "Particles", "99th Spotlights", "Clutch mission", "Expanded music", "Streamer mode", "Difficulty", "Level exits", "Bosses", "Mini bosses", "In-game Timer", "Kibo Helicopters", "Save anywhere")   # (F_CLUTCH: "Clutch souls" until 2026-11-16, "Chapter 7" until 2026-12-14; rando.c opt_rows: the panel's labels)
OPT_NAMES = (("Yoyo", "Random"), ("Vanilla", "All chars shuffled"), ("Vanilla", "Shuffle ads"),
             ("Vanilla", "Random"), ("Vanilla", "Rearrange", "Random types"), ("Vanilla", "Shuffle vanilla", "Custom (exp.)"),
             ("Vanilla", "Swap with a soul"), ("Vanilla", "Random"), ("Vanilla", "Random foot units", "Hayashi only"),
             ("Vanilla", "Shuffle", "Random per stat"), ("Vanilla", "Random"), ("Vanilla", "Graffiti + extra goal", "No graffiti", "Random"),
             ("Vanilla", "Random spots", "Spots + sizes", "One spot (test)"), ("Vanilla", "Shuffle"),
             ("Vanilla", "Random amounts"), ("Vanilla", "Random"), ("Vanilla", "Random can types", "Random items"),
             ("Vanilla", "Random"), ("Off", "On"), ("Vanilla", "Random cars", "Cars + speeds"),
             ("Vanilla", "Random"), ("Vanilla", "Random"), ("Vanilla", "Random"), ("Vanilla", "Random"),
             ("Vanilla", "Random"), ("Vanilla", "Random"), ("Vanilla", "Random"), ("Vanilla", "Random"), ("Off", "On"), ("Off", "On"), ("Off", "On"), ("Off", "LT+Back"), ("Vanilla", "Custom"), ("Vanilla", "Random"), ("Vanilla", "Swap", "Random"), ("Off", "On"), ("Vanilla", "Random"), ("Vanilla", "Matched", "Random"), ("Vanilla", "Random"), ("Vanilla", "Random soul"), ("Off", "On"), ("Off", "On"), ("Normal", "Hard"), ("Vanilla", "Per chapter", "Fixed map", "Same levels"), ("Vanilla", "Shuffle", "Random"), ("Vanilla", "Random"), ("Off", "Top right", "Bottom left"), ("Vanilla", "Random"), ("Off", "On"))
DEFAULTS = (1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 3, 2, 1, 1, 1, 1, 1, 0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 0, 0, 2, 2, 1, 0, 1, 0)   # (rando.c rando_panel; Save anywhere Off (v0.9, 2026-12-14); Stat archetypes Random per stat (user, 2026-12-14); Kibo Helicopters Random (v0.8, 2026-12-10); IGT Timer Off (v0.8, 2026-12-10); Mini bosses Random (user, 2026-12-09); Bosses Random (v0.8, 2026-12-07); Level exits Fixed map (v0.5, 2026-11-26/27; 1 = Per chapter); Difficulty Normal (user, 2026-11-21); Streamer mode Off (2026-11-18); Expanded music On (user, 2026-11-17); Skip Garage tutorial off since IG60 (user); Main goals Random, Traffic Cars + speeds (user, 2026-11-12); Particles Random; 99th Spotlights Random; Clutch souls Random)
RD_OPTS = 52   # (rando.c RD_OPTS: 52 since Save anywhere (version 14); 48 since Bosses (version 12); 36 in save versions 8-9, 40 since Races (version 10), 44 since Expanded music (version 11))
RD_SITES, RD_POOL = 1536, 24   # (1134 with the races, 2026-11-11)
RD_BB_SHEETS = 8   # (rando.c rd_bb_id / rd_bb_size)
SOUL_POOL = 16   # (souls "Custom": per level that many generated spots, randomizer.new_soul_spots)
SITE_UNLOCK, SITE_RIVAL, SITE_ROOM, SITE_SPOT, SITE_GANG, SITE_GSCENE, SITE_FREE, SITE_CREW, SITE_RADIO, SITE_DBRADIO, SITE_DBTEXT = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
SITE_CSCENE = 12
ROBOY = 19
JAZZ = 21
GARAM = 8   # (rando.c GARAM: his halfpipe test 0361's radio, user 2026-12-08)
DB_RADIO = {"0511": 15, "0512": 14, "0513": 11, "0515": JAZZ, "0361": GARAM}   # (the Death Ball radio: Doom Riders, Immortals, Love Shockers, the practice's Jazz; + Garam's halfpipe / Handplant test in the sewers (user 2026-12-08: the portrait stayed Garam's))
RADIO_FACES = {1: 2, 35: ROBOY}   # (a radio portrait (speaker index) -> its crew member: Gum in 0101, Roboy (user, IG71))
ROBOY_MS = ["0100", "0101", "0200", "0300", "0400", "0600", "0700", "0701", "0800"] + [f"{3400 + i}" for i in range(14)]   # (his model (2, 19): the Garages and the move tutorials)
# the rival gangs' encounters (user): mission -> the gang (node 73 / 79 [slot, id] sites of that id)
GANGS = {"0121": 12, "0232": 12, "0242": 12, "0371": 12, "0252": 16, "0472": 14, "0481": 14, "0756": 14, "0956": 14, "0812": 23,
         "0511": 15, "0512": 14, "0513": 11,   # (+ the Death Ball rounds: Doom Riders, Immortals, Love Shockers; Jazz in slot 1 kept; user)
         "0721": 15, "0726": 11, "0921": 15, "0926": 11}   # (+ the Doom Riders / Love Shockers races, Ch7 / Ch9; user)
RD_TAGB = 32   # (+ the story races, racebattle.py: 27 entries)
# (rando.c rd_tagb: the tag battles (tagbattle.levels(): 8 story hosts + the 3 VS maps), the flag battles (flagbattle.levels(): 2 + 3) and the Death Ball rounds (deathball.levels(): the stadium + 2))
QS_TEXT_JMP = 0x28b975   # (the QS XBE: every text of the QS mod goes through this jmp fn_3d5d0 (40 calls, none direct); rando builds -> rando.c rando_qs_text: none while the randomizer panel is open, user 2026-12-14)
QS_TIMER_INIT = 0x2899e6   # (the QS XBE: its segment timer's flag set on at init; rando builds set it off, user)
PRACTICE = "0515"   # (the Death Ball practice vs Jazz: its end timer 0 s with "Jazz practice skip", rando.c rd_practice)
RD_GANG_KEYS = 64   # (rando.c rd_gang_keys: a gang's talk mission -> its encounter)   # (rando.c rd_tagb: the story tag battles, each with a file per host level)
CAN_DIR, SOUL_DIR, TAPE_DIR, LOAD_DIR = 132, 172, 268, 52
# the panel's pages (rando.c pn_pages) and the settings code: their rows in the pages' order (rando.c pn_feat; user, IG60b)
PAGES = (("Gameplay Settings", (F_DIFF, F_TUTORIAL, F_ARCH, F_TAGS, F_CANS, F_SOULS, F_TAPE, F_CHAL, F_UNLOCKS, F_TRAFFIC, F_EXITS, F_IGT)),   # (Level exits here from the Mission page: user, 2026-12-14)
         ("Mission Settings", (F_GOALS, F_TAGB, F_FLAGB, F_RACES, F_SWITCHES, F_DBALL, F_TANKS, F_CLUTCH, F_DEVICES, F_CH8)),   # (user, 2026-12-14)
         ("Enemy Settings", (F_FIGHTS, F_DROPS, F_MINIBOSS, F_BOSSPOOL, F_BOSSES, F_SPOT, F_KIBO)),   # (user, 2026-12-14)
         ("Cosmetic Settings", (F_STARTER, F_OUTFITS, F_TRAILS, F_GRAFFITI, F_GANGS, F_TRICKS, F_MUSIC, F_XMUSIC, F_BILLBOARDS, F_PEOPLE, F_SKY, F_PARTICLES)),
         ("QOL Settings", (F_SKIPTUT, F_PRACTICE, F_TANKHUD, F_FASTJET, F_SKIPCUT, F_EXITMENU, F_SAVEANY, F_STREAMER)))
CODE_FEATS = tuple(f for _, fs in PAGES for f in fs)   # (49 digits, written with dashes; 48 with dashes before the Save anywhere row (MU4); 44 before v0.8; 43 before the Level exits row; 42 before the Difficulty row; 41 before the Streamer mode row; 40 before the Expanded music row; 39 before the Clutch souls row; 38 before the 99th Spotlights row; 37 before the Particles row; 36 with Races; 35 before the Noise Tank counter row; 33 before Pedestrians and Skyboxes; 32 before the Chapter 8 row; 31 in IG60g-k: no Enemy fights; 30 in IG60b-f: nor Billboards)
# the code's order up to v0.8 (48 digits, never a dash: how parse_opts tells them apart; the shorter codes come from it)
V08_CODE_FEATS = (F_DIFF, F_TUTORIAL, F_ARCH, F_TAGS, F_CANS, F_SOULS, F_TAPE, F_CHAL, F_UNLOCKS, F_TRAFFIC, F_IGT,
                  F_GOALS, F_TAGB, F_FLAGB, F_SWITCHES, F_DBALL, F_DEVICES, F_TANKS, F_CLUTCH, F_CH8, F_RACES, F_EXITS,
                  F_FIGHTS, F_DROPS, F_BOSSES, F_SPOT, F_KIBO, F_BOSSPOOL, F_MINIBOSS) + PAGES[3][1] + tuple(f for f in PAGES[4][1] if f != F_SAVEANY)
# the code's order before IG60b (31 digits, Story Test Runs' digit at 17; the shorter ones lack the newest)
OLD_CODE_FEATS = (F_STARTER, F_OUTFITS, F_TRAILS, F_ARCH, F_TRICKS, F_TUTORIAL, F_UNLOCKS, F_TAGS, F_CANS, F_SOULS, F_TAPE,
                  F_FIGHTS, F_DROPS, F_GOALS, F_CHAL, F_MUSIC, F_BOSSES, F_SKIPTUT, F_TRAFFIC, F_SWITCHES, F_GANGS, F_TAGB,
                  F_DEVICES, F_TANKS, F_GRAFFITI, F_FLAGB, F_DBALL, F_PRACTICE, F_FASTJET, F_SKIPCUT, F_EXITMENU)


def settings_code(opt):
    """As the panel's code page and SPOILER.TXT: a group per page, a dash every 3 digits."""
    pages = ("".join(str(opt[f]) for f in fs) for _, fs in PAGES)
    return "  ".join("-".join(p[i:i + 3] for i in range(0, len(p), 3)) for p in pages)


def parse_opts(s):
    """A settings code (rando.c pn_feat's order: 32 digits, the pages' rows (since IG60b; 31 in IG60g-k, 30 in IG60b-f); before it OLD_CODE_FEATS: 31 digits (29 before IG60b: no Skippable cutscenes, no Exit to main menu; 27 before IG60: no Jazz practice skip, no Fast Jet Tech; 26 before IG59q: no Death Ball; 25 before IG59o: no Flag battles; 24 before IG59k: no Your graffiti; 22 before IG59h: no FRZ devices, no Noise Tanks; 21 before IG57b: no Tag battles; 20 before IG57: no Rival gangs; 19 before IG56: no Sewer switches; 18 before IG55: no Traffic; 17 before IG52: no Skip Garage tutorial, Tutorial 2 = skip); older codes lack the newer digits, read as
    vanilla: 16 no Story Test Runs (IG36-IG40), 15 no Cop drops (IG34-IG35), 14 no Air tricks, 13 no Street
    challenges) -> the option per feature."""
    if not s:
        return list(DEFAULTS)
    d = [int(c) for c in s.replace("-", "").replace(" ", "")]   # (the panel: dashes in IG60b, grouped by page with spaces since IG60c)
    # (a code from before the 99th Spotlights row: Vanilla, as those builds played; Enemy Settings then Cop fights, Chuo Tanks, Cop drops)
    no_kibo = tuple(f for f in V08_CODE_FEATS if f != F_KIBO)   # (a code from before the Kibo Helicopters row (v0.8): Vanilla)
    no_igt = tuple(f for f in no_kibo if f != F_IGT)   # (a code from before the IGT Timer row (v0.8): Off, display only)
    no_mini = tuple(f for f in no_igt if f != F_MINIBOSS)   # (a code from before the Mini bosses row (BS2 builds): Vanilla)
    no_bpool = tuple(f for f in no_mini if f != F_BOSSPOOL)   # (a code from before the Bosses row: Vanilla, as those builds played)
    no_exits = tuple(f for f in no_bpool if f != F_EXITS)   # (a code from before the Level exits row: Vanilla, as those builds played)
    no_diff = tuple(f for f in no_exits if f != F_DIFF)   # (a code from before the Difficulty row: Normal)
    no_streamer = tuple(f for f in no_diff if f != F_STREAMER)   # (a code from before the Streamer mode row: Off)
    no_xmusic = tuple(f for f in no_streamer if f != F_XMUSIC)   # (a code from before the Expanded music row: Off)
    no_clutch = tuple(f for f in no_xmusic if f != F_CLUTCH)   # (a code from before the Clutch souls row: Vanilla)
    no_spot = tuple(f for f in no_clutch if f not in (F_SPOT, F_DROPS, F_BOSSES) or f == F_FIGHTS)
    i = no_spot.index(F_FIGHTS) + 1
    no_spot = no_spot[:i] + (F_BOSSES, F_DROPS) + no_spot[i:]
    no_particles = tuple(f for f in no_spot if f != F_PARTICLES)   # (a code from before the Particles row: Vanilla, as those builds played)
    no_races = tuple(f for f in no_particles if f != F_RACES)   # (a code from before the Races row: Vanilla, as those builds played)
    no_counter = tuple(f for f in no_races if f != F_TANKHUD)   # (a code from before the Noise Tank counter row: display only, nothing in the seed)
    no_sky = tuple(f for f in no_counter if f != F_SKY)   # (a code from before the Skyboxes row: Vanilla, as those builds played)
    no_people = tuple(f for f in no_sky if f != F_PEOPLE)   # (from before the Pedestrians row too)
    base = tuple(f for f in no_people if f != F_CH8)   # (from before the Chapter 8 row too)
    if "-" in s and len(d) == len(CODE_FEATS):
        feats = CODE_FEATS
    elif "-" in s and len(d) == len(CODE_FEATS) - 1:   # (RANDO_MU4's code: no Save anywhere row yet: Off; a "no_kibo" build (v0.8 only) has as many)
        feats = tuple(f for f in CODE_FEATS if f != (F_KIBO if OPTIONS.on("no_kibo") else F_SAVEANY))
    elif len(d) == len(V08_CODE_FEATS):
        feats = V08_CODE_FEATS
    elif len(d) == len(no_kibo):
        feats = no_kibo
    elif len(d) == len(no_igt):
        feats = no_igt
    elif len(d) == len(no_mini):
        feats = no_mini
    elif len(d) == len(no_bpool):
        feats = no_bpool
    elif len(d) == len(no_exits):
        feats = no_exits
    elif len(d) == len(no_diff):
        feats = no_diff
    elif len(d) == len(no_streamer):
        feats = no_streamer
    elif len(d) == len(no_xmusic):
        feats = no_xmusic
    elif len(d) == len(no_clutch):
        feats = no_clutch
    elif len(d) == len(no_spot):
        feats = no_spot
    elif len(d) == len(no_particles):
        feats = no_particles
    elif len(d) == len(no_races):
        feats = no_races
    elif len(d) == len(no_counter):
        feats = no_counter
    elif len(d) == len(no_sky):
        feats = no_sky
    elif len(d) == len(no_people):
        feats = no_people
    elif len(d) == len(base):
        feats = base
    elif len(d) == len(base) - 1:   # (IG60g-k: the pages' order, no Enemy fights)
        feats = tuple(f for f in base if f != F_BOSSES)
    elif len(d) == len(base) - 2:   # (IG60b-f: nor Billboards)
        feats = tuple(f for f in base if f not in (F_BOSSES, F_BILLBOARDS))
    else:
        order = (F_EXITMENU, F_SKIPCUT, F_FASTJET, F_PRACTICE, F_DBALL, F_FLAGB, F_GRAFFITI, F_TANKS, F_DEVICES, F_TAGB, F_GANGS, F_SWITCHES, F_TRAFFIC, F_SKIPTUT, F_BOSSES, F_DROPS, F_TRICKS, F_CHAL)   # (the newest first)
        gone = order[:len(OLD_CODE_FEATS) - len(d)]
        feats = tuple(f for f in OLD_CODE_FEATS if f not in gone)
    assert len(d) == len(feats), s
    opt = [0] * len(FEATURES)
    for f, v in zip(feats, d):
        if f == F_TUTORIAL and v == 2 and len(d) < 18:   # (Tutorial "Skip" before IG52: now its own toggle)
            v, opt[F_SKIPTUT] = 0, 1
        opt[f] = min(v, len(OPT_NAMES[f]) - 1)   # (a value a later build dropped: Tags "One spot (test)" -> Spots + sizes, as rando_read_file)
    assert all(0 <= v < len(OPT_NAMES[i]) for i, v in enumerate(opt)), s
    return opt
