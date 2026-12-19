/* Clutch's Graffiti Wars round. A part of rando.c, which includes them all in order (one unit). */

/* Clutch souls, the round (gwbattle.py): every frame in a round file, the timer (mission = game object 9, +0x1048
 * frames, node 84 counting down); once it has run and reaches 0, the tag scores (condition 42 mode 2's: tag_manager
 * 0x2314b0 fn_3e830(owner = the character's +0xc9c, 0)) of the player (object 0xc) and the best other skater
 * (0xd-0x2b) decide: more = W (the win end: on to Kibogaoka), else L (the fail end, retry) */
typedef u32 (__attribute__((thiscall)) *gw_score_t)(void *mgr, u32 owner, u32 z);
static u32 rd_gw_armed;
u32 rd_gw_count = 4;   /* (GW13: the skaters the VS scoreboard waits for in a story mission (recolour.py hook "gw_count" at 0x10c8c1, the
                        * game's 4): 2 in Clutch's round (the player and the rival), else 4) */   /* (the round's mission once its timer ran; 0 at every mission load: a retry starts over) */
static u32 rd_gw_dbg[7];
u32 rd_gw_armed_reset(void) { rd_gw_armed = 0; rd_gw_dbg[3] = 0; return 0; }   /* (the debug line: you, the CPU, seconds left, decided 1 win 2 lose, frames, armed, W / L on) */
static int gw_skater_score(int obj)
{
    u8 *p = game_object(obj);
    u32 c = p ? *(u32 *)(p + 0x8d4) : 0xFFFFFFFFu;
    u8 *x = c < 0x100 ? game_object((int)c) : 0;
    if (!x || *(u32 *)(x + 0xe50) == 0x15)
        return -1;
    return (int)((gw_score_t)0x3e830)((void *)0x2314b0, *(u32 *)(x + 0xc9c), 0);
}
/* GW18 (user GW17: the portraits and scores work; a pause-menu retry crashed at once too (black screen), as winning /
 * losing): the scoreboard element outlives the round's teardown; the game releases it only at the next mission's start
 * (fn_feb30(~mask, 0)). fn_feb00(bit, 0, on) = 206 / 207's: on 1 builds the element (fn_ff390 -> fn_10c2b0), 0 releases
 * it (fn_ff390's release path: object_release + _tree, HUD +0x134 = 0). GW39 (user GW38a / GW39): released only at a
 * win's decision (before the icon unload, GW20-GW22). GW18-GW38 also released it while paused (rebuilt on unpause) and at
 * a loss: a build-up per release / rebuild, a pause retry crashed at the 5th in a row (or the 1st after a loss Retry);
 * kept, the game's own teardown handles it as in its VS missions */
typedef void (*hud_bit_t)(u32 bit, u32 z, u32 on);
static u32 gw_sb_off;   /* (1: we released it (a win)) */
static u8 *gw_mo;   /* (GW28: the mission object at the decision: the end's writes only to it, not to a retry's new one) */
static u32 gw_pend, gw_wait, gw_stage;   /* (GW22: the end's progress on the debug line: 1 released, 2 unloading, 3 unloaded, 4 W / L sent) */   /* (GW20: the decision (1 win, 2 lose) held GW_END_WAIT frames after the release before W / L) */
#define GW_END_WAIT 30
#define GW_KIND 5   /* (the VS maps' mission kind: the banner "Graffiti Wars") */
static u8 *gw_sb(void)
{
    u8 *h = game_object(0x1163), *e = h && *(u32 *)(h + 0x134) ? game_object(*(u32 *)(h + 0x134)) : 0;
    return e && *(u32 *)e == 0x1d22e0 ? e : 0;
}
static void gw_sb_release(void)
{
    if (gw_pend != 1 && rd_gw_dbg[3] != 1)   /* (GW39: a win's only; a loss keeps it at state 3: no scoring, no draw) */
        return;
    if (gw_sb()) {
        /* (GW21's portrait reset (+0x24 back to bit 0 off / bit 3 on, the element's +0x134 pointers cleared) removed in
         * GW27: no help with the end's hang, and since it the pause menu's retry crashes too (user GW26)) */
        ((hud_bit_t)0xfeb00)(0x400000, 0, 0);
        gw_sb_off = 1;
    }
}

static void gw_frame(void)
{
#define armed_m rd_gw_armed
    u32 m = cur_mission(), k = 0;
    while (k < rd_gw.n && k < 3 && rd_gw.f[k].m != m)
        k++;
    if (k >= rd_gw.n || k >= 3 || !rando_cur.active) {
        rd_gw_count = 4;
        armed_m = 0;
        rd_gw_dbg[3] = 0xFFFFFFFFu;
        gw_sb_off = 0;
        gw_pend = 0;
        gw_mo = 0;
        return;
    }
    u8 *mo = game_object(9), *pl = game_object(0xc), *g = GAME_PTR;
    rd_gw_count = 2;   /* (GW13: the round's 2 skaters) */
    if (mo)   /* (the mission kind +0x1054, the pause / map screen's banner: the file keeps 0371's 6 (Tagger's Tag), the rank /
               * result setup's (the file's 5 crashed the loss screen's Retry, user GW30b); 5 (Graffiti Wars) from the round's
               * first frame (GW45: the map screen too, user GW44) until the decision, 6 from then. GW40's same write was
               * blamed for a crash that GW43b showed was the HUD-mask write) */
        *(u32 *)(mo + 0x1054) = mo != gw_mo || (!gw_pend && (rd_gw_dbg[3] == 0 || rd_gw_dbg[3] == 0xFFFFFFFFu)) ? GW_KIND : 6;
    if (!mo || !pl || !g || *(u32 *)(g + 0x40))   /* (GW7b: nothing while paused: the pause menu's retry tears the skaters
                                                    * down, and GW7's per-frame health writes crashed it, user) */
        return;
    /* (GW44, user GW43b: no more write of the scoreboard's bit 0x400000 into the player's HUD mask +0x16ac (GW4's, from
     * before the file's header mask +8 had it): the scoreboard shows and scores without it, and 8+ pause retries in a row
     * work; with it a pause / loss retry crashed at random (the 2nd-6th, GW28a-GW43a, free memory flat)) */
    u32 t = *(u32 *)(mo + 0x1048);
    static u32 last_t;
    int ticking = t + 1 == last_t && t > 2;   /* (GW7c: the round really runs: its timer went down by one since the last frame
                                               * (a loss's restart has the new timer set while the skaters are rebuilt: GW7b's
                                               * health writes then crashed, user)) */
    if (t > last_t + 60) {   /* (GW7: a new round (the timer set again: a loss's restart reloads the file from memory, no read
                              * hook) -> not decided; GW6 held the new round's timer at 1, user) */
        armed_m = 0;
        rd_gw_dbg[3] = 0;
        gw_pend = 0;
        gw_sb_off = 0;   /* (GW28, user GW25-GW27a: the loss screen's Retry hangs: a new round's scoreboard is its file's (206), never
                          * rebuilt by us mid-load) */
    }
    if (!gw_pend && (rd_gw_dbg[3] == 0 || rd_gw_dbg[3] == 0xFFFFFFFFu))
        gw_mo = mo;
    last_t = t;
    (void)ticking;   /* (GW8: no health refill: spraying each other is off, gwbattle 72 / 73 args) */
    {   /* (GW11: the timer from GO without a delay node, T on; GW12: once the countdown (203, built with G) frees the skaters:
         * game slot 0x1b4 (1 from its creation, 0 at GO), after 30 running frames with G on; 600 frames at the latest) */
        static u32 go_frames;
        typedef u32 (__attribute__((thiscall)) *slot_get_t)(void *game, u32 slot);
        const u32 *b0 = (const u32 *)(SAVE_STATE + 0x6a14);
        u32 gi = (rd_gw.f[k].go & 0x7FFFF) >> 3, ti = (rd_gw.f[k].run & 0x7FFFF) >> 3;
        int g_on = b0[gi >> 5] >> (gi & 31) & 1, t_on = b0[ti >> 5] >> (ti & 31) & 1;
        if (!g_on)   /* (GW13: before the scoreboard is built (206 with G): a panel only for the skater objects 0xd-0xf with a
                      * character (+0x8d4), fn_10c2b0 reads slots 0x1bd-0x1bf: 0 = the rival side's, -1 = no panel) */
            for (u32 i = 1; i < 4; i++) {
                u8 *o = game_object(0xc + i), *c = o ? game_object(*(u32 *)(o + 0x8d4)) : 0;
                GAME_SLOT_SET(GAME_PTR, 0x1bc + i, c ? 0 : 0xFFFFFFFFu);
            }
        {   /* (GW15: GW14's photo: the rival's panel kind 0 (-1 in its slot when the element was built); until the element's
             * panels are built (state 1 -> 2), each panel's kind from the skater objects now: 1 the player's, 5 a rival's, 0 none) */
            u8 *h = game_object(0x1163), *e = h ? game_object(*(u32 *)(h + 0x134)) : 0;
            if (e && *(u32 *)e == 0x1d22e0 && *(u32 *)(e + 0x46c) < 2)
                for (u32 i = 1; i < 4; i++) {
                    u8 *o = game_object(0xc + i), *c = o ? game_object(*(u32 *)(o + 0x8d4)) : 0;
                    *(u32 *)(e + 0x144 + 0x104 * i) = c ? 5 : 0;
                }
            /* (GW17: winning or losing crashed since the scoreboard runs (GW13+; GW11's ends were fine, user GW15 / GW16):
             * once decided, state 3: fn_10c610 does nothing (states 0-2 only) and its draw needs state 2, so no scoring of
             * the skaters / drawing of the icons while the end tears them down. And once built (state >= 1), slots
             * 0x1bd-0x1bf back to the story's 0 (fn_ff160's), our -1s not carried into the next mission) */
            if (e && *(u32 *)e == 0x1d22e0) {
                if (rd_gw_dbg[3] && rd_gw_dbg[3] != 0xFFFFFFFFu && *(u32 *)(e + 0x46c) == 2)
                    *(u32 *)(e + 0x46c) = 3;
                if (*(u32 *)(e + 0x46c) >= 1)
                    for (u32 i = 1; i < 4; i++)
                        GAME_SLOT_SET(GAME_PTR, 0x1bc + i, 0);
            }
        }
        if (!g_on || t_on)
            go_frames = 0;
        else if (++go_frames >= 600 || (go_frames >= 30 && !((slot_get_t)0x127e0)(GAME_PTR, 0x1b4))) {
            u32 sig[1] = { rd_gw.f[k].run };
            SIGNALS_APPLY(SAVE_STATE, sig, 1);
            go_frames = 0;
        }
    }
    int me = gw_skater_score(0xc), cpu = -1;
    for (int o = 0xd; o <= 0x2b; o++) {
        int s = gw_skater_score(o);
        if (s > cpu)
            cpu = s;
    }
    rd_gw_dbg[0] = (u32)me;
    rd_gw_dbg[1] = (u32)cpu;
    rd_gw_dbg[2] = t / 60;
    rd_gw_dbg[4] = t;
    rd_gw_dbg[5] = armed_m == m;
    {
        const u32 *b0 = (const u32 *)(SAVE_STATE + 0x6a14);   /* (bank 0: the W / L signals as the end list sees them) */
        u32 w = (rd_gw.f[k].win & 0x7FFFF) >> 3, l = (rd_gw.f[k].lose & 0x7FFFF) >> 3;
        rd_gw_dbg[6] = (b0[w >> 5] >> (w & 31) & 1) | (b0[l >> 5] >> (l & 31) & 1) << 1;
    }
    if (rd_gw_dbg[3] == 0xFFFFFFFFu)
        rd_gw_dbg[3] = 0;
    if ((gw_pend || (rd_gw_dbg[3] && rd_gw_dbg[3] != 0xFFFFFFFFu)) && mo != gw_mo)   /* (GW28: not the decided round's object) */
        return;
    if (armed_m == m && gw_pend) {   /* (GW20, user GW19a / GW19b: the win / loss hang needs a drawn portrait: the end
                                      * (W / L the next frame) unloaded the icon files while the GPU still had the last
                                      * frames' portrait draws: released, then GW_END_WAIT frames, then W / L) */
        *(u32 *)(mo + 0x1048) = 1;
        gw_sb_release();
        ++gw_wait;
        if (!gw_stage)
            gw_stage = 1;
        {   /* (GW22b ✔ win and loss, user; GW22a (released, held, no W / L) kept running. The end's own unload of the icon
             * files hung once the scoreboard had drawn portraits (GW15-GW21); unloaded by us in a running frame first, then
             * GW_END_WAIT frames, then W / L: the end's unload finds nothing left) */
            u8 *ld = game_object(7);
            if (gw_pend == 2 && gw_stage < 3 && gw_wait >= GW_END_WAIT) {   /* (GW26, user GW25: the loss screen's Retry hung on
                * a black load (debug lines still drawn) after our unload; the pause menu's retry (icons loaded) works: a loss
                * keeps them, 228's retry reloads the round from memory as the pause menu's) */
                gw_stage = 3;
                gw_wait = 0;
            }
            if (gw_stage < 3 && gw_wait >= GW_END_WAIT && ld && !*(u32 *)(ld + 0x167c)) {   /* (the loader busy: next frame) */
                gw_stage = 2;
                typedef void (*unload_t)(u32 type, u32 arg);
                for (int pass = 0; pass < 64; pass++) {   /* (type 13: the nodes with +4 == 0, by id, 0x34070; the list changes) */
                    u8 *n = *(u8 **)(ld + 0x1658);
                    while (n && *(u32 *)(n + 4))
                        n = *(u8 **)(n + 0x2c);
                    if (!n)
                        break;
                    ((unload_t)0x25740)(13, *(u32 *)n);
                }
                ((unload_t)0x25740)(16, 0);   /* (type 16: every +4 != 0 node, 0x34680) */
                gw_stage = 3;
                gw_wait = 0;
            }
            if (gw_stage < 3 || gw_wait < GW_END_WAIT)
                return;
        }
        gw_stage = 4;
        u32 sig[1] = { gw_pend == 1 ? rd_gw.f[k].win : rd_gw.f[k].lose };
        rd_gw_dbg[3] = gw_pend;
        gw_pend = 0;
        SIGNALS_APPLY(SAVE_STATE, sig, 1);
        return;
    }
    if (armed_m == m && rd_gw_dbg[3]) {   /* (decided: the timer held at 1 frame until the end runs) */
        *(u32 *)(mo + 0x1048) = 1;
        gw_sb_release();
        return;
    }
    if (t > 2) {   /* (GW1: at 0 the game's own VS time-up took over (no end, no pause): decide 2 frames before) */
        if (armed_m != m) {
            armed_m = m;
            rd_gw_dbg[3] = 0;
        }
        return;
    }
    if (armed_m != m)
        return;
    *(u32 *)(mo + 0x1048) = 1;
    gw_stage = 0;
    gw_pend = me > cpu ? 1 : 2;   /* (GW20: W / L after GW_END_WAIT frames, above) */
    gw_wait = 0;
    gw_sb_release();   /* (GW18: the scoreboard released before W / L start the end) */
#undef armed_m
}
