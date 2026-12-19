/* The panel. A part of rando.c, which includes them all in order (one unit). */

/* the panel's text, counted (the Glyph test row: characters but spaces) */
static void ptext(float x, float y, u32 rgb, const char *s)
{
    for (const char *c = s; *c; c++)
        if (*c != ' ')
            pn_glyphs++;
    text(x, y, rgb, s);
}

/* spec "no_kibo" (rd_kibo_row 0; user 2026-12-10: v0.8 without the helicopter fight): the Kibo Helicopters row off the
 * Enemy page, its value 0 (the settings code keeps its digit), mission_kibo idle; rd_kibo_row: by rd_kibo */
static void kibo_row_hide(void)
{
    if (rd_kibo_row)
        return;
    rando_panel.opt[F_KIBO] = 0;
    if (pn_page_n[2] != sizeof pn_p0)
        return;
    int j = 0;
    for (int i = 0; i < (int)sizeof pn_p0; i++)
        if (pn_p0[i] != F_KIBO)
            pn_p0[j++] = pn_p0[i];
    pn_page_n[2] = (u8)j;
}

/* large text, one character per fixed cell: the game's font is proportional and its 1s run together (user, 2026-12-14) */
static void cells(float x, float y, u32 rgb, const char *s)
{
    char c[2] = { 0, 0 };
    for (; *s; s++, x += 18.0f) {
        c[0] = *s;
        if (*s != ' ')
            DRAW_TEXT(x, y, 1.1f, 0xFF000000u | rgb, 0.9f, 0.9f, c);
    }
}

/* the code page (White / Black in the panel): the seed, then the settings code, a line per page, dashes every 3 digits */
static void draw_code(void)
{
    char line[40];
    text(60, 82, 0xe0e0e0, "Seed");
    put_hex8(line, rando_panel.seed);
    cells(260, 76, SEL, line);
    for (int pg = 0; pg < PN_PAGES - 1; pg++) {   /* (the pages but Debugging Settings: pn_feat's order) */
        float y = 124.0f + 36.0f * (float)pg;
        char *o = line;
        for (int i = 0; i < pn_page_n[pg]; i++) {
            if (i && i % PN_CODE_GROUP == 0)
                *o++ = '-';
            *o++ = (char)('0' + rando_panel.opt[pn_pages[pg][i]]);
        }
        *o = 0;
        text(60, y + 6, 0xe0e0e0, pn_page_name[pg]);
        cells(260, y, SEL, line);
    }
    text(60, 100.0f + 24.0f * (PN_ROWS + 1) + 8, 0x909090, "White or B back");
}

void rando_draw(void)
{
    char line[96];
    tech_check();
    if (!rd_label_always && !game_object(0xc) && on_title())   /* (the menus; not the cutscenes: user, IG23) */
        DRAW_TEXT(46.0f, 36.0f, 1.1f, 0xFFFFFFFFu, 1.0f, 1.0f, rd_label);
    if (!on_title())
        return;
    kibo_row_hide();
    if (!pn_open) {
        char *o = put(line, "Y: Randomizer  seed ");
        put_hex8(o, rando_panel.seed);
        ptext(60, DBG_SHOWN ? 376 : 400, SEL, line);   /* (debug builds: above MEM / FPS, 392 / 408, user 2026-11-08; else 400, IG53) */
        return;
    }
    box(32.0f, 60.0f, 584.0f, 292.0f, PN_BACKDROP);
    if (pn_code) {
        draw_code();
        return;
    }
    pn_glyphs_last = pn_glyphs;
    pn_glyphs = 0;
    {   /* the page (the settings code left here for the code page, White / Black: user, 2026-12-14) */
        char *o = put(line, "< ");
        o = put(o, pn_page_name[pn_page]);
        o = put(o, " >");
        ptext(60, 84, 0xc8c8c8, line);
    }
    /* (a window of PN_ROWS rows: the renderer's glyph budget, shared with the title menu) */
    if (pn_row < pn_top) pn_top = pn_row;
    if (pn_row >= pn_top + PN_ROWS) pn_top = pn_row - PN_ROWS + 1;
    for (int i = 0; i < PN_ROWS && pn_top + i < PN_ALL; i++) {
        int row = pn_top + i;
        u32 c = row == pn_row ? SEL : 0xe0e0e0;
        float y = 100.0f + 24.0f * i;
        if (row == 0) {
            ptext(60, y, c, "Seed");
            put_hex8(line, rando_panel.seed);
            ptext(260, y, c, line);
            if (pn_edit) {
                char *o = line;
                for (int k = 0; k < 8; k++)
                    *o++ = k == pn_digit ? '^' : ' ';
                *o = 0;
                ptext(260, y + 12, SEL, line);
            }
        } else if (row == PN_DEFAULTS) {
            ptext(60, y, c, "Defaults");
        } else if (pn_rows[row - 1] == PN_R_CHAPTER) {
            ptext(60, y, c, "Start chapter");
            line[0] = (char)('0' + rd_start_ch); line[1] = 0;
            ptext(260, y, c, line);
        } else if (pn_rows[row - 1] >= PN_R_TOGGLE) {
            ptext(60, y, c, pn_toggles[pn_rows[row - 1] - PN_R_TOGGLE].row);
            ptext(260, y, c, *pn_toggles[pn_rows[row - 1] - PN_R_TOGGLE].v ? "On" : "Off");
        } else if (pn_rows[row - 1] == PN_R_GLYPHS) {
            ptext(60, y, c, "Glyph test");
            char *o = put_num(line, pn_glyph_n);
            o = put(o, "  panel ");
            put_num(o, pn_glyphs_last);
            ptext(260, y, c, line);

        } else {
            int f = pn_rows[row - 1];
            ptext(60, y, c, opt_rows[f]);
            ptext(260, y, c, opt_names[f][rando_panel.opt[f]]);
        }
    }
    if (pn_top > 0)
        ptext(40, 100, 0x909090, "^");
    if (pn_top + PN_ROWS < PN_ALL)
        ptext(40, 100.0f + 24.0f * (PN_ROWS - 1), 0x909090, "v");
    int sp = pn_row > 0 && pn_row < PN_DEFAULTS ? pn_rows[pn_row - 1] : 0;
    ptext(60, 100.0f + 24.0f * PN_ROWS + 8, 0xc8c8c8, sp == PN_R_CHAPTER ? "New Game at this chapter, earlier ones done"
         : sp >= PN_R_TOGGLE ? pn_toggles[sp - PN_R_TOGGLE].help
         : sp == PN_R_GLYPHS ? "Extra characters drawn: where text vanishes"
         : opt_help[pn_row == 0 ? 0 : pn_row == PN_DEFAULTS ? F_COUNT + 1 : pn_rows[pn_row - 1] + 1]);
    ptext(60, 100.0f + 24.0f * (PN_ROWS + 1) + 8, 0x909090,
         pn_edit ? "Left Right digit  Up Down value  A done"
                 : pn_row == 0 ? "A edit  X new seed  LT RT page  White code  B close"
                 : pn_row == PN_DEFAULTS ? "A reset  LT RT page  White code  B close" : "Left Right change  LT RT page  White code  B close");
    for (int k = 0; k < pn_glyph_n; k += 40) {   /* (the glyph test: after the panel, 40 a line; not counted) */
        char *o = line;
        for (int c = k; c < pn_glyph_n && c < k + 40; c++) {
            *o++ = (char)('0' + c % 10);
            if (pn_glyph_sp)
                *o++ = ' ';
        }
        *o = 0;
        text(40, 360.0f + 14.0f * (float)(k / 40), 0xffc040, line);
    }
}
