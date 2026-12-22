/* Level exits. A part of rando.c, which includes them all in order (one unit). */

/* Level exits (v0.5; tools/exitshuffle.py, docs/exits.md "Level exits" / "Redesign"): one fixed map for the whole
 * game (user 2026-11-26: doors must not change per chapter). rd_slots (the build fills them): the game's physical
 * doors: stage, usable (chapter-index mask: it can link there), shut (shut in a later chapter), single (its level has
 * one door), vpair (the vanilla map), the arrival (file, start point) per chapter index. rd_map_levels: each
 * chapter index's levels (0xFF end). rd_door_ex: (file, exit k) -> slot, with the record's vanilla (target, start
 * point) (anything else changed it first: left alone). Send-back zones are doors too (the build gives each its own
 * record). Story gates follow the link (user 2026-11-27): rd_routes = the gated routes the map must have (chapter
 * index, stage a, stage b); rd_gates = (chapter index, from stage (0xFF any: an on-gate locks its level, v0.7), to stage (0xFF any), signals: 0x80000 = must be
 * on): the build removed the files' gates, door_exit checks them. Chapter indices: map_ch (1 2 3 4 6 7 8 9). */
#define RD_SLOTS 48
#define RD_DOOR_EX 320
#define RD_ROUTES 16
#define RD_GATES 16
#define MAP_NCH 8
#define MAP_TRIES 256   /* (exitshuffle.MAP_TRIES) */
struct rd_slot { u8 stage, usable, shut, single, vpair, open, pad[2]; u16 arr_m[MAP_NCH], arr_sp[MAP_NCH]; } rd_slots[RD_SLOTS] = { { 0xFF, 0, 0, 0, 0, 0, { 0 }, { 0 }, { 0 } } };   /* (open: the chapter-index mask where it is a vanilla open door, Per chapter's pool) */
struct rd_route { u8 ci, a, b, pad; } rd_routes[RD_ROUTES] = { { 0xFF, 0, 0, 0 } };
struct rd_gate { u8 ci, from, to, n; u32 sig[3]; } rd_gates[RD_GATES] = { { 0xFF, 0, 0, 0, { 0 } } };
u8 rd_map_levels[MAP_NCH][16] = { { 0xFF } };
u32 rd_slot_n = 0, rd_door_dbg = 0xFFFFFFFFu;   /* (rd_door_dbg: the last door taken << 8 | where it led (its partner, or itself = back): the debug line's "EX d>q") */
struct rd_door_ex { u16 m; u8 k, door; u16 vm, vsp; u8 vt, push; u16 pad; u32 sig; } rd_door_ex[RD_DOOR_EX] = { { 0xFFFF, 0, 0, 0, 0, 0, 0, 0, 0 } };   /* (vt: the record's vanilla type; sig: its zone's signal; push: a node-74 push-back runs on it) */
static const u8 map_ch[MAP_NCH] = { 1, 2, 3, 4, 6, 7, 8, 9 };
/* story exits that follow their door's link (Same levels, user 2026-11-27; exitshuffle.FOLLOW): Ch8 Garage -> 0812
 * (0x1e1 on), Ch7 Sewage -> 0750 (0x191 on): (chapter index, vanilla door v, the signal wanted on, the record). The
 * build ungated both (their door is a normal one otherwise); door_exit sends door perm[v] there while the signal is on.
 * rd_skates (exitshuffle.skate_sites): the auto-skate fixes when the exit moved to door h: (file, v, h, offset, u32) */
#define RD_STORIES 4
#define RD_SKATES 256
struct rd_story { u8 ci, v, pad[2]; u32 sig, type, m, sp; } rd_stories[RD_STORIES] = { { 0xFF, 0, { 0 }, 0, 0, 0, 0 } };
struct rd_skate { u16 m; u8 v, h; u32 off, val; } rd_skates[RD_SKATES] = { { 0xFFFF, 0, 0, 0, 0 } };
/* where a bounce skates you (user 2026-11-27, LE6: bounces at open doors went out of bounds / soft-locked; [V code]
 * node 74 0x59433 copies its point's walk-to into the runner's +0x98 + 12 * character, game slot 0x8d points at it,
 * and 168 of the 268 door nodes skate out): per slot and chapter index a point inside the level
 * (exitshuffle.bounce_targets), written there on a bounce; 0 0 0 = none */
float rd_bounce[RD_SLOTS][MAP_NCH][3] = { { { 0 } } };
/* where a taken link's auto-skate goes (exitshuffle.skate_out_targets, user 2026-11-30: doors that were push-backs
 * skated you in before the load): out past the door; (0, 0, 0) = the door's own skate-out */
float rd_skate_out[RD_SLOTS][MAP_NCH][3] = { { { 0 } } };

/* TL1 (user 2026-12-08: "use that door to be an extra door and never spawn the site of tokyo line entrance", Fixed map
 * only, Chapter 8 Vanilla keeps the Tokyo Line): Ch8 Skyscraper 0875's exit 2 (slot rd_tokyo.slot) goes to 0880, pushed
 * back while rd_tokyo.lock (0x101, set by 0876) is off. With Fixed map + Chapter 8 Custom (0x101 never comes) it is a
 * normal door in Ch8: its push-back stops cancelling the exit (mission_tokyo, as the build's open_entrance) and door_exit
 * sends it along its map link (slot_use). The draw doesn't change (its Ch8 usable bit stays off); exitshuffle.tokyo_* */
struct rd_tokyo { u16 m; u8 slot, ci; u32 zone, lock, on; } rd_tokyo = { 0xFFFF, 0xFF, 0xFF, 0, 0, 0 };

static int tokyo_open(const struct rando_run *r)
{
    return rd_tokyo.on && r->opt[F_EXITS] == 2 && r->opt[F_CH8] == 1;
}

/* door s can link in chapter index ci (rd_slots usable, + the Tokyo Line door in TL1's case) */
static int slot_use(u32 s, u32 ci)
{
    return s < RD_SLOTS && ((rd_slots[s].usable >> ci & 1) || (s == rd_tokyo.slot && ci == rd_tokyo.ci && tokyo_open(&rando_cur)));
}

static void mission_tokyo(const struct rando_run *r, u8 *d, u32 m)
{
    if (m != rd_tokyo.m || !tokyo_open(r))
        return;
    u32 off = rd32le(d + 388), cnt = rd32le(d + 392);
    for (u32 k = 0; k < cnt; k++) {
        u8 *n = d + off + 84 * k;
        if ((int)rd32le(n + 16) != 74)
            continue;
        u32 a = rd32le(n), na = rd32le(n + 4), z = 0, l = 0;
        for (u32 j = 0; j < na; j++) {
            u32 v = rd32le(d + a + 4 * j);
            z |= v == (rd_tokyo.zone | 0x80000);
            l |= v == rd_tokyo.lock;
        }
        if (z && l) {
            wr32le(n + 12, 0);
            return;
        }
    }
}

static u32 door_root(const u8 *root, u32 s)
{
    while (root[s] != s)
        s = root[s];
    return s;
}

static int map_ok_pair(u32 a, u32 b)
{
    const struct rd_slot *x = &rd_slots[a], *y = &rd_slots[b];
    return x->stage != y->stage && !(x->shut && y->single) && !(y->shut && x->single);
}

/* Fixed map draw check (user 2026-12-03, v0.7; exitshuffle.map_playable): in every chapter index, every level that
 * no on-gate locks (rd_gates from 0xFF: "gate the level") is reached from the Garage without entering a locked one;
 * a link counts where both its doors can link. */
static int map_playable(const u8 *lk, u32 n)
{
    for (u32 ci = 0; ci < MAP_NCH; ci++) {
        u8 shut[64] = { 0 }, reach[64] = { 0 };
        for (int g = 0; g < RD_GATES && rd_gates[g].ci != 0xFF; g++)
            if (rd_gates[g].ci == ci && rd_gates[g].from == 0xFF && rd_gates[g].to < 64)
                shut[rd_gates[g].to] = 1;
        reach[0] = 1;
        for (int more = 1; more;) {
            more = 0;
            for (u32 a = 0; a < n; a++) {
                u32 b = lk[a];
                if (b == 0xFF || !((rd_slots[a].usable & rd_slots[b].usable) >> ci & 1))
                    continue;
                u8 sa = rd_slots[a].stage, sb = rd_slots[b].stage;
                if (sa < 64 && sb < 64 && reach[sa] && !reach[sb] && !shut[sb]) {
                    reach[sb] = 1;
                    more = 1;
                }
            }
        }
        for (int l = 0; l < 16 && rd_map_levels[ci][l] != 0xFF; l++) {
            u8 x = rd_map_levels[ci][l];
            if (x < 64 && !reach[x] && !shut[x])
                return 0;
        }
    }
    return 1;
}

/* the whole game's links (exitshuffle.fixed_map): link[slot] = partner, 0xFF alone. One stream (seed, Level exits, 0),
 * up to MAP_TRIES draws, chapter by chapter: 0. each gated route of the chapter without a link usable here between
 * its two levels: a random free pair (a < b) joining them; 1. while the chapter's levels make 2+ groups (links open here and in every later chapter), a random
 * free pair of two groups (no shut door with a one-door level; with 3+ groups the joined one keeps a free door);
 * then the free doors shuffled and paired from the end; 3. map_playable or the next draw. No valid draw -> vanilla. */
void rando_map(const struct rando_run *r, u8 *link)
{
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    for (u32 i = 0; i < RD_SLOTS; i++)
        link[i] = i < n ? rd_slots[i].vpair : 0xFF;
    if (r->opt[F_EXITS] != 2)   /* (Fixed map) */
        return;
    static u16 cand[RD_SLOTS * RD_SLOTS / 2];
    u8 lk[RD_SLOTS], root[64], free_[RD_SLOTS];
    rando_init(r->seed, F_EXITS, 0);
    for (int t = 0; t < MAP_TRIES; t++) {
        int good = 1;
        for (u32 i = 0; i < RD_SLOTS; i++)
            lk[i] = 0xFF;
        for (u32 ci = 0; ci < MAP_NCH && good; ci++) {
            u32 later = ((1u << MAP_NCH) - 1) & ~((1u << ci) - 1);
            for (int g = 0; g < RD_ROUTES && rd_routes[g].ci != 0xFF && good; g++) {   /* 0. the gated routes */
                const struct rd_route *rt = &rd_routes[g];
                if (rt->ci != ci)
                    continue;
                int have = 0;
                for (u32 a = 0; a < n && !have; a++) {
                    u32 b = lk[a];
                    have = b != 0xFF && (rd_slots[a].usable & rd_slots[b].usable) >> ci & 1
                           && ((rd_slots[a].stage == rt->a && rd_slots[b].stage == rt->b) || (rd_slots[a].stage == rt->b && rd_slots[b].stage == rt->a));
                }
                if (have)
                    continue;
                u32 nc = 0;
                for (u32 a = 0; a < n; a++)
                    for (u32 b = a + 1; b < n; b++) {
                        u8 sa = rd_slots[a].stage, sb = rd_slots[b].stage;
                        if (lk[a] == 0xFF && lk[b] == 0xFF && rd_slots[a].usable >> ci & 1 && rd_slots[b].usable >> ci & 1
                            && ((sa == rt->a && sb == rt->b) || (sa == rt->b && sb == rt->a)) && map_ok_pair(a, b))
                            cand[nc++] = (u16)(a << 8 | b);
                    }
                if (!nc) {
                    good = 0;
                    break;
                }
                u32 c = cand[below(nc)], a = c >> 8, b = c & 0xFF;
                lk[a] = (u8)b;
                lk[b] = (u8)a;
            }
            if (!good)
                break;
            for (u32 i = 0; i < 64; i++)
                root[i] = (u8)i;
            for (u32 a = 0; a < n; a++)
                if (lk[a] != 0xFF && lk[a] > a && (rd_slots[a].usable & rd_slots[lk[a]].usable & later) == later)
                    root[door_root(root, rd_slots[a].stage)] = (u8)door_root(root, rd_slots[lk[a]].stage);
            for (;;) {   /* 1. join the groups */
                u32 groups = 0;
                u8 seen[64] = { 0 };
                for (int l = 0; l < 16 && rd_map_levels[ci][l] != 0xFF; l++) {
                    u32 g = door_root(root, rd_map_levels[ci][l]);
                    if (!seen[g]) {
                        seen[g] = 1;
                        groups++;
                    }
                }
                if (groups <= 1)
                    break;
                u32 nf = 0, nc = 0;
                for (u32 i = 0; i < n; i++)
                    if (lk[i] == 0xFF && rd_slots[i].usable >> ci & 1)
                        free_[nf++] = (u8)i;
                for (u32 x = 0; x < nf; x++)
                    for (u32 y = x + 1; y < nf; y++) {
                        u32 a = free_[x], b = free_[y];
                        u32 ga = door_root(root, rd_slots[a].stage), gb = door_root(root, rd_slots[b].stage);
                        if (ga == gb || !map_ok_pair(a, b))
                            continue;
                        if (groups > 2) {
                            int keep = 0;
                            for (u32 c = 0; c < nf && !keep; c++) {
                                u32 gc = door_root(root, rd_slots[free_[c]].stage);
                                keep = free_[c] != a && free_[c] != b && (gc == ga || gc == gb);
                            }
                            if (!keep)
                                continue;
                        }
                        cand[nc++] = (u16)(a << 8 | b);
                    }
                if (!nc) {
                    good = 0;
                    break;
                }
                u32 c = cand[below(nc)], a = c >> 8, b = c & 0xFF;
                lk[a] = (u8)b;
                lk[b] = (u8)a;
                root[door_root(root, rd_slots[a].stage)] = (u8)door_root(root, rd_slots[b].stage);
            }
        }
        if (!good)
            continue;
        u32 nf = 0;   /* 2. the rest */
        for (u32 i = 0; i < n; i++)
            if (lk[i] == 0xFF)
                free_[nf++] = (u8)i;
        shuffle_u8(free_, (int)nf);
        while (nf >= 2) {
            u32 a = free_[--nf];
            int j = (int)nf - 1;
            while (j >= 0 && !map_ok_pair(a, free_[j]))
                j--;
            if (j < 0)
                continue;
            u32 b = free_[j];
            for (u32 q = (u32)j; q + 1 < nf; q++)
                free_[q] = free_[q + 1];
            nf--;
            lk[a] = (u8)b;
            lk[b] = (u8)a;
        }
        if (!map_playable(lk, n))   /* (3. a level needed first behind a locked level: next draw) */
            continue;
        for (u32 i = 0; i < RD_SLOTS; i++)
            link[i] = lk[i];
        return;
    }
}

/* Level exits Per chapter (LE1 rebuilt, user 2026-11-27; exitshuffle.chapter_map): chapter index ci's links: the
 * vanilla map, but the doors open in vanilla there (rd_slot.open) whose vanilla partner is open too are reshuffled
 * inside their component (the levels they join in vanilla): components in order of their first slot, each its stream
 * (seed, Level exits, 1 + ci * 16 + component), up to MAP_TRIES Fisher-Yates draws of its slots (ascending) paired in
 * order: the first with no pair inside one level and the component's levels connected by the new links */
static void chapter_map(const struct rando_run *r, u32 ci, u8 *link)
{
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    for (u32 i = 0; i < RD_SLOTS; i++)
        link[i] = i < n ? rd_slots[i].vpair : 0xFF;
    u8 sh[RD_SLOTS], mem[RD_SLOTS], arr[RD_SLOTS], done[RD_SLOTS] = { 0 }, root[64], r2[64];
    u32 ns = 0;
    for (u32 i = 0; i < n; i++) {
        u32 v = rd_slots[i].vpair;
        if (v < n && rd_slots[i].open >> ci & 1 && rd_slots[v].open >> ci & 1)
            sh[ns++] = (u8)i;
    }
    for (u32 i = 0; i < 64; i++)
        root[i] = (u8)i;
    for (u32 x = 0; x < ns; x++)
        root[door_root(root, rd_slots[sh[x]].stage)] = (u8)door_root(root, rd_slots[rd_slots[sh[x]].vpair].stage);
    u32 comp = 0;
    for (u32 x = 0; x < ns; x++) {
        if (done[x])
            continue;
        u32 g = door_root(root, rd_slots[sh[x]].stage), nm = 0;
        for (u32 y = x; y < ns; y++)
            if (door_root(root, rd_slots[sh[y]].stage) == g) {
                mem[nm++] = sh[y];
                done[y] = 1;
            }
        rando_init(r->seed, F_EXITS, 1 + ci * 16 + comp);
        comp++;
        for (int t = 0; t < MAP_TRIES; t++) {
            for (u32 k = 0; k < nm; k++)
                arr[k] = mem[k];
            shuffle_u8(arr, (int)nm);
            int ok = 1;
            for (u32 k = 0; k + 1 < nm && ok; k += 2)
                ok = rd_slots[arr[k]].stage != rd_slots[arr[k + 1]].stage;
            if (!ok)
                continue;
            for (u32 i = 0; i < 64; i++)
                r2[i] = (u8)i;
            for (u32 k = 0; k + 1 < nm; k += 2)
                r2[door_root(r2, rd_slots[arr[k]].stage)] = (u8)door_root(r2, rd_slots[arr[k + 1]].stage);
            u32 g2 = door_root(r2, rd_slots[mem[0]].stage);
            for (u32 k = 1; k < nm && ok; k++)
                ok = door_root(r2, rd_slots[mem[k]].stage) == g2;
            if (!ok)
                continue;
            for (u32 k = 0; k + 1 < nm; k += 2) {
                link[arr[k]] = arr[k + 1];
                link[arr[k + 1]] = arr[k];
            }
            break;
        }
    }
}

/* Level exits Same levels (user 2026-11-27; exitshuffle.level_map): the vanilla map with each level's doors shuffled
 * among themselves (every level keeps its vanilla destination levels, on other doors; one map for the whole game):
 * vanilla link (a, b) -> (perm a, perm b). A door p may take door a's link only when p is usable in every chapter
 * the vanilla link is open (need[a] = usable a & usable partner). Levels in order of their first slot (n counts
 * every level), with 2+ doors: stream (seed, Level exits, LEVEL_KEY + n), up to MAP_TRIES Fisher-Yates draws of its
 * slots (ascending: mem[k] -> arr[k]); none valid -> that level vanilla */
#define LEVEL_KEY 200   /* (exitshuffle.LEVEL_KEY) */
/* the permutation (exitshuffle.level_perm): perm[slot] = the slot taking its place; identity unless Same levels. The
 * FOLLOW story exits go with it (rd_stories: the story exit of vanilla door v is on door perm[v]) */
static void level_perm(const struct rando_run *r, u8 *perm)
{
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    u8 need[RD_SLOTS], mem[RD_SLOTS], arr[RD_SLOTS], seen[64] = { 0 };
    for (u32 i = 0; i < RD_SLOTS; i++) {
        u32 v = i < n ? rd_slots[i].vpair : 0xFF;
        perm[i] = (u8)i;
        need[i] = v < n ? rd_slots[i].usable & rd_slots[v].usable : 0;
    }
    if (r->opt[F_EXITS] != 3)
        return;
    u32 lv = 0;
    for (u32 i = 0; i < n; i++) {
        u8 st = rd_slots[i].stage;
        if (seen[st & 63])
            continue;
        seen[st & 63] = 1;
        u32 nm = 0;
        for (u32 j = i; j < n; j++)
            if (rd_slots[j].stage == st)
                mem[nm++] = (u8)j;
        u32 key = LEVEL_KEY + lv++;
        if (nm < 2)
            continue;
        rando_init(r->seed, F_EXITS, key);
        for (int t = 0; t < MAP_TRIES; t++) {
            for (u32 k = 0; k < nm; k++)
                arr[k] = mem[k];
            shuffle_u8(arr, (int)nm);
            int ok = 1;
            for (u32 k = 0; k < nm && ok; k++)
                ok = (rd_slots[arr[k]].usable & need[mem[k]]) == need[mem[k]];
            if (!ok)
                continue;
            for (u32 k = 0; k < nm; k++)
                perm[mem[k]] = arr[k];
            break;
        }
    }
}

static void level_map(const struct rando_run *r, u8 *link)
{
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    u8 perm[RD_SLOTS];
    level_perm(r, perm);
    for (u32 i = 0; i < RD_SLOTS; i++)
        link[i] = 0xFF;
    for (u32 a = 0; a < n; a++) {
        u32 b = rd_slots[a].vpair;
        if (b < n)
            link[perm[a]] = perm[b];
    }
}

/* the links Level exits uses in chapter index ci (exitshuffle.links): Vanilla the vanilla map, Per chapter
 * chapter_map, Fixed map rando_map, Same levels level_map */
void rando_links(const struct rando_run *r, u32 ci, u8 *link)
{
    if (r->opt[F_EXITS] == 1)
        chapter_map(r, ci, link);
    else if (r->opt[F_EXITS] == 3)
        level_map(r, link);
    else
        rando_map(r, link);
}

/* a story signal (signal = id << 3 | bank; banks 1-3 = save_state +0x18 / +0x58 / +0x98, bit id) as a gate wants it:
 * 0x80000 = on, else off */
static int gate_sig_ok(u32 v)
{
    u32 sg = v & 0x7FFFF, bank = sg & 7, id = sg >> 3;
    static const u16 base[4] = { 0, 0x18, 0x58, 0x98 };
    if (!bank || bank > 3 || id >= 0x200)
        return 1;
    int on = SAVE_STATE[base[bank] + id / 8] >> (id % 8) & 1;
    return on == !!(v & 0x80000);
}

/* the sewers can't be skipped (user 2026-12-02, SG1): vanilla Ch3 leaves Sewage's Bottom Point door open and lets
 * the route (in from Rokkaku-dai, through the switches) keep you from it. When the chapter's links let you into
 * Sewage by any door but its vanilla entrance (the one paired with Rokkaku-dai), or let you into the Bottom Point
 * from anywhere but its vanilla Sewage door, a link into the Bottom Point wants 0360's "switches done" story flag
 * 0xc29 (bank 1 id 389; with Main goals it comes with the goal). 1 = gated */
#define SEWER_CI 2   /* (Ch3) */
#define SEWER_SIG (0x80000u | 0xc29u)
static int sewer_gated(u32 ci, u32 q, const u8 *link)
{
    if (ci != SEWER_CI || q >= RD_SLOTS || rd_slots[q].stage != 23)
        return 0;
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    for (u32 a = 0; a < n; a++) {
        u32 b = link[a], va = rd_slots[a].vpair;
        if (b >= RD_SLOTS || !(rd_slots[a].usable >> ci & 1) || !(rd_slots[b].usable >> ci & 1))
            continue;
        if (rd_slots[a].stage == 21 && rd_slots[b].stage != 21
            && !(va < RD_SLOTS && rd_slots[va].stage == 20 && rd_slots[b].stage == 20)   /* (vanilla entrance <-> Rokkaku-dai) */
            && !(rd_slots[b].stage == 23 && b == va))   /* (the vanilla Bottom Point door <-> the Bottom Point) */
            return 1;
        if (rd_slots[a].stage == 23 && (rd_slots[b].stage != 21 || b != va))
            return 1;
    }
    return 0;
}

/* taking exit k of mission m: a door -> its partner's arrival in this chapter when the link is open (both usable
 * here) and its story gate (from this level to the partner's) lets you; else the vanilla push-back (user
 * 2026-11-27: not a reload): the record becomes a no-op this time (type 0: fn_53fb0 does nothing outside 251-257, the
 * mission goes on) and the zone's signal goes off, as the push-back's own output did, so its node 74's auto-skate
 * plays (no push-back: back to its own arrival). The next time, the vanilla type is back. The map: the seed's
 * (Level exits Random) or the vanilla one */
/* off the rail at a door (user 2026-12-03, SG2 STATE.TXT: seed 3c6ef362 Ch3, Sewage [25]'s send-back zone (its gate gone
 * since LE8c) entered on a rail: the bounce's auto-skate can't steer a grind, the rail carried the player ~270 past the
 * zone into the dead end, stuck grinding (grind 1, speed 0.76): "use the stick click + a bounce").
 * UR1 ✘ (injected A / stick click into the controller's action bits: never given, "UR" never showed): [V code] the grind
 * state 3's update fn_97cb0 runs its input part fn_982b0 (A → fn_9b190 jump off; stick click on a halfpipe → fn_992d0;
 * +0x105c += 1 there) only for one of fn_91380's results; the log's grind count stuck at 1 = it never ran after the
 * grind's first frame, so no press could be read. UR2: the game's own rail end (0x97da0: +0x1120 = 0, fn_9b190(9), "off
 * a rail" → state 2, the air) called on the player, from the controller update (hook 0xa8168, fn_a76e0, before the
 * skater's own update; recolour.py RANDO_HOOKS "action"), while the player is in state 3 (+0xe50) within UNRAIL_FRAMES
 * of a door taken (door_exit: a bounce or a link).
 * UR2 ~ (user 2026-12-03: "something did happen but it didn't fix it"; STATE: UR 127, st 2, x / speed garbage, y -1208):
 * thrown off, the rail took the player back the next frame (TP2's lesson: the grind holds you to the rail), 127 times,
 * until position / speed broke. UR3 ✘ (once + the portal shift to the bounce point: "spawned a copy of myself", STATE
 * UR 1 but st 3 on the rail again: the rail re-took the player).
 * UR4: once per door, the rail end and then UNRAIL_NORAIL frames with no rail for the player: the collision world's rail
 * query fn_18920 (every rail search's; arg 1 = the skater +0x1e0) finds nothing for the player while rd_norail is on
 * (hook 0x18920, recolour.py RANDO_HOOKS "norail"; Open Story's grind gate, ✔ OS11). No warp: the bounce's auto-skate
 * takes the player from there, or the player is free to skate back through the zone. ✔ UR4 (user 2026-12-03: "it threw me
 * off the rail, no side effects"). */
#define UNRAIL_FRAMES 180
#define UNRAIL_NORAIL 90
static u32 unrail_until, unrail_dbg, norail_until;
u32 rd_norail;   /* (read by the 0x18920 stub: on = no rail for the player) */

static void unrail_arm(void)
{
    unrail_until = rd_frame_no + UNRAIL_FRAMES;
}

/* a mission file is read (rando_mission): the door's rail end is over. UNRAIL_FRAMES also ran through the load (rd_frame_no counts
 * there), so after a quick one it was still armed on arrival: FRZ's only door [39] (0850 / 0950 sp 4, x 42.2) skates you in along
 * halfpipe rail 60 (x 42.25); thrown off it you drop into the channel under the platform, and the arrival's auto-skate (controller
 * mode 5: no pad, no timeout, ends only near its target) never gets there (player report 2026-12-20, seed 9ad01eb9, v0.9 Beta) */
void unrail_drop(void)
{
    unrail_until = rd_frame_no;
    rd_norail = 0;
}

void rando_action(u8 *ctrl)
{
    if (rd_norail && (int)(rd_frame_no - norail_until) >= 0)
        rd_norail = 0;
    if ((int)(rd_frame_no - unrail_until) >= 0)
        return;
    u8 *pl = game_object(0x2c);
    if (!pl || game_object(*(u32 *)(ctrl + 0x8d4)) != pl || *(u32 *)(pl + 0xe50) != 3)
        return;
    unrail_until = rd_frame_no;   /* (once per door) */
    rd_norail = 1;
    norail_until = rd_frame_no + UNRAIL_NORAIL;
    *(u32 *)(pl + 0x1120) = 0;
    ((void (__attribute__((thiscall)) *)(u8 *, u32))0x9b190)(pl, 9);
    unrail_dbg++;
}

/* the door holding story exit y in its chapter (exitshuffle.story_door): Same levels perm[v]. A story exit into a level
 * that isn't one of the chapter's (Ch7 Sewage -> FRZ 0750: FRZ is a level from Ch8) sits on the door the map links to
 * that level's door (user 2026-12-05, seed 36b39ce3 Fixed map: the FRZ mission started at a Sewage door linked
 * elsewhere, "players must find any FRZ entrance"): link[vpair v] when it's usable in the chapter; else door v */
static u32 story_door(const struct rando_run *r, const struct rd_story *y, const u8 *link)
{
    u32 v = y->v, vp = v < RD_SLOTS ? rd_slots[v].vpair : 0xFF;
    if (r->opt[F_EXITS] == 3) {
        u8 perm[RD_SLOTS];
        level_perm(r, perm);
        return perm[v];
    }
    if (vp < RD_SLOTS && !(rd_slots[vp].usable >> y->ci & 1)) {
        u32 h = link[vp];
        if (h < RD_SLOTS && rd_slots[h].usable >> y->ci & 1)
            return h;
    }
    return v;
}

/* a story exit into a level of its own chapter (Ch8 Garage -> 0812 on 0x1e1; Terminal is a Ch8 level), Level exits not
 * Vanilla (user 2026-12-05, FRZ2: "players must find any shibuya terminal door to start it"): every door whose link
 * leads into that level (the stage of v's vanilla partner) holds it, and the level's lock on the story signal wanted
 * off (Ch8: the Garage's 0x1e1-off gate) goes: the Garage may not link to Terminal at all */
static int story_any(const struct rando_run *r, const struct rd_story *y)
{
    u32 vp = y->v < RD_SLOTS ? rd_slots[y->v].vpair : 0xFF;
    return r->opt[F_EXITS] && vp < RD_SLOTS && rd_slots[vp].usable >> y->ci & 1;
}

/* door s holds story exit y in chapter index ci (links: rando_links of ci) */
static int story_holds(const struct rando_run *r, const struct rd_story *y, const u8 *link, u32 s)
{
    if (!story_any(r, y))
        return story_door(r, y, link) == s;
    u32 q = s < RD_SLOTS ? link[s] : 0xFF, vp = rd_slots[y->v].vpair;
    return q < RD_SLOTS && rd_slots[q].stage == rd_slots[vp].stage && rd_slots[q].usable >> y->ci & 1
        && rd_slots[s].usable >> y->ci & 1;
}

/* gate g dropped: a story_any story of its chapter wants its signal on, the gate wants it off */
static int story_unlocks(const struct rando_run *r, int g)
{
    for (int t = 0; t < RD_STORIES && rd_stories[t].ci != 0xFF; t++) {
        const struct rd_story *y = &rd_stories[t];
        if (y->ci != rd_gates[g].ci || !story_any(r, y))
            continue;
        for (u32 j = 0; j < rd_gates[g].n && j < 3; j++)
            if (rd_gates[g].sig[j] == (y->sig & 0x7FFFF))
                return 1;
    }
    return 0;
}

static void door_exit(u8 *obj, u8 *rec, u32 m, u32 k)
{
    u32 ci = MAP_NCH;
    for (u32 i = 0; i < MAP_NCH; i++)
        if (map_ch[i] == m / 100)
            ci = i;
    if (ci == MAP_NCH)
        return;
    for (int i = 0; i < RD_DOOR_EX && rd_door_ex[i].m != 0xFFFF; i++)
        if (rd_door_ex[i].m == m && rd_door_ex[i].k == k) {
            if (rd_door_ex[i].door == rd_tokyo.slot && ci == rd_tokyo.ci && !tokyo_open(&rando_cur))
                return;   /* (TL1: the Tokyo Line, as vanilla) */
            if (rd32le(rec) == 0)   /* (bounced the last time) */
                wr32le(rec, rd_door_ex[i].vt);
            if (rd32le(rec + 4) != rd_door_ex[i].vm || rd32le(rec + 8) != rd_door_ex[i].vsp)
                return;
            unrail_arm();
            u32 s = rd_door_ex[i].door, q = s;
            u8 link[RD_SLOTS];
            rando_links(&rando_cur, ci, link);
            for (int g = 0; g < RD_STORIES && rd_stories[g].ci != 0xFF; g++) {   /* (a story exit on this door: it follows the link) */
                const struct rd_story *y = &rd_stories[g];
                if (y->ci != ci)
                    continue;
                u32 h = story_any(&rando_cur, y) ? s : story_door(&rando_cur, y, link);
                if (story_holds(&rando_cur, y, link, s) && gate_sig_ok(y->sig)) {
                    wr32le(rec, y->type);
                    wr32le(rec + 4, y->m);
                    wr32le(rec + 8, y->sp);
                    rd_door_dbg = s << 8 | 0xFE;
                    if (obj && h != y->v && (rando_cur.opt[F_EXITS] != 3 || story_any(&rando_cur, y)) && s < RD_SLOTS) {   /* (a moved story entrance skates out, not back in) */
                        const float *o = rd_skate_out[s][ci];
                        if (o[0] != 0.0f || o[1] != 0.0f || o[2] != 0.0f) {
                            float *to = (float *)(obj + 0x98);
                            to[0] = o[0];
                            to[1] = o[1];
                            to[2] = o[2];
                        }
                    }
                    return;
                }
            }
            if (link[s] != 0xFF && slot_use(link[s], ci) && slot_use(s, ci))
                q = link[s];
            for (int g = 0; g < RD_GATES && rd_gates[g].ci != 0xFF && q != s; g++)
                if (rd_gates[g].ci == ci && !story_unlocks(&rando_cur, g) && (rd_gates[g].from == 0xFF || rd_gates[g].from == rd_slots[s].stage)
                    && (rd_gates[g].to == 0xFF || rd_gates[g].to == rd_slots[q].stage))
                    for (u32 j = 0; j < rd_gates[g].n && j < 3; j++)
                        if (!gate_sig_ok(rd_gates[g].sig[j]))
                            q = s;
            if (q != s && sewer_gated(ci, q, link) && !gate_sig_ok(SEWER_SIG))
                q = s;
            rd_door_dbg = s << 8 | q;
            if (q == s && rd_door_ex[i].push) {
                u32 off = rd_door_ex[i].sig & 0x7FFFF;   /* (without 0x80000: off) */
                const float *b = rd_bounce[s < RD_SLOTS ? s : 0][ci];
                wr32le(rec, 0);
                SIGNALS_APPLY(SAVE_STATE, &off, 1);
                if (obj && (b[0] != 0.0f || b[1] != 0.0f || b[2] != 0.0f)) {   /* (the auto-skate goes back in, not out) */
                    float *to = (float *)(obj + 0x98);
                    to[0] = b[0];
                    to[1] = b[1];
                    to[2] = b[2];
                }
                return;
            }
            if (rd_slots[q].arr_m[ci] == 0xFFFF)
                return;
            if (obj && s < RD_SLOTS) {   /* (skate out, not back in) */
                const float *o = rd_skate_out[s][ci];
                if (o[0] != 0.0f || o[1] != 0.0f || o[2] != 0.0f) {
                    float *to = (float *)(obj + 0x98);
                    to[0] = o[0];
                    to[1] = o[1];
                    to[2] = o[2];
                }
            }
            wr32le(rec + 4, rd_slots[q].arr_m[ci]);
            wr32le(rec + 8, rd_slots[q].arr_sp[ci]);
            return;
        }
}

/* the doors' guide arrows (user 2026-11-27: "make the arrows match"; rd_guides: (file, slot, offset of the guide
 * area's kind, header +196 record +156)): with Level exits Random, the arrow names the level its door's link leads to
 * when the link is open in this chapter (map_kind: GUIDE_KIND), else no arrow (23). Fixed map / Same levels (one map, user
 * 2026-11-30, LE7: "make all doors say their destination even if they bounce you"): a door with a link names it in every
 * chapter, open yet or not; only a door without a link shows no entry (23). Per chapter: as before (its links change) */
#define RD_GUIDES 1024
struct rd_guide { u16 m; u8 slot, pad; u32 off; } rd_guides[RD_GUIDES] = { { 0xFFFF, 0, 0, 0 } };
u8 rd_guide_kind[64] = { 23 };   /* (a stage's label; 23 none) */
/* A door's own arrow label, 0xFF = its level's (exitshuffle.slot_kinds; v0.8, user 2026-12-06: Rokkaku-dai's sewer
 * doorway -> kind 16 = "Rokkaku-dai Heights (sewer-side)", sprnorm.SEWER_SIDE; the pause map's 12 + 16 too, model 206). */
u8 rd_slot_kind[RD_SLOTS] = { 0xFF };

static void mission_guides(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_EXITS])
        return;
    u32 ci = MAP_NCH;
    for (u32 i = 0; i < MAP_NCH; i++)
        if (map_ch[i] == m / 100)
            ci = i;
    if (ci == MAP_NCH)
        return;
    u8 link[RD_SLOTS];
    int got = 0;
    for (int i = 0; i < RD_GUIDES && rd_guides[i].m != 0xFFFF; i++) {
        if (rd_guides[i].m != m)
            continue;
        if (!got) {
            rando_links(r, ci, link);
            got = 1;
        }
        u32 s = rd_guides[i].slot, q = link[s], kind = 23;
        if (q != 0xFF && (r->opt[F_EXITS] >= 2 || (rd_slots[s].usable & rd_slots[q].usable) >> ci & 1))
            kind = rd_guide_kind[rd_slots[q].stage & 63];
        if (kind != 23 && rd_slot_kind[q] != 0xFF)
            kind = rd_slot_kind[q];
        for (int g = 0; kind == 23 && s < RD_SLOTS && g < RD_STORIES && rd_stories[g].ci != 0xFF; g++) {
            /* (a door holding a story exit into a level outside its chapter names that level, as door_exit sends it
             * there: Ch7 Sewage [26] -> FRZ in Per chapter showed no entry and no map name, user 2026-12-20) */
            const struct rd_story *y = &rd_stories[g];
            u32 vp = y->v < RD_SLOTS ? rd_slots[y->v].vpair : 0xFF;
            if (y->ci != ci || vp >= RD_SLOTS || story_any(r, y) || story_door(r, y, link) != s)
                continue;
            kind = rd_guide_kind[rd_slots[vp].stage & 63];
            if (kind != 23 && rd_slot_kind[vp] != 0xFF)
                kind = rd_slot_kind[vp];
        }
        if (rd_guides[i].pad)   /* (a pause-map label: kind 12 + the arrow's, none = 0: exitshuffle.gate_point_sites) */
            kind = kind == 23 ? 0 : 12 + kind;
        wr32le(d + rd_guides[i].off, kind);
    }
}

/* Same levels: where a story exit moved (rd_stories), its doors' auto-skates follow (rd_skates; mirror skates_apply) */
static void mission_skates(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_EXITS])
        return;
    u8 perm[RD_SLOTS];
    int got = 0;
    for (int i = 0; i < RD_SKATES && rd_skates[i].m != 0xFFFF; i++) {
        if (rd_skates[i].m != m)
            continue;
        if (rd_skates[i].v == 0xFF && rd_skates[i].h == 0xFF) {   /* (the doorway gates go: any mode but Vanilla) */
            wr32le(d + rd_skates[i].off, rd_skates[i].val);
            continue;
        }
        if (r->opt[F_EXITS] != 3)
            continue;
        if (!got) {
            level_perm(r, perm);
            got = 1;
        }
        if (perm[rd_skates[i].v] == rd_skates[i].h)
            wr32le(d + rd_skates[i].off, rd_skates[i].val);
    }
}

u32 rando_exit(u8 *obj, u32 k)
{
    if (rando_cur.active && rd_lesson)
        return lesson_exit(obj, k);
    if (!rando_cur.active)
        return k;
    u8 *ms = *(u8 **)(obj + 0x1040);
    u8 *recs = ms ? *(u8 **)(ms + 0x194) : 0;
    u32 m = cur_mission();
    if (!recs || k >= *(u32 *)(ms + 0x198))
        return k;
    if (m == 890 && k == 0)   /* (IGT Timer: Zero Beat's final fight won (0890's only exit 0: end 230 on the win) = the run's end; igt_final stopped it already at the boss's defeat) */
        rando_cur.igt |= 0x80000000u;
    u8 *rec = recs + 68 * k;
    door_exit(obj, rec, m, k);   /* (Vanilla too: the doors the build opened bring you back)*/
    if (rd_fb_bench && fb_var == FBV_PARK && rd_fb_park[0] && m != rd_fb_park[0] && rd32le(rec + 4) == 812) {   /* (the fight bench: the Zero Beat fight in Raden Park) */
        wr32le(rec + 4, rd_fb_park[0]);
        wr32le(rec + 8, 0);
        return k;
    }
    if (!(rando_cur.opt[F_TAGB] || rando_cur.opt[F_FLAGB] || rando_cur.opt[F_DBALL] || rando_cur.opt[F_RACES]))
        return k;
    for (int i = 0; i < RD_TAGB && rd_tagb[i].battle != 0xFFFF; i++)   /* a tag / flag battle's entrance (251, battle) -> the seed's level's file */
        if (rando_cur.opt[rd_tagb[i].feat] && rd_tagb[i].from == m && rd_tagb[i].exit == k && (rd32le(rec + 4) % 100 == rd_tagb[i].battle % 100
                                                                 || gang_key(rd32le(rec + 4), 0xFF) == rd_tagb[i].battle)) {
            wr32le(rec + 4, rando_tagb_file(&rando_cur, i));
            return k;
        }
    return k;
}
