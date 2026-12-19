/* Enemy colours, the Chuo tank / car fight, spotlights, Kibo helicopters. A part of rando.c, which includes them all in order (one unit). */

/* the enemies' textures (Outfits row; user: Hayashi, the claw guy, the flame chick): hook 0x2870f (fn_27f70: the enemy's .dat read
 * into [loader+0x700], before it is processed; [loader+0x6f8] = its file index). The build appends the OTF1 tables to the three
 * files (recolour.enemy_blob, parts = outfit_picker.ENEMIES); one look per enemy type a seed: a row's colour, stream
 * (seed, outfits, 0x200 + 16 file + row); a shade (map mode >= 16) takes a share of its main part's */
u32 rando_enemy_colour(const struct rando_run *r, u32 k, u32 row)
{
    rando_init(r->seed, F_OUTFITS, 0x200 + 16 * k + row);
    return rando_colour();
}

int rando_enemy_dat_apply(const struct rando_run *r, u8 *dat, u32 k)
{
    if (!r->active || !r->opt[F_OUTFITS])
        return 0;
    const u8 *blob = blob_of(dat), *norm = item(dat, 0);
    if (!blob || !norm)
        return 0;
    const u32 *e = (const u32 *)blob + 4;
    for (u32 j = 0; j < ((const u32 *)norm)[1]; j++) {
        const u8 *sheet = item(norm, j);
        if (*(const u32 *)sheet != e[0])
            continue;
        const u8 *map = blob + e[2];
        u32 cols[MAX_PIECES];
        for (u32 p = 0; p < e[3] && p < MAX_PIECES; p++)
            cols[p] = piece_colour(rando_enemy_colour(r, k, map[2 * p]), map[2 * p + 1]);
        return recolour((u8 *)sheet + 32, blob + e[1], cols);
    }
    return 0;
}

#define AKUMU_FILE 19
#define TYPEB_CHAR 22   /* (the playable A.KU.MU) */
int outfit_apply_list(u8 *dat, const u32 *menu, u32 list);
extern u32 outfit_state[];

void rando_enemy_dat(u8 *loader)
{
    u8 *dat = *(u8 **)(loader + 0x700);
    u32 k = *(u32 *)(loader + 0x6f8);
    if (k == AKUMU_FILE) {   /* (the boss wears the playable A.KU.MU's outfit, user 2026-12-01; recolour.akumu_dat) */
        outfit_apply_list(dat, &outfit_state[TYPEB_CHAR * 16], 0);
        return;
    }
    rando_enemy_dat_apply(&rando_cur, dat, k);
}

/* Enemy fights (user, IG60l): Chuo Street's tank fight (0231: group 0 = the 6 tanks + the barricades). The build
 * (rando_ingame.py army_prep) adds a tank at each of the user's 6 marks and moves group 0's list to a 16-slot copy
 * (rd_army.list, vanilla contents); Random (stream (seed, F_BOSSES, 0)): a tank fight or a car fight (half and half,
 * user 2026-12-08), n = 1-12 tanks or 1-6 cars (0717's 4 golden rhino cars + a 2nd car on its 2 longest loops), then a
 * shuffle; the first n of that kind (in their order) + the barricades (keep) are the group, so the fight's "all beaten" needs those n. A drawn car adds the Benz file (9) in the build's free load
 * slot after the list (army_prep), before mission_bosses' edits */
#define ARMY_TANKS 12
#define ARMY_CARS 6
#define ARMY_N 18
#define ARMY_BENZ 9
struct rd_army { u16 mission, group; u32 list, count; u8 tank[ARMY_N], keep[4], pad[2]; u32 nkeep; } rd_army = { 0xFFFF, 0, 0, 0, { 0 }, { 0 }, { 0 }, 0 };

/* a (5, file) load request after mission d's load list, unless there; the slot after the list must be free (zero) */
static void army_load(u8 *d, u32 file)
{
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4);
    int tmpl = -1;
    for (u32 k = 0; k < cnt; k++) {
        u8 *q = d + lo + 32 * k;
        if (rd32le(q) != 5)
            continue;
        if (rd32le(q + 4) == file)
            return;
        tmpl = (int)k;
    }
    if (tmpl < 0 || rd32le(d + lo + 32 * cnt) != 0)
        return;
    for (int b = 0; b < 32; b++)
        d[lo + 32 * cnt + b] = d[lo + 32 * (u32)tmpl + b];
    wr32le(d + lo + 32 * cnt + 4, file);
    wr32le(d + LOAD_DIR + 4, cnt + 1);
}

/* the seed's Chuo fight (mission_army, the spoiler): *car = a car fight; pick = the shuffled tanks / cars, the first n used */
static u32 army_draw(const struct rando_run *r, u32 *car, u8 *pick)
{
    rando_init(r->seed, F_BOSSES, 0);
    *car = below(2);
    u32 size = *car ? ARMY_CARS : ARMY_TANKS, n = 1 + below(size);
    for (u32 i = 0; i < size; i++)
        pick[i] = (u8)i;
    shuffle_u8(pick, (int)size);
    return n;
}

static void mission_army(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_BOSSES] || m != rd_army.mission || rd_army.group >= rd32le(d + 96) || rd_army.nkeep > 4)
        return;
    u8 *g = d + rd32le(d + 92) + 8 * rd_army.group, *l = d + rd_army.list, pick[ARMY_N];
    if (rd32le(g) != rd_army.list || rd32le(g + 4) != rd_army.count)
        return;
    u32 car, n = army_draw(r, &car, pick), j = 0;
    u32 size = car ? ARMY_CARS : ARMY_TANKS, base = car ? ARMY_TANKS : 0;
    for (u32 k = 0; k < size; k++)
        for (u32 i = 0; i < n; i++)
            if (pick[i] == k) {
                wr32le(l + 4 * j++, rd_army.tank[base + k]);
                break;
            }
    for (u32 i = 0; i < rd_army.nkeep; i++)
        wr32le(l + 4 * j++, rd_army.keep[i]);
    wr32le(g + 4, j);
    if (car)
        army_load(d, ARMY_BENZ);
}

/* 99th Spotlights (user, 2026-11-13): 99th Street's Chapter 2 spotlight fight (0251). The build (rando_ingame.py
 * spot_prep) gives each light an entry of its own, adds one at each of the user's marks and moves each wave's group
 * list to a 16-slot copy (vanilla contents); per side (0: the light side, west, group 1, 9 lights; 1: the dark side,
 * east, group 0, 8) stream (seed, F_SPOT, side): n = 1-all, then a shuffle; the first n lights (in their order) + the
 * barricades (keep) are the group, so its "all beaten" needs those n */
#define SPOT_N 12
struct rd_spot { u16 mission, group; u32 list, count; u8 light[SPOT_N], keep[4]; u32 nkeep, n; } rd_spot[2] = { { 0xFFFF, 0, 0, 0, { 0 }, { 0 }, 0, 0 }, { 0xFFFF, 0, 0, 0, { 0 }, { 0 }, 0, 0 } };

/* side s's lights this seed (mission_spot, the spoiler): pick = the shuffled lights, the first n used */
static u32 spot_draw(const struct rando_run *r, u32 s, u8 *pick)
{
    const struct rd_spot *a = &rd_spot[s];
    rando_init(r->seed, F_SPOT, s);
    u32 n = 1 + below(a->n);
    for (u32 i = 0; i < a->n; i++)
        pick[i] = (u8)i;
    shuffle_u8(pick, (int)a->n);
    return n;
}

static void mission_spot(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_SPOT])
        return;
    for (u32 s = 0; s < 2; s++) {
        const struct rd_spot *a = &rd_spot[s];
        if (m != a->mission || a->group >= rd32le(d + 96) || a->nkeep > 4 || !a->n || a->n > SPOT_N)
            continue;
        u8 *g = d + rd32le(d + 92) + 8 * a->group, *l = d + a->list, pick[SPOT_N];
        if (rd32le(g) != a->list || rd32le(g + 4) != a->count)
            continue;
        u32 n = spot_draw(r, s, pick), j = 0;
        for (u32 k = 0; k < a->n; k++)
            for (u32 i = 0; i < n; i++)
                if (pick[i] == k) {
                    wr32le(l + 4 * j++, a->light[k]);
                    break;
                }
        for (u32 i = 0; i < a->nkeep; i++)
            wr32le(l + 4 * j++, a->keep[i]);
        wr32le(g + 4, j);
    }
}

/* Kibo Helicopters (user, 2026-12-10): Kibogaoka Hill's Chapter 4 helicopter fight (0461: 4 helis, a wave each, all
 * spawned at the start). The build (rando_ingame.py kibo_prep) gives each spot of the pool (the 4 vanilla helis' + the
 * user's) a heli entry and a jet entry and moves each wave's list to a 4-slot copy (vanilla contents). Stream (seed,
 * F_KIBO, 0): n = 1-all spots, a shuffle (the first n are used), then per used spot in spot order a heli (0) or a jet
 * (1); round robin over the 4 waves. An empty wave's spawn node gets inputs +y, -y (never); the win (block 380's type
 * 32, inputs = the waves' "beaten" signals in wave order) waits on the used ones; a jet: its file in the free slot. */
#define KIBO_N 12
#define KIBO_JET_FILE 7
u32 rd_kibo_row = 1;   /* (0: spec "no_kibo", kibo_row_hide) */
struct rd_kibo { u16 mission, n; u32 list[4], spawn[4], fin; u16 heli[KIBO_N], jet[KIBO_N]; } rd_kibo = { 0xFFFF, 0, { 0 }, { 0 }, 0, { 0 }, { 0 } };

/* the seed's spots (mission_kibo, the spoiler): kind[k] = 0 unused, 1 a heli, 2 a jet; returns how many are used */
static u32 kibo_draw(const struct rando_run *r, u8 *kind)
{
    u8 order[KIBO_N];
    rando_init(r->seed, F_KIBO, 0);
    u32 n = 1 + below(rd_kibo.n);
    for (u32 i = 0; i < rd_kibo.n; i++)
        order[i] = (u8)i;
    shuffle_u8(order, (int)rd_kibo.n);
    for (u32 k = 0; k < rd_kibo.n; k++) {
        int used = 0;
        for (u32 i = 0; i < n; i++)
            used |= order[i] == k;
        kind[k] = used ? (u8)(1 + below(2)) : 0;
    }
    return n;
}

static void mission_kibo(const struct rando_run *r, u8 *d, u32 m)
{
    if (!rd_kibo_row || !r->opt[F_KIBO] || m != rd_kibo.mission || !rd_kibo.n || rd_kibo.n > KIBO_N || rd32le(d + 96) < 4)
        return;
    u8 *go = d + rd32le(d + 92), order[KIBO_N];
    for (u32 g = 0; g < 4; g++)
        if (rd32le(go + 8 * g) != rd_kibo.list[g] || rd32le(go + 8 * g + 4) != 1)
            return;
    u32 n = kibo_draw(r, order), cnt[4] = { 0, 0, 0, 0 }, j = 0, jets = 0;
    for (u32 k = 0; k < rd_kibo.n; k++) {
        if (!order[k])
            continue;
        u32 jet = order[k] == 2, g = j++ % 4;
        wr32le(d + rd_kibo.list[g] + 4 * cnt[g]++, jet ? rd_kibo.jet[k] : rd_kibo.heli[k]);
        jets |= jet;
    }
    for (u32 g = 0; g < 4; g++) {
        wr32le(go + 8 * g + 4, cnt[g]);
        if (!cnt[g]) {
            u8 *a = d + rd32le(d + rd_kibo.spawn[g]);
            wr32le(a, rd32le(a + 4) | 0x80000u);
        }
    }
    wr32le(d + rd_kibo.fin + 4, n < 4 ? n : 4);
    if (jets)
        army_load(d, KIBO_JET_FILE);
}
