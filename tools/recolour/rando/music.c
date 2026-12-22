/* Music. A part of rando.c, which includes them all in order (one unit). */

/* music: the chapter setlists (node 197 [100 + k]: fn_117350 reads side A / B at 0x1d37b0 + 8 k,
 * the build points those reads at rd_music) and the Garage song (save +0x29f8, node 199; Roboy's
 * list = BGM ids 0x1e + 0..29, fn_75640). The Sewage missions' set_04 (vanilla 197 [26], a BGM id)
 * ship as code 108 = rd_music[16] (side B -1: side A). Shuffle = the 17 setlists over the 17 sides. The Death Ball races'
 * songs (197 [52 / 55 / 37]; 0514 plays race 3's) ship as codes 109-111: each a random Garage song (user), not in the shuffle */
#define MUSIC_SLOTS 17
int rd_music[24] = { 60, 61, 62, 63, 64, 75, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 26, -1, 52, -1, 55, -1, 37, -1 };   /* (vanilla) */
static const int music_vanilla[MUSIC_SLOTS] = { 60, 61, 62, 63, 64, 75, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 26 };
#define GARAGE_SONGS 30

/* Expanded music (F_XMUSIC, user 2026-11-17): the user's setlists (Media/Z_ADX/BGM, not shipped by the patcher: installed
 * separately), BGM ids XMUS_ID + k. The BGM table (0x1d3878: (id, path), -1 ends; fn_1160d0 finds an id's row, 0x116af6 /
 * 0x1170e7 read its path) is moved here (recolour.py RANDO_REPOINTS) with these rows added. A new id never reaches
 * fn_117350 as a node arg (codes >= 100 = rd_music slots): it is only rd_music's value, played by id; fn_116170's side
 * flips treat it as any id >= 0x3c, i.e. like a vanilla setlist. rd_xmus_have: which files are on the disc (rando.c
 * xmus_probe at the first run; the native check: all) */
#define XMUS_ID 0x100
#define XMUS_N 32
#define BGM_DIR "D:\\Media\\Z_ADX\\BGM\\"
static const char *const xmus_files[XMUS_N] = {
    "s_set_01c", "s_set_01d", "s_set_01e", "s_set_01f", "s_set_02c", "s_set_02d", "s_set_02e", "s_set_02f",
    "s_set_03c", "s_set_03d", "s_set_03e", "s_set_03f", "set_04a", "set_04b", "s_set_05c", "s_set_05d",
    "s_set_05e", "s_set_05f", "s_set_06a", "s_set_06b", "s_set_07c", "s_set_07d", "s_set_07e", "s_set_07f",
    "s_set_08c", "s_set_08d", "s_set_08e", "s_set_08f", "s_set_09c", "s_set_09d", "s_set_09e", "s_set_09f" };
#define XB(id, f) { id, BGM_DIR f ".adx" }
struct rd_bgm { int id; const char *path; } rd_bgm[56 + XMUS_N] = {
    XB(0, "title"), XB(0xa, "clear"), XB(0xb, "g_over"), XB(0x14, "dj_demo1"), XB(0x15, "clr_dj1"), XB(0x19, "grace"),
    XB(0x1a, "set_04"), XB(0x1b, "ending_s"), XB(0x1c, "ending_l"), XB(0x1e, "g_park"), XB(0x1f, "aisle10"),
    XB(0x20, "answer"), XB(0x21, "baby_t"), XB(0x22, "birthday"), XB(0x23, "bokfresh"), XB(0x24, "bounce"),
    XB(0x25, "buttrfly"), XB(0x26, "concept"), XB(0x27, "dealer"), XB(0x28, "future"), XB(0x29, "intent"),
    XB(0x2a, "koto"), XB(0x2b, "latchula"), XB(0x2c, "letmom"), XB(0x2d, "lovelove"), XB(0x2e, "mic"),
    XB(0x2f, "model"), XB(0x30, "oldies"), XB(0x31, "poompoom"), XB(0x32, "rockiton"), XB(0x33, "scrappy"),
    XB(0x34, "sneakman"), XB(0x35, "victory"), XB(0x36, "whatbout"), XB(0x37, "pathetic"), XB(0x38, "likeit"),
    XB(0x39, "sweet"), XB(0x3a, "thats"), XB(0x3b, "grace"), XB(0x3c, "s_set_01a"), XB(0x3d, "s_set_01b"),
    XB(0x3e, "s_set_02a"), XB(0x3f, "s_set_02b"), XB(0x40, "s_set_03a"), XB(0x41, "s_set_05a"), XB(0x42, "s_set_05b"),
    XB(0x43, "s_set_06"), XB(0x44, "set_06"), XB(0x45, "s_set_07a"), XB(0x46, "s_set_07b"), XB(0x47, "s_set_08a"),
    XB(0x48, "s_set_08b"), XB(0x49, "s_set_09a"), XB(0x4a, "s_set_09b"), XB(0x4b, "s_set_03b"),
    { -1, 0 } };   /* (vanilla's 55 rows; the expanded rows are added after them at the probe: present files only) */
static char xmus_path[XMUS_N][40];
u32 rd_xmus_have = 0xFFFFFFFFu;   /* (bit k: xmus_files[k] installed) */
static int xmus_probed;

/* which expanded setlists are on the disc (CreateFileA of each, once): rows for them in rd_bgm */
static void xmus_probe(void)
{
    if (xmus_probed)
        return;
    xmus_probed = 1;
    rd_xmus_have = 0;
    int row = 55;
    for (int k = 0; k < XMUS_N; k++) {
        char *o = xmus_path[k];
        for (const char *c = BGM_DIR; *c; c++)
            *o++ = *c;
        for (const char *c = xmus_files[k]; *c; c++)
            *o++ = *c;
        for (const char *c = ".adx"; *c; c++)
            *o++ = *c;
        *o = 0;
        void *h = CreateFileA(xmus_path[k], 0x80000000u, 1, 0, 3, 0x80, 0);
        if (bad_handle(h))
            continue;
        CloseHandle(h);
        rd_xmus_have |= 1u << k;
        rd_bgm[row].id = XMUS_ID + k;
        rd_bgm[row++].path = xmus_path[k];
    }
    rd_bgm[row].id = -1;
}

/* Streamer mode (F_STREAMER, user 2026-11-18): no setlist or song with a copyrighted track (the user's
 * copyrightsongs.txt). xmus_cr: the expanded files with one, by pair (a C / D or E / F file plays its partner's half
 * too); cr_bgm: vanilla BGM ids with one (the Garage songs; the vanilla setlists: s_set_02a / b, 05a / b, 08a / b (user, 2026-11-18), 09a / b) */
#define XMUS_CLEAN (1u << 2 | 1u << 3 | 1u << 10 | 1u << 11 | 1u << 28 | 1u << 29 | 1u << 30 | 1u << 31)   /* (01e/f, 03e/f, 09c/d, 09e/f) */
static const u32 xmus_cr = ~XMUS_CLEAN;
static const u8 cr_bgm[] = { 0x1a, 0x1f, 0x22, 0x29, 0x2f, 0x3e, 0x3f, 0x41, 0x42, 0x47, 0x48, 0x49, 0x4a };   /* (aisle10, birthday, intent, model; the setlists
                                                                                * with them (the user's song list.txt): s_set_02a / b, 05a / b, 08a / b, 09a / b (intent: found in the audio, 2026-12-18); set_04, the
                                                                                * Sewage setlist, has aisle 10 (user, 2026-11-26)) */

static int bgm_cr(int id)
{
    if (id >= XMUS_ID)
        return (int)(xmus_cr >> (id - XMUS_ID) & 1);
    for (unsigned k = 0; k < sizeof cr_bgm; k++)
        if (cr_bgm[k] == id)
            return 1;
    return 0;
}

static int xmus_count(void)
{
    int n = 0;
    for (int k = 0; k < XMUS_N; k++)
        n += (int)(rd_xmus_have >> k & 1);
    return n;
}

/* Streamer mode: each side with a copyrighted setlist gets a clean one, in slot order: one not on a side yet (else any
 * clean one), from the clean vanilla setlists + (Expanded music) the clean installed expanded ones, stream (seed, Music, 4) */
static void music_streamer(const struct rando_run *r, int *out)
{
    int clean[MUSIC_SLOTS + XMUS_N], n = 0;
    for (int i = 0; i < MUSIC_SLOTS; i++)
        if (!bgm_cr(music_vanilla[i]))
            clean[n++] = music_vanilla[i];
    if (r->opt[F_XMUSIC])
        for (int k = 0; k < XMUS_N; k++)
            if (rd_xmus_have >> k & 1 && !bgm_cr(XMUS_ID + k))
                clean[n++] = XMUS_ID + k;
    if (!n)
        return;
    rando_init(r->seed, F_MUSIC, 4);
    for (int i = 0; i < MUSIC_SLOTS; i++) {
        if (!bgm_cr(out[i]))
            continue;
        int c[MUSIC_SLOTS + XMUS_N], m = 0;
        for (int k = 0; k < n; k++) {
            int used = 0;
            for (int j = 0; j < MUSIC_SLOTS; j++)
                used |= out[j] == clean[k];
            if (!used)
                c[m++] = clean[k];
        }
        out[i] = m ? c[below((u32)m)] : clean[below((u32)n)];
    }
}

static void music_shuffle(const struct rando_run *r, int *out);

/* the 17 sides' setlists: the shuffle, then Streamer mode's swaps */
void rando_music_table(const struct rando_run *r, int *out)
{
    music_shuffle(r, out);
    if (r->active && r->opt[F_STREAMER])
        music_streamer(r, out);
}

/* Shuffle: the 17 vanilla setlists over the 17 sides, stream (seed, Music, 0). With Expanded music (and files installed):
 * the pool is the 17 + the installed expanded ones, a Fisher-Yates from the end over the whole pool, the first 17 play,
 * stream (seed, Music, 3) */
static void music_shuffle(const struct rando_run *r, int *out)
{
    for (int i = 0; i < MUSIC_SLOTS; i++)
        out[i] = music_vanilla[i];
    if (!r->active || !r->opt[F_MUSIC])
        return;
    if (r->opt[F_XMUSIC] && rd_xmus_have) {
        int pool[MUSIC_SLOTS + XMUS_N], n = 0;
        for (int i = 0; i < MUSIC_SLOTS; i++)
            pool[n++] = music_vanilla[i];
        for (int k = 0; k < XMUS_N; k++)
            if (rd_xmus_have >> k & 1)
                pool[n++] = XMUS_ID + k;
        rando_init(r->seed, F_MUSIC, 3);
        for (int i = n - 1; i > 0; i--) {
            int j = (int)below((u32)i + 1), t = pool[i];
            pool[i] = pool[j];
            pool[j] = t;
        }
        for (int i = 0; i < MUSIC_SLOTS; i++)
            out[i] = pool[i];
        return;
    }
    rando_init(r->seed, F_MUSIC, 0);
    for (int i = MUSIC_SLOTS - 1; i > 0; i--) {
        int j = (int)below((u32)i + 1), t = out[i];
        out[i] = out[j];
        out[j] = t;
    }
}

/* races 1-3's songs: three different Garage songs (BGM 0x1e + 0..29), stream (seed, Music, 2) */
void rando_db_songs(const struct rando_run *r, int *out)
{
    out[0] = 52;
    out[1] = 55;
    out[2] = 37;
    if (!r->active || !r->opt[F_MUSIC])
        return;
    rando_init(r->seed, F_MUSIC, 2);
    for (int n = 0; n < 3; ) {
        int c = 0x1e + (int)below(30), dup = r->opt[F_STREAMER] && bgm_cr(c);   /* (Streamer mode: draw again) */
        for (int k = 0; k < n; k++)
            dup |= out[k] == c;
        if (!dup)
            out[n++] = c;
    }
}

u32 rando_garage_song(const struct rando_run *r)
{
    rando_init(r->seed, F_MUSIC, 1);
    u32 c = 0x1e + below(GARAGE_SONGS);
    while (r->opt[F_STREAMER] && bgm_cr((int)c))   /* (Streamer mode: draw again) */
        c = 0x1e + below(GARAGE_SONGS);
    return c;
}
