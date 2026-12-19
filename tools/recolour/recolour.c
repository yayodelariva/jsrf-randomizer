/* In-game outfit recolour core (to-do 27; docs/characters.md "Body textures").
 *
 * Freestanding C: no libc, no floats (globals only in the saving part at the end). Compiled twice:
 *   - for the Xbox (gcc -m32 -O2 -ffreestanding -fno-pic), linked into a new XBE section;
 *   - natively, as a shared library, so tools/recolour.py can check it against the Python
 *     reference before it runs on the console.
 *
 * Data (a .rcl table, made by tools/recolour.py from tools/outfit.py's parts):
 *   header  "RCL3", u32 part count P (<= 32), u32 level-0 entry count E, u32 block bytes
 *           (8 = DXT1, 16 = DXT3/5: colour half at +8), u32 mip entry count M
 *   parts   P x (u8 r, g, b, top): the part's reference colour and its brightest channel
 *   level 0 E x (u32 byte offset of the block in the sheet data, u16 mask of the block's
 *           pixels in the part, u8 part, u8 0): 8 bytes; a block with pixels of several
 *           parts has one entry per part (RCL2's 16 labels per block took 20 bytes)
 *   mips    M x (u32 block offset, u32 offset of the level above, u32 that level's size in
 *           pixels, u16 bx, u16 by, u32 mask of the parts under the block): 20 bytes, in
 *           level order
 *
 * recolour(sheet, table, colours): colours = P x u32 0x00RRGGBB, or 0xFFFFFFFF = keep.
 * Level 0: each listed block is decoded, its labelled pixels recoloured (new = colour x the
 * pixel's brightest channel / the part's top, at most 1.5x; parts with top < 40 get the
 * flat colour) and re-encoded. Then every mip block over a recoloured part is rebuilt from
 * the level above (each pixel = the average of 2 x 2 there), as the game's own mips are:
 * labelling mip pixels instead let a part's colour bleed into its neighbours (OUTFIT6:
 * red / blue in the skates, drawn from the small levels). Encoding: 4-colour DXT1, the
 * pair of the block's distinct colours with the least error as ends.
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

static void unpack(u16 c, int *r, int *g, int *b)
{
    *r = (c >> 11 & 31) * 255 / 31;
    *g = (c >> 5 & 63) * 255 / 63;
    *b = (c & 31) * 255 / 31;
}

static u16 pack(int r, int g, int b)
{
    return (u16)(((r * 31 + 127) / 255) << 11 | ((g * 63 + 127) / 255) << 5 | ((b * 31 + 127) / 255));
}

static int clamp255(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }

/* c = the block's colour half (8 bytes); four_only = DXT3/5 (always 4 colours) */
static void decode_block(const u8 *c, int four_only, int *r, int *g, int *b)
{
    u16 c0 = c[0] | c[1] << 8, c1 = c[2] | c[3] << 8;
    u32 idx = c[4] | c[5] << 8 | c[6] << 16 | (u32)c[7] << 24;
    int pr[4], pg[4], pb[4];
    unpack(c0, &pr[0], &pg[0], &pb[0]);
    unpack(c1, &pr[1], &pg[1], &pb[1]);
    if (c0 > c1 || four_only) {
        pr[2] = (2 * pr[0] + pr[1]) / 3; pg[2] = (2 * pg[0] + pg[1]) / 3; pb[2] = (2 * pb[0] + pb[1]) / 3;
        pr[3] = (pr[0] + 2 * pr[1]) / 3; pg[3] = (pg[0] + 2 * pg[1]) / 3; pb[3] = (pb[0] + 2 * pb[1]) / 3;
    } else {
        pr[2] = (pr[0] + pr[1]) / 2; pg[2] = (pg[0] + pg[1]) / 2; pb[2] = (pb[0] + pb[1]) / 2;
        pr[3] = pg[3] = pb[3] = 0;
    }
    for (int k = 0; k < 16; k++) {
        int i = idx >> (2 * k) & 3;
        r[k] = pr[i]; g[k] = pg[i]; b[k] = pb[i];
    }
}

static int palette_error(u16 n0, u16 n1, const int *r, const int *g, const int *b, const int *w, u32 *idx_out)
{
    int qr[4], qg[4], qb[4], err = 0;
    u32 nidx = 0;
    unpack(n0, &qr[0], &qg[0], &qb[0]);
    unpack(n1, &qr[1], &qg[1], &qb[1]);
    qr[2] = (2 * qr[0] + qr[1]) / 3; qg[2] = (2 * qg[0] + qg[1]) / 3; qb[2] = (2 * qb[0] + qb[1]) / 3;
    qr[3] = (qr[0] + 2 * qr[1]) / 3; qg[3] = (qg[0] + 2 * qg[1]) / 3; qb[3] = (qb[0] + 2 * qb[1]) / 3;
    for (int k = 0; k < 16; k++) {
        int best = 0, bd = 0x7fffffff;
        for (int j = 0; j < 4; j++) {
            int dr = r[k] - qr[j], dg = g[k] - qg[j], db = b[k] - qb[j];
            int dd = dr * dr + dg * dg + db * db;
            if (dd < bd) { bd = dd; best = j; }
        }
        nidx |= (u32)best << (2 * k);
        err += bd * w[k];
    }
    *idx_out = nidx;
    return err;
}

/* 4-colour DXT1: the pair of the block's distinct colours (as 565) with the least total
 * weighted error as the ends. w: a pixel's weight; untouched pixels weigh 8, so a block
 * shared with a recoloured part keeps its own colours and the part's edge gives way
 * (brightest / darkest alone pulled mixed blocks toward the new colour: OUTFIT6 skates) */
static void encode_block(u8 *c, const int *r, const int *g, const int *b, const int *w)
{
    u16 cand[16];
    int nc = 0;
    for (int k = 0; k < 16; k++) {
        u16 v = pack(r[k], g[k], b[k]);
        int seen = 0;
        for (int j = 0; j < nc; j++)
            if (cand[j] == v) { seen = 1; break; }
        if (!seen)
            cand[nc++] = v;
    }
    u16 b0 = cand[0], b1 = cand[0];
    u32 bidx = 0;
    int berr = 0x7fffffff;
    if (nc == 1) {
        berr = 0;
    } else {
        for (int i = 0; i < nc; i++)
            for (int j = i + 1; j < nc; j++) {
                u16 n0 = cand[i] > cand[j] ? cand[i] : cand[j], n1 = cand[i] > cand[j] ? cand[j] : cand[i];
                u32 idx;
                int e = palette_error(n0, n1, r, g, b, w, &idx);
                if (e < berr) { berr = e; b0 = n0; b1 = n1; bidx = idx; }
            }
    }
    c[0] = b0 & 255; c[1] = b0 >> 8; c[2] = b1 & 255; c[3] = b1 >> 8;
    c[4] = bidx & 255; c[5] = bidx >> 8 & 255; c[6] = bidx >> 16 & 255; c[7] = bidx >> 24;
}

static u32 rd32(const u8 *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }

int recolour(u8 *sheet, const u8 *table, const u32 *colours)
{
    const u32 *h = (const u32 *)table;
    u32 parts = h[1], entries = h[2], block = h[3], mips = h[4];
    const u8 *ref = table + 20;
    const u8 *ent = ref + 4 * parts;
    u32 selected = 0;
    for (u32 p = 0; p < parts && p < 32; p++)
        if (colours[p] != 0xFFFFFFFFu)
            selected |= 1u << p;
    if (!selected)
        return 0;
    int done = 0;
    for (u32 e = 0; e < entries; e++, ent += 8) {
        u32 pm = ent[4] | ent[5] << 8, lab = ent[6];
        if (lab >= parts || colours[lab] == 0xFFFFFFFFu)
            continue;
        u8 *blk = sheet + rd32(ent) + (block - 8);
        int r[16], g[16], b[16], w[16];
        decode_block(blk, block == 16, r, g, b);
        for (int k = 0; k < 16; k++) {
            w[k] = 8;
            if (pm >> k & 1) {
                w[k] = 1;
                u32 c = colours[lab];
                int cr = c >> 16 & 255, cg = c >> 8 & 255, cb = c & 255;
                int top = ref[4 * lab + 3];
                if (top >= 40) {
                    int m = r[k] > g[k] ? r[k] : g[k];
                    if (b[k] > m) m = b[k];
                    int num = m, den = top;
                    if (num * 2 > den * 3) { num = 3; den = 2; }   /* at most 1.5x */
                    cr = cr * num / den; cg = cg * num / den; cb = cb * num / den;
                }
                r[k] = clamp255(cr); g[k] = clamp255(cg); b[k] = clamp255(cb);
            }
        }
        encode_block(blk, r, g, b, w);
        done++;
    }
    /* the mips, level by level, from the (already rebuilt) level above */
    for (u32 e = 0; e < mips; e++, ent += 20) {
        if (!(rd32(ent + 16) & selected))
            continue;
        u32 dst = rd32(ent), src = rd32(ent + 4), ssize = rd32(ent + 8);
        int bx = ent[12] | ent[13] << 8, by = ent[14] | ent[15] << 8;
        u32 snb = ssize / 4 ? ssize / 4 : 1, dsize = ssize / 2 ? ssize / 2 : 1;
        int r[16], g[16], b[16], w[16], or_[16], og[16], ob[16];
        decode_block(sheet + dst + (block - 8), block == 16, or_, og, ob);   /* as stored before */
        for (int k = 0; k < 16; k++) {
            u32 x = bx * 4 + (k & 3), y = by * 4 + (k >> 2);
            if (x >= dsize) x = dsize - 1;
            if (y >= dsize) y = dsize - 1;
            int sr = 0, sg = 0, sb = 0;
            for (int d = 0; d < 4; d++) {
                u32 sx = 2 * x + (d & 1), sy = 2 * y + (d >> 1);
                if (sx >= ssize) sx = ssize - 1;
                if (sy >= ssize) sy = ssize - 1;
                int tr[16], tg[16], tb[16];
                decode_block(sheet + src + ((sy / 4) * snb + sx / 4) * block + (block - 8), block == 16, tr, tg, tb);
                int i = (sy & 3) * 4 + (sx & 3);
                sr += tr[i]; sg += tg[i]; sb += tb[i];
            }
            r[k] = sr / 4; g[k] = sg / 4; b[k] = sb / 4;
            /* a pixel that kept its colour (its area has no recoloured pixel) weighs 8 */
            int dr = r[k] - or_[k], dg = g[k] - og[k], db = b[k] - ob[k];
            w[k] = (dr < 0 ? -dr : dr) + (dg < 0 ? -dg : dg) + (db < 0 ? -db : db) < 40 ? 8 : 1;
        }
        encode_block(sheet + dst + (block - 8), r, g, b, w);
        done++;
    }
    return done;
}

/* The MULT / NORM container (tools/trails.py items): u32 tag, u32 count, 8 bytes; then
 * chained 16-byte headers (data offset, next header offset, size, 0), offsets from the
 * container's start. */
static const u8 *item(const u8 *base, u32 k)
{
    const u32 *h = (const u32 *)(base + 16);
    u32 cnt = ((const u32 *)base)[1];
    if (k >= cnt)
        return 0;
    for (u32 i = 0; i < k; i++)
        h = (const u32 *)(base + h[1]);
    return base + h[0];
}

/* The sheet whose id is tex: item 8 of the character's .dat, its entries' data start with
 * the id; the pixels follow a 32-byte header. */
static u8 *find_sheet(u8 *dat, u32 tex)
{
    const u8 *norm = item(dat, 8);
    if (!norm)
        return 0;
    u32 cnt = ((const u32 *)norm)[1];
    for (u32 k = 0; k < cnt; k++) {
        const u8 *e = item(norm, k);
        if (e && *(const u32 *)e == tex)
            return (u8 *)e + 32;
    }
    return 0;
}

/* Called from the hooks with the character's .dat buffer (just read, not yet processed)
 * and the character index ([loader+0x260]: 0 Beat, 1 Corn, ...).
 * dir: u32 count, then count x (u32 character index, u32 texture id, u32 table offset,
 * u32 colours offset); offsets from dir. */
int outfit_apply(u8 *dat, u32 index, const u8 *dir)
{
    const u32 *d = (const u32 *)dir;
    int done = 0;
    for (u32 i = 0; i < d[0]; i++) {
        const u32 *e = d + 1 + 4 * i;
        if (e[0] != index)
            continue;
        u8 *sheet = find_sheet(dat, e[1]);
        if (sheet)
            done += recolour(sheet, dir + e[2], (const u32 *)(dir + e[3]));
    }
    return done;
}

/* Engine v2 (docs/outfits_context.md "In-game plan"): the tables are appended to the
 * character's own .dat (the loader reads the whole file, so they arrive in the buffer),
 * 16-aligned after the container's last item:
 *   "OTF1", u32 version 1, u32 table count T, u32 0
 *   T x (u32 texture id, u32 RCL3 table offset, u32 piece map offset, u32 piece count P)
 *   the RCL3 tables; the maps: P x (u8 menu position, u8 mode); offsets from "OTF1"
 * Each piece's colour comes from its menu part's: as is (0), dark (1: x 3 / 10), light
 * (2: towards white by 4 / 10), contrast (3: the near-black rule's details, light grey when
 * the part's colour is near-black, else kept). menu: one u32 0x00RRGGBB per menu position,
 * 0xFFFFFFFF = vanilla. */
char outfit_debug[96] = "OUTF";
u32 outfit_debug_at = 0;

static void debug(int field, int c)
{
    if (outfit_debug_at)
        outfit_debug[outfit_debug_at + field] = (char)c;
}

#define NEAR_BLACK 64
#define CONTRAST_GREY 0xCDCDCDu
#define MAX_PIECES 32

static const u8 *blob_of(const u8 *dat)
{
    const u32 *h = (const u32 *)(dat + 16);
    u32 cnt = ((const u32 *)dat)[1], end = 0;
    for (u32 i = 0; i < cnt; i++) {
        if (h[0] + h[2] > end)
            end = h[0] + h[2];
        h = (const u32 *)(dat + h[1]);
    }
    end = (end + 15) & ~15u;
    const u8 *b = dat + end;
    return b[0] == 'O' && b[1] == 'T' && b[2] == 'F' && b[3] == '1' ? b : 0;
}

static u32 piece_colour(u32 c, int mode)
{
    if (c == 0xFFFFFFFFu)
        return c;
    int r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255;
    if (mode >= 16) {   /* (an enemy's shade: this much of its main part's colour, (mode - 16) / 50, rando.c) */
        r = clamp255(r * (mode - 16) / 50); g = clamp255(g * (mode - 16) / 50); b = clamp255(b * (mode - 16) / 50);
    } else if (mode == 1) {
        r = r * 3 / 10; g = g * 3 / 10; b = b * 3 / 10;
    } else if (mode == 2) {
        r += (255 - r) * 4 / 10; g += (255 - g) * 4 / 10; b += (255 - b) * 4 / 10;
    } else if (mode == 3) {
        int m = r > g ? r : g;
        if (b > m) m = b;
        return m <= NEAR_BLACK ? CONTRAST_GREY : 0xFFFFFFFFu;
    }
    return (u32)r << 16 | (u32)g << 8 | (u32)b;
}

/* menu slot 15 = the trail colour (the editor's "Trail" row; no character uses more than 12
 * outfit slots): set, it recolours the trail texture instead of the randomizer's Trails */
#define TRAIL_SLOT 15

/* the trail colour each character's last load gave its trail texture, complemented (0 = none:
 * vanilla or the randomizer's): the live preview finds the texture by these bytes */
static u32 trail_loaded[32];
static u8 *pv_work;

int outfit_apply2(u8 *dat, const u32 *menu)
{
    extern u32 outfit_state[];
    u32 who = (u32)(menu - outfit_state) / 16, any = 0;
    for (int k = 0; k < 16; k++)
        any |= menu[k] != 0xFFFFFFFFu;
    debug(19, any ? 'c' : 'v');
    debug(22, "0123456789abcdef"[who >> 4 & 15]);
    debug(23, "0123456789abcdef"[who & 15]);
    extern u32 rd_enabled;
    void rando_dat(u8 *dat, u32 c);
    void trail_set(u8 *dat, u32 rgb);
    if (menu[TRAIL_SLOT] != 0xFFFFFFFFu)
        trail_set(dat, menu[TRAIL_SLOT]);
    else if (rd_enabled)   /* (the in-game randomizer's trail colour: rando.c) */
        rando_dat(dat, who);
    if (dat != pv_work && who < 32)
        trail_loaded[who] = ~menu[TRAIL_SLOT];
    const u8 *blob = blob_of(dat);
    if (!blob)
        return 0;
    const u32 *h = (const u32 *)blob;
    int done = 0;
    for (u32 t = 0; t < h[2]; t++) {
        const u32 *e = h + 4 + 4 * t;
        u8 *sheet = find_sheet(dat, e[0]);
        if (!sheet)
            continue;
        const u8 *map = blob + e[2];
        u32 cols[MAX_PIECES];
        for (u32 k = 0; k < e[3] && k < MAX_PIECES; k++)
            cols[k] = piece_colour(menu[map[2 * k]], map[2 * k + 1]);
        done += recolour(sheet, blob + e[1], cols);
    }
    return done;
}

/* outfit_apply2's tables on the sheets of another item list of the .dat (the boss A.KU.MU: Media/Enemy/Akumu.dat item 0
 * holds TypeB's two sheets, its blob = TypeB's; rando.c rando_enemy_dat) */
int outfit_apply_list(u8 *dat, const u32 *menu, u32 list)
{
    const u8 *blob = blob_of(dat), *norm = item(dat, list);
    if (!blob || !norm)
        return 0;
    const u32 *h = (const u32 *)blob;
    int done = 0;
    for (u32 t = 0; t < h[2]; t++) {
        const u32 *e = h + 4 + 4 * t;
        for (u32 j = 0; j < ((const u32 *)norm)[1]; j++) {
            u8 *sheet = (u8 *)item(norm, j);
            if (!sheet || *(const u32 *)sheet != e[0])
                continue;
            const u8 *map = blob + e[2];
            u32 cols[MAX_PIECES];
            for (u32 k = 0; k < e[3] && k < MAX_PIECES; k++)
                cols[k] = piece_colour(menu[map[2 * k]], map[2 * k + 1]);
            done += recolour(sheet + 32, blob + e[1], cols);
            break;
        }
    }
    return done;
}

/* Saving and New Game (docs/outfits_context.md "In-game plan" steps 2-3). Linked with
 * .rodata / .data / .bss in the same flat section (recolour.py link), so globals work.
 *
 * outfit_state: the RAM colour table, OUTFIT_CHARS x MENU_SLOTS u32 (0xFFFFFFFF = vanilla),
 * preset by the build; the load hooks pass &outfit_state[16 x character].
 * The game's save file holds its 3 slots in one signed file (U:\<"JSRF Game Save Data">\
 * JSRFDATA.SAV, exact size checked by fn_46c40), so the outfits go in a second file in the
 * same save folder, JSRFOUTF.SAV: "OUTF", version, then per slot a valid flag + its table.
 * Hooks (recolour.py menu_build, call sites in the save menu fn_67b60 / fn_67a40): after the
 * game reads its file (fn_46a60) read ours; when it encodes slot k (fn_678d0) copy the RAM
 * table into slot k; after it writes its file (fn_678b0) write ours; after it decodes slot k
 * (fn_67940, 0 = loaded, 1 = bad checksum) copy slot k into RAM (a save without our data keeps the current table). New
 * Game (fn_7bc90, after the chapter is set: fn_39c70): every character random. */
#define OUTFIT_CHARS 24
#define MENU_SLOTS 16
#define OUTFIT_MAGIC 0x4654554Fu   /* "OUTF" */
#define STDCALL __attribute__((stdcall))

u32 outfit_state[OUTFIT_CHARS * MENU_SLOTS] = { 0xFFFFFFFFu };

static struct outfit_file {
    u32 magic, version;
    struct { u32 valid; u32 menu[OUTFIT_CHARS * MENU_SLOTS]; } slot[3];
} file;

/* the game's own wrappers (default.xbe; the same addresses in the QS XBE) */
typedef u32 (STDCALL *create_save_t)(const char *root, const u16 *name, u32 disposition, u32 options, char *path, u32 size);
typedef void *(STDCALL *create_file_t)(const char *path, u32 access, u32 share, void *sa, u32 disposition, u32 flags, void *tmpl);
typedef int (STDCALL *rw_t)(void *h, void *buf, u32 n, u32 *done, void *ov);
typedef int (STDCALL *close_t)(void *h);
#define XCreateSaveGame ((create_save_t)0x146fa7)
#define CreateFileA ((create_file_t)0x1455a3)
#define ReadFile ((rw_t)0x145f8b)
typedef u32 (STDCALL *seek_t)(void *h, u32 lo, u32 *hi, u32 method);
#define SetFilePointer ((seek_t)0x14614e)
#define WriteFile ((rw_t)0x146078)
#define CloseHandle ((close_t)0x145585)
#define SAVE_NAME ((const u16 *)0x1f9678)   /* L"JSRF Game Save Data" */

/* Debug status (a build with "debug": the main-menu label shows this text): the build
 * writes the label + " R- S- W- L-- E--" and outfit_debug_at = where " R" starts. R: the
 * file read (n the game's read failed, p no save folder, o open failed, z short read, m bad
 * magic, else the count of valid slots), S: the slot saved, W: the write (n p o z as R, w
 * done), L: the slot loaded + y / n (our data valid or not) / x (the game's load failed),
 * E: XCreateSaveGame's last result (low byte, hex), C: the colours of the character the game
 * last loaded (c chosen / v all vanilla), A: that character's index (hex). */

static int outfit_path(char *path)
{
    char root[4] = { 'U', ':', '\\', 0 };
    u32 e = XCreateSaveGame(root, SAVE_NAME, 3, 0, path, 0x104);   /* 3: open existing */
    debug(15, "0123456789abcdef"[e >> 4 & 15]);
    debug(16, "0123456789abcdef"[e & 15]);
    if (e)
        return 0;
    const char *n = "JSRFOUTF.SAV";
    while (*path)
        path++;
    while ((*path++ = *n++))
        ;
    return 1;
}

static int bad_handle(void *h) { return h == 0 || h == (void *)-1; }

/* the randomizer's own file and slots (rando.c, included at the end; rd_enabled set by its build) */
u32 rd_enabled = 0;
void rando_read_file(int ok);
void rando_write_file(int ok);
void rando_save_slot(u32 slot);
void rando_load_slot(u32 slot, int failed);
void outfit_read_file(int ok)
{
    char path[0x120];
    u32 n = 0;
    if (rd_enabled)
        rando_read_file(ok);
    for (int k = 0; k < 3; k++)
        file.slot[k].valid = 0;
    if (!ok) { debug(2, 'n'); return; }
    if (!outfit_path(path)) { debug(2, 'p'); return; }
    void *h = CreateFileA(path, 0x80000000u, 1, 0, 3, 0x80, 0);
    if (bad_handle(h)) { debug(2, 'o'); return; }
    int r = ReadFile(h, &file, sizeof file, &n, 0);
    if (!r || n != sizeof file || file.magic != OUTFIT_MAGIC) {
        debug(2, !r || n != sizeof file ? 'z' : 'm');
        for (int k = 0; k < 3; k++)
            file.slot[k].valid = 0;
    } else {
        debug(2, '0' + (file.slot[0].valid != 0) + (file.slot[1].valid != 0) + (file.slot[2].valid != 0));
    }
    CloseHandle(h);
}

void outfit_write_file(int ok)
{
    char path[0x120];
    u32 n = 0;
    if (rd_enabled)
        rando_write_file(ok);
    if (!ok) { debug(8, 'n'); return; }
    if (!outfit_path(path)) { debug(8, 'p'); return; }
    file.magic = OUTFIT_MAGIC;
    file.version = 1;
    void *h = CreateFileA(path, 0x40000000u, 0, 0, 2, 0x80, 0);   /* 2: create always */
    if (bad_handle(h)) { debug(8, 'o'); return; }
    debug(8, WriteFile(h, &file, sizeof file, &n, 0) && n == sizeof file ? 'w' : 'z');
    CloseHandle(h);
}

void outfit_save_slot(u32 slot)
{
    if (rd_enabled)
        rando_save_slot(slot);
    debug(5, '0' + (slot < 10 ? slot : 9));
    if (slot >= 3)
        return;
    for (int i = 0; i < OUTFIT_CHARS * MENU_SLOTS; i++)
        file.slot[slot].menu[i] = outfit_state[i];
    file.slot[slot].valid = 1;
}

void outfit_load_slot(u32 slot, int failed)   /* failed: fn_67940's result (0 = loaded, OUTFIT29c) */
{
    int ok = !failed;
    if (rd_enabled)
        rando_load_slot(slot, failed);
    debug(11, '0' + (slot < 10 ? slot : 9));
    debug(12, !ok ? 'x' : slot < 3 && file.slot[slot].valid ? 'y' : 'n');
    if (!ok || slot >= 3 || !file.slot[slot].valid)
        return;
    for (int i = 0; i < OUTFIT_CHARS * MENU_SLOTS; i++)
        outfit_state[i] = file.slot[slot].menu[i];
}

/* The picker page's Randomize (tools/outfit_picker.html randomColour), in integers: 14 %
 * neutral (black V 0.04-0.18, grey 0.3-0.7, white 0.88-1), else hue 0-359 with S and V
 * 0.35-1 (89-255 of 255). */
static u32 rng;

static u32 next(u32 n)
{
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return rng % n;
}

u32 hsv_rgb(u32 h, u32 s, u32 v)
{
    u32 sector = h / 60, f = (h % 60) * 255 / 60;
    u32 p = v * (255 - s) / 255, q = v * (255 - s * f / 255) / 255, t = v * (255 - s * (255 - f) / 255) / 255;
    u32 r, g, b;
    switch (sector) {
    case 0: r = v; g = t; b = p; break;
    case 1: r = q; g = v; b = p; break;
    case 2: r = p; g = v; b = t; break;
    case 3: r = p; g = q; b = v; break;
    case 4: r = t; g = p; b = v; break;
    default: r = v; g = p; b = q; break;
    }
    return r << 16 | g << 8 | b;
}

u32 random_colour(void)
{
    if (next(100) < 14) {
        u32 k = next(3);
        u32 v = k == 0 ? 10 + next(37) : k == 1 ? 77 + next(102) : 224 + next(32);
        return v << 16 | v << 8 | v;
    }
    return hsv_rgb(next(360), 89 + next(167), 89 + next(167));
}

void outfit_new_game(void)
{
    u32 lo, hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
    rng = lo ^ hi << 16 ^ 0x9E3779B9u;
    if (!rng)
        rng = 1;
    for (int i = 0; i < OUTFIT_CHARS * MENU_SLOTS; i++)
        outfit_state[i] = i % MENU_SLOTS == TRAIL_SLOT ? 0xFFFFFFFFu : random_colour();   /* (the trail stays vanilla) */
}

/* ---- The outfit editor (docs/outfits_context.md "In-game plan") ----
 * Opened with Y from Roboy's menu in the Garage (outfit_roboy_input); its pause-menu entry is gone (user
 * 2026-12-14: "remove the outfit and spoiler menus from the pause menus"). The pause hook stays for the map
 * toggles: the pause object's state machine fn_78520 tail-jumps to the menu input fn_79740 (0x78a54); the stub
 * calls outfit_pause(pause object) first and skips the game's input when it returns 1. Drawn with the game's
 * text call fn_3d5d0(x, y, z, ARGB, scale x, scale y, text) (the main-menu label's), on a
 * 640 x 480 screen; the renderer draws at most 319 glyphs a frame, spaces free, shared with
 * the pause menu's own text (fn_3cbc0: cmp 0x13f), and has no '>'.
 * Pad words (executable.md "Pad input"): 0x251ee4 held, 0x251ee8 pressed this frame.
 * The build fills the tables below: per character (index as the .dat name table) its menu
 * parts' names (menu_index order), their count and its display name; the 128 graffiti
 * palette colours (tools/picker_palette.json). The player's character = game slot 0x198
 * (read at level load, fn_51780). */
typedef void (*draw_text_t)(float x, float y, float z, u32 argb, float sx, float sy, const char *text);
#define DRAW_TEXT ((draw_text_t)0x3d5d0)
#define PAD_HELD (*(volatile u32 *)0x251ee4)
#define PAD_PRESSED (*(volatile u32 *)0x251ee8)
#define GAME_PTR (*(u8 **)0x22fce0)
enum { P_START = 0x1, P_BACK = 0x2, P_A = 0x4, P_B = 0x8, P_X = 0x20, P_Y = 0x40, P_LT = 0x100, P_RT = 0x200,
       P_UP = 0x1000, P_DOWN = 0x2000, P_LEFT = 0x4000, P_RIGHT = 0x8000 };
#define NAME_LEN 48
#define ROWS 7          /* (the part list's window: the glyph budget) */
#define NAME_SHOWN 20   /* (a row's name, cut; the whole name of the selected row below) */
#define SEL 0xffd040    /* (the selected row) */

char outfit_names[OUTFIT_CHARS][MENU_SLOTS][NAME_LEN] = { { "x" } };
char outfit_char_names[OUTFIT_CHARS][16] = { "x" };
u8 outfit_counts[OUTFIT_CHARS] = { 1 };
u32 outfit_palette[128] = { 1 };

static int ed_mode;   /* 0 closed, 1 parts, 2 palette grid, 3 HSV sliders */
static int ed_char, ed_row, ed_top, ed_gx, ed_gy, ed_slider, ed_h, ed_s, ed_v, ed_rep;
static u32 ed_orig;   /* (the colour before the grid / sliders: B puts it back) */

static void seed(void)
{
    if (!rng) {
        u32 lo, hi;
        __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi));
        rng = (lo ^ hi << 16 ^ 0x9E3779B9u) | 1;
    }
}

/* the d-pad as pressed this frame, or repeating while held (after 14 frames, every 3) */
static u32 nav(void)
{
    u32 p = PAD_PRESSED & 0xF000, h = PAD_HELD & 0xF000;
    if (p) { ed_rep = 0; return p; }
    if (!h) { ed_rep = 0; return 0; }
    return ++ed_rep > 14 && ed_rep % 3 == 0 ? h : 0;
}

static char *put(char *o, const char *s) { while (*s) *o++ = *s++; *o = 0; return o; }
static char *put_n(char *o, const char *s, int n) { while (*s && n--) *o++ = *s++; *o = 0; return o; }

static char *put_hex(char *o, u32 v)
{
    for (int k = 20; k >= 0; k -= 4)
        *o++ = "0123456789abcdef"[v >> k & 15];
    *o = 0;
    return o;
}

static char *put_num(char *o, int v)
{
    char t[12];
    int n = 0;
    if (v < 0) { *o++ = '-'; v = -v; }
    do t[n++] = (char)('0' + v % 10); while (v /= 10);
    while (n) *o++ = t[--n];
    *o = 0;
    return o;
}

/* (rando.c STATE.TXT: while rd_cap is set, every line drawn is also copied there, the screen's debug text as text) */
static char *rd_cap, *rd_cap_end;
static int rd_mute;   /* (a release's debug lines: captured for STATE.TXT, never drawn) */
static void text(float x, float y, u32 rgb, const char *s)
{
    if (!rd_mute)
        DRAW_TEXT(x, y, 1.1f, 0xFF000000u | rgb, 0.6f, 0.6f, s);
    if (rd_cap) {
        while (*s && rd_cap < rd_cap_end - 3)
            *rd_cap++ = *s++;
        *rd_cap++ = '\r';
        *rd_cap++ = '\n';
        *rd_cap = 0;
    }
}

static void rgb_hsv(u32 c, int *h, int *s, int *v)
{
    int r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255;
    int mx = r > g ? (r > b ? r : b) : (g > b ? g : b), mn = r < g ? (r < b ? r : b) : (g < b ? g : b), d = mx - mn;
    *v = mx;
    *s = mx ? d * 255 / mx : 0;
    if (!d) { *h = 0; return; }
    int hh = mx == r ? 60 * (g - b) / d : mx == g ? 120 + 60 * (b - r) / d : 240 + 60 * (r - g) / d;
    *h = (hh + 360) % 360;
}

/* the editor's rows: the character's outfit slots, then Trail (slot TRAIL_SLOT), Randomize, All vanilla */
static int ed_slot(void) { return ed_row < outfit_counts[ed_char] ? ed_row : TRAIL_SLOT; }
static const char *ed_name(int row) { return row < outfit_counts[ed_char] ? outfit_names[ed_char][row] : "Trail"; }
static u32 *ed_colour(void) { return &outfit_state[ed_char * MENU_SLOTS + ed_slot()]; }

static int player_char(void)
{
    u8 *g = GAME_PTR;
    int c = g ? *(int *)(g + 0x7868 + 0x198 * 4) : 0;
    return c >= 0 && c < OUTFIT_CHARS ? c : 0;
}

/* ---- Live preview (executable.md "Textures in memory", OUTFIT31-31k) ----
 * A loaded character's sheets are D3D textures in the renderer's slots ([0x264f68][slot],
 * Xbox D3D Format +0xc: log2 width bits 20-23, format bits 8-15, 0x0c DXT1); the game filled
 * them with LockRect + a copy per mip level, so the file's layout is the texture's. The
 * player's copies are 256 x 256 = the sheet from mip level 1 (OUTFIT31j); NPC / gang-member
 * copies are 512. While the editor is open the character's .dat is kept (read once from D:,
 * vanilla + our tables); a preview recolours a copy with outfit_apply2 and writes it into
 * every texture whose level 0 matches one of the sheet's levels d = 0-2 (compared in blocks
 * no recolour piece touches: still vanilla in memory), its levels d, d + 1, ... */
typedef void (STDCALL *lock_rect_t)(void *tex, u32 level, u32 *locked, void *rect, u32 flags);
typedef u32 (STDCALL *file_size_t)(void *h, u32 *high);
typedef void *(*new_t)(u32 size);
typedef void (*delete_t)(void *p);
typedef int (*sprintf_t)(char *out, const char *fmt, ...);
#define LockRect ((lock_rect_t)0x18e630)
#define GetFileSize ((file_size_t)0x1463c6)
#define operator_new ((new_t)0x4a8f0)
#define operator_delete ((delete_t)0x4a900)
#define game_sprintf ((sprintf_t)0x145ccb)
#define DAT_PATH ((const char *)0x1c76d8)     /* "D:\Media\Player\%s.dat" (the loader's) */
#define NAME_TABLE ((const char **)0x1ee5f8)
#define TEX_SLOTS (*(void ***)0x264f68)
#define SLOTS 500

static u8 *pv_dat, *pv_work;
static u32 pv_size, pv_last = 0xFEFEFEFEu;
static int pv_char = -1, pv_seen = -1, pv_wait;

static void pv_free(void)
{
    if (pv_dat) operator_delete(pv_dat);
    if (pv_work) operator_delete(pv_work);
    pv_dat = pv_work = 0;
    pv_char = -1;
}

static int pv_load(int ch)
{
    char path[128];
    u32 n = 0;
    if (pv_char == ch)
        return 1;
    pv_free();
    game_sprintf(path, DAT_PATH, NAME_TABLE[ch]);
    void *h = CreateFileA(path, 0x80000000u, 1, 0, 3, 0x80, 0);
    if (bad_handle(h))
        return 0;
    pv_size = GetFileSize(h, 0);
    pv_dat = operator_new(pv_size);
    pv_work = operator_new(pv_size);
    int ok = pv_dat && pv_work && ReadFile(h, pv_dat, pv_size, &n, 0) && n == pv_size && blob_of(pv_dat);
    CloseHandle(h);
    if (!ok) {
        pv_free();
        return 0;
    }
    pv_char = ch;
    return 1;
}

static u32 level_off(u32 size, u32 block, u32 d)
{
    u32 off = 0;
    for (u32 k = 0; k < d; k++) {
        u32 nb = (size >> k) / 4 ? (size >> k) / 4 : 1;
        off += nb * nb * block;
    }
    return off;
}

/* does tex's level 0 hold the sheet's level d? (up to 6 untouched, non-blank blocks: level 0
 * not in the table's entries, smaller levels not in its mip list; both sorted by offset) */
static int match_level(u32 *tex, const u8 *van, const u8 *rcl, u32 size, u32 d)
{
    const u32 *h = (const u32 *)rcl;
    u32 entries = h[2], block = h[3], parts = h[1], mips = h[4];
    const u8 *ent = rcl + 20 + 4 * parts, *list = d ? ent + 8 * entries : ent;
    u32 stride = d ? 20 : 8, count = d ? mips : entries;
    u32 base = level_off(size, block, d), nb = (size >> d) / 4 ? (size >> d) / 4 : 1, end = base + nb * nb * block;
    u32 offs[6], n = 0, e = 0;
    for (u32 o = base; o < end && n < 6; o += block * 37) {
        while (e < count && *(const u32 *)(list + stride * e) < o) e++;
        if (e < count && *(const u32 *)(list + stride * e) == o)
            continue;
        u32 nz = 0;
        for (u32 b = 0; b < block; b++) nz |= van[o + b];
        if (nz) offs[n++] = o;
    }
    u32 locked[2] = { 0, 0 };
    if (n < 3)
        return 0;
    LockRect(tex, 0, locked, 0, 0);
    const u8 *t = (const u8 *)locked[1];
    if (!t)
        return 0;
    for (u32 k = 0; k < n; k++)
        for (u32 b = 0; b < block; b++)
            if (t[offs[k] - base + b] != van[offs[k] + b])
                return 0;
    return 1;
}

/* the trail (32 x 32 DXT1, one level, rando.c trail_tex) is recoloured whole, so no block stays
 * vanilla to match on: tr_exp = its bytes as the last load left them (trail_loaded) */
#define TRAIL_BYTES 512
static u8 *trail_tex(u8 *d);
void rando_trail_recolour(u8 *t, u32 rgb);
void rando_dat(u8 *dat, u32 c);
static u8 tr_exp[TRAIL_BYTES];

static int trail_expect(int ch)
{
    u8 *v = trail_tex(pv_dat), *w = trail_tex(pv_work);
    u32 c = ~trail_loaded[ch];
    if (!v || !w)
        return 0;
    if (c != 0xFFFFFFFFu)
        rando_trail_recolour(w, c);
    else if (rd_enabled)
        rando_dat(pv_work, ch);
    for (int i = 0; i < TRAIL_BYTES; i++) {
        tr_exp[i] = w[i];
        w[i] = v[i];
    }
    return 1;
}

static int trail_preview(int ch)
{
    u8 *w = trail_tex(pv_work);
    int done = 0;
    for (u32 slot = 0; slot < SLOTS; slot++) {
        u32 *tex = (u32 *)TEX_SLOTS[slot], locked[2] = { 0, 0 }, i = 0;
        if (!tex || (tex[3] >> 8 & 0xff) != 0x0c || (tex[3] >> 20 & 15) != 5)
            continue;
        LockRect(tex, 0, locked, 0, 0);
        u8 *t = (u8 *)locked[1];
        while (t && i < TRAIL_BYTES && t[i] == tr_exp[i]) i++;
        if (i < TRAIL_BYTES)
            continue;
        for (i = 0; i < TRAIL_BYTES; i++)
            t[i] = w[i];
        done++;
    }
    if (done)
        trail_loaded[ch] = ~outfit_state[ch * MENU_SLOTS + TRAIL_SLOT];
    return done;
}

static int outfit_preview(int ch)
{
    if (!pv_load(ch) || !TEX_SLOTS)
        return 0;
    for (u32 i = 0; i < pv_size / 4; i++)
        ((u32 *)pv_work)[i] = ((u32 *)pv_dat)[i];
    int trail = ch < 32 && trail_expect(ch);
    outfit_apply2(pv_work, &outfit_state[ch * MENU_SLOTS]);
    const u32 *h = (const u32 *)blob_of(pv_work);
    int done = 0;
    for (u32 t = 0; t < h[2]; t++) {
        const u32 *e = h + 4 + 4 * t;
        u8 *pix = find_sheet(pv_work, e[0]);
        const u8 *van = find_sheet(pv_dat, e[0]), *rcl = blob_of(pv_dat) + e[1];
        if (!pix || !van)
            continue;
        u32 size = *(u32 *)(pix - 32 + 0x14), levels = *(u32 *)(pix - 32 + 0x1c), block = ((const u32 *)rcl)[3];
        u32 lg = 0;
        while ((1u << lg) < size) lg++;
        if (!levels) levels = 1;
        for (u32 slot = 0; slot < SLOTS; slot++) {
            u32 *tex = (u32 *)TEX_SLOTS[slot];
            if (!tex || (tex[3] >> 8 & 0xff) != (block == 8 ? 0x0c : 0x0e))
                continue;
            u32 lw = tex[3] >> 20 & 15;
            if (lw > lg || lg - lw > 2 || !match_level(tex, van, rcl, size, lg - lw))
                continue;
            u32 d = lg - lw;
            for (u32 k = d; k < levels && (size >> k); k++) {   /* sheet level k -> texture level k - d */
                u32 nb = (size >> k) / 4 ? (size >> k) / 4 : 1, bytes = nb * nb * block, off = level_off(size, block, k);
                u32 locked[2] = { 0, 0 };
                LockRect(tex, k - d, locked, 0, 0);
                if (locked[1])
                    for (u32 b = 0; b < bytes; b++)
                        ((u8 *)locked[1])[b] = pix[off + b];
            }
            done++;
        }
    }
    if (trail)
        done += trail_preview(ch);
    return done;
}

/* preview the editor's character when its colours changed (at most every 4 frames while
 * browsing; not on merely switching characters) */
static void preview_now(int force)
{
    u32 sum = 0;
    for (int i = 0; i < MENU_SLOTS; i++)
        sum = sum * 31 + outfit_state[ed_char * MENU_SLOTS + i];
    if (ed_char != pv_seen) {
        pv_seen = ed_char;
        pv_last = sum;
        return;
    }
    if (sum == pv_last || (!force && pv_wait > 0))
        return;
    pv_last = sum;
    pv_wait = 4;
    outfit_preview(ed_char);
}

/* the colour a row shows: its slot, or for an unset Trail the randomizer's (rando.c) */
u32 rando_trail_base(u32 c);
static u32 ed_shown(int slot)
{
    u32 c = outfit_state[ed_char * MENU_SLOTS + slot];
    return c == 0xFFFFFFFFu && slot == TRAIL_SLOT && rd_enabled ? rando_trail_base(ed_char) : c;
}

static void box(float x, float y, float w, float h, u32 argb);   /* (rando.c: a solid quad under the text) */

/* the editor is centred (user: the pause menu's own text, "CHANGE MAP", showed through on the
 * left): the part list / sliders as a block from ED_X, the other lines centred on x 320 (ctext:
 * ~8 px a character at the editor's size) */
#define ED_X 216
#define ED_CHAR_W 8.0f

static void ctext(float y, u32 rgb, const char *s)
{
    int n = 0;
    while (s[n]) n++;
    text(320.0f - ED_CHAR_W * n / 2, y, rgb, s);
}

static void draw_editor(void)
{
    char line[96], *o;
    int n = outfit_counts[ed_char];
    /* a dark backdrop (user: easier to read), as tall as the mode's text: the part list / the
     * palette / the HSV sliders */
    box(72.0f, 54.0f, 496.0f, ed_mode == 1 ? 214.0f : ed_mode == 2 ? 244.0f : 172.0f, 0xF0000000u);   /* (darker than the panel's: user) */
    o = put(line, "OUTFIT  ");
    o = put(o, outfit_char_names[ed_char]);
    *o = 0;
    ctext(64, 0xffffff, line);
    if (ed_mode == 1) {
        if (ed_row < ed_top) ed_top = ed_row;
        if (ed_row >= ed_top + ROWS) ed_top = ed_row - ROWS + 1;
        for (int i = ed_top; i < n + 3 && i < ed_top + ROWS; i++) {
            float y = 86 + 16 * (i - ed_top);
            if (i > n) {
                text(ED_X, y, i == ed_row ? SEL : 0xa08040, i == n + 1 ? "Randomize" : "All vanilla");
                continue;
            }
            put_n(line, ed_name(i), NAME_SHOWN);
            text(ED_X, y, i == ed_row ? SEL : 0xffffff, line);
            u32 c = ed_shown(i < n ? i : TRAIL_SLOT);
            text(ED_X + 190, y, c == 0xFFFFFFFFu ? 0x606060 : c, c == 0xFFFFFFFFu ? "-" : "###");
        }
        float y = 86 + 16 * ROWS + 8;
        if (ed_top + ROWS < n + 3)
            text(ED_X, y - 8, 0x808080, "...");
        if (ed_row <= n) {
            const char *nm = ed_name(ed_row);
            int len = 0;
            while (nm[len]) len++;
            if (len > NAME_SHOWN)
                ctext(y + 8, 0xc0c0c0, nm);
            u32 c = ed_shown(ed_slot());
            if (c == 0xFFFFFFFFu) put(line, "vanilla"); else put_hex(line, c);
            ctext(y + 24, 0xc0c0c0, line);
        }
        ctext(y + 44, 0x909090, "A colour  X vanilla  LT RT character  B close");
        return;
    }
    put_n(line, ed_name(ed_row), 40);
    ctext(82, 0xc0c0c0, line);
    if (ed_mode == 2) {
        for (int y = 0; y < 8; y++)
            for (int x = 0; x < 16; x++)
                text(112 + 26 * x, 104 + 18 * y, outfit_palette[y * 16 + x], x == ed_gx && y == ed_gy ? "@" : "#");
        u32 c = outfit_palette[ed_gy * 16 + ed_gx];
        text(ED_X + 40, 254, c, "#####");
        put_hex(line, c);
        text(ED_X + 130, 254, 0xc0c0c0, line);
        ctext(276, 0x909090, "A pick  X fine HSV  B back");
        return;
    }
    static const char *names[3] = { "Hue", "Sat", "Bright" };
    int val[3] = { ed_h, ed_s, ed_v }, max[3] = { 359, 255, 255 };
    for (int k = 0; k < 3; k++) {
        float y = 108 + 22 * k;
        text(ED_X, y, k == ed_slider ? SEL : 0xffffff, names[k]);
        o = line;
        for (int j = 0; j < 16; j++)
            *o++ = j * max[k] < val[k] * 16 ? '#' : '-';
        *o++ = ' ';
        put_num(o, val[k]);
        text(ED_X + 80, y, k == ed_slider ? SEL : 0xffffff, line);
    }
    u32 c = hsv_rgb((u32)ed_h, (u32)ed_s, (u32)ed_v);
    text(ED_X + 40, 182, c, "#####");
    put_hex(line, c);
    text(ED_X + 130, 182, 0xc0c0c0, line);
    ctext(204, 0x909090, "Up Down slider  Left Right change  A ok  B back");
}

/* the editor's input and drawing, one frame; 1 = it took the input */
static int editor_frame(void)
{
    u32 p = PAD_PRESSED, d = nav();
    int n = outfit_counts[ed_char];
    if (pv_wait > 0)
        pv_wait--;
    if (ed_mode == 1) {
        if (p & (P_B | P_Y | P_START)) {
            ed_mode = 0;
            pv_free();
            return 1;
        }
        if (p & (P_LT | P_RT)) {
            ed_char = (ed_char + (p & P_RT ? 1 : OUTFIT_CHARS - 1)) % OUTFIT_CHARS;
            ed_row = ed_top = 0;
        }
        if (d & P_UP) ed_row = (ed_row + n + 2) % (n + 3);
        if (d & P_DOWN) ed_row = (ed_row + 1) % (n + 3);
        if (p & P_A) {
            if (ed_row == n + 1) {   /* Randomize this character (the trail too) */
                seed();
                for (int i = 0; i < n; i++)
                    outfit_state[ed_char * MENU_SLOTS + i] = random_colour();
                outfit_state[ed_char * MENU_SLOTS + TRAIL_SLOT] = random_colour();
            } else if (ed_row == n + 2) {
                for (int i = 0; i < MENU_SLOTS; i++)
                    outfit_state[ed_char * MENU_SLOTS + i] = 0xFFFFFFFFu;
            } else {   /* the palette, at the colour closest to the current one */
                u32 c = ed_shown(ed_slot());
                int best = 0, bd = 0x7fffffff;
                for (int k = 0; c != 0xFFFFFFFFu && k < 128; k++) {
                    u32 q = outfit_palette[k];
                    int dr = (int)(q >> 16 & 255) - (int)(c >> 16 & 255), dg = (int)(q >> 8 & 255) - (int)(c >> 8 & 255),
                        db = (int)(q & 255) - (int)(c & 255), dd = dr * dr + dg * dg + db * db;
                    if (dd < bd) { bd = dd; best = k; }
                }
                ed_gx = best % 16;
                ed_gy = best / 16;
                ed_orig = *ed_colour();
                ed_mode = 2;
            }
        }
        if ((p & P_X) && ed_row <= n)
            *ed_colour() = 0xFFFFFFFFu;
    } else if (ed_mode == 2) {
        if (d & P_LEFT) ed_gx = (ed_gx + 15) % 16;
        if (d & P_RIGHT) ed_gx = (ed_gx + 1) % 16;
        if (d & P_UP) ed_gy = (ed_gy + 7) % 8;
        if (d & P_DOWN) ed_gy = (ed_gy + 1) % 8;
        *ed_colour() = outfit_palette[ed_gy * 16 + ed_gx];   /* (live: the hovered colour) */
        if (p & P_A) ed_mode = 1;
        else if (p & P_X) {
            rgb_hsv(*ed_colour(), &ed_h, &ed_s, &ed_v);
            ed_slider = 0;
            ed_mode = 3;
        } else if (p & P_B) { *ed_colour() = ed_orig; ed_mode = 1; }
    } else {
        int step = ed_rep > 40 ? 8 : ed_rep > 14 ? 3 : 1;
        int *val = ed_slider == 0 ? &ed_h : ed_slider == 1 ? &ed_s : &ed_v, max = ed_slider ? 255 : 359;
        if (d & P_UP) ed_slider = (ed_slider + 2) % 3;
        if (d & P_DOWN) ed_slider = (ed_slider + 1) % 3;
        if (d & P_LEFT) *val = *val - step < 0 ? 0 : *val - step;
        if (d & P_RIGHT) *val = *val + step > max ? max : *val + step;
        *ed_colour() = hsv_rgb((u32)ed_h, (u32)ed_s, (u32)ed_v);   /* (live) */
        if (p & P_A) ed_mode = 1;
        else if (p & P_B) { *ed_colour() = ed_orig; ed_mode = 1; }
    }
    preview_now(ed_mode == 1);
    draw_editor();
    return 1;
}

static void open_editor(void)
{
    ed_mode = 1;
    ed_char = player_char();
    ed_row = ed_top = 0;
    pv_seen = -1;
    draw_editor();
}

#define OUTFIT_HINT_X 500

void rando_map_labels_pause(void);   /* (rando.c: RS / LS / White, the pause map's exit names / souls / tags on / off) */
int rando_map_rows_shown(void);   /* (rando.c: the pause map's left panel shows the hint rows, PM3) */

int outfit_pause(u8 *pause)
{
    (void)pause;
    if (!rd_enabled)
        return 0;
    rando_map_labels_pause();
    if (!rando_map_rows_shown())
        text(OUTFIT_HINT_X, 440, SEL, "RS: Map names");   /* (bottom right: the randomizer's debug lines are at the left, user) */
    return 0;
}

/* Roboy's menu in the Garage (the menu you get talking to Roboy; its update fn_75a30 ends in
 * `jmp fn_77000`, the menu's input: A selects (fn_75e90: entry 2 = Graffiti, game slot 0x1a7),
 * B goes back; the build points that jump here). [+0xa0] = the page (0 = the top menu),
 * [+0xa4] = input on. On the top menu Y opens the outfit editor; while it is open Roboy's input
 * is skipped. The hint is dark: the menu is yellow. (OUTFIT34 / 36 hooked the Graffiti
 * sub-menu instead, vtable 0x1da300 [1].) Plain XBE only (the QS XBE crashes in Roboy's menu). */
typedef void (__attribute__((thiscall)) *input_t)(void *self);
#define ROBOY_INPUT ((input_t)0x77000)
#define ROBOY_HINT 0x181818

void __attribute__((thiscall)) outfit_roboy_input(void *self)
{
    int top = *(u32 *)((u8 *)self + 0xa0) == 0 && *(u32 *)((u8 *)self + 0xa4) != 0;
    if (ed_mode) {
        editor_frame();
        return;
    }
    if (top && (PAD_PRESSED & P_Y)) {
        open_editor();
        return;
    }
    if (top)
        text(OUTFIT_HINT_X, 440, ROBOY_HINT, "Y: Outfit");
    ROBOY_INPUT(self);
}

/* every frame of a mission, gameplay and pause (hook 0x5bbb0) */
void outfit_frame(void)
{
}

#include "rando.c"
