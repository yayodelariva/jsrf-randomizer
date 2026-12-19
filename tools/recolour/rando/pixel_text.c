/* Text without the game's renderer, the disc error. A part of rando.c, which includes them all in order (one unit). */

/* the frame's end (hook 0x13a32, fn_13930 right before the present, after every object's draw):
 * the debug block is queued here and the text renderer (object 0x1166) told to draw it (its message
 * handler, vtable +0xc: message 0 draws the queued glyphs and empties the pages, fn_3c310), so it
 * lands on top of everything. User, IG52: the seed on Now Loading too: IG52 did this only when the
 * frame's draw was skipped ([game +0x74], fn_12760 / fn_4d880 at an exit), and it still didn't show:
 * the loading screen draws over the text renderer's own pass */
typedef void (__attribute__((thiscall)) *msg_t)(void *obj, u32 msg);

/* the disc error ("There's a problem with the disc you're using...": fn_6f730 opens the message
 * window fn_6f450 with system message 11 of the language's table, [0x1fbca8 + 4 lang] [+0x2c];
 * the window copies the text) gets the debug lines under it (user, IG52c: the seed where loads
 * fail): every language's message 11 points at rd_disc_msg, refreshed every frame ($n = a new line) */
#define SYS_MSGS ((char ***)0x1fbca8)
#define DISC_MSG 11
static char rd_disc_msg[640];
static const char *rd_disc_orig;

static void rd_disc_text(void)
{
    if (!rd_disc_orig)
        rd_disc_orig = SYS_MSGS[1][DISC_MSG];   /* (English) */
    char *o = put(rd_disc_msg, rd_disc_orig);
    o = put(o, "$n$n");
    if (rando_cur.active) {
        o = rd_seed_line(o);
        o = put(o, "$n");
    }
    o = rd_log_line(o, 4);
    o = rd_mem_line(put(o, "$n"));
    for (u32 k = rd_fail_n > 3 ? rd_fail_n - 3 : 0; k < rd_fail_n; k++) {   /* (the load-failure log's last 3) */
        o = put(o, "$n");
        o = rd_fail_line(o, &rd_fails[k % 8]);
    }
    for (int l = 0; l < 5; l++)
        SYS_MSGS[l][DISC_MSG] = rd_disc_msg;
}

/* ---- our own text while the game's renderer is gone (Now Loading; user, IG52f: option 2) ----
 * The game's text renderer (object 0x1166, fn_3c310 message 0) draws through a sprite batch made
 * by the sprite system [0x251d74] (vtable +0x24 (sys, 0x140, 0, &batch), its constructor
 * fn_3c150): batch vtable +0xc begin (< 0 = no), +0x20 (batch, float, 0) before the quads, +0x14
 * (batch, 4 vertices: x, y, colour (ARGB), 0x00FFFFFF, u, v) one quad (TL, TR, BR, BL; IG52f had the
 * colour one slot late and +0x20's value 0: nothing showed, user; the glyph record: +0x28 = DRAW_TEXT's
 * 1.1 (+0x20's value), +0x2c = its colour), +0x10 the count, +0x28
 * (batch, count) draw them. The texture: device [0x251d6c] +0x144 (dev, stage, texture; -1 =
 * none), the game's cache of stage 0's at 0x251d54; the blend: +0x128 (dev, 0x302, 0x303). Here:
 * no texture, opaque coloured quads, one per run of lit pixels of a 5 x 7 font (3 px a pixel) [D].
 * IG52h: +0x14 takes 3 arguments (batch, vertices, format 0 / 1 / 2; ret 0xc): IG52f / g passed 2,
 * so the format was stack garbage and every quad was refused (E_INVALIDARG). Untextured: device
 * +0x148 (dev, stage, mode) is stage 0's combine mode (0 = off: the vertex colour alone, 1 = texture
 * x colour; the game's cache of it 0x251d44); +0x124 (dev, 1) = alpha blend on (cache 0x1fa1d0).
 * The present (+0xb8) is the main loop's, after this hook, every frame that isn't a skipped draw */
typedef int (__attribute__((stdcall)) *mk_batch_t)(void *sys, u32 n, u32 z, void **out);
typedef int (__attribute__((stdcall)) *b_fn_t)(void *b);
typedef int (__attribute__((stdcall)) *b_f_t)(void *b, float f, u32 z);
typedef int (__attribute__((stdcall)) *b_quad_t)(void *b, const float *v, u32 fmt);
typedef int (__attribute__((stdcall)) *b_draw_t)(void *b, u32 n);
typedef int (__attribute__((stdcall)) *d_tex_t)(void *d, u32 stage, u32 tex);
typedef int (__attribute__((stdcall)) *d_blend_t)(void *d, u32 src, u32 dst);
typedef int (__attribute__((stdcall)) *d_set_t)(void *d, u32 a, u32 b);
typedef int (__attribute__((stdcall)) *d_on_t)(void *d, u32 on);
#define SPRITE_SYS (*(u8 **)0x251d74)
#define DEVICE (*(u8 **)0x251d6c)
#define VT(o, off) ((*(u32 **)(o))[(off) / 4])
static void *rd_batch;
static int rd_quads;
/* 5 x 7: 0-9, A-F, then S, d, e, a, b, c, f, -, T, ., then the alpha label's: R n o m i z r v l p h ( ) W I P J " t, M : (rows top to bottom, bit 4 = the left column) */
static const u8 rd_font[60][7] = {
    { 14, 17, 19, 21, 25, 17, 14 }, { 4, 12, 4, 4, 4, 4, 14 }, { 14, 17, 1, 2, 4, 8, 31 },
    { 30, 1, 1, 14, 1, 1, 30 }, { 2, 6, 10, 18, 31, 2, 2 }, { 31, 16, 30, 1, 1, 17, 14 },
    { 6, 8, 16, 30, 17, 17, 14 }, { 31, 1, 2, 4, 8, 8, 8 }, { 14, 17, 17, 14, 17, 17, 14 },
    { 14, 17, 17, 15, 1, 2, 12 }, { 14, 17, 17, 31, 17, 17, 17 }, { 30, 17, 17, 30, 17, 17, 30 },
    { 14, 17, 16, 16, 16, 17, 14 }, { 28, 18, 17, 17, 17, 18, 28 }, { 31, 16, 16, 30, 16, 16, 31 },
    { 31, 16, 16, 30, 16, 16, 16 }, { 15, 16, 16, 14, 1, 1, 30 }, { 1, 1, 13, 19, 17, 17, 15 },
    { 0, 0, 14, 17, 31, 16, 14 }, { 0, 0, 14, 1, 15, 17, 15 }, { 16, 16, 22, 25, 17, 17, 30 },
    { 0, 0, 14, 16, 16, 17, 14 }, { 6, 9, 8, 28, 8, 8, 8 },
    { 0, 0, 0, 31, 0, 0, 0 }, { 31, 4, 4, 4, 4, 4, 4 }, { 0, 0, 0, 0, 0, 12, 12 },
    { 30, 17, 17, 30, 20, 18, 17 }, { 0, 0, 22, 25, 17, 17, 17 }, { 0, 0, 14, 17, 17, 17, 14 }, { 0, 0, 26, 21, 21, 21, 21 },
    { 4, 0, 12, 4, 4, 4, 14 }, { 0, 0, 31, 2, 4, 8, 31 }, { 0, 0, 22, 25, 16, 16, 16 }, { 0, 0, 17, 17, 17, 10, 4 },
    { 12, 4, 4, 4, 4, 4, 14 }, { 0, 0, 30, 17, 30, 16, 16 }, { 16, 16, 22, 25, 17, 17, 17 }, { 2, 4, 8, 8, 8, 4, 2 },
    { 8, 4, 2, 2, 2, 4, 8 }, { 17, 17, 17, 21, 21, 21, 10 }, { 14, 4, 4, 4, 4, 4, 14 }, { 30, 17, 17, 30, 16, 16, 16 },
    { 7, 2, 2, 2, 2, 18, 12 }, { 10, 10, 10, 0, 0, 0, 0 }, { 8, 8, 30, 8, 8, 9, 6 },
    { 17, 27, 21, 21, 17, 17, 17 }, { 0, 12, 12, 0, 12, 12, 0 },   /* (M and ':': the FRZ pause timer, user IG108b TIE.png) */
    { 17, 17, 10, 4, 4, 4, 4 }, { 14, 17, 17, 17, 17, 17, 14 }, { 17, 17, 17, 17, 17, 17, 14 },   /* (Y O U: Clutch's round's scoreboard) */
    { 17, 25, 21, 19, 17, 17, 17 }, { 31, 1, 2, 4, 8, 16, 31 }, { 14, 17, 16, 23, 17, 17, 15 }, { 17, 17, 17, 31, 17, 17, 17 },
    { 17, 18, 20, 24, 20, 18, 17 }, { 16, 16, 16, 16, 16, 16, 31 }, { 14, 17, 17, 17, 21, 18, 13 }, { 17, 17, 17, 17, 17, 10, 4 },
    { 17, 17, 10, 4, 10, 17, 17 },   /* (N Z G H K L Q V X: the rest of A-Z, user 2026-11-25 watermarkError.png: "RANDOMIZER" lost its N and Z) */
    { 0, 0, 15, 16, 14, 1, 30 } };   /* (s: the seed label) */

static int rd_glyph(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    if (c == 'S') return 16;
    if (c == 'd') return 17;
    if (c == 'e') return 18;
    if (c == 'a' || c == 'b' || c == 'c') return 19 + c - 'a';
    if (c == 'f') return 22;
    if (c == '-') return 23;
    if (c == 'T') return 24;
    if (c == '.') return 25;
    static const char more[] = "Rnomizrvlph()WIPJ\"tM:YOUNZGHKLQVXs";
    for (int i = 0; more[i]; i++)
        if (c == more[i]) return 26 + i;
    return -1;
}

static void rd_quad(float x, float y, float w, float h, u32 argb)
{
    /* (the batch's add, vtable +0x14, takes 4 vertices but draws the triangle 0-1-2 (user, IG60j mark2.png: the box
     * was half black, cut on the diagonal): two adds, 0-1-2 and 0-2-3) */
    union { float f; u32 u; } v[24];
    const float xs[2][4] = { { x, x + w, x + w, x + w }, { x, x + w, x, x } },
                ys[2][4] = { { y, y, y + h, y + h }, { y, y + h, y + h, y + h } };
    for (int t = 0; t < 2; t++) {
        for (int i = 0; i < 4; i++) {
            v[6 * i].f = xs[t][i];
            v[6 * i + 1].f = ys[t][i];
            v[6 * i + 2].u = argb;           /* (the glyph record's +0x2c: DRAW_TEXT's colour) */
            v[6 * i + 3].u = 0x00FFFFFFu;    /* (as fn_3c310) */
            v[6 * i + 4].f = 0.0f;
            v[6 * i + 5].f = 0.0f;
        }
        if (rd_quads >= 300) {   /* (the batch holds 0x140) */
            ((b_draw_t)VT(rd_batch, 0x28))(rd_batch, (u32)((b_fn_t)VT(rd_batch, 0x10))(rd_batch));
            ((b_fn_t)VT(rd_batch, 0xc))(rd_batch);
            ((b_f_t)VT(rd_batch, 0x20))(rd_batch, 1.1f, 0);
            rd_quads = 0;
        }
        ((b_quad_t)VT(rd_batch, 0x14))(rd_batch, &v[0].f, 0);   /* (0: this vertex format) */
        rd_quads++;
    }
}

static float rd_px = 3.0f;   /* (the pixel font's pixel: 3 on the loading screen, 1.5 in the marks list) */

static void rd_pixel_text(float x, float y, const char *s, u32 argb)
{
    const float px = rd_px, x0 = x;
    for (; *s; s++, x += 6 * px) {
        if (*s == '\n') {   /* (the alpha label's second line) */
            x = x0 - 6 * px;
            y += 9 * px;
            continue;
        }
        int g = rd_glyph(*s);
        if (g < 0)
            continue;
        for (int r = 0; r < 7; r++) {
            u8 bits = rd_font[g][r];
            for (int c = 0; c < 5;) {
                if (!(bits >> (4 - c) & 1)) { c++; continue; }
                int e = c;
                while (e < 5 && bits >> (4 - e) & 1) e++;
                rd_quad(x + c * px, y + r * px, (float)(e - c) * px, px, argb);
                c = e;
            }
        }
    }
}

static u32 rd_px_mode;

/* the pixel font's quads: a sprite batch made and released around them (rd_pixel_begin returns 0 when none) */
static int rd_pixel_begin(void)
{
    u8 *sys = SPRITE_SYS, *dev = DEVICE;
    if (!sys || !dev)
        return 0;
    rd_batch = 0;   /* (made and released each frame: the sprite system may be rebuilt during the load) */
    if (((mk_batch_t)VT(sys, 0x24))(sys, 0x140, 0, &rd_batch) < 0 || !rd_batch)
        return 0;
    if (((b_fn_t)VT(rd_batch, 0xc))(rd_batch) < 0) {
        ((b_fn_t)VT(rd_batch, 0x8))(rd_batch);   /* (Release) */
        return 0;
    }
    ((d_tex_t)VT(dev, 0x144))(dev, 0, 0xFFFFFFFFu);
    *(u32 *)0x251d54 = 0xFFFFFFFFu;   /* (the game's cache of stage 0: set it again next time) */
    rd_px_mode = *(u32 *)0x251d44;
    ((d_set_t)VT(dev, 0x148))(dev, 0, 0);   /* (stage 0 off: the vertex colour) */
    ((d_on_t)VT(dev, 0x124))(dev, 1);
    *(u32 *)0x1fa1d0 = 1;
    ((d_blend_t)VT(dev, 0x128))(dev, 0x302, 0x303);
    ((b_f_t)VT(rd_batch, 0x20))(rd_batch, 1.1f, 0);
    rd_quads = 0;
    return 1;
}

static void rd_pixel_end(void)
{
    u8 *dev = DEVICE;
    u32 mode = rd_px_mode;
    int n = ((b_fn_t)VT(rd_batch, 0x10))(rd_batch);
    if (n > 0)
        ((b_draw_t)VT(rd_batch, 0x28))(rd_batch, (u32)n);
    ((b_fn_t)VT(rd_batch, 0x8))(rd_batch);   /* (Release) */
    rd_batch = 0;
    if (mode > 9) {   /* (above 9 the mode is read as a pointer: never seen in the cache, but) */
        mode = 1;
        *(u32 *)0x251d44 = 1;
    }
    ((d_set_t)VT(dev, 0x148))(dev, 0, mode);   /* (back to the game's: its cache stays right) */
}

/* text as the watermark: the 1 px font (user, IG104c: smaller, less space; 2, then 1.5 before) on a dark strip, from (x, y);
 * between rd_pixel_begin and rd_pixel_end */
static void rd_strip_text(float x, float y, const char *s)
{
    int n = 0, widest = 0, lines = 1;
    for (int i = 0; s[i]; i++) {
        if (s[i] == '\n') {
            lines++;
            n = 0;
        } else if (++n > widest)
            widest = n;
    }
    rd_px = 1.0f;
    rd_quad(x - 4.0f, y - 4.0f, 6.0f * (float)widest + 6.0f, 15.0f + 9.0f * (float)(lines - 1), 0xA0000000u);
    rd_pixel_text(x, y, s, 0xFFFFFFFFu);
}

/* "seed:1234ABCD" at the bottom right, in the watermark's look and with its margin (user, 2026-12-17): the panel's seed on
 * the title menu (what New Game would play), else the running game's; nothing before there is one (the boot logos, a
 * save without the randomizer). strip y 444-459: clear of the speedometer's wedge, which ends
 * at y ~438 (436 touched it, user seedlabel.png), and of the pause menu's grey strip */
static void rd_seed_label(void)
{
    int title = on_title();
    if (!title && !rando_cur.active)
        return;
    char line[16];
    put_hex8(put(line, "seed:"), title ? rando_panel.seed : rando_cur.seed);
    rd_strip_text(518.0f, 448.0f, line);   /* (13 letters: the strip ends at x 598 = 640 - the watermark's 42) */
}

static void rd_loading_text(void)
{
    if (!rd_pixel_begin())
        return;
    rd_px = 3.0f;
    char line[64], *o;
    if (rando_cur.active) {
        o = put(line, "SEEd ");
        o = put_hex8(o, rando_cur.seed);
        rd_pixel_text(40, 380, line, 0xFFFFFF60u);
        o = line;
        for (int i = 0; i < PN_FEATS; i++)
            *o++ = (char)('0' + rando_cur.opt[pn_feat[i]]);
        *o = 0;
        rd_pixel_text(40, 404, line, 0xFFFFFF60u);
    }
    o = line;
    for (u32 i = rd_log_n > 4 ? rd_log_n - 4 : 0; i < rd_log_n; i++) {
        u32 m = rd_log[i % 8].m;
        *o++ = (char)('0' + m / 1000 % 10); *o++ = (char)('0' + m / 100 % 10);
        *o++ = (char)('0' + m / 10 % 10); *o++ = (char)('0' + m % 10);
        *o++ = ' ';
    }
    *o = 0;
    rd_pixel_text(40, 428, line, 0xFFFFFF60u);
    rd_pixel_end();
}

/* Position marks' full list (Back + Y in game, user: one screenshot for all): the marks in the pixel font (no glyph
 * budget), 2 columns of 32 over a dark box: "<n> <mission> x y z angle"; a trace mark "T<trace>.<point>" in place
 * of the angle (the column's 28 characters), a Fire mark "F<node>[.<point>]" too; past 64 marks Back + Y again shows 65-128 */
static void rd_marks_list(void)
{
    if (!rd_pixel_begin())
        return;
    rd_px = 1.75f;   /* (IG60j: 1.75 px, an opaque box, missions 4 digits; user: hard to read over the level) */
    rd_quad(14.0f, 12.0f, 612.0f, 32.0f * 14.0f + 10.0f, 0xFF000000u);
    char line[48], *o;
    int k0 = rd_mark_show == 2 ? 64 : 0;
    for (int k = k0; k < rd_mark_n && k < k0 + 64; k++) {
        o = put_num(line, k + 1);
        *o++ = ' ';
        u32 m = rd_marks[k].m;
        *o++ = (char)('0' + m / 1000 % 10); *o++ = (char)('0' + m / 100 % 10);
        *o++ = (char)('0' + m / 10 % 10); *o++ = (char)('0' + m % 10);
        *o = 0;
        for (int c = 0; c < (rd_marks[k].trace || rd_marks[k].fire ? 3 : 4); c++) {
            *o++ = ' ';
            o = put_num(o, (&rd_marks[k].x)[c]);
        }
        if (rd_marks[k].trace) {   /* " T<trace>.<point>" */
            int pt, tn = trace_of(k, &pt);
            *o++ = ' ';
            *o++ = 'T';
            o = put_num(o, tn + 1);
            *o++ = '.';
            o = put_num(o, pt);
            *o = 0;
        }
        if (rd_marks[k].fire) {   /* " F<node>" / " F<node>.<point>" */
            int pt, fn = fire_of(k, &pt);
            *o++ = ' ';
            *o++ = 'F';
            o = put_num(o, fn + 1);
            if (pt) {
                *o++ = '.';
                o = put_num(o, pt);
            }
            *o = 0;
        }
        if (rd_marks[k].drone) {   /* " D<drone>.<waypoint>" */
            int pt, dn = drone_of(k, &pt);
            *o++ = ' ';
            *o++ = 'D';
            o = put_num(o, dn + 1);
            *o++ = '.';
            o = put_num(o, pt);
        }
        rd_pixel_text(k - k0 < 32 ? 24.0f : 326.0f, 17.0f + 14.0f * (float)(k % 32), line, 0xFFFFFFFFu);
    }
    rd_pixel_end();
}
