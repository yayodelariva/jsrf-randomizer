/* Test only: the labs' pads and lines. A part of rando.c, which includes them all in order (one unit). */

/* "FB next [akumu] 6/9 now tank4 x2" (y 232); "tank4 s 120 min 52 avg 58 <50 3 fr 31 mem 2950" (y 216) */
static void fight_bench_lines(char *o, char *o2)
{
    o = put(put(o, "FB "), rd_fb_picks[fb_next].name);
    o = put_num(put(o, " "), fb_next + 1);
    o = put_num(put(o, "/"), (int)rd_fb_n);
    o = put(put(put(o, " ["), fb_vars[fb_var]), "]");
    if (fb_cur >= 0) {
        o = put(put(o, " now "), rd_fb_picks[fb_cur].name);
        o = put(put(put(o, " ["), fb_vars[fb_cur_var]), "]");
        if (air_at[0])   /* (the jets' spots) */
            o = put_num(put(o, " at "), air_at[0]);
        if (air_at[1])
            put_num(put(o, "+"), air_at[1]);
    }
    *o2 = 0;
    if (fb_cur < 0)
        return;
    struct fb_stat *t = &fb_st[fb_cur_var][fb_cur];
    o2 = put(o2, rd_fb_picks[fb_cur].name);
    o2 = put_num(put(o2, " s "), (int)t->secs);
    o2 = put_num(put(o2, " min "), t->secs ? (int)t->min : 0);
    o2 = put_num(put(o2, " avg "), t->secs ? (int)(t->sum / t->secs) : 0);
    o2 = put_num(put(o2, " <50 "), (int)t->under);
    o2 = put_num(put(o2, " fr "), t->frame == 0xFFFFFFFFu ? 0 : (int)t->frame);
    put_num(put(o2, " mem "), t->mem == 0xFFFFFFFFu ? 0 : (int)t->mem);
}

static void flame_lab_frame(void)
{
    extern u32 rd_rate_low;
    fl_frame++;
    if (++fl_sec >= 60) {
        fl_rate = fl_spawned;
        gf_rate = gf_spawned;
        fl_spawned = gf_spawned = fl_sec = 0;
    }
    if (fl_frame - gf_last <= 1800 && fl_m == cur_mission()) {   /* (FL3: the ground knobs at once: each spawn copies the definition) */
        int gp = 0;
        for (int k = FL_GK; k < FL_KNOBS; k++) {
            gp |= fl_want[k] != fl_val[k];
            fl_val[k] = fl_want[k];
        }
        if (gp)
            rd_rate_low = 0xFFFFFFFFu;
        gf_apply();
    }
    int pend = 0;
    for (int k = 0; k < FL_GK; k++)
        pend |= fl_want[k] != fl_val[k];
    if (fl_frame - fl_last < FL_GAP || fl_frame - fl_last > 1800 || fl_m != cur_mission())
        return;
    if (pend) {
        for (int k = 0; k < FL_GK; k++)
            fl_val[k] = fl_want[k];
        rd_rate_low = 0xFFFFFFFFu;
    }
    fl_apply();   /* (every quiet frame: a reloaded effect gets the knobs again) */
}

static void flame_lab_pad(u32 held, u32 pressed)
{
    if (!(held & P_RT))
        return;
    if (pressed & P_UP)
        fl_sel = (u8)((fl_sel + FL_KNOBS - 1) % FL_KNOBS);
    if (pressed & P_DOWN)
        fl_sel = (u8)((fl_sel + 1) % FL_KNOBS);
    if (pressed & P_RIGHT)
        fl_want[fl_sel] = (u8)((fl_want[fl_sel] + 1) % fl_n[fl_sel]);
    if (pressed & P_LEFT)
        fl_want[fl_sel] = (u8)((fl_want[fl_sel] + fl_n[fl_sel] - 1) % fl_n[fl_sel]);
}

/* "FL r 1/2 s0 100 s1 100 l 100 b van fx 30", the picked knob in [ ], "*" = waiting for a quiet moment */
static const char *const fl_v[FL_KNOBS][6] = { { "1/2", "1/4", "1/8", "off" }, { "100", "75", "50", "25", "0" },
                                                { "100", "75", "50", "25", "0" }, { "100", "67", "33" }, { "van", "0" }, { "van", "grn" },
                                                { "1", "1/2", "1/4", "1/8", "off" }, { "100", "75", "50", "25", "0" }, { "100", "50", "25", "x2", "x4", "x8" } };
static char *fl_knobs(char *o, int k0, int k1)
{
    const char *const (*v)[6] = fl_v;
    for (int k = k0; k < k1; k++) {
        *o++ = ' ';
        if (k == fl_sel)
            *o++ = '[';
        o = put(o, fl_name[k]);
        *o++ = ' ';
        o = put(o, v[k][fl_want[k]]);
        if (fl_want[k] != fl_val[k])
            *o++ = '*';
        if (k == fl_sel)
            *o++ = ']';
    }
    return o;
}

/* FL3: "GF [g 1] gs 100 gn 100 fx <0x48 spawns last second> life 48/60 n 25/8" (y 216) */
static void flame_lab_line2(char *o)
{
    o = fl_knobs(put(o, "GF"), FL_GK, FL_KNOBS);
    o = put_num(put(o, " fx "), (int)gf_rate);
    if (gf_n_em <= 0) {
        put(o, gf_n_em < 0 ? " life ?" : " life none");
        return;
    }
    o = put(o, " life ");
    for (int e = 0; e < gf_n_em; e++) {
        if (e)
            *o++ = '/';
        o = put_num(o, gf_life[e]);
    }
    o = put(o, " n ");
    for (int e = 0; e < gf_n_em; e++) {
        u8 *d = fx_def(0x48, e);
        if (e)
            *o++ = '/';
        o = put_num(o, d ? *(int *)(d + 0x24c) : -1);
    }
}

static void flame_lab_line(char *o)
{
    o = put(o, "FL");
    o = fl_knobs(o, 0, FL_GK);
    o = put(o, " fx ");
    o = put_num(o, (int)fl_rate);
    if (fl_n_em < 0) {   /* (FL2c: the data the knobs work on: "life 45/60" = vanilla, "life 30/40" or one emitter = the release's file) */
        put(o, " life ?");
        return;
    }
    o = put(o, " life ");
    for (int e = 0; e < fl_n_em; e++) {
        if (e)
            *o++ = '/';
        o = put_num(o, fl_life[e]);
    }
    if (!fl_n_em) {
        put(o, "none");
        return;
    }
    o = put(o, " k");   /* (FL2d: the live scale key 1 x 10 of each emitter: vanilla 70 / 150, s 0 = 0: the write landed) */
    for (int e = 0; e < fl_n_em; e++) {
        u8 *d = fl_def(e);
        if (e)
            *o++ = '/';
        o = put_num(o, d ? (int)(*(float *)(d + 0x13c + 12) * 10.0f) : -1);
    }
}
