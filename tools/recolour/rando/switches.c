/* Sewer switches, FRZ devices, Noise Tanks. A part of rando.c, which includes them all in order (one unit). */

/* Sewer switches / FRZ devices (user; two rows): the Chapter 3 sewers' "spray the switches" (0360: enemy entry 0 =
 * 10 kind-22 records, group 0, condition 13 = all of them; switches.py, fights.md) and the Fortified Residential
 * Zone's timer devices in Chapter 7 (0750: entry 0 = the 8 blue ones, group 0, then entry 1 = the 8 red ones,
 * group 1; condition 10 [0, group] = all of the group's done; flags 1 / 0, no save bits; not a Main goals
 * mission, user). Random: per piece (stream (seed, F_SWITCHES, 0) the sewers; (seed, F_DEVICES, 0 blue / 1 red)) n = 1-all of them (n, then a shuffle;
 * the first n, in their vanilla order) spawn and are all needed; packed (the sewers': save bits 0 .. n-1) */
static const struct { u16 mission; u8 entry, total, max, pool, feat, key; } switch_sets[3] = { { 360, 0, 10, 10, 10, F_SWITCHES, 0 },
                                                                         { 750, 0, 8, 16, 16, F_DEVICES, 0 }, { 750, 1, 8, 16, 16, F_DEVICES, 1 } };
/* (total: the vanilla count; max: n = 1-max (the FRZ 1-16 a phase, user 2026-11-11)) */
/* (pool: the FRZ's entries ship 16 records each, their own 8 then the other phase's (rando_ingame.py devices_prep; user, 2026-11-11:
 * the whole level and the red spots in both phases); the phase-1 gate (object group 1, its spawn 388 node 98 [1]) becomes an empty delay) */

/* switch set s's count this seed (the stream goes on: mission_switches' shuffle; the spoiler) */
static u32 switch_draw(const struct rando_run *r, int s)
{
    rando_init(r->seed, switch_sets[s].feat, switch_sets[s].key);
    return 1 + below(switch_sets[s].max);
}

static void mission_switches(const struct rando_run *r, u8 *d, u32 m)
{
    if (m == 750 && r->opt[F_DEVICES]) {   /* (user: the bomb's two timers, 30 minutes, node 83, blue then red: by the phase's devices) */
        /* (Difficulty Hard: 3:45-5:00, 5 s a device, user 2026-12-20; FRZ_TIME) */
        static const u16 secs[17] = { 0, 360, 384, 408, 432, 456, 480, 504, 528, 552, 576, 600, 624, 648, 672, 696, 720 };   /* (6:00 + 24 s a device: 16 = 12:00, user) */
        u8 *n = d + rd32le(d + 388);
        u32 key = 0;
        for (u32 k = rd32le(d + 392); k; k--, n += 84)
            if (rd32le(n + 16) == 83 && rd32le(n + 20) == 1800) {
                rando_init(r->seed, F_DEVICES, key++);
                wr32le(n + 20, FRZ_TIME(r, secs, 1 + below(16)));
            }
        n = d + rd32le(d + 388);
        for (u32 k = rd32le(d + 392); k; k--, n += 84)
            if (rd32le(n + 16) == 98 && rd32le(n + 20) == 1) {
                wr32le(n + 16, 87);
                wr32le(n + 20, 0);
            }
    }
    for (int s = 0; s < 3; s++) {
        u32 total = switch_sets[s].total, pool = switch_sets[s].pool;
        if (!r->opt[switch_sets[s].feat] || switch_sets[s].mission != m || switch_sets[s].entry >= rd32le(d + 80))
            continue;
        u8 *e = d + rd32le(d + 76) + 20 * switch_sets[s].entry;
        if (rd32le(e) != 22 || rd32le(e + 4) != 5 || rd32le(e + 12) != total)
            continue;
        u8 *rec = d + rd32le(e + 16), keep[16], old[16 * 28];
        u32 n = switch_draw(r, s);
        for (u32 i = 0; i < pool; i++)
            keep[i] = (u8)i;
        shuffle_u8(keep, pool);
        for (u32 i = 0; i < pool * 28; i++)
            old[i] = rec[i];
        for (u32 k = 0, j = 0; k < pool; k++) {   /* (the picked ones in index order) */
            int pick = 0;
            for (u32 i = 0; i < n; i++)
                pick |= keep[i] == k;
            if (!pick)
                continue;
            for (int b = 0; b < 28; b++)
                rec[28 * j + b] = old[28 * k + b];
            j++;
        }
        wr32le(e + 12, n);
    }
}

/* Noise Tanks (user: the Chapter 6 cleanup's goal up or down, more tanks in clusters): each tank mission (rd_tanks,
 * rando_ingame.py tanks_prep) ships its kind-15 list followed by a pool of clusters (10 floor records each), the
 * count vanilla. The goal (stream (seed, F_TANKS, 0)) one of tank_goals; per level (stream (seed, F_TANKS, stage +
 * 1)) 2-6 clusters of 2 / 5 / 10 (sizes first, then a shuffle of the centres) while they fit the level's save
 * bits, the vanilla tanks kept (user); then, while the tanks are fewer than goal x 5/4, one more a level in turn
 * (10, else 5, else 2); the goal at most the total; the radio at 1/2, 3/4, goal - 10 */
#define TANK_LEVELS 8
#define TANK_CL 16   /* (clusters a level: 6 drawn + the top-up's) */
struct rd_tank { u16 mission, stage; u32 entry, list, n, pool, base, room, cond[4], mix, sw_entry, sw_list, sw_pool, sw_room, sw_base; } rd_tanks[TANK_LEVELS] = { { 0xFFFF, 0, 0, 0, 0, 0, 0, 0, { 0 }, 0, 0, 0, 0, 0, 0 } };   /* (mix: the list a pick of the vanilla records + the candidates, room = its length; 99th Street 140, user) */
static const u16 tank_goals[7] = { 120, 150, 200, 250, 300, 350, 400 };
static const u8 tank_sizes[3] = { 2, 5, 10 };
#define TANK_MAX 400   /* (candidate spots a level: the user's marks; Rokkaku-dai 316) */
struct tank_plan { u32 goal, total, nc[TANK_LEVELS]; u16 c[TANK_LEVELS][TANK_MAX]; };

/* (user, 2026-10-31: "max out every map", every mark a candidate) every level gets its capacity (e->room, the build's
 * share of the patched 1280-bit field) of new tanks: all its candidates when they fit, else the first room of a
 * shuffle (stream (seed, F_TANKS, stage + 1)), ascending; the goal (stream (seed, F_TANKS, 0)) at most the total */
static void tank_plan(const struct rando_run *r, struct tank_plan *p)
{
    static u16 idx[TANK_MAX];
    rando_init(r->seed, F_TANKS, 0);
    u32 g = tank_goals[below(7)];
    p->total = 0;
    for (u32 nl = 0; nl < TANK_LEVELS && rd_tanks[nl].mission != 0xFFFF; nl++) {
        const struct rd_tank *e = &rd_tanks[nl];
        u32 n = e->pool + (e->mix ? e->n : 0), take;
        n = n < TANK_MAX ? n : TANK_MAX;
        take = e->room < n ? e->room : n;
        for (u32 i = 0; i < n; i++)
            idx[i] = (u16)i;
        if (n > e->room) {
            rando_init(r->seed, F_TANKS, e->stage + 1u);
            for (int i = (int)n - 1; i > 0; i--) {
                int j = (int)below((u32)i + 1);
                u16 t = idx[i]; idx[i] = idx[j]; idx[j] = t;
            }
        }
        for (u32 i = 1; i < take; i++)   /* (ascending: an insertion sort of the picked) */
            for (u32 q = i; q > 0 && idx[q - 1] > idx[q]; q--) {
                u16 t = idx[q]; idx[q] = idx[q - 1]; idx[q - 1] = t;
            }
        for (u32 i = 0; i < take; i++)
            p->c[nl][i] = idx[i];
        p->nc[nl] = take;
        p->total += (e->mix ? 0 : e->n) + take;
    }
    p->goal = g < p->total ? g : p->total;
}

/* Cleanup switches (user, 2026-11-04: sewer switches in the five tank levels, the user's marks, 10 at random every
 * seed over all the levels, optional, each worth 5 tanks): the build ships a kind-22 entry with 0 records (sw_entry, in the tank group) and
 * its marked spots (sw_list). A switch's save bit is its record index (0xeda30's loop counter), which would be the
 * sewers' bits 0-9, so the two calls in its constructor / spray code come here (recolour.py): with rd_sw_base set
 * (this mission's block, 0 elsewhere: the sewers) switch k owns bits base + 5 k ...; spraying sets all 5 (condition 31
 * counts bits), the load's test reads the first. */
#define SW_WORTH 5
#define SW_MAX 255   /* (marks over all the levels) */
u32 rd_sw_base = 0, rd_tank_goal = 0;   /* (rd_tank_goal: this tank mission's goal, the debug block's TANKS line; 0 elsewhere) */
typedef void (__attribute__((thiscall)) *tank_set_t)(void *save, u32 bit);
typedef u32 (__attribute__((thiscall)) *tank_test_t)(void *save, u32 bit);

__attribute__((thiscall)) void rando_switch_set(void *save, u32 k)
{
    if (!rd_sw_base) {
        ((tank_set_t)0x3a550)(save, k);
        return;
    }
    for (u32 i = 0; i < SW_WORTH; i++)
        ((tank_set_t)0x3a550)(save, rd_sw_base + SW_WORTH * k + i);
}

/* Taggers Tag rivals (GS1, user 2026-12-16: "if a character with 8 or more g-stamina is the enemy, make their g-stamina only
 * during taggers tag 7.5"): a skater's G-stamina (character stats +0x1dc) = the seconds of spraying that beat them; the body's
 * constructor (fn_84200, call 0x84b5c) gives it to the tag on their back (fn_3ee90: x 60 = frames). Taggers Tag = the mission
 * header's +32 = 6 (the six story battles, in any level) or the Zero Beat fight. The player (object 0xc: its +0x8d4, the
 * body's id, is set before the body is built) keeps theirs. Only with random gangs or random stats; the stats themselves,
 * the player's use of the character and every other mission stay as they are. */
#define TT_GSTAM_FROM 8.0f
#define TT_GSTAM 7.5f
typedef u32 (__attribute__((thiscall)) *tag_add_t)(void *mgr, void *desc, int a, int b, int c, float secs, u32 gauge, u32 actor, int team);

static int taggers_tag(void)
{
    u8 *mo = game_object(9), *ms = mo ? *(u8 **)(mo + 0x1040) : 0;
    return ms && (*(u32 *)(ms + 32) == 6 || ch8_fight(cur_mission()));
}

__attribute__((thiscall)) u32 rando_body_tag(void *mgr, void *desc, int a, int b, int c, float secs, u32 gauge, u32 actor, int team)
{
    u8 *pl = game_object(0xc);
    if (secs >= TT_GSTAM_FROM && rando_cur.active && (rando_cur.opt[F_GANGS] || rando_cur.opt[F_ARCH])
        && pl && *(u32 *)(pl + 0x8d4) != actor && taggers_tag())
        secs = TT_GSTAM;
    return ((tag_add_t)0x3ee90)(mgr, desc, a, b, c, secs, gauge, actor, team);
}

__attribute__((thiscall)) u32 rando_switch_test(void *save, u32 k)
{
    return ((tank_test_t)0x3a580)(save, rd_sw_base ? rd_sw_base + SW_WORTH * k : k);
}

/* the seed's pick (user: 10 a seed, of every level's marks): a shuffle of all the marks (stream (seed, F_TANKS, 100)), the
 * first sw_room (10). This level's, ascending, take the bits after the earlier levels' picks: one shared block of 50.
 * The copies run forward, in place */
static void mission_tank_switches(const struct rando_run *r, const struct rd_tank *e, u8 *d)
{
    static u8 idx[SW_MAX], pick[SW_MAX];
    u32 n = 0, lo = 0, take = 0, before = 0, want = e->sw_room;
    if (!want || rd32le(d + e->sw_entry) != 22 || rd32le(d + e->sw_entry + 12) != 0)
        return;
    for (int k = 0; k < TANK_LEVELS && rd_tanks[k].mission != 0xFFFF; k++) {
        if (&rd_tanks[k] == e)
            lo = n;
        n += rd_tanks[k].sw_pool;
    }
    if (n > SW_MAX)
        return;
    rando_init(r->seed, F_TANKS, 100u);
    for (u32 i = 0; i < n; i++)
        idx[i] = (u8)i;
    shuffle_u8(idx, (int)n);
    for (u32 i = 0; i < want && i < n; i++) {
        if (idx[i] < lo)
            before++;
        else if (idx[i] < lo + e->sw_pool)
            pick[take++] = (u8)(idx[i] - lo);
    }
    for (u32 i = 1; i < take; i++)
        for (u32 q = i; q > 0 && pick[q - 1] > pick[q]; q--) {
            u8 t = pick[q]; pick[q] = pick[q - 1]; pick[q - 1] = t;
        }
    u8 *l = d + e->sw_list;
    for (u32 q = 0; q < take; q++)
        for (int b = 0; b < 28; b++)
            l[28 * q + b] = l[28 * pick[q] + b];
    wr32le(d + e->sw_entry + 12, take);
    rd_sw_base = e->sw_base + SW_WORTH * before;
}

static void mission_tanks(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_TANKS])
        return;
    for (int k = 0; k < TANK_LEVELS && rd_tanks[k].mission != 0xFFFF; k++) {
        const struct rd_tank *e = &rd_tanks[k];
        if (e->mission != m || rd32le(d + e->entry) != 15 || rd32le(d + e->entry + 12) != e->n || rd32le(d + e->entry + 16) != e->list)
            continue;
        static struct tank_plan p;
        tank_plan(r, &p);
        u8 *l = d + e->list;
        u32 j = e->mix ? 0 : e->n, off = e->mix ? 0 : e->n;
        for (u32 q = 0; q < p.nc[k]; q++, j++)   /* (the picked spots ascending: the copies run forward, in place) */
            for (int b = 0; b < 28; b++)
                l[28 * j + b] = l[28 * (off + p.c[k][q]) + b];
        if (e->mix)   /* (the first record's flags / 10 = the level's bit block) */
            wr32le(l + 24, e->base * 10 + rd32le(l + 24) % 10);
        wr32le(d + e->entry + 12, j);
        rd_tank_goal = p.goal;
        u32 g = p.goal, v[4] = { g, g - 10, g * 3 / 4, g / 2 };   /* (goal, the radio's "10 more to go", 3/4, 1/2) */
        for (int c = 0; c < 4; c++)
            wr32le(d + e->cond[c], v[c]);
        mission_tank_switches(r, e, d);
        return;
    }
}
