/* Every frame (rando_frame). A part of rando.c, which includes them all in order (one unit). */

void rando_frame(void)
{
    if (!(GAME_PTR && *(u32 *)(GAME_PTR + 0x40)))
        rd_frame_no++;   /* (the Hikage flag tour's timers, rando_flag_count; not while paused: the AI doesn't run, HT2) */
    rando_particles();   /* (Particles: every frame, any build) */
    if (rd_debug && *(u32 *)0x27dcdc != (u32)(unsigned long)rando_crash_filter)   /* (the crash log, debug builds) */
        *(u32 *)0x27dcdc = (u32)(unsigned long)rando_crash_filter;
    if (rd_debug) {
        rd_wd_frame();   /* (the freeze watchdog, debug builds) */
        if (rd_state_req == 2)
            tg_flush(0);   /* (with STATE.TXT) */
        rd_state_frame();   /* (STATE.TXT, LT + RT + D-pad Down + B) */
        tg_frame_poll();   /* (TRIGGER.TXT) */
    }
    if (rd_flame_lab)
        flame_lab_frame();
    if (rd_drone_lab)
        drone_lab_frame();
    if (rd_fb_bench)
        fight_bench_frame();
    stops_frame();   /* (Main goals: the Graffiti Stops) */
    gw_frame();   /* (Clutch's Graffiti Wars round: time-up -> win / lose) */
    u32 *frz = frz_paused_timer();   /* (the FRZ timer over the pause screen, every build: user 2026-11-11) */
    u32 igt = igt_style();   /* (the IGT Timer, v0.8) */
    if (!rd_debug && !frz && !igt && !TANK_HUD_ON)   /* (GW23+: the pixel "YOU / CPU" line gone, the VS scoreboard draws, user 2026-11-16) */
        return;
    if (rd_debug) {
        mem_poll();
        fps_poll();
        if (DBG_SHOWN)
            rd_disc_text();
    }
    u8 *dev = DEVICE;
    if (!dev)
        return;
    u32 fov = *(u32 *)(dev + 0x48);
    float n = *(float *)(dev + 0x40), f = *(float *)(dev + 0x44);
    int fix = !(n < 1.1f);
    u32 zfunc = *(u32 *)0x19e1c4;   /* (the depth test's function, as last set: device +0x134) */
    if (fix) {
        ((d_proj_t)VT(dev, 0x7c))(dev, rd_proj_fov, rd_proj_near, rd_proj_far);
        ((d_on_t)VT(dev, 0x134))(dev, 0x207);   /* (always: the model's depth can't hide our text) */
    } else {
        rd_proj_fov = fov;
        rd_proj_near = n;
        rd_proj_far = f;
    }
    u8 *t = game_object(TEXT_OBJ);
    if (frz && t && rd_frz_font) {   /* (FT3: off, the game's own timer draws paused: rando_timer_pause) ("TIME m:ss" top centre in the game's font over the pause screen, user 2026-11-16: not the pixel one; FT1a / b,
                       * the HUD's own timer element (HUD 0x1163 +0x124 / +0x128, vtable 0x1d23f0) unhidden / drawn by us,
                       * showed nothing while paused) */
        char line[16];
        u32 sec = (*frz + 59) / 60;
        char *o = put(line, "TIME ");
        o = put_num(o, (int)(sec / 60));
        *o++ = ':';
        *o++ = (char)('0' + sec % 60 / 10);
        *o++ = (char)('0' + sec % 10);
        *o = 0;
        float w = 22.0f * (float)(o - line);   /* (~22 px a 1-byte glyph at scale 1.6; the panel's ~8 px at 0.6) */
        box(320.0f - w / 2 - 12.0f, 18.0f, w + 24.0f, 50.0f, 0x73000000u);   /* (looks as before: 0xA0 on the old 72 % texel) */
        DRAW_TEXT(320.0f - w / 2, 24.0f, 1.1f, 0xFFFFFFFFu, 1.6f, 1.6f, line);
        if (!DBG_SHOWN)
            ((msg_t)(*(u32 **)t)[3])(t, 0);
    }
    if (igt && t) {
        igt_text(igt);
        if (!DBG_SHOWN && !(frz && rd_frz_font))   /* (debug builds flush below, with the debug lines) */
            ((msg_t)(*(u32 **)t)[3])(t, 0);
    }
    int lines = t ? rando_user_lines() : 0;
    if (!DBG_SHOWN) {
        if (lines)
            ((msg_t)(*(u32 **)t)[3])(t, 0);
        if (rd_cap && t) {   /* (STATE.TXT: the debug lines' text, not drawn) */
            rd_mute = 1;
            rando_debug_lines();
            rd_mute = 0;
        }
    } else if (!t) {
        rd_loading_text();   /* (no game text now: our own pixel font) */
    } else {
        rando_debug_lines();
        ((msg_t)(*(u32 **)t)[3])(t, 0);
        if (rd_marks_on && rd_mark_show && rd_mark_n && game_object(0xc))
            rd_marks_list();
    }
    if (rd_debug && rd_label_always && rd_pixel_begin()) {   /* (user: on at once and never gone: not the game's text, which has its own life on the title) */
        rd_strip_text(46.0f, 36.0f, rd_label);
        rd_seed_label();
        rd_pixel_end();
    }
    if (fix) {
        ((d_on_t)VT(dev, 0x134))(dev, zfunc);
        ((d_proj_t)VT(dev, 0x7c))(dev, fov, n, f);
    }
}
