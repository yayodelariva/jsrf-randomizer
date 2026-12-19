/* Random numbers, the starter, who unlocks whom. A part of rando.c, which includes them all in order (one unit). */

/* ---- random numbers (tools/randomizer.py Rng: keep them the same) ---- */
static u32 rs;

static u32 fmix(u32 h)
{
    h ^= h >> 16; h *= 0x85EBCA6Bu;
    h ^= h >> 13; h *= 0xC2B2AE35u;
    h ^= h >> 16;
    return h;
}

void rando_init(u32 seed, u32 feature, u32 key)
{
    rs = fmix(fmix(seed ^ 0x52414E44u) ^ (feature + 1) * 0x9E3779B1u) ^ (key + 1) * 0x7FEB352Du;
}

u32 rando_next(void)
{
    rs += 0x9E3779B9u;
    return fmix(rs);
}

static u32 below(u32 n) { return n ? rando_next() % n : 0; }

static void shuffle_u8(u8 *a, int n)
{
    for (int i = n - 1; i > 0; i--) {
        int j = (int)below((u32)i + 1);
        u8 t = a[i]; a[i] = a[j]; a[j] = t;
    }
}

static u32 rd32le(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }
static void wr32le(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }

static int pool_len(const u8 *p) { int n = 0; while (n < RD_POOL && p[n] != 0xFF) n++; return n; }

static int in_pool(const u8 *p, u32 c)
{
    for (int i = 0; i < RD_POOL && p[i] != 0xFF; i++)
        if (p[i] == c)
            return 1;
    return 0;
}

u32 rando_starter(const struct rando_run *r);
/* the random starter when an unlock (node or Test Run) gives it, else -1: Yoyo then starts
 * locked and takes that unlock (user, IG8: Garam started, Combo's challenge gave Garam again) */
static int starter_swap(const struct rando_run *r)
{
    if (!r->opt[F_STARTER])
        return -1;
    u32 s = rando_starter(r);
    return in_pool(rd_node_pool, s) || in_pool(rd_tr_pool, s) ? (int)s : -1;
}

/* the New Game crew (user, 2026-10-31: "same way as Yoyo"): Corn's (k 0) and Gum's (k 1) parts go to two more random
 * characters (stream (seed, F_STARTER, 1): Corn's pick, then Gum's of the rest), unlocked at New Game in their place;
 * one that an unlock (node or Test Run) gives makes Corn / Gum take that unlock. Not the starter, not Corn / Gum; a
 * starter that is Corn or Gum keeps that part (-1) */
static int crew_char(const struct rando_run *r, int k)
{
    if (!r->opt[F_STARTER])
        return -1;
    u32 s = rando_starter(r);
    if (k == 2) {   /* Roboy's part (user: visual only, no unlock): stream (seed, F_STARTER, 2), not the starter, Corn, Gum,
                     * Roboy or their picks */
        int x = crew_char(r, 0), y = crew_char(r, 1), nq = 0;
        u8 q[RD_POOL];
        for (int i = 0; i < RD_POOL && rd_starters[i] != 0xFF; i++) {
            int c = rd_starters[i];
            if (c != 1 && c != 2 && c != ROBOY && (u32)c != s && c != x && c != y)
                q[nq++] = (u8)c;
        }
        if (!nq)
            return -1;
        rando_init(r->seed, F_STARTER, 2);
        return q[below((u32)nq)];
    }
    u8 p[RD_POOL];
    int n = 0;
    for (int i = 0; i < RD_POOL && rd_starters[i] != 0xFF; i++)
        if (rd_starters[i] != 1 && rd_starters[i] != 2 && rd_starters[i] != ROBOY && rd_starters[i] != s)   /* (not Roboy: his part
                                                                                      * is swapped too, his model gone in 0101) */
            p[n++] = rd_starters[i];
    if (n < 2)   /* (a starter that is Corn or Gum doesn't keep that part: never one character twice; user, IG71) */
        return -1;
    rando_init(r->seed, F_STARTER, 1);
    u32 a = below((u32)n), b = below((u32)n - 1);
    if (b >= a)
        b++;
    return k == 0 ? p[a] : p[b];
}

static int crew_swap(const struct rando_run *r, int k)
{
    int c = crew_char(r, k);
    return c >= 0 && (in_pool(rd_node_pool, (u32)c) || in_pool(rd_tr_pool, (u32)c)) ? c : -1;
}

/* an unlock moved by the starter or the crew (the unlock edits' gate when Character unlocks is off) */
static int start_swaps(const struct rando_run *r)
{
    return starter_swap(r) >= 0 || crew_swap(r, 0) >= 0 || crew_swap(r, 1) >= 0;
}

/* the character map of the unlock shuffles: map[vanilla id] = new id (identity where unchanged) */
void rando_unlock_map(const struct rando_run *r, u8 *map)
{
    for (int i = 0; i < 32; i++)
        map[i] = (u8)i;
    const u8 *pools[2] = { rd_node_pool, rd_tr_pool };
    if (r->opt[F_UNLOCKS]) {   /* "All chars shuffled": the node and Test Run unlocks one pool */
        u8 a[2 * RD_POOL], v[2 * RD_POOL];
        int n = 0;
        for (int k = 0; k < 2; k++)
            for (int i = 0; i < RD_POOL && pools[k][i] != 0xFF; i++)
                a[n++] = pools[k][i];
        for (int i = 0; i < n; i++)
            v[i] = a[i];
        rando_init(r->seed, F_UNLOCKS, 1);
        shuffle_u8(v, n);
        for (int i = 0; i < n; i++)
            map[a[i]] = v[i];
    }
    int sw[3] = { starter_swap(r), crew_swap(r, 0), crew_swap(r, 1) };
    u32 st = r->opt[F_STARTER] ? rando_starter(r) : 6;
    u8 taker[3] = { 6, st == 1 ? 6 : 1, st == 2 ? 6 : 2 };   /* (Yoyo takes the starter's unlock, Corn / Gum their picks';
                                                              * a starter Corn / Gum: Yoyo takes that pick's) */
    for (int j = 0; j < 3; j++)
        if (sw[j] >= 0)
            for (int k = 0; k < 2; k++)
                for (int i = 0; i < RD_POOL && pools[k][i] != 0xFF; i++)
                    if (map[pools[k][i]] == (u8)sw[j])
                        map[pools[k][i]] = taker[j];
}
