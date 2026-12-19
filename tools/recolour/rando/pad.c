/* The pad hook. A part of rando.c, which includes them all in order (one unit). */

static u32 rd_state_req, rd_state_msg;   /* (STATE.TXT: 1 = capture the next frame's debug text, 2 = capturing; see rd_state_write) */

void rando_pad(void)
{
    qol_cutscenes();
    frz_pause_timer();
    gw_talk();
    if (rd_stage_tour && (PAD_COPY[0] & P_RT) && (PAD_PRESSED & P_BACK))
        stage_tour();
    if (rd_kill && (!rando_cur.active || rando_cur.opt[F_EXITMENU]) && (PAD_COPY[0] & P_LT) && (PAD_PRESSED & P_BACK)) {
        u8 *k = game_object(0x2c);
        if (k) {
            *(u32 *)(k + 0xe50) = 0x16;
            *(u32 *)(k + 0xf98) = 0;
        }
    }
    if (!rando_panel.seed)
        new_seed();
    /* presses = our own edges of the held word (the game's 'pressed' needs its per-pad
     * history, which isn't touched: RANDO_IG1 cleared it, so a held Y read as a new press
     * the next frame and closed the panel) */
    u32 held = PAD_HELD, pressed = held & ~pn_prev;
    pn_prev = held;
    int title = on_title();
    fight_cans(title);
    debug_frame(held, pressed, title);
    if (rd_debug && !pn_open && !rd_state_req && (held & P_LT) && (held & P_RT) && (held & P_DOWN) && (pressed & P_B))
        rd_state_req = 1;   /* (STATE.TXT, every debug build: a snapshot for soft-locks, user 2026-12-02) */
    if (rd_crash_test && !title && !pn_open && (held & P_LT) && (held & P_RT) && (held & P_DOWN) && (pressed & P_X)) {
        rd_crash_test = *(volatile u32 *)(unsigned long)rd_crash_test_at;
    }
    if (rd_crash_test && !title && !pn_open && (held & P_LT) && (held & P_RT) && (held & P_DOWN) && (pressed & P_A))
        ((void (__attribute__((stdcall)) *)(u32))0x145ca6)(8000);   /* (the stall test, DL2: 8 s without a frame, then on: STALL.TXT,
                                                                      * FREEZE.TXT as before) */
    if (rd_crash_test && !title && !pn_open && (held & P_LT) && (held & P_RT) && (held & P_DOWN) && (pressed & P_Y))   /* (+ D-pad Down since 2026-12-02: user hit LT + RT + Y in a
                                                                                        * fight (0241) and took the test hang for a crash) */
        for (volatile u32 spin = 0; ; spin++)   /* (the freeze watchdog's test: hang here; FREEZE.TXT after 10 s) */
            ;
    if (rd_flame_lab && !title && !pn_open)
        flame_lab_pad(held, pressed);
    if (rd_drone_lab && !title && !pn_open)
        drone_lab_pad(held, pressed);
    if (rd_fb_bench && !rd_drone_lab && !title && !pn_open)
        fight_bench_pad(held, pressed);
    if (rd_boss_bench && rd_bs_n && !title && !pn_open)
        boss_bench_pad(held, pressed);
    if (rd_sky_cycle && !title && !pn_open && (held & P_LT)) {   /* (test: sky_cycle, LT + D-pad (user, IG106: Back + D-pad did
                                                                  * nothing, the readout never changed)) */
        if (pressed & P_RIGHT) sky_cycle(1, 1);
        if (pressed & P_LEFT) sky_cycle(1, -1);
        if (pressed & P_UP) sky_cycle(0, 1);
        if (pressed & P_DOWN) sky_cycle(0, -1);
        if (pressed & P_Y)   /* (the reload cycler: the next whole sky (model, backdrop, _t.bin, atlases), the mission reloaded) */
            sky_reload();
    }
    if (rd_gw_cycle && !title && !pn_open && rando_cur.active && (held & P_LT) && (pressed & (P_LEFT | P_RIGHT)))
        gw_cycle(pressed & P_RIGHT ? 1 : -1);
    if (rd_soul_test && !title && !pn_open && rando_cur.active && (held & P_BACK)) {
        if (pressed & P_UP) souls_adjust(1);
        if (pressed & P_DOWN) souls_adjust(-1);
        if (pressed & P_RIGHT) souls_adjust(10);
        if (pressed & P_LEFT) souls_adjust(-10);
    }
    if (!pn_open && !pn_wait) {
        if (!title || !(pressed & P_Y))
            return;
        pn_open = 1;
        pn_row = pn_edit = pn_code = 0;
        pressed = 0;   /* (the Y that opened it doesn't close it) */
    }
    pn_pressed = pressed;
    pn_held = held;
    for (int i = 0; i < 16; i++)
        PAD_COPY[i] = 0;
    /* the title menus read every pad's record, not the copy (user, IG21: up / down and A moved
     * the menu behind the panel too): clear their buttons (+0 now, +4 held, +8 pressed, +0xc
     * released), sticks and triggers (+0x14-0x34). Not +0x10: the poll's "armed" mask (a button
     * counts only after it was let go; fn_659c0 0x65ae6), cleared it left every button dead (IG22) */
    for (int k = 0; k < 4; k++)
        for (int i = 0; i < 14; i++)
            if (i != 4)
                PADS[16 * k + i] = 0;
    if (pn_wait) {   /* closed: swallow until released */
        if (!(pn_held & 0xFFFF))
            pn_wait = 0;
        return;
    }
    if (!title) { pn_open = 0; return; }
    u32 p = pn_pressed, d = pn_nav();
    if (pn_edit) {   /* the seed's digits */
        if (d & P_LEFT) pn_digit = (pn_digit + 7) % 8;
        if (d & P_RIGHT) pn_digit = (pn_digit + 1) % 8;
        int sh = (7 - pn_digit) * 4;
        u32 v = rando_panel.seed >> sh & 15;
        if (d & P_UP) v = (v + 1) & 15;
        if (d & P_DOWN) v = (v + 15) & 15;
        rando_panel.seed = (rando_panel.seed & ~(15u << sh)) | v << sh;
        if (p & (P_A | P_B)) pn_edit = 0;
        return;
    }
    if (pn_code) {   /* the code page: White / Black / B back to the settings */
        if (p & (PN_CODE_BTN | P_B)) pn_code = 0;
        return;
    }
    if (p & PN_CODE_BTN) {
        pn_code = 1;
        return;
    }
    if (p & (P_Y | P_B)) {
        pn_open = 0;
        pn_wait = 1;
        return;
    }
    if (p & (P_LT | P_RT)) {   /* (the pages; the Seed row each time) */
        pn_page = (pn_page + (p & P_RT ? 1 : PN_SHOWN - 1)) % PN_SHOWN;
        pn_row = pn_top = 0;
        return;
    }
    if (d & P_UP) pn_row = (pn_row + PN_ALL - 1) % PN_ALL;
    if (d & P_DOWN) pn_row = (pn_row + 1) % PN_ALL;
    if (pn_row == 0) {
        if (p & P_A) { pn_edit = 1; pn_digit = 0; }
        if (p & P_X) new_seed();
    } else if (pn_row == PN_DEFAULTS) {
        if (p & P_A)
            for (int f = 0; f < F_COUNT; f++)
                rando_panel.opt[f] = opt_default[f];
    } else if (pn_rows[pn_row - 1] == PN_R_CHAPTER) {
        if (d & P_LEFT) rd_start_ch = (u8)(rd_start_ch > 1 ? rd_start_ch - 1 : 9);
        if (d & P_RIGHT || p & P_A) rd_start_ch = (u8)(rd_start_ch < 9 ? rd_start_ch + 1 : 1);
    } else if (pn_rows[pn_row - 1] >= PN_R_TOGGLE) {
        u32 *v = pn_toggles[pn_rows[pn_row - 1] - PN_R_TOGGLE].v;
        if (d & (P_LEFT | P_RIGHT) || p & P_A) *v = !*v;
    } else if (pn_rows[pn_row - 1] == PN_R_GLYPHS) {
        if (d & P_LEFT) pn_glyph_n = pn_glyph_n >= 5 ? pn_glyph_n - 5 : 400;
        if (d & P_RIGHT || p & P_A) pn_glyph_n = pn_glyph_n < 400 ? pn_glyph_n + 5 : 0;
        if (p & P_X) pn_glyph_n = 0;

    } else {
        int f = pn_rows[pn_row - 1];
        if (d & P_LEFT) rando_panel.opt[f] = (u8)((rando_panel.opt[f] + OPT_N(f) - 1) % OPT_N(f));
        if (d & (P_RIGHT)) rando_panel.opt[f] = (u8)((rando_panel.opt[f] + 1) % OPT_N(f));
        if (p & P_A) rando_panel.opt[f] = (u8)((rando_panel.opt[f] + 1) % OPT_N(f));
    }
}
