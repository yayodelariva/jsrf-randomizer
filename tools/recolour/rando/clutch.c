/* Chapter 7's Clutch hunt. A part of rando.c, which includes them all in order (one unit). */

/* Clutch souls (user, 2026-11-13): Chapter 7's start (0700 / 0796) asks for 40 souls (condition 29 [40], block +380,
 * the save's +0x118 popcount); Random soul: that node becomes condition 5 [0, id] (that soul's +0x118 bit), the id
 * from rd_clutch (rando_ingame.py clutch_prep: the default souls, records 5-7, of every soul level but the FRZ),
 * stream (seed, F_CLUTCH, 0) */
#define CLUTCH_ROOM 256
struct { u32 n; u8 id[48], lvl[48]; char name[16][24]; struct { u16 m, kind; u32 at, slot; } msg[8]; u8 slv[48]; char radio[3][CLUTCH_ROOM]; } rd_clutch = { 0, { 0 }, { 0 }, { { 0 } }, { { 0, 0, 0, 0 } }, { 0 }, { { 0 } } };   /* (msg kind 0: the banner, 1: the radio on entering (type 191, block +372); radio: per area its text, "~~~" = the soul's number) */
/* the hunt's radio (user, 2026-11-13; rando_ingame.py clutch_hunt_prep): per Chapter 7 soul mission (not the FRZ) its
 * soul level, its records' soul ids and the three messages' signals (far / close / the one) + got (the asked one
 * taken: no more); its checks are condition 5 [0, 255, CLUTCH_HUNT_MARK, record] in [-done, -got] out [+done, show, +done] */
/* the round (user, 2026-11-13; rando_ingame.py gw_prep / gwbattle.py): per VS map its Chapter 7 file, the map's VS
 * file, and the signals W / L gw_frame sets at time-up; stream (seed, F_CLUTCH, 1) picks the file */
struct { u32 n; struct { u16 m, map; u32 win, lose, go, run; } f[3]; } rd_gw = { 0, { { 0, 0, 0, 0, 0, 0 } } };   /* (go: 206's G (the countdown shown), run: T, the timer 84's input: gw_frame, 3 s after G) */
u32 rd_ch1_end = 0;   /* (test spec "ch1_end", LC2: Start chapter 1 = load 0195, Chapter 1's end, with Chapter 1's flags and unlocks: a tester's hang there, luminaCrash.png) */
u32 rd_clutch_test = 0, rd_gw_force = 0, rd_gw_cycle = 0;   /* (rd_gw_cycle: test spec "gw_cycle", gw_cycle) */   /* (rd_gw_force: spec "gw_map": 1 + that map's index, every seed) */   /* (spec "clutch_test": Start chapter 7 also gives Clutch's soul; user: test builds) */
#define CLUTCH_HUNT_N 32
#define CLUTCH_HUNT_MARK 0x434C55u
struct rd_chunt { u16 m; u8 level, n, id[8]; u32 far, close, one, got; } rd_chunt[CLUTCH_HUNT_N] = { { 0, 0, 0, { 0 }, 0, 0, 0, 0 } };   /* (lvl: the soul's area (Shibuya / Kogane / Benten, user), its name; msg: Chapter 7's levels' banner (a type-192 node, block +388, found by its English text's offset at) and its text slot) */

/* the soul (pool index k) and its area: Clutch's talk page (TE123), the levels' banner (1) or their radio (2) */
static int clutch_text(char *o0, u32 k, int banner)
{
    u32 sid = rd_clutch.id[k] + 1u;
    if (banner == 2) {
        const char *s = rd_clutch.radio[rd_clutch.lvl[k] % 3];
        int n = 0;
        for (; n < CLUTCH_ROOM - 1 && s[n]; n++)
            o0[n] = s[n] != '~' ? s[n] : n && s[n - 1] == '~' ? (n > 1 && s[n - 2] == '~' ? (char)('0' + sid % 10)
                                                                                     : (char)('0' + sid / 10 % 10))
                                                            : (char)('0' + sid / 100);
        o0[n] = 0;
        return n;
    }
    char *o = put(o0, banner ? "Find $c5default soul No. " : "Go find default soul No. ");
    *o++ = (char)('0' + sid / 100);
    *o++ = (char)('0' + sid / 10 % 10);
    *o++ = (char)('0' + sid % 10);
    o = put(o, banner ? "$c1$nin $c5" : "$nin ");
    const char *nm = rd_clutch.name[rd_clutch.lvl[k] & 15];
    for (int c = 0; c < 23 && nm[c]; c++)
        *o++ = nm[c];
    o = put(o, banner ? "$c1!$r$e$r" : ".$r");
    return (int)(o - o0);
}

/* the asked soul's rd_clutch index this seed (mission_clutch, clutch_sync, the spoiler) */
static u32 clutch_pick(const struct rando_run *r)
{
    rando_init(r->seed, F_CLUTCH, 0);
    return below(rd_clutch.n);
}

static void mission_clutch(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_CLUTCH] || !rd_clutch.n || rd_clutch.n > 48)
        return;
    u32 k = clutch_pick(r), id = rd_clutch.id[k];
    for (int b = 0; b < 8; b++) {   /* (the banner / the radio: every language's text -> the slot) */
        if (!rd_clutch.msg[b].m || rd_clutch.msg[b].m != m)
            continue;
        u32 kind = rd_clutch.msg[b].kind, blk = kind ? 372 : 388;
        u32 off = rd32le(d + blk), n = rd32le(d + blk + 4), slot = rd_clutch.msg[b].slot;
        for (u32 i = 0; i < n; i++) {
            u8 *q = d + off + 84 * i;
            if (rd32le(q + 16) != (kind ? 191u : 192u) || rd32le(q + 24) != rd_clutch.msg[b].at)
                continue;
            char txt[CLUTCH_ROOM];
            int len = clutch_text(txt, k, 1 + (int)kind);
            for (int c = 0; c < len; c++)
                d[slot + c] = (u8)txt[c];
            d[slot + len] = 0;
            for (int a = 0; a < 7; a++)
                wr32le(q + 20 + 4 * a, slot);
        }
    }
    for (int h = 0; h < CLUTCH_HUNT_N; h++) {   /* (the hunt's soul checks) */
        const struct rd_chunt *c = &rd_chunt[h];
        if (!c->m || c->m != m)
            continue;
        u32 off = rd32le(d + 380), n = rd32le(d + 384);
        for (u32 i = 0; i < n; i++) {
            u8 *q = d + off + 84 * i;
            if (rd32le(q + 16) != 5 || rd32le(q + 28) != CLUTCH_HUNT_MARK)
                continue;
            u32 rec = rd32le(q + 32);
            if (rec >= c->n || rec >= 8 || c->id[rec] >= 255 || rd32le(q + 12) != 3)
                continue;
            u8 *b = d + rd32le(q + 8);
            int one = c->id[rec] == id;
            wr32le(q + 24, c->id[rec]);
            wr32le(b + 4, one ? c->one : c->level == rd_clutch.slv[k] ? c->close : c->far);
            wr32le(b + 8, one ? c->got : rd32le(b));
        }
    }
    /* (the Graffiti Wars round's edits (the hiding cycle's timers inert, 0700's hand-in exit to the round) are gone, user
     * 2026-12-05: "make it the vanilla mission where you have to chase him"; rd_gw is empty, so gw_frame / gw_talk idle) */
    if (m != 700 && m != 796)
        return;
    u32 off = rd32le(d + 380), n = rd32le(d + 384);
    for (u32 i = 0; i < n; i++) {
        u8 *q = d + off + 84 * i;
        if (rd32le(q + 16) == 29 && rd32le(q + 20) == 40) {
            wr32le(q + 16, 5);
            wr32le(q + 20, 0);
            wr32le(q + 24, id);
        }
    }
}

/* Clutch souls, the game only (user, 2026-11-13: a soul collected before, e.g. for a main goal, counts): condition 5
 * tests save +0x118, the bits since the last hand-in (Rapid 99's 0250 and Clutch clear it, node 138), so at 0700 /
 * 0796's load the asked soul's bit is copied from +0xf8 (collected; save_state 0x1effb0) */
static void clutch_sync(u32 m, u8 *d)
{
    if (!rando_cur.active || !rando_cur.opt[F_CLUTCH] || !rd_clutch.n || rd_clutch.n > 48)
        return;
    rando_init(rando_cur.seed, F_CLUTCH, 0);
    u32 id = rd_clutch.id[below(rd_clutch.n)];
    u32 *got = (u32 *)((u8 *)0x1effb0 + 0xf8), *gate = (u32 *)((u8 *)0x1effb0 + 0x118);
    int have = got[id >> 5] >> (id & 31) & 1;
    if ((m == 700 || m == 796) && have)
        gate[id >> 5] |= 1u << (id & 31);
    /* (the hunt's radio: souls collected before stay silent (their check emptied: 255); the asked one taken = the
     * hunt is over, every check emptied) */
    u32 off = rd32le(d + 380), n = rd32le(d + 384);
    for (u32 i = 0; i < n; i++) {
        u8 *q = d + off + 84 * i;
        if (rd32le(q + 16) != 5 || rd32le(q + 28) != CLUTCH_HUNT_MARK)
            continue;
        u32 s = rd32le(q + 24);
        if (have || (s < 256 && got[s >> 5] >> (s & 31) & 1))
            wr32le(q + 24, 255);
    }
}
