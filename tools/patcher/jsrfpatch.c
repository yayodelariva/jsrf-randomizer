/* JSRF mod patcher: builds the mod's game from the tester's own JSRF (USA, Europe or Japan), an ISO or an
 * extracted folder: a JSRF-Rando folder (default.xbe + Media: Xbox, Cxbx-Reloaded) or a JSRF-Rando.iso (xemu).
 * The patch (tools/patch_kit.py's format) is appended to this exe (tail: u64 offset, "JPKEXE01"), or a .jsrfpatch
 * file is given as the third argument. Plain C, no libraries but Windows' own:
 *   x86_64-w64-mingw32-gcc -O2 -mwindows -o jsrfpatch.exe jsrfpatch.c res.o -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -lwinhttp
 *
 *   Windows: a window (dragging the game onto the exe fills it in).
 *   Other systems (tests): jsrfpatch [--iso] [game folder or ISO] [output folder or ISO] [patch file]
 */
#define _FILE_OFFSET_BITS 64
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef _WIN32
#include <strings.h>
#endif
#include <ctype.h>
#include <sys/stat.h>
#include <dirent.h>
#include <stdarg.h>
#include <setjmp.h>
#include <time.h>
#ifdef _WIN32
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600
#endif
#include <windows.h>
#define fseek64 _fseeki64
#define ftell64 _ftelli64
#define SEP '\\'
#else
#include <unistd.h>
#define fseek64 fseeko
#define ftell64 ftello
#define SEP '/'
#endif

/* ---- paths: UTF-8 everywhere, any length (user, 2026-11-20: "make very long paths and foreign characters work").
 * Windows: each file call converts the path to UTF-16, makes it absolute and adds \\?\ (\\?\UNC\ for \\server\share),
 * which lifts the 260-character limit; the window gives and shows UTF-8. Elsewhere: the plain calls. */
#define PLEN 32768
static unsigned long sys_err;   /* (why the last file call failed: Windows' error code, errno elsewhere) */
static const char *jsep(const char *dir)   /* ("\\" to join dir and a name, "" when dir ends with one: D:\\) */
{
    size_t n = strlen(dir);
    static const char sep[2] = { SEP, 0 };
    return n && (dir[n - 1] == SEP || dir[n - 1] == '/') ? "" : sep;
}   /* (a path's bytes: Windows' longest path is 32,767 UTF-16 characters) */
#ifdef _WIN32
static wchar_t *u_wide(const char *s, int full)   /* (malloc'd; full: absolute, with \\?\) */
{
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, 0, 0);
    wchar_t *w = malloc((size_t)(n > 0 ? n : 1) * sizeof *w);
    if (n <= 0 || !MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n)) w[0] = 0;
    if (!full || !w[0] || !wcsncmp(w, L"\\\\?\\", 4)) return w;
    DWORD m = GetFullPathNameW(w, 0, 0, 0);
    if (!m) return w;
    wchar_t *f = malloc((m + 1) * sizeof *f), *o = malloc((m + 9) * sizeof *o);
    if (!GetFullPathNameW(w, m + 1, f, 0)) { free(f); free(o); return w; }
    if (f[0] == '\\' && f[1] == '\\') { wcscpy(o, L"\\\\?\\UNC\\"); wcscat(o, f + 2); }   /* (\\server\share) */
    else { wcscpy(o, L"\\\\?\\"); wcscat(o, f); }
    free(f);
    free(w);
    return o;
}
static char *u_utf8(const wchar_t *w)   /* (malloc'd) */
{
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, 0, 0, 0, 0);
    char *s = malloc(n > 0 ? n : 1);
    if (n <= 0 || !WideCharToMultiByte(CP_UTF8, 0, w, -1, s, n, 0, 0)) s[0] = 0;
    return s;
}
static FILE *u_fopen(const char *path, const char *mode)
{
    wchar_t *w = u_wide(path, 1), wm[8];
    int i = 0;
    for (; mode[i] && i < 7; i++) wm[i] = (wchar_t)mode[i];
    wm[i] = 0;
    FILE *f = _wfopen(w, wm);
    if (!f) sys_err = GetLastError();
    free(w);
    return f;
}
static int u_kind(const char *path)   /* 0: nothing there, 1: a file, 2: a folder */
{
    wchar_t *w = u_wide(path, 1);
    DWORD a = GetFileAttributesW(w);
    free(w);
    return a == INVALID_FILE_ATTRIBUTES ? 0 : a & FILE_ATTRIBUTE_DIRECTORY ? 2 : 1;
}
static int u_mkdir(const char *path)
{
    wchar_t *w = u_wide(path, 1);
    int r = CreateDirectoryW(w, 0) ? 0 : -1;
    if (r) sys_err = GetLastError();
    free(w);
    return r;
}
static int u_rmdir(const char *path) { wchar_t *w = u_wide(path, 1); int r = RemoveDirectoryW(w) ? 0 : -1; free(w); return r; }
static int u_remove(const char *path) { wchar_t *w = u_wide(path, 1); int r = DeleteFileW(w) ? 0 : -1; free(w); return r; }
typedef struct { HANDLE h; WIN32_FIND_DATAW d; int first; char *name; } u_dir;
static u_dir *u_opendir(const char *path)
{
    size_t n = strlen(path);
    char *pat = malloc(n + 3);
    snprintf(pat, n + 3, "%s\\*", path);
    wchar_t *w = u_wide(pat, 1);
    free(pat);
    u_dir *d = calloc(1, sizeof *d);
    d->h = FindFirstFileW(w, &d->d);
    free(w);
    if (d->h == INVALID_HANDLE_VALUE) { free(d); return 0; }
    d->first = 1;
    return d;
}
static const char *u_readdir(u_dir *d)   /* (the next name, UTF-8; 0 at the end) */
{
    if (!d->first && !FindNextFileW(d->h, &d->d)) return 0;
    d->first = 0;
    free(d->name);
    d->name = u_utf8(d->d.cFileName);
    return d->name;
}
static void u_closedir(u_dir *d) { FindClose(d->h); free(d->name); free(d); }
#else
#include <errno.h>
static FILE *u_fopen(const char *path, const char *mode) { FILE *f = fopen(path, mode); if (!f) sys_err = (unsigned long)errno; return f; }
static int u_kind(const char *path) { struct stat st; return stat(path, &st) ? 0 : S_ISDIR(st.st_mode) ? 2 : 1; }
static int u_mkdir(const char *path) { int r = mkdir(path, 0777); if (r) sys_err = (unsigned long)errno; return r; }
#define u_rmdir rmdir
#define u_remove remove
typedef DIR u_dir;
#define u_opendir opendir
static const char *u_readdir(u_dir *d) { struct dirent *e = readdir(d); return e ? e->d_name : 0; }
#define u_closedir closedir
#endif

static int interactive;

/* messages: the console, or the window's log (gui_log, below) */
static int gui;
static void gui_log(const char *text);
static void gui_progress(int permille);
static void say(const char *fmt, ...)
{
    char b[8192];
    va_list a;
    va_start(a, fmt);
    vsnprintf(b, sizeof b, fmt, a);
    va_end(a);
    if (gui) gui_log(b);
    else fputs(b, stdout);
}
#define printf say
static volatile int stop_req;   /* (the window is closing: the run stops at its next step) */
static void die(const char *msg, const char *arg);
static void progress(int permille)
{
    if (stop_req) die("stopped (the window was closed)", 0);
    if (gui) gui_progress(permille);
}

/* a file Windows won't let the patcher open or make: the message, Windows' reason, and a hint for the folders Windows
 * keeps locked (user, 2026-11-20: an ISO in D:\\WpSystem\\<user SID>\\AppData, the Store apps' folder on another
 * drive, gave "not an Xbox ISO"; its file picker had said "The APPX file can not be accessed because it is not
 * encrypted as expected") */
static void die_sys(const char *msg, const char *path)
{
    char why[1024] = "";
#ifdef _WIN32
    wchar_t wb[512];
    if (FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, 0, (DWORD)sys_err, 0, wb, 512, 0)) {
        char *u = u_utf8(wb);
        size_t n = strlen(u);
        while (n && (u[n - 1] == '\n' || u[n - 1] == '\r' || u[n - 1] == ' ' || u[n - 1] == '.')) u[--n] = 0;
        snprintf(why, sizeof why, "%s", u);
        free(u);
    }
#else
    snprintf(why, sizeof why, "%s", strerror((int)sys_err));
#endif
    char low[PLEN];
    snprintf(low, sizeof low, "%s", path);
    for (char *c = low; *c; c++) *c = (char)tolower((unsigned char)*c);
    const char *hint = "";
    if (strstr(low, "wpsystem") || strstr(low, "windowsapps") || strstr(low, "\\appdata\\local\\packages"))
        hint = "\nThat folder belongs to Microsoft Store apps: Windows locks it so only those apps can use it. Move "
               "your game to a normal folder (e.g. D:\\Games or Documents) and choose it there.";
    else if (sys_err == 5 || sys_err == 13)   /* (access denied: Windows 5, EACCES 13) */
        hint = "\nWindows doesn't let the patcher in there. Move your game to a normal folder (e.g. D:\\Games or "
               "Documents), or run the patcher from a folder you own.";
    char m[PLEN + 2048];
    snprintf(m, sizeof m, "%s %s\n(Windows: %s, error %lu.)%s", msg, path, why[0] ? why : "no reason given", sys_err, hint);
    die(m, 0);
}

/* an error in a run: the window shows it (run_jb); the console prints it and closes */
static jmp_buf run_jb;
static int run_active;
static char err_msg[8192];
static void cleanup_partial(void);

static void finish(int code)
{
    if (interactive) {
        int c;
        printf("\nPress Enter to close.");
        fflush(stdout);
        while ((c = getchar()) != '\n' && c != EOF)
            ;
    }
    exit(code);
}

static void die(const char *msg, const char *arg)
{
    snprintf(err_msg, sizeof err_msg, "%s%s%s", msg, arg ? " " : "", arg ? arg : "");
    if (err_msg[0] >= 'a' && err_msg[0] <= 'z') err_msg[0] = (char)(err_msg[0] - 'a' + 'A');
    if (run_active) {
        cleanup_partial();
        run_active = 0;
        if (gui) longjmp(run_jb, 1);
    }
#ifdef _WIN32
    if (gui) { wchar_t *w = u_wide(err_msg, 0); MessageBoxW(0, w, L"JSRF patcher", MB_ICONERROR); exit(1); }
#endif
    printf("\nERROR: %s\n", err_msg);
    finish(1);
}

/* ---- CRC32 (zlib's) ---- */
static uint32_t crc_tab[256];
static void crc_init(void)
{
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++)
            c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        crc_tab[i] = c;
    }
}
static uint32_t crc_add(uint32_t crc, const uint8_t *p, size_t n)
{
    crc = ~crc;
    while (n--)
        crc = crc_tab[(crc ^ *p++) & 0xff] ^ (crc >> 8);
    return ~crc;
}

/* ---- the patch ---- */
typedef struct { char *path; uint32_t size, crc, npc; int verified, iso_ent; uint8_t *mem; const uint8_t *pc; } src_t;

/* default.xbe as HDD-install tools leave it: "media patch" (allowed media = all) and "region free" (region = all),
 * the certificate's two fields at +0x9C and +0xA0. The tester's file is checked as it is, then with a disc's own
 * values put back (DVD; region 1 USA, 4 Europe, 2 Japan); the mod's XBE gets the tester's media and their region
 * added to its own, so it runs where theirs does. */
static const uint8_t XBE_DISC_REGIONS[] = { 1, 4, 2 };
static uint8_t xbe_theirs[8];   /* (the tester's media + region fields) */
static uint8_t *xbe_mem;        /* (the tester's default.xbe as its disc had it) */
static int is_xbe(const char *path)
{
    char low[64];
    snprintf(low, sizeof low, "%s", path);
    for (char *c = low; *c; c++) *c = (char)tolower((unsigned char)*c);
    return !strcmp(low, "default.xbe");
}
static uint32_t xbe_cert(const uint8_t *d, uint32_t size)   /* the certificate's offset, 0 if none */
{
    uint32_t base, cert;
    if (size < 0x180 || memcmp(d, "XBEH", 4)) return 0;
    memcpy(&base, d + 0x104, 4);
    memcpy(&cert, d + 0x118, 4);
    cert -= base;
    return cert + 0xA8 <= size ? cert : 0;
}
static uint8_t *pd;
static size_t plen, po;
#define MAXP 8
static uint8_t *pdv[MAXP];   /* (an exe can carry a patch per game version: USA, PAL...) */
static size_t plenv[MAXP];
static int np;
static int pv3[MAXP];   /* (format 3: default.xbe's piece CRCs after its source entry) */
static int v3;          /* (the patch being read) */
#define PIECE 256
#define PIECES_OFF 64   /* (at most this many pieces of default.xbe may differ, and at most 1 in 100: more is another build) */
static uint32_t rd32(void) { uint32_t v; if (po + 4 > plen) die("the patch is damaged", 0); memcpy(&v, pd + po, 4); po += 4; return v; }
static char *rdstr(void)
{
    uint16_t n;
    if (po + 2 > plen) die("the patch is damaged", 0);
    memcpy(&n, pd + po, 2);
    po += 2;
    if (po + n > plen) die("the patch is damaged", 0);
    char *s = malloc(n + 1);
    memcpy(s, pd + po, n);
    s[n] = 0;
    po += n;
    return s;
}

/* patch k, from its start: po at its first source */
static void use_patch(int k) { pd = pdv[k]; plen = plenv[k]; po = 8; v3 = pv3[k]; }
/* a source entry: path (to free), size, CRC, and its pieces (format 3: n, then piece size + n CRCs) */
static char *rd_src(uint32_t *size, uint32_t *crc, uint32_t *npc, const uint8_t **pc)
{
    char *path = rdstr();
    *size = rd32();
    *crc = rd32();
    *npc = 0;
    *pc = 0;
    if (v3 && (*npc = rd32())) {
        if (rd32() != PIECE || *npc > (*size + PIECE - 1) / PIECE + 1 || po + 4 * (size_t)*npc > plen)
            die("the patch is damaged", 0);
        *pc = pd + po;
        po += 4 * (size_t)*npc;
    }
    return path;
}
/* how many PIECE-byte pieces of d differ from the CRCs pc (n of them); the first few offsets into first[] */
static uint32_t pieces_off(const uint8_t *d, uint32_t size, const uint8_t *pc, uint32_t n, uint32_t *first, int nfirst)
{
    uint32_t off = 0;
    if ((size + PIECE - 1) / PIECE != n) return n;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t want, l = size - i * PIECE < PIECE ? size - i * PIECE : PIECE;
        memcpy(&want, pc + 4 * i, 4);
        if (crc_add(0, d + (size_t)i * PIECE, l) != want) {
            if ((int)off < nfirst) first[off] = i * PIECE;
            off++;
        }
    }
    return off;
}
static int pieces_fine(uint32_t off, uint32_t n) { return off <= PIECES_OFF && off * 100 <= n; }

/* ---- LZMA (user 2026-12-02: "make the patcher smaller"): patch_kit.py exe stores the patches as "JPKLZMA1", u64 the
 * unpacked size, then an LZMA1 stream as Python's lzma FORMAT_ALONE writes it (props byte, u32 dictionary, u64 size,
 * the range-coded data). 52 MB of patches -> ~3 MB. Decoded in memory into a buffer of the known size (so no separate
 * dictionary); the algorithm as in Igor Pavlov's public-domain LzmaSpec. Returns 1 when exactly `size` bytes came out. */
typedef struct { const uint8_t *in, *end; uint32_t range, code; int bad; } lz_rc;
static void lz_norm(lz_rc *r)
{
    if (r->range < (1u << 24)) {
        r->range <<= 8;
        r->code = (r->code << 8) | (r->in < r->end ? *r->in++ : (r->bad = 1, 0));
    }
}
static int lz_bit(lz_rc *r, uint16_t *p)
{
    uint32_t bound = (r->range >> 11) * *p;
    int b;
    if (r->code < bound) { r->range = bound; *p += (uint16_t)((2048 - *p) >> 5); b = 0; }
    else { r->range -= bound; r->code -= bound; *p -= (uint16_t)(*p >> 5); b = 1; }
    lz_norm(r);
    return b;
}
static uint32_t lz_direct(lz_rc *r, int n)
{
    uint32_t res = 0;
    while (n--) {
        r->range >>= 1;
        r->code -= r->range;
        uint32_t t = 0 - (r->code >> 31);
        r->code += r->range & t;
        res = (res << 1) + (t + 1);
        lz_norm(r);
    }
    return res;
}
static uint32_t lz_tree(lz_rc *r, uint16_t *p, int n)
{
    uint32_t m = 1;
    for (int i = 0; i < n; i++) m = (m << 1) + (uint32_t)lz_bit(r, p + m);
    return m - (1u << n);
}
static uint32_t lz_rtree(lz_rc *r, uint16_t *p, int n)
{
    uint32_t m = 1, sym = 0;
    for (int i = 0; i < n; i++) { int b = lz_bit(r, p + m); m = (m << 1) + (uint32_t)b; sym |= (uint32_t)b << i; }
    return sym;
}
typedef struct { uint16_t choice, choice2, low[16][8], mid[16][8], high[256]; } lz_len;
static uint32_t lz_getlen(lz_rc *r, lz_len *l, uint32_t ps)
{
    if (!lz_bit(r, &l->choice)) return lz_tree(r, l->low[ps], 3);
    if (!lz_bit(r, &l->choice2)) return 8 + lz_tree(r, l->mid[ps], 3);
    return 16 + lz_tree(r, l->high, 8);
}
static int lzma_unpack(const uint8_t *in, size_t in_n, uint8_t *out, size_t size)
{
    if (in_n < 13 + 5 || in[0] >= 9 * 5 * 5) return 0;
    int d = in[0], lc = d % 9, lp = d / 9 % 5, pb = d / 45;
    size_t nlit = (size_t)0x300 << (lc + lp);
    uint16_t *lit = malloc(nlit * sizeof *lit);
    static uint16_t is_match[12 << 4], is_rep[12], g0[12], g1[12], g2[12], rep0_long[12 << 4], slot[4][64], posd[115], align_[16];
    static lz_len len_d, rep_d;
    if (!lit) return 0;
    for (size_t i = 0; i < nlit; i++) lit[i] = 1024;
    uint16_t *all[] = { is_match, is_rep, g0, g1, g2, rep0_long, &slot[0][0], posd, align_, &len_d.choice, &rep_d.choice };
    size_t cnt[] = { 12 << 4, 12, 12, 12, 12, 12 << 4, 4 * 64, 115, 16, sizeof len_d / 2, sizeof rep_d / 2 };
    for (int k = 0; k < 11; k++) for (size_t i = 0; i < cnt[k]; i++) all[k][i] = 1024;
    lz_rc r = { in + 13, in + in_n, 0xFFFFFFFFu, 0, 0 };
    if (*r.in++ != 0) { free(lit); return 0; }
    for (int i = 0; i < 4; i++) r.code = (r.code << 8) | *r.in++;
    uint32_t rep0 = 0, rep1 = 0, rep2 = 0, rep3 = 0, state = 0, pbm = (1u << pb) - 1, lpm = (1u << lp) - 1;
    size_t pos = 0;
    int ok = 1;
    while (pos < size && !r.bad) {
        uint32_t ps = (uint32_t)pos & pbm;
        if (!lz_bit(&r, &is_match[(state << 4) + ps])) {
            uint8_t prev = pos ? out[pos - 1] : 0;
            uint16_t *p = lit + 0x300 * (((pos & lpm) << lc) + ((uint32_t)prev >> (8 - lc)));
            uint32_t sym = 1;
            if (state >= 7) {
                uint32_t mb = out[pos - rep0 - 1];
                do {
                    uint32_t bit_m = (mb >> 7) & 1;
                    mb <<= 1;
                    int b = lz_bit(&r, p + ((1 + bit_m) << 8) + sym);
                    sym = (sym << 1) | (uint32_t)b;
                    if (bit_m != (uint32_t)b) break;
                } while (sym < 0x100);
            }
            while (sym < 0x100) sym = (sym << 1) | (uint32_t)lz_bit(&r, p + sym);
            out[pos++] = (uint8_t)(sym - 0x100);
            state = state < 4 ? 0 : state < 10 ? state - 3 : state - 6;
            continue;
        }
        uint32_t len;
        if (lz_bit(&r, &is_rep[state])) {
            if (!pos) { ok = 0; break; }
            if (!lz_bit(&r, &g0[state])) {
                if (!lz_bit(&r, &rep0_long[(state << 4) + ps])) {
                    state = state < 7 ? 9 : 11;
                    out[pos] = out[pos - rep0 - 1];
                    pos++;
                    continue;
                }
            } else {
                uint32_t dist;
                if (!lz_bit(&r, &g1[state])) dist = rep1;
                else {
                    if (!lz_bit(&r, &g2[state])) dist = rep2;
                    else { dist = rep3; rep3 = rep2; }
                    rep2 = rep1;
                }
                rep1 = rep0;
                rep0 = dist;
            }
            len = lz_getlen(&r, &rep_d, ps);
            state = state < 7 ? 8 : 11;
        } else {
            rep3 = rep2; rep2 = rep1; rep1 = rep0;
            len = lz_getlen(&r, &len_d, ps);
            state = state < 7 ? 7 : 10;
            uint32_t ls = len < 3 ? len : 3, sl = lz_tree(&r, slot[ls], 6);
            if (sl < 4) rep0 = sl;
            else {
                int nd = (int)(sl >> 1) - 1;
                uint32_t dist = (2 | (sl & 1)) << nd;
                if (sl < 14) dist += lz_rtree(&r, posd + dist - sl, nd);
                else dist += (lz_direct(&r, nd - 4) << 4) + lz_rtree(&r, align_, 4);
                rep0 = dist;
            }
            if (rep0 == 0xFFFFFFFFu) break;   /* (the end marker) */
        }
        len += 2;
        if (rep0 >= pos) { ok = 0; break; }
        for (; len && pos < size; len--, pos++) out[pos] = out[pos - rep0 - 1];
    }
    free(lit);
    return ok && !r.bad && pos == size;
}

static int load_patch(const char *exe, const char *file)
{
    FILE *f = u_fopen(file ? file : exe, "rb");
    if (!f)
        return 0;
    fseek64(f, 0, SEEK_END);
    int64_t end = ftell64(f), start = 0;
    if (!file) {
        uint8_t tail[16];
        if (end < 16) { fclose(f); return 0; }
        fseek64(f, end - 16, SEEK_SET);
        if (fread(tail, 1, 16, f) != 16 || memcmp(tail + 8, "JPKEXE01", 8)) { fclose(f); return 0; }
        memcpy(&start, tail, 8);
        end -= 16;
    }
    plen = (size_t)(end - start);
    pd = malloc(plen);
    fseek64(f, start, SEEK_SET);
    if (!pd || fread(pd, 1, plen, f) != plen) die("could not read the patch", 0);
    fclose(f);
    if (plen > 16 && !memcmp(pd, "JPKLZMA1", 8)) {   /* (compressed: unpack, then as before) */
        uint64_t n;
        memcpy(&n, pd + 8, 8);
        uint8_t *u = n && n < ((uint64_t)1 << 32) ? malloc((size_t)n) : 0;
        if (!u || !lzma_unpack(pd + 16, plen - 16, u, (size_t)n)) die("the patch inside this program is damaged: download the patcher again", 0);
        free(pd);
        pd = u;
        plen = (size_t)n;
    }
    if (plen > 12 && !memcmp(pd, "JPKMULTI", 8)) {   /* "JPKMULTI", u32 n, then n x (u32 length, patch) */
        uint32_t n, l;
        size_t at = 12;
        memcpy(&n, pd + 8, 4);
        for (uint32_t i = 0; i < n && np < MAXP; i++) {
            if (at + 4 > plen) return 0;
            memcpy(&l, pd + at, 4);
            if (at + 4 + l > plen || l < 8 || (memcmp(pd + at + 4, "JSRFPK02", 8) && memcmp(pd + at + 4, "JSRFPK03", 8)))
                return 0;
            pv3[np] = pd[at + 4 + 7] == '3';
            pdv[np] = pd + at + 4;
            plenv[np++] = l;
            at += 4 + (size_t)l;
        }
        return np > 0;
    }
    pdv[0] = pd;
    plenv[0] = plen;
    np = 1;
    pv3[0] = plen > 8 && pd[7] == '3';
    return plen > 8 && (!memcmp(pd, "JSRFPK02", 8) || !memcmp(pd, "JSRFPK03", 8));
}

/* ---- the game: an ISO (XDVDFS) or a folder ---- */
#define SECTOR 2048
typedef struct { char *path; uint32_t sector, size; } ent_t;
static ent_t *ents;
static int nents, cap;
static FILE *iso;
static int64_t iso_base;
static char game_dir[PLEN];

static void lower(char *s) { for (; *s; s++) *s = (char)tolower((unsigned char)*s); }

static void walk(uint32_t sector, uint32_t size, const char *prefix, int depth)
{
    if (!size || depth > 32)
        return;
    uint8_t *d = malloc(size);
    fseek64(iso, iso_base + (int64_t)sector * SECTOR, SEEK_SET);
    if (fread(d, 1, size, iso) != size) die("could not read the ISO's folders", 0);
    uint32_t stack[4096];
    int sp = 0;
    stack[sp++] = 0;
    while (sp) {
        uint32_t off = stack[--sp];
        if (off + 14 > size)
            continue;
        uint16_t left, right;
        uint32_t start, length;
        memcpy(&left, d + off, 2);
        memcpy(&right, d + off + 2, 2);
        memcpy(&start, d + off + 4, 4);
        memcpy(&length, d + off + 8, 4);
        uint8_t attr = d[off + 12], nlen = d[off + 13];
        if (left == 0xFFFF && right == 0xFFFF)
            continue;
        if (off + 14 + nlen > size)
            continue;
        char path[1024];
        snprintf(path, sizeof path, "%s%s%.*s", prefix, *prefix ? "/" : "", nlen, (char *)d + off + 14);
        if (attr & 0x10)
            walk(start, length, path, depth + 1);
        else {
            if (nents == cap) { cap = cap ? cap * 2 : 4096; ents = realloc(ents, cap * sizeof *ents); }
            lower(path);
            ents[nents].path = strdup(path);
            ents[nents].sector = start;
            ents[nents].size = length;
            nents++;
        }
        if (left && sp < 4096) stack[sp++] = (uint32_t)left * 4;
        if (right && sp < 4096) stack[sp++] = (uint32_t)right * 4;
    }
    free(d);
}

static int open_iso(const char *path)   /* 1: an Xbox ISO, 0: not one (Windows' errors: die_sys) */
{
    static const int64_t bases[] = { 0, 0x18300000, 0xFD90000, 0x2080000 };
    iso = u_fopen(path, "rb");
    if (!iso)
        die_sys("Windows won't let the patcher open your ISO:", path);
    int got = 0;
    for (int i = 0; i < 4; i++) {
        char magic[20];
        fseek64(iso, bases[i] + 32 * SECTOR, SEEK_SET);
        size_t n = fread(magic, 1, 20, iso);
        if (n) got = 1;
        if (n == 20 && !memcmp(magic, "MICROSOFT*XBOX*MEDIA", 20)) {
            uint32_t rs, rz;
            iso_base = bases[i];
            if (fread(&rs, 4, 1, iso) != 1 || fread(&rz, 4, 1, iso) != 1) return 0;
            walk(rs, rz, "", 0);
            return 1;
        }
    }
    if (!got && ferror(iso)) {   /* (opened, but nothing could be read: a locked, cloud-only or damaged file) */
#ifdef _WIN32
        sys_err = GetLastError();
#else
        sys_err = (unsigned long)errno;
#endif
        fclose(iso);
        iso = 0;
        die_sys("Windows won't let the patcher read your ISO:", path);
    }
    fclose(iso);
    iso = 0;
    return 0;
}

/* a game file: the open FILE, its offset and size (folder: the file itself) */
static FILE *game_open(const char *path, int *iso_ent, int64_t *at, uint32_t *size)
{
    char low[1024];
    snprintf(low, sizeof low, "%s", path);
    lower(low);
    if (iso) {
        if (*iso_ent == 0)   /* (0: not looked up yet; -1: not in the ISO; else the entry + 1) */
            for (int i = 0; i < nents && !*iso_ent; i++)
                if (!strcmp(ents[i].path, low))
                    *iso_ent = i + 1;
        if (*iso_ent <= 0) {
            *iso_ent = -1;
            return 0;
        }
        *at = iso_base + (int64_t)ents[*iso_ent - 1].sector * SECTOR;
        *size = ents[*iso_ent - 1].size;
        return iso;
    }
    char full[PLEN];
    snprintf(full, sizeof full, "%s%s%s", game_dir, jsep(game_dir), path);
    for (char *c = full + strlen(game_dir); *c; c++)
        if (*c == '/') *c = SEP;
    FILE *f = u_fopen(full, "rb");
#ifndef _WIN32
    if (!f) {   /* (an extracted folder in another case: "media" for "Media") */
        snprintf(full, sizeof full, "%s/%s", game_dir, low);
        f = u_fopen(full, "rb");
    }
#endif
    if (!f) {
        snprintf(full, sizeof full, "%s%s%s", game_dir, jsep(game_dir), path);
        for (char *c = full + strlen(game_dir); *c; c++)
            if (*c == '/') *c = SEP;
        if (u_kind(full) == 1) die_sys("Windows won't let the patcher open a file of your game:", full);
        return 0;
    }
    fseek64(f, 0, SEEK_END);
    *size = (uint32_t)ftell64(f);
    *at = 0;
    return f;
}
static void game_close(FILE *f) { if (f && f != iso) fclose(f); }

static int read_at(FILE *f, int64_t at, uint8_t *buf, size_t n)
{
    return fseek64(f, at, SEEK_SET) == 0 && fread(buf, 1, n, f) == n;
}

/* ---- billboards: tools/stage_tex.py's variants, step by step as Pillow does them (the build's own images) ----
 * a sheet's top mip (DXT1) decoded as Pillow's "bcn" decoder; ads cropped, fitted (Lanczos), pasted; the mip chain
 * (Pillow's BOX resize per level) encoded by stage_tex.dxt1 */
#include <math.h>
typedef struct { int w, h; uint8_t *p; } img_t;   /* RGB, 3 bytes a pixel */
typedef struct { int split, r[9]; } slot_t;        /* rect r[0..3]; split: left r[0..3], right r[4..7], overlap r[8] */
typedef struct { uint32_t src, off; int width, mips, nslots; slot_t slot[32]; img_t img; } sheet_t;
static sheet_t sheets[16];
static int nsheets, npool;
static uint8_t pool_sheet[512], pool_slot[512];
static img_t pool_ad[512];

static img_t img_new(int w, int h) { img_t m = { w, h, calloc((size_t)w * h * 3 + 1, 1) }; return m; }
static void img_free(img_t *m) { free(m->p); m->p = 0; }
static img_t img_copy(img_t s) { img_t m = img_new(s.w, s.h); memcpy(m.p, s.p, (size_t)s.w * s.h * 3); return m; }

static img_t img_crop(img_t s, int x0, int y0, int x1, int y1)   /* (outside the image: black, as Pillow) */
{
    img_t m = img_new(x1 - x0, y1 - y0);
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++)
            if (x >= 0 && y >= 0 && x < s.w && y < s.h)
                memcpy(m.p + ((size_t)(y - y0) * m.w + (x - x0)) * 3, s.p + ((size_t)y * s.w + x) * 3, 3);
    return m;
}

static void img_paste(img_t d, img_t s, int x0, int y0)
{
    for (int y = 0; y < s.h; y++)
        for (int x = 0; x < s.w; x++)
            if (x + x0 >= 0 && y + y0 >= 0 && x + x0 < d.w && y + y0 < d.h)
                memcpy(d.p + ((size_t)(y + y0) * d.w + x + x0) * 3, s.p + ((size_t)y * s.w + x) * 3, 3);
}

static void dec565(uint16_t x, int *c)
{
    int r = (x & 0xf800) >> 8, g = (x & 0x7e0) >> 3, b = (x & 0x1f) << 3;
    c[0] = r | r >> 5;
    c[1] = g | g >> 6;
    c[2] = b | b >> 5;
}

static img_t dxt1_decode(const uint8_t *d, int w)
{
    img_t m = img_new(w, w);
    for (int by = 0; by < w; by += 4)
        for (int bx = 0; bx < w; bx += 4, d += 8) {
            uint16_t c0, c1;
            uint32_t lut;
            int p[4][3];
            memcpy(&c0, d, 2); memcpy(&c1, d + 2, 2); memcpy(&lut, d + 4, 4);
            dec565(c0, p[0]);
            dec565(c1, p[1]);
            for (int c = 0; c < 3; c++)
                if (c0 > c1) {
                    p[2][c] = (2 * p[0][c] + p[1][c]) / 3;
                    p[3][c] = (p[0][c] + 2 * p[1][c]) / 3;
                } else {
                    p[2][c] = (p[0][c] + p[1][c]) / 2;
                    p[3][c] = 0;   /* (transparent black: black in RGB) */
                }
            for (int n = 0; n < 16; n++) {
                int *q = p[lut >> (2 * n) & 3];
                uint8_t *o = m.p + ((size_t)(by + n / 4) * w + bx + n % 4) * 3;
                o[0] = (uint8_t)q[0]; o[1] = (uint8_t)q[1]; o[2] = (uint8_t)q[2];
            }
        }
    return m;
}

/* Pillow's Resample.c (8 bits a channel): coefficients in double, then fixed point */
#define PREC 22
static double sinc(double x) { if (x == 0.0) return 1.0; x *= M_PI; return sin(x) / x; }
static double f_lanczos(double x) { return -3.0 <= x && x < 3.0 ? sinc(x) * sinc(x / 3) : 0.0; }
static double f_box(double x) { return x > -0.5 && x <= 0.5 ? 1.0 : 0.0; }

static int coeffs(int in_size, int out_size, int lanczos, int **bounds, int32_t **kk)
{
    double scale = (double)in_size / out_size, fscale = scale < 1.0 ? 1.0 : scale;
    double support = (lanczos ? 3.0 : 0.5) * fscale;
    int ksize = (int)ceil(support) * 2 + 1;
    double *k = calloc((size_t)out_size * ksize, sizeof *k);
    *bounds = calloc((size_t)out_size * 2, sizeof **bounds);
    *kk = calloc((size_t)out_size * ksize, sizeof **kk);
    for (int xx = 0; xx < out_size; xx++) {
        double center = (xx + 0.5) * scale, ww = 0.0, ss = 1.0 / fscale;
        int xmin = (int)(center - support + 0.5), xmax;
        if (xmin < 0) xmin = 0;
        xmax = (int)(center + support + 0.5);
        if (xmax > in_size) xmax = in_size;
        xmax -= xmin;
        double *kx = k + (size_t)xx * ksize;
        for (int x = 0; x < xmax; x++) {
            double w = lanczos ? f_lanczos((x + xmin - center + 0.5) * ss) : f_box((x + xmin - center + 0.5) * ss);
            kx[x] = w;
            ww += w;
        }
        for (int x = 0; x < xmax; x++)
            if (ww != 0.0) kx[x] /= ww;
        (*bounds)[xx * 2] = xmin;
        (*bounds)[xx * 2 + 1] = xmax;
    }
    for (size_t i = 0; i < (size_t)out_size * ksize; i++)
        (*kk)[i] = k[i] < 0 ? (int32_t)(-0.5 + k[i] * (1 << PREC)) : (int32_t)(0.5 + k[i] * (1 << PREC));
    free(k);
    return ksize;
}

static uint8_t clip8(int64_t v) { return v >= ((int64_t)1 << PREC << 8) ? 255 : v <= 0 ? 0 : (uint8_t)(v >> PREC); }

static img_t resize(img_t in, int w, int h, int lanczos)   /* Image.resize((w, h), LANCZOS or BOX) */
{
    if (w == in.w && h == in.h)
        return img_copy(in);
    int *bh, *bv;
    int32_t *kh, *kv;
    int ksh = coeffs(in.w, w, lanczos, &bh, &kh), ksv = coeffs(in.h, h, lanczos, &bv, &kv);
    int first = bv[0], last = bv[h * 2 - 2] + bv[h * 2 - 1];
    img_t cur = in, tmp = { 0, 0, 0 };
    if (w != in.w) {   /* horizontal pass first, over the rows the vertical pass reads */
        for (int i = 0; i < h; i++) bv[i * 2] -= first;
        tmp = img_new(w, last - first);
        for (int y = 0; y < tmp.h; y++)
            for (int xx = 0; xx < w; xx++) {
                int xmin = bh[xx * 2], xmax = bh[xx * 2 + 1];
                int32_t *k = kh + (size_t)xx * ksh;
                for (int c = 0; c < 3; c++) {
                    int64_t ss = 1 << (PREC - 1);
                    for (int x = 0; x < xmax; x++)
                        ss += (int64_t)in.p[((size_t)(y + first) * in.w + x + xmin) * 3 + c] * k[x];
                    tmp.p[((size_t)y * w + xx) * 3 + c] = clip8(ss);
                }
            }
        cur = tmp;
    }
    img_t out;
    if (h != in.h) {
        out = img_new(cur.w, h);
        for (int yy = 0; yy < h; yy++) {
            int ymin = bv[yy * 2], ymax = bv[yy * 2 + 1];
            int32_t *k = kv + (size_t)yy * ksv;
            for (int xx = 0; xx < cur.w; xx++)
                for (int c = 0; c < 3; c++) {
                    int64_t ss = 1 << (PREC - 1);
                    for (int y = 0; y < ymax; y++)
                        ss += (int64_t)cur.p[((size_t)(y + ymin) * cur.w + xx) * 3 + c] * k[y];
                    out.p[((size_t)yy * cur.w + xx) * 3 + c] = clip8(ss);
                }
        }
        if (tmp.p) img_free(&tmp);
    } else
        out = tmp.p ? tmp : img_copy(in);
    free(bh); free(bv); free(kh); free(kv);
    return out;
}

static void slot_size(const slot_t *r, int *w, int *h)
{
    if (r->split) { *w = r->r[2] - r->r[0] + r->r[6] - r->r[4] - r->r[8]; *h = r->r[3] - r->r[1]; }
    else { *w = r->r[2] - r->r[0]; *h = r->r[3] - r->r[1]; }
}

static img_t slot_crop(img_t s, const slot_t *r)
{
    if (!r->split)
        return img_crop(s, r->r[0], r->r[1], r->r[2], r->r[3]);
    int w, h;
    slot_size(r, &w, &h);
    img_t out = img_new(w, h), a = img_crop(s, r->r[0], r->r[1], r->r[2], r->r[3]), b = img_crop(s, r->r[4], r->r[5], r->r[6], r->r[7]);
    img_paste(out, b, w - b.w, 0);
    img_paste(out, a, 0, 0);
    img_free(&a); img_free(&b);
    return out;
}

static void slot_paste(img_t d, img_t ad, const slot_t *r)
{
    if (!r->split) { img_paste(d, ad, r->r[0], r->r[1]); return; }
    img_t a = img_crop(ad, 0, 0, r->r[2] - r->r[0], ad.h), b = img_crop(ad, ad.w - (r->r[6] - r->r[4]), 0, ad.w, ad.h);
    img_paste(d, a, r->r[0], r->r[1]);
    img_paste(d, b, r->r[4], r->r[5]);
    img_free(&a); img_free(&b);
}

static img_t fit(img_t s, int w, int h)   /* cropped to w : h (centred), resized to w x h */
{
    img_t c;
    if ((int64_t)s.w * h > (int64_t)s.h * w) {
        int cw = (int)((int64_t)s.h * w / h);
        c = img_crop(s, (s.w - cw) / 2, 0, (s.w - cw) / 2 + cw, s.h);
    } else {
        int ch = (int)((int64_t)s.w * h / w);
        c = img_crop(s, 0, (s.h - ch) / 2, s.w, (s.h - ch) / 2 + ch);
    }
    img_t out = resize(c, w, h, 1);
    img_free(&c);
    return out;
}

static int to565(int r, int g, int b) { return (r * 31 + 127) / 255 << 11 | (g * 63 + 127) / 255 << 5 | (b * 31 + 127) / 255; }

static void dxt1_encode(img_t m, uint8_t *out)
{
    for (int by = 0; by < m.h; by += 4)
        for (int bx = 0; bx < m.w; bx += 4, out += 8) {
            int blk[16][3], lo[3] = { 255, 255, 255 }, hi[3] = { 0, 0, 0 };
            for (int k = 0; k < 16; k++)
                for (int c = 0; c < 3; c++) {
                    blk[k][c] = m.p[((size_t)(by + k / 4) * m.w + bx + k % 4) * 3 + c];
                    if (blk[k][c] < lo[c]) lo[c] = blk[k][c];
                    if (blk[k][c] > hi[c]) hi[c] = blk[k][c];
                }
            int c0 = to565(hi[0], hi[1], hi[2]), c1 = to565(lo[0], lo[1], lo[2]);
            uint32_t idx = 0;
            if (c0 != c1) {
                if (c0 < c1) { int t = c0; c0 = c1; c1 = t; }
                int pal[4][3];
                int e0[3] = { (c0 >> 11 & 31) * 255 / 31, (c0 >> 5 & 63) * 255 / 63, (c0 & 31) * 255 / 31 };
                int e1[3] = { (c1 >> 11 & 31) * 255 / 31, (c1 >> 5 & 63) * 255 / 63, (c1 & 31) * 255 / 31 };
                for (int c = 0; c < 3; c++) {
                    pal[0][c] = e0[c]; pal[1][c] = e1[c];
                    pal[2][c] = (2 * e0[c] + e1[c]) / 3; pal[3][c] = (e0[c] + 2 * e1[c]) / 3;
                }
                for (int k = 0; k < 16; k++) {
                    int best = 1 << 30, bi = 0;
                    for (int i = 0; i < 4; i++) {
                        int d0 = blk[k][0] - pal[i][0], d1 = blk[k][1] - pal[i][1], d2 = blk[k][2] - pal[i][2];
                        int dd = d0 * d0 + d1 * d1 + d2 * d2;
                        if (dd < best) { best = dd; bi = i; }
                    }
                    idx |= (uint32_t)bi << (2 * k);
                }
            }
            uint16_t a = (uint16_t)c0, b = (uint16_t)c1;
            memcpy(out, &a, 2); memcpy(out + 2, &b, 2); memcpy(out + 4, &idx, 4);
        }
}

static size_t mip_size(int w, int mips)
{
    size_t n = 0;
    for (int i = 0; i < (mips > 1 ? mips : 1); i++) { int s = w >> i < 4 ? 4 : w >> i; n += (size_t)s * s / 2; }
    return n;
}

/* a variant: the sheet with picks' ads, its DXT1 mip chain into out (mip_size bytes) */
static void billboard(int si, const uint16_t *picks, uint8_t *out)
{
    sheet_t *sh = &sheets[si];
    img_t img = img_copy(sh->img);
    for (int k = 0; k < sh->nslots; k++) {
        int w, h;
        slot_size(&sh->slot[k], &w, &h);
        img_t ad = fit(pool_ad[picks[k]], w, h);
        slot_paste(img, ad, &sh->slot[k]);
        img_free(&ad);
    }
    for (int i = 0; i < (sh->mips > 1 ? sh->mips : 1); i++) {
        int s = img.w >> i < 4 ? 4 : img.w >> i;
        img_t lv = s == img.w ? img : resize(img, s, s, 0);
        dxt1_encode(lv, out);
        out += (size_t)s * s / 2;
        if (lv.p != img.p) img_free(&lv);
    }
    img_free(&img);
}

/* an unknown default.xbe: what it is, for the tester's screenshot (size + CRCs, certificate, sections), and the
 * default.xbe of each version the patcher knows. The section CRCs show which part differs from vanilla. */
static uint32_t rd_le(const uint8_t *d, uint32_t size, uint32_t at)
{
    uint32_t v = 0;
    if (at + 4 <= size) memcpy(&v, d + at, 4);
    return v;
}
/* the mod's own XBE (a Randomizer folder the patcher made, any release): it has the mod's sections (.outfit, .modt,
 * .modrd, .modd), which no JSRF disc has */
static int xbe_is_mod(const uint8_t *d, uint32_t size)
{
    if (size < 0x180 || memcmp(d, "XBEH", 4)) return 0;
    uint32_t base = rd_le(d, size, 0x104), ns = rd_le(d, size, 0x11C), sh = rd_le(d, size, 0x120) - base;
    for (uint32_t i = 0; i < ns && i < 64 && (uint64_t)sh + i * 0x38 + 0x38 <= size; i++) {
        uint32_t na = rd_le(d, size, sh + i * 0x38 + 0x14) - base;
        if (na >= size) continue;
        const char *sn = (const char *)d + na;
        size_t room = size - na;
        if ((room >= 8 && !memcmp(sn, ".outfit", 8)) || (room >= 4 && !memcmp(sn, ".mod", 4))) return 1;
    }
    return 0;
}
static void die_mod(void)
{
    die("this is already a Randomizer game (its default.xbe has the mod in it), not your original JSRF.\n"
        "The patcher makes the Randomizer from the ORIGINAL game: drag in your untouched JSRF ISO or game folder "
        "(the one you made the Randomizer from), not the JSRF-Rando folder. The JSRF-Rando folder you already "
        "have is ready to play; to update it to a new release, run the new patcher on the original game again.", 0);
}
/* a game folder holding the mod's XBE (its headers, where the section names are) */
static int dir_is_mod(const char *dir)
{
    char p[PLEN];
    snprintf(p, sizeof p, "%s%sdefault.xbe", dir, jsep(dir));
    FILE *f = u_fopen(p, "rb");
    if (!f) return 0;
    static uint8_t h[1 << 16];
    uint32_t n = (uint32_t)fread(h, 1, sizeof h, f);
    fclose(f);
    return xbe_is_mod(h, n);
}

static uint32_t near_off[MAXP];   /* (per version: how many pieces of their default.xbe differ; ~0u: wrong size) */
static void xbe_report(const uint8_t *d, uint32_t size, uint32_t raw)
{
    printf("\nYour default.xbe: %u bytes, CRC32 %08X\n", size, raw);
    if (size < 0x180 || memcmp(d, "XBEH", 4)) {
        printf("  (not an XBE: it doesn't start with XBEH)\n");
    } else {
        uint32_t base = rd_le(d, size, 0x104), c = rd_le(d, size, 0x118) - base;
        printf("  header: base %08X, headers %u bytes, image %u bytes, timestamp %08X\n", base,
               rd_le(d, size, 0x108), rd_le(d, size, 0x10C), rd_le(d, size, 0x114));
        if (c + 0xB0 <= size) {
            char name[41];
            int n = 0;
            for (int i = 0; i < 40; i++) {
                uint16_t ch;
                memcpy(&ch, d + c + 0xC + i * 2, 2);
                if (!ch) break;
                name[n++] = ch < 0x80 && ch >= 0x20 ? (char)ch : '?';
            }
            name[n] = 0;
            uint32_t tid = rd_le(d, size, c + 8);
            printf("  certificate: title \"%s\", ID %08X (%c%c-%04X), version %08X, timestamp %08X\n", name, tid,
                   (int)((tid >> 24) & 0xFF) >= 0x20 ? (char)(tid >> 24) : '?',
                   (int)((tid >> 16) & 0xFF) >= 0x20 ? (char)(tid >> 16) : '?', tid & 0xFFFF,
                   rd_le(d, size, c + 0xAC), rd_le(d, size, c + 4));
            printf("  media %08X, region %08X, ratings %08X, disc %u\n", rd_le(d, size, c + 0x9C),
                   rd_le(d, size, c + 0xA0), rd_le(d, size, c + 0xA4), rd_le(d, size, c + 0xA8));
        }
        uint32_t ns = rd_le(d, size, 0x11C), sh = rd_le(d, size, 0x120) - base;
        printf("  header CRC32 (signature skipped) %08X\n",
               rd_le(d, size, 0x108) <= size && rd_le(d, size, 0x108) > 0x104
                   ? crc_add(0, d + 0x104, rd_le(d, size, 0x108) - 0x104) : 0);
        printf("  %u sections (name, file offset, size, CRC32):\n", ns);
        for (uint32_t i = 0; i < ns && i < 64 && sh + i * 0x38 + 0x38 <= size; i++) {
            const uint8_t *s = d + sh + i * 0x38;
            uint32_t ra, rs, na;
            memcpy(&ra, s + 0xC, 4);
            memcpy(&rs, s + 0x10, 4);
            memcpy(&na, s + 0x14, 4);
            char sn[16] = "?";
            if (na - base < size) snprintf(sn, sizeof sn, "%.15s", (const char *)d + (na - base));
            for (char *q = sn; *q; q++) if (*q < 0x20 || *q > 0x7E) *q = '?';
            printf("    %-10s %08X %8u  %08X\n", sn, ra, rs,
                   (uint64_t)ra + rs <= size ? crc_add(0, d + ra, rs) : 0);
        }
    }
    printf("The patcher knows:\n");
    for (int k = 0; k < np; k++) {
        use_patch(k);
        char *vt = rdstr();
        uint32_t ns = rd32();
        for (uint32_t i = 0; i < ns; i++) {
            uint32_t ssize, scrc, npc;
            const uint8_t *pc;
            char *path = rd_src(&ssize, &scrc, &npc, &pc);
            if (is_xbe(path)) {
                printf("  %s: %u bytes, CRC32 %08X", strrchr(vt, '[') ? strrchr(vt, '[') : vt, ssize, scrc);
                if (near_off[k] == ~0u) printf(" (yours: another size)\n");
                else if (npc) printf(" (yours: %u of its %u pieces of %u bytes differ)\n", near_off[k], npc, PIECE);
                else printf("\n");
            }
            free(path);
        }
        free(vt);
    }
    printf("(Send a screenshot of this to the mod's author.)\n");
}

/* the patch for the tester's game version: the one whose default.xbe theirs is (size + CRC), as it is or with a
 * disc's media + region fields put back; else (format 3) the one where only a few of its pieces differ: a media
 * patch, a re-sign... by the tool that made their ISO, kept in the mod's XBE (the pieces it copies are theirs); -1 if
 * none */
static int xbe_tolerant;   /* (their default.xbe differs in a few pieces: the mod's XBE is checked by size only) */
static int choose_patch(void)
{
    int64_t at;
    uint32_t size;
    int ient = 0;
    FILE *f = game_open("default.xbe", &ient, &at, &size);
    if (!f) die("no default.xbe in your game", 0);
    uint8_t *d = malloc(size), *t = malloc(size);
    if (!d || !t || !read_at(f, at, d, size)) die("could not read", "default.xbe");
    game_close(f);
    uint32_t c = xbe_cert(d, size), raw = crc_add(0, d, size);
    if (c) memcpy(xbe_theirs, d + c + 0x9C, 8);
    int best = -1, best_r = -1;
    uint32_t best_off = ~0u, first[8], best_first[8];
    for (int k = 0; k < np; k++) {
        near_off[k] = ~0u;
        use_patch(k);
        free(rdstr());
        uint32_t ns = rd32();
        for (uint32_t i = 0; i < ns; i++) {
            uint32_t ssize, scrc, npc;
            const uint8_t *pc;
            char *path = rd_src(&ssize, &scrc, &npc, &pc);
            int x = is_xbe(path);
            free(path);
            if (!x || ssize != size) continue;
            if (raw == scrc) { free(t); free(d); return k; }
            for (int r = -1; r < (int)sizeof XBE_DISC_REGIONS; r++) {   /* (-1: as it is) */
                memcpy(t, d, size);
                if (r >= 0) {
                    if (!c) continue;
                    uint8_t fields[8] = { 2, 0, 0, 0, XBE_DISC_REGIONS[r], 0, 0, 0 };
                    memcpy(t + c + 0x9C, fields, 8);
                    if (crc_add(0, t, size) == scrc) {
                        printf("Your default.xbe is region free / media patched: fine, the mod's XBE gets the same patch.\n");
                        xbe_mem = t;
                        free(d);
                        return k;
                    }
                }
                if (!npc) continue;
                uint32_t off = pieces_off(t, size, pc, npc, first, 8);
                if (off < near_off[k]) near_off[k] = off;
                if (pieces_fine(off, npc) && off < best_off) {
                    best = k; best_r = r; best_off = off;
                    memcpy(best_first, first, sizeof first);
                }
            }
        }
    }
    if (best >= 0) {   /* (no exact match anywhere: the closest version, a few pieces off) */
        memcpy(t, d, size);
        if (best_r >= 0) {
            uint8_t fields[8] = { 2, 0, 0, 0, XBE_DISC_REGIONS[best_r], 0, 0, 0 };
            memcpy(t + c + 0x9C, fields, 8);
        }
        printf("Your default.xbe differs from the original in %u small place%s (at", best_off, best_off == 1 ? "" : "s");
        for (uint32_t i = 0; i < best_off && i < 8; i++) printf(" %X", best_first[i]);
        printf("%s), probably a media patch or re-sign by the tool that made your ISO: fine, the mod's XBE keeps them.\n",
               best_off > 8 ? " ..." : "");
        xbe_mem = t;
        xbe_tolerant = 1;
        free(d);
        return best;
    }
    if (xbe_is_mod(d, size)) die_mod();
    xbe_report(d, size, raw);
    free(t);
    free(d);
    return -1;
}

/* ---- the output ---- */
#define OUT_NAME "JSRF-Rando"   /* the output's name: a folder (Xbox / Cxbx), or OUT_NAME ".iso" (xemu) */
static char out_dir[PLEN];
static int want_iso;     /* (this run makes an ISO at out_dir, not a folder) */
static FILE *oiso;       /* (that ISO, while it's written) */
static FILE *cur_o;      /* (the folder's file being written) */
static char **made;      /* (the files written into the folder, so an error can take them away again) */
static int nmade, out_started;

/* an error after the output was started: what this run wrote goes (only that; the output didn't exist before) */
static void cleanup_partial(void)
{
    if (cur_o) { fclose(cur_o); cur_o = 0; }
    if (oiso) { fclose(oiso); oiso = 0; }
    if (!out_started) return;
    out_started = 0;
    if (want_iso) { u_remove(out_dir); return; }
    for (int i = nmade - 1; i >= 0; i--) {
        u_remove(made[i]);
        for (char *e = strrchr(made[i], SEP); e && e > made[i] + strlen(out_dir); e = strrchr(made[i], SEP)) {
            *e = 0;
            if (u_rmdir(made[i])) break;   /* (not empty yet: another file of ours is in it) */
        }
        free(made[i]);
    }
    nmade = 0;
    u_rmdir(out_dir);
}

/* the ISO (XDVDFS, as tools/xiso_build.py writes it): volume descriptor at sector 32, the files from sector 33 in the
 * patch's order, then the folder tables (each a binary search tree by upper-case name, entries 4-byte aligned and
 * never across a sector). Every file's size is in the patch, so the tables are written first and each file's bytes
 * go straight to its place. */
typedef struct { char *name; int parent, is_dir, kid, next; uint32_t start, size; } node_t;
static node_t *nodes;
static int nnodes, ncap;
static int node_add(int parent, const char *name, size_t n, int is_dir)
{
    if (parent >= 0)
        for (int k = nodes[parent].kid; k >= 0; k = nodes[k].next)
            if (strlen(nodes[k].name) == n && nodes[k].is_dir == is_dir) {
                size_t i = 0;
                while (i < n && toupper((unsigned char)nodes[k].name[i]) == toupper((unsigned char)name[i])) i++;
                if (i == n) return k;
            }
    if (nnodes == ncap) { ncap = ncap ? ncap * 2 : 4096; nodes = realloc(nodes, ncap * sizeof *nodes); }
    node_t *d = &nodes[nnodes];
    memset(d, 0, sizeof *d);
    d->name = malloc(n + 1);
    memcpy(d->name, name, n);
    d->name[n] = 0;
    d->parent = parent;
    d->is_dir = is_dir;
    d->kid = -1;
    d->next = -1;
    if (parent >= 0) { d->next = nodes[parent].kid; nodes[parent].kid = nnodes; }
    return nnodes++;
}
static int node_path(const char *path)   /* a file's node (its folders made on the way) */
{
    int at = 0;
    for (const char *c = path;;) {
        const char *e = strchr(c, '/');
        if (!e) return node_add(at, c, strlen(c), 0);
        if (e > c) at = node_add(at, c, (size_t)(e - c), 1);
        c = e + 1;
    }
}
static int name_cmp(const void *a, const void *b)   /* (by upper-case bytes, as xiso_build.py) */
{
    const char *x = nodes[*(const int *)a].name, *y = nodes[*(const int *)b].name;
    for (;; x++, y++) {
        int p = toupper((unsigned char)*x), q = toupper((unsigned char)*y);
        if (p != q || !p) return p - q;
    }
}
static int tree_build(const int *kid, int lo, int hi, int *order, int *no, int *lc, int *rc)
{
    if (lo >= hi) return -1;
    int mid = (lo + hi) / 2;
    order[(*no)++] = mid;
    lc[mid] = tree_build(kid, lo, mid, order, no, lc, rc);
    rc[mid] = tree_build(kid, mid + 1, hi, order, no, lc, rc);
    return mid;
}
static uint8_t *dir_table(int dir, uint32_t *len)
{
    int n = 0;
    for (int k = nodes[dir].kid; k >= 0; k = nodes[k].next) n++;
    if (!n) {
        uint8_t *t = malloc(SECTOR);
        memset(t, 0xFF, SECTOR);
        *len = SECTOR;
        return t;
    }
    int *kid = malloc(n * sizeof *kid), *order = malloc(n * sizeof *order), *lc = malloc(n * sizeof *lc),
        *rc = malloc(n * sizeof *rc), no = 0;
    uint32_t *off = malloc(n * sizeof *off), pos = 0;
    n = 0;
    for (int k = nodes[dir].kid; k >= 0; k = nodes[k].next) kid[n++] = k;
    qsort(kid, n, sizeof *kid, name_cmp);
    tree_build(kid, 0, n, order, &no, lc, rc);
    for (int j = 0; j < no; j++) {
        int i = order[j];
        uint32_t l = (14 + (uint32_t)strlen(nodes[kid[i]].name) + 3) & ~3u;
        if (pos / SECTOR != (pos + l - 1) / SECTOR) pos = (pos + SECTOR - 1) / SECTOR * SECTOR;
        off[i] = pos;
        pos += l;
    }
    *len = (pos + SECTOR - 1) / SECTOR * SECTOR;
    uint8_t *t = malloc(*len);
    memset(t, 0xFF, *len);
    for (int i = 0; i < n; i++) {
        node_t *k = &nodes[kid[i]];
        uint16_t l = lc[i] >= 0 ? (uint16_t)(off[lc[i]] / 4) : 0, r = rc[i] >= 0 ? (uint16_t)(off[rc[i]] / 4) : 0;
        uint8_t *e = t + off[i];
        size_t nl = strlen(k->name);
        memcpy(e, &l, 2);
        memcpy(e + 2, &r, 2);
        memcpy(e + 4, &k->start, 4);
        memcpy(e + 8, &k->size, 4);
        e[12] = k->is_dir ? 0x10 : 0x20;
        e[13] = (uint8_t)nl;
        memcpy(e + 14, k->name, nl);
    }
    free(kid); free(order); free(lc); free(rc); free(off);
    return t;
}
static uint32_t iso_next;   /* (the next free sector while the ISO is laid out) */
static void iso_tables(int dir)   /* the folders' tables, the deepest first (a table needs its folders' sectors) */
{
    for (int k = nodes[dir].kid; k >= 0; k = nodes[k].next)
        if (nodes[k].is_dir) iso_tables(k);
    uint32_t len;
    uint8_t *t = dir_table(dir, &len);
    nodes[dir].start = iso_next;
    nodes[dir].size = len;
    if (fseek64(oiso, (int64_t)iso_next * SECTOR, SEEK_SET) || fwrite(t, 1, len, oiso) != len)
        die("could not write (disk full?)", out_dir);
    iso_next += len / SECTOR;
    free(t);
}
/* the ISO's layout from the patch's files (sizes): each file's sector into fstart; the tables and the volume
 * descriptor written */
static void iso_layout(char **paths, const uint32_t *sizes, uint32_t no, uint32_t *fstart)
{
    nnodes = 0;
    node_add(-1, "", 0, 1);
    iso_next = 33;
    for (uint32_t k = 0; k < no; k++) {
        int nd = node_path(paths[k]);
        nodes[nd].size = sizes[k];
        nodes[nd].start = sizes[k] ? iso_next : 0;
        fstart[k] = nodes[nd].start;
        iso_next += (sizes[k] + SECTOR - 1) / SECTOR;
    }
    iso_tables(0);
    uint8_t v[SECTOR];
    memset(v, 0, sizeof v);
    memcpy(v, "MICROSOFT*XBOX*MEDIA", 20);
    memcpy(v + 20, &nodes[0].start, 4);
    memcpy(v + 24, &nodes[0].size, 4);
    uint64_t ft = ((uint64_t)time(0) + 11644473600ull) * 10000000ull;   /* (FILETIME: now) */
    memcpy(v + 28, &ft, 8);
    memcpy(v + SECTOR - 20, "MICROSOFT*XBOX*MEDIA", 20);
    if (fseek64(oiso, 32 * SECTOR, SEEK_SET) || fwrite(v, 1, SECTOR, oiso) != SECTOR) die("could not write (disk full?)", out_dir);
}
static void mkdirs(char *path)   /* every folder of path (its last part is the file) */
{
    for (char *c = path + 1; *c; c++)
        if (*c == SEP && c[-1] != ':' && c[-1] != SEP) { *c = 0; u_mkdir(path); *c = SEP; }   /* (not "C:", "\\\\") */
}

/* a folder holds the game when it has default.xbe and a Media folder */
static int is_dir(const char *p) { return u_kind(p) == 2; }
static int is_game(const char *dir)
{
    char p[PLEN];
    snprintf(p, sizeof p, "%s%sdefault.xbe", dir, jsep(dir));
    if (u_kind(p) != 1) return 0;
    snprintf(p, sizeof p, "%s%sMedia", dir, jsep(dir));
    if (is_dir(p)) return 1;
    snprintf(p, sizeof p, "%s%smedia", dir, jsep(dir));
    return is_dir(p);
}
/* the game folder in or near dir (dragged one level too high, or the Media folder itself): found into out. First
 * pass (mods 0): the original game only, so a folder holding both JSRF and JSRF-Rando picks the original;
 * second pass (mods 1): any game, so a Randomizer folder alone gets its own error */
static int find_mods;
static int find_game(const char *dir, int depth, char *out, size_t n)
{
    if (is_game(dir) && (find_mods || !dir_is_mod(dir))) { snprintf(out, n, "%s", dir); return 1; }
    if (depth <= 0) return 0;
    u_dir *d = u_opendir(dir);
    if (!d) return 0;
    const char *e;
    int found = 0;
    char *sub = malloc(PLEN);
    while (!found && (e = u_readdir(d))) {
        if (e[0] == '.') continue;
        snprintf(sub, PLEN, "%s%s%s", dir, jsep(dir), e);
        if (is_dir(sub)) found = find_game(sub, depth - 1, out, n);
    }
    free(sub);
    u_closedir(d);
    return found;
}

static void trim(char *s)
{
    size_t n = strlen(s);
    while (n && (s[n - 1] == '\n' || s[n - 1] == '\r' || s[n - 1] == ' ' || s[n - 1] == SEP || s[n - 1] == '/')) s[--n] = 0;
    if (s[0] == '"') { memmove(s, s + 1, n); n--; if (n && s[n - 1] == '"') s[--n] = 0; }
    while (n && (s[n - 1] == SEP || s[n - 1] == '/')) s[--n] = 0;
#ifdef _WIN32
    if (n == 2 && s[1] == ':') { s[2] = SEP; s[3] = 0; }   /* (a drive's root stays D:\\: "D:" is the current folder on D) */
#endif
}

/* the default output: OUT_NAME (folder) or OUT_NAME.iso, next to the game folder g or the ISO g */
static void default_out(char *out, size_t n, const char *g, int iso_out)
{
    const char *e = strrchr(g, SEP), *name = iso_out ? OUT_NAME ".iso" : OUT_NAME;
    if (strrchr(g, '/') > e) e = strrchr(g, '/');
    if (e) snprintf(out, n, "%.*s%c%s", (int)(e - g), g, SEP, name);
    else if (g[0] && g[strlen(g) - 1] == ':') snprintf(out, n, "%s%c%s", g, SEP, name);   /* (a drive: D:) */
    else snprintf(out, n, "%s", name);
}

static char title_s[512];
static void read_title(void)   /* the build's name: the first version's title without its " [<version>]" */
{
    use_patch(0);
    char *t = rdstr();
    char *e = strrchr(t, '[');
    if (e) { while (e > t && e[-1] == ' ') e--; *e = 0; }
    snprintf(title_s, sizeof title_s, "%s", t);
    free(t);
}
/* one run: game_in (a folder or ISO) -> out_in (0: the default next to the game), a folder or (iso_out) an ISO.
 * An error: die() (the window gets it back through run_jb) */
/* ---- a run: the game found, the patch read, the game's files checked, the mod's files written ---- */

static src_t *src;       /* (the game files the patch reads) */
static uint32_t nsrc;
static uint8_t buf[1 << 20];

static uint32_t pd32(size_t at) { uint32_t v; memcpy(&v, pd + at, 4); return v; }

static void find_input(const char *game_in, char *game, int *folder)   /* the game dragged in: an ISO (opened) or a folder (game_dir) */
{
    snprintf(game, PLEN, "%s", game_in);
    trim(game);
    int kind = u_kind(game);
    *folder = kind == 2;
    if (!kind) die("not found:", game);
    if (kind == 2) {
        char up[PLEN];
        const char *base = strrchr(game, SEP);
        if (!base) base = strrchr(game, '/');
        base = base ? base + 1 : game;
        snprintf(up, sizeof up, "%.*s", (int)(base > game ? base - game - 1 : 0), game);
        trim(up);   /* (D:\\Media -> D:\\, not "D:") */
        char lb[256];
        snprintf(lb, sizeof lb, "%s", base);
        lower(lb);
        int found = 0;
        for (find_mods = 0; find_mods < 2 && !found; find_mods++)
            found = find_game(game, 2, game_dir, sizeof game_dir)
                    || (!strcmp(lb, "media") && find_game(up, 0, game_dir, sizeof game_dir));
        if (!found)
            die("no JSRF game in this folder. Drag in the folder that has default.xbe and the Media folder"
                " (or your JSRF ISO):", game);
        if (strcmp(game_dir, game)) printf("Game found in: %s\n", game_dir);
    } else if (!open_iso(game)) die("not an Xbox ISO (use the JSRF ISO or the extracted game folder):", game);
    else {
        int ok = 0;
        for (int i = 0; i < nents && !ok; i++) ok = !strcmp(ents[i].path, "default.xbe");
        if (!ok) die("this Xbox ISO has no default.xbe, so it isn't a JSRF game ISO:", game);
    }
}

static void read_recipe(void)   /* the patch's head: src, then the billboards' sheets and their pool of ads */
{
    nsrc = rd32();
    src = calloc(nsrc, sizeof *src);
    for (uint32_t i = 0; i < nsrc; i++)
        src[i].path = rd_src(&src[i].size, &src[i].crc, &src[i].npc, &src[i].pc);
    /* the billboards' recipe */
    if (po >= plen) die("the patch is damaged", 0);
    nsheets = pd[po++];
    if (nsheets > 16) die("the patch is damaged", 0);
    for (int i = 0; i < nsheets; i++) {
        sheet_t *sh = &sheets[i];
        sh->src = rd32();
        sh->off = rd32();
        if (po + 4 > plen) die("the patch is damaged", 0);
        sh->width = pd[po] | pd[po + 1] << 8;
        sh->mips = pd[po + 2];
        sh->nslots = pd[po + 3];
        po += 4;
        if (sh->src >= nsrc || sh->nslots > 32 || sh->width < 4 || sh->width > 2048) die("the patch is damaged", 0);
        src[sh->src].verified = 2;
        for (int k = 0; k < sh->nslots; k++) {
            slot_t *r = &sh->slot[k];
            int n;
            if (po >= plen) die("the patch is damaged", 0);
            r->split = pd[po++];
            n = r->split ? 9 : 4;
            if (po + 2 * (size_t)n > plen) die("the patch is damaged", 0);
            for (int j = 0; j < n; j++, po += 2)
                r->r[j] = pd[po] | pd[po + 1] << 8;
        }
    }
    if (po + 2 > plen) die("the patch is damaged", 0);
    npool = pd[po] | pd[po + 1] << 8;
    po += 2;
    if (npool > 512 || po + 2 * (size_t)npool > plen) die("the patch is damaged", 0);
    for (int i = 0; i < npool; i++, po += 2) {
        pool_sheet[i] = pd[po];
        pool_slot[i] = pd[po + 1];
        if (pool_sheet[i] >= nsheets || pool_slot[i] >= sheets[pool_sheet[i]].nslots) die("the patch is damaged", 0);
    }
}

/* the next file of the patch: its path (malloc'd), size, CRC and number of pieces; the pieces follow at po:
 * 0 = bytes of a game file (file, offset, length), 1 = the patch's own (length, bytes), 2 = a billboard (sheet, its ads) */
typedef struct { char *path; uint32_t size, crc, nops; } entry_t;
static entry_t rd_entry(void)
{
    entry_t e;
    e.path = rdstr();
    e.size = rd32();
    e.crc = rd32();
    e.nops = rd32();
    return e;
}

static void skip_op(void)
{
    if (po >= plen) die("the patch is damaged", 0);
    if (pd[po] == 0) po += 13;
    else if (pd[po] == 2) {
        if (po + 2 > plen || pd[po + 1] >= nsheets) die("the patch is damaged", 0);
        po += 2 + 2 * (size_t)sheets[pd[po + 1]].nslots;
    } else po += 5 + (size_t)pd32(po + 1);
}

static void mark_sources(uint32_t no)   /* the game files used by the changed files are checked first (the unchanged ones as they are copied) */
{
    for (uint32_t k = 0; k < no; k++) {
        entry_t e = rd_entry();
        free(e.path);
        int plain = 0;   /* (a whole game file) */
        if (e.nops == 1 && po + 13 <= plen && pd[po] == 0) {
            uint32_t s = pd32(po + 1);
            plain = s < nsrc && pd32(po + 5) == 0 && pd32(po + 9) == src[s].size;
        }
        for (uint32_t j = 0; j < e.nops; j++) {
            if (po + 13 <= plen && pd[po] == 0) {
                uint32_t s = pd32(po + 1);
                if (s >= nsrc) die("the patch is damaged", 0);
                if ((!plain || is_xbe(src[s].path)) && !src[s].verified) src[s].verified = 2;   /* (to check) */
            }
            skip_op();
        }
    }
}

static void check_sources(void)
{
    for (uint32_t i = 0; i < nsrc; i++) {
        progress((int)(250.0 * i / nsrc));
        if (src[i].verified != 2)
            continue;
        int64_t at;
        uint32_t size, crc = 0;
        FILE *f = game_open(src[i].path, &src[i].iso_ent, &at, &size);
        if (!f) die("a game file is missing (an incomplete copy, or not the JSRF USA standalone game?):", src[i].path);
        if (size != src[i].size) die("a game file has the wrong size (not JSRF USA, or a modded game?):", src[i].path);
        for (uint32_t left = size; left;) {
            uint32_t n = left < sizeof buf ? left : sizeof buf;
            if (!read_at(f, at + (size - left), buf, n)) die("could not read", src[i].path);
            crc = crc_add(crc, buf, n);
            left -= n;
        }
        game_close(f);
        if (is_xbe(src[i].path) && xbe_mem) {   /* (region free / media patched: checked by choose_patch) */
            src[i].mem = xbe_mem;
            crc = src[i].crc;
        }
        if (crc != src[i].crc) die("a game file is different (not JSRF USA, or a modded game?):", src[i].path);
        src[i].verified = 1;
    }
}

static void read_billboards(void)   /* the billboard sheets (checked): their top mips decoded; the pool's ads cut out */
{
    for (int i = 0; i < nsheets; i++) {
        sheet_t *sh = &sheets[i];
        size_t n = (size_t)sh->width * sh->width / 2;
        uint8_t *d = malloc(n);
        int64_t at;
        uint32_t size;
        FILE *f = game_open(src[sh->src].path, &src[sh->src].iso_ent, &at, &size);
        if (!f || (uint64_t)sh->off + 32 + n > size || !read_at(f, at + sh->off + 32, d, n)) die("could not read", src[sh->src].path);
        game_close(f);
        sh->img = dxt1_decode(d, sh->width);
        free(d);
    }
    for (int i = 0; i < npool; i++)
        pool_ad[i] = slot_crop(sheets[pool_sheet[i]].img, &sheets[pool_sheet[i]].slot[pool_slot[i]]);
}

static uint32_t *start_iso(uint32_t no)   /* the output ISO, laid out from the files' sizes: each one's first sector */
{
    char **paths = malloc(no * sizeof *paths);
    uint32_t *sizes = malloc(no * sizeof *sizes), *fstart = malloc(no * sizeof *fstart);
    for (uint32_t k = 0; k < no; k++) {
        entry_t e = rd_entry();
        paths[k] = e.path;
        sizes[k] = e.size;
        for (uint32_t j = 0; j < e.nops; j++) skip_op();
    }
    oiso = u_fopen(out_dir, "w+b");
    if (!oiso) die_sys("could not make", out_dir);
    out_started = 1;
    iso_layout(paths, sizes, no, fstart);
    for (uint32_t k = 0; k < no; k++) free(paths[k]);
    free(paths);
    free(sizes);
    return fstart;
}

typedef struct {   /* (the file being written) */
    FILE *f;
    char dest[PLEN];   /* (its name for the messages) */
    uint32_t got, crc;
    int bb;            /* (billboards in it) */
} outf_t;

static void out_bytes(outf_t *o, const uint8_t *p, size_t n)
{
    if (fwrite(p, 1, n, o->f) != n) die("could not write (disk full?)", o->dest);
    o->crc = crc_add(o->crc, p, n);
    o->got += (uint32_t)n;
}

static void out_open(outf_t *o, const char *path, int64_t at)   /* at: its place in the output ISO */
{
    if (oiso) {
        snprintf(o->dest, sizeof o->dest, "%s (in %s)", path, out_dir);
        o->f = oiso;
        if (fseek64(o->f, at, SEEK_SET)) die("could not write (disk full?)", o->dest);
        return;
    }
    snprintf(o->dest, sizeof o->dest, "%s%c%s", out_dir, SEP, path);
    for (char *c = o->dest + strlen(out_dir) + 1; *c; c++)
        if (*c == '/') *c = SEP;
    mkdirs(o->dest);
    o->f = u_fopen(o->dest, "wb");
    if (!o->f) die_sys("could not write", o->dest);
    cur_o = o->f;
    made[nmade++] = strdup(o->dest);
}

static void out_game_bytes(outf_t *o, src_t *s, uint32_t off, uint32_t l)
{
    if ((uint64_t)off + l > s->size) die("the patch is damaged", 0);
    if (s->mem) {
        out_bytes(o, s->mem + off, l);
        return;
    }
    int64_t at;
    uint32_t gsize;
    FILE *f = game_open(s->path, &s->iso_ent, &at, &gsize);
    if (!f) die("a game file is missing (an incomplete copy, or not the JSRF USA standalone game?):", s->path);
    if (gsize != s->size) die("a game file has the wrong size (not JSRF USA, or a modded game?):", s->path);
    for (uint32_t left = l; left;) {
        uint32_t n = left < sizeof buf ? left : sizeof buf;
        if (!read_at(f, at + off + (l - left), buf, n)) die("could not read", s->path);
        out_bytes(o, buf, n);
        left -= n;
    }
    game_close(f);
}

static void out_billboard(outf_t *o, int si, size_t at)   /* sheet si with the ads picked at `at` */
{
    sheet_t *sh = &sheets[si];
    uint16_t picks[32];
    for (int k = 0; k < sh->nslots; k++) {
        picks[k] = (uint16_t)(pd[at + 2 * k] | pd[at + 1 + 2 * k] << 8);
        if (picks[k] >= npool) die("the patch is damaged", 0);
    }
    size_t n = mip_size(sh->width, sh->mips);
    uint8_t *b = malloc(n);
    billboard(si, picks, b);
    out_bytes(o, b, n);
    free(b);
    o->bb++;
}

static void out_op(outf_t *o)   /* the next piece */
{
    size_t at = po;
    skip_op();
    if (po > plen) die("the patch is damaged", 0);
    if (pd[at] == 0) {
        uint32_t s = pd32(at + 1);
        if (s >= nsrc) die("the patch is damaged", 0);
        out_game_bytes(o, &src[s], pd32(at + 5), pd32(at + 9));
    } else if (pd[at] == 2) out_billboard(o, pd[at + 1], at + 2);
    else out_bytes(o, pd + at + 5, pd32(at + 1));
}

static void add_region(const char *dest, uint32_t size, int64_t at)   /* the tester's media, and their region added to the mod's default.xbe */
{
    uint8_t h[0x1000], want[8];
    uint32_t n = size < sizeof h ? size : (uint32_t)sizeof h, c;
    int64_t xb = oiso ? at : 0;
    FILE *x = oiso ? oiso : u_fopen(dest, "r+b");
    if (!x || fseek64(x, xb, SEEK_SET) || fread(h, 1, n, x) != n || !(c = xbe_cert(h, n)))
        die("could not patch the region of", dest);
    memcpy(want, xbe_theirs, 4);
    for (int b = 0; b < 4; b++) want[4 + b] = h[c + 0xA0 + b] | xbe_theirs[4 + b];
    if (memcmp(want, h + c + 0x9C, 8)) {
        fseek64(x, xb + c + 0x9C, SEEK_SET);
        if (fwrite(want, 1, 8, x) != 8) die("could not write (disk full?)", dest);
    }
    if (!oiso && fclose(x)) die("could not write (disk full?)", dest);
}

static int write_file(const entry_t *e, int64_t at)   /* returns 1 if its billboards came out a few pixels off the build's */
{
    static outf_t o;
    o.got = o.crc = 0;
    o.bb = 0;
    out_open(&o, e->path, at);
    for (uint32_t j = 0; j < e->nops; j++) out_op(&o);
    if (!oiso) {
        cur_o = 0;
        if (fclose(o.f)) die("could not write (disk full?)", o.dest);
    }
    int off = o.bb && o.got == e->size && o.crc != e->crc;   /* (this PC's maths library) */
    if (!off && (o.got != e->size || (o.crc != e->crc && !(xbe_tolerant && is_xbe(e->path))))) {   /* (theirs: checked by pieces) */
        printf("\n");
        die("a game file is different (not JSRF USA, or a modded game?); the file it made is wrong:", e->path);
    }
    if (is_xbe(e->path)) add_region(o.dest, e->size, at);   /* (after the check) */
    return off;
}

static void pick_patch(const char *game, int folder, const char *out_in, int iso_out)   /* where the output goes; the game's version */
{
    if (out_in) snprintf(out_dir, sizeof out_dir, "%s", out_in);
    else default_out(out_dir, sizeof out_dir, folder ? game_dir : game, iso_out);   /* (user, 2026-11-20) */
    trim(out_dir);

    int k = choose_patch();   /* (first: a JSRF-Rando folder dragged in gets its own error, not "already exists") */
    if (k < 0)
        die("this game isn't a version the patcher knows (JSRF USA, Europe or Japan, unmodded). Its default.xbe is different", 0);
    if (u_kind(out_dir))
        die(iso_out ? "the output ISO already exists, delete or rename it first:"
                    : "the output folder already exists, delete or rename it first:", out_dir);
    printf("Output %s: %s\n\n", iso_out ? "ISO" : "folder", out_dir);
    use_patch(k);
    char *vtitle = rdstr();
    if (np > 1) printf("Your game: %s\n", strrchr(vtitle, '[') ? strrchr(vtitle, '[') : vtitle);
    free(vtitle);
}

static void run(const char *game_in, const char *out_in, int iso_out)
{
    /* (a fresh start: the window can run again after an error or a success) */
    if (iso) { fclose(iso); iso = 0; }
    nents = 0; iso_base = 0; game_dir[0] = 0; xbe_mem = 0; xbe_tolerant = 0; nsheets = npool = 0;
    memset(xbe_theirs, 0, sizeof xbe_theirs);
    nmade = 0; out_started = 0; want_iso = iso_out;
    run_active = 1;
    progress(0);
    char game[PLEN];
    int folder;
    find_input(game_in, game, &folder);
    pick_patch(game, folder, out_in, iso_out);
    read_recipe();
    uint32_t no = rd32();
    size_t ops_at = po;

    printf("Checking your game files...\n");
    mark_sources(no);
    check_sources();
    read_billboards();

    /* every file of the mod (an ISO: laid out first) */
    uint32_t *fstart = 0;
    po = ops_at;
    if (iso_out) fstart = start_iso(no);
    else {
        if (u_mkdir(out_dir)) die_sys("could not make the folder", out_dir);
        out_started = 1;
        made = realloc(made, (no + 1) * sizeof *made);
    }
    po = ops_at;
    int bb_off = 0;
    for (uint32_t k = 0; k < no; k++) {
        entry_t e = rd_entry();
        progress(250 + (int)(750.0 * k / no));
        if (!gui) {
            printf("\r[%u/%u] %-60.60s", k + 1, no, e.path);
            fflush(stdout);
        }
        bb_off += write_file(&e, iso_out ? (int64_t)fstart[k] * SECTOR : 0);
        free(e.path);
    }
    if (iso_out) {
        FILE *f = oiso;
        oiso = 0;
        if (fclose(f)) die("could not write (disk full?)", out_dir);
    }
    free(fstart);
    if (iso) { fclose(iso); iso = 0; }
    run_active = 0;
    out_started = 0;
    progress(1000);
    printf("\n\nDone: %u files in\n  %s\n", no, out_dir);
    if (bb_off)
        printf("(%d billboard pictures came out slightly different from the original build; harmless)\n", bb_off);
    printf("\n");
    if (iso_out) printf("xemu: load %s (Machine > Load Disc...).\n", OUT_NAME ".iso");
    else {
        printf("Original Xbox: copy the %s folder to the Xbox (e.g. E:\\Games\\) and run its default.xbe.\n", OUT_NAME);
        printf("Cxbx-Reloaded: open its default.xbe.\n");
    }
}


/* ---- crash logs (user 2026-12-02): the randomizer's debug builds write CRASH.TXT / FREEZE.TXT / STATE.TXT (+ the load
 * logs, STALL.TXT) to T:\ = E:\TDATA\5345000a\. get_logs copies them into a "JSRF-Rando logs" folder beside the patcher, from
 *   - xemu: its hard disk image (xbox_hdd.qcow2, uncompressed clusters; or a raw image), E: read here (the same
 *     reader as tools/fatx_read.py: the qcow2 L1 / L2 tables, FATX at 0xABE80000);
 *   - Cxbx-Reloaded: its EmuDisk folder (or Partition1, or TDATA\5345000a itself): plain files.
 * Returns the number of logs copied, -1 with err_msg set. */
static const char *const LOG_NAMES[] = { "CRASH.TXT", "FREEZE.TXT", "STALL.TXT", "STATE.TXT", "TRIGGER.TXT", "JSRFFAIL.TXT", "JSRFLOG.TXT", "SPOILER.TXT" };
#define LOG_N 8   /* (SPOILER.TXT: every rando build since v0.9, the last New Game / loaded run's spoiler log) */
#define FX_E 0xABE80000ULL
#define FX_E_SIZE 0x1312D6000ULL
typedef struct {
    FILE *f;
    int qcow, fat32;
    uint32_t cs, l2n, l1n, clus, root;
    uint64_t *l1, l2_at, fat_off, data_off;
    uint8_t *l2;
} fatx_t;
static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
static uint64_t be64(const uint8_t *p) { return (uint64_t)be32(p) << 32 | be32(p + 4); }

static int fx_read(fatx_t *x, uint64_t off, uint8_t *buf, uint32_t n)
{
    if (!x->qcow)
        return read_at(x->f, (int64_t)off, buf, n);
    while (n) {
        uint64_t ci = off / x->cs, l1i = ci / x->l2n;
        uint32_t co = (uint32_t)(off % x->cs), take = x->cs - co < n ? x->cs - co : n;
        uint64_t e1 = l1i < x->l1n ? x->l1[l1i] & 0x00fffffffffffe00ULL : 0;
        int got = 0;
        if (e1) {
            if (x->l2_at != e1) {
                if (!read_at(x->f, (int64_t)e1, x->l2, x->cs)) return 0;
                x->l2_at = e1;
            }
            uint64_t e2 = be64(x->l2 + (ci % x->l2n) * 8), ho = e2 & 0x00fffffffffffe00ULL;
            if (e2 & (1ULL << 62)) return 0;   /* (a compressed cluster: not in xemu's images) */
            if (ho && !(e2 & 1)) {
                if (!read_at(x->f, (int64_t)(ho + co), buf, take)) return 0;
                got = 1;
            }
        }
        if (!got) memset(buf, 0, take);
        buf += take;
        off += take;
        n -= take;
    }
    return 1;
}

static void fx_close(fatx_t *x) { if (x->f) fclose(x->f); free(x->l1); free(x->l2); memset(x, 0, sizeof *x); }

static int fx_open(fatx_t *x, const char *path)
{
    memset(x, 0, sizeof *x);
    uint8_t h[104], sb[16];
    if (!(x->f = u_fopen(path, "rb")) || !read_at(x->f, 0, h, sizeof h)) {
        snprintf(err_msg, sizeof err_msg, "Couldn't open %s. If xemu is running, close it first.", path);
        if (x->f) fx_close(x);
        return 0;
    }
    x->qcow = !memcmp(h, "QFI\xfb", 4);
    if (x->qcow) {
        x->cs = 1u << be32(h + 20);
        x->l2n = x->cs / 8;
        x->l1n = be32(h + 36);
        x->l1 = malloc((size_t)x->l1n * 8 + 8);
        x->l2 = malloc(x->cs);
        uint8_t *raw = malloc((size_t)x->l1n * 8 + 8);
        int ok = x->cs >= 512 && x->cs <= (1u << 21) && x->l1 && x->l2 && raw && read_at(x->f, (int64_t)be64(h + 40), raw, (size_t)x->l1n * 8);
        for (uint32_t i = 0; ok && i < x->l1n; i++) x->l1[i] = be64(raw + 8 * i);
        free(raw);
        x->l2_at = ~0ULL;
        if (!ok) { snprintf(err_msg, sizeof err_msg, "%s isn't a disk image xemu made (or it's damaged).", path); fx_close(x); return 0; }
    }
    if (!fx_read(x, FX_E, sb, sizeof sb) || memcmp(sb, "FATX", 4)) {
        snprintf(err_msg, sizeof err_msg, "%s has no Xbox E: drive (choose xemu's hard disk, xbox_hdd.qcow2).", path);
        fx_close(x);
        return 0;
    }
    uint32_t spc = (uint32_t)sb[8] | (uint32_t)sb[9] << 8 | (uint32_t)sb[10] << 16 | (uint32_t)sb[11] << 24;
    x->root = (uint32_t)sb[12] | (uint32_t)sb[13] << 8 | (uint32_t)sb[14] << 16 | (uint32_t)sb[15] << 24;
    x->clus = spc * 512;
    if (!x->clus) { snprintf(err_msg, sizeof err_msg, "%s: the E: drive looks damaged.", path); fx_close(x); return 0; }
    uint64_t nclus = FX_E_SIZE / x->clus;
    x->fat32 = nclus >= 0xfff0;
    uint64_t fatsz = ((nclus + 1) * (x->fat32 ? 4 : 2) + 0xfff) & ~0xfffULL;
    x->fat_off = FX_E + 0x1000;
    x->data_off = x->fat_off + fatsz;
    return 1;
}

static uint32_t fx_next(fatx_t *x, uint32_t c)
{
    uint8_t b[4] = { 0 };
    if (!fx_read(x, x->fat_off + (uint64_t)c * (x->fat32 ? 4 : 2), b, x->fat32 ? 4 : 2)) return 0;
    return x->fat32 ? (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24 : (uint32_t)b[0] | (uint32_t)b[1] << 8;
}

/* a chain's bytes (malloc'd; n: at most this many, 0 = all) */
static uint8_t *fx_chain(fatx_t *x, uint32_t c, uint32_t n, uint32_t *got)
{
    uint32_t end = x->fat32 ? 0xfffffff0u : 0xfff0u, have = 0, cap = 0, steps = 0;
    uint8_t *b = 0;
    while (c > 0 && c < end && steps++ < 100000 && (!n || have < n)) {
        if (have + x->clus > cap) { cap = (have + x->clus) * 2; uint8_t *nb = realloc(b, cap); if (!nb) { free(b); return 0; } b = nb; }
        if (!fx_read(x, x->data_off + (uint64_t)(c - 1) * x->clus, b + have, x->clus)) { free(b); return 0; }
        have += x->clus;
        c = fx_next(x, c);
    }
    *got = n && have > n ? n : have;
    return b;
}

static int fx_find(fatx_t *x, uint32_t dir, const char *name, uint32_t *fc, uint32_t *size)
{
    uint32_t n = 0;
    uint8_t *d = fx_chain(x, dir, 0, &n);
    int found = 0;
    for (uint32_t i = 0; d && i + 64 <= n && !found; i += 64) {
        uint8_t nl = d[i];
        if (nl == 0 || nl == 0xff) break;
        if (nl == 0xe5 || nl > 42) continue;
        if (strlen(name) == nl && !strncasecmp((const char *)d + i + 2, name, nl)) {
            memcpy(fc, d + i + 44, 4);   /* (little-endian hosts: Windows, the test build) */
            memcpy(size, d + i + 48, 4);
            found = 1;
        }
    }
    free(d);
    return found;
}

static int save_log(const char *dir, const char *name, const uint8_t *b, uint32_t n)
{
    char p[PLEN];
    snprintf(p, sizeof p, "%s%s%s", dir, jsep(dir), name);
    FILE *f = u_fopen(p, "wb");
    if (!f) return 0;
    int ok = fwrite(b, 1, n, f) == n;
    return fclose(f) == 0 && ok;
}

static int get_logs(const char *src, const char *out, char *list, size_t list_n)
{
    int copied = 0;
    list[0] = 0;
    if (u_kind(out) != 2 && u_mkdir(out)) { snprintf(err_msg, sizeof err_msg, "Couldn't make the folder %s.", out); return -1; }
    if (u_kind(src) == 2) {   /* Cxbx-Reloaded: plain files */
        static const char *const sub[] = { "", "TDATA\\5345000a", "Partition1\\TDATA\\5345000a", "EmuDisk\\Partition1\\TDATA\\5345000a" };
        for (int s = 0; s < 4 && !copied; s++)
            for (int i = 0; i < LOG_N; i++) {
                char p[PLEN];
                snprintf(p, sizeof p, "%s%s%s%s%s", src, *sub[s] ? jsep(src) : "", sub[s], *sub[s] ? "\\" : jsep(src), LOG_NAMES[i]);
#ifndef _WIN32
                for (char *c = p + strlen(src); *c; c++) if (*c == '\\') *c = '/';
#endif
                FILE *f = u_fopen(p, "rb");
                if (!f) continue;
                uint8_t *b = malloc(1 << 20);
                size_t n = b ? fread(b, 1, 1 << 20, f) : 0;
                fclose(f);
                if (b && save_log(out, LOG_NAMES[i], b, (uint32_t)n)) {
                    copied++;
                    snprintf(list + strlen(list), list_n - strlen(list), "%s%s", strlen(list) ? ", " : "", LOG_NAMES[i]);
                }
                free(b);
            }
        if (!copied) snprintf(err_msg, sizeof err_msg, "No logs in %s. Choose Cxbx-Reloaded's EmuDisk folder (the logs are in "
                              "EmuDisk\\Partition1\\TDATA\\5345000a).", src);
        return copied ? copied : -1;
    }
    fatx_t x;
    if (!fx_open(&x, src)) return -1;
    uint32_t c1, c2, sz;
    if (!fx_find(&x, x.root, "TDATA", &c1, &sz) || !fx_find(&x, c1, "5345000a", &c2, &sz)) {
        snprintf(err_msg, sizeof err_msg, "This disk has no JSRF save folder (E:\\TDATA\\5345000a): play the Randomizer on it first.");
        fx_close(&x);
        return -1;
    }
    for (int i = 0; i < LOG_N; i++) {
        uint32_t fc, n = 0;
        if (!fx_find(&x, c2, LOG_NAMES[i], &fc, &sz)) continue;
        uint8_t *b = sz ? fx_chain(&x, fc, sz, &n) : 0;
        if ((b || !sz) && save_log(out, LOG_NAMES[i], b ? b : (const uint8_t *)"", n)) {
            copied++;
            snprintf(list + strlen(list), list_n - strlen(list), "%s%s", strlen(list) ? ", " : "", LOG_NAMES[i]);
        }
        free(b);
    }
    fx_close(&x);
    if (!copied) { snprintf(err_msg, sizeof err_msg, "No logs on this disk yet (none of CRASH / FREEZE / STATE / SPOILER.TXT)."); return -1; }
    return copied;
}

#ifndef _WIN32
static void gui_log(const char *text) { (void)text; }
static void gui_progress(int permille) { (void)permille; }
#include "update.c"

int main(int argc, char **argv)
{
    crc_init();
    int iso_out = 0;
    const char *exe = argv[0];
    if (argc > 2 && !strcmp(argv[1], "--logs")) {   /* (--logs <xemu disk image or Cxbx folder> [out folder]: the GUI's button) */
        char list[256];
        int n = get_logs(argv[2], argc > 3 ? argv[3] : "JSRF-Rando logs", list, sizeof list);
        if (n < 0) { fprintf(stderr, "%s\n", err_msg); return 1; }
        printf("%d logs: %s\n", n, list);
        return 0;
    }
    if (argc == 4 && !strcmp(argv[1], "--update")) {   /* (--update <GitHub's answer, a file> <version>: the update check's reading) */
        static char js[1 << 20];
        update_t u;
        FILE *f = u_fopen(argv[2], "rb");
        if (f) { js[fread(js, 1, sizeof js - 1, f)] = 0; fclose(f); }
        if (update_read(js, argv[3], &u)) printf("newer: %s\n", u.ver);
        else printf("nothing newer\n");
        return 0;
    }
    if (argc > 1 && !strcmp(argv[1], "--iso")) { iso_out = 1; argv++; argc--; }
    interactive = argc < 3;
    if (!load_patch(exe, argc > 3 ? argv[3] : 0))
        die("no patch found in this program (or the patch file given)", 0);
    read_title();
    printf("%s\nJSRF patcher: builds the mod's game from your own Jet Set Radio Future (USA, Europe or Japan).\n\n", title_s);
    char game[PLEN];
    if (argc > 1) snprintf(game, sizeof game, "%s", argv[1]);
    else {
        printf("Drag your JSRF game folder (the one with default.xbe) or your JSRF ISO into this window, then press Enter:\n> ");
        fflush(stdout);
        if (!fgets(game, sizeof game, stdin)) die("no game given", 0);
    }
    run(game, argc > 2 ? argv[2] : 0, iso_out);
    finish(0);
    return 0;
}
#endif

#ifdef _WIN32
/* ---- the window (Windows): where they play (Xbox / Cxbx: a folder; xemu: an ISO), their game (an ISO file or a
 * game folder: browse buttons, or drag it onto the window / the exe), a Make button, a progress bar, a status box
 * (green: done, red: error, blue: working) and the log. The run is on its own thread; an error comes back through
 * run_jb. */
#include <commctrl.h>
#include <commdlg.h>
#define COBJMACROS
#include <shlobj.h>
#include <shobjidl.h>
#include <shellapi.h>

enum { ID_XBOX = 101, ID_XEMU, ID_PATH, ID_ISO, ID_FOLDER, ID_MAKE, ID_PROG, ID_STATUS, ID_LOG, ID_LOGS_XEMU, ID_LOGS_CXBX, ID_UPDATE };
enum { WM_RUN_LOG = WM_APP + 1, WM_RUN_PROGRESS, WM_RUN_DONE, WM_UPDATE };
enum { ST_IDLE, ST_WORK, ST_OK, ST_ERR };
static HWND hwnd_main, h_xbox, h_xemu, h_path, h_iso, h_folder, h_make, h_prog, h_status, h_log, h_logs_xemu, h_logs_cxbx, h_update;
static char *exe_self;   /* (the patcher's own path: the logs folder goes beside it) */
static HFONT font_ui, font_bold, font_title;
static int st_kind;
static char st_text[8192];
static char run_game[PLEN];
static wchar_t *W(const char *s) { return u_wide(s, 0); }   /* (UTF-8 -> UTF-16 for the window; malloc'd) */
static int run_iso_out;
#include "update.c"

static void fit_status(void);   /* (below) */
static void set_status(int kind, const char *text)
{
    st_kind = kind;
    snprintf(st_text, sizeof st_text, "%s", text);
    fit_status();
    InvalidateRect(h_status, 0, TRUE);
}

/* (from the run's thread: SendMessage waits for the window to take it) */
static void gui_log(const char *text)
{
    char b[16384];
    size_t n = 0;
    for (const char *c = text; *c && n + 2 < sizeof b; c++) {
        if (*c == '\r') continue;
        if (*c == '\n') b[n++] = '\r';
        b[n++] = *c;
    }
    b[n] = 0;
    if (n) { wchar_t *w = W(b); SendMessageW(hwnd_main, WM_RUN_LOG, 0, (LPARAM)w); free(w); }
}
static void gui_progress(int permille) { PostMessageW(hwnd_main, WM_RUN_PROGRESS, (WPARAM)permille, 0); }

static DWORD WINAPI run_thread(LPVOID arg)
{
    (void)arg;
    int ok = 0;
    if (!setjmp(run_jb)) {
        run(run_game, 0, run_iso_out);
        ok = 1;
    } else {
        printf("\nERROR: %s\n", err_msg);
    }
    PostMessageW(hwnd_main, WM_RUN_DONE, (WPARAM)ok, 0);
    return 0;
}

static void enable_inputs(BOOL on)
{
    HWND hs[] = { h_xbox, h_xemu, h_path, h_iso, h_folder, h_make, h_logs_xemu, h_logs_cxbx };
    for (int i = 0; i < 8; i++) EnableWindow(hs[i], on);
    DragAcceptFiles(hwnd_main, on);
}

static void start_run(void)
{
    int xbox = SendMessageW(h_xbox, BM_GETCHECK, 0, 0) == BST_CHECKED;
    int xemu = SendMessageW(h_xemu, BM_GETCHECK, 0, 0) == BST_CHECKED;
    int n = GetWindowTextLengthW(h_path);
    wchar_t *w = calloc((size_t)n + 1, sizeof *w);
    GetWindowTextW(h_path, w, n + 1);
    char *u = u_utf8(w);
    snprintf(run_game, sizeof run_game, "%s", u);
    free(u);
    free(w);
    trim(run_game);
    if (!xbox && !xemu) {
        set_status(ST_ERR, "Choose where you will play first (step 1): Original Xbox / Cxbx-Reloaded, or xemu.");
        return;
    }
    if (!run_game[0]) {
        set_status(ST_ERR, "Choose your JSRF game first (step 2): your JSRF ISO, or the game folder with default.xbe and Media.");
        return;
    }
    run_iso_out = xemu;
    SetWindowTextW(h_log, L"");
    SendMessageW(h_prog, PBM_SETPOS, 0, 0);
    set_status(ST_WORK, xemu ? "Making JSRF-Rando.iso... (this takes a minute or two; keep this window open)"
                             : "Making the JSRF-Rando folder... (this takes a minute or two; keep this window open)");
    enable_inputs(FALSE);
    HANDLE t = CreateThread(0, 16 << 20, run_thread, 0, 0, 0);
    if (t) CloseHandle(t);
    else { enable_inputs(TRUE); set_status(ST_ERR, "Could not start (out of memory?)."); }
}

/* the pickers: the Vista+ file dialog (IFileOpenDialog), its own checks off (the patcher checks the game itself) and
 * the path read as SIGDN_FILESYSPATH, which has no length limit. The old GetOpenFileNameW failed on a long path
 * with Windows' "The APPX file can not be accessed because it is not encrypted as expected" (error 409; user,
 * 2026-11-20). If the dialog fails anyway: a red message to paste or drag the path instead (both take any length). */
static void pick_to(int folder, const wchar_t *title, int logs, wchar_t **result);
static void pick(int folder) { pick_to(folder, 0, 0, 0); }
static void pick_to(int folder, const wchar_t *title, int logs, wchar_t **result)
{
    IFileOpenDialog *d = 0;
    HRESULT hr = CoCreateInstance(&CLSID_FileOpenDialog, 0, CLSCTX_INPROC_SERVER, &IID_IFileOpenDialog, (void **)&d);
    if (SUCCEEDED(hr)) {
        FILEOPENDIALOGOPTIONS o = 0;
        IFileOpenDialog_GetOptions(d, &o);
        o |= FOS_FORCEFILESYSTEM | FOS_NOVALIDATE | FOS_DONTADDTORECENT | FOS_NOCHANGEDIR;
        o &= ~(FILEOPENDIALOGOPTIONS)(FOS_FILEMUSTEXIST | FOS_PATHMUSTEXIST | FOS_CREATEPROMPT);
        if (logs && folder) {
            o |= FOS_PICKFOLDERS;
            IFileOpenDialog_SetTitle(d, title);
        } else if (logs) {
            static const COMDLG_FILTERSPEC types[] = { { L"xemu hard disk (*.qcow2)", L"*.qcow2" },
                                                       { L"All files (*.*)", L"*.*" } };
            IFileOpenDialog_SetFileTypes(d, 2, types);
            IFileOpenDialog_SetTitle(d, title);
        } else if (folder) {
            o |= FOS_PICKFOLDERS;
            IFileOpenDialog_SetTitle(d, L"Choose your Jet Set Radio Future game folder (the one with default.xbe and Media)");
        } else {
            static const COMDLG_FILTERSPEC types[] = { { L"Xbox ISO (*.iso, *.xiso)", L"*.iso;*.xiso" },
                                                       { L"All files (*.*)", L"*.*" } };
            IFileOpenDialog_SetFileTypes(d, 2, types);
            IFileOpenDialog_SetTitle(d, L"Choose your Jet Set Radio Future ISO");
        }
        IFileOpenDialog_SetOptions(d, o);
        hr = IFileOpenDialog_Show(d, hwnd_main);
        if (SUCCEEDED(hr)) {
            IShellItem *it = 0;
            hr = IFileOpenDialog_GetResult(d, &it);
            if (SUCCEEDED(hr)) {
                wchar_t *path = 0;
                hr = IShellItem_GetDisplayName(it, SIGDN_FILESYSPATH, &path);
                if (SUCCEEDED(hr) && result) { *result = _wcsdup(path); CoTaskMemFree(path); }
                else if (SUCCEEDED(hr)) { SetWindowTextW(h_path, path); CoTaskMemFree(path); }
                IShellItem_Release(it);
            }
        }
        IFileOpenDialog_Release(d);
    }
    if (FAILED(hr) && hr != HRESULT_FROM_WIN32(ERROR_CANCELLED)) {
        char b[1024];
        snprintf(b, sizeof b, "Windows' file picker couldn't open that %s (error %08lX). Paste its path into the box "
                 "instead (in Explorer: Shift + right-click it > Copy as path), or drag it onto this window.",
                 folder ? "folder" : "file", (unsigned long)hr);
        set_status(ST_ERR, b);
    }
}
static void browse_iso(void) { pick(0); }

/* "Get crash logs": xemu's disk image or Cxbx's EmuDisk folder -> "JSRF-Rando logs" beside the patcher (get_logs),
 * then that folder opens in Explorer */
static void logs_button(int cxbx)
{
    wchar_t *src = 0;
    pick_to(cxbx, cxbx ? L"Choose Cxbx-Reloaded's EmuDisk folder (in the Cxbx-Reloaded folder)"
                       : L"Choose xemu's hard disk: xbox_hdd.qcow2 (xemu: Machine > Settings > System > Hard Disk). Close xemu first.",
            1, &src);
    if (!src) return;
    char *u = u_utf8(src);
    free(src);
    char out[PLEN];
    snprintf(out, sizeof out, "%s", exe_self ? exe_self : "");
    char *slash = strrchr(out, '\\');
    if (slash) slash[1] = 0; else out[0] = 0;
    snprintf(out + strlen(out), sizeof out - strlen(out), "JSRF-Rando logs");
    char list[256], b[PLEN + 1024];
    int n = get_logs(u, out, list, sizeof list);
    free(u);
    if (n < 0) {
        snprintf(b, sizeof b, "Logs: %s", err_msg);
        set_status(ST_ERR, b);
        return;
    }
    snprintf(b, sizeof b, "Copied %d file%s (%s) to:\n%s\n\nSPOILER.TXT = your last New Game or loaded run. Send the other files with a bug report.", n, n == 1 ? "" : "s", list, out);
    set_status(ST_OK, b);
    wchar_t *w = W(out);
    ShellExecuteW(hwnd_main, L"open", w, 0, 0, SW_SHOWNORMAL);
    free(w);
}
static void browse_folder(void) { pick(1); }

static HWND add(const wchar_t *cls, const char *text, DWORD style, int x, int y, int w, int h, int id, HFONT f)
{
    wchar_t *t = W(text);
    HWND c = CreateWindowExW(!wcscmp(cls, L"EDIT") ? WS_EX_CLIENTEDGE : 0, cls, t, WS_CHILD | WS_VISIBLE | style,
                             x, y, w, h, hwnd_main, (HMENU)(INT_PTR)id, GetModuleHandleW(0), 0);
    free(t);
    SendMessageW(c, WM_SETFONT, (WPARAM)f, TRUE);
    return c;
}

#define W_CLIENT 640
#define UPDATE_W 170   /* (the header's "v1.0 is out!" button) */
/* a label's height for width w in font f, wrapped as the STATIC control wraps it (user 2026-12-02: "(You can also drag
 * ...) or paste its path into the" was cut off: every label had a fixed one-line height, so a long one, or a bigger
 * Windows font, lost its end) */
static int text_h(const char *text, HFONT f, int w)
{
    HDC dc = GetDC(hwnd_main);
    HGDIOBJ old = SelectObject(dc, f);
    RECT r = { 0, 0, w, 0 };
    wchar_t *t = W(text);
    DrawTextW(dc, t, -1, &r, DT_CALCRECT | DT_WORDBREAK | DT_NOPREFIX | DT_EDITCONTROL);
    free(t);
    SelectObject(dc, old);
    ReleaseDC(hwnd_main, dc);
    return r.bottom + 2;
}
static HWND label(const char *text, int x, int *y, int w, HFONT f, int gap)   /* (wraps; *y moves past it + gap) */
{
    int h = text_h(text, f, w);
    HWND c = add(L"STATIC", text, SS_LEFT | SS_NOPREFIX, x, *y, w, h, 0, f);
    *y += h + gap;
    return c;
}
static HWND radio(const char *text, DWORD style, int x, int *y, int w, int id)   /* (the circle takes ~24 px) */
{
    int h = text_h(text, font_ui, w - 24);
    if (h < 22) h = 22;
    HWND c = add(L"BUTTON", text, style | BS_MULTILINE | BS_TOP, x, *y, w, h, id, font_ui);
    *y += h + 2;
    return c;
}
static int client_h = 664;

/* The look (user 2026-12-04: "make the patcher more visually appealing, add borders to every specific section and add
 * contrasts"): a dark header band (title, line) with a cyan rule under it, then each section a white card (a dark
 * border, a cyan bar at its left, its bold title) on a grey-blue window; the Make button cyan (owner-drawn). Painted
 * in WM_PAINT; the window clips its children, the labels / radios take their background from WM_CTLCOLORSTATIC. */
#define C_WINDOW RGB(226, 231, 238)
#define C_HEAD RGB(22, 30, 42)
#define C_HEAD_SUB RGB(186, 200, 216)
#define C_ACCENT RGB(0, 231, 231)   /* (the "Now Loading" text's cyan; user: "instead of the bright green use the now loading screen cyan") */
#define C_ACCENT_HOVER RGB(110, 246, 246)   /* (the Make button under the mouse: lighter) */
#define C_ACCENT_DARK RGB(0, 138, 140)   /* (the Now Loading screen's teal: the pressed button, its edge) */
#define C_CARD RGB(255, 255, 255)
#define C_EDGE RGB(70, 82, 96)   /* (user: "make the borders darker") */
#define C_TITLE RGB(22, 30, 42)
#define C_HINT RGB(96, 106, 118)
#define MARGIN 14
#define PAD 14   /* (inside a card: the bar is 5 of it) */
#define BAR 5
#define CARDS 8
static RECT cards[CARDS];
static int n_cards, head_h, card_top;
static HWND h_title, h_sub, h_hint, h_sec[CARDS];
static HBRUSH br_window, br_head, br_card;

static LRESULT CALLBACK make_proc(HWND h, UINT m, WPARAM wp, LPARAM lp, UINT_PTR id, DWORD_PTR ref);   /* (below) */

static void card_begin(int *y, int x, int w, const char *title)
{
    card_top = *y;
    *y += PAD - 2;
    h_sec[n_cards] = label(title, x + PAD, y, w - 2 * PAD, font_bold, 6);
}
static void card_end(int *y, int x, int w)
{
    *y += PAD - 4;
    if (n_cards < CARDS) SetRect(&cards[n_cards++], x, card_top, x + w, *y);
    *y += 10;
}

/* The status box is as tall as its text (user 2026-12-16: a long error lost its last lines in the fixed 92 px box).
 * The room comes from the Details log first (down to LOG_MIN), then the window grows. Everything laid out below the
 * box keeps its first place in below[]; fit_status moves it from there. */
#define STATUS_MIN 92
#define STATUS_PADX 12
#define STATUS_PADY 8
#define LOG_H 150
#define LOG_MIN 60
#define BELOW 12
static struct { HWND h; RECT r; } below[BELOW];
static int n_below, card_status;   /* (card_status: the status box's card; the log's is the next one) */
static RECT status_r, log_r, cards0[CARDS];

static RECT child_rect(HWND c)
{
    RECT r;
    GetWindowRect(c, &r);
    MapWindowPoints(0, hwnd_main, (POINT *)&r, 2);
    return r;
}
static void fit_init(void)   /* (after make_controls: the places with the smallest box) */
{
    status_r = child_rect(h_status);
    log_r = child_rect(h_log);
    memcpy(cards0, cards, sizeof cards0);
    for (int i = 0; i < n_cards; i++)
        if (cards[i].top < status_r.top && cards[i].bottom > status_r.top) card_status = i;
    for (HWND c = GetWindow(hwnd_main, GW_CHILD); c; c = GetWindow(c, GW_HWNDNEXT)) {
        RECT r = child_rect(c);
        if (r.top >= status_r.bottom && c != h_log && n_below < BELOW) { below[n_below].h = c; below[n_below++].r = r; }
    }
}
static void fit_window(int h)   /* (the window for a client area h tall, kept on the screen) */
{
    RECT rc = { 0, 0, W_CLIENT, h }, at, work;
    AdjustWindowRect(&rc, (DWORD)GetWindowLongPtrW(hwnd_main, GWL_STYLE), FALSE);
    int wh = rc.bottom - rc.top;
    if (IsIconic(hwnd_main)) {   /* (minimized during the run: the size it comes back with) */
        WINDOWPLACEMENT wp = { .length = sizeof wp };
        GetWindowPlacement(hwnd_main, &wp);
        wp.rcNormalPosition.bottom = wp.rcNormalPosition.top + wh;
        SetWindowPlacement(hwnd_main, &wp);
        return;
    }
    GetWindowRect(hwnd_main, &at);
    int top = at.top;
    MONITORINFO mi = { .cbSize = sizeof mi };
    if (GetMonitorInfoW(MonitorFromWindow(hwnd_main, MONITOR_DEFAULTTONEAREST), &mi)) {
        work = mi.rcWork;
        if (wh > at.bottom - at.top && top + wh > work.bottom) top = work.bottom - wh < work.top ? work.top : work.bottom - wh;
    }
    SetWindowPos(hwnd_main, 0, at.left, top, rc.right - rc.left, wh, SWP_NOZORDER | SWP_NOACTIVATE);
}
static void fit_status(void)
{
    static int was = STATUS_MIN;
    int w = status_r.right - status_r.left, h = text_h(st_text, font_bold, w - 2 * STATUS_PADX) + 2 * STATUS_PADY;
    if (h < STATUS_MIN) h = STATUS_MIN;
    if (h == was) return;
    was = h;
    int down = h - STATUS_MIN, log_h = LOG_H - down < LOG_MIN ? LOG_MIN : LOG_H - down, grow = down - (LOG_H - log_h);
    for (int i = card_status; i < n_cards; i++) {
        cards[i] = cards0[i];
        if (i > card_status) cards[i].top += i == card_status + 1 ? down : grow;
        cards[i].bottom += i == card_status ? down : grow;
    }
    MoveWindow(h_status, status_r.left, status_r.top, w, h, FALSE);
    MoveWindow(h_log, log_r.left, log_r.top + down, log_r.right - log_r.left, log_h, FALSE);
    for (int i = 0; i < n_below; i++) {
        RECT r = below[i].r;
        MoveWindow(below[i].h, r.left, r.top + (r.top < log_r.top ? down : grow), r.right - r.left, r.bottom - r.top, FALSE);
    }
    fit_window(client_h + grow);
    RedrawWindow(hwnd_main, 0, 0, RDW_INVALIDATE | RDW_ERASE | RDW_FRAME | RDW_ALLCHILDREN);
}

static void make_controls(void)
{
    int x = MARGIN, w = W_CLIENT - 2 * MARGIN, y = 14;
    int ix = x + PAD, iw = w - 2 * PAD;   /* (a card's inside) */
    h_update = add(L"BUTTON", "", BS_PUSHBUTTON | WS_TABSTOP, x + w - UPDATE_W, 10, UPDATE_W, 30, ID_UPDATE, font_bold);
    ShowWindow(h_update, SW_HIDE);   /* (update.c shows it) */
    h_title = label(title_s, x + 4, &y, w - 8 - UPDATE_W - 8, font_title, 2);
    h_sub = label("Makes the Randomizer from your own Jet Set Radio Future (USA, Europe or Japan). Your game isn't changed.",
                  x + 4, &y, w - 8, font_ui, 12);
    head_h = y;
    y += 14;

    card_begin(&y, x, w, "1.  Where will you play?");
    h_xbox = radio("Original Xbox  /  Cxbx-Reloaded   -  makes a JSRF-Rando folder (default.xbe + Media)",
                   BS_AUTORADIOBUTTON | WS_GROUP | WS_TABSTOP, ix + 4, &y, iw - 4, ID_XBOX);
    h_xemu = radio("xemu   -  makes a JSRF-Rando.iso", BS_AUTORADIOBUTTON, ix + 4, &y, iw - 4, ID_XEMU);
    card_end(&y, x, w);

    card_begin(&y, x, w, "2.  Your Jet Set Radio Future: the ISO (.iso / .xiso.iso), or the game folder with default.xbe and Media");
    h_path = add(L"EDIT", "", ES_AUTOHSCROLL | WS_TABSTOP | WS_GROUP, ix, y, iw - 236, 26, ID_PATH, font_ui);
    h_iso = add(L"BUTTON", "Choose ISO...", BS_PUSHBUTTON | WS_TABSTOP, ix + iw - 228, y - 1, 110, 28, ID_ISO, font_ui);
    h_folder = add(L"BUTTON", "Choose folder...", BS_PUSHBUTTON | WS_TABSTOP, ix + iw - 112, y - 1, 112, 28, ID_FOLDER, font_ui);
    y += 34;
    h_hint = label("(You can also drag your ISO or game folder onto this window, or paste its path into the box.)", ix, &y, iw, font_ui, 0);
    card_end(&y, x, w);

    card_begin(&y, x, w, "3.  Make it");
    h_make = add(L"BUTTON", "Make JSRF-Rando", BS_OWNERDRAW | WS_TABSTOP, ix, y, 200, 36, ID_MAKE, font_bold);
    SetWindowSubclass(h_make, make_proc, 1, 0);
    h_prog = add(PROGRESS_CLASSW, "", 0, ix + 212, y + 8, iw - 212, 20, ID_PROG, font_ui);
    SendMessageW(h_prog, PBM_SETRANGE, 0, MAKELPARAM(0, 1000));
    y += 46;
    h_status = add(L"STATIC", "", SS_OWNERDRAW, ix, y, iw, STATUS_MIN, ID_STATUS, font_bold);
    y += STATUS_MIN;
    card_end(&y, x, w);

    card_begin(&y, x, w, "Details");
    h_log = add(L"EDIT", "", ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL | WS_VSCROLL, ix, y, iw, LOG_H, ID_LOG, font_ui);
    SendMessageW(h_log, EM_SETLIMITTEXT, 1 << 20, 0);
    y += LOG_H;
    card_end(&y, x, w);

    card_begin(&y, x, w, "Spoiler log and crash / freeze logs");
    const char *lt = "Copy the spoiler log (SPOILER.TXT) and the game's logs:";
    int lw = 236, lh = text_h(lt, font_ui, lw);
    add(L"STATIC", lt, SS_LEFT | SS_NOPREFIX, ix, y + (lh < 30 ? (30 - lh) / 2 : 0), lw, lh, 0, font_ui);
    h_logs_xemu = add(L"BUTTON", "From xemu disk...", BS_PUSHBUTTON | WS_TABSTOP, ix + 244, y, 150, 30, ID_LOGS_XEMU, font_ui);
    h_logs_cxbx = add(L"BUTTON", "From Cxbx folder...", BS_PUSHBUTTON | WS_TABSTOP, ix + 402, y, iw - 402, 30, ID_LOGS_CXBX, font_ui);
    y += lh > 30 ? lh : 30;
    card_end(&y, x, w);
    client_h = y + 4;   /* (the window is sized to this after make_controls) */
}

static void paint_window(HWND h)
{
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(h, &ps);
    RECT r;
    GetClientRect(h, &r);
    FillRect(dc, &r, br_window);
    RECT hd = { 0, 0, r.right, head_h };
    FillRect(dc, &hd, br_head);
    RECT rule = { 0, head_h, r.right, head_h + 3 };
    HBRUSH acc = CreateSolidBrush(C_ACCENT), edge = CreateSolidBrush(C_EDGE);
    FillRect(dc, &rule, acc);
    for (int i = 0; i < n_cards; i++) {
        RECT c = cards[i], bar = { c.left, c.top, c.left + BAR, c.bottom };
        FillRect(dc, &c, br_card);
        FrameRect(dc, &c, edge);
        FillRect(dc, &bar, acc);
    }
    DeleteObject(acc);
    DeleteObject(edge);
    EndPaint(h, &ps);
}

/* steps 1 and 2 done: a place to play chosen, and the path names a file or folder that exists (user: "make the Make
 * JSRF-Rando only get colored when steps 1 and 2 have been completed"); until then the button is plain grey, still
 * pressable (start_run says what's missing) */
static int make_ready(void)
{
    if (SendMessageW(h_xbox, BM_GETCHECK, 0, 0) != BST_CHECKED && SendMessageW(h_xemu, BM_GETCHECK, 0, 0) != BST_CHECKED)
        return 0;
    int n = GetWindowTextLengthW(h_path);
    if (!n) return 0;
    wchar_t *w = calloc((size_t)n + 1, sizeof *w);
    if (!w) return 0;
    GetWindowTextW(h_path, w, n + 1);
    wchar_t *p = w, *e = w + wcslen(w);
    while (*p == L' ' || *p == L'"') p++;   /* (a pasted path may be quoted) */
    while (e > p && (e[-1] == L' ' || e[-1] == L'"')) *--e = 0;
    int ok = *p && GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES;
    free(w);
    return ok;
}

/* hover (user: "also add a hover effect to that button"): the button is subclassed for the mouse entering / leaving */
static int make_hover;
static LRESULT CALLBACK make_proc(HWND h, UINT m, WPARAM wp, LPARAM lp, UINT_PTR id, DWORD_PTR ref)
{
    (void)id; (void)ref;
    if (m == WM_MOUSEMOVE && !make_hover) {
        TRACKMOUSEEVENT t = { sizeof t, TME_LEAVE, h, 0 };
        TrackMouseEvent(&t);
        make_hover = 1;
        InvalidateRect(h, 0, FALSE);
    } else if (m == WM_MOUSELEAVE) {
        make_hover = 0;
        InvalidateRect(h, 0, FALSE);
    } else if (m == WM_SETCURSOR && make_ready() && IsWindowEnabled(h)) {
        SetCursor(LoadCursor(0, IDC_HAND));
        return TRUE;
    }
    return DefSubclassProc(h, m, wp, lp);
}

static void draw_make(DRAWITEMSTRUCT *d)
{
    int off = d->itemState & ODS_DISABLED, down = d->itemState & ODS_SELECTED, ready = !off && make_ready();
    int hover = make_hover && !off && !down;
    COLORREF fill = off ? RGB(196, 204, 212) : !ready ? (down ? RGB(214, 220, 227) : hover ? RGB(224, 230, 237) : RGB(236, 240, 244))
                  : down ? C_ACCENT_DARK : hover ? C_ACCENT_HOVER : C_ACCENT;
    HBRUSH b = CreateSolidBrush(fill), e = CreateSolidBrush(off || !ready ? C_EDGE : hover ? C_HEAD : C_ACCENT_DARK);
    FillRect(d->hDC, &d->rcItem, b);
    FrameRect(d->hDC, &d->rcItem, e);
    DeleteObject(b);
    DeleteObject(e);
    SetBkMode(d->hDC, TRANSPARENT);
    SetTextColor(d->hDC, off ? RGB(120, 128, 138) : !ready ? C_HINT : C_HEAD);
    SelectObject(d->hDC, font_bold);
    RECT r = d->rcItem;
    if (down) OffsetRect(&r, 1, 1);
    DrawTextW(d->hDC, L"Make JSRF-Rando", -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    if (d->itemState & ODS_FOCUS) {
        RECT f = d->rcItem;
        InflateRect(&f, -4, -4);
        DrawFocusRect(d->hDC, &f);
    }
}

static LRESULT CALLBACK wnd_proc(HWND h, UINT m, WPARAM wp, LPARAM lp)
{
    switch (m) {
    case WM_COMMAND:
        if (LOWORD(wp) == ID_XBOX || LOWORD(wp) == ID_XEMU || (LOWORD(wp) == ID_PATH && HIWORD(wp) == EN_CHANGE))
            InvalidateRect(h_make, 0, FALSE);   /* (its colour follows make_ready) */
        switch (LOWORD(wp)) {
        case ID_ISO: browse_iso(); return 0;
        case ID_FOLDER: browse_folder(); return 0;
        case ID_MAKE: start_run(); return 0;
        case ID_LOGS_XEMU: logs_button(0); return 0;
        case ID_LOGS_CXBX: logs_button(1); return 0;
        case ID_UPDATE: update_button(); return 0;
        }
        break;
    case WM_DROPFILES: {
        UINT n = DragQueryFileW((HDROP)wp, 0, 0, 0);
        wchar_t *p = calloc((size_t)n + 1, sizeof *p);
        if (n && DragQueryFileW((HDROP)wp, 0, p, n + 1)) SetWindowTextW(h_path, p);
        free(p);
        DragFinish((HDROP)wp);
        return 0;
    }
    case WM_UPDATE: update_show(); return 0;
    case WM_RUN_LOG: {
        int n = GetWindowTextLengthW(h_log);
        SendMessageW(h_log, EM_SETSEL, n, n);
        SendMessageW(h_log, EM_REPLACESEL, FALSE, lp);
        return 0;
    }
    case WM_RUN_PROGRESS:
        SendMessageW(h_prog, PBM_SETPOS, wp, 0);
        return 0;
    case WM_RUN_DONE: {
        char b[8192];
        if (wp) {
            if (run_iso_out)
                snprintf(b, sizeof b, "Done!  JSRF-Rando.iso is ready:\n%s\n\nxemu: Machine > Load Disc... and choose it.", out_dir);
            else
                snprintf(b, sizeof b, "Done!  The JSRF-Rando folder is ready:\n%s\n\nXbox: copy the folder to E:\\Games\\ and run its "
                         "default.xbe.   Cxbx-Reloaded: open its default.xbe.", out_dir);
            set_status(ST_OK, b);
            SendMessageW(h_prog, PBM_SETPOS, 1000, 0);
        } else {
            snprintf(b, sizeof b, "Error: %s", err_msg);
            set_status(ST_ERR, b);
            SendMessageW(h_prog, PBM_SETPOS, 0, 0);
        }
        enable_inputs(TRUE);
        if (stop_req) { DestroyWindow(h); return 0; }
        MessageBeep(wp ? MB_ICONINFORMATION : MB_ICONERROR);
        return 0;
    }
    case WM_PAINT:
        paint_window(h);
        return 0;
    case WM_ERASEBKGND:
        return 1;   /* (WM_PAINT fills it all) */
    case WM_DRAWITEM: {
        DRAWITEMSTRUCT *d = (DRAWITEMSTRUCT *)lp;
        if (d->CtlID == ID_MAKE) { draw_make(d); return TRUE; }
        if (d->CtlID != ID_STATUS) break;
        static const COLORREF bg[] = { RGB(238, 242, 246), RGB(225, 236, 252), RGB(46, 160, 67), RGB(207, 34, 46) };
        static const COLORREF fg[] = { RGB(90, 90, 90), RGB(20, 60, 140), RGB(255, 255, 255), RGB(255, 255, 255) };
        static const COLORREF edge[] = { RGB(200, 200, 200), RGB(120, 160, 220), RGB(26, 120, 47), RGB(150, 20, 30) };
        HBRUSH b = CreateSolidBrush(bg[st_kind]), e = CreateSolidBrush(edge[st_kind]);
        FillRect(d->hDC, &d->rcItem, b);
        FrameRect(d->hDC, &d->rcItem, e);
        DeleteObject(b);
        DeleteObject(e);
        RECT r = d->rcItem;
        InflateRect(&r, -STATUS_PADX, -STATUS_PADY);
        SetBkMode(d->hDC, TRANSPARENT);
        SetTextColor(d->hDC, fg[st_kind]);
        SelectObject(d->hDC, font_bold);
        wchar_t *t = W(st_text);
        DrawTextW(d->hDC, t, -1, &r, DT_LEFT | DT_WORDBREAK | DT_NOPREFIX | DT_EDITCONTROL);
        free(t);
        return TRUE;
    }
    case WM_CTLCOLORSTATIC:
        if ((HWND)lp == h_log) {   /* (the log: red after an error, green after a success) */
            HDC dc = (HDC)wp;
            SetTextColor(dc, st_kind == ST_ERR ? RGB(170, 20, 30) : st_kind == ST_OK ? RGB(20, 110, 40) : RGB(0, 0, 0));
            SetBkColor(dc, RGB(255, 255, 255));
            return (LRESULT)GetStockObject(WHITE_BRUSH);
        }
        SetBkMode((HDC)wp, TRANSPARENT);
        if ((HWND)lp == h_title || (HWND)lp == h_sub) {   /* (the header band) */
            SetTextColor((HDC)wp, (HWND)lp == h_title ? RGB(255, 255, 255) : C_HEAD_SUB);
            return (LRESULT)br_head;
        }
        if ((HWND)lp == h_hint) SetTextColor((HDC)wp, C_HINT);
        for (int i = 0; i < n_cards; i++)
            if ((HWND)lp == h_sec[i]) SetTextColor((HDC)wp, C_TITLE);
        return (LRESULT)br_card;   /* (everything else sits on a card) */
    case WM_CLOSE:
        if (run_active) {   /* (the run stops and takes away what it wrote, then WM_RUN_DONE closes the window) */
            if (MessageBoxW(h, L"JSRF-Rando is still being made. Stop and close?", L"JSRF patcher",
                            MB_YESNO | MB_ICONWARNING) == IDYES)
                stop_req = 1;
            return 0;
        }
        DestroyWindow(h);
        return 0;
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(h, m, wp, lp);
}

int main(int argc, char **argv)
{
    crc_init();
    gui = 1;
    (void)argc; (void)argv;   /* (the command line as UTF-16: argv is the ANSI code page) */
    int wargc = 0;
    wchar_t **wargv = CommandLineToArgvW(GetCommandLineW(), &wargc);
    static wchar_t self[PLEN];
    DWORD sn = GetModuleFileNameW(0, self, PLEN);
    char *exe = sn && sn < PLEN ? u_utf8(self) : (wargv && wargc ? u_utf8(wargv[0]) : "");
    exe_self = exe;
    if (!load_patch(exe, 0))
        die("No patch found in this program. Download the patcher again.", 0);
    read_title();
    INITCOMMONCONTROLSEX icc = { sizeof icc, ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES };
    InitCommonControlsEx(&icc);
    CoInitializeEx(0, COINIT_APARTMENTTHREADED);

    NONCLIENTMETRICSW ncm;
    memset(&ncm, 0, sizeof ncm);
    ncm.cbSize = sizeof ncm;
    SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof ncm, &ncm, 0);
    LOGFONTW lf = ncm.lfMessageFont;
    lf.lfHeight = -15;
    font_ui = CreateFontIndirectW(&lf);
    lf.lfWeight = FW_BOLD;
    font_bold = CreateFontIndirectW(&lf);
    lf.lfHeight = -22;
    font_title = CreateFontIndirectW(&lf);

    WNDCLASSEXW wc;
    memset(&wc, 0, sizeof wc);
    wc.cbSize = sizeof wc;
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = GetModuleHandleW(0);
    wc.hIcon = LoadIconW(wc.hInstance, MAKEINTRESOURCEW(1));
    wc.hIconSm = wc.hIcon;
    wc.hCursor = LoadCursor(0, IDC_ARROW);
    br_window = CreateSolidBrush(C_WINDOW);
    br_head = CreateSolidBrush(C_HEAD);
    br_card = CreateSolidBrush(C_CARD);
    wc.hbrBackground = br_window;
    wc.lpszClassName = L"JSRFPatcher";
    RegisterClassExW(&wc);
    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_CLIPCHILDREN;
    RECT r = { 0, 0, W_CLIENT, 664 };
    AdjustWindowRect(&r, style, FALSE);
    char cap[600];
    snprintf(cap, sizeof cap, "%s - patcher", title_s);
    wchar_t *wcap = W(cap);
    hwnd_main = CreateWindowExW(0, wc.lpszClassName, wcap, style, CW_USEDEFAULT, CW_USEDEFAULT, r.right - r.left,
                                r.bottom - r.top, 0, 0, wc.hInstance, 0);
    make_controls();
    fit_window(client_h);   /* (the window fits what make_controls laid out: wrapped labels can make it taller) */
    fit_init();
    set_status(ST_IDLE, "Choose where you'll play and your game, then press Make JSRF-Rando.");
    free(wcap);
    if (wargv && wargc > 1) SetWindowTextW(h_path, wargv[1]);   /* (the game dragged onto the exe) */
    DragAcceptFiles(hwnd_main, TRUE);
    ShowWindow(hwnd_main, SW_SHOW);
    update_start();
    MSG msg;
    while (GetMessageW(&msg, 0, 0, 0) > 0) {
        if (IsDialogMessageW(hwnd_main, &msg)) continue;
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    return 0;
}
#endif
