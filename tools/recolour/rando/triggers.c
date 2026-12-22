/* TRIGGER.TXT: triggers the player went through without the game counting it (every debug build; user 2026-12-22, after report
 * of an extra lap: "something similar if a player ever phases an entrance trigger, as well as that happening during deathball
 * or any race, flag battle"; testruns.md "A missed gate costs a whole lap"). Read only: nothing here changes the game.
 *
 * Each frame has two legs: "tested" (the movement the game tests: the mover's segment, start +0, end +0x20) and "gap" (the
 * last segment's end -> this one's start: movement no test sees; normally none). The player's position is one step AHEAD of
 * the segment (TG1's log, 2026-12-22: position(t) = end(t + 1), end(t) = start(t + 1)), so it is only written, never tested.
 * A leg that passes a trigger inside its quad must be counted within TG_WAIT frames, else it is a miss:
 *   tested = the game's own test failed on a movement that does cross (its approximate maths); gap = no test saw it.
 * Watched: every event zone (zone_manager 0x1fb804: level entrances and the rest), the lap gate the counter waits for
 * (lap_manager 0x1fb8e8: story races, Jet Dash, the Death Ball's laps), the next Jet Flag flag (object 0x19b5: flag battles).
 * A lap gate also reports a "skip": a gate ahead was passed while the counter still waits, however that happened.
 * Appended to T:\TRIGGER.TXT when the mission changes, on pause and with STATE.TXT, never in the middle of play. */
#define TG_WAIT 3
#define TG_RECS 6
#define TG_PEND 4
#define TG_HIST 5
#define TG_MAX_FILE 60000u
#define TGU(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define TGP(p, o) ((u8 *)(unsigned long)TGU(p, o))
#define TGF(p, o) ((float *)((u8 *)(p) + (o)))

struct tg_frame { u32 no; float a[3], e[3], p[3]; int spd; u32 st, grind, boost; };   /* (one frame's movement) */
struct tg_rec {
    u32 mission, no;
    u8 kind, why;   /* (kind: 0 zone, 1 gate, 2 flag; why: 0 gap, 1 tested, 3 a later gate passed, 4 passed close, 5 skipped after a warp) */
    int idx, n, lap;
    float at[3], ref[3];   /* (where it was crossed / the player; the trigger's first corner, the flag) */
    int u, v;   /* (the crossing in the quad, percent of its width and height: 0-100 = inside) */
    struct tg_frame f[TG_HIST];
};
struct tg_pend { u8 *tri; u32 wait; struct tg_rec r; };
struct tg_lap { int lap, next; };

static struct tg_frame tg_f[TG_HIST];   /* ([0] = now) */
static struct tg_rec tg_recs[TG_RECS], tg_near;
static struct tg_pend tg_pend[TG_PEND];
static struct tg_lap tg_laps[5];
static u32 tg_rec_n, tg_lost, tg_seen, tg_mission, tg_gates, tg_dirty, tg_lap_no[6], tg_lap_n, tg_start, tg_skip_said, tg_near_ok, tg_warp, tg_run;
static int tg_next = -1, tg_flag = -1, tg_movers, tg_run_at;
static float tg_flag_d;
static u32 tg_flag_said;
static char tg_buf[9216];

static float tg_dot(const float *a, const float *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static void tg_copy(float *d, const float *s) { d[0] = s[0]; d[1] = s[1]; d[2] = s[2]; }
static float tg_dist2(const float *a, const float *b)
{
    float d[3] = { a[0] - b[0], a[1] - b[1], a[2] - b[2] };
    return tg_dot(d, d);
}

/* x inside the triangle p0 p1 p2 of normal n (the sides' signs) */
static int tg_in(const float *x, const float *p0, const float *p1, const float *p2, const float *n)
{
    const float *q[4] = { p0, p1, p2, p0 };
    for (int i = 0; i < 3; i++) {
        float e[3], w[3];
        for (int k = 0; k < 3; k++) {
            e[k] = q[i + 1][k] - q[i][k];
            w[k] = x[k] - q[i][k];
        }
        float s = (e[1] * w[2] - e[2] * w[1]) * n[0] + (e[2] * w[0] - e[0] * w[2]) * n[1] + (e[0] * w[1] - e[1] * w[0]) * n[2];
        if (s < 0)
            return 0;
    }
    return 1;
}

/* the leg a -> b against the two triangles at t (zone or gate record: +0 corner 0, +0xc plane distance, +0x10 normal, +0x20 /
 * +0x24 the other corners; the second at +0x30). 0 = its plane isn't passed front to back, 1 = passed inside, 2 = outside */
static int tg_cross(u8 *t, const float *a, const float *b, float *at, int *u, int *v)
{
    int res = 0;
    for (int k = 0; k < 2; k++, t += 0x30) {
        const float *c0 = TGF(t, 0), *n = TGF(t, 0x10), *c1 = (float *)TGP(t, 0x20), *c2 = (float *)TGP(t, 0x24);
        if (!c1 || !c2)
            return 0;
        float d = *TGF(t, 0xc), sa = tg_dot(a, n) - d, sb = tg_dot(b, n) - d;
        if (!(sa > 0 && sb <= 0))
            continue;
        float x[3], s = sa / (sa - sb);
        for (int i = 0; i < 3; i++)
            x[i] = a[i] + (b[i] - a[i]) * s;
        int in = tg_in(x, c0, c1, c2, n);
        if (!res || in) {
            /* the quad: corners c0, c3 = the first's c1; c1 = the second's c2 */
            const float *hi = (float *)TGP(t - 0x30 * k, 0x20), *side = (float *)TGP(t - 0x30 * k, 0x30 + 0x24);
            float ex[3], ey[3], w[3];
            for (int i = 0; i < 3; i++) {
                ex[i] = side[i] - c0[i];
                ey[i] = hi[i] - c0[i];
                w[i] = x[i] - c0[i];
            }
            float lx = tg_dot(ex, ex), ly = tg_dot(ey, ey);
            float pu = lx > 0 ? tg_dot(w, ex) / lx * 100.0f : 0, pv = ly > 0 ? tg_dot(w, ey) / ly * 100.0f : 0;
            *u = pu > 9999.0f ? 9999 : pu < -9999.0f ? -9999 : (int)pu;
            *v = pv > 9999.0f ? 9999 : pv < -9999.0f ? -9999 : (int)pv;
            tg_copy(at, x);
            res = in ? 1 : 2;
        }
        if (in)
            break;
    }
    return res;
}

/* this frame's legs against a trigger: tg_cross's best answer, *leg = which one */
static int tg_legs(u8 *t, struct tg_rec *r, int *leg)
{
    const float *q[3] = { tg_f[1].e, tg_f[0].a, tg_f[0].e };
    int res = 0;
    for (int i = 0; i < 2; i++) {
        float at[3];
        int u, v, c = tg_cross(t, q[i], q[i + 1], at, &u, &v);
        if (c && (!res || c == 1)) {
            res = c;
            *leg = i;
            tg_copy(r->at, at);
            r->u = u;
            r->v = v;
            if (c == 1)
                break;
        }
    }
    return res;
}

static void tg_fill(struct tg_rec *r, int kind, int why, int idx, int n, int lap, const float *ref)
{
    r->mission = cur_mission();
    r->no = tg_f[0].no;
    r->kind = (u8)kind;
    r->why = (u8)why;
    r->idx = idx;
    r->n = n;
    r->lap = lap;
    tg_copy(r->ref, ref);
}

static void tg_add(const struct tg_rec *r)
{
    tg_dirty = 1;
    if (tg_rec_n >= TG_RECS) {   /* (full until the next write: the first ones are kept) */
        tg_lost++;
        return;
    }
    tg_recs[tg_rec_n] = *r;
    for (int i = 0; i < TG_HIST; i++)
        tg_recs[tg_rec_n].f[i] = tg_f[i];
    tg_rec_n++;
}

static void tg_wait_for(u8 *tri, const struct tg_rec *r)
{
    for (int i = 0; i < TG_PEND; i++)
        if (!tg_pend[i].tri) {
            tg_pend[i].tri = tri;
            tg_pend[i].wait = TG_WAIT;
            tg_pend[i].r = *r;
            return;
        }
}

static void tg_zones(void)
{
    struct tg_rec r;
    int leg = 0, idx = 0;
    for (int i = 0; i < TG_PEND; i++)
        tg_pend[i].wait |= tg_pend[i].tri && tg_pend[i].r.kind == 0 ? 0x80000000u : 0;   /* (not in the list any more = drop) */
    for (u8 *z = TGP(0x1fb804ul, 4); z && idx < 64; z = TGP(z, 0x64), idx++) {
        int waiting = 0;
        for (int i = 0; i < TG_PEND; i++) {
            struct tg_pend *q = &tg_pend[i];
            if (q->tri != z || q->r.kind)
                continue;
            q->wait &= 0x7fffffffu;
            waiting = 1;
            if (TGU(z, 0x6c))   /* (its hit count: counted) */
                q->tri = 0;
            else if (!--q->wait) {
                tg_add(&q->r);
                q->tri = 0;
            }
        }
        if (!waiting && !TGU(z, 0x6c) && tg_legs(z, &r, &leg) == 1) {
            tg_fill(&r, 0, leg, idx, 0, 0, TGF(z, 0));
            tg_wait_for(z, &r);
        }
    }
    for (int i = 0; i < TG_PEND; i++)
        if (tg_pend[i].wait & 0x80000000u) {
            tg_pend[i].tri = 0;
            tg_pend[i].wait = 0;
        }
}

static void tg_gate(u8 *body)
{
    u8 *lap = TGP(body, 0x101c), *l = TGP(0x1fb8e8ul, 4);
    while (l && !TGU(l, 8))
        l = TGP(l, 0x10);
    if (!lap || !l || !TGU(lap, 0x40) || !TGU(l, 4)) {
        tg_next = -1;
        return;
    }
    u8 *rec = TGP(l, 0);
    int n = (int)TGU(l, 4), next = (int)TGU(lap, 0x44), laps = (int)TGU(lap, 0x4c), leg = 0;
    if (next < 0 || next >= n)
        return;
    if (!tg_gates)
        tg_start = tg_f[0].no;
    tg_gates = (u32)n;
    if (next != tg_next || laps != tg_laps[0].lap) {   /* (the counter moved) */
        if (tg_next >= 0 && laps > tg_laps[0].lap && tg_lap_n < 6)
            tg_lap_no[tg_lap_n++] = tg_f[0].no - tg_start;
        tg_next = next;
        tg_near_ok = tg_skip_said = tg_warp = tg_run = 0;
    }
    /* every racer's counter (the first = this player's), for the race's line */
    tg_laps[0].lap = laps;
    tg_laps[0].next = next;
    tg_movers = 1;
    for (u8 *m = TGP(0x1fb8e8ul, 0xc); m && tg_movers < 5; m = TGP(m, 0x54))
        if (m != lap) {
            tg_laps[tg_movers].lap = (int)TGU(m, 0x4c);
            tg_laps[tg_movers++].next = (int)TGU(m, 0x44);
        }
    struct tg_rec r;
    int c = tg_legs(rec + 0x6c * next, &r, &leg);
    if (c == 1 || (c == 2 && r.u > -100 && r.u < 200 && r.v > -100 && r.v < 200)) {   /* (beside it, not its plane far away; the last time the waiting gate's plane was passed, inside or not: told once the counter is seen stuck) */
        tg_fill(&r, 1, c == 1 ? leg : 3, next, n, laps, TGF(rec + 0x6c * next, 0x60));
        for (int i = 0; i < TG_HIST; i++)
            r.f[i] = tg_f[i];
        tg_near = r;
        tg_near_ok = 1;
    }
    if (tg_skip_said || n < 8)
        return;
    /* a gate ahead passed: the counter gets TG_WAIT frames to move, then it is stuck. 12 ahead (40 once the waiting gate was
     * passed beside, or the game moved the player); further ones can lie across another part of the course, so there 4 in a row
     * (TG1: a long way out of bounds, back in more than 12 gates later, was not told) */
    for (int k = 1; k < n - 3; k++) {
        int g = (next + k) % n;
        if (tg_legs(rec + 0x6c * g, &r, &leg) != 1)
            continue;
        if (k <= (tg_warp || tg_near_ok ? 40 : 12) && k < n / 2) {
            tg_skip_said = 0x100 + TG_WAIT;
            break;
        }
        if (!tg_run || g != (tg_run_at + 1) % n) {
            if (tg_run && g == tg_run_at)
                continue;
            tg_run = 0;
        }
        tg_run_at = g;
        if (++tg_run >= 4) {
            tg_skip_said = 0x100 + TG_WAIT;
            break;
        }
    }
}

/* (the frames after a gate ahead was passed; the counter moving clears tg_skip_said) */
static void tg_gate_stuck(void)
{
    if (tg_skip_said <= 0x100)
        return;
    if (--tg_skip_said > 0x100)
        return;
    tg_skip_said = 1;
    struct tg_rec r = tg_near;
    if (!tg_near_ok) {   /* (its plane was never passed: a jump ahead, a reset) */
        tg_fill(&r, 1, 3, tg_next, (int)tg_gates, tg_laps[0].lap, tg_f[0].p);
        tg_copy(r.at, tg_f[0].p);
        r.u = r.v = -9999;
    }
    if (tg_warp)
        r.why = 5;
    u32 at = tg_rec_n;
    tg_add(&r);
    if (tg_near_ok && at < TG_RECS)   /* (the frames around the gate itself, not these) */
        for (int i = 0; i < TG_HIST; i++)
            tg_recs[at].f[i] = tg_near.f[i];
}

static void tg_flags(void)
{
    u8 *fl = game_object(0x19b5);
    if (!fl || !TGP(fl, 0x50) || TGU(fl, 0x44) >= TGU(fl, 0x48)) {
        tg_flag = -1;
        return;
    }
    int i = (int)TGU(fl, 0x44);
    float *at = TGF(TGP(fl, 0x50), 0x5c * i), d = tg_dist2(at, tg_f[0].p);
    static struct tg_rec tg_close;
    if (i != tg_flag) {
        tg_flag = i;
        tg_flag_d = 1e9f;
        tg_flag_said = 0;
    }
    if (d < tg_flag_d) {
        tg_flag_d = d;
        tg_fill(&tg_close, 2, 4, i, (int)TGU(fl, 0x48), 0, at);
        tg_copy(tg_close.at, tg_f[0].p);
        tg_close.u = tg_close.v = 0;
    }
    if (!tg_flag_said && tg_flag_d < 10.0f * 10.0f && d > 40.0f * 40.0f) {   /* (touch range: a ball of 5 against balls of 4) */
        tg_flag_said = 1;
        tg_add(&tg_close);
    }
}

/* ---- the file ---- */
static char *tg_vec(char *o, const float *v, int hex)
{
    for (int i = 0; i < 3; i++)
        o = hex ? put_hex8(put(o, " "), *(u32 *)&v[i]) : put_num(put(o, " "), (int)v[i]);
    return o;
}

static char *tg_cpu(char *o)   /* (the approximate maths of this machine: exact = 3eaaaaab 3f3504f3) */
{
    u32 v[2] = { 0x40400000u, 0x40000000u }, keep[4];   /* (3.0, 2.0) */
    __asm__ volatile ("movups %%xmm0, %0\n\trcpss %1, %%xmm0\n\tmovss %%xmm0, %1\n\trsqrtss %2, %%xmm0\n\tmovss %%xmm0, %2\n\tmovups %0, %%xmm0"
                      : "+m" (keep), "+m" (v[0]), "+m" (v[1]));
    o = put_hex8(put(o, "cpu 1/3 "), v[0]);
    o = put_hex8(put(o, " 1/sqrt2 "), v[1]);
    return put(o, v[0] == 0x3eaaaaabu ? " (exact)\r\n" : " (approximate)\r\n");
}

static char *tg_write_rec(char *o, const struct tg_rec *r)
{
    static const char *const kind[3] = { "zone", "gate", "flag" };
    static const char *const why[6] = { "MISSED, movement no test saw", "MISSED, the game's test failed",
                                        "?", "SKIPPED, not passed inside", "NOT TAKEN, passed close",
                                        "SKIPPED, the game moved the player (a reset)" };
    o = put_num(put(o, "\r\n"), (int)r->mission);
    o = put_num(put(o, " frame "), (int)r->no);
    o = put_num(put(put(put(o, " "), kind[r->kind]), " "), r->idx);
    if (r->kind) {
        o = put_num(put(o, "/"), r->n);
        if (r->kind == 1)
            o = put_num(put(o, " lap "), r->lap);
    }
    o = put(put(o, ": "), why[r->why]);
    o = tg_vec(put(o, "\r\n at"), r->at, 0);
    o = tg_vec(put(o, r->kind == 1 ? " gate point" : r->kind ? " flag" : " corner"), r->ref, 0);
    if (r->kind != 2 && r->u != -9999) {
        o = put_num(put(o, " width% "), r->u);
        o = put_num(put(o, " height% "), r->v);
    } else if (r->kind == 1) {
        o = put(o, " (its plane never passed)");
    }
    for (int i = TG_HIST - 1; i >= 0; i--) {   /* (oldest first; tested start, end, then the position, exact bits: tools can replay them) */
        const struct tg_frame *f = &r->f[i];
        o = put_num(put(o, "\r\n f "), (int)f->no);
        o = tg_vec(o, f->a, 1);
        o = tg_vec(put(o, " |"), f->e, 1);
        o = tg_vec(put(o, " |"), f->p, 1);
        o = put_num(put(o, " spd100 "), f->spd);
        o = put_num(put(o, " st "), (int)f->st);
        o = put_num(put(o, " grind "), (int)f->grind);
        o = put_num(put(o, " boost "), (int)f->boost);
    }
    return o;
}

static void tg_flush(int race)
{
    if (race && tg_gates)
        tg_dirty = 1;
    if (!tg_dirty)
        return;
    tg_dirty = 0;
    char *o = put(tg_buf, "\r\n");
    o = put(rd_log_head(o, "TRIGGER"), "\r\n");
    o = put(rd_seed_line(o), "\r\n");
    o = tg_cpu(o);
    if (race && tg_gates) {
        o = put_num(put(o, "race in "), (int)tg_mission);
        o = put_num(put(o, " gates "), (int)tg_gates);
        o = put(o, " (lap, next gate; the player first):");
        for (int i = 0; i < tg_movers; i++) {
            o = put_num(put(o, " "), tg_laps[i].lap);
            o = put_num(put(o, ","), tg_laps[i].next);
        }
        o = put(o, "\r\nlaps counted at frame");
        for (u32 i = 0; i < tg_lap_n; i++)
            o = put_num(put(o, " "), (int)tg_lap_no[i]);
        o = put_num(put(o, tg_lap_n ? " of " : " none of "), (int)(tg_f[0].no - tg_start));
    }
    for (u32 i = 0; i < tg_rec_n; i++)
        o = tg_write_rec(o, &tg_recs[i]);
    if (tg_lost)
        o = put_num(put(o, "\r\nmore, not kept: "), (int)tg_lost);
    o = put(o, "\r\n");
    tg_rec_n = tg_lost = 0;
    void *h = CreateFileA("T:\\TRIGGER.TXT", 0xC0000000u, 0, 0, 4, 0x80, 0);   /* (read + write, OPEN_ALWAYS) */
    if (h != (void *)-1 && SetFilePointer(h, 0, 0, 2) > TG_MAX_FILE) {   /* (FILE_END; too long: start again) */
        CloseHandle(h);
        h = CreateFileA("T:\\TRIGGER.TXT", 0x40000000u, 0, 0, 2, 0x80, 0);
    }
    if (h == (void *)-1)
        return;
    u32 done = 0;
    WriteFile(h, tg_buf, (u32)(o - tg_buf), &done, 0);
    CloseHandle(h);
}

static void tg_reset(void)
{
    tg_seen = tg_gates = tg_lap_n = tg_skip_said = tg_near_ok = tg_warp = tg_run = 0;
    tg_next = tg_flag = -1;
    tg_movers = 0;
    tg_laps[0].lap = tg_laps[0].next = 0;
    for (int i = 0; i < TG_PEND; i++) {
        tg_pend[i].tri = 0;
        tg_pend[i].wait = 0;
    }
}

static void tg_frame_poll(void)   /* (rando_frame) */
{
    if (cur_mission() != tg_mission) {
        tg_flush(1);
        tg_reset();
        tg_mission = cur_mission();
        return;
    }
    if (!GAME_PTR)
        return;
    if (TGU(GAME_PTR, 0x40)) {   /* (paused) */
        tg_flush(0);
        return;
    }
    u8 *pl = game_object(0xc);
    if (pl)
        pl = game_object((int)TGU(pl, 0x8d4));
    u8 *seg = pl ? TGP(pl, 0x2d4) : 0;   /* (the player's zone mover; the lap object's segment is the same: 0x80768 / 0x807ad) */
    if (!seg) {
        tg_seen = 0;
        return;
    }
    for (int i = TG_HIST - 1; i > 0; i--)
        tg_f[i] = tg_f[i - 1];
    struct tg_frame *f = &tg_f[0];
    f->no = rd_frame_no;
    tg_copy(f->a, TGF(seg, 0));
    tg_copy(f->e, TGF(seg, 0x20));
    tg_copy(f->p, TGF(pl, 0xca4));
    f->spd = (int)(*TGF(pl, 0xcd4) * 100.0f);
    f->st = TGU(pl, 0xe50);
    f->grind = TGU(pl, 0x105c);
    f->boost = (int)TGU(pl, 0xe60) > 0;
    if (tg_seen < 3) {   /* (a level's first frames: the player is being placed) */
        tg_seen++;
        return;
    }
    if (tg_dist2(tg_f[1].e, f->e) > 60.0f * 60.0f) {   /* (moved by the game: a reset, a door; no crossing. The gates it jumps show as a skip) */
        tg_warp = 1;
        tg_flags();
        return;
    }
    tg_zones();
    tg_gate_stuck();
    tg_gate(pl);
    tg_flags();
}
