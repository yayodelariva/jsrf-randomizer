/* Chapter 8's pool of fights, the fight bench. A part of rando.c, which includes them all in order (one unit). */

/* test spec "fight_bench" (user 2026-11-30: measure memory and frame rate of boss fights for a random Zero Beat fight;
 * ch8_pool.py): 0812's Chapter 8 Custom extras become one pick of the pool (rd_fb_picks: name, enemy files, entry
 * indexes; the build ships every pick's entries). RT + D-pad left / right = the pick for 0812's next read (a fresh
 * entry: a retry reloads from memory and keeps the loaded one, DL2); RT + D-pad up = the loaded pick's stats start
 * over. Per pick, from 10 s after the read (the entry cutscene skipped by then, or skip it): seconds, the slowest
 * second (rd_rate), the average, seconds under 50, the slowest single frame, and MEM low since the read (the entry
 * cutscene's included: IG78 lost textures there). Every 10 s T:\JSRFFB.TXT is rewritten with every measured pick */
struct fb_pick { char name[12]; u8 nf, files[7]; u8 ne, ents[11]; };
#define FB_MAX 32   /* (FB12: 26 picks, ch8_pool.POOL) */
struct fb_pick rd_fb_picks[FB_MAX] = { { { 0 }, 0, { 0 }, 0, { 0 } } };
char rd_fb_words[FB_MAX][48] = { { 0 } };   /* (SPOILER.TXT's) */
u32 rd_fb_n = 0, rd_fb_bench = 0;   /* (the fights; the bench on) */
#define FB_DRONES 8   /* (the drone lab's: ch8_pool.DRONE_PICK) */
struct fb_stat { u32 loads, secs, min, sum, under, frame, mem; };
static struct fb_stat fb_st[FBV_N][FB_MAX];
static const char *const fb_vars[FBV_N] = { "all", "no tower", "no Zero Beats", "Raden Park" };
static int fb_next, fb_cur = -1, fb_cur_var;   /* (fb_var = the next read's) */
static u32 fb_since, fb_secs_seen;
extern u32 rd_rate_secs;

static void fb_reset(int k)
{
    struct fb_stat *t = &fb_st[fb_cur_var][k];
    t->secs = t->sum = t->under = 0;
    t->min = t->frame = t->mem = 0xFFFFFFFFu;
}

/* Chapter 8 "Custom": the seed's extra enemies for the Zero Beat fight (FB13, user 2026-12-15: "every fight i tried worked
 * correctly"): one of the pool, the stream (seed, F_CH8, 1); -1 = none (Chapter 8 Vanilla, or the test spec ch8_only).
 * rando_ingame.py ch8_pick */
static int ch8_pick(const struct rando_run *r)
{
    if (!r->active || !r->opt[F_CH8] || !rd_fb_n || rd_fb_n > FB_MAX)
        return -1;
    rando_init(r->seed, F_CH8, 1);
    return (int)below(rd_fb_n);
}

/* (mission_ch8, 0812 read: the pick's files into rd_ch8_files: the bench's, the drone lab's or the seed's) */
static void fight_bench_read(const struct rando_run *r, int cur_is_park)
{
    if (!rd_fb_bench)
        fb_next = rd_drone_lab ? FB_DRONES : ch8_pick(r);
    if (fb_next < 0)
        fb_next = 0;
    struct fb_pick *p = &rd_fb_picks[fb_next];
    for (int i = 0; i < 8; i++)
        rd_ch8_files[i] = i < p->nf && i < 7 ? p->files[i] : 0;
    rd_ch8_nfiles = p->nf;
    fb_cur_var = cur_is_park ? FBV_PARK : fb_var == FBV_PARK ? FBV_ALL : fb_var;
    if (!fb_st[fb_cur_var][fb_next].loads)
        fb_reset(fb_next);
    fb_cur = fb_next;
    fb_st[fb_cur_var][fb_cur].loads++;
    fb_since = 0;
}

/* The fight's jets (FB15, user 2026-12-16: 8 spots in pairs, ch8_pool.AIR_SPOTS, a jet entry each): two = a pair (2p, 2p + 1),
 * one = any of the 8; the stream (seed, F_CH8, 2), the bench: the next ones at every load of the fight. A helicopter beside a
 * jet: the route without its spot (the first: spots 1, 4, 5, 8). rando_ingame.py ch8_air */
#define AIR_N 8
#define HELI_ROUTE0 0x99u   /* (ch8_pool.ROUTES[0]'s spots, a bit each) */
static int air_at[2];   /* (the debug line's: the jets' spots, 1-8, 0 = none) */

static void ch8_air(const struct rando_run *r, u8 *l, int ne, u32 load)
{
    u8 *at[2], *heli = 0;
    u32 n = 0, s;
    air_at[0] = air_at[1] = 0;
    for (int i = 0; i < ne; i++) {
        u32 e = rd32le(l + 4 * i);
        if (rd_ch8_air[0] && e >= rd_ch8_air[0] && e < rd_ch8_air[0] + AIR_N && n < 2)
            at[n++] = l + 4 * i;
        else if (rd_ch8_air[1] && e == rd_ch8_air[1])
            heli = l + 4 * i;
    }
    if (!n)
        return;
    if (rd_fb_bench)
        s = n == 2 ? 2 * (load % (AIR_N / 2)) : load % AIR_N;
    else {
        rando_init(r->seed, F_CH8, 2);
        s = n == 2 ? 2 * below(AIR_N / 2) : below(AIR_N);
    }
    for (u32 i = 0; i < n; i++) {
        wr32le(at[i], rd_ch8_air[0] + s + i);
        air_at[i] = (int)(s + i) + 1;
    }
    if (n == 1 && heli)
        wr32le(heli, rd_ch8_air[1] + (HELI_ROUTE0 >> s & 1));
}

/* The fight with two Terror Drones (FB15, user 2026-12-16: 51 FPS on average, fights with more enemies 59-60): the second comes
 * when the first is beaten. Both leave the fight's group: the first into the next group (spawned at load), the second into the
 * one after (spawned once the first is beaten); rando_ingame.py ch8_drones. `ne` entries of the list l: returns the rest's count */
static int ch8_drones(u8 *d, u8 *grp, u8 *l, int ne)
{
    u32 d1 = rd_ch8_air[0] - 7, have = 0;   /* (ch8_pool.KEYS: drone1, drone2, 4 tanks, Akumu, then the jets) */
    ch8_two = 0;
    if (!rd_ch8_air[0] || rd_drone_lab)
        return ne;
    for (int i = 0; i < ne; i++)
        have |= rd32le(l + 4 * i) == d1 ? 1 : rd32le(l + 4 * i) == d1 + 1 ? 2 : 0;
    if (have != 3)
        return ne;
    int n = 0;
    for (int i = 0; i < ne; i++) {
        u32 e = rd32le(l + 4 * i);
        if (e != d1 && e != d1 + 1)
            wr32le(l + 4 * n++, e);
    }
    for (u32 w = 0; w < 2; w++) {
        u8 *g = grp + 8 * (w + 1);
        wr32le(d + rd32le(g), d1 + w);
        wr32le(g + 4, 1);
    }
    ch8_two = 1;
    return n;
}

/* (mission_ch8: the group's list = the pick's entries; its count) */
static u32 fight_bench_group(const struct rando_run *r, u8 *d, u8 *grp)
{
    struct fb_pick *p = &rd_fb_picks[fb_cur];
    u8 *l = d + rd32le(grp);
    for (int i = 0; i < p->ne; i++)
        wr32le(l + 4 * i, p->ents[i]);
    ch8_air(r, l, p->ne, fb_st[fb_cur_var][fb_cur].loads - 1);
    return (u32)ch8_drones(d, grp, l, p->ne);
}

static char fb_buf[6000];

static void fight_bench_write(void)
{
    char *o = put(fb_buf, "[variation] pick loads secs min avg under50 framelow memlow\r\n");
    for (u32 j = 0; j < FBV_N * rd_fb_n && rd_fb_n <= FB_MAX && o < fb_buf + sizeof fb_buf - 120; j++) {
        u32 k = j % rd_fb_n;
        struct fb_stat *t = &fb_st[j / rd_fb_n][k];
        if (!t->loads)
            continue;
        o = put(put(put(o, "["), fb_vars[j / rd_fb_n]), "] ");
        o = put(o, rd_fb_picks[k].name);
        o = put_num(put(o, " "), (int)t->loads);
        o = put_num(put(o, " "), (int)t->secs);
        o = put_num(put(o, " "), t->secs ? (int)t->min : 0);
        o = put_num(put(o, " "), t->secs ? (int)(t->sum / t->secs) : 0);
        o = put_num(put(o, " "), (int)t->under);
        o = put_num(put(o, " "), t->frame == 0xFFFFFFFFu ? 0 : (int)t->frame);
        o = put_num(put(o, " "), t->mem == 0xFFFFFFFFu ? 0 : (int)t->mem);
        o = put(o, "\r\n");
    }
    u32 w = 0;
    void *L = CreateFileA("T:\\JSRFFB.TXT", 0x40000000u, 0, 0, 2, 0x80, 0);
    if (!bad_handle(L)) {
        WriteFile(L, fb_buf, (u32)(o - fb_buf), &w, 0);
        CloseHandle(L);
    }
}

static void fight_bench_frame(void)
{
    extern u32 rd_rate, rd_rate_low, rd_mem_low;
    if (fb_cur < 0 || !ch8_fight(cur_mission()) || rd_rate_secs == fb_secs_seen)
        return;
    fb_secs_seen = rd_rate_secs;   /* (once a second, as rd_rate) */
    struct fb_stat *t = &fb_st[fb_cur_var][fb_cur];
    if (rd_mem_low < t->mem)
        t->mem = rd_mem_low;
    if (++fb_since < 10)
        return;
    if (fb_since == 10) {   /* (the frame low starts over: the load's own long frames out) */
        rd_rate_low = 0xFFFFFFFFu;
        return;
    }
    t->secs++;
    t->sum += rd_rate;
    if (rd_rate < t->min)
        t->min = rd_rate;
    if (rd_rate < 50)
        t->under++;
    if (rd_rate_low < t->frame)
        t->frame = rd_rate_low;
    if (t->secs % 10 == 0)
        fight_bench_write();
}

static void fight_bench_pad(u32 held, u32 pressed)
{
    extern u32 rd_rate_low;
    if (!(held & P_RT) || (held & P_LT) || !rd_fb_bench)
        return;
    if ((pressed & P_DOWN) && rd_fb_park[0])
        fb_var = (fb_var + 1) % FBV_N;
    if (pressed & P_RIGHT)
        fb_next = (fb_next + 1) % (int)rd_fb_n;
    if (pressed & P_LEFT)
        fb_next = (fb_next + (int)rd_fb_n - 1) % (int)rd_fb_n;
    if ((pressed & P_UP) && fb_cur >= 0) {
        fb_reset(fb_cur);
        fb_since = 10;   /* (counting at once; the frame low over) */
        rd_rate_low = 0xFFFFFFFFu;
    }
}
