/* The panel's backdrop, file opens, free memory, the cache partitions. A part of rando.c, which includes them all in order (one unit). */

/* the panel's backdrop (IG29's screen fade covered the text too): one 2-byte glyph, "・" (font list
 * 0x1f7088 index 1367: page 3, row 14, column 18; 26 x 26 cells, UV 26 / 512), scaled to the box and
 * its UVs pinned to one solid texel of the page (jetfont.dat item 3: the middle of a 3 x 3 block of full alpha; the
 * dot's own centre, until 2026-12-14, is only 72 % opaque: 0xF0 drew 67 % black, user "doesn't seem darker"). The text
 * renderer (object 0x1166, fn_3c2xx) draws the 2-byte pages before the 1-byte (ASCII) ones, so the
 * panel's text lands on top. Records: count [obj + 0x48 + 4 (cur 0x9614 + page)], 48-byte record at
 * obj + cur 0x25850 + 48 (320 page + n) + 0x70 (+0x18..+0x24 = u0, v0, u1, v1), cur = [obj + 0x4b130] */
#define TEXT_OBJ 0x1166
#define BOX_PAGE 3
#define BOX_U (355.5f / 512.0f)
#define BOX_V (17.5f / 512.0f)
#define PN_BACKDROP 0xF0000000u   /* (94 % black, as the outfit editor; was 0xC0, 75 %: user, 2026-12-14) */
static void box(float x, float y, float w, float h, u32 argb)
{
    u8 *t = game_object(TEXT_OBJ);
    if (!t)
        return;
    u32 cur = *(u32 *)(t + 0x4b130);
    u32 *cnt = (u32 *)(t + 0x48 + 4 * (cur * 0x9614 + BOX_PAGE));
    u32 n = *cnt;
    DRAW_TEXT(x, y, 1.1f, argb, w / 26.0f, h / 26.0f, "\x81\x45");
    if (*cnt != n + 1)
        return;
    float *r = (float *)(t + cur * 0x25850 + 48 * (320 * BOX_PAGE + n) + 0x70);
    r[6] = r[8] = BOX_U;
    r[7] = r[9] = BOX_V;
}

/* the game update (hook 0x136c4): the build's label in menus, the panel / its hint on the title */
/* the open log (a diagnostic, spec "open_log"; user: a real Xbox showed "a problem with the disc"
 * on the Now Loading after the Garage): hook 0x1455a3 (CreateFileA) -> rando_open, which opens
 * through the trampoline (the original's first 6 bytes + a jump back). The last 32 opens (+ ok,
 * - failed, the path) go to T:\JSRFLOG.TXT (E:\TDATA\5345000a) after every failed one. */
u32 rd_open_tramp = 0;
static char rd_open_ring[32][60];
static char rd_open_buf[32 * 62];
static u32 rd_open_n;

void *STDCALL rando_open(const char *p, u32 a, u32 s, void *sa, u32 d, u32 f, void *t)
{
    create_file_t open = (create_file_t)rd_open_tramp;
    void *h = open(p, a, s, sa, d, f, t);
    char *e = rd_open_ring[rd_open_n++ % 32];
    *e++ = bad_handle(h) ? '-' : '+';
    for (int i = 0; i < 57 && p && p[i]; i++)
        *e++ = p[i];
    *e = 0;
    if (!bad_handle(h))
        return h;
    u32 n = 0, w = 0;
    for (u32 k = rd_open_n > 32 ? rd_open_n - 32 : 0; k < rd_open_n; k++) {
        for (const char *q = rd_open_ring[k % 32]; *q; q++)
            rd_open_buf[n++] = *q;
        rd_open_buf[n++] = '\r';
        rd_open_buf[n++] = '\n';
    }
    void *L = open("T:\\JSRFLOG.TXT", 0x40000000u, 0, 0, 2, 0x80, 0);
    if (!bad_handle(L)) {
        WriteFile(L, rd_open_buf, n, &w, 0);
        CloseHandle(L);
    }
    return h;
}

/* free memory (user, IG61b_loadlog: the disc error after the Garage tutorial = a 2.1 MB buffer that didn't fit;
 * shown on the debug block to measure each feature's cost; kernel_mem.h). rd_mem_free = the available
 * physical memory (KB), rd_mem_low its lowest since the last mission read, rd_mem_boot since boot */
#include "../kernel_mem.h"
static mm_query_t rd_mm_query;
static int rd_mm_tried;
u32 rd_mem_free, rd_mem_low = 0xFFFFFFFFu, rd_mem_boot = 0xFFFFFFFFu;

static void mem_poll(void)
{
    if (!rd_mm_tried) {
        rd_mm_tried = 1;
        mm_find(&rd_mm_query);
    }
    struct mm_stats st = { sizeof st, 0, 0, 0, 0, 0, 0, 0, 0 };
    if (!rd_mm_query || rd_mm_query(&st))
        return;
    rd_mem_free = st.avail * 4;
    if (rd_mem_free < rd_mem_low)
        rd_mem_low = rd_mem_free;
    if (rd_mem_free < rd_mem_boot)
        rd_mem_boot = rd_mem_free;
}

static char *rd_mem_line(char *o)
{
    if (!rd_mm_query)
        return put(o, "MEM ?");
    o = put_num(put(o, "MEM "), (int)rd_mem_free);
    o = put_num(put(o, " low "), (int)rd_mem_low);
    o = put_num(put(o, " boot "), (int)rd_mem_boot);
    return put(o, " KB");
}

/* the load-failure log (a diagnostic, spec "open_log"; user, IG61_release: the disc error after the Garage
 * tutorial, now and then, xemu and the Xbox; executable.md "When the disc error shows"): hook 0x25fcd,
 * fn_25dd0's failed start (inc [obj7 + 0x180]); obj = the loader, size = edi (the buffer's size when the
 * VirtualAlloc failed), path = its first argument. Kind: O the open failed ([obj + 0x60] = -1), M the
 * buffer's VirtualAlloc ([[obj + 0x5c]] = 0), R the read; err = GetLastError (fn_146401). The last 8
 * show in the disc error's text; every failure (the first 64) rewrites T:\JSRFLOG.TXT with them */
typedef u32 (STDCALL *last_error_t)(void);
#define GetLastError ((last_error_t)0x146401)
struct rd_fail { char kind; u32 err, size, mem; char path[44]; };
static struct rd_fail rd_fails[8];
static u32 rd_fail_n;

static char *rd_fail_line(char *o, const struct rd_fail *f)
{
    *o++ = f->kind;
    *o++ = ' ';
    o = put_hex8(o, f->err);
    *o++ = ' ';
    o = put_num(o, (int)f->size);
    *o++ = ' ';
    o = put_num(o, (int)f->mem);
    o = put(o, "KB ");
    return put(o, f->path);
}

/* foreign cache files (every build; user 2026-12-02: a tester on Cxbx, fresh patcher run, uncleared cache: 0241 read
 * as '?', so "Win all 3 fights" never completed; executable.md "Foreign cache files"). fn_25dd0 opens a D: file from
 * its Z: copy whenever one exists (FindFirstFile on the Z: path, 0x25e76), whatever the cache tables list: the tables
 * only decide what gets copied there. So a cache filled by another version / region / mod feeds its files into ours.
 * Hook 0x25df4 (the `cmp byte [path],'D'`, recolour.py RANDO_HOOKS "zcache"): the Z: try only for the files our
 * shipped tables list (rd_zok: the vanilla tables' paths minus every file the build ships edited, lower case, without
 * "d:\media\", NUL-separated, an empty string ends; filled into the XBE by rando_ingame.py build, zcache_fill);
 * everything else comes from the disc. Unfilled (the marker still there): vanilla behaviour. */
char rd_zok[10240] = "ZCACHE-ALLOW-LIST";
u32 rd_zdenied;   /* (the debug count: Z: tries refused) */

int rando_zcache(const char *p)
{
    if (!p || p[0] != 'D')
        return 0;
    if (rd_zok[0] == 'Z')   /* (not filled: as vanilla) */
        return 1;
    static const char pre[] = ":\\media\\";
    int i = 0;
    for (; pre[i]; i++) {
        char c = p[1 + i];
        if (c >= 'A' && c <= 'Z')
            c += 32;
        if (c != pre[i]) {
            rd_zdenied++;
            return 0;
        }
    }
    const char *q = p + 1 + i;
    for (const char *e = rd_zok; *e; ) {
        int k = 0;
        for (;; k++) {
            char c = q[k];
            if (c >= 'A' && c <= 'Z')
                c += 32;
            if (c != e[k])
                break;
            if (!c)
                return 1;
        }
        while (*e)
            e++;
        e++;
    }
    rd_zdenied++;
    return 0;
}

void rando_load_fail(u8 *obj, u32 size, const char *path)
{
    u32 err = GetLastError();
    struct rd_fail *f = &rd_fails[rd_fail_n++ % 8];
    void *h = *(void **)(obj + 0x60);
    u8 **buf = *(u8 ***)(obj + 0x5c);
    f->kind = bad_handle(h) ? 'O' : buf && !*buf ? 'M' : 'R';
    f->err = err;
    f->size = size;
    mem_poll();
    f->mem = rd_mem_free;
    u32 len = 0;
    while (path && path[len])
        len++;
    put_n(f->path, path ? path + (len > 43 ? len - 43 : 0) : "?", 43);
    if (rd_fail_n > 64)
        return;
    u32 n = 0, w = 0;
    for (u32 k = rd_fail_n > 8 ? rd_fail_n - 8 : 0; k < rd_fail_n; k++) {
        char *e = rd_fail_line(rd_open_buf + n, &rd_fails[k % 8]);
        n = (u32)(e - rd_open_buf);
        rd_open_buf[n++] = '\r';
        rd_open_buf[n++] = '\n';
    }
    void *L = CreateFileA("T:\\JSRFFAIL.TXT", 0x40000000u, 0, 0, 2, 0x80, 0);
    if (!bad_handle(L)) {
        WriteFile(L, rd_open_buf, n, &w, 0);
        CloseHandle(L);
    }
}
