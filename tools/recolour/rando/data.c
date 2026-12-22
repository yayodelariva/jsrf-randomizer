/* The settings' numbers, the run, the tables the build fills, the option names. A part of rando.c, which includes them all in order (one unit). */

/* (F_BOSSES: Enemy fights (user, IG60l), in Story Test Runs' old slot (removed, IG60b; slot 2, Test Run unlocks, too: now
 * F_BILLBOARDS): the later features keep their numbers, the seeds' streams and the save's layout; older runs read it as Vanilla) */
enum { F_STARTER, F_UNLOCKS, F_BILLBOARDS, F_OUTFITS, F_CANS, F_SOULS, F_TAPE,
       F_TUTORIAL, F_FIGHTS, F_ARCH, F_TRAILS, F_GOALS, F_TAGS, F_MUSIC, F_CHAL, F_TRICKS, F_DROPS, F_BOSSES, F_SKIPTUT, F_TRAFFIC, F_SWITCHES, F_GANGS, F_TAGB, F_DEVICES, F_TANKS, F_GRAFFITI, F_FLAGB, F_DBALL, F_PRACTICE, F_FASTJET, F_SKIPCUT, F_EXITMENU, F_CH8, F_PEOPLE, F_SKY, F_TANKHUD, F_RACES, F_PARTICLES, F_SPOT, F_CLUTCH, F_XMUSIC, F_STREAMER, F_DIFF, F_EXITS, F_BOSSPOOL, F_MINIBOSS, F_IGT, F_KIBO, F_SAVEANY, F_COUNT };   /* (F_SAVEANY: Save anywhere, v0.9 2026-12-14: byte 48 of RD_OPTS 52) */   /* (F_KIBO: Kibo Helicopters, v0.8 2026-12-10: byte 47, the last of RD_OPTS 48; 0 = Vanilla in older saves) */   /* (F_IGT: IGT Timer, v0.8 2026-12-10: Off / Top right / Bottom left, display only) */   /* (F_BOSSPOOL: the Bosses row, v0.8; F_BOSSES = Chuo Tanks; F_MINIBOSS: Mini bosses, v0.8 2026-12-09: byte 45 of RD_OPTS 48, 0 = Vanilla in version-12 saves from before it) */
#define RD_OPTS 52   /* (52 since Save anywhere (v0.9, 2026-12-14, version 14: room for 3 more rows); 48 since Bosses (v0.8, 2026-12-07, version 12: room for 3 more rows); 44 (full) since Level exits (v0.5, 2026-11-26, still version 11: 0 = Vanilla); 41 used since Expanded music (version 11, 2026-11-17), 42 since Streamer mode (still version 11: its byte was 0 = Off), 43 since Difficulty (2026-11-21, still version 11: 0 = Normal); 16 in the version-3 file, 20 in version 4, 24 in version 5, 32 in versions 6-7, 36 in versions 8-9: rando_read_file converts; 37 used since Races, 38 since Particles, 39 since 99th Spotlights, 40 (full) since Clutch souls) */
#define RANDO_MAGIC 0x444E4152u   /* "RAND" */
#define RD_SITES 1536   /* (1134 with the races, racebattle.py, 2026-11-11); (871 with Roboy's spots (SITE_CREW), 2026-10-31; 537 with SITE_FREE, IG59j; 645 with the VS tag battles + flag battles, IG59o; 804 with the gangs' SITE_FREE) */
#define RD_POOL 24

#define FRZ_HARD_BASE 225   /* (the FRZ devices' timers on Difficulty Hard: 1 = 3:45 ... 16 = 5:00, 5 s a device, user 2026-12-20; mission_switches, the spoiler) */
#define FRZ_HARD_STEP 5
#define FRZ_TIME(r, secs, n) ((r)->opt[F_DIFF] ? FRZ_HARD_BASE + FRZ_HARD_STEP * ((n) - 1) : (secs)[n])
struct rando_run { u32 active, seed; u8 opt[RD_OPTS]; u8 tag_mark[16]; u32 igt, igt_skip; };   /* igt_skip (version 14, v0.9): the part of igt added for skipped cutscenes */   /* igt (version 13, v0.8): the run's in-game time in game updates (rando_igt), bit 31 = stopped (the final boss beaten) */   /* tag_mark: per tag level the last chapter its save entries were cleared in */

/* build tables */
u8 rd_can_set[1000] = { 0xFF };    /* mission -> can set (0xFF none; | 0x80 the Garage: kinds kept in "types") */
u8 rd_soul_set[1000] = { 0xFF };   /* mission -> level of souls / tape (0xFF none) */
float rd_tape[64][4] = { { 0 } };  /* level -> the tape's x, y, z, 1 = the level has one */
#define SOUL_POOL 16
float rd_soul_pool[16][SOUL_POOL][3] = { { { 0 } } };   /* souls "Custom": level -> generated spots */
u8 rd_soul_pool_n[16] = { 0 };
/* tags: mission -> tag level (0xFF none); per level its tags' own ids outside the Graffiti
 * Stop group 3 and the vanilla sizes of groups 0 / 1 */
#define TAG_IDS 64
u8 rd_tag_set[1000] = { 0xFF };
struct rd_tagl { u8 n, ng, save, pad; u8 ids[TAG_IDS]; } rd_tag_levels[16] = { { 0, 0, 0, 0, { 0 } } };
u8 rd_tag_var[16][TAG_IDS] = { { 0 } };   /* per tag the size classes of its variants (bit c) */
u16 rd_tag_bar[16][TAG_IDS] = { { 0 } };   /* per tag the chapters it never shows in (bit ch; rando_ingame.py TAG_BARS: a spot closed off then) */
struct rd_site { u16 mission; u8 kind; u8 value; u32 offset; } rd_sites[RD_SITES] = { { 0xFFFF, 0, 0, 0 } };
u8 rd_node_pool[RD_POOL] = { 0xFF };   /* the characters unlock nodes give (sorted), 0xFF ends */
u8 rd_tr_pool[RD_POOL] = { 0xFF };     /* the characters Test Runs give (sorted) */
u8 rd_starters[RD_POOL] = { 0xFF };    /* the starter pool */
int rd_unlock_table[14] = { -2 };      /* vanilla 0x21c1fc */
int rd_char_list[24] = { -2 };         /* 0x21c450: list position -> character id */
char rd_names[24][16] = { "x" };       /* character id -> display name */
char rd_label[64] = "RANDO";
u32 rd_label_always = 0;   /* (spec "label_always", debug builds: the label on every frame in the pixel font, rando_frame; user 2026-11-08, the alpha) */
/* debug line (spec "debug": true): the last missions the read hook saw, each "<id><a|-><F n>"
 * (a = a run is active, F n = n fight entries edited) */
u32 rd_debug = 0;
/* spec "release" (user 2026-12-16: "make sure that release versions dont contain any kind of debugging information on screen"):
 * the debug build's logs (CRASH / FREEZE / STALL / STATE.TXT) without its text: no debug lines, nothing of ours on Now
 * Loading, the disc error as vanilla */
u32 rd_release = 0;
#define DBG_SHOWN (rd_debug && !rd_release)
/* Start chapter (spec "test_chapter": true; testing only, user: never in a release): a panel row
 * on the Debugging Settings page (IG60b), not in the settings code or the save. New Game then opens chapter rd_start_ch
 * (mssnN96, its opening cutscenes, as a chapter end does) as if every earlier chapter was done:
 * rd_ch_flags = (the chapter that first switches it on, signal) for every bank 2 / 3 flag a
 * chapter 1-8 mission switches on and none switches off (0xa2, a race running, is both), street
 * challenges' done flags included; the earlier chapters' unlock nodes (the run's map) unlocked */
u32 rd_chapter_test = 0;
/* test only (spec "test_souls", never a release): Back + D-pad up / down / right / left in a game =
 * graffiti souls collected +1 / -1 / +10 / -10 (the ids in rd_soul_ids' order: the story's, so a raise
 * takes the earliest chapters' souls first); Start chapter raises the count to rd_ch_souls[n], the
 * story's soul gates (condition 29: souls collected >= args[0], 0250 Rapid 99 25, 0700 / 0796 Clutch
 * 40) up to that chapter */
u32 rd_soul_test = 0;
/* test (spec "menu_debug"): the pause menu's flags on the debug block (user: the Graffiti Stop menu away from a
 * stop, vanilla.md): game slot 0x1b3 (bit 0x1 = at a stop), the player's in-a-stop (+0x2c4) and set-it (+0x458) */
u32 rd_menu_dbg = 0;
u8 rd_soul_ids[256] = { 0xFF };   /* every story soul id, first chapter first (0xFF ends) */
u8 rd_ch_souls[10] = { 0 };
static u32 rd_soul_shown;          /* (frames the souls line stays up after a change) */
u16 rd_ch_flags[2 * 192] = { 0xFFFF };
static u8 rd_start_ch = 1;
static struct { u16 m, used; u8 active, fights, flag; } rd_log[8];
/* every mission file the ISO ships: (id, FNV-1a of its first FP_LEN bytes); the read hook
 * checks the loader's id against the file it holds (RANDO_IG4: 0113 kept vanilla cops,
 * IG6: a Dogenzaka soul at Shibuya Terminal's tape spot) */
#define FP_LEN 900
#define RD_FPS 512   /* (rando_ingame.py RD_FPS: 213 vanilla + the battles' + the races' 78; 320 before the races) */
struct rd_fp { u16 m, pad; u32 h; } rd_fps[RD_FPS] = { { 0xFFFF, 0, 0 } };
static u32 rd_log_n, rd_fight_edits;
static u32 rd_cur_mission = 0xFFFF;   /* the last mission the read hook edited (its "used" id) */
static u32 rd_cur_raw = 0xFFFF;       /* (the id the loader asked for) */
static u8 *game_object(int id);
/* the mission running now: the mission object's (game object 9, +0x58 = chapter << 16 | level, set by
 * its constructor fn_4a910 on every load) rather than the read hook's, which doesn't run for a mission
 * the loader still holds (fn_30490: in its list = no read; user, a full playthrough: 0510 after 0515
 * kept 0515's id and the Death Ball rounds stayed vanilla); the hook's "used" id when they agree (a file
 * that is another mission's, rd_fps) */
/* chapter << 16 | level -> the mission number, as the file name is built (`mssn%1d%1d%1d%1d`: the last
 * two digits of each, 0x30530): an exit of type 251 stores its record's whole number as the level
 * (fn_53fb0: 0665's (251, 666) = chapter 6, level 666 -> mssn0666), which chapter * 100 + level read
 * as 1266 (user, IG58b: Jazz's race and unlock stayed vanilla; 0510 from (251, 510) was 1010) */
static u32 mission_id(u32 v)
{
    return (v >> 16) % 100 * 100 + (v & 0xFFFF) % 100;
}

static u32 cur_mission(void)
{
    u8 *ms = game_object(9);
    if (!ms)
        return rd_cur_mission;
    u32 v = *(u32 *)(ms + 0x58), m = mission_id(v);
    return m == rd_cur_raw ? rd_cur_mission : m;
}
enum { SITE_UNLOCK = 1, SITE_RIVAL = 2, SITE_ROOM = 3, SITE_SPOT = 4, SITE_GANG = 5, SITE_GSCENE = 6, SITE_FREE = 7, SITE_CREW = 8, SITE_RADIO = 9, SITE_DBRADIO = 10, SITE_DBTEXT = 11, SITE_CSCENE = 12 };   /* (CSCENE: a challenger in a mission's scenes only, Cube 0370 e046 / e047) */
#define ROBOY 19   /* (SITE_CREW: a talk-spot entry of Roboy (Garages 0100-0800, the tutorial 0101, the move tutorials 3400-3413) or of Corn / Gum (0101): value = the character, offset = the entry) */
#define LOAD_ROOM 9   /* (the build's room after the load list: 7 enemy files + a rival + a talk-spot challenger, shared) */
/* phase 2 */
struct rd_step { u32 offset; u8 kind, lo, hi, more; } rd_tut_steps[8] = { { 0, 0, 0, 0, 0 } };  /* kind 0 float, 1 int, 2 int - 1; more: > the step before */
u8 rd_tut_texts[2048] = { 0 };   /* (u32 slot, u16 room, u16 n, template[n] padded to 4)..., u32 0 */
struct rd_fight { u16 mission, n; u32 room, load_room; } rd_fights[128] = { { 0xFFFF, 0, 0, 0 } };
u8 rd_kind_files[32][6] = { { 0xFF } };   /* enemy kind -> its enemy files (0xFF ends) */
float rd_ring[6][5][2] = { { { 0 } } };   /* gun units: size, k -> x / z offset on the ring */
u16 rd_arch_offs[96] = { 0xFFFF };        /* archetype values: offsets in the stats block, 0xFFFF ends */
u32 rd_arch_vals[16][96] = { { 0 } };     /* per archetype the values (raw) */
u8 rd_arch_own[24] = { 0xFF };            /* character index -> its archetype (0xFF: not playable) */
u32 rd_arch_block[24] = { 0 };            /* character index -> its stats block in <name>.bin */
u32 rd_arch_check[24] = { 0 };            /* the vanilla value at the first offset (a stale file: skipped) */
u32 rd_arch_count = 0;
/* ck: per soul record the street challenge that unlocks it (1 grind combo, 2 air combo, 3 tricks,
 * 4 points, 5 the Sewage levels' 2nd points; 0 none: the default souls 5-7) */
struct rd_goal { u32 mission, n, and_a, and_cnt, msg_in, text, S, X, tape, T[8], ids[8], row_va, row_ptr, D, tin[8], main; u8 ck[8]; u32 first[2], armed, unl, nf, fights[4], gate[2], ns, stopf, sp; } rd_goals[12] = { { 0xFFFF } };
static char rd_goal_note[12][96];
static u32 rd_stops_dbg[2];   /* (defined with the Graffiti Stops goal, stops_frame) */
static u32 rd_frz_blue, rd_frz_red;   /* (FRZ devices sprayed per phase since 0750 was read: rando_switch_done; reset by rando_mission, RS6) */
static u32 rd_frz_resets, rd_frz_last_load;   /* (debug FD line: the counter's resets, the last mission file read; RS6) */
static u32 rd_frz_dbg[5];   /* (the debug line's "FD": device hook hits, last mission, beaten, n, the step reached; RS3) */
/* tag battles (F_TAGB, tagbattle.py), flag battles (F_FLAGB, flagbattle.py) and the Death Ball rounds (F_DBALL,
 * deathball.py): per story battle its entrance
 * (mission, exit record), its row and a file per pool level (n; levels()' order: the story hosts, then the VS
 * maps; file[own] = the battle itself, vanilla) */
#define RD_TAGB 32   /* (+ the story races, racebattle.py, F_RACES: 27 entries) */
struct rd_tagb { u16 battle, from, exit, own, feat, n; u16 file[12]; } rd_tagb[RD_TAGB] = { { 0xFFFF } };
u32 rd_rank = 0;              /* the last Test Run results' rank (hook 0x738a3; 5 = Jet; unused since Story Test Runs went) */
/* better Jet Tech (user; "Fast Jet Tech", a QOL setting since IG60): per Jet Tech run its Jet threshold (points) */
struct rd_tech { u16 mission, pad; u32 jet; } rd_tech[16] = { { 0xFFFF, 0, 0 } };
static u32 rd_tech_score, rd_tech_jet;
static int rd_tech_done;
static u32 rd_tech_dbg[6];   /* (the debug line: the lookup's steps; IG43) */

/* option values per feature (0 = off) and their names */
static const u8 opt_count[] = { 2, 2, 2, 2, 3, 3, 2, 2, 3, 3, 2, 4, 4, 2, 2, 2, 3, 2, 2, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 2, 2, 3, 2, 2, 2, 2, 2, 4, 3, 2, 3, 2, 2 };   /* (Save anywhere 2: SA1b, user 2026-12-14: SA1 left it out, its 0 crashed the panel on that row) */   /* (Skyboxes 3: Vanilla / Swap / Random, 2026-11-11; Particles 3, 2026-11-13) */
static const char *const opt_rows[] = { "Starter", "Character unlocks", "Billboards", "Outfits",
                                               "Spray cans", "Souls", "Tape", "Tutorial", "Cop fights",
                                               "Stat archetypes", "Trails", "Main goals", "Tags", "Music",
                                               "Street challenges", "Air and grind tricks", "Cop drops", "Chuo Tanks",
                                               "Skip Garage tutorial", "Traffic", "Sewer switches", "Rival gangs",
                                               "Tag battles", "FRZ devices", "Noise Tanks", "Your graffiti",
                                               "Flag battles", "Death Ball", "Jazz practice skip", "Fast Jet Tech",
                                               "Skippable cutscenes", "Exit to main menu", "Chapter 8", "Pedestrians", "Skyboxes", "Noise Tank counter", "Races", "Particles", "99th Spotlights", "Clutch mission", "Expanded music", "Streamer mode", "Difficulty", "Level exits", "Bosses", "Mini bosses", "In-game Timer", "Kibo Helicopters", "Save anywhere" };   /* (F_CLUTCH: "Clutch souls" until 2026-11-16, user: "Chapter 7") */
static const char *const opt_names[][4] = {
    { "Yoyo", "Random" }, { "Vanilla", "All chars shuffled" }, { "Vanilla", "Shuffle ads" },
    { "Vanilla", "Random" }, { "Vanilla", "Rearrange", "Random types" }, { "Vanilla", "Shuffle vanilla", "Custom (exp.)" },
    { "Vanilla", "Swap with a soul" }, { "Vanilla", "Random" }, { "Vanilla", "Random foot units", "Hayashi only" },
    { "Vanilla", "Shuffle", "Random per stat" }, { "Vanilla", "Random" }, { "Vanilla", "Graffiti + extra goal", "No graffiti", "Random" },
    { "Vanilla", "Random spots", "Spots + sizes", "One spot (test)" }, { "Vanilla", "Shuffle" },
    { "Vanilla", "Random amounts" }, { "Vanilla", "Random" },
    { "Vanilla", "Random can types", "Random items" }, { "Vanilla", "Random" }, { "Off", "On" },
    { "Vanilla", "Random cars", "Cars + speeds" }, { "Vanilla", "Random" },
    { "Vanilla", "Random" }, { "Vanilla", "Random" }, { "Vanilla", "Random" },
    { "Vanilla", "Random" }, { "Vanilla", "Random" }, { "Vanilla", "Random" }, { "Vanilla", "Random" },
    { "Off", "On" }, { "Off", "On" }, { "Off", "On" }, { "Off", "LT+Back" }, { "Vanilla", "Custom" }, { "Vanilla", "Random" }, { "Vanilla", "Swap", "Random" }, { "Off", "On" }, { "Vanilla", "Random" }, { "Vanilla", "Matched", "Random" }, { "Vanilla", "Random" }, { "Vanilla", "Random soul" }, { "Off", "On" }, { "Off", "On" }, { "Normal", "Hard" }, { "Vanilla", "Per chapter", "Fixed map", "Same levels" }, { "Vanilla", "Shuffle", "Random" }, { "Vanilla", "Random" }, { "Off", "Top right", "Bottom left" }, { "Vanilla", "Random" }, { "Off", "On" }
};   /* (Level exits: Per chapter / Fixed map, user 2026-11-27; Same levels, user 2026-11-27) */

/* every per-row table has exactly one entry per row (SA1: a short opt_count was silently 0-filled and crashed) */
_Static_assert(sizeof opt_count == F_COUNT, "opt_count: one entry per row");
_Static_assert(sizeof opt_rows / sizeof *opt_rows == F_COUNT, "opt_rows: one entry per row");
_Static_assert(sizeof opt_names / sizeof *opt_names == F_COUNT, "opt_names: one entry per row");

/* the values a row offers: a test or experimental value (the last one: Tags "One spot (test)", Cop fights "Hayashi
 * only", Souls "Custom (exp.)") only in test builds (spec "test_chapter", not "debug": a release debug build has the
 * readouts but none of these; user 2026-11-06: no test and no experimental options in releases) */
#define OPT_N(f) (opt_count[f] - (!rd_chapter_test && ((f) == F_TAGS || (f) == F_FIGHTS || (f) == F_SOULS)))

/* one line about each panel row (the seed, the settings, Defaults) */
static const char *const opt_help[] = {
    "Same seed + settings = the same game", "The character a new game starts as",
    "Who each challenge + Test Run unlocks (+ who you face)", "Wall-rideable billboards: their ads shuffled",
    "Random outfit colours", "Can kinds moved around or redrawn", "Graffiti souls on each other's spots",
    "The level's tape swaps with a soul", "Garage tutorial: vanilla or a Roboy lesson",
    "Random foot units in the fights", "Shuffle: another archetype; per stat: any vanilla value", "Random trail colours",
    "Randomizes every level's completion goal", "Randomizes density, location and sizes of graffiti marks",
    "Chapter setlists shuffled, a random Garage song",
    "Random targets: Normal around vanilla, Hard higher",
    "Every character's air and grind tricks at random",
    "Knocked-down cops drop random cans (+ item boxes, ball)",
    "Randomizes the amount and location of the tanks",
    "New Game starts in the Garage, after its tutorial",
    "Randomizes the cars' models and the traffic speed",
    "Randomizes the amount and location of the switches",
    "Poison Jam, Rapid 99, Immortals: another character",
    "Story tag battles held in a random level",
    "Randomizes the amount and location of the devices. Lowers the timers",
    "Ch6 cleanup: goal 120-400, more tanks in clusters",
    "New Game: your five graffiti (one per size) at random",
    "Rapid 99, Love Shockers: Jet Flag in a random level",
    "Ch5 Death Ball rounds: the stadium or a Ball Hog map",
    "Ch5 practice vs Jazz ends right after the pass",
    "A Jet Tech run ends as soon as you reach Jet score",
    "Every cutscene skippable with A, seen or not",
    "LT + Back: back to the main menu",
    "Custom: straight to Zero Beat, with random extra enemies",
    "A random mix per level: people, dogs, cats, pigeons",
    "Swap: another stage's sky; Random: each part",
    "Ch6 cleanup: tanks destroyed / goal on the HUD",
    "Story races held on a random VS race map",
    "Grind, boost, wallride, spray + brake effect colours",
    "Ch2 99th Street: random amount and spots of spotlights",
    "Ch7: Clutch asks for one default soul, then the chase",
    "Music Shuffle: new setlists join the pool (if installed)",
    "No setlists or songs with copyrighted music",
    "Hard: barricade tags in the pool, higher challenges",
    "Chapter/Fixed: new links; Same levels: doors move",
    "Story bosses from a pool of 6; Shuffle: no repeats",
    "Hayashi's 4 fights: Hayashi, Akumu or flame chick",
    "In-game time (loads not counted), saved with the run",
    "Ch4 Kibogaoka: helis and jets, random amount and spots",
    "Pause menu SAVE; loads at the nearest Graffiti Stop",
    "A: every setting back to its default" };
_Static_assert(sizeof opt_help / sizeof *opt_help == F_COUNT + 2, "opt_help: the seed, one per row, Defaults");

#define RANDO_DEFAULTS_LIST 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 3, 2, 1, 1, 1, 1, 1, 0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 0, 0, 2, 2, 1, 0, 1, 0
#define RANDO_DEFAULTS { RANDO_DEFAULTS_LIST }   /* (Save anywhere Off; Stat archetypes Random per stat (user, 2026-12-14); Kibo Helicopters Random (v0.8, 2026-12-10); Mini bosses Random (user, 2026-12-09); Bosses Random (v0.8, 2026-12-07: every fight × boss passed the bench); Level exits Fixed map (v0.5, 2026-11-26/27); Difficulty Normal (user, 2026-11-21); Streamer mode Off; Expanded music On (user, 2026-11-17); Skip Garage tutorial off, IG60 (user); Main goals Random, Traffic Cars + speeds (user, 2026-11-12); Particles Random; 99th Spotlights Random; Clutch souls Random) */
_Static_assert(sizeof (u8[]) { RANDO_DEFAULTS_LIST } == F_COUNT, "RANDO_DEFAULTS: one per row");
static const u8 opt_default[F_COUNT] = RANDO_DEFAULTS;
struct rando_run rando_panel = { 0, 0, RANDO_DEFAULTS };   /* the title menu's (defaults) */
struct rando_run rando_cur;                                      /* the running game's */

static struct rando_file {
    u32 magic, version;
    struct rando_run slot[3];
} rfile;
#define V3_SLOT (8 + 16 + 16)   /* the version-3 file (RD_OPTS 16) */
#define V3_SIZE (8 + 3 * V3_SLOT)
#define V4_SLOT (8 + 20 + 16)   /* the version-4 file (RD_OPTS 20) */
#define V4_SIZE (8 + 3 * V4_SLOT)
#define V5_SLOT (8 + 24 + 16)   /* the version-5 file (RD_OPTS 24) */
#define V5_SIZE (8 + 3 * V5_SLOT)
#define V7_SLOT (8 + 32 + 16)   /* the version-6 and -7 files (RD_OPTS 32) */
#define V7_SIZE (8 + 3 * V7_SLOT)
#define V9_SLOT (8 + 36 + 16)   /* the version-8 and -9 files (RD_OPTS 36) */
#define V9_SIZE (8 + 3 * V9_SLOT)
#define V10_SLOT (8 + 40 + 16)   /* the version-10 file (RD_OPTS 40) */
#define V10_SIZE (8 + 3 * V10_SLOT)
#define V11_SLOT (8 + 44 + 16)   /* the version-11 file (RD_OPTS 44) */
#define V11_SIZE (8 + 3 * V11_SLOT)
#define V12_SLOT (8 + 48 + 16)   /* the version-12 file (RD_OPTS 48, no IGT) */
#define V12_SIZE (8 + 3 * V12_SLOT)
#define V13_SLOT (8 + 48 + 16 + 4)   /* the version-13 file (igt, no igt_skip) */
#define V13_SIZE (8 + 3 * V13_SLOT)
