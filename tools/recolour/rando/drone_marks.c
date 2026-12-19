/* Test only: marks on the ground (drones, traces, fire). A part of rando.c, which includes them all in order (one unit). */

/* Drone marks (Debugging Settings, spec "drone_marks", user: the Terror Drone's footprint with its legs, seen in game):
 * the build gives every mission 8 kind-12 entries (4 waypoints each), a group of them (count 0) spawned at load and a
 * spare load list (rd_drones; rando_ingame.py drone_prep). At load, the drone marks of this mission make up to 8
 * drones (user: the paths too): Back + A starts a drone, each Back + X after it (or the first, or past 4) adds a
 * waypoint, up to 4. A drone's 4 waypoints cycle its points (1: all on it, it stands there; within 20 of its point it
 * takes the next), the group's count = the drones, the load list copied to the spare one + the drone's files
 * (fights.KIND_FILES[12]).
 * Trace marks (Debugging Settings, spec "trace_marks", user: Noise Tanks along a grind or a jump's arc): LT + Right
 * starts a trace, then a mark each TRACE_STEP moved (the player's spot, its height too) until LT + Right again (or
 * another mission, or the marks full); LT + Left drops the last trace. At load the mission's trace marks are Noise
 * Tanks (the same row's kind-15 entry, RD_MARKS records, save base TRACE_BASE: bits from 1024 up are never saved or
 * tested, tank_bit_set / tank_bit_test 0x3a550 / 0x3a580, so they come back every load and leave the save alone).
 * Fire marks (Debugging Settings, spec "fire_marks", user: the Fire boss's spawn and moves, seen in game): LT + Up a
 * route node, LT + Down a point of the last node (up to 4). The Fire (kind 10, enemies.md) drives along its records
 * (a ring) towards the node with points nearest the player (fn_d8440), there visits the node's points (fn_d9500): at
 * load the mission's nodes become the records (1 2 3, she walks there and back; the last one's distance is huge), each
 * the distance to the next and its points (none marked: the node itself); she starts at the first node */
#define RD_MARKS 128
static struct { u16 m; short x, y, z, a; u8 drone, trace, fire; } rd_marks[RD_MARKS];   /* (Position marks, below; drone: made with Drone marks On, 2: Back + A, a new drone; trace: 1 a trace's mark, 2 its first; fire: 1 a point, 2 a node) */
static int rd_mark_n, rd_mark_show, rd_tracing;
extern u32 rd_drone_marks, rd_trace_marks, rd_fire_marks;
#define RD_DRONES 1000
#define DRONES 8
#define TRACE_STEP 40
#define TRACE_BASE 2000
#define FIRE_NODES 16
#define FIRE_HOP 200   /* (user, DRONE_TOOL4: hops work to ~220, she sees the player well to 200) */
struct rd_drone { u16 mission, group; u32 entry, room, room_n; u16 tgroup, tentry, fgroup, fentry; u32 fpoints; } rd_drones[RD_DRONES] = { { 0xFFFF, 0, 0, 0, 0, 0, 0, 0, 0, 0 } };
static const u8 fire_files[3] = { 10, 18, 18 };   /* (Barricad 17 out: never fetched, KIND_FILES audit 2026-11-30; a repeat is skipped by has_load) */

static float rd_sqrt(float v)
{
    float r;
    __asm__("fsqrt" : "=t"(r) : "0"(v));
    return r;
}

/* the Fire node (0-based, in its mission) and point (0: the node) of fire mark k */
static int fire_of(int k, int *pt)
{
    int fn = -1, p = 0;
    for (int i = 0; i <= k; i++) {
        if (!rd_marks[i].fire || rd_marks[i].m != rd_marks[k].m)
            continue;
        if (fn < 0 || rd_marks[i].fire == 2)
            fn++, p = 0;
        else
            p++;
    }
    if (pt)
        *pt = p;
    return fn;
}
static const u8 drone_files[4] = { 12, 18, 12, 18 };   /* (Hayashi 1 and Barricad 17 out: never fetched, KIND_FILES audit 2026-11-30; repeats skipped by has_load) */

/* the trace (0-based, in its mission) and point of trace mark k */
static int trace_of(int k, int *pt)
{
    int tn = -1, p = 0;
    for (int i = 0; i <= k; i++) {
        if (!rd_marks[i].trace || rd_marks[i].m != rd_marks[k].m)
            continue;
        if (tn < 0 || rd_marks[i].trace == 2)
            tn++, p = 0;
        p++;
    }
    if (pt)
        *pt = p;
    return tn;
}

/* the drone (0-based, in its mission) and waypoint of drone mark k */
static int drone_of(int k, int *pt)
{
    int dn = -1, p = 0;
    for (int i = 0; i <= k; i++) {
        if (!rd_marks[i].drone || rd_marks[i].m != rd_marks[k].m)
            continue;
        if (dn < 0 || rd_marks[i].drone == 2 || p == 4)
            dn++, p = 0;
        p++;
    }
    if (pt)
        *pt = p;
    return dn;
}

static void mission_drones(u8 *d, u32 m)
{
    const struct rd_drone *e = 0;
    for (int i = 0; i < RD_DRONES && rd_drones[i].mission != 0xFFFF; i++)
        if (rd_drones[i].mission == m)
            e = &rd_drones[i];
    if (!e || (!rd_drone_marks && !rd_trace_marks && !rd_fire_marks) || e->group >= rd32le(d + 96) ||
        e->tgroup >= rd32le(d + 96) || e->fgroup >= rd32le(d + 96))
        return;
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4), n = 0, nt = 0, nf = 0;
    if (cnt + 8 > e->room_n)
        return;
    if (rd_fire_marks) {   /* (24-byte records: x y z, the distance to the next, n points, their offset) */
        u8 *en = d + rd32le(d + 76) + 20 * e->fentry;
        if (rd32le(en) != 10)
            return;
        int node[FIRE_NODES], fp[FIRE_NODES][4], nfp[FIRE_NODES] = { 0 };
        for (int k = 0; k < rd_mark_n; k++) {
            int pt, fn;
            if (!rd_marks[k].fire || rd_marks[k].m != m || (fn = fire_of(k, &pt)) >= FIRE_NODES)
                continue;
            if (!pt)
                node[fn] = k;
            else if (pt <= 4)
                fp[fn][pt - 1] = k;
            if (pt && pt <= 4)
                nfp[fn] = pt;
            if ((u32)fn + 1 > nf)
                nf = (u32)fn + 1;
        }
        u32 recs = nf;   /* (no duplicates and a huge last distance: fn_d8440's step doesn't wrap, enemies.md) */
        for (u32 i = 0; i < nf; i++)   /* (the node's points; none: the node itself) */
            for (int j = 0; j < (nfp[i] ? nfp[i] : 1); j++)
                for (int c = 0; c < 3; c++) {
                    union { float f; u32 u; } v;
                    v.f = (float)(&rd_marks[nfp[i] ? fp[i][j] : node[i]].x)[c];
                    wr32le(d + e->fpoints + 48 * i + 12 * j + 4 * c, v.u);
                }
        for (u32 r = 0; r < recs; r++) {
            u32 i = r, i2 = r + 1 < recs ? r + 1 : 0;
            u8 *o = d + rd32le(en + 16) + 24 * r;
            float dd = 0;
            for (int c = 0; c < 3; c++) {
                union { float f; u32 u; } v;
                v.f = (float)(&rd_marks[node[i]].x)[c];
                wr32le(o + 4 * c, v.u);
                float t = v.f - (float)(&rd_marks[node[i2]].x)[c];
                dd += t * t;
            }
            union { float f; u32 u; } v;
            v.f = r + 1 < recs ? rd_sqrt(dd) : 1000000.0f;
            wr32le(o + 12, v.u);
            wr32le(o + 16, nfp[i] ? (u32)nfp[i] : 1);
            wr32le(o + 20, e->fpoints + 48 * i);
        }
        wr32le(en + 12, recs);
        if (nf)
            wr32le(d + rd32le(d + 92) + 8 * e->fgroup + 4, 1);
    }
    if (rd_trace_marks) {   /* (the Noise Tanks: 28-byte records x y z, rotation x y z, flags) */
        u8 *en = d + rd32le(d + 76) + 20 * e->tentry;
        if (rd32le(en) != 15)
            return;
        for (int k = 0; k < rd_mark_n; k++) {
            if (!rd_marks[k].trace || rd_marks[k].m != m)
                continue;
            u8 *r = d + rd32le(en + 16) + 28 * nt;
            for (int c = 0; c < 3; c++) {
                union { float f; u32 u; } v;
                v.f = (float)(&rd_marks[k].x)[c];
                wr32le(r + 4 * c, v.u);
            }
            wr32le(r + 12, 0);
            wr32le(r + 16, (u32)(rd_marks[k].a * 65536 / 360));
            wr32le(r + 20, 0);
            wr32le(r + 24, nt ? 0 : TRACE_BASE * 10);
            nt++;
        }
        wr32le(en + 12, nt);
        if (nt)
            wr32le(d + rd32le(d + 92) + 8 * e->tgroup + 4, 1);
    }
    int pts[DRONES][4], np[DRONES] = { 0 };
    for (int k = 0; k < rd_mark_n && rd_drone_marks; k++) {
        int dn;
        if (!rd_marks[k].drone || rd_marks[k].m != m || (dn = drone_of(k, 0)) >= DRONES)
            continue;
        pts[dn][np[dn]++] = k;
        if ((u32)dn + 1 > n)
            n = (u32)dn + 1;
    }
    for (u32 i = 0; i < n; i++) {
        u8 *en = d + rd32le(d + 76) + 20 * (e->entry + i);
        if (rd32le(en) != 12 || rd32le(en + 12) != 4)
            return;
        for (int j = 0; j < 4; j++) {
            int k = pts[i][j % np[i]];
            for (int c = 0; c < 3; c++) {
                union { float f; u32 u; } v;
                v.f = (float)(&rd_marks[k].x)[c];
                wr32le(d + rd32le(en + 16) + 12 * j + 4 * c, v.u);
            }
        }
    }
    if (!n && !nt && !nf)
        return;
    if (n)
        wr32le(d + rd32le(d + 92) + 8 * e->group + 4, n);
    for (u32 i = 0; i < 32 * cnt; i++)
        d[e->room + i] = d[lo + i];
    wr32le(d + LOAD_DIR, e->room);
    for (int f = 0; f < 8; f++) {
        u32 file = f < 4 ? drone_files[f] : f == 4 ? 15 : fire_files[f - 5];
        if (!(f < 4 ? n : f == 4 ? nt : nf) || has_load(d, 5, file))
            continue;
        u8 *at = d + e->room + 32 * cnt;
        for (int b = 0; b < 32; b++)
            at[b] = d[e->room + b];
        wr32le(at, 5);
        wr32le(at + 4, file);
        wr32le(at + 12, 0);
        wr32le(at + 20, 0);
        wr32le(d + LOAD_DIR + 4, ++cnt);
    }
}
