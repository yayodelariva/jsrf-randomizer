/* CRASH / FREEZE / STALL / STATE.TXT. A part of rando.c, which includes them all in order (one unit). */

/* the last n missions read (rd_log): "0110> 0112a F3 ..." */
static char *rd_log_line(char *o, u32 n)
{
        for (u32 i = rd_log_n > n ? rd_log_n - n : 0; i < rd_log_n; i++) {
            u32 m = rd_log[i % 8].m;
            *o++ = (char)('0' + m / 1000 % 10); *o++ = (char)('0' + m / 100 % 10);
            *o++ = (char)('0' + m / 10 % 10); *o++ = (char)('0' + m % 10);
            if (rd_log[i % 8].flag != ' ')
                *o++ = (char)rd_log[i % 8].flag;
            if (rd_log[i % 8].flag == '>') {
                u32 u = rd_log[i % 8].used;
                *o++ = (char)('0' + u / 1000 % 10); *o++ = (char)('0' + u / 100 % 10);
                *o++ = (char)('0' + u / 10 % 10); *o++ = (char)('0' + u % 10);
            }
            *o++ = rd_log[i % 8].active ? 'a' : '-';
            if (rd_log[i % 8].fights != 0xFF) {
                *o++ = 'F';
                o = put_num(o, rd_log[i % 8].fights);
            }
            *o++ = ' ';
        }
        *o = 0;
        return o;
}

/* the run's seed and settings code (rando_ingame.py spoiler): "seed 1234ABCD 111..." */
static char *rd_seed_line(char *o)
{
    o = put(o, "seed ");
    o = put_hex8(o, rando_cur.seed);
    *o++ = ' ';
    for (int i = 0; i < PN_FEATS; i++) {
        if (i == (int)sizeof pn_p4)
            *o++ = '-';   /* (the first page's end: the dash tells this order from v0.8's, parse_opts) */
        *o++ = (char)('0' + rando_cur.opt[pn_feat[i]]);
    }
    *o = 0;
    return o;
}

/* the logs' shared lines (CRASH.TXT, FREEZE.TXT, STATE.TXT; user 2026-12-02: "make sure it's ready and includes all we
 * need"; executable.md "Crash log"). Header: kind, the build's label, the time (KeQuerySystemTime, xboxkrnl 128, imported:
 * thunk 0x1c3fb4; UTC, the console's clock), the boot count (T:\RDBOOT.BIN, +1 each boot of a debug build) and the
 * seconds since this boot: so a log left over from an older session or build can't pass for a new one (2026-12-02: an
 * old Akumu CRASH.TXT nearly did). The player line: game object 0x2c's position +0xca4 (x y z), angle +0xccc (65536ths,
 * shown in degrees), speed +0xcd4 (x 100), boost +0xe60 (> 0 while boosting, raw hex), the grind frame count +0x105c,
 * the character, the held buttons. */
typedef void (__attribute__((stdcall)) *ke_time_t)(u32 *t);
static u32 rd_boot_n, rd_boot_t[2];

static void rd_now(u32 *t)
{
    t[0] = t[1] = 0;
    u32 f = *(volatile u32 *)0x1c3fb4;   /* (KeQuerySystemTime once the loader resolved it; 0x80000080 = still the ordinal) */
    if (f && (f & 0xFFFFF000u) != 0x80000000u)
        ((ke_time_t)(unsigned long)f)(t);
}

static u32 rd_div64(u32 *hi, u32 *lo, u32 d)   /* (hi:lo /= d, the remainder back; i386 divl twice, no libgcc) */
{
    u32 qh = *hi / d, r = *hi % d, ql;
    __asm__ ("divl %4" : "=a"(ql), "=d"(r) : "0"(*lo), "1"(r), "rm"(d));
    *hi = qh;
    *lo = ql;
    return r;
}

static char *put2(char *o, u32 v)
{
    *o++ = (char)('0' + v / 10 % 10);
    *o++ = (char)('0' + v % 10);
    *o = 0;
    return o;
}

static char *rd_log_head(char *o, const char *kind)
{
    o = put(put(o, "JSRF RANDO "), kind);
    o = put(put(o, "\r\n"), rd_label);
    u32 t[2];
    rd_now(t);
    o = put(o, "\r\ntime ");
    if (!t[0] && !t[1]) {
        o = put(o, "?");
    } else {
        u32 h = t[1], l = t[0];
        rd_div64(&h, &l, 10000000u);           /* (100 ns since 1601 -> seconds) */
        u32 sod = rd_div64(&h, &l, 86400u);    /* (l = days since 1601-01-01) */
        int z = (int)l - 134774 + 719468;      /* (days since 1970, then H. Hinnant's civil_from_days) */
        int era = z / 146097, doe = z - era * 146097;
        int yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
        int doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
        int d = doy - (153 * mp + 2) / 5 + 1, m = mp < 10 ? mp + 3 : mp - 9, y = yoe + era * 400 + (m <= 2);
        o = put_num(o, y);
        o = put2(put(o, "-"), (u32)m);
        o = put2(put(o, "-"), (u32)d);
        o = put2(put(o, " "), sod / 3600);
        o = put2(put(o, ":"), sod / 60 % 60);
        o = put2(put(o, ":"), sod % 60);
        o = put(o, " UTC");
        if (rd_boot_t[0] || rd_boot_t[1]) {
            u32 dl = t[0] - rd_boot_t[0], dh = t[1] - rd_boot_t[1] - (t[0] < rd_boot_t[0]);
            rd_div64(&dh, &dl, 10000000u);
            o = put_num(put(o, " up "), (int)dl);
            o = put(o, " s");
        }
    }
    o = put_num(put(o, " boot "), (int)rd_boot_n);
    return put(o, "\r\n");
}

static char rd_wd_prev[3072];   /* (FREEZE.TXT as it was at boot; rd_wd_write puts it back after a stall) */
static u32 rd_wd_prev_n;

static void rd_boot_count(void)   /* (first frame of a debug build: T:\RDBOOT.BIN + 1, the boot's time, the FREEZE.TXT
                                   * already there) */
{
    rd_now(rd_boot_t);
    void *fz = CreateFileA("T:\\FREEZE.TXT", 0x80000000u, 1, 0, 3, 0x80, 0);   /* (GENERIC_READ, OPEN_EXISTING) */
    if (fz != (void *)-1) {
        u32 got = 0;
        if (ReadFile(fz, rd_wd_prev, sizeof rd_wd_prev, &got, 0))
            rd_wd_prev_n = got;
        CloseHandle(fz);
    }
    void *h = CreateFileA("T:\\RDBOOT.BIN", 0xC0000000u, 0, 0, 4, 0x80, 0);   /* (read + write, OPEN_ALWAYS) */
    if (h == (void *)-1)
        return;
    u32 n = 0, done = 0;
    if (!ReadFile(h, &n, 4, &done, 0) || done != 4)
        n = 0;
    rd_boot_n = ++n;
    SetFilePointer(h, 0, 0, 0);
    WriteFile(h, &n, 4, &done, 0);
    CloseHandle(h);
}

static char *rd_player_line(char *o)
{
    u8 *pl = game_object(0x2c);
    u32 a = (u32)(unsigned long)pl;
    o = put(o, "player");
    if (a < 0x10000u || (a & 3))
        return put(o, " -");
    float *v = (float *)(pl + 0xca4);
    for (int c = 0; c < 3; c++)
        o = put_num(put(o, " "), (int)v[c]);
    o = put_num(put(o, " ang "), (int)((*(u32 *)(pl + 0xccc) & 0xFFFFu) * 360u >> 16));
    o = put_num(put(o, " spd100 "), (int)(*(float *)(pl + 0xcd4) * 100.0f));
    o = put_hex8(put(o, " boost "), *(u32 *)(pl + 0xe60));
    o = put_num(put(o, " grind "), (int)*(u32 *)(pl + 0x105c));
    o = put_num(put(o, " st "), (int)*(u32 *)(pl + 0xe50));   /* (the movement state: 3 grind, 2 air ...; open_story.md) */
    o = put_num(put(o, " char "), player_char());
    return put_hex8(put(o, " pad "), pn_prev);
}

/* crash log (debug builds, user 2026-11-27: the SWAT cop boost crash, 0241, seed acfe6390, real Xbox; executable.md "Crash
 * log"): every XAPI thread starts under XapiThreadStartup's __except (0x147ebb, scope table 0x1e0b88), whose filter
 * fn_147ca3 calls the top-level filter at 0x27dcdc (SetUnhandledExceptionFilter's; 0 in vanilla) [V code]. rando_frame
 * puts rando_crash_filter there; on an unhandled exception it writes T:\CRASH.TXT (E:\TDATA\5345000a\CRASH.TXT) and
 * returns 0 (continue the search: the game then dies as vanilla). The file: the exception code / address / its info
 * (an access violation: 0 read 1 write, the address), the registers from the CONTEXT (Xbox layout: Edi at +0x208 ..
 * Eip +0x224, Esp +0x230 [C]), the mission, frame, seed + settings code, the last missions read, and every dword on
 * the stack from the filter's own esp up (4 KB) that points into the game's code (0x11000-0x1c3000) or ours
 * (0x2a1000-0x310000): the call chain, deepest first. A hang writes nothing. */
struct crash_rec { u32 code, flags; void *rec; u32 addr, n, info[15]; };
struct crash_ptrs { struct crash_rec *rec; u8 *ctx; };
typedef u32 (__attribute__((stdcall)) *cr_create_t)(const char *name, u32 access, u32 share, void *sec, u32 how, u32 attr, u32 tmpl);
typedef u32 (__attribute__((stdcall)) *cr_write_t)(u32 h, const void *data, u32 n, u32 *done, void *ov);
typedef u32 (__attribute__((stdcall)) *cr_close_t)(u32 h);
static char rd_crash_buf[2048];
u32 rd_crash_test = 0;   /* (test spec "crash_test": LT + RT + D-pad Down + X in game reads address 0, to check the log) */
static u32 rd_crashes;
__attribute__((stdcall)) u32 rando_crash_filter(struct crash_ptrs *e)
{
    if (rd_crashes++)   /* (a fault while writing: leave it) */
        return 0;
    u32 here = 0;
    u32 *sp = &here;
    char *o = rd_crash_buf;
    o = rd_log_head(o, "CRASH");
    o = put(o, "code ");
    o = put_hex8(o, e && e->rec ? e->rec->code : 0);
    o = put(o, " at ");
    o = put_hex8(o, e && e->rec ? e->rec->addr : 0);
    if (e && e->rec)
        for (u32 i = 0; i < e->rec->n && i < 4; i++) {
            o = put(o, i ? " " : " info ");
            o = put_hex8(o, e->rec->info[i]);
        }
    if (e && e->ctx) {
        static const char *const rn[12] = { "edi", "esi", "ebx", "edx", "ecx", "eax", "ebp", "eip", "cs", "efl", "esp", "ss" };
        for (int i = 0; i < 12; i++) {
            o = put(o, i % 4 ? " " : "\r\n");
            o = put(o, rn[i]);
            *o++ = '=';
            o = put_hex8(o, *(u32 *)(e->ctx + 0x208 + 4 * i));
        }
    }
    o = put(o, "\r\nmission ");
    o = put_num(o, (int)cur_mission());
    o = put(o, " frame ");
    o = put_num(o, (int)rd_frame_no);
    o = put(o, "\r\n");
    o = rd_seed_line(o);
    o = put(o, "\r\nlog ");
    o = rd_log_line(o, 8);
    o = put(o, "\r\n");
    o = rd_player_line(o);
    o = put(o, "\r\n");
    o = rd_mem_line(o);
    o = put(o, "\r\nstack");
    for (u32 i = 0, k = 0; i < 1024 && k < 64; i++) {
        u32 v = sp[i];
        if ((v >= 0x11000 && v < 0x1c3000) || (v >= 0x2a1000 && v < 0x310000)) {
            o = put(o, k % 8 ? " " : "\r\n");
            o = put_hex8(o, v);
            k++;
        }
    }
    o = put(o, "\r\n");
    u32 h = ((cr_create_t)0x1455a3)("T:\\CRASH.TXT", 0x40000000, 0, 0, 2, 0x80, 0);   /* (GENERIC_WRITE, CREATE_ALWAYS) */
    if (h != 0xFFFFFFFFu) {
        u32 done = 0;
        ((cr_write_t)0x146078)(h, rd_crash_buf, (u32)(o - rd_crash_buf), &done, 0);
        ((cr_close_t)0x145585)(h);
    }
    return 0;
}

/* freeze watchdog (debug builds, user 2026-12-02: a tester's freeze while boosting in Rokkaku-dai, v0.4, seed 72656b59,
 * Cxbx-Reloaded; a hang raises no exception, so CRASH.TXT stays empty; executable.md "Freeze watchdog"). rando_frame (the
 * "frame" hook, every presented frame, Now Loading too) bumps rd_wd_beat, keeps its esp and zeroes the dead stack below it
 * (rd_wd_clear), so after a hang only what the stuck code wrote is there. A thread of ours (XAPI CreateThread 0x147f53,
 * priority 15 = time critical through SetThreadPriority 0x147cc0, Sleep 0x145ca6) checks every 0.5 s: no frame for
 * WD_LIMIT checks writes T:\FREEZE.TXT (mission, frame, seed + settings, the last missions, the main stack's deepest
 * written dword and every code pointer from there up: the hang's call chain, deepest first); frames again: the file again
 * with "resumed after <n> s" (a long FMV or load, not a hang). Test spec "crash_test": LT + RT + D-pad Down + Y loops forever. */
#define WD_LIMIT 10          /* (checks of 0.5 s: 5 s; was 10 s until DL2, user 2026-12-02: a tester may reset before 10 s) */
#define WD_CLEAR 0x3000u     /* (bytes zeroed below the hook's esp each frame, at most) */
typedef u32 (__attribute__((stdcall)) *wd_thread_fn)(void *arg);
typedef u32 (__attribute__((stdcall)) *wd_create_t)(void *sec, u32 stack, wd_thread_fn start, void *arg, u32 flags, u32 *tid);
typedef u32 (__attribute__((stdcall)) *wd_prio_t)(u32 h, int prio);
typedef void (__attribute__((stdcall)) *wd_sleep_t)(u32 ms);
static volatile u32 rd_wd_beat, rd_wd_sp, rd_wd_low;
static u32 rd_wd_started;
static char rd_wd_buf[3072];

/* called from rando_frame: esp kept, the stack below it zeroed (dead space: i386 code keeps nothing under esp) */
static __attribute__((noinline)) void rd_wd_clear(void)
{
    u32 sp, lim;
    __asm__ volatile ("mov %%esp, %0" : "=r"(sp));
    __asm__ volatile ("mov %%fs:8, %0" : "=r"(lim));   /* (NT_TIB StackLimit: the KPCR's on the Xbox, the host thread's on Cxbx) */
    u32 n = WD_CLEAR;
    if (lim < sp && sp - lim < 0x100000u) {
        if (sp - lim < 0x200u)
            return;
        if (sp - lim - 0x100u < n)
            n = sp - lim - 0x100u;
    } else {
        n = 0x800u;
    }
    rd_wd_sp = sp;
    rd_wd_low = sp - 0x40u - n;
    for (volatile u32 *p = (volatile u32 *)(unsigned long)(sp - 0x40u); p > (volatile u32 *)(unsigned long)rd_wd_low; )
        *--p = 0;
}

/* the stuck code's exact address: the timer interrupt that took the CPU from the hung thread pushed eip, cs (8: the Xbox
 * runs everything in ring 0, so no ss / esp) and eflags (bit 1 set; bits 3, 5, 15, 22-31 clear) on that thread's own
 * stack. Sampled WD_SAMPLES times 0.5 s apart: a loop shows its range, not one point. Not on Cxbx (code runs on host
 * threads there: no such frame; the stack list still holds the chain). */
#define WD_SAMPLES 5   /* (5, 5.5 ... 7 s: the file is complete at 7 s) */
static u32 rd_wd_eip[8], rd_wd_eip_n, rd_wd_samples;

static int rd_code_va(u32 v) { return (v >= 0x11000 && v < 0x1c3000) || (v >= 0x2a1000 && v < 0x310000); }

static void rd_wd_sample(void)
{
    rd_wd_samples++;
    const u32 *p = (const u32 *)(unsigned long)rd_wd_low, *top = (const u32 *)(unsigned long)(rd_wd_sp + 0x1000u - 8);
    for (; p < top; p++)
        if (p[1] == 8 && (p[2] & 2) && !(p[2] & 0xFFC08028u) && rd_code_va(p[0])) {
            u32 k = 0;
            while (k < rd_wd_eip_n && rd_wd_eip[k] != p[0])
                k++;
            if (k == rd_wd_eip_n && k < 8)
                rd_wd_eip[rd_wd_eip_n++] = p[0];
        }
}

/* a stall that ends (frames again: a slow disc read, a long load) is not a freeze: its log goes to T:\STALL.TXT and
 * FREEZE.TXT gets back what it held at boot (rd_wd_prev, read by rd_boot_count), or is deleted if there was none: a
 * stall can't overwrite a real freeze from an earlier session (DL2, user 2026-12-02). DeleteFileA = fn_145d84 (stdcall,
 * the path; the loader's own delete of a half-written cache copy, 0x25ecb) */
typedef u32 (__attribute__((stdcall)) *wd_delete_t)(const char *path);

static void rd_wd_file(const char *path, const char *b, u32 n)
{
    u32 h = ((cr_create_t)0x1455a3)(path, 0x40000000, 0, 0, 2, 0x80, 0);   /* (GENERIC_WRITE, CREATE_ALWAYS) */
    if (h != 0xFFFFFFFFu) {
        u32 done = 0;
        ((cr_write_t)0x146078)(h, b, n, &done, 0);
        ((cr_close_t)0x145585)(h);
    }
}

static u32 rd_wd_len;   /* (the last FREEZE.TXT written during this stall: a resumed stall keeps it, DL3) */

static void rd_wd_write(u32 resumed_s, u32 stalled_s)
{
    if (resumed_s && rd_wd_len) {   /* (DL3: the stall's own file + one line; DL2 rebuilt it after the frames came back, so
                                     * its stack list was the running game's, not the stall's) */
        char *o = rd_wd_buf + rd_wd_len;
        o = put_num(put(o, "resumed after "), (int)resumed_s);
        o = put(o, " s: a stall, not a hang (a slow disc read, a long load / FMV?)\r\n");
        rd_wd_buf[11] = 'S', rd_wd_buf[12] = 'T', rd_wd_buf[13] = 'A', rd_wd_buf[14] = 'L', rd_wd_buf[15] = 'L', rd_wd_buf[16] = ' ';
        rd_wd_file("T:\\STALL.TXT", rd_wd_buf, (u32)(o - rd_wd_buf));   /* ("JSRF RANDO FREEZE" -> "JSRF RANDO STALL ") */
        if (rd_wd_prev_n)
            rd_wd_file("T:\\FREEZE.TXT", rd_wd_prev, rd_wd_prev_n);
        else
            ((wd_delete_t)0x145d84)("T:\\FREEZE.TXT");
        rd_wd_len = 0;
        return;
    }
    char *o = rd_wd_buf;
    o = rd_log_head(o, "FREEZE");
    o = put(o, "no frame for ");
    o = put_num(o, (int)stalled_s);
    o = put(o, " s");
    if (resumed_s) {
        o = put(o, ", resumed after ");
        o = put_num(o, (int)resumed_s);
        o = put(o, " s (a stall, not a hang: a slow disc read, a long load / FMV?)");
    }
    o = put(o, "\r\nmission ");
    o = put_num(o, (int)cur_mission());
    o = put(o, " frame ");
    o = put_num(o, (int)rd_frame_no);
    o = put(o, " beat ");
    o = put_num(o, (int)rd_wd_beat);
    o = put(o, "\r\n");
    o = rd_seed_line(o);
    o = put(o, "\r\nlog ");
    o = rd_log_line(o, 8);
    o = put(o, "\r\n");
    o = rd_player_line(o);
    o = put(o, "\r\n");
    o = rd_mem_line(o);
    o = put_num(put(o, "\r\neip ("), (int)rd_wd_samples);
    o = put(o, " samples)");
    for (u32 k = 0; k < rd_wd_eip_n; k++)
        o = put_hex8(put(o, " "), rd_wd_eip[k]);
    if (!rd_wd_eip_n)
        o = put(o, " none found");
    u32 sp = rd_wd_sp, lo = rd_wd_low;
    const u32 *p = (const u32 *)(unsigned long)lo;
    const u32 *top = (const u32 *)(unsigned long)(sp + 0x1000u);
    while (p < (const u32 *)(unsigned long)sp && !*p)
        p++;
    o = put(o, "\r\nesp ");
    o = put_hex8(o, sp);
    o = put(o, " deepest ");
    o = put_hex8(o, (u32)(unsigned long)p);
    o = put(o, "\r\nstack");
    for (u32 k = 0; p < top && k < 96; p++) {
        u32 v = *p;
        if (rd_code_va(v)) {
            o = put(o, k % 8 ? " " : "\r\n");
            o = put_hex8(o, v);
            k++;
        }
    }
    o = put(o, "\r\n");
    if (!resumed_s) {
        rd_wd_file("T:\\FREEZE.TXT", rd_wd_buf, (u32)(o - rd_wd_buf));
        rd_wd_len = (u32)(o - rd_wd_buf);
        return;
    }
    rd_wd_buf[11] = 'S', rd_wd_buf[12] = 'T', rd_wd_buf[13] = 'A', rd_wd_buf[14] = 'L', rd_wd_buf[15] = 'L', rd_wd_buf[16] = ' ';
    rd_wd_file("T:\\STALL.TXT", rd_wd_buf, (u32)(o - rd_wd_buf));   /* ("JSRF RANDO FREEZE" -> "JSRF RANDO STALL ") */
    if (rd_wd_prev_n)
        rd_wd_file("T:\\FREEZE.TXT", rd_wd_prev, rd_wd_prev_n);
    else
        ((wd_delete_t)0x145d84)("T:\\FREEZE.TXT");
}

static __attribute__((stdcall)) u32 rd_wd_thread(void *arg)
{
    (void)arg;
    u32 last = rd_wd_beat, still = 0, written = 0;
    for (;;) {
        ((wd_sleep_t)0x145ca6)(500);
        u32 b = rd_wd_beat;
        if (b != last) {
            if (written)
                rd_wd_write((still + 1) / 2, written);
            last = b;
            still = written = 0;
            continue;
        }
        if (++still == WD_LIMIT)
            rd_wd_eip_n = rd_wd_samples = 0;
        if (still >= WD_LIMIT && still < WD_LIMIT + WD_SAMPLES) {   /* (the file at 10 s, then again with each sample to 12.5 s) */
            rd_wd_sample();
            written = still / 2;
            rd_wd_write(0, written);
        }
    }
    return 0;
}

/* STATE.TXT (every debug build; user 2026-12-02: for soft-locks, where frames keep coming so the watchdog never fires:
 * a black screen that never ends, a goal that never completes). LT + RT + D-pad Down held, press B (rando_pad): the next
 * frame's debug text is captured as drawn (recolour.c text(), rd_cap), then written with the header, mission, seed, the
 * last missions, the player line, the lap line, MEM, the paused flag and the save's story flags (save state +0x18, 64 words = flags
 * 0-2047, hex); "STATE.TXT saved" shows for 2 s. Written to T:\STATE.TXT, beside CRASH.TXT / FREEZE.TXT. */
static char rd_state_cap[3072], rd_state_buf[6144];
static u32 rd_state_k;   /* (captures this boot: STATE<k>.TXT) */

/* the race / Jet Dash lap counter (2026-12-22, a player's report: an extra lap; testruns.md "A missed gate costs a whole
 * lap"): "lap 0 gate 57/144 at x y z" = the player's laps (+0x4c, condition 19's), the gate the counter waits for (+0x44, from
 * 0) of the tracked list's, and that gate's point. "lap -" = no tracked list. The lap object: the skater body +0x101c; the
 * lists: lap_manager 0x1fb8e8 +4 (records of 0x6c, count +4, tracked +8, next +0x10). */
static char *rd_lap_line(char *o)
{
    o = put(o, "lap ");
    u8 *pl = GAME_PTR ? game_object(0xc) : 0;
    if (pl)
        pl = game_object((int)*(u32 *)(pl + 0x8d4));
    const u8 *lap = pl ? *(u8 **)(pl + 0x101c) : 0, *list = *(u8 **)(0x1fb8e8 + 4);
    while (list && !*(u32 *)(list + 8))
        list = *(u8 **)(list + 0x10);
    if (!lap || !list)
        return put(o, "-");
    u32 gate = *(u32 *)(lap + 0x44), n = *(u32 *)(list + 4);
    o = put_num(o, *(int *)(lap + 0x4c));
    o = put_num(put(o, " gate "), (int)gate);
    o = put_num(put(o, "/"), (int)n);
    if (gate < n) {
        const float *p = (const float *)(*(u8 **)list + 0x6c * gate + 0x60);
        o = put(o, " at");
        for (int i = 0; i < 3; i++)
            o = put_num(put(o, " "), (int)p[i]);
    }
    return o;
}

static void rd_state_write(void)
{
    char *o = rd_state_buf;
    o = rd_log_head(o, "STATE");
    o = put_num(put(o, "mission "), (int)cur_mission());
    o = put_num(put(o, " frame "), (int)rd_frame_no);
    o = put_num(put(o, " paused "), GAME_PTR ? (int)*(u32 *)(GAME_PTR + 0x40) : -1);
    o = put(o, "\r\n");
    o = rd_seed_line(o);
    o = put(o, "\r\nlog ");
    o = rd_log_line(o, 8);
    o = put(o, "\r\n");
    o = rd_player_line(o);
    o = put(o, "\r\n");
    o = rd_lap_line(o);
    o = put(o, "\r\n");
    o = rd_mem_line(o);
    o = put(o, "\r\nflags");
    for (int i = 0; i < 64; i++) {
        o = put(o, i % 8 ? " " : "\r\n");
        o = put_hex8(o, ((const u32 *)(SAVE_STATE + 0x18))[i]);
    }
    o = put(o, "\r\nscreen\r\n");   /* (the debug lines, BGM / SKY / EX / FPS ...: a release doesn't show them, 2026-12-16) */
    o = put(o, rd_state_cap);
    /* (GC1b, user 2026-12-03: several captures in one session: also T:\STATE1.TXT .. STATE9.TXT,
                              * numbered per boot, so xemu needn't be closed between them; read from the qcow2 afterwards) */
    char name[16] = "T:\\STATE.TXT", num[16] = "T:\\STATE0.TXT";
    num[8] = (char)('1' + rd_state_k++ % 9);
    for (int pass = 0; pass < 2; pass++) {
        void *h = CreateFileA(pass ? num : name, 0x40000000u, 0, 0, 2, 0x80, 0);   /* (GENERIC_WRITE, CREATE_ALWAYS) */
        if (h != (void *)-1) {
            u32 done = 0;
            WriteFile(h, rd_state_buf, (u32)(o - rd_state_buf), &done, 0);
            CloseHandle(h);
        }
    }
}

static void rd_state_frame(void)   /* (rando_frame's start: write last frame's capture, or start one) */
{
    if (rd_state_req == 2) {
        rd_cap = 0;
        rd_state_write();
        rd_state_req = 0;
        rd_state_msg = 120;
    } else if (rd_state_req == 1) {
        rd_state_cap[0] = 0;
        rd_cap = rd_state_cap;
        rd_cap_end = rd_state_cap + sizeof rd_state_cap;
        rd_state_req = 2;
    }
}

static void rd_wd_frame(void)
{
    rd_wd_beat++;
    rd_wd_clear();
    if (!rd_wd_started) {
        rd_wd_started = 1;
        rd_boot_count();
        u32 tid = 0;
        u32 h = ((wd_create_t)0x147f53)(0, 0x4000, rd_wd_thread, 0, 0, &tid);
        if (h)
            ((wd_prio_t)0x147cc0)(h, 15);
    }
}

/* test spec "fire_watch": the flame chick's AI object, from fn_d8d80's call of fn_d97d0 (every frame): the debug block shows
 * her position (+0x14), state (+0x8), route index (+0x48) and target (+0x44), and the actor's fall speed x 100 (+0x60) */
static int rd_fire_v[7];
u32 rd_fire_seen;   /* (a copy, never her pointer on the draw side: IG89's line read the freed object once the fight was torn down) */
typedef void (__attribute__((thiscall)) *fire_anim_t)(void *ai);
__attribute__((thiscall)) void rando_fire_watch(u8 *ai)
{
    for (int i = 0; i < 3; i++)
        rd_fire_v[i] = (int)*(float *)(ai + 0x14 + 4 * i);
    rd_fire_v[3] = *(int *)(ai + 8);
    rd_fire_v[4] = *(int *)(ai + 0x48);
    rd_fire_v[5] = *(int *)(ai + 0x44);
    rd_fire_v[6] = (int)(*(float *)(*(u8 **)(ai + 4) + 0x60) * 100.0f);
    rd_fire_seen = 30;
    ((fire_anim_t)0xd97d0)(ai);
}
