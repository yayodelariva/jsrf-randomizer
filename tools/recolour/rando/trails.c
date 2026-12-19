/* Trails, outfits colours in the .dat files, particles. A part of rando.c, which includes them all in order (one unit). */

/* trails: the 32 x 32 DXT1 trail texture of the character's .dat (the last item's NORM, its
 * only 544-byte entry, data after a 32-byte header: tools/trails.py) in a random colour, each
 * pixel's brightness relative to the brightest kept (integers; randomizer.py's twin) */
static void c565i(u32 c, int *p) { p[0] = (int)(c >> 11 & 31) * 255 / 31; p[1] = (int)(c >> 5 & 63) * 255 / 63; p[2] = (int)(c & 31) * 255 / 31; }
static u32 to565i(const int *p)
{
    int r = clamp255(p[0]), g = clamp255(p[1]), b = clamp255(p[2]);
    return (u32)((r * 31 + 127) / 255 << 11 | (g * 63 + 127) / 255 << 5 | (b * 31 + 127) / 255);
}

static u8 *trail_tex(u8 *d)
{
    if (rd32le(d) != 0x544C554D)   /* "MULT" */
        return 0;
    u32 cnt = rd32le(d + 4), h = 16, a = 0;
    for (u32 i = 0; i < cnt && i < 64; i++) {
        a = rd32le(d + h);
        h = rd32le(d + h + 4);
    }
    u8 *nm = d + a;
    if (rd32le(nm) != 0x4D524F4E || !rd32le(nm + 4))   /* "NORM" */
        return 0;
    u32 st = rd32le(nm + 16), sz = rd32le(nm + 24);
    if (sz != 544 || rd32le(nm + st + 20) != 32)
        return 0;
    return nm + st + 32;
}

void rando_trail_recolour(u8 *t, u32 rgb)
{
    static int px[32 * 32][3];
    int top = 1;
    for (int blk = 0; blk < 64; blk++) {
        u8 *q = t + 8 * blk;
        u32 c0 = q[0] | q[1] << 8, c1 = q[2] | q[3] << 8, idx = rd32le(q + 4);
        int pal[4][3];
        c565i(c0, pal[0]);
        c565i(c1, pal[1]);
        for (int k = 0; k < 3; k++) {
            if (c0 > c1) {
                pal[2][k] = (2 * pal[0][k] + pal[1][k]) / 3;
                pal[3][k] = (pal[0][k] + 2 * pal[1][k]) / 3;
            } else {
                pal[2][k] = (pal[0][k] + pal[1][k]) / 2;
                pal[3][k] = 0;
            }
        }
        for (int k = 0; k < 16; k++) {
            int *p = px[(blk / 8 * 4 + k / 4) * 32 + blk % 8 * 4 + k % 4], *s = pal[idx >> 2 * k & 3];
            p[0] = s[0]; p[1] = s[1]; p[2] = s[2];
            for (int c = 0; c < 3; c++)
                if (s[c] > top) top = s[c];
        }
    }
    int col[3] = { (int)(rgb >> 16 & 255), (int)(rgb >> 8 & 255), (int)(rgb & 255) };
    for (int i = 0; i < 32 * 32; i++) {
        int *p = px[i], m = p[0] > p[1] ? (p[0] > p[2] ? p[0] : p[2]) : (p[1] > p[2] ? p[1] : p[2]);
        for (int c = 0; c < 3; c++)
            p[c] = col[c] * m / top;
    }
    for (int blk = 0; blk < 64; blk++) {
        int *b[16], hi = 0, lo = 0;
        for (int k = 0; k < 16; k++) {
            b[k] = px[(blk / 8 * 4 + k / 4) * 32 + blk % 8 * 4 + k % 4];
            int s = b[k][0] + b[k][1] + b[k][2];
            if (s > b[hi][0] + b[hi][1] + b[hi][2]) hi = k;
            if (s < b[lo][0] + b[lo][1] + b[lo][2]) lo = k;
        }
        u32 c0 = to565i(b[hi]), c1 = to565i(b[lo]), idx = 0;
        if (c0 < c1) { u32 x = c0; c0 = c1; c1 = x; }
        u8 *q = t + 8 * blk;
        if (c0 != c1) {
            int pal[4][3];
            c565i(c0, pal[0]);
            c565i(c1, pal[1]);
            for (int k = 0; k < 3; k++) {
                pal[2][k] = (2 * pal[0][k] + pal[1][k]) / 3;
                pal[3][k] = (pal[0][k] + 2 * pal[1][k]) / 3;
            }
            for (int k = 0; k < 16; k++) {
                int best = 0, bd = 0x7fffffff;
                for (int j = 0; j < 4; j++) {
                    int e = 0;
                    for (int c = 0; c < 3; c++)
                        e += (b[k][c] - pal[j][c]) * (b[k][c] - pal[j][c]);
                    if (e < bd) { bd = e; best = j; }
                }
                idx |= (u32)best << 2 * k;
            }
        }
        q[0] = (u8)c0; q[1] = (u8)(c0 >> 8); q[2] = (u8)c1; q[3] = (u8)(c1 >> 8);
        wr32le(q + 4, idx);
    }
}

/* a random colour from the stream (the outfit Randomize's rule: 14 % neutral, else a hue with
 * S and V 89-255), each draw on its own line: randomizer.py's twin follows this order */
static u32 rando_colour(void)
{
    if (below(100) < 14) {
        u32 k = below(3), v;
        if (k == 0) v = 10 + below(37);
        else if (k == 1) v = 77 + below(102);
        else v = 224 + below(32);
        return v << 16 | v << 8 | v;
    }
    u32 h = below(360);
    u32 sat = 89 + below(167);
    u32 val = 89 + below(167);
    return hsv_rgb(h, sat, val);
}

/* the outfit editor's trail colour (recolour.c outfit_apply2, menu slot TRAIL_SLOT) */
void trail_set(u8 *dat, u32 rgb)
{
    u8 *t = trail_tex(dat);
    if (t)
        rando_trail_recolour(t, rgb);
}

u32 rando_trail_colour(const struct rando_run *r, u32 c)
{
    rando_init(r->seed, F_TRAILS, c);
    return rando_colour();
}

/* the outfit editor's Trail row while unset: the colour the randomizer's Trails gives (rando_dat_apply's
 * rule), 0xFFFFFFFF = vanilla */
u32 rando_trail_base(u32 c)
{
    if (!rando_cur.active || !rando_cur.opt[F_TRAILS] || c >= 24)
        return 0xFFFFFFFFu;
    return rando_trail_colour(&rando_cur, c);
}

void rando_dat_apply(const struct rando_run *r, u8 *dat, u32 c)
{
    if (!r->active || !r->opt[F_TRAILS] || c >= 24)
        return;
    u8 *t = trail_tex(dat);
    if (t)
        rando_trail_recolour(t, rando_trail_colour(r, c));
}

/* called by outfit_apply2 (recolour.c) with the character's .dat */
void rando_dat(u8 *dat, u32 c)
{
    rando_dat_apply(&rando_cur, dat, c);
}

/* Particles (Cosmetic, user 2026-11-13; docs/particles.md, the community Particle Guide): the player effects' colour
 * keys recoloured in RAM. The game copies each effect's emitters (0x66c bytes each) once its particle set loads:
 * 0x230f60[id * 8] = the first, +0x668 the next; the colour keys at +0x16c, 3 x (A, R, G, B) u32 0-255. An unloaded
 * effect is freed and a later load copies fresh (vanilla) data, perhaps at the same address. So every frame
 * (rando_frame) each target emitter's keys are compared with what was last written there: different = fresh data,
 * kept as its vanilla, then the run's colours (or the vanilla back) written. A key's new RGB = the group's colour
 * x the key's brightness (its largest channel); A kept. Groups (the guide's): 0 grind (slow + fast), 1 boost,
 * 2 wallride (the 3 wallride effects + on neon), 3 spray (+ hit), 4 spray with no tag, 5 ground brake, 6 grind brake.
 * Matched: one colour (stream (seed, F_PARTICLES, 100)); Random: each group its own ((seed, F_PARTICLES, group)). */
#define PT_IDS 13
#define PT_PER 8   /* (emitters per effect kept track of; the targets have 1-5) */
static const u8 pt_id[PT_IDS] = { 0, 1, 7, 8, 9, 10, 30, 11, 13, 12, 3, 4, 0xFF };   /* (Effect[n] = set 6's id list[n]) */
static const u8 pt_group[PT_IDS] = { 0, 0, 1, 2, 2, 2, 2, 3, 3, 4, 5, 6, 0 };
#define PT_GROUPS 7
static struct { u8 van[9], wrote[9]; } pt_em[PT_IDS][PT_PER];
static u32 pt_col[PT_GROUPS], pt_seed, pt_mode = 0xFFFFFFFFu;
u32 rd_pt_dbg[2];   /* (the debug line: emitters seen, recaptured since boot) */

/* a particle colour: saturated and bright (the guide: saturated colours show best) */
static u32 rando_pt_colour(void)
{
    u32 h = below(360);
    return hsv_rgb(h, 200 + below(56), 230 + below(26));
}

static void rando_particles(void)
{
    u32 mode = rando_cur.active ? rando_cur.opt[F_PARTICLES] : 0;
    if (mode != pt_mode || (mode && rando_cur.seed != pt_seed)) {
        pt_mode = mode;
        pt_seed = rando_cur.seed;
        for (u32 g = 0; g < PT_GROUPS; g++) {
            rando_init(pt_seed, F_PARTICLES, mode == 1 ? 100u : g);
            pt_col[g] = rando_pt_colour();
        }
    }
    u32 seen = 0;
    for (int i = 0; i < PT_IDS && pt_id[i] != 0xFF; i++) {
        u8 *e = *(u8 **)(0x230f60 + 8u * pt_id[i]);
        u32 col = pt_col[pt_group[i]];
        for (int k = 0; e && k < PT_PER; k++, e = *(u8 **)(e + 0x668)) {
            u32 *key = (u32 *)(e + 0x16c);   /* (A, R, G, B) x 3 */
            u8 cur[9], want[9];
            int fresh = 0;
            for (int j = 0; j < 3; j++)
                for (int c = 0; c < 3; c++) {
                    cur[3 * j + c] = (u8)key[4 * j + 1 + c];
                    if (cur[3 * j + c] != pt_em[i][k].wrote[3 * j + c] || key[4 * j + 1 + c] > 255)
                        fresh = 1;
                }
            if (fresh) {
                for (int m = 0; m < 9; m++)
                    pt_em[i][k].van[m] = cur[m];
                rd_pt_dbg[1]++;
            }
            for (int j = 0; j < 3; j++) {
                const u8 *v = pt_em[i][k].van + 3 * j;
                u32 b = v[0] > v[1] ? v[0] : v[1];
                if (v[2] > b)
                    b = v[2];
                for (int c = 0; c < 3; c++)
                    want[3 * j + c] = mode ? (u8)((col >> (16 - 8 * c) & 0xFF) * b / 255) : v[c];
            }
            for (int m = 0; m < 9; m++) {
                if (want[m] != cur[m] || fresh)
                    key[4 * (m / 3) + 1 + m % 3] = want[m];
                pt_em[i][k].wrote[m] = want[m];
            }
            seen++;
        }
    }
    rd_pt_dbg[0] = seen;
}
