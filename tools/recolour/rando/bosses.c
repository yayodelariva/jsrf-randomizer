/* The Bosses / Mini bosses rows. A part of rando.c, which includes them all in order (one unit). */

/* Bosses (v0.8, user 2026-12-06: "randomize boss battles from a pool of boss enemies"; tools/bosses.py): the story's
 * boss fights 0231 (Hayashi, Chuo's wave 2), 0514 (the Terror Drone), 0751 (the FRZ jets), 0890 (Akumu) get one of
 * Hayashi, the drone, the jets, Akumu, the claw guy, the flame chick. The build appends every pool boss fitted to each
 * arena and a group list per pick (rd_bs). At the read: the boss group = the pick's list (the fight's extras kept), its
 * "all gone" checks (condition 10, 0514 / 0751) and Hikage's "one gone" (15, 0451: the group's first object
 * released; Akumu's body stays, player report 2026-12-20) become "all beaten" (13: a beaten body may stay), the vanilla boss's
 * enemy file becomes the pick's (or the pick's is added, or the dropped one goes when the fight loads the pick's
 * already), Akumu's leash = the arena's (rd_akumu_leash: the XBE's compare and clamp read it, recolour.py).
 * BS1 = the bench (spec "boss_bench", rd_boss_bench): LT + RT + D-pad left / right = the boss of the next fresh read of
 * any boss or mini fight (a retry reloads from memory and keeps the loaded one, DL2); -1 = vanilla, -2 = the seed's.
 * BS2 = the row (F_BOSSPOOL, rando_ingame.py boss_picks): Shuffle = the 6 shuffled, fight i gets the i-th (4 different);
 * Random = each fight one of the 6 (repeats); either may give a fight its vanilla boss. */
#define BS_FIGHTS 9   /* (rd_bs: the 5 boss fights (0231 0514 0751 0890, + 0451 Hikage's Terror Drone: user 2026-12-09), then the 4 mini fights (0122 0251 0241 0471)) */
#define BS_BIG 5
#define BS_PICKS 6
#define BS_AKUMU 3
struct bs_pick { u32 list; u8 n, file; u16 pad; float leash; };
struct bs_fight { u16 m; u8 group, vanilla, ndrop, drop[3]; u32 cond[2]; struct bs_pick p[BS_PICKS]; };
struct bs_fight rd_bs[BS_FIGHTS] = { { 0xFFFF, 0, 0, 0, { 0 }, { 0 }, { { 0, 0, 0, 0, 0.0f } } } };
u32 rd_bs_n = 0;
float rd_akumu_leash = 200.0f;   /* (Akumu's leash, vanilla 200: the XBE reads it, recolour.py AKUMU_LEASH_*) */
static const char *const bs_names[BS_PICKS] = { "Hayashi", "Drone", "Jets", "Akumu", "Claw guy", "Flame chick" };
u32 rd_boss_bench = 0;
static int bs_next = -2, bs_now = -3;
static u32 bs_now_m;

/* the fight's load list: its vanilla boss's file becomes `file`; added when the fight drops none; the dropped one
 * goes (the rest move up) when the list has `file` already */
static void bs_file(u8 *d, const struct bs_fight *f, u32 file)
{
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4);
    int drop = -1, have = 0, tmpl = -1;
    for (u32 k = 0; k < cnt; k++) {
        u8 *q = d + lo + 32 * k;
        if (rd32le(q) != 5)
            continue;
        tmpl = (int)k;
        u32 n = rd32le(q + 4);
        if (n == file)
            have = 1;
        for (u32 i = 0; i < f->ndrop && i < 3; i++)
            if (n == f->drop[i] && drop < 0)
                drop = (int)k;
    }
    if (drop >= 0 && !have) {
        wr32le(d + lo + 32 * (u32)drop + 4, file);
    } else if (drop >= 0) {
        for (u32 k = (u32)drop; k + 1 < cnt; k++)
            for (int b = 0; b < 32; b++)
                d[lo + 32 * k + b] = d[lo + 32 * (k + 1) + b];
        for (int b = 0; b < 32; b++)
            d[lo + 32 * (cnt - 1) + b] = 0;
        wr32le(d + LOAD_DIR + 4, cnt - 1);
    } else if (!have && tmpl >= 0 && rd32le(d + lo + 32 * cnt) == 0) {   /* (the build's 2 free slots after the list) */
        for (int b = 0; b < 32; b++)
            d[lo + 32 * cnt + b] = d[lo + 32 * (u32)tmpl + b];
        wr32le(d + lo + 32 * cnt + 4, file);
        wr32le(d + LOAD_DIR + 4, cnt + 1);
    }
}

/* Mini bosses (v0.8, user 2026-12-09): Hayashi's other 4 fights (Shibuya Terminal Ch1's cop fight, 99th Street Ch2,
 * Rokkaku-dai Ch2's round 2, SDPP Ch4 after the entrance's cops) get a pick of mb_pool instead of him (Random: fight
 * i's draw i+1 of the stream (seed, F_MINIBOSS, 0)); the build (bosses.py MINI) fits them as the bosses' */
static const u8 mb_pool[] = { 0, 3, 5 };   /* (Hayashi (= vanilla), Akumu, the flame chick: bosses.MINI_POOL, user 2026-12-09) */

/* the seed's boss for fight i (-1 = vanilla) */
static int bs_pick(const struct rando_run *r, u32 i)
{
    if (i >= BS_BIG && i < BS_FIGHTS) {
        if (!r->active || !r->opt[F_MINIBOSS])
            return -1;
        rando_init(r->seed, F_MINIBOSS, 0);
        u32 p = 0;
        for (u32 k = BS_BIG; k <= i; k++)
            p = below(sizeof mb_pool);
        return mb_pool[p];
    }
    u32 o = r->active ? r->opt[F_BOSSPOOL] : 0;
    if (!o || i >= BS_BIG)
        return -1;
    rando_init(r->seed, F_BOSSPOOL, 0);
    if (o == 1) {
        u8 a[BS_PICKS];
        for (int k = 0; k < BS_PICKS; k++)
            a[k] = (u8)k;
        shuffle_u8(a, BS_PICKS);
        return a[i];
    }
    int p = 0;
    for (u32 k = 0; k <= i; k++)
        p = (int)below(BS_PICKS);
    return p;
}

static void mission_bosses(const struct rando_run *r, u8 *d, u32 m)
{
    for (u32 i = 0; i < rd_bs_n && i < BS_FIGHTS; i++) {
        const struct bs_fight *f = &rd_bs[i];
        if (f->m != m)
            continue;
        int p = rd_boss_bench && bs_next > -2 ? bs_next : bs_pick(r, i);
        bs_now = p;
        bs_now_m = m;
        if (p < 0 || p >= BS_PICKS || p == f->vanilla || !f->p[p].n || f->group >= rd32le(d + 96))
            return;
        u8 *g = d + rd32le(d + 92) + 8 * f->group;
        wr32le(g, f->p[p].list);
        wr32le(g + 4, f->p[p].n);
        for (int c = 0; c < 2; c++)
            if (f->cond[c])
                wr32le(d + f->cond[c], 13);
        bs_file(d, f, f->p[p].file);
        if (p == BS_AKUMU)
            rd_akumu_leash = f->p[p].leash;
        return;
    }
}

static void boss_bench_pad(u32 held, u32 pressed)
{
    if (!(held & P_LT) || !(held & P_RT))
        return;
    if (pressed & P_RIGHT)
        bs_next = bs_next + 1 >= BS_PICKS ? -2 : bs_next + 1;
    if (pressed & P_LEFT)
        bs_next = bs_next - 1 < -2 ? BS_PICKS - 1 : bs_next - 1;
}

/* "BOSS next [Akumu] (LT+RT+L/R) now 0514 Drone" (y 184) */
static void boss_bench_line(char *o)
{
    o = put(o, "BOSS next [");
    o = put(o, bs_next == -2 ? "seed" : bs_next < 0 ? "vanilla" : bs_names[bs_next]);
    o = put(o, "] (LT+RT+L/R)");
    if (bs_now > -3) {
        o = put_num(put(o, " now "), (int)bs_now_m);
        put(put(o, " "), bs_now < 0 ? "vanilla" : bs_names[bs_now]);
    }
}
