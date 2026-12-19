/* The update notice (user, 2026-12-18): at startup a thread asks GitHub for the randomizer's latest release; when it is
 * newer than PATCHER_VERSION, a button shows up in the header, which offers the download page. Nothing is downloaded
 * or installed, nothing about the player is sent, and any failure (offline, GitHub down, an odd answer) shows nothing.
 * Part of jsrfpatch.c. The first half is plain C, tested natively: jsrfpatch --update <release.json> <version>. */
#include "version.h"
#define UPDATE_PAGE "https://yayodelariva.github.io/jsrf-randomizer/"   /* (always this page, never a link from the answer) */

typedef struct { int n[4]; char word[16]; int wn; } ver_t;   /* "v0.9.1-beta2": 0 9 1 0, "beta", 2 */
static int ver_num(const char **s)
{
    int v = 0;
    for (; isdigit((unsigned char)**s); ++*s) if (v < 100000) v = v * 10 + (**s - '0');
    return v;
}
static int ver_parse(const char *s, ver_t *v)   /* 0: not a version */
{
    memset(v, 0, sizeof *v);
    if (*s == 'v' || *s == 'V') s++;
    if (!isdigit((unsigned char)*s)) return 0;
    for (int i = 0; i < 4; i++) {
        v->n[i] = ver_num(&s);
        if (*s != '.' || !isdigit((unsigned char)s[1])) break;
        s++;
    }
    if (*s == '-' || *s == ' ') s++;
    for (size_t k = 0; isalpha((unsigned char)*s); s++)
        if (k + 1 < sizeof v->word) v->word[k++] = (char)tolower((unsigned char)*s);
    if (*s == '.' || *s == '-') s++;
    v->wn = ver_num(&s);
    return !*s;
}
static int ver_newer(const char *tag, const char *mine)   /* alpha < beta < rc < no word; anything unreadable: 0 */
{
    ver_t a, b;
    if (!ver_parse(tag, &a) || !ver_parse(mine, &b)) return 0;
    for (int i = 0; i < 4; i++) if (a.n[i] != b.n[i]) return a.n[i] > b.n[i];
    if (!a.word[0] != !b.word[0]) return !a.word[0];
    int c = strcmp(a.word, b.word);
    return c ? c > 0 : a.wn > b.wn;
}

static int js_hex4(const char *p)
{
    int v = 0;
    for (int i = 0; i < 4; i++) {
        int c = (unsigned char)p[i];
        if (!isxdigit(c)) return -1;
        v = v * 16 + (isdigit(c) ? c - '0' : tolower(c) - 'a' + 10);
    }
    return v;
}
static const char *js_string(const char *p, char *out, size_t n)   /* p: past the opening quote; returns past the closing one, 0 if cut off */
{
    size_t k = 0;
    while (*p && *p != '"') {
        uint32_t c = (unsigned char)*p++;
        if (c == '\\') {
            char e = *p++;
            if (!e) return 0;
            if (e == 'u') {
                int h = js_hex4(p);
                if (h < 0) return 0;
                p += 4;
                c = (uint32_t)h;
                if (c >= 0xD800 && c < 0xDC00 && p[0] == '\\' && p[1] == 'u') {   /* (a surrogate pair) */
                    int l = js_hex4(p + 2);
                    if (l >= 0xDC00 && l < 0xE000) { c = 0x10000 + ((c - 0xD800) << 10) + (uint32_t)(l - 0xDC00); p += 6; }
                }
                if (!c || (c >= 0xD800 && c < 0xE000)) c = '?';
            } else {
                c = e == 'n' ? '\n' : e == 't' ? '\t' : e == 'r' || e == 'b' || e == 'f' ? ' ' : (unsigned char)e;
            }
            if (e == 'r') continue;
            if (c >= 0x80) {   /* (as UTF-8) */
                char u[4];
                int m = 0;
                if (c < 0x800) u[m++] = (char)(0xC0 | c >> 6);
                else {
                    if (c < 0x10000) u[m++] = (char)(0xE0 | c >> 12);
                    else { u[m++] = (char)(0xF0 | c >> 18); u[m++] = (char)(0x80 | (c >> 12 & 63)); }
                    u[m++] = (char)(0x80 | (c >> 6 & 63));
                }
                u[m++] = (char)(0x80 | (c & 63));
                if (out && k + (size_t)m < n) { memcpy(out + k, u, (size_t)m); k += (size_t)m; }
                continue;
            }
        }
        if (out && k + 1 < n) out[k++] = (char)c;
    }
    if (out && n) out[k] = 0;
    return *p == '"' ? p + 1 : 0;
}
static int js_get(const char *p, const char *key, char *out, size_t n)   /* the outermost object's string `key` */
{
    int depth = 0;
    char name[64];
    while (*p) {
        if (*p == '{' || *p == '[') { depth++; p++; }
        else if (*p == '}' || *p == ']') { depth--; p++; }
        else if (*p == '"') {
            p = js_string(p + 1, name, sizeof name);
            if (!p) return 0;
            while (isspace((unsigned char)*p)) p++;
            if (*p != ':') continue;   /* (a value) */
            p++;
            while (isspace((unsigned char)*p)) p++;
            if (depth == 1 && !strcmp(name, key)) return *p == '"' && js_string(p + 1, out, n) != 0;
        } else p++;
    }
    return 0;
}

typedef struct { char ver[48]; } update_t;
static int update_read(const char *json, const char *mine, update_t *u)   /* 1: a newer release, in u */
{
    char tag[40], name[40];
    ver_t v;
    if (!js_get(json, "tag_name", tag, sizeof tag) || !ver_newer(tag, mine)) return 0;
    if (js_get(json, "name", name, sizeof name) && strlen(name) < 18 && ver_parse(name, &v)) strcpy(tag, name);   /* ("v0.9 Beta" for v0.9-beta) */
    snprintf(u->ver, sizeof u->ver, "%s%s", isdigit((unsigned char)tag[0]) ? "v" : "", tag);
    return 1;
}

#ifdef _WIN32
#include <winhttp.h>
#ifndef UPDATE_HOST   /* (tests: another server, -DUPDATE_HOST=L\"127.0.0.1\" -DUPDATE_PORT=8000 -DUPDATE_TLS=0) */
#define UPDATE_HOST L"api.github.com"
#define UPDATE_PORT 443
#define UPDATE_TLS WINHTTP_FLAG_SECURE
#endif
#define UPDATE_PATH L"/repos/yayodelariva/jsrf-randomizer/releases/latest"   /* (pre-releases and drafts don't count there) */
#define UPDATE_MAX (1 << 20)

static char *update_fetch(void)   /* the answer (malloc'd), 0: none */
{
    char *d = 0;
    HINTERNET s = WinHttpOpen(L"JSRF-Randomizer-Patcher", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!s) return 0;
    WinHttpSetTimeouts(s, 5000, 5000, 5000, 8000);
    DWORD tls = 0x800, status = 0, sl = sizeof status;   /* (TLS 1.2: off by default on Windows 7) */
    if (UPDATE_TLS) WinHttpSetOption(s, WINHTTP_OPTION_SECURE_PROTOCOLS, &tls, sizeof tls);
    HINTERNET c = WinHttpConnect(s, UPDATE_HOST, UPDATE_PORT, 0);
    HINTERNET r = c ? WinHttpOpenRequest(c, L"GET", UPDATE_PATH, 0, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, UPDATE_TLS) : 0;
    if (r && WinHttpSendRequest(r, L"Accept: application/vnd.github+json\r\n", (DWORD)-1, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)
          && WinHttpReceiveResponse(r, 0)
          && WinHttpQueryHeaders(r, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &status, &sl, WINHTTP_NO_HEADER_INDEX)
          && status == 200 && (d = malloc(UPDATE_MAX + 1))) {
        DWORD n = 0, got = 0;
        int ok;
        while ((ok = WinHttpReadData(r, d + n, UPDATE_MAX - n, &got)) && got && n + got < UPDATE_MAX) n += got;
        if (!ok || got) { free(d); d = 0; }   /* (cut off, or far too long) */
        else d[n] = 0;
    }
    if (r) WinHttpCloseHandle(r);
    if (c) WinHttpCloseHandle(c);
    WinHttpCloseHandle(s);
    return d;
}

static update_t update;   /* (written by the thread before its message, read by the window after it) */
static DWORD WINAPI update_thread(LPVOID arg)
{
    (void)arg;
    char *d = update_fetch();
    if (d && update_read(d, PATCHER_VERSION, &update)) PostMessageW(hwnd_main, WM_UPDATE, 0, 0);
    free(d);
    return 0;
}
static void update_start(void)
{
    HANDLE t = CreateThread(0, 0, update_thread, 0, 0, 0);
    if (t) CloseHandle(t);
}
static void update_show(void)   /* WM_UPDATE: the header's button */
{
    char b[80];
    snprintf(b, sizeof b, "%s is out!", update.ver);
    wchar_t *w = W(b);
    SetWindowTextW(h_update, w);
    free(w);
    ShowWindow(h_update, SW_SHOW);
}
static void update_button(void)   /* (user, 2026-12-18: only these two lines, not the release's text) */
{
    if (MessageBoxW(hwnd_main, L"If you're in the middle of a run, finish it first: a new version can change what its seed does.\n\n"
                    L"Open the download page?", L"New version", MB_YESNO | MB_ICONINFORMATION) == IDYES)
        ShellExecuteW(hwnd_main, L"open", L"" UPDATE_PAGE, 0, 0, SW_SHOWNORMAL);
}
#endif
