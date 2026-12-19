/* The Terror Drone's laser, the drone lab. A part of rando.c, which includes them all in order (one unit). */

/* test spec "drone_lab" (DL1, user 2026-11-30: "the terror drone causing frame drops ... whenever the terror drone shoots
 * its donut lasers is when the game slows down"; docs/enemies.md "The drone's laser cost"). The drone (kind 12, set 14
 * = ptclE007, packs 58-66 = effects 0x3a-0x42) in fn_ea570: the charge (240 frames) spawns 0x3f beam start + 4 x 0x3e
 * beam nail (handles kept, moved each frame by fn_606c0, which ignores an unknown handle); then every 13 frames a shot:
 * a laser object (fn_eb160: class 0x1cee90, 0x84 bytes, the donut = a model part of (5, 12) drawn by msg 0xb of slot 3
 * fn_eae40), 0x41 beam break and a new 0x3f; the first shot 0x40 beam fall. Knobs (RT + D-pad, applied to the next
 * spawn): n / s / f / k = 0x3e / 0x3f / 0x40 / 0x41: on, off, or one emitter drawn at size 0 (e0, e1 ...: its scale
 * keys +0x13c zeroed for that spawn); d = the lasers' draw on / off. Line 2: spawns per second of each, lasers drawn
 * per second (/ 60 = alive). */
u32 rd_drone_lab = 0;
#define DL_KNOBS 9
static const char *const dl_name[DL_KNOBS] = { "n", "s", "f", "k", "d", "x", "m", "o", "c" };
static const u8 dl_n[DL_KNOBS] = { 5, 6, 4, 2, 2, 8, 6, 2, 2 };   /* (DL4 c: the drones' rails / collision updated / not ("off")) */   /* (0x3e 3 emitters, 0x3f 4, 0x40 2, 0x41 1; DL2 x: 8 picks; DL3 m, o) */
/* DL3 (user 2026-11-30: x -dr fixes the big drops; of the laser knobs only n off helps, and something else still costs): m = the
 * drone body's messages (class 0x1cef20, slot 3 fn_ebe70: it handles 0, 0xc, 0xd, 0x11, 0x12; one of them draws it) skipped:
 * on / -0 / -c / -d / -11 (0x11 + 0x12) / all; o = its other effects 0x3a-0x3d (foot impact, foot dust x 4 and gas at its
 * init: a fresh load, bomb fire) on / off */
static const char *const dl_m_name[6] = { "on", "-0", "-c", "-d", "-11", "all" };
static const char *const dl_v[6] = { "on", "off", "e0", "e1", "e2", "e3" };
static u8 dl_val[DL_KNOBS], dl_sel;
/* DL2 (user 2026-11-30: vanilla 0514 and vanilla 0812 run at 60; Chapter 8 Custom's 0812 drops, the flame chick fix or not):
 * x = which of 0812's extras spawn at its next load (retry): a mask of arm 1, fire 2, drone 1 4, drone 2 8; "none" keeps
 * their files loaded (memory / loading vs the enemies themselves) */
static const u8 dl_x_mask[8] = { 15, 7, 3, 12, 4, 1, 2, 0 };
static const char *const dl_x_name[8] = { "all", "-d2", "-dr", "dr", "d1", "arm", "fire", "none" };
static u32 ch8_lab_orig[4], ch8_lab_have;

static u32 ch8_lab_pick(u8 *d, u8 *grp)
{
    u8 *l = d + rd32le(grp);
    if (!ch8_lab_have) {   /* (the list's 4 entry indexes as the build wrote them, once) */
        for (int i = 0; i < 4; i++)
            ch8_lab_orig[i] = rd32le(l + 4 * i);
        ch8_lab_have = 1;
    }
    u32 n = 0, m = dl_x_mask[dl_val[5]];
    for (int i = 0; i < 4; i++)
        if (m >> i & 1)
            wr32le(l + 4 * n++, ch8_lab_orig[i]);
    return n;
}

static u32 dl_sp[4], dl_rate[4], dl_draws, dl_draw_rate, dl_sec, dl_sp_o, dl_rate_o;

static u8 *fx_emitter(u32 id, int e)
{
    u8 *d = *(u8 **)(0x1fa1f0 + id * 40);
    while (d && e--)
        d = *(u8 **)(d + 0x668);
    return d;
}

__attribute__((thiscall)) u32 rando_drone_spawn(void *mgr, u32 id, void *a, void *b)
{
    int k = (int)id - 0x3e;
    if (id >= 0x3a && id <= 0x3d) {   /* (DL3 o) */
        if (dl_val[7])
            return 0xFFFFFFFFu;
        dl_sp_o++;
        return ((fx_spawn_t)0x651e0)(mgr, id, a, b);
    }
    if (k < 0 || k > 3)
        return ((fx_spawn_t)0x651e0)(mgr, id, a, b);
    u8 v = dl_val[k];
    if (v == 1)
        return 0xFFFFFFFFu;
    dl_sp[k]++;
    u8 *d = v >= 2 ? fx_emitter(id, v - 2) : 0;
    float sv[12];
    if (d && *(u32 *)(d + 0x264) <= 3)
        for (int i = 0; i < 12; i++) {
            sv[i] = *(float *)(d + 0x13c + 4 * i);
            *(float *)(d + 0x13c + 4 * i) = 0.0f;
        }
    else
        d = 0;
    u32 r = ((fx_spawn_t)0x651e0)(mgr, id, a, b);
    if (d)
        for (int i = 0; i < 12; i++)
            *(float *)(d + 0x13c + 4 * i) = sv[i];
    return r;
}

/* the drone's beam nails, release (DL2-DL3, user 2026-11-30: Chapter 8 Custom's 0812 with its two drones drops to 44-50 FPS on
 * xemu, no drones = the big drops gone; of every knob only n (0x3e, the beam nail) off helps much; user: "just keep n off"):
 * fn_ea570's 4 spawns of 0x3e (0xea81e-0xea89c) skip in 0812 with Chapter 8 Custom (its handles stay -1: fn_606c0 ignores
 * them). Vanilla 0514 (one drone, 60 FPS, user) keeps them. The lab: its knobs. */
__attribute__((thiscall)) u32 rando_drone_nail(void *mgr, u32 id, void *a, void *b)
{
    if (rd_drone_lab)
        return rando_drone_spawn(mgr, id, a, b);
    if (id == 0x3e && rando_cur.active && rando_cur.opt[F_CH8] && ch8_fight(cur_mission()))
        return 0xFFFFFFFFu;
    return ((fx_spawn_t)0x651e0)(mgr, id, a, b);
}

/* (the laser class's slot 3, 0x1cee9c -> here in the lab: msg 0xb = its draw) */
typedef u32 (__attribute__((thiscall)) *obj_msg_t)(void *obj, u32 msg);
__attribute__((thiscall)) u32 rando_laser_msg(void *obj, u32 msg)
{
    if (msg == 0xb) {
        dl_draws++;
        if (dl_val[4])
            return 0;
    }
    return ((obj_msg_t)0xeae40)(obj, msg);
}

/* (DL3: the drone body class's slot 3, 0x1cef2c -> here in the lab: the m knob) */
__attribute__((thiscall)) u32 rando_drone_body_msg(void *obj, u32 msg)
{
    u8 m = dl_val[6];
    if (m == 5 ? (msg == 0 || msg == 0xc || msg == 0xd || msg == 0x11 || msg == 0x12)
               : m == 1 ? msg == 0 : m == 2 ? msg == 0xc : m == 3 ? msg == 0xd : m == 4 ? (msg == 0x11 || msg == 0x12) : 0)
        return 0;
    return ((obj_msg_t)0xebe70)(obj, msg);
}

int drone_lab_sunk(void)
{
    return dl_val[8] != 0;
}

static void drone_lab_frame(void)
{
    if (++dl_sec < 60)
        return;
    for (int k = 0; k < 4; k++) {
        dl_rate[k] = dl_sp[k];
        dl_sp[k] = 0;
    }
    dl_draw_rate = dl_draws;
    dl_rate_o = dl_sp_o;
    dl_draws = dl_sec = dl_sp_o = 0;
}

static void drone_lab_pad(u32 held, u32 pressed)
{
    extern u32 rd_rate_low;
    if (!(held & P_RT))
        return;
    if (pressed & P_UP)
        dl_sel = (u8)((dl_sel + DL_KNOBS - 1) % DL_KNOBS);
    if (pressed & P_DOWN)
        dl_sel = (u8)((dl_sel + 1) % DL_KNOBS);
    if (pressed & (P_LEFT | P_RIGHT)) {
        int n = dl_n[dl_sel];
        dl_val[dl_sel] = (u8)((dl_val[dl_sel] + (pressed & P_RIGHT ? 1 : n - 1)) % n);
        rd_rate_low = 0xFFFFFFFFu;   /* (the FPS low starts over) */
    }
}

/* "DL [n on] s on f on k on d on" (y 232); "DS 3e 0 3f 0 40 0 41 0 lz 0" (y 216) */
static void drone_lab_lines(char *o, char *o2)
{
    o = put(o, "DL");
    for (int k = 0; k < DL_KNOBS; k++) {
        *o++ = ' ';
        if (k == dl_sel)
            *o++ = '[';
        o = put(o, dl_name[k]);
        *o++ = ' ';
        o = put(o, k == 5 ? dl_x_name[dl_val[k]] : k == 6 ? dl_m_name[dl_val[k]] : k == 8 ? (dl_val[k] ? "off" : "on") : dl_v[dl_val[k]]);
        if (k == dl_sel)
            *o++ = ']';
    }
    *o = 0;
    static const char *const ids[4] = { " 3e ", " 3f ", " 40 ", " 41 " };
    o2 = put(o2, "DS");
    for (int k = 0; k < 4; k++)
        o2 = put_num(put(o2, ids[k]), (int)dl_rate[k]);
    o2 = put_num(put(o2, " lz "), (int)dl_draw_rate);
    put_num(put(o2, " o "), (int)dl_rate_o);
}
