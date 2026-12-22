/* The title menu, QOL settings, save anywhere. A part of rando.c, which includes them all in order (one unit). */

/* ---- the panel on the title menu ---- */
#define PN_ROWS 7   /* (the glyph budget: 319 a frame, the title menu included; spaces don't count (user, IG60b glyph test: text
                       * vanished at 65 extra characters with or without spaces, the panel ~229: ~294 for the panel); the
                       * worst window (Gameplay Settings, the longest values) ~278 at 7 rows, 299 at 8 */
#define PN_CHAR_W 8.0f   /* (~8 px a character at the panel's size, as recolour.c ED_CHAR_W) */
/* the settings code's features: the pages' rows in the pages' order (user, IG60b; 32 digits (31 in IG60g-k: no Enemy fights; 30 before: not Test Run unlocks
 * (always 0, the Test Runs shuffle with Unlocks "All chars shuffled") nor Story Test Runs (always 0); rando_ingame.py
 * CODE_FEATS, OLD_CODE_FEATS = the 31-digit order before). Reordered 2026-12-14 (MU3): a 48-digit code without a dash is
 * v0.8's order (V08_CODE_FEATS), so every code written from now on has a dash */
static const u8 pn_feat[] = { F_DIFF, F_TUTORIAL, F_ARCH, F_TAGS, F_CANS, F_SOULS, F_TAPE, F_CHAL, F_UNLOCKS, F_TRAFFIC, F_EXITS, F_IGT,
                              F_GOALS, F_TAGB, F_FLAGB, F_RACES, F_SWITCHES, F_DBALL, F_TANKS, F_CLUTCH, F_DEVICES, F_CH8,
                              F_FIGHTS, F_DROPS, F_MINIBOSS, F_BOSSPOOL, F_BOSSES, F_SPOT, F_KIBO,
                              F_STARTER, F_OUTFITS, F_TRAILS, F_GRAFFITI, F_GANGS, F_TRICKS, F_MUSIC, F_XMUSIC, F_BILLBOARDS, F_PEOPLE, F_SKY, F_PARTICLES,
                              F_SKIPTUT, F_PRACTICE, F_TANKHUD, F_FASTJET, F_SKIPCUT, F_EXITMENU, F_SAVEANY, F_STREAMER };
#define PN_FEATS ((int)sizeof pn_feat)
/* the panel's pages (user, IG60: LT / RT; the seed and the settings code on every page): each page's rows. Not Story
 * Test Runs (user, IG59u: not used any more; always 0, its digit kept in the code) */
static u8 pn_p0[] = { F_FIGHTS, F_DROPS, F_MINIBOSS, F_BOSSPOOL, F_BOSSES, F_SPOT, F_KIBO };   /* (Cop fights, Cop drops, Mini bosses, Bosses, Chuo Tanks, 99th Spotlights, Kibo Helicopters: user, 2026-12-14) */
static const u8 pn_p4[] = { F_DIFF, F_TUTORIAL, F_ARCH, F_TAGS, F_CANS, F_SOULS, F_TAPE, F_CHAL, F_UNLOCKS, F_TRAFFIC, F_EXITS, F_IGT };   /* (Level exits here from the Mission page: user, 2026-12-14) */
static const u8 pn_p1[] = { F_SKIPTUT, F_PRACTICE, F_TANKHUD, F_FASTJET, F_SKIPCUT, F_EXITMENU, F_SAVEANY, F_STREAMER };
static const u8 pn_p2[] = { F_STARTER, F_OUTFITS, F_TRAILS, F_GRAFFITI, F_GANGS, F_TRICKS, F_MUSIC, F_XMUSIC, F_BILLBOARDS, F_PEOPLE, F_SKY, F_PARTICLES };
static const u8 pn_p3[] = { F_GOALS, F_TAGB, F_FLAGB, F_RACES, F_SWITCHES, F_DBALL, F_TANKS, F_CLUTCH, F_DEVICES, F_CH8 };   /* (user, 2026-12-14: Races between Flag battles and Sewer switches, FRZ devices after Clutch mission) */
/* the last page, Debugging Settings (user, IG60b: test builds only: spec "debug" / "test_chapter"): panel-only rows
 * (not in the settings code or the save): Start chapter (test_chapter) and Save anywhere */
enum { PN_R_CHAPTER = 0x80, PN_R_GLYPHS, PN_R_TOGGLE = 0x90 };   /* (PN_R_TOGGLE + k: pn_toggles[k]) */
static const u8 pn_p5[] = { PN_R_CHAPTER, PN_R_TOGGLE + 1, PN_R_TOGGLE + 2, PN_R_TOGGLE + 3, PN_R_GLYPHS,
                            PN_R_TOGGLE + 4, PN_R_TOGGLE + 5, PN_R_TOGGLE + 6, PN_R_TOGGLE + 7 };
/* Glyph test (Debugging Settings, user, IG60b: the text budget for the menu's layout): n extra characters ('0'-'9',
 * 40 a line; Spaces On: a space after each) drawn after the panel; the row shows n and the panel's own count (its
 * last frame's characters, spaces not counted). Where text starts to vanish, n + the panel's = the budget left
 * after the title menu's own text */
static int pn_glyph_n, pn_glyphs, pn_glyphs_last;
static u32 pn_glyph_sp;
u32 rd_save_test = 0;   /* (spec "pause_save": Save anywhere whatever the run's setting; its Debugging row until 2026-12-14, now a QOL setting) */
u32 rd_pause_save = 0, rd_pause_chars = 0, rd_fast_cans = 0, rd_marks_on = 0, rd_drone_marks = 0, rd_trace_marks = 0,
    rd_fire_marks = 0;
/* the Debugging page's Off / On rows: label, help, the flag */
static const struct { const char *row, *help; u32 *v; } pn_toggles[] = {
    { "Save anywhere", "SAVE in the normal pause menu, anywhere", &rd_save_test },
    { "Change chars anywhere", "CHANGE CHARACTERS in the normal pause menu", &rd_pause_chars },
    { "Fast can respawn", "Yellow / blue cans back after 1 second", &rd_fast_cans },
    { "Position marks", "In game: Back + X mark, B undo, Y the full list", &rd_marks_on },
    { "Glyph test spaces", "The extra characters with a space each", &pn_glyph_sp },
    { "Drone marks", "Back + A: new Terror Drone, Back + X: next point", &rd_drone_marks },
    { "Trace marks", "LT + Right: start or stop a trace, LT + Left: drop it", &rd_trace_marks },
    { "Fire marks", "LT + Up: Fire route node, LT + Down: its next point", &rd_fire_marks } };
#define PN_PAGES 6
#define PN_SHOWN (rd_chapter_test ? PN_PAGES : PN_PAGES - 1)   /* (the Debugging page: test builds only, not release debug ones; 2026-11-06) */
static const u8 *const pn_pages[PN_PAGES] = { pn_p4, pn_p3, pn_p0, pn_p2, pn_p1, pn_p5 };
static u8 pn_page_n[PN_PAGES] = { sizeof pn_p4, sizeof pn_p3, sizeof pn_p0, sizeof pn_p2, sizeof pn_p1, sizeof pn_p5 };
static const char *const pn_page_name[PN_PAGES] = { "1. Gameplay Settings", "2. Mission Settings", "3. Enemy Settings",
                                                    "4. Cosmetic Settings", "5. QOL Settings", "6. Debugging Settings" };
static int pn_page;
#define PN_SKIP (pn_page == PN_PAGES - 1 && !rd_chapter_test)   /* (no Start chapter without test_chapter) */
#define pn_rows (pn_pages[pn_page] + PN_SKIP)
#define PN_SETTINGS ((int)pn_page_n[pn_page] - PN_SKIP)
#define PN_ALL (PN_SETTINGS + 2)   /* the rows: Seed, the page's, Defaults */
#define PN_DEFAULTS (PN_SETTINGS + 1)

/* Save anywhere / Change chars anywhere (Debugging Settings): SAVE / CHANGE CHARACTERS in the normal pause menu
 * (recolour.py hooks "pause_save" / "pause_chars": fn_777a0's mode 0 greys them unless the flag; spec "pause_save":
 * Save anywhere on at boot). Change chars: [D] it switches among the characters a stop loads; away from one, untested */
static int pn_open, pn_row, pn_top, pn_digit, pn_edit, pn_wait, pn_rep;
/* the quicksave mod's text (QS XBE only: all of it goes through its jmp 0x28b975 -> fn_3d5d0, 40 calls; the build points that jmp
 * here, rando_ingame.py QS_TEXT_JMP): none while the randomizer panel is open, which would otherwise draw over the panel's
 * backdrop: the game draws text after our boxes (user 2026-12-14: "Normal saves" on top of the menu) */
void rando_qs_text(float x, float y, float z, u32 argb, float sx, float sy, const char *text)
{
    if (!pn_open)
        DRAW_TEXT(x, y, z, argb, sx, sy, text);
}

static int pn_code;   /* (the code page: only the seed and the settings code, large; White / Black: user, 2026-12-14) */
#define PN_CODE_BTN 0x90   /* (White 0x80, Black 0x10) */
#define PN_CODE_GROUP 3    /* (digits between dashes; also SPOILER.TXT; parse_opts skips dashes) */
static u32 pn_pressed, pn_held, pn_prev;

static u8 *game_object(int id)
{
    u8 *g = GAME_PTR;
    return g ? *(u8 **)(g + 0x98 + 4 * id) : 0;
}

/* the title menu: the game flow (object 0, fn_7bdd0) in state 12 while the menu (object 8) lives */
static int on_title(void)
{
    u8 *flow = game_object(0);
    return flow && *(u32 *)(flow + 0x48) == 12 && game_object(8);
}

static u32 pn_nav(void)
{
    u32 p = pn_pressed & 0xF000, h = pn_held & 0xF000;
    if (p) { pn_rep = 0; return p; }
    if (!h) { pn_rep = 0; return 0; }
    return ++pn_rep > 14 && pn_rep % 3 == 0 ? h : 0;
}

static void new_seed(void)
{
    u32 lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    rando_panel.seed = fmix(lo ^ hi * 0x9E3779B9u ^ rando_panel.seed);
}

/* right after the pad poll (hook 0x65c73): while the panel is open it gets the input and the
 * game none (also until every button is let go after it closes) */
#define PAD_COPY ((volatile u32 *)0x251ee0)
#define PADS ((volatile u32 *)0x251de0)   /* the 4 pads' records (64 bytes; +0x38 = connected) */

/* LT held + Back pressed = back to the main menu (in a run only with Exit to main menu On: QOL, IG60; the QS XBE's own
 * combo can't be switched off) (the QS XBE's kill combo, 0x288df5: game object
 * 0x2c's state +0xe50 = 0x16, +0xf98 = 0); the build sets rd_kill on the plain XBE (the QS XBE
 * has its own; xbe_patch.py kill_combo for the other plain builds) */
u32 rd_kill = 0;

/* Skippable cutscenes (QOL, user, IG60): fn_3a8c0 (a cutscene seen? the skip needs it) answers yes while rd_skip_cut
 * (recolour.py hook "seen", 0x3a8e5): in a run the setting, outside one 1 (as both builds: the QS XBE's edit, the
 * plain one's skip_cutscenes). IG60b/c wrote the code bytes in game: a crash ([D] .text read-only) */
u32 rd_skip_cut = 1;

static void qol_cutscenes(void)
{
    rd_skip_cut = rando_cur.active ? rando_cur.opt[F_SKIPCUT] : 1;
    rd_pause_save = rd_save_test || rando_cur.active && rando_cur.opt[F_SAVEANY];
}

/* Save anywhere (QOL, user 2026-12-14: "spawns at the closest graffiti stop instead of 0,0"). Opening the pause menu puts
 * game slot 0x198 in the save as its start point (0x5bbea: fn_39c90(save_state, k) -> +0xc; the load: slot 0x4d, header +60
 * record k). Only a Graffiti Stop sets the slot (its tag's own id +0xbc, 0-2 = the mission's start records 0-2, the
 * stops' spots); -1 / a stale value away from one. Away from a stop (player +0x458 = 0): the nearest stop of the level; no
 * stop in the level: the nearest of the records 0-2. Records: 44 bytes, +0 kind (1 = camera only), +8 the point */
static int near_stop(const float *at)
{
    u8 *ms = game_object(9), *h = ms ? *(u8 **)(ms + 0x1040) : 0;
    if (!h || !*(u8 **)(h + 60))
        return -1;
    const u8 *recs = *(u8 **)(h + 60);
    u32 n = *(u32 *)(h + 64), stops = 0;
    for (u8 *t = *(u8 **)((u8 *)0x2314b0 + 0x808); t; t = *(u8 **)(t + 0x10c))   /* (tag_manager's list: stop_count) */
        if (*(u32 *)(t + 0xbc) < 3)
            stops |= 1u << *(u32 *)(t + 0xbc);
    for (int pass = stops ? 0 : 1; pass < 2; pass++) {
        int best = -1;
        float bd = 0;
        for (u32 k = 0; k < 3 && k < n; k++) {
            const u8 *q = recs + 44 * k;
            const float *p = (const float *)(q + 8);
            if (!pass && !(stops >> k & 1) || *(u32 *)q == 1 || p[0] == 0 && p[1] == 0 && p[2] == 0)
                continue;
            float x = p[0] - at[0], y = p[1] - at[1], z = p[2] - at[2], d = x * x + y * y + z * z;
            if (best < 0 || d < bd) {
                best = (int)k;
                bd = d;
            }
        }
        if (best >= 0)
            return best;
    }
    return -1;
}

__attribute__((thiscall)) void rando_save_spot(u8 *save, u32 k)
{
    u8 *pl = game_object(0x2c);
    if (rd_pause_save && pl && !*(u32 *)(pl + 0x458)) {
        int s = near_stop((const float *)(pl + 0xca4));
        if (s >= 0)
            k = (u32)s;
    }
    *(u32 *)(save + 0xc) = k;
}

/* Fast can respawn (Debugging Settings): game slot 0x19f = the yellow / blue cans' respawn in seconds (0 = 2 min;
 * set from the mission header's +24 at mission load, executable.md Spray cans: Respawn): 1 every frame while on.
 * Position marks (Debugging Settings, user: where to put Army Tanks): in game Back + X stores the spot (the QS
 * readout's: game object 0x2c +0xca4 / +0xca8 / +0xcac, the angle +0xccc in 65536ths), Back + B drops the last one;
 * the debug block shows the last few (rando_debug_lines: "M<n> <mission> x y z angle") for a screenshot */

/* Fast cans in cop fights (user, 2026-11-12: "only randomized fights", 10 s, always on): in a run with Cop fights
 * Random, while the mission is one of rd_fights (the fights mission_fights edits), game slot 0x19f (the yellow / blue
 * cans' respawn in seconds; the next mission load sets it back from its header's +24) = 10 every frame. Before
 * debug_frame, so the Debugging Settings' Fast can respawn (1 s) still wins.
 * The FRZ boss fight 0751 too (user, 2026-12-18; jets in vanilla, no foot units, so not in rd_fights), with Cop fights or Bosses randomized */
#define FIGHT_CAN_SECS 10
static void fight_cans(int title)
{
    u8 *g = GAME_PTR;
    if (title || !g || !rando_cur.active)
        return;
    u32 m = cur_mission();
    if (m == 751 && (rando_cur.opt[F_FIGHTS] || rando_cur.opt[F_BOSSPOOL]))
        *(u32 *)(g + 0x7868 + 4 * 0x19f) = FIGHT_CAN_SECS;
    if (!rando_cur.opt[F_FIGHTS])
        return;
    if (m == 750)   /* (user, 2026-11-17: not in the FRZ devices mission 0750, though its soldiers make it a fight) */
        return;
    for (int i = 0; i < 128 && rd_fights[i].mission != 0xFFFF; i++)
        if (rd_fights[i].mission == m) {
            *(u32 *)(g + 0x7868 + 4 * 0x19f) = FIGHT_CAN_SECS;
            return;
        }
}
