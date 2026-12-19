/* The flame chick's fire: fewer flames, its colour, the flame lab. A part of rando.c, which includes them all in order (one unit). */

/* test spec "flame_lab" (user 2026-11-27: find what makes the flame chick's fire slow the game; docs/enemies.md "The
 * flame's cost"): knobs on her fire, live. The ISO ships the vanilla ptclE016 and no 4th-frame patch. Her fire = effect
 * 0x46: each spawn (fn_dae30, every 2nd frame of the 60-frame flame) is its own effect object of 2 emitters; the
 * definitions (the file's 0x66c records) are read live: [0x1fa1f0 + 0x46 * 40] = emitter 0's block, its +0x668 =
 * emitter 1's. Offsets = the community dump's - 0x4c: +0x13c scale keys (9 floats) and +0x160 random scale add (3),
 * +0x21c life (frames), +0x254 blend. RT + D-pad up / down picks a knob, left / right its value; a change applies
 * once no spawn came for FL_GAP frames (every effect of the last burst gone: an effect is sized from its life when
 * spawned), "*" until then. The FPS low resets with it. */
u32 rd_flame_lab = 0;
u32 rd_crash_test_at = 0;   /* (the crash test's address: 0) */
extern u32 rd_crash_test;
#define FL_KNOBS 9
#define FL_GK 6   /* (FL3: knobs 6-8 = the ground fire, effect 0x48: its own line) */
#define FL_GAP 64   /* (FL2: > the longest life, 60: every effect of the burst gone) */
static const char *const fl_name[FL_KNOBS] = { "r", "s0", "s1", "l", "b", "c", "g", "gs", "gn" };   /* (rate, emitter 0 / 1 size, life, blend, FL2d: colour green = do writes reach the drawn fire) */
static const u8 fl_n[FL_KNOBS] = { 4, 5, 5, 3, 2, 2, 5, 5, 6 };
static u8 fl_val[FL_KNOBS], fl_want[FL_KNOBS], fl_sel, fl_have;
static u32 fl_calls, fl_frame, fl_last, fl_spawned, fl_sec, fl_rate, fl_m = 0xFFFF;
static float fl_scale[2][12];
static int fl_life[2], fl_blend[2];
static u32 fl_col[2][12];   /* (FL2d: the colour keys, record +0x16c: 3 x (A, R, G, B)) */
/* FL3 (user 2026-11-29, FL2d: the green part = only the stream near the gun; s0 0 + s1 0 left the rest): the rest is the
 * ground fire. fn_db0f0 (her flame object's draw) raycasts the stream; on a hit, once per flame, fn_da670 makes a ground
 * fire object (0x6c4 bytes, vtable 0x1ce658, ctor fn_da1e0 spawns effect 0x48 at 0xda2d2) whose draw (slot 2 0xda700 ->
 * 0xda3e0) spawns effect 0x48 EVERY FRAME (0xda4c2 on a raycast hit, else 0xda525). 0x48 = pack 77 (set 20: 75 76 77 39
 * 40 41), "bom_airmiddle": emitter 0 25 particles growing 5x -> 30x, life 48; emitter 1 8 "pieces", life 60. Knobs:
 * g = its spawn rate (every frame, 1/2, 1/4, 1/8, off), gs = both emitters' size, gn = their particle count (EmitCount
 * +0x24c: 100 / 50 / 25 %; FL4: x2 / x4 / x8, user FL3 Xbox: vanilla 38-45, gn 25 40-47, g 1/4 49-52, gs 0 54-60 =
 * the cost follows the effects alive, not the particles: g 1/4 + gn x4 = the vanilla look at a quarter of the effects?). Each spawn copies the definition (fn_60cb0 / fn_62030), so the ground knobs apply at once. */
static u32 gf_calls, gf_spawned, gf_rate, gf_last;
static u8 gf_have;
static int gf_n_em = -1, gf_life[2], gf_count[2];
static float gf_scale[2][12];
static int fl_n_em = -1;   /* (FL2c: emitters found, -1 = not looked yet; shown on the FL line with the lifes) */
static u8 *fx_def(u32 id, int e)
{
    u8 *d = *(u8 **)(0x1fa1f0 + id * 40);
    if (d && e)
        d = *(u8 **)(d + 0x668);
    return d;
}

static void gf_apply(void)
{
    static const float size[5] = { 1.0f, 0.75f, 0.5f, 0.25f, 0.0f }, cnt[6] = { 1.0f, 0.5f, 0.25f, 2.0f, 4.0f, 8.0f };
    if (!gf_have) {
        int n = 0;
        for (int e = 0; e < 2; e++) {
            u8 *d = fx_def(0x48, e);
            int l = d ? *(int *)(d + 0x21c) : 0, c = d ? *(int *)(d + 0x24c) : 0;
            if (!d || l < 1 || l > 600 || c < 1 || c > 1000 || *(u32 *)(d + 0x264) > 3)
                break;
            for (int i = 0; i < 12; i++)
                gf_scale[e][i] = *(float *)(d + 0x13c + 4 * i);
            gf_life[e] = l;
            gf_count[e] = c;
            n++;
        }
        gf_n_em = n;
        gf_have = n > 0;
        if (!gf_have)
            return;
    }
    for (int e = 0; e < gf_n_em; e++) {
        u8 *d = fx_def(0x48, e);
        if (!d)
            return;
        for (int i = 0; i < 12; i++)
            *(float *)(d + 0x13c + 4 * i) = gf_scale[e][i] * size[fl_val[7]];
        int c = (int)(gf_count[e] * cnt[fl_val[8]]);
        *(int *)(d + 0x24c) = c < 1 ? 1 : c;
    }
}

static u8 *fl_def(int e)
{
    u8 *d = *(u8 **)(0x1fa1f0 + 0x46 * 40);
    if (d && e)
        d = *(u8 **)(d + 0x668);
    return d;
}

static void fl_apply(void)
{
    static const float size[5] = { 1.0f, 0.75f, 0.5f, 0.25f, 0.0f }, life[3] = { 1.0f, 0.6667f, 0.3333f };
    if (!fl_have) {   /* (the values as loaded, once. FL2c: any data, not only vanilla's 45 / 60: FL1-FL2b needed
                       * exactly those, so the release's ptclE016 (30 / 40, one emitter; e.g. from the HDD cache)
                       * silently left every knob but r doing nothing) */
        int n = 0;
        for (int e = 0; e < 2; e++) {
            u8 *d = fl_def(e);
            int l = d ? *(int *)(d + 0x21c) : 0;
            if (!d || l < 1 || l > 600 || *(u32 *)(d + 0x264) > 3)
                break;   /* (no such emitter, or not an emitter record: stop there) */
            for (int i = 0; i < 12; i++)
                fl_scale[e][i] = *(float *)(d + 0x13c + 4 * i);
            fl_life[e] = l;
            fl_blend[e] = *(int *)(d + 0x254);
            for (int i = 0; i < 12; i++)
                fl_col[e][i] = *(u32 *)(d + 0x16c + 4 * i);
            n++;
        }
        fl_n_em = n;
        fl_have = n > 0;
        if (!fl_have)
            return;
    }
    for (int e = 0; e < fl_n_em; e++) {
        u8 *d = fl_def(e);
        if (!d)
            return;
        for (int i = 0; i < 12; i++)
            *(float *)(d + 0x13c + 4 * i) = fl_scale[e][i] * size[fl_val[1 + e]];
        int l = (int)(fl_life[e] * life[fl_val[3]]);
        *(int *)(d + 0x21c) = l < 1 ? 1 : l;
        *(int *)(d + 0x254) = fl_val[4] ? 0 : fl_blend[e];
        for (int i = 0; i < 12; i++)   /* (c green: R 0, G 255, B 0, A kept) */
            *(u32 *)(d + 0x16c + 4 * i) = !fl_val[5] || i % 4 == 0 ? fl_col[e][i] : i % 4 == 2 ? 255 : 0;
    }
}

typedef u32 (__attribute__((thiscall)) *fx_spawn_t)(void *mgr, u32 id, void *a, void *b);
__attribute__((thiscall)) u32 rando_flame_spawn(void *mgr, u32 id, void *a, void *b)
{
    static const u8 every[4] = { 1, 2, 4, 0 };   /* (of vanilla's calls, every 2nd frame: 1/2 1/4 1/8 off) */
    fl_last = fl_frame;
    fl_m = cur_mission();   /* (her definitions are only touched while she is in this mission and fired lately: never a freed block) */
    static u32 last = 0xFFFFFFFFu;
    u32 e = every[fl_val[0]];
    if (!e || fl_calls++ % e)
        return last;   /* (FL2: a skipped spawn's ring slot gets the last real effect, not -1: fn_daed0 moves the ring's
                        * tail past every slot whose effect is gone, so a -1 slot near the head emptied the ring and
                        * fn_daf90 made no hit spheres = no damage in FL1; the slot lives while that effect does) */
    fl_spawned++;
    return last = ((fx_spawn_t)0x651e0)(mgr, id, a, b);
}

/* (FL3: the ground fire's two spawns of effect 0x48, 0xda4c2 / 0xda525: their result isn't kept, so a skip returns -1) */
__attribute__((thiscall)) u32 rando_ground_spawn(void *mgr, u32 id, void *a, void *b)
{
    static const u8 every[5] = { 1, 2, 4, 8, 0 };
    gf_last = fl_frame;
    fl_m = cur_mission();
    u32 e = every[fl_val[6]];
    if (!e || gf_calls++ % e)
        return 0xFFFFFFFFu;
    gf_spawned++;
    return ((fx_spawn_t)0x651e0)(mgr, id, a, b);
}

/* the flame chick's ground fire, release (FL4, user 2026-11-30, Xbox, same level: vanilla 38-45 FPS; g 1/4 + gn x4
 * 52-55, g 1/8 + gn x8 54-57, g 1/2 + gn x2 46-51; gn 25 alone 40-47: the cost follows the effects alive (one 0x48
 * spawned every frame, ~48 at once), not their particles): each ground fire spawns effect 0x48 on every GF_EVERY-th
 * frame of its own counter (fn_da3e0's esi +0x5c, 0-59, +1 per draw) with GF_EVERY times the particles, the same
 * fire on the floor. ground_stub passes esi in front of the call's args. The count is set for this spawn only (each
 * spawn copies the definition): every other user of 0x48 (pack 77 bom_airmiddle) keeps vanilla's. */
#define GF_EVERY 8   /* (user 2026-11-30: x8 doesn't look too different from vanilla; +0x5c wraps at 60, so once a second a 4-frame gap) */

/* the flame chick's fire colour (FC1, user 2026-11-30: "i liked the green variation on FL, can we do it for GF as well?
 * Can also be part of flame chick's customization page and could get random fire color as well"). Outfits Random: a
 * colour per seed, the picker's "Fire" row of the flame chick (stream (seed, outfits, 0x200 + 16 * 10 + FIRE_ROW), the
 * last of her 16 rows: the texture rows keep theirs), at least FIRE_MIN bright (additive: a dark fire is no fire).
 * Applied for one spawn and put back (each spawn copies its definitions, fn_60cb0 -> fn_5f970): her stream 0x46 (grey
 * texture c_firepaturn03: the colour keys make its colour) and the ground fire 0x48: emitter 0's flipbook c_firepat05
 * has the orange in the texture and white keys, so a coloured spawn also takes the grey copy rando_ingame.fire_grey adds
 * (texture 2, resolved into a third emitter's +0x658 by fn_36900; fire_setup takes that handle and cuts the emitter
 * off the chain); emitter 1 (the pieces, grey c_piece02) its keys. A key = the colour x its vanilla key's share
 * (luma / the brightest key's, at most 1.5, the picker's shades): the stream keeps its pale start and dark tail. Test
 * spec "fire_colour": a new colour every 10 s (green first, then golden-angle hues), shown on the FPS line. */
#define FIRE_ROW 15
#define FIRE_MIN 160
#define FIRE_WHITE 5   /* (% of seeds with white fire, a rare variant: user 2026-12-10) */
u32 rd_fire_test = 0;
static u32 fire_grey_tex, fire_now = 0xFFFFFFFFu;
static u8 *fire_grey_def;

static u32 fire_colour(void)
{
    u32 c;
    if (rd_fire_test) {
        u32 i = rd_frame_no / 600;
        c = i == 0 ? 0x00FF00 : hsv_rgb(120 + i * 137 % 360, 230, 255);
    } else if (rando_cur.active && rando_cur.opt[F_OUTFITS]) {   /* (FC2, user 2026-12-10: white was common (the outfit
                       * picker's 14 % greys, then pale colours clipping to white in the additive stream): its own pick on the
                       * same stream, FIRE_WHITE % white, else a strong colour (saturation 70-100 %, bright)) */
        rando_init(rando_cur.seed, F_OUTFITS, 0x200 + 16 * 10 + FIRE_ROW);
        if (below(100) < FIRE_WHITE)
            c = 0xF0F0F0;
        else {
            u32 h = below(360), sat = 179 + below(77);
            c = hsv_rgb(h, sat, 200 + below(56));
        }
    } else
        return 0xFFFFFFFFu;
    u32 r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255, m = r > g ? (r > b ? r : b) : (g > b ? g : b);
    if (m < FIRE_MIN) {   /* (scaled up, a grey one to white-ish) */
        if (!m)
            return FIRE_MIN << 16 | FIRE_MIN << 8 | FIRE_MIN;
        r = r * FIRE_MIN / m, g = g * FIRE_MIN / m, b = b * FIRE_MIN / m;
    }
    return r << 16 | g << 8 | b;
}

/* (0x48's third emitter = the grey flipbook's carrier: its handle, then off the chain, every load) */
static void fire_setup(void)
{
    u8 *e1 = fx_def(0x48, 1);
    if (!e1)
        return;
    u8 *e2 = *(u8 **)(e1 + 0x668);
    if (e2 && *(int *)(e2 + 0x64c) == 2 && *(int *)(e2 + 0x21c) == 1) {
        fire_grey_tex = *(u32 *)(e2 + 0x658);
        fire_grey_def = e2;
        *(u8 **)(e1 + 0x668) = 0;
    }
}

#define FIRE_SAVE 3
struct fire_save { u8 *d; u32 col[12], tex; };   /* (an emitter's keys and texture handle before the tint) */

static int fire_tint(u32 id, u32 c, struct fire_save *sv)
{
    int n = 0;
    for (int e = 0; e < 2 && n < FIRE_SAVE; e++) {
        u8 *d = fx_def(id, e);
        if (!d || *(u32 *)(d + 0x264) > 3)
            break;
        u32 *k = (u32 *)(d + 0x16c);   /* (3 keys x (A, R, G, B)) */
        sv[n].d = d;
        sv[n].tex = *(u32 *)(d + 0x658);
        int top = 1;
        for (int i = 0; i < 12; i++)
            sv[n].col[i] = k[i];
        for (int i = 0; i < 3; i++) {
            int l = (int)(299 * k[4 * i + 1] + 587 * k[4 * i + 2] + 114 * k[4 * i + 3]);
            if (l > top)
                top = l;
        }
        for (int i = 0; i < 3; i++) {
            int l = (int)(299 * k[4 * i + 1] + 587 * k[4 * i + 2] + 114 * k[4 * i + 3]);
            for (int ch = 0; ch < 3; ch++) {
                int v = (int)(c >> (16 - 8 * ch) & 255) * l / top;
                k[4 * i + 1 + ch] = (u32)(v > 255 ? 255 : v);
            }
        }
        if (id == 0x48 && e == 0 && fire_grey_tex)
            *(u32 *)(d + 0x658) = fire_grey_tex;
        n++;
    }
    return n;
}

static void fire_untint(struct fire_save *sv, int n)
{
    while (n--) {
        for (int i = 0; i < 12; i++)
            ((u32 *)(sv[n].d + 0x16c))[i] = sv[n].col[i];
        *(u32 *)(sv[n].d + 0x658) = sv[n].tex;
    }
}

/* her fire's spawns of 0x46 (the stream, fn_dae30 0xdae69) and 0x48 (the ground fire's first, its ctor fn_da1e0 0xda2d2):
 * fire_setup, then the colour for this spawn. (the lab: its own) */
__attribute__((thiscall)) u32 rando_fire_spawn(void *mgr, u32 id, void *a, void *b)
{
    if (rd_flame_lab && id == 0x46)
        return rando_flame_spawn(mgr, id, a, b);
    fire_setup();
    u32 c = fire_now = fire_colour();
    struct fire_save sv[FIRE_SAVE];
    int n = c == 0xFFFFFFFFu ? 0 : fire_tint(id, c, sv);
    u32 r = ((fx_spawn_t)0x651e0)(mgr, id, a, b);
    fire_untint(sv, n);
    return r;
}

__attribute__((thiscall)) u32 rando_ground_fire(void *mgr, u8 *obj, u32 id, void *a, void *b)
{
    if (rd_flame_lab)
        return rando_ground_spawn(mgr, id, a, b);
    if (*(u32 *)(obj + 0x5c) % GF_EVERY)
        return 0xFFFFFFFFu;
    fire_setup();
    u8 *d[2];
    int c[2], n = 0;
    for (; n < 2; n++) {
        d[n] = fx_def(id, n);
        c[n] = d[n] ? *(int *)(d[n] + 0x24c) : 0;
        if (!d[n] || c[n] < 1 || c[n] > 1000 || *(u32 *)(d[n] + 0x264) > 3)
            break;
        *(int *)(d[n] + 0x24c) = c[n] * GF_EVERY;
    }
    u32 col = fire_now = fire_colour();
    struct fire_save sv[FIRE_SAVE];
    int t = col == 0xFFFFFFFFu ? 0 : fire_tint(id, col, sv);
    u32 r = ((fx_spawn_t)0x651e0)(mgr, id, a, b);
    fire_untint(sv, t);
    while (n--)
        *(int *)(d[n] + 0x24c) = c[n];
    return r;
}
