/* The frame rate, Graffiti Stops, sprayed tags and devices. A part of rando.c, which includes them all in order (one unit). */

/* ---- the Now Loading screen (IG52j) ----
 * IG52i (user: 9 frames without the text renderer, none skipped, no gap over 202 ms): the main
 * loop runs through the load. The loading object (vtable 0x1cb0a8, made by fn_66870 from the
 * Progress resource 0x17) draws a 3D model and sets the device's projection for it: +0x7c (dev,
 * fov 0x222, near 1000.0, far 1300.0) (device +0x40 near, +0x44 far, +0x48 fov), never set back
 * that frame; its update (fn_66440) sets [game +0x94] = 2 four frames in five (the main loop then
 * neither draws nor presents: the time goes to the read). 2D quads get their depth from the
 * projection (the batch's +0x20 (d): z = (d - near) far / ((far - near) d), device +0x88): with
 * the text renderer's d = 1.1 and near 1000 every glyph, ours and the game's, is clipped. So while
 * the near plane is past 1.1 the last normal projection is put back for our text, then the
 * loading one again [D]. IG52j (user: 229 such frames, still nothing): + the depth test set to
 * always (device +0x134 (dev, GL func; 0x207 always), its value at 0x19e1c4) for our text: the
 * model's depth hides quads at z ~0.09. IG52k: everything shows during Now Loading (user) */
static u32 rd_proj_fov = 0x222;
static float rd_proj_near = 1.0f, rd_proj_far = 4000.0f;
typedef int (__attribute__((stdcall)) *d_proj_t)(void *d, u32 fov, float n, float f);

/* the frame rate (debug builds; user: to measure the flame chick's fire on the Xbox): cycles between frames (rdtsc, 733 MHz on an Xbox;
 * xemu's clock may read differently): rd_rate = the frames of the last second, rd_rate_low = the slowest single frame since the last
 * mission read, as a rate */
u32 rd_rate = 0, rd_rate_low = 0xFFFFFFFFu, rd_rate_secs = 0;   /* (rd_rate_secs: + 1 at each rd_rate; the fight bench) */
static u32 rd_fps_last, rd_fps_sum, rd_fps_n;

static void fps_poll(void)
{
    u32 t = (u32)__builtin_ia32_rdtsc(), dt = t - rd_fps_last;
    rd_fps_last = t;
    if (!dt)
        return;
    u32 now = 733000000u / dt;
    if (now < rd_rate_low)
        rd_rate_low = now;
    rd_fps_n++;
    rd_fps_sum += dt;
    if (rd_fps_sum >= 733000000u) {
        rd_rate = rd_fps_n;
        rd_rate_secs++;
        rd_fps_n = rd_fps_sum = 0;
    }
}

static u32 rd_frz_font = 0;   /* (FT2's game-font "TIME m:ss" over the FRZ pause screen; 0 since FT3) */
/* Graffiti Stops goal (G_STOPS): the tag manager (0x2314b0) keeps the mission's tags in a list ([+0x808], next +0x10c);
 * a tag is a Graffiti Stop when own id +0xbc < 3 (the game's count fn_3e760 and "every tag sprayed" fn_3e8b0 skip
 * those, and tags with +0xc4 set), sprayed when none of its +0x98 parts reads 7 in +0xa4 (3 bits each: 7 = not sprayed, as
 * fn_3e8b0's test and the save's "all ones = never sprayed"; MG2 / MG2b had it backwards: 3 unsprayed stops read 3/3) [V code] */
#define TAG_MANAGER ((u8 *)0x2314b0)
static void stop_count(u32 *done, u32 *total)
{
    *done = *total = 0;
    for (u8 *t = *(u8 **)(TAG_MANAGER + 0x808); t; t = *(u8 **)(t + 0x10c)) {
        if (*(u32 *)(t + 0xc4) || *(u32 *)(t + 0xbc) >= 3)
            continue;
        u32 parts = *(u32 *)(t + 0x98), bits = *(u32 *)(t + 0xa4), i = 0;
        while (i < parts && (bits >> (3 * i) & 7) != 7)
            i++;
        ++*total;
        *done += parts && i >= parts;   /* (a tag with no parts yet (still loading) is not sprayed: MG2, the sewers' goal
                                         * completed at once, user) */
    }
}

/* the goal of the current mission when it is the stops (else NULL) */
static const struct rd_goal *stops_goal(void)
{
    static u32 seen_m = 0xFFFFFFFFu, seen_seed, seen_g;
    if (!rando_cur.active || !rando_cur.opt[F_GOALS])
        return 0;
    u32 m = cur_mission();
    if (m != seen_m || seen_seed != rando_cur.seed) {   /* (the draw once per mission) */
        seen_m = m;
        seen_seed = rando_cur.seed;
        seen_g = 0xFFFFFFFFu;
        for (int g = 0; g < 12 && rd_goals[g].mission != 0xFFFF; g++) {
            int k, nog;
            if (rd_goals[g].mission == m && rando_goal(&rando_cur, g, &k, &nog) == G_STOPS)
                seen_g = (u32)g;
        }
    }
    return seen_g < 12 ? &rd_goals[seen_g] : 0;
}

static u32 rd_stops_dbg[2] = { 0xFFFFFFFFu, 0 };   /* (the debug line's "ST sprayed/total") */

/* every frame: once every stop of a stops-goal mission is sprayed, its flag (the AND's input; a save flag, so a reload
 * keeps it, and stops already sprayed at the load count too) */
static void stops_frame(void)
{
    static u8 *set_in;   /* (the mission object it was set in: once per load) */
    const struct rd_goal *q = stops_goal();
    u8 *mo = game_object(9);
    rd_stops_dbg[0] = 0xFFFFFFFFu;
    if (!q || !mo)
        return;
    u32 done, total;
    stop_count(&done, &total);
    rd_stops_dbg[0] = done;
    rd_stops_dbg[1] = total;
    if (mo == set_in)
        return;
    if (total == q->ns && done >= total) {   /* (all the level's stops present: MG2) */
        SIGNALS_APPLY(SAVE_STATE, &q->stopf, 1);
        set_in = mo;
    }
}

/* hook 0x8dd7a (fn_8d280, a tag just fully sprayed; edi = the tag, ebx = the sprayer, its HUD object id at +0x23c):
 * a normal tag (own id >= 3) goes on to the game's counter (fn_106d90) as before; a Graffiti Stop in a stops-goal mission
 * shows the same "n / N" counter (fn_108280, thiscall on the HUD, mode 1 as fn_106d90's graffiti call) with the stops */
typedef void (__attribute__((thiscall)) *hud_count_t)(void *hud, u32 mode, u32 done, u32 total, u32 z);
void rando_stop_spray(u8 *tag, u8 *who)
{
    if (!tag || !who || *(u32 *)(tag + 0xbc) >= 3 || !stops_goal())
        return;
    u32 id = *(u32 *)(who + 0x23c), done, total;
    u8 *hud = game_object((int)id);
    if (!hud || id < 0x115e || id > 0x1162 || !(*(u32 *)(hud + 0x16ac) & 0xC000))   /* (the graffiti counter's bit 0x8000 or the
                                                                                    * sewers' switch counter's 0x4000 (fn_106d90 mode 1):
                                                                                    * MG2d showed none in the sewers, user) */
        return;
    stop_count(&done, &total);
    ((hud_count_t)0x108280)(hud, 1, done, total, 0);
}

/* FRZ devices' counter (user, 2026-11-20: "add a counter to our custom FRZ device missions"): a device is a kind-22 Switch
 * (ctor fn_ed7e0, vtable 0x1cef68) whose tag (tag_manager) is sprayed; fn_ed570 (slot 2) sees it fully sprayed (fn_c1d40 = 1)
 * once, then sets its done flag +0x90 |= 0x2000. Hook 0xed5ad (RS4): in 0750 with FRZ devices on, the popup fn_108280
 * (HUD, 1, beaten, n, 0) with the phase's devices beaten / its count (stream (seed, F_DEVICES, phase): 1 + below(16), the
 * same draw as the timer and the spawn). The phase (RS5, RS6): the red devices spawn only once every blue one is done, so the
 * sprays since 0750 was read past the blue count are red ones (or the blue group's done signal +0x358, id 107, is on).
 * RS5 reset the count on any file read and stayed on the blue count in phase 2 (user): only a read of 0750 resets it now.
 * RS6 (user: "FD 10 m750 1/9 ... c1+0 r2 L750 b00"): the game reads 0750 again between the phases and 107 / 111 are off at
 * the red sprays: RS7 takes the phase from bank 1 flag +0x1a9 (id 53, the red timer's), which survives that re-read. (RS4 read signal
 * +0x378, id 111: a pulse, off by the time a red device is sprayed: phase 2 kept phase 1's count, user 2026-11-21)
 * (MG2f-RS3b hooked 0xee91d, a state of another object (table 0x21a900): RS3b's FD read 0 hits after a device) */
void rando_switch_done(u8 *sw)
{
    rd_frz_dbg[0]++;
    rd_frz_dbg[1] = cur_mission();
    rd_frz_dbg[4] = 1;   /* (1: not 0750 / not a run / FRZ devices off: the sewer switches etc.) */
    if (!sw || cur_mission() != 750 || !rando_cur.active || !rando_cur.opt[F_DEVICES])
        return;
    rd_frz_dbg[4] = 2;   /* (2: no skater / HUD object) */
    u8 *pl = game_object(0x2c);
    rando_init(rando_cur.seed, F_DEVICES, 0);
    u32 blue = 1 + below(16);
    rando_init(rando_cur.seed, F_DEVICES, 1);
    u32 red = 1 + below(16);
    u32 frz_beaten, n;
    u32 blue_done = ((const u32 *)(SAVE_STATE + 0x6a14))[107 >> 5] >> (107 & 31) & 1;   /* (+0x358: condition 10 [0, 0], every blue one done) */
    u32 red_on = ((const u32 *)(SAVE_STATE + 0x18))[53 >> 5] >> (53 & 31) & 1;   /* (bank 1 +0x1a9: the red phase (its timer, 388/15); a chapter flag, kept
                                                                                  * over 0750's re-read between the phases, RS7) */
    if (rd_frz_blue < blue && !blue_done && !red_on) {
        frz_beaten = ++rd_frz_blue, n = blue;
    } else {
        if (rd_frz_red < red)
            rd_frz_red++;
        frz_beaten = rd_frz_red, n = red;
    }
    rd_frz_dbg[2] = frz_beaten;
    rd_frz_dbg[3] = n;
    u8 *who = pl ? game_object((int)*(u32 *)(pl + 0xc98)) : 0;
    if (!who)
        return;
    u32 id = *(u32 *)(who + 0x23c);
    u8 *hud = game_object((int)id);
    if (hud && id >= 0x115e && id <= 0x1162) {
        rd_frz_dbg[4] = 3;   /* (3: the popup called) */
        ((hud_count_t)0x108280)(hud, 1, frz_beaten, n, 0);
    }
}
