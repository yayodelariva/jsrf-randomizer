/* Your graffiti, the files on the disc, the save slots. A part of rando.c, which includes them all in order (one unit). */

/* Your graffiti (user; docs/graffiti_textures.md): the level atlases' slot 0 (what you spray) is the slot table's
 * save_state +0x6f58 [size] (player 0; +0x6ff8 = "self-made"), saved as the player's own (+0x34a4). New Game's
 * atlas build (load kind 25 mode 0) only copies the chapter's prebuilt PRESS pack (IG59k, user: the defaults
 * until Roboy's pick rebuilt them), so the build (rando_ingame.py GRAFFITI_MODE) gives New Game mode 1 (the
 * Load build: slot 0 kept, slots 1-3 from the chapter table, every slot's design drawn in), and this hook
 * sets slot 0: Random = one design per size, 28 * size + below(28) (stream (seed, F_GRAFFITI, 0)), Vanilla =
 * the defaults (0, 28, 56, 84, 112), as mode 0 would */
#define GRF_SLOTS ((u32 *)(SAVE_STATE + 0x6f58))
#define GRF_CUSTOM ((u32 *)(SAVE_STATE + 0x6ff8))

void rando_graffiti(const struct rando_run *r, u32 *ids)
{
    rando_init(r->seed, F_GRAFFITI, 0);
    for (u32 b = 0; b < 5; b++)
        ids[b] = 28 * b + below(28);
}

static void graffiti_new_game(void)
{
    u32 ids[5];
    if (rando_cur.opt[F_GRAFFITI])
        rando_graffiti(&rando_cur, ids);
    for (u32 b = 0; b < 5; b++) {
        GRF_SLOTS[b] = rando_cur.opt[F_GRAFFITI] ? ids[b] : 28 * b;
        GRF_CUSTOM[b] = 0;
    }
}

static void rando_spoiler_file(void);   /* (SPOILER.TXT, v0.9: at the end of this file) */

/* hook 0x7c3ef (New Game: the stub runs `game_slot_set(0xd, 6)`, then this) */
void rando_new_game(void)
{
    rd_lesson = 0;
    rando_cur = rando_panel;
    rando_cur.active = 1;
    rando_cur.igt = rando_cur.igt_skip = 0;   /* (the IGT starts at New Game) */
    for (int k = 0; k < 16; k++)
        rando_cur.tag_mark[k] = 0;
    if (rando_cur.opt[F_STARTER]) {
        u32 c = rando_starter(&rando_cur);
        GAME_SLOT_SET(GAME_PTR, 0xd, c);
        for (int k = 0; k < 2; k++) {   /* (the crew: Corn's / Gum's pick unlocked in their place; user) */
            int x = crew_char(&rando_cur, k);
            if (x >= 0) {
                *(u32 *)(SAVE_STATE + 0x14) &= ~(1u << (1 + k));
                *(u32 *)(SAVE_STATE + 0x14) |= 1u << x;
            }
        }
        *(u32 *)(SAVE_STATE + 0x14) |= 1u << c;   /* (playable from the start) */
        if (starter_swap(&rando_cur) >= 0 || ((c == 1 || c == 2) && crew_swap(&rando_cur, (int)c - 1) >= 0))
            *(u32 *)(SAVE_STATE + 0x14) &= ~(1u << 6);   /* (Yoyo: the starter's unlock gives him, or a starter Corn's / Gum's pick's) */
    }
    if (rd_chapter_test && (rd_start_ch > 1 || rd_ch1_end))
        chapter_start(rd_start_ch);
    else if (rando_cur.opt[F_SKIPTUT]) {   /* Skip Garage tutorial: the Garage 0100 at start 0 (as after 0101 -> 0196), with 0101's save flags */
        /* (every bank 1-3 flag 0101 leaves on: chapter bank 1 +0x1 (its start) and +0x11 (its end
         * 388[50]: Dogenzaka 0110 starts the story on it: the banner, the goal, Beat's arrival;
         * IG52l, user: without it no banner, the goal's end black-screened / did nothing), bank 2
         * +0xa, bank 3 +0xc03 +0xe13 +0xe3b +0xe2b; +0x9 it switches off again) */
        GAME_SLOT_SET(GAME_PTR, 3, 0);
        SIGNALS_APPLY(SAVE_STATE, tut_done, 7);
    } else {
        static u32 cycle;
        u32 pick = rd_tut_cycle ? cycle++ % 13 : rando_tutorial_pick(&rando_cur);
        if (pick) {
            GAME_SLOT_SET(GAME_PTR, 2, 34);
            GAME_SLOT_SET(GAME_PTR, 3, pick);
            rd_lesson = 1;
        }
    }
    if (rando_cur.opt[F_MUSIC])
        *(u32 *)(SAVE_STATE + 0x29f8) = rando_garage_song(&rando_cur);   /* (New Game set 0x1e, fn_3aed0) */
    graffiti_new_game();
    if (rando_cur.opt[F_OUTFITS]) {
        rando_init(rando_cur.seed, F_OUTFITS, 0);
        rng = rando_next() | 1;
        for (int i = 0; i < OUTFIT_CHARS * MENU_SLOTS; i++)
            outfit_state[i] = random_colour();
        for (int c = 0; c < OUTFIT_CHARS; c++)   /* (the editor's trail slot: Trails decides) */
            outfit_state[c * MENU_SLOTS + TRAIL_SLOT] = 0xFFFFFFFFu;
    } else {
        for (int i = 0; i < OUTFIT_CHARS * MENU_SLOTS; i++)
            outfit_state[i] = 0xFFFFFFFFu;
    }
    apply_run();
    rando_spoiler_file();   /* (SPOILER.TXT, v0.9) */
}

static int rando_path(char *path)
{
    if (!outfit_path(path))
        return 0;
    char *e = path;
    while (*e) e++;
    e[-6] = 'R'; e[-5] = 'A'; e[-4] = 'N'; e[-3] = 'D';   /* JSRFOUTF.SAV -> JSRFRAND.SAV */
    return 1;
}

void rando_read_file(int ok)
{
    char path[0x120];
    u32 n = 0;
    for (int k = 0; k < 3; k++)
        rfile.slot[k].active = 0;
    if (!ok || !rando_path(path))
        return;
    void *h = CreateFileA(path, 0x80000000u, 1, 0, 3, 0x80, 0);
    if (bad_handle(h))
        return;
    int ok_file = ReadFile(h, &rfile, sizeof rfile, &n, 0) && rfile.magic == RANDO_MAGIC
        && (rfile.version == 14 && n == sizeof rfile || rfile.version == 13 && n == V13_SIZE || rfile.version == 12 && n == V12_SIZE || rfile.version == 11 && n == V11_SIZE || rfile.version == 10 && n == V10_SIZE || (rfile.version == 9 || rfile.version == 8) && n == V9_SIZE || (rfile.version == 7 || rfile.version == 6) && n == V7_SIZE || rfile.version == 5 && n == V5_SIZE
            || rfile.version == 4 && n == V4_SIZE || rfile.version == 3 && n == V3_SIZE);
    if (!ok_file)
        for (int k = 0; k < 3; k++)
            rfile.slot[k].active = 0;
    else if (rfile.version < 14) {   /* (16 / 20 / 24 / 32 / 36 / 40 / 44 / 48 options a slot: spread the slots out, new options 0 = vanilla; no IGT before 13: 0) */
        const u8 *v = (const u8 *)&rfile + 8;
        int no = rfile.version == 3 ? 16 : rfile.version == 4 ? 20 : rfile.version == 5 ? 24 : rfile.version < 8 ? 32 : rfile.version < 10 ? 36 : rfile.version < 11 ? 40 : rfile.version < 12 ? 44 : 48, igt = rfile.version == 13 ? 4 : 0, slot = 8 + no + 16 + igt;
        for (int k = 2; k >= 0; k--) {
            u8 r[sizeof(struct rando_run)];
            const u8 *o = v + slot * k;
            for (u32 i = 0; i < sizeof r; i++)
                r[i] = 0;
            for (int i = 0; i < 8 + no; i++)
                r[i] = o[i];
            for (int i = 0; i < 16; i++)
                r[__builtin_offsetof(struct rando_run, tag_mark) + i] = o[8 + no + i];
            for (int i = 0; i < igt; i++)
                r[__builtin_offsetof(struct rando_run, igt) + i] = o[8 + no + 16 + i];
            u8 *d = (u8 *)&rfile.slot[k];
            for (u32 i = 0; i < sizeof r; i++)
                d[i] = r[i];
        }
    }
    if (ok_file && rfile.version < 7)   /* (the QOL settings, always on before IG60: on in an older file's runs) */
        for (int k = 0; k < 3; k++) {
            rfile.slot[k].opt[F_PRACTICE] = rfile.slot[k].opt[F_FASTJET] = 1;
            rfile.slot[k].opt[F_SKIPCUT] = rfile.slot[k].opt[F_EXITMENU] = 1;
        }
    if (ok_file && rfile.version < 9)   /* (Noise Tank counter: a QOL row since 2026-11-08; the debug block always showed it before) */
        for (int k = 0; k < 3; k++)
            rfile.slot[k].opt[F_TANKHUD] = 1;
    for (int k = 0; k < 3; k++)   /* (a value a later build dropped: Unlocks 2 / 3 before IG29 -> All chars shuffled) */
        for (int f = 0; f < F_COUNT; f++)
            if (rfile.slot[k].opt[f] >= OPT_N(f))   /* (and a test value in a release build: its last real one) */
                rfile.slot[k].opt[f] = (u8)(OPT_N(f) - 1);
    CloseHandle(h);
}

void rando_write_file(int ok)
{
    char path[0x120];
    u32 n = 0;
    if (!ok || !rando_path(path))
        return;
    rfile.magic = RANDO_MAGIC;
    rfile.version = 14;
    void *h = CreateFileA(path, 0x40000000u, 0, 0, 2, 0x80, 0);
    if (bad_handle(h))
        return;
    WriteFile(h, &rfile, sizeof rfile, &n, 0);
    CloseHandle(h);
}

void rando_save_slot(u32 slot)
{
    if (slot < 3)
        rfile.slot[slot] = rando_cur;
}

void rando_load_slot(u32 slot, int failed)
{
    if (failed || slot >= 3)
        return;
    rando_cur = rfile.slot[slot];   /* (no run in that slot: active 0, all vanilla) */
    rando_cur.igt &= 0x7FFFFFFFu;   /* (a beaten game's save: its clock goes on from the final time, user 2026-12-18: 100% runs) */
    apply_run();
    rando_spoiler_file();   /* (SPOILER.TXT: the loaded run's, v0.9) */
}
