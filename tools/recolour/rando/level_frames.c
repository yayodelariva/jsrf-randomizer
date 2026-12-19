/* Per-frame work of single levels: the FRZ timer, Clutch's talk. A part of rando.c, which includes them all in order (one unit). */

/* FRZ devices: the phase timer keeps running while the game is paused (user, 2026-11-11). The timer is mission +0x1048
 * (frames; node 83 sets seconds x 60, node 84 counts down while signal 0x640 is on: bank 0 = save_state +0x6a14, id 200);
 * paused (game +0x40) the mission's nodes don't run, so the pad poll (every frame, paused too) counts it down; never
 * below 1, so the mission's own fail (condition 21 on 0x640) fires as the game resumes */
static u32 *frz_paused_timer(void)   /* (the FRZ phase timer while paused and counting, else 0; also drawn over the pause screen) */
{
    u8 *g = GAME_PTR;
    if (!g || !*(u32 *)(g + 0x40) || !rando_cur.active || !rando_cur.opt[F_DEVICES] || cur_mission() != 750)
        return 0;
    if (!(((u32 *)(SAVE_STATE + 0x6a14))[200 >> 5] & 1u << (200 & 31)))
        return 0;
    u8 *mo = game_object(9);
    return mo ? (u32 *)(mo + 0x1048) : 0;
}

static void frz_pause_timer(void)
{
    u32 *t = frz_paused_timer();
    if (t && *t > 1)
        (*t)--;
}

/* FT3 (user: "the same timer the game uses" over the FRZ pause screen): [V code] the frame draws 2D objects in layered passes
 * (fn_12c80, pass table 0x1eb880: the HUD's +4 0x100 = passes 7 / 8) through each object's draw slot of the current mode:
 * normal +0xc (fn_110a0), **paused +0x24** (fn_11500), +0x18 / +0x30 / +0x3c for the other freezes; paused, the objects'
 * tick is slot +0x1c (fn_114d0 from fn_123e0), and the HUD timer's (class 0x1d23f0) is 0xaecc0 = its normal update
 * fn_10eb10 (the digits from mission +0x1048, which frz_pause_timer counts down): it runs while paused, but its paused
 * draw slot is 0x11c80 (nothing), so it vanishes. Its slot +0x24 (0x1d2414) -> here: the normal draw fn_10ec10(pass)
 * while the FRZ timer counts paused, else nothing (as vanilla). FT1b drew it from the frame's end (outside the passes'
 * render setup): nothing showed. Its hide bit (+0x48 0x80000000) is the mission's (fn_10f4b0), not the pause's */
void __attribute__((thiscall)) rando_timer_pause(void *e, u32 pass)
{
    if (!frz_paused_timer())
        return;
    float *dy = (float *)((u8 *)e + 0x14c), y0 = *dy;   /* (FT4b, user: above the grey stripe, not over it: [V code] fn_10ec10's
                      * y = +0x14c + 0x221434's (42 for modes 2 / 3; digits 27 tall, 0x1d1e10); the stripe is y ~36-66 (frztimer.png),
                      * so 36 up = y 6-33, then restored) */
    *dy = y0 - 36.0f;
    ((void (__attribute__((thiscall)) *)(void *, u32))0x10ec10)(e, pass);
    *dy = y0;
    if (pass == 7)   /* (FT4, user: FT3's timer under the pause banner (frztimer.png): [V code] fn_11500 sorts the layer's objects by
                      * +0x10 after the first pass (key +0x14, radix ascending, drawn in that order); the timer's pass 7 and the pause
                      * page's (fn_1129e0, 0x112ba2) both set 1.0, and the page comes later in the list: a higher depth = drawn last) */
        *(float *)((u8 *)e + 0x10) = 100.0f;
}

/* GW14 (user: "start the dialogue already on kibo spawn"): Kibogaoka 0740 after the round's win (+0x81): its talk spot 0
 * (Clutch, TE138) waits for RT (49 [138] -> 0x970; condition 4 [0, 0] -> 0x978 -> end 231 [138]); the win's spawn is inside
 * the spot, so RT is pulled for the player: pressed (the active pad's record and the copy 0x251ee0) every 20 frames while
 * 0x970 is on, 0x978 off and no talk is up (game object 0x1dde), for 10 s at most per load. Only in builds that ship the
 * round (rd_gw.n): without it, vanilla's chase turns 0x970 on too, and RT was pressed by itself (a tester, v0.7) */
static void gw_talk(void)
{
    static u32 frames, last_m;
    u32 m = cur_mission();
    const u32 *b0 = (const u32 *)(SAVE_STATE + 0x6a14);
    if (m != last_m)
        frames = 0;
    last_m = m;
    if (!rd_gw.n || m != 740 || !rando_cur.active || !game_object(0xc) || game_object(0x1dde))
        return;
    const u32 a = 0x970 >> 3, b = 0x978 >> 3;   /* (bank 0 signal ids -> bit index, as gw_frame's W / L) */
    int ready = (b0[a >> 5] >> (a & 31) & 1) && !(b0[b >> 5] >> (b & 31) & 1);
    if (!ready || frames >= 600)
        return;
    if (frames++ % 20 == 10) {
        volatile u32 *pad = PADS + 16 * *(volatile u32 *)0x251f20;
        pad[0] |= P_RT; pad[1] |= P_RT; pad[2] |= P_RT;
        PAD_COPY[0] |= P_RT; PAD_COPY[1] |= P_RT; PAD_COPY[2] |= P_RT;
    }
}

/* test spec "gw_cycle" (user, 2026-11-16: Clutch's round on every map): in the round, LT + D-pad right / left = the next /
 * previous map's round file, through exit record 0 = (251, file, 0) and fn_53fb0 as stage_tour (the file's own exits come
 * back with its load; the win's exit 0 is WIN_EXIT again) */
static void gw_cycle(int d)
{
    u32 m = cur_mission(), k = 0;
    while (k < rd_gw.n && k < 3 && rd_gw.f[k].m != m)
        k++;
    u8 *obj = game_object(9), *ms = obj ? *(u8 **)(obj + 0x1040) : 0, *g = GAME_PTR;
    u8 *recs = ms ? *(u8 **)(ms + 0x194) : 0;
    if (k >= rd_gw.n || k >= 3 || !recs || !*(u32 *)(ms + 0x198) || !game_object(0xc) || !g || *(u32 *)(g + 0x40))
        return;
    u32 n = rd_gw.n < 3 ? rd_gw.n : 3;
    wr32le(recs, 251);
    wr32le(recs + 4, rd_gw.f[(k + n + (u32)d) % n].m);
    wr32le(recs + 8, 0);
    ((take_exit_t)0x53fb0)(obj, 0);
}
