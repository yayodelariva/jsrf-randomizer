/* A mission file's cans, graffiti souls and load list. A part of rando.c, which includes them all in order (one unit). */

/* ---- one mission file (raw, before fn_4db30) ---- */
#define CAN_DIR 132
#define SOUL_DIR 172
#define TAPE_DIR 268
#define LOAD_DIR 52

static void mission_cans(const struct rando_run *r, u8 *d, u32 m)
{
    u32 set = rd_can_set[m];
    if (set == 0xFF || !r->opt[F_CANS] || (r->opt[F_CANS] == 2 && (set & 0x80)))
        return;
    u32 off = rd32le(d + CAN_DIR), groups = rd32le(d + CAN_DIR + 4);
    u8 *kind[400];
    u8 kinds[400];
    int n = 0;
    for (u32 g = 0; g < groups && g < 64; g++) {
        u32 lo = rd32le(d + off + 8 * g), lc = rd32le(d + off + 8 * g + 4);
        for (u32 i = 0; i < lc && n < 400; i++) {
            kind[n] = d + lo + 16 * i + 12;
            kinds[n] = (u8)rd32le(kind[n]);
            n++;
        }
    }
    rando_init(r->seed, F_CANS, set & 0x7F);
    if (r->opt[F_CANS] == 1) {
        shuffle_u8(kinds, n);
    } else {
        for (int i = 0; i < n; i++) {   /* weights 81 / 11 / 3 / 5 (the game's own mix) */
            u32 x = below(100);
            kinds[i] = x < 81 ? 0 : x < 92 ? 1 : x < 95 ? 2 : 3;
        }
    }
    for (int i = 0; i < n; i++)
        wr32le(kind[i], kinds[i]);
}

/* the level's soul order (record k gets record perm[k]'s points) and the record the tape
 * swaps with (-1 none); also for the spoiler */
int rando_soul_plan(const struct rando_run *r, u32 level, int n, u8 *perm)
{
    for (int k = 0; k < n; k++)
        perm[k] = (u8)k;
    if (r->opt[F_SOULS] == 1 && n > 1) {
        rando_init(r->seed, F_SOULS, level);
        for (int tries = 0; tries < 16; tries++) {
            shuffle_u8(perm, n);
            int same = 1;
            for (int k = 0; k < n; k++)
                same &= perm[k] == k;
            if (!same)
                break;
        }
    }
    if (r->opt[F_TAPE] && n > 0 && rd_tape[level][3] != 0.0f) {
        rando_init(r->seed, F_TAPE, level);
        return (int)below((u32)n);
    }
    return -1;
}

static void mission_souls(const struct rando_run *r, u8 *d, u32 m)
{
    u32 level = rd_soul_set[m];
    if (level == 0xFF || (!r->opt[F_SOULS] && !r->opt[F_TAPE]))
        return;
    u32 off = rd32le(d + SOUL_DIR), n = rd32le(d + SOUL_DIR + 4);
    if (n > 16)
        return;
    float van[16][12];
    u8 perm[16];
    for (u32 k = 0; k < n; k++)
        for (int f = 0; f < 3; f++)
            for (int c = 0; c < 3; c++)
                van[k][f * 3 + c] = *(float *)(d + off + 48 * k + 16 * f + 4 * c);
    int t = rando_soul_plan(r, level, (int)n, perm);
    for (u32 k = 0; k < n; k++)
        for (int f = 0; f < 3; f++)
            for (int c = 0; c < 3; c++)
                *(float *)(d + off + 48 * k + 16 * f + 4 * c) = van[perm[k]][f * 3 + c];
    if (r->opt[F_SOULS] == 2 && level < 16) {   /* a pool spot each, B / C moved with A */
        u8 idx[SOUL_POOL];
        int pn = rd_soul_pool_n[level];
        for (int i = 0; i < pn; i++)
            idx[i] = (u8)i;
        rando_init(r->seed, F_SOULS, level);
        shuffle_u8(idx, pn);
        for (u32 k = 0; k < n && (int)k < pn; k++) {
            float *a = (float *)(d + off + 48 * k), dl[3];
            for (int c = 0; c < 3; c++)
                dl[c] = rd_soul_pool[level][idx[k]][c] - a[c];
            for (int f = 0; f < 3; f++)
                for (int c = 0; c < 3; c++)
                    *(float *)(d + off + 48 * k + 16 * f + 4 * c) += dl[c];
        }
    }
    if (t >= 0) {   /* the tape takes soul t's spot, soul t (all 3 points) moves to the tape */
        float *a = (float *)(d + off + 48 * t), dl[3];
        for (int c = 0; c < 3; c++)
            dl[c] = rd_tape[level][c] - a[c];
        float to[3] = { a[0], a[1], a[2] };
        for (int f = 0; f < 3; f++)
            for (int c = 0; c < 3; c++)
                *(float *)(d + off + 48 * t + 16 * f + 4 * c) += dl[c];
        if (rd32le(d + TAPE_DIR + 4))
            for (int c = 0; c < 3; c++)
                *(float *)(d + rd32le(d + TAPE_DIR) + 4 * c) = to[c];
    }
}

/* a (2, c) load request (the character's model) in the room after mission m's load list (kind 0
 * there), unless the list has it */
static void add_load(u8 *d, u32 m, u32 kind, u32 c)
{
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4), at = lo + 32 * cnt;
    for (u32 k = 0; k < cnt; k++)
        if (rd32le(d + lo + 32 * k) == kind && rd32le(d + lo + 32 * k + 4) == c)
            return;
    for (int j = 0; j < RD_SITES && rd_sites[j].mission != 0xFFFF; j++) {
        const struct rd_site *q = &rd_sites[j];
        if (q->mission == m && q->kind == SITE_ROOM && q->offset <= at && at < q->offset + 32 * LOAD_ROOM
            && rd32le(d + at) == 0) {
            for (int b = 0; b < 32; b++)
                d[at + b] = d[lo + b];
            wr32le(d + at, kind);
            wr32le(d + at + 4, c);
            wr32le(d + at + 12, 0);
            wr32le(d + at + 20, 0);
            wr32le(d + LOAD_DIR + 4, cnt + 1);
            return;
        }
    }
}

static void add_char_load(u8 *d, u32 m, u32 c) { add_load(d, m, 2, c); }

/* the (kind, old) load request becomes (kind, new), unless (kind, new) is there; 1 when done */
static int replace_load(u8 *d, u32 kind, u32 old, u32 c)
{
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4), at = 0xFFFFFFFFu;
    for (u32 k = 0; k < cnt; k++) {
        u32 q = lo + 32 * k;
        if (rd32le(d + q) == kind && rd32le(d + q + 4) == c)
            return 0;
        if (rd32le(d + q) == kind && rd32le(d + q + 4) == old && at == 0xFFFFFFFFu)
            at = q;
    }
    if (at == 0xFFFFFFFFu)
        return 0;
    wr32le(d + at + 4, c);
    return 1;
}

/* SITE_FREE (mission m, the vanilla character c): c's model is needed nowhere else in m, so the swap replaces
 * its load (rando_ingame.py tables: Beat's race 0112 froze at Beat's boost with his model kept; user) */
static int load_free(u32 m, u32 c)
{
    for (int j = 0; j < RD_SITES && rd_sites[j].mission != 0xFFFF; j++)
        if (rd_sites[j].mission == m && rd_sites[j].kind == SITE_FREE && rd_sites[j].value == c)
            return 1;
    return 0;
}

/* a character's HUD icon: load request (13, n) = Media\Disp\charicon\char<n>.dat (loader type 13; the
 * flag battle's HUD draws each skater's with fn_25700(0xd, n): n = [0x21c4b0][[0x21c510][id]]) */
u8 rd_char_icon[24] = { 0 };

static int has_load(const u8 *d, u32 kind, u32 c)
{
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4);
    for (u32 k = 0; k < cnt; k++)
        if (rd32le(d + lo + 32 * k) == kind && rd32le(d + lo + 32 * k + 4) == c)
            return 1;
    return 0;
}
