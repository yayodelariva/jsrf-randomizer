/* Skyboxes and stage objects. A part of rando.c, which includes them all in order (one unit). */

/* Skyboxes (user: "look into level's skyboxes and make them random for every level"; docs/skyboxes.md): every stage's sky is
 * its Stg<ab>_t.bin + _t.dat pair (one layout in all 20: _t.bin 10 items, _t.dat 23: the sky layers' texture ids, the sky model
 * (1-4 MDLB layers), 18 empty items of 96 bytes, the backdrop texture, two 256 x 256 sky atlases; no chunk or StgObj file names a _t texture
 * [V data]). fn_36280 (the stage loader) reads them in states 2 / 4 by the names fn_36210 builds from the stage word +0x1d4
 * (`D:\Media\Stage\Stg%1d%1d_%s`); its two calls (0x3635a "t.bin", 0x363c4 "t.dat") come here: with the option on, the
 * name is another stage's (stream (seed, F_SKY, stage): one of the other 19), so both files are always one stage's pair.
 * The Custom folder's stages (hi 4, lo >= 6) keep theirs */
static const u8 sky_stages[20] = { 0, 10, 11, 12, 13, 20, 21, 22, 23, 24, 30, 31, 32, 33, 34, 50, 51, 52, 53, 54 };

u32 rando_sky_stage(const struct rando_run *r, u32 st)
{
    int own = -1;
    for (int i = 0; i < 20; i++)
        if (sky_stages[i] == st)
            own = i;
    if (own < 0 || !r->active || !r->opt[F_SKY])
        return st;
    rando_init(r->seed, F_SKY, st);
    u32 k = below(19);
    return sky_stages[k >= (u32)own ? k + 1 : k];
}

/* Skyboxes = Random, value 2 (named Mixed at first; user: "mixed is the true random option", the whole-sky value 1 is now
 * Swap, still the default) (user, 2026-11-11, after the IG106e cyclers: "randomize all 3 atlas 21, atlas 22 and backdrops for more
 * unique combinations"): the sky model + backdrop (one part: the backdrop is drawn by the model's layers), atlas 21 and
 * atlas 22 each from their own stage: part 0 rando_sky_stage (Swap's pick, unchanged), parts 1 / 2 streams (seed, F_SKY,
 * st + 100 / 200), one of the 19 others each. Swap: all three from part 0's stage */
u32 rando_sky_part(const struct rando_run *r, u32 st, int part)
{
    u32 s0 = rando_sky_stage(r, st);
    if (!part || s0 == st || r->opt[F_SKY] != 2)
        return s0;
    int own = -1;
    for (int i = 0; i < 20; i++)
        if (sky_stages[i] == st)
            own = i;
    rando_init(r->seed, F_SKY, st + 100u * (u32)part);
    u32 k = below(19);
    return sky_stages[k >= (u32)own ? k + 1 : k];
}

typedef void (__attribute__((thiscall)) *stage_name_t)(void *ld, char *out, const char *suffix);
#define STAGE_NAME ((stage_name_t)0x36210)
u32 rd_sky_dbg[4];   /* (the last sky load: the stage, the stage its sky model + backdrop came from, its atlas 21's, atlas 22's) */
int rd_sky_force = -1;   /* (test, sky_cycle: LT + Y's forced sky, an index into sky_stages; -1 the option's choice) */
u32 rd_sky_parts = 15;   /* (which parts of the borrowed pair are used: 1 the sky model (_t.dat items 0-19 + _t.bin), 2 the
                          * backdrop (item 20), 4 atlas item 21 (texture id 0x100), 8 atlas item 22 (0x101); build: the test spec's
                          * "sky_parts", default all; atlas 22 loses its alpha where the stage's own has none: sky_noalpha) */
/* Atlas 22's alpha (user, IG106b cycler at Bottom Point: atlas 22 from Shibuya, 99th St, Sky Dino, Highway Zero, SDPP and
 * VS 51 black out the floors, the other nine work; the breaking ones are exactly the format 0x10006 ones (32-bit with
 * alpha), the working ones 0x10005 (32-bit, no alpha, same size), 0x10001 or DXT1, as Bottom Point's own). A stage whose
 * own atlas 22 has no alpha gets a borrowed 0x10006 one as 0x10005: the same pixels, alpha ignored (sky_noalpha).
 * 1 = the stage's own atlas 22 is 0x10006, in sky_stages' order [V data] */
static int sky_index(u32 st);
static const u8 sky_a22_alpha[20] = { 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1 };
u32 rd_sky_noalpha;   /* (debug: the last load's atlas 22 had its alpha dropped) */

static int sky_noalpha(u8 *norm, u32 stage)   /* (atlas 22's NORM: its first entry's format 0x10006 -> 0x10005 when the
                                               * stage's own has no alpha; 1 if changed) */
{
    int i = sky_index(stage);
    if (i < 0 || sky_a22_alpha[i] || *(u32 *)norm != 0x4d524f4e)
        return 0;
    u8 *e = norm + *(u32 *)(norm + 16);
    if (*(u32 *)(e + 24) != 0x10006)
        return 0;
    *(u32 *)(e + 24) = 0x10005;
    return 1;
}

__attribute__((thiscall)) void rando_sky_name(u8 *ld, char *out, const char *suffix)
{
    u32 v = *(u32 *)(ld + 0x1d4), hi = (v >> 16) % 10, lo = (v & 0xFFFF) % 10;
    u32 st = hi * 10 + lo, s = hi == 4 || lo >= 6 ? st : rando_sky_stage(&rando_cur, st);
    if (rd_sky_force >= 0 && !(hi == 4 || lo >= 6))   /* (test: sky_cycle's reload cycler, LT + Y: this sky, whatever the option) */
        s = sky_stages[rd_sky_force];
    rd_sky_dbg[0] = st;
    rd_sky_dbg[1] = s;
    rd_sky_dbg[2] = rd_sky_dbg[3] = s;
    if (rd_sky_force < 0 && !(hi == 4 || lo >= 6)) {
        rd_sky_dbg[2] = rando_sky_part(&rando_cur, st, 1);
        rd_sky_dbg[3] = rando_sky_part(&rando_cur, st, 2);
    }
    if (suffix[2] == 'd' || !(rd_sky_parts & 1))   /* (_t.dat: always the stage's own, rando_sky_dat takes the borrowed parts;
                                                     * _t.bin animates the sky model, so it comes with the model) */
        s = st;
    if (s == st) {
        STAGE_NAME(ld, out, suffix);
        return;
    }
    *(u32 *)(ld + 0x1d4) = (s / 10) << 16 | s % 10;   /* (the name only; the word back at once) */
    STAGE_NAME(ld, out, suffix);
    *(u32 *)(ld + 0x1d4) = v;
}

/* Backdrops / parts (user, IG104c_qs: SKY 23<10 left the sewer's floors and halfpipes without textures; the same seed with
 * Skyboxes = Vanilla was fine. Not memory: IG105_qs dropped the backdrop and the floors still broke, 22 MB free). The stage
 * now always loads its own _t.dat; this hook (fn_36280's call of fn_6a3c0 at 0x3640d, state 5, before any texture is made)
 * reads the borrowed stage's _t.dat too and points the chosen items' headers (data offset, from the MULT's start: u32
 * arithmetic wraps) at it, so fn_6a3c0 builds a mix: rd_sky_parts 1 the sky model (items 0-19: the layers' texture ids,
 * 1-4 MDLB layers, empty slots), 2 the backdrop (item 20; IG105 kept the stage's own when the borrowed one was bigger, a
 * rule for a memory problem that wasn't one: removed, user 2026-11-11), 4 / 8 the atlases (items 21 / 22, the texture manager's virtual ids 0x100 / 0x101 that models shade through).
 * fn_6a3c0 copies everything (the game frees its buffer right after), so the borrowed buffer is freed after it too.
 */
u32 rd_sky_err;     /* (debug: the borrowed file: 0 fine, 1 open, 2 alloc, 3 read, 4 not a sky file) */

static const char *const sky_names[20] = { "Garage", "Shibuya", "Chuo", "Dogenzaka", "Hikage", "RDH", "Sewers", "Kibogaoka",
    "Bottom Point", "FRZ", "99th St", "Sky Dino", "Stadium", "Highway Zero", "SDPP", "VS 50", "VS 51", "VS 52", "VS 53", "VS 54" };

static int sky_index(u32 st)
{
    for (int i = 0; i < 20; i++)
        if (sky_stages[i] == st)
            return i;
    return -1;
}

static const char *sky_short(u32 st)   /* (the debug readout's names; user's short forms) */
{
    int i = sky_index(st);
    return i < 0 ? "?" : sky_names[i];
}

typedef void (__attribute__((thiscall)) *sky_dat_t)(void *self, u8 *buf);
#define SKY_DAT ((sky_dat_t)0x6a3c0)
typedef void *(STDCALL *valloc_t)(void *addr, u32 size, u32 type, u32 protect);
typedef int (STDCALL *vfree_t)(void *addr, u32 size, u32 type);
#define VirtualAlloc ((valloc_t)0x145a2f)
#define VirtualFree ((vfree_t)0x145a5d)

static u32 *sky_item(u8 *buf, int k)   /* (item k's header: data offset, next header, size, 0) */
{
    u32 h = 16;
    for (int i = 0; i < k; i++)
        h = *(u32 *)(buf + h + 4);
    return (u32 *)(buf + h);
}

u32 rd_sky_cycle;
static void sky_cycle_reset(void);

static u8 *sky_read(u32 stage, u32 *err)   /* (a whole Stg<ab>_t.dat, VirtualAlloc'd; 0 and *err on failure) */
{
    char path[40], *o = put(path, "D:\\Media\\Stage\\Stg");
    *o++ = (char)('0' + stage / 10);
    *o++ = (char)('0' + stage % 10);
    put(o, "_t.dat");
    void *h = CreateFileA(path, 0x80000000u, 1, 0, 3, 0x80, 0);
    if (bad_handle(h)) {
        *err = 1;
        return 0;
    }
    u32 n = 0, size = GetFileSize(h, 0);
    u8 *b = size && size < 0x400000 ? VirtualAlloc(0, size, 0x3000, 4) : 0;
    if (!b)
        *err = 2;
    else if (!ReadFile(h, b, size, &n, 0) || n != size)
        *err = 3;
    else if (*(u32 *)b != 0x544c554d || *(u32 *)(b + 4) != 23)
        *err = 4;
    CloseHandle(h);
    if (*err && b) {
        VirtualFree(b, 0, 0x8000);
        b = 0;
    }
    return b;
}

/* the AI's Jet Flag section check (fn_a6400 type 1: "flags taken == value", its call of fn_3bf90 at 0xa6417, ecx = the
 * AI controller; fn_a71a0 re-checks the rival's current section with it every frame). With a flag manager (a real Jet
 * Flag) the count as vanilla. Without one (a tag battle hosted on a Jet Flag file, Hikage 0726: tagbattle keeps its
 * gated sections) every rival loops the flag spots of the mission's +260 list, 0 1 2 3 4 B 1 2 3 4 B ... (the user's
 * flags 1-5, HT1; a retry starts every rival over at flag 1, HT2): its target is the section it may take. No flag to grab: the target counts as reached within
 * FLAG_TOUR_R of its spot, or once the rival has stayed within FLAG_TOUR_AREA of one spot for FLAG_TOUR_STALL frames
 * (standing, or the back-and-forth at a section's end, user), or after FLAG_TOUR_WAIT frames. [V data] section k's network covers spots
 * 0..k, so 0 -> 4 needs nothing; none leads back to spot 0 and only section 4 covers spot 4 (a rooftop). HB1 (user
 * 2026-12-10: a tester saw HT1's portal-shift teleport, "don't teleport, just make 'em skate there"): B = the way-back
 * section (gate (1, flag count), tagbattle.back_sections: section 4's boxes aimed down the tiers and back to spot 0),
 * whose spot is spot 0; a rival whose new target's section doesn't hold it (fn_a68d0, the AI's own test) skates the way
 * back instead (then 1 2 3 ...). No teleport. */
#define FLAG_TOUR_R 120.0f
#define FLAG_TOUR_AREA 150.0f
#define FLAG_TOUR_STALL 300
#define FLAG_TOUR_WAIT 5400
#define FLAG_TOUR_GONE 30   /* (a rival unseen this many unpaused frames = a retry / new run: its tour starts over, HT2) */
static struct { u8 *ai; u32 step, since, last, seen; float at[3]; } flag_tour[4];
static u32 flag_tour_mission = 0xFFFFFFFF, flag_tour_backs;
u32 rd_frame_no;   /* (rando_frame: +1 every unpaused frame) */
u32 rd_flag_tour_dbg;   /* (rival 1's way-backs << 16 | target << 8 | step, for the debug block) */
typedef u32 (__attribute__((thiscall)) *in_section_t)(void *ai, u8 *sec);
static u8 *flag_tour_sec(u8 *ai, u32 t)   /* (the rival's route's section gated (1, t), or 0) */
{
    u8 *sl = *(u8 **)(ai + 0x70), *sec = 0;   /* (the route's section list: (list, count), entries (grouped, section)) */
    for (u32 k = 0; sl && k < *(u32 *)(sl + 4); k++) {
        u8 *e = *(u8 **)sl + 8 * k, *s = *(u8 **)(e + 4);
        if (!*(u32 *)e && s && *(u32 *)s == 1 && *(u32 *)(s + 4) == t)
            sec = s;
    }
    return sec;
}
static u32 flag_tour_target(u32 step, u32 nf, int back)   /* (0, then 1 .. nf-1 and the way back nf; without one 0 .. nf-1) */
{
    if (!back)
        return step % nf;
    return step ? (step - 1) % nf + 1 : 0;
}
__attribute__((thiscall)) u32 rando_flag_count(u8 *ai)
{
    u8 *mgr = game_object(0x19b5);
    if (mgr)
        return *(u32 *)(mgr + 0x44);
    u32 m = cur_mission();
    if (m != flag_tour_mission) {
        flag_tour_mission = m;
        flag_tour_backs = 0;
        for (int i = 0; i < 4; i++)
            flag_tour[i].ai = 0;
    }
    /* (HT2, user: after a retry they stuck at flag 1: the same mission, so the table kept the old run's rivals and the
     * new AI controllers found no free slot (target 0 for ever) or took on an old one's step. A slot not seen for
     * FLAG_TOUR_GONE unpaused frames (the retry's reload) is free, and its rival starts over at flag 1) */
    int r = 0;
    while (r < 4 && flag_tour[r].ai != ai)
        r++;
    if (r < 4 && rd_frame_no - flag_tour[r].seen > FLAG_TOUR_GONE)
        flag_tour[r].ai = 0;
    if (r == 4) {
        r = 0;   /* (a free slot, else the one seen least recently: the live rivals are seen every frame) */
        for (int i = 0; i < 4; i++)
            if (!flag_tour[i].ai || (flag_tour[r].ai && rd_frame_no - flag_tour[i].seen > rd_frame_no - flag_tour[r].seen))
                r = i;
        flag_tour[r].ai = 0;
    }
    flag_tour[r].seen = rd_frame_no;
    if (!flag_tour[r].ai) {
        flag_tour[r].ai = ai;
        flag_tour[r].step = 0;
        flag_tour[r].since = flag_tour[r].last = rd_frame_no;
        flag_tour[r].at[1] = 1e9f;
    }
    u8 *mo = game_object(9);
    u8 *ms = mo ? *(u8 **)(mo + 0x1040) : 0;
    u8 *fe = ms ? *(u8 **)(ms + 0x104) : 0;   /* (+260: the flag lists, relocated; entry 0) */
    u32 nf = fe ? *(u32 *)(fe + 4) : 0;
    if (nf > 5)
        nf = 5;   /* (0726's gates: (1, 0) ... (1, 4)) */
    if (!nf)
        nf = 5;
    u8 *back = flag_tour_sec(ai, nf);
    u32 t = flag_tour_target(flag_tour[r].step, nf, back != 0);
    u8 *ch = game_object(*(int *)(ai + 0x8d4));
    if (ch) {
        float *p = (float *)(ch + 0xca4), *a = flag_tour[r].at;
        float ax = p[0] - a[0], ay = p[1] - a[1], az = p[2] - a[2];
        if (ax * ax + ay * ay + az * az > FLAG_TOUR_AREA * FLAG_TOUR_AREA) {   /* (left its area: on its way, a new one here) */
            a[0] = p[0], a[1] = p[1], a[2] = p[2];
            flag_tour[r].last = rd_frame_no;
        }
        int next = rd_frame_no - flag_tour[r].since > FLAG_TOUR_WAIT || rd_frame_no - flag_tour[r].last > FLAG_TOUR_STALL;
        u32 sp = t == nf ? 0 : t;   /* (the way back's spot: flag 1's) */
        if (fe && sp < *(u32 *)(fe + 4)) {
            float *f = (float *)(*(u8 **)fe + 16 * sp);
            float dx = p[0] - f[0], dy = p[1] - f[1], dz = p[2] - f[2];
            if (dx * dx + dy * dy + dz * dz < FLAG_TOUR_R * FLAG_TOUR_R)
                next = 1;
        }
        if (next) {
            flag_tour[r].step++;
            flag_tour[r].since = flag_tour[r].last = rd_frame_no;
            a[0] = p[0], a[1] = p[1], a[2] = p[2];
            t = flag_tour_target(flag_tour[r].step, nf, back != 0);
            u8 *sec = flag_tour_sec(ai, t);
            if (back && t != nf && sec && !((in_section_t)0xa68d0)(ai, sec)) {   /* (out of that network's reach: skate the way back) */
                flag_tour[r].step += nf - t;
                t = nf;
                if (r == 0)
                    flag_tour_backs++;
            }
        }
    }
    if (r == 0)
        rd_flag_tour_dbg = 0x80000000u | (flag_tour_backs & 0xFF) << 16 | t << 8 | (flag_tour[r].step & 0xFF);
    return t;
}

__attribute__((thiscall)) void rando_sky_dat(void *self, u8 *buf)
{
    int own = sky_index(rd_sky_dbg[0]);
    u8 *file[3] = { 0, 0, 0 };   /* (the borrowed files: part 0 sky model + backdrop, 1 atlas 21, 2 atlas 22; shared when the stage repeats) */
    rd_sky_err = 0;
    rd_sky_noalpha = 0;
    if (own >= 0 && (rd_sky_parts & 15) && *(u32 *)buf == 0x544c554d /* MULT */ && *(u32 *)(buf + 4) == 23) {
        for (int p = 0; p < 3 && !rd_sky_err; p++) {
            u32 src = rd_sky_dbg[1 + p];
            if (src == rd_sky_dbg[0] || sky_index(src) < 0)
                continue;
            for (int q = 0; q < p; q++)
                if (rd_sky_dbg[1 + q] == src && file[q])
                    file[p] = file[q];
            if (!file[p])
                file[p] = sky_read(src, &rd_sky_err);
        }
        if (!rd_sky_err) {
            for (int k = 0; k < 23; k++) {
                int part = k <= 20 ? 0 : k - 20;
                int use = k < 20 ? rd_sky_parts & 1 : k == 20 ? rd_sky_parts & 2 : k == 21 ? rd_sky_parts & 4 : rd_sky_parts & 8;
                u8 *b2 = file[part];
                if (use && b2) {
                    u32 *mine = sky_item(buf, k), *theirs = sky_item(b2, k);
                    mine[0] = (u32)(b2 + theirs[0]) - (u32)buf;
                    mine[2] = theirs[2];
                    if (k == 22)
                        rd_sky_noalpha = (u32)sky_noalpha(b2 + theirs[0], rd_sky_dbg[0]);
                }
            }
        }
    }
    if (rd_sky_cycle)
        sky_cycle_reset();
    SKY_DAT(self, buf);
    for (int p = 0; p < 3; p++) {
        int shared = 0;
        for (int q = 0; q < p; q++)
            shared |= file[q] == file[p];
        if (file[p] && !shared)
            VirtualFree(file[p], 0, 0x8000);
    }
}

/* test spec "sky_cycle" (user, 2026-11-11: "test every combination so we can rule out all atlases"): in a level, LT +
 * D-pad right / left loads the next / previous distinct atlas 22 (texture id 0x101) into the texture manager's slot, LT
 * + D-pad up / down the same for atlas 21 (0x100): no reload (IG106's Back + D-pad never reached it). The manager (0x252790) resolves 0x100 / 0x101 through
 * [mgr + 0xfec / 0x1014 + 4 * set] (set [mgr + 0xfe4 / 0xfe8]), filled from the stage's tables only at mission setup
 * (fn_51780 -> fn_6a730), so a write there stays until the next load. One extra texture at a time: the entry (32-byte
 * header + pixels, the vanilla files' offsets below) is read from Stg<ab>_t.dat, given its own id (the atlases' ids repeat
 * across stages with other pictures: 40751fbc is Shibuya's and Chuo's, 2624e6dd six atlas 21s; fn_6e1c0 would hand back
 * the loaded one), registered with fn_6e1c0 (it copies the pixels) and the previous extra released (fn_6e7b0). The
 * lists: one stage per distinct picture (atlas 21: 0 = also 10, 12, 50, 54; atlas 22: 10 = also 12, 54, 13 = 50, 23 = 53,
 * 30 = 52) */
struct sky_tex { u8 st; u32 off, size; };
static const struct sky_tex sky_a21[16] = { { 0, 0x83160, 262176 }, { 11, 0x83160, 262176 }, { 13, 0x83160, 262176 },
    { 20, 0xae080, 131104 }, { 21, 0x1360, 262176 }, { 22, 0xad280, 262176 }, { 23, 0x1360, 262176 }, { 24, 0xad280, 131104 },
    { 30, 0x1e40, 262176 }, { 31, 0x12cca0, 262176 }, { 32, 0x1360, 131104 }, { 33, 0x1360, 262176 }, { 34, 0x9240, 262176 },
    { 51, 0xad280, 131104 }, { 52, 0x1e40, 131104 }, { 53, 0x1360, 131104 } };
static const struct sky_tex sky_a22[15] = { { 0, 0xc3240, 43736 }, { 10, 0xc3240, 262176 }, { 11, 0xc3240, 262176 },
    { 13, 0xc3240, 262176 }, { 20, 0xce160, 262176 }, { 21, 0x41440, 262176 }, { 22, 0xed360, 131104 }, { 23, 0x41440, 262176 },
    { 24, 0xcd360, 131104 }, { 30, 0x41f20, 262176 }, { 31, 0x16cd80, 262176 }, { 32, 0x21440, 262176 }, { 33, 0x41440, 262176 },
    { 34, 0x49320, 262176 }, { 51, 0xcd360, 262176 } };
static struct { int idx; u32 orig, extra, gen; u8 err, noalpha; } sky_cyc[2];   /* (0 atlas 21, 1 atlas 22; idx -1 = the stage's own) */
u32 rd_sky_gen;   /* (+1 at every sky load: rando_sky_dat) */
#define TEX_MGR ((u8 *)0x252790)
typedef u32 (__attribute__((thiscall)) *tex_add_t)(void *mgr, u8 *entry);
typedef void (__attribute__((thiscall)) *tex_free_t)(void *mgr, u32 id);
#define TEX_ADD ((tex_add_t)0x6e1c0)
#define TEX_FREE ((tex_free_t)0x6e7b0)

static void sky_cycle_reset(void)   /* (a new sky load: our extras go, the slots get the new stage's at mission setup) */
{
    for (int k = 0; k < 2; k++) {
        if (sky_cyc[k].extra)
            TEX_FREE(TEX_MGR, sky_cyc[k].extra);
        sky_cyc[k].extra = 0;
        sky_cyc[k].idx = -1;
        sky_cyc[k].err = 0;
    }
    rd_sky_gen++;
}

static void sky_cycle(int k, int dir)
{
    const struct sky_tex *list = k ? sky_a22 : sky_a21;
    int n = k ? 15 : 16;
    u32 *slot = (u32 *)(TEX_MGR + (k ? 0x1014 : 0xfec) + 4 * *(u32 *)(TEX_MGR + (k ? 0xfe8 : 0xfe4)));
    if (sky_cyc[k].gen != rd_sky_gen) {   /* (first press since the load: remember the stage's own) */
        sky_cyc[k].gen = rd_sky_gen;
        sky_cyc[k].idx = -1;
        sky_cyc[k].extra = 0;
        sky_cyc[k].orig = *slot;
    }
    int i = sky_cyc[k].idx + dir;   /* (-1 own, 0..n-1 the list) */
    if (i < -1) i = n - 1;
    if (i >= n) i = -1;
    sky_cyc[k].idx = i;
    sky_cyc[k].err = 0;
    u32 id = sky_cyc[k].orig;
    if (i >= 0) {
        char path[40], *o = put(path, "D:\\Media\\Stage\\Stg");
        *o++ = (char)('0' + list[i].st / 10);
        *o++ = (char)('0' + list[i].st % 10);
        put(o, "_t.dat");
        void *h = CreateFileA(path, 0x80000000u, 1, 0, 3, 0x80, 0);
        u8 *b = 0;
        u32 got = 0;
        if (bad_handle(h))
            sky_cyc[k].err = 1;
        else {
            b = VirtualAlloc(0, list[i].size, 0x3000, 4);
            if (!b)
                sky_cyc[k].err = 2;
            else if (SetFilePointer(h, list[i].off, 0, 0) != list[i].off || !ReadFile(h, b, list[i].size, &got, 0) || got != list[i].size)
                sky_cyc[k].err = 3;
            CloseHandle(h);
        }
        if (!sky_cyc[k].err) {
            *(u32 *)b = 0x5C700000u | (u32)k << 12 | (u32)i << 4 | (rd_sky_gen & 15);   /* (our own id) */
            int si = sky_index(rd_sky_dbg[0]);
            sky_cyc[k].noalpha = 0;
            if (k && si >= 0 && !sky_a22_alpha[si] && *(u32 *)(b + 24) == 0x10006) {   /* (as Skyboxes: sky_noalpha) */
                *(u32 *)(b + 24) = 0x10005;
                sky_cyc[k].noalpha = 1;
            }
            id = TEX_ADD(TEX_MGR, b);
        } else
            id = sky_cyc[k].orig;
        if (b)
            VirtualFree(b, 0, 0x8000);
    }
    *slot = id;
    if (sky_cyc[k].extra && sky_cyc[k].extra != id)
        TEX_FREE(TEX_MGR, sky_cyc[k].extra);
    sky_cyc[k].extra = i >= 0 && !sky_cyc[k].err ? id : 0;
}

static char *sky_cycle_text(char *o)   /* (the readout: "A21 <stage> A22 <stage>", Own = the stage's own) */
{
    for (int k = 0; k < 2; k++) {
        o = put(o, k ? "  A22 " : "  A21 ");
        int i = sky_cyc[k].gen == rd_sky_gen ? sky_cyc[k].idx : -1;
        o = put(o, i < 0 ? "Own" : sky_short((k ? sky_a22 : sky_a21)[i].st));
        if (sky_cyc[k].err)
            o = put_num(put(o, " ERR"), sky_cyc[k].err);
        else if (i >= 0 && sky_cyc[k].noalpha)
            o = put(o, " -a");
    }
    return o;
}

/* the stage objects' textures (user, IG67 fist.png: 99th Street's fist sign is a stage object: StgObj43.dat's copy of
 * sheet 4598c469, the chunk copy swapped but unseen): hook 0x37c0a (fn_36f10 state 0x18: D:\Media\StgObj\StgObj<a><b>.dat
 * read into [obj+0x15e4], before fn_252e0 relocates it); a = f([obj+0x15d8]) (0x37b7b's switch, tables 0x3807c /
 * 0x38068), b = [[obj+0x15d0]]; its sites are rd_bb stage 100 + ab, chunk 0xFE (stage_tex.billboard_sites) */
void rando_stage_obj(u8 *obj)
{
    rd_bb_dbg[0]++;
    if (!rando_cur.active || !rando_cur.opt[F_BILLBOARDS] || !rd_bb_n)
        return;
    u32 v = *(u32 *)(obj + 0x15d8), a = 0, b = **(u32 **)(obj + 0x15d0);
    if (v >= 1 && v <= 3)
        a = 1;
    else if (v >= 5 && v <= 8)
        a = v - 3;
    else if (v >= 9 && v <= 11)
        a = v - 7;
    else if (v >= 12 && v <= 15)
        a = v - 10;
    rd_bb_dbg[1] = 0x100 + a * 10 + b % 10;
    rd_bb_dbg[2] = 0xFE;
    bb_patch(100 + a * 10 + b % 10, 0xFE, *(u8 **)(obj + 0x15e4));
}
