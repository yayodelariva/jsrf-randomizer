/* The lines on screen: every build's, the debug builds'. A part of rando.c, which includes them all in order (one unit). */

typedef u32 (__attribute__((thiscall)) *tank_count_t)(void *save);

/* the lines every build may show: the Noise Tank counter (a QOL setting; debug builds only until 2026-12-16) and the answer to
 * the STATE.TXT buttons. 1 = something was drawn */
#define TANK_HUD_ON (rd_tank_goal && rando_cur.opt[F_TANKHUD])   /* (also rando_frame's early return) */
static int rando_user_lines(void)
{
    char line[96];
    int n = 0;
    if (rd_state_msg) {
        rd_state_msg--;
        char sv[32] = "STATE.TXT saved (STATE0.TXT)";
        sv[22] = (char)('0' + (rd_state_k + 8) % 9 + 1);
        text(40, 184, 0x60ff60, sv);
        n = 1;
    }
    if (TANK_HUD_ON && !rd_mark_show && game_object(0xc)) {   /* (user: the live count, condition 31's own, against the seed's goal) */
        char *o = put_num(put(line, "TANKS "), (int)((tank_count_t)0x3a5c0)((void *)0x1effb0));
        put_num(put(o, " / "), (int)rd_tank_goal);
        text(40, 280, 0xffff60, line);
        n = 1;
    }
    return n;
}

static void rando_debug_lines(void)
{
    char line[96];
    if (rd_marks_on && !rd_mark_show && game_object(0xc))   /* (the position marks: the last 5, newest at the bottom; not under the full list, user) */
        for (int k = rd_mark_n > 5 ? rd_mark_n - 5 : 0, r = 0; k < rd_mark_n; k++, r++) {
            char *o = put(line, "M");
            o = put_num(o, k + 1);
            *o++ = ' ';
            o = put_num(o, rd_marks[k].m);
            for (int c = 0; c < 4; c++) {
                *o++ = ' ';
                o = put_num(o, (&rd_marks[k].x)[c]);
            }
            if (rd_marks[k].drone) {
                int pt, dn = drone_of(k, &pt);
                o = put_num(put(o, " D"), dn + 1);
                *o++ = '.';
                o = put_num(o, pt);
            }
            if (rd_marks[k].trace) {
                int pt, tn = trace_of(k, &pt);
                o = put_num(put(o, " T"), tn + 1);
                *o++ = '.';
                o = put_num(o, pt);
            }
            if (rd_marks[k].fire) {   /* (" F<node>", its points " F<node>.<point>") */
                int pt, fn = fire_of(k, &pt);
                o = put_num(put(o, " F"), fn + 1);
                if (pt) {
                    *o++ = '.';
                    o = put_num(o, pt);
                }
            }
            text(40, 312.0f + 16.0f * (float)(r + (rd_mark_n < 5 ? 5 - rd_mark_n : 0)), 0x80ff80, line);
        }
    if (rd_chapter_test && rd_gw_dbg[3] != 0xFFFFFFFFu && game_object(0xc)) {   /* (the round: "GW you <n> cpu <n> t <s> [WIN / LOSE]"; test builds only: user 2026-11-19, the release debug shows none) */
        char *o = put_num(put(line, "GW you "), (int)rd_gw_dbg[0]);
        o = put_num(put(o, "  cpu "), (int)rd_gw_dbg[1]);
        o = put_num(put(o, "  t "), (int)rd_gw_dbg[2]);
        o = put_num(put(o, "  f "), (int)rd_gw_dbg[4]);
        o = put_num(put(o, "  a "), (int)rd_gw_dbg[5]);
        o = put_num(put(o, "  s "), (int)rd_gw_dbg[6]);
        o = put_num(put(o, "  e "), (int)gw_stage);
        o = put_num(put(o, "  m "), (int)cur_mission());
        for (u32 k = 0; k < rd_gw.n && k < 3; k++)
            if (rd_gw.f[k].m == cur_mission())
                o = put_num(put(o, " map "), (int)rd_gw.f[k].map);   /* (2700 Showa, 2710 Raden, 2720 Tsuzura) */
        put(o, rd_gw_dbg[3] == 1 ? "  WIN" : rd_gw_dbg[3] == 2 ? "  LOSE" : "");
        text(40, 264, 0xffff60, line);
        {   /* (GW14: the VS scoreboard's element (HUD object 0x1163 +0x134, fn_10c2b0): "SB <id> st <+0x46c> k <+0x470> l <+0x478>
             * n <+0x47c> hm <the HUD's mask +8, hex high bits> p <panel kinds +0x144> <sprites +0x130 set>") */
            u8 *h = game_object(0x1163), *e = gw_sb();   /* (GW18: released = id 0, no element) */
            char *q = put_num(put(line, gw_sb_off ? "SB off " : "SB "), h ? (int)*(u32 *)(h + 0x134) : -1);
            if (e) {
                q = put_num(put(q, " st "), (int)*(u32 *)(e + 0x46c));
                q = put_num(put(q, " k "), (int)*(u32 *)(e + 0x470));
                q = put_num(put(q, " l "), (int)*(u32 *)(e + 0x478));
                q = put_num(put(q, " n "), (int)*(u32 *)(e + 0x47c));
                q = put(q, " p");
                for (int i = 0; i < 4; i++) {   /* (GW15: kind, then the sprite +0x130 and the portrait +0x134: + set, - not) */
                    q = put_num(put(q, " "), (int)*(u32 *)(e + 0x144 + 0x104 * i));
                    q = put(q, *(u32 *)(e + 0x130 + 0x104 * i) ? "+" : "-");
                    q = put(q, *(u32 *)(e + 0x134 + 0x104 * i) ? "+" : "-");
                }
            }
            q = put_num(put(q, " gc "), (int)rd_gw_count);
            text(40, 248, 0xffff60, line);
        }
    }
    u8 *pl = game_object(0x2c);
    if (rd_marks_on && rd_fire_marks && !rd_mark_show && pl && game_object(0xc)) {
        /* (Fire marks, user: the Fire's hops (vanilla 0872: node to its first point 80-89, point to point 85-123, up to
         * ~24 higher) need the spacing seen: the horizontal distance and the height from the mission's last Fire mark) */
        int k = rd_mark_n - 1;
        while (k >= 0 && (!rd_marks[k].fire || rd_marks[k].m != (u16)cur_mission()))
            k--;
        if (k >= 0) {
            float *v = (float *)(pl + 0xca4), dx = v[0] - rd_marks[k].x, dz = v[2] - rd_marks[k].z;
            int dist = (int)rd_sqrt(dx * dx + dz * dz);
            char *o = put_num(put(line, "F next: "), dist);
            o = put_num(put(o, "  dy "), (int)(v[1] - rd_marks[k].y));
            text(40, 296, dist > FIRE_HOP ? 0xff4040 : 0xffa040, line);   /* (red: too far a hop) */
        }
    }
    if (rd_soul_test && rd_soul_shown && rando_cur.active) {   /* (test: the souls after Back + D-pad) */
        rd_soul_shown--;
        char *o = put(line, "SOULS ");
        o = put_num(o, (int)soul_count(0xf8));
        o = put(o, "  (story gate count ");
        o = put_num(o, (int)soul_count(0x118));
        put(o, ")");
        text(40, 408, 0x60ffff, line);
    }
    if (rd_bb_diag) {   /* BB calls stage(+0x1d4) chunk gate(1 active 2 option 4 variants) sites header-word ok opened bytes */
        char *o = put(line, "BB ");
        for (int i = 0; i < 9; i++) {
            o = i == 1 || i == 5 ? put_hex8(o, rd_bb_dbg[i]) : put_num(o, (int)rd_bb_dbg[i]);
            *o++ = ' ';
        }
        *o = 0;
        text(40, 376, 0x60ffff, line);
    }
    if (rd_fire_seen) {
        rd_fire_seen--;
        char *o = put(line, "FIRE ");
        for (int i = 0; i < 3; i++) {
            o = put_num(o, rd_fire_v[i]);
            *o++ = ' ';
        }
        o = put_num(put(o, "st "), rd_fire_v[3]);
        o = put_num(put(o, " i "), rd_fire_v[4]);
        o = put_num(put(o, " t "), rd_fire_v[5]);
        put_num(put(o, " f "), rd_fire_v[6]);
        text(40, 376, 0x60ffff, line);
    }
    if (rd_debug) {   /* (the free memory: every frame, Now Loading's too) */
        rd_mem_line(line);
        text(40, 392, 0x60ffff, line);
        extern u32 rd_rate, rd_rate_low;
        char *f = put_num(put(line, "FPS "), rd_rate);
        f = put_num(put(f, " low "), rd_rate_low == 0xFFFFFFFFu ? 0 : rd_rate_low);
        if (rd_fire_test || fire_now != 0xFFFFFFFFu) {   /* (FC1: the fire's colour, last spawn; grey = the grey flipbook found) */
            f = put_hex8(put(f, " fire "), fire_now);
            put(f, fire_grey_tex ? " grey" : " -");
        }
        text(40, 408, 0x60ffff, line);
        if (rd_drone_lab) {   /* (DL1: the drone lab's lines where the flame lab's are) */
            char l2[96];
            drone_lab_lines(line, l2);
            text(40, 232, 0xffa040, line);
            text(40, 216, 0xffa040, l2);
        } else if (rd_fb_bench) {   /* (the fight bench: the same rows) */
            char l2[96];
            fight_bench_lines(line, l2);
            text(40, 232, 0xffa040, line);
            if (l2[0])
                text(40, 216, 0xffa040, l2);
            akumu_line(l2);
            if (l2[0])
                text(40, 200, 0xffa040, l2);
        }
        if (rd_boss_bench && rd_bs_n) {   /* (the boss bench, BS1: its line, and the AK line for Akumu) */
            char l2[96];
            boss_bench_line(l2);
            text(40, 184, 0xffa040, l2);
            if (!rd_fb_bench) {
                akumu_line(l2);
                if (l2[0])
                    text(40, 168, 0xffa040, l2);
            }
        }
        if (rd_flame_lab) {
            flame_lab_line(line);
            text(40, 232, 0xffa040, line);
            flame_lab_line2(line);   /* (FL3: the ground fire's knobs, one line above) */
            text(40, 216, 0xffa040, line);   /* (FL2b: above the mark list, 312-376, which hid it at 360; user) */
        }
    }
    if (rd_debug && rd_log_n) {
        char *o = line;
        rd_log_line(line, 6);
        text(40, 456, 0xffff60, line);
        if (rd_tech_jet) {   /* (better Jet Tech's lookup: mission, threshold, found p q r x, id, x+0x104c, r+0xfa8, done) */
            o = put(line, "T ");
            for (int i = 0; i < 6; i++) {
                o = i == 2 || i == 3 ? put_hex8(o, rd_tech_dbg[i]) : put_num(o, (int)rd_tech_dbg[i]);
                *o++ = ' ';
            }
            *o++ = rd_tech_done ? 'D' : '-';
            *o = 0;
            text(40, 424, 0xffff60, line);
        }
        if (rando_cur.active) {
            rd_seed_line(line);
            text(40, 440, 0xffff60, line);
        }
        u8 *g = GAME_PTR, *pl = game_object(0xc);   /* (the stop fields are the skater body's: game object [player + 0x8d4]) */
        if (pl)
            pl = game_object((int)*(u32 *)(pl + 0x8d4));
        if (rd_menu_dbg && g) {
            o = put(line, "MENU ");
            o = put_hex8(o, *(u32 *)(g + 0x7868 + 4 * 0x1b3));
            if (pl) {
                o = put(o, " stop ");
                o = put_num(o, *(int *)(pl + 0x2c4));
                o = put(o, " set ");
                o = put_num(o, *(int *)(pl + 0x458));
            }
            text(40, 408, 0x60ffff, line);
        }
        /* (the FRZ devices' "FD ..." line (RS3b-RS7, y 344): removed, user 2026-11-26) */
        u8 *snd = game_object(5);   /* (music, user IG55: the Sewage setlist not shuffled: the BGM playing
                                     * (sound object +0x9c), side B (+0x108), the Sewage slot rd_music[16]) */
        if (snd && !rd_tech_jet) {
            o = put(line, "BGM ");
            o = put_num(o, *(int *)(snd + 0x9c));
            o = put(o, *(u32 *)(snd + 0x108) ? " B  sew " : " A  sew ");
            o = put_num(o, rd_music[16]);
            if (rando_cur.active && rando_cur.opt[F_XMUSIC]) {   /* (Expanded music: how many of its setlists are installed) */
                o = put(o, "  xm ");
                o = put_num(o, xmus_count());
            }
            if ((rando_cur.active && rando_cur.opt[F_SKY]) || rd_sky_force >= 0) {   /* (Skyboxes, the last stage load: "SKY <stage> < <the stage its sky
                                                               * came from>", short names (user, 2026-11-11); after the BGM line, y 424:
                                                               * IG105 drew it on its own line over this one) */
                o = put(put(put(o, "  SKY "), sky_short(rd_sky_dbg[0])), " < ");
                o = put(o, sky_short(rd_sky_dbg[1]));
                if (rd_sky_dbg[2] != rd_sky_dbg[1] || rd_sky_dbg[3] != rd_sky_dbg[1]) {   /* (Random: " / <atlas 21's> / <atlas 22's>") */
                    o = put(put(o, " / "), sky_short(rd_sky_dbg[2]));
                    o = put(put(o, " / "), sky_short(rd_sky_dbg[3]));
                }
                if (rd_sky_noalpha)
                    o = put(o, " -a");
                if (rd_sky_force >= 0)
                    o = put_num(put(o, " #"), rd_sky_force + 1);
                if (rd_sky_err)
                    o = put_num(put(o, " ERR "), (int)rd_sky_err);
                if (rd_sky_parts != 15)
                    o = put_num(put(o, " parts "), (int)rd_sky_parts);
            }
            if (rando_cur.active && rando_cur.opt[F_PARTICLES])   /* (Particles: "PT <emitters recoloured now>/<fresh copies seen>") */
                o = put_num(put(put_num(put(o, "  PT "), (int)rd_pt_dbg[0]), "/"), (int)rd_pt_dbg[1]);
            {
                extern u32 rd_zdenied;
                if (rd_zdenied)   /* (foreign cache files: "ZC <Z: tries refused>", rando_zcache) */
                    o = put_num(put(o, "  ZC "), (int)rd_zdenied);
            }
            if (rd_door_dbg != 0xFFFFFFFFu)   /* (Level exits: "EX <door>><partner>", the last shuffled door taken; exitshuffle / spoiler indices) */
                o = put_num(put(put_num(put(o, "  EX "), (int)(rd_door_dbg >> 8)), ">"), (int)(rd_door_dbg & 0xFF));
            if (unrail_dbg)   /* (off-the-rail presses given at doors: rando_action) */
                o = put_num(put(o, "  UR "), (int)unrail_dbg);
            if (rd_stops_dbg[0] != 0xFFFFFFFFu)   /* (Main goals, the Graffiti Stops: "ST sprayed/total") */
                o = put_num(put(put_num(put(o, "  ST "), (int)rd_stops_dbg[0]), "/"), (int)rd_stops_dbg[1]);
            if (rd_flag_tour_dbg)   /* (a rival's flag tour, rando_flag_count: rival 1's flag 1-5 (6 = the way back, HB1) / step / way-backs taken off the loop) */
                o = put_num(put(put_num(put(put_num(put(o, "  TOUR "), (int)(rd_flag_tour_dbg >> 8 & 0xFF) + 1), "/"),
                                        (int)(rd_flag_tour_dbg & 0xFF)), " B"), (int)(rd_flag_tour_dbg >> 16 & 0x7F));
            if (rd_sky_cycle)
                sky_cycle_text(o);
            text(40, 424, 0xffff60, line);
        }
    }
}
