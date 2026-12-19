/* The pause map: exit names, toggles. A part of rando.c, which includes them all in order (one unit). */

/* ---- Where the doors lead (SPOILER.TXT's) ----
 * (The pause menu's spoiler log (X, user 2026-11-30) is gone, user 2026-12-14: "remove the outfit and spoiler menus from
 * the pause menus"; SPOILER.TXT stays.) */
#define SP_NAME 12
#define SP_LBL 14
char rd_lvl_name[64][SP_NAME] = { "x" };
char rd_door_lbl[RD_SLOTS][SP_LBL] = { "x" };
static int cur_ci(void)
{
    u32 ch = cur_mission() / 100;
    for (int i = 0; i < MAP_NCH; i++)
        if (map_ch[i] == ch)
            return i;
    return 0;
}

/* where door s leads in chapter index ci (link: its rando_links): 0xFF = bounces; *lock: 1 gated now, 2 gated (another
 * chapter, or live = 0: SPOILER.TXT, every gate shown as one) */
static u32 sp_dest_in(const struct rando_run *r, u32 ci, const u8 *link, u32 s, int live, int *lock)
{
    u32 q = link[s];
    int other = !live || ci != (u32)cur_ci();
    *lock = 0;
    for (int g = 0; g < RD_STORIES && rd_stories[g].ci != 0xFF; g++) {   /* (the FRZ entrance in Ch7: "> FRZ", locked until Clutch, user FRZ1) */
        const struct rd_story *y = &rd_stories[g];
        u32 vp = y->v < RD_SLOTS ? rd_slots[y->v].vpair : 0xFF;
        if (y->ci != ci || vp >= RD_SLOTS || !story_holds(r, y, link, s))
            continue;
        if (story_any(r, y))   /* (Ch8: the door into Terminal, "> Terminal" as its link says; 0812 once 0x1e1 is on) */
            break;
        *lock = other ? 2 : !gate_sig_ok(y->sig);
        return vp;
    }
    if (q >= RD_SLOTS || !slot_use(q, ci) || rd_slots[q].arr_m[ci] == 0xFFFF)
        return 0xFF;
    for (int g = 0; g < RD_GATES && rd_gates[g].ci != 0xFF; g++)
        if (rd_gates[g].ci == ci && !story_unlocks(r, g) && (rd_gates[g].from == 0xFF || rd_gates[g].from == rd_slots[s].stage)
            && (rd_gates[g].to == 0xFF || rd_gates[g].to == rd_slots[q].stage)) {
            if (other)
                *lock = 2;
            else
                for (u32 j = 0; j < rd_gates[g].n && j < 3; j++)
                    if (!gate_sig_ok(rd_gates[g].sig[j]))
                        *lock = 1;
        }
    if (sewer_gated(ci, q, link))
        *lock = other ? 2 : !gate_sig_ok(SEWER_SIG) ? 1 : *lock;
    return q;
}

/* ---- Pause map exit names on/off (user 2026-12-01: "a toggle to hide/show entrances names from the pause menu 3d map by
 * clicking the right thumbstick") ----
 * [V code] the map's label pass pause_map_player (fn_114790) reads the pause object (game_object(0x1167)) +0x1c4 = the
 * mission's exit-label header (mission object +0x1054: +0 mission type, +4, +8 count, +0xc list (16-byte points);
 * fn_4d460 stores it at 0x78653) and skips the labels when the count is 0 (0x1147df). Other pause code reads the same
 * pointer's +0 / +4 (fn_777a0, fn_78210, fn_113f20, pause_map_flags), so hidden = the pointer swapped to a copy of the
 * header (refreshed every pause frame) with count 0; shown = the mission's own pointer back. The pause object only
 * lives while paused: gameplay never sees the copy. RS click (pad 0x800) toggles; the choice stays for the session. */
#define P_RS 0x800
#define ML_HDR 0x40
static int ml_hide;
static u32 ml_copy[ML_HDR / 4];

/* ---- Pause map souls / tags on/off (user 2026-12-04: "left click shows/hides the graffiti soul dots, white button
 * shows/hides spray dots") ----
 * [V code] the map's draw fn_114a80 calls one helper per icon kind, thiscall on the map page (ebx): pause_map_tags
 * (fn_113d00, the unsprayed tags, call at 0x114c80) and pause_map_souls (fn_113e90, call at 0x114c8e). Both calls point
 * here (recolour.py rando_calls); hidden = the helper not called. LS click (pad 0x400) souls, White (0x80) tags, toggled
 * in rando_map_labels_pause (unused in the pause menu: executable.md "Pad input"); the choice stays for the session. */
#define P_LS 0x400
#define P_WHITE 0x80
static int mt_hide_souls, mt_hide_tags;
typedef void (__attribute__((thiscall)) *map_icons_t)(void *map);

__attribute__((thiscall)) void rando_map_tags(void *map)
{
    if (!mt_hide_tags)
        ((map_icons_t)0x113d00)(map);
}

__attribute__((thiscall)) void rando_map_souls(void *map)
{
    if (!mt_hide_souls)
        ((map_icons_t)0x113e90)(map);
}

/* The pause map's hint rows (PM2, user 2026-12-04: "fit between the LR CHANGE MAP and R ROTATE MAP, find the button
 * graphics in the game to match"; PM3, pauseHints.png: "they work but dont look good, also use the x and y buttons").
 * [V code] the pause's left panel draw fn_1129e0 (thiscall, the panel in ebx), map mode: the R / L keys (SprNorm models
 * 257 / 258) at (7.73, -13.7) / (5.76, -13.7) (fn_1ba9c0 push, fn_1baa60 translate, model vtable +0x14 (anim, frame)
 * draw, fn_1baa50 pop; the keys' animation = the panel's +0x88 (type-2 resource 0x11) at frame +0x8c, a float the
 * update fn_1128c0.. steps by 1), then "CHANGE MAP" fn_3d5d0(48, 150, 1.1, white, 0.6, 0.6); the R stick (256, its
 * animation +0x94 (type 2, 0x2f) / +0x98: unanimated it lies on its side, PM2) at (6.47, -31.2) above "ROTATE MAP" at
 * y 322. Screen (from the keys / stick in 3dPauseMenu.png): x = 56 + 9.64 (icon x - 5.76), y = 121 + 9.64 (-13.7 -
 * icon y); a 0.6 text's middle is 6.5 above its y. The CHANGE MAP text call (0x112f62) points at the stub below, which
 * keeps ebx: the text, then three rows in the gap, icon left of its text (sprnorm.py models: 262 the L stick, 256
 * the game's R stick, 263 the White tile; 264 / 265, X / Y, unused since 2026-12-14): LS souls, RS names, White
 * graffiti (outfit_pause then leaves out its corner line). A model missing (vanilla SprNorm) is skipped. */
#define SPR_L_STICK 262
#define SPR_WHITE 263
#define SPR_ARROW 266
#define SPR_R_STICK 256   /* (the game's own, ROTATE MAP's: drawn scaled to the L stick's 0.8) */
/* One column (user pm3h: "make all icons line up perfectly, move the change map and rotate map texts to the right of
 * the icon"): 5 rows 28 apart (7 until the X / Y rows went), icon middles at screen x 60, texts at x 76, each text level with its icon: row 0 the
 * L / R keys + CHANGE MAP (the game's keys moved here, the pair centred on the column), 1-3 LS / RS / White,
 * 4 the game's R stick + ROTATE MAP (was at 322 under it). */
#define MT_ROW0 124.0f   /* (the keys' vanilla middle ~121) */
#define MT_ROW_DY 28.0f
#define MT_ROW_Y(k) (MT_ROW0 + MT_ROW_DY * (k))
#define MT_ROTATE_ROW 4
#define MT_ICON_X 6.17f   /* (screen 60) */
#define MT_TEXT_X 72.0f   /* (PM3j: 76 -> 72, user: "closer to its icon") */
#define MT_TEXT_SCALE 0.5f   /* (PM3j: the game's 0.6 -> 0.5, user: "slightly smaller") */
#define MT_TEXT_DY 5.4f   /* (text y = row y + this: a 0.5 text's middle, 6.5 at 0.6) */
#define MT_STICK_SIZE 0.64f   /* (all sticks, PM3h's 0.8 drew 34 px to the tiles' 27, pm3d.png; user: "make the rotate
                                 icon smaller to match the other icons") */
/* model y of a row's icon middle (text y = row y + 6.5). The stick: PM3b's (-13.7 - (row y - 121) / 9.64) lined up;
 * the tiles drew 58.5 px apart for 56 of text and low (+7 / +9.5 / +12 px, rows 1-3, betterHints.png): their own fit,
 * 10.07 a model unit through row 1's tile = text y 202.5 + 3.5. */
#define MT_STICK_Y(y) (-18.368f - ((y) - 166.0f) / 10.07f)   /* (PM3j: the stick at row 6 drew ~4 units under its text
                                                                with PM3b's 9.64 a unit, rows 1-2 level (pm3j.png): the
                                                                tiles' 10.07, through PM3b's value at y 166) */
#define MT_TILE_Y(y) (-21.376f - ((y) + 6.5f - 206.0f) / 10.07f)
typedef void *(*res_get_t)(u32 bank, u32 zero, u32 type, u32 index);
typedef void (*mat_push_t)(void);
typedef void (*mat_move_t)(float x, float y, float z);
typedef void (__attribute__((thiscall)) *spr_draw_t)(void *model, u32 anim, u32 frame);
u8 *mt_panel = 0;   /* (the stub's ebx: fn_1129e0's panel) */
static int mt_rows_shown;
static u32 mt_tick;
#define MT_TOP (*(float **)*(u32 *)0x264c04)   /* (the matrix stack's top: 4 x 4, rows 0-2 the axes, 3 the move) */
static void mt_scale_top(float k);   /* (rows 0-2 x k: the next draw scaled) */
/* The sticks click (user pm3d.png: "an arrow down or maybe the button animation so players understand they have to
 * click it instead of rotate it"). PM3f showed five ideas (Black cycled them: PRESS, DOUBLE, PULSE, ARROW, ARROW +
 * PRESS); user: "go with ARROW + PRESS but place the arrow center and top of the sticks", then (pm3h) "put the
 * arrow on the click ticks above the stick icon". A 45-frame loop: frames 0-11 the stick presses in (scaled 0.8: seen
 * from above the cap sinks) and the small down arrow above it (sprnorm.py 266, scaled 0.5, centred; always shown,
 * PM3j) dips toward it; the rest of the loop the stick is up. */
#define MT_PRESS 0.8f
#define MT_CLICK_LOOP 45
#define MT_CLICK_FRAMES 12
#define MT_ARROW_ABOVE 1.3f   /* (model units above the row's middle: just over the stick's top) */
#define MT_ARROW_DIP 0.25f

static float mt_stick_scale(void)
{
    return mt_tick % MT_CLICK_LOOP < MT_CLICK_FRAMES ? MT_PRESS : 1.0f;
}

/* the arrow's dip (model units): it stays (PM3j, user: "make the arrows not disappear"), dipping with the press */
static float mt_arrow_drop(void)
{
    u32 t = mt_tick % MT_CLICK_LOOP;
    return t < MT_CLICK_FRAMES ? MT_ARROW_DIP * (float)t / (float)MT_CLICK_FRAMES : 0.0f;
}

static void map_icon(u32 model, float x, float y, float scale, u32 anim_at)
{
    void *m = ((res_get_t)0x25700)(10, 0, 1, model);
    if (!m)
        return;
    ((mat_push_t)0x1ba9c0)();
    ((mat_move_t)0x1baa60)(x, y, 0.0f);
    if (scale != 1.0f)
        mt_scale_top(scale);
    ((spr_draw_t)(*(u32 **)m)[5])(m, *(u32 *)(mt_panel + anim_at), *(u32 *)(mt_panel + anim_at + 4));
    ((mat_push_t)0x1baa50)();
}

static void map_hint_row(int row, u32 model, u32 anim_at, const char *text)
{
    float y = MT_ROW_Y(row);
    int stick = model == SPR_L_STICK || model == SPR_R_STICK;
    if (stick) {   /* (262 = 256's vertices x 0.8 already) */
        float drop = mt_arrow_drop();
        map_icon(model, MT_ICON_X, MT_STICK_Y(y),
                 mt_stick_scale() * (model == SPR_R_STICK ? MT_STICK_SIZE : MT_STICK_SIZE / 0.8f), anim_at);
        if (drop >= 0.0f)   /* (above the stick, centred) */
            map_icon(SPR_ARROW, MT_ICON_X, MT_TILE_Y(y) + MT_ARROW_ABOVE - drop, 0.5f, 0x88);
    } else
        map_icon(model, MT_ICON_X, MT_TILE_Y(y), 1.0f, anim_at);
    DRAW_TEXT(MT_TEXT_X, y + MT_TEXT_DY, 1.1f, 0xffffffffu, MT_TEXT_SCALE, MT_TEXT_SCALE, text);
}

void rando_map_hint_c(float x, float y, float z, u32 argb, float sx, float sy,
                      const char *text)
{
    int rows = rando_cur.active && mt_panel;
    if (rows) {   /* (CHANGE MAP: row 0, right of the keys) */
        x = MT_TEXT_X;
        y = MT_ROW_Y(0) + MT_TEXT_DY;
        sx = sy = MT_TEXT_SCALE;
    }
    DRAW_TEXT(x, y, z, argb, sx, sy, text);
    mt_tick++;
    if (!rows)
        return;
    map_hint_row(1, SPR_L_STICK, 0x94, mt_hide_souls ? "SHOW SOULS" : "HIDE SOULS");
    map_hint_row(2, SPR_R_STICK, 0x94, ml_hide ? "SHOW NAMES" : "HIDE NAMES");
    map_hint_row(3, SPR_WHITE, 0x88, mt_hide_tags ? "SHOW GRAFFITI" : "HIDE GRAFFITI");
    mt_rows_shown = 2;
}

/* cdecl as fn_3d5d0; ebx = the panel (callee-saved: still the caller's here) */
#ifdef __i386__   /* (the native check builds 64-bit: no stub there) */
__asm__(".text\n.globl rando_map_hint\nrando_map_hint:\n\tmovl %ebx, mt_panel\n\tjmp rando_map_hint_c\n");
#endif

/* The game's own icons at the rows' size (user PM3g: "make the vanilla icons fit the same size as the other icons";
 * pm3d.png: the L / R keys 27 x 48 px, the tiles 27 x 27, the R stick 1.25 x the rows' sticks). Their translate calls
 * (fn_1baa60 at 0x112ecb R key, 0x112f0c L key, 0x112e44 the R stick) point here: the move, then the matrix scaled.
 * The keys: 0.56 (as tall as the tiles), at row 0, the pair centred on the icon column (screen 55 / 65: the L key's
 * vanilla x 5.76 < the R key's 7.73); the stick: MT_STICK_SIZE at MT_ROTATE_ROW. Rando builds with the rows only. */
#define MT_KEY_SCALE 0.56f
#define MT_KEY_L_X 5.656f   /* (screen 55: x = 5.76 + (screen - 56) / 9.64) */
#define MT_KEY_R_X 6.693f   /* (screen 65) */
static void mt_scale_top(float k)
{
    float *t = MT_TOP;
    for (int i = 0; i < 12; i++)
        t[i] *= k;
}

void rando_map_key_move(float x, float y, float z)
{
    if (!rando_cur.active) {
        ((mat_move_t)0x1baa60)(x, y, z);
        return;
    }
    ((mat_move_t)0x1baa60)(x < 6.7f ? MT_KEY_L_X : MT_KEY_R_X, MT_TILE_Y(MT_ROW_Y(0)), z);
    mt_scale_top(MT_KEY_SCALE);
}

void rando_map_stick_move(float x, float y, float z)
{
    if (!rando_cur.active) {
        ((mat_move_t)0x1baa60)(x, y, z);
        return;
    }
    ((mat_move_t)0x1baa60)(MT_ICON_X, MT_STICK_Y(MT_ROW_Y(MT_ROTATE_ROW)), z);
    mt_scale_top(MT_STICK_SIZE);
}

/* the panel's ROTATE MAP text (the call at 0x112e9a): right of its stick */
void rando_map_rotate_text(float x, float y, float z, u32 argb, float sx, float sy, const char *text)
{
    if (rando_cur.active) {   /* (right of the stick) */
        x = MT_TEXT_X;
        y = MT_ROW_Y(MT_ROTATE_ROW) + MT_TEXT_DY;
        sx = sy = MT_TEXT_SCALE;
    }
    DRAW_TEXT(x, y, z, argb, sx, sy, text);
}

/* outfit_pause: 1 while the rows show (the draw sets 2, each pause update counts down) */
int rando_map_rows_shown(void)
{
    if (!mt_rows_shown)
        return 0;
    mt_rows_shown--;
    return 1;
}

void rando_map_labels_pause(void)
{
    u8 *po = game_object(0x1167), *mo = game_object(9);
    if (!po || !mo)
        return;
    if (PAD_PRESSED & P_RS)
        ml_hide ^= 1;
    if (PAD_PRESSED & P_LS)
        mt_hide_souls ^= 1;
    if (PAD_PRESSED & P_WHITE)
        mt_hide_tags ^= 1;
    u8 **slot = (u8 **)(po + 0x1c4), *real = mo + 0x1054;
    if (*slot != real && *slot != (u8 *)ml_copy)
        return;   /* (not the map's header: leave it) */
    if (ml_hide) {
        for (int i = 0; i < ML_HDR / 4; i++)
            ml_copy[i] = ((u32 *)real)[i];
        ml_copy[2] = 0;
        *slot = (u8 *)ml_copy;
    } else
        *slot = real;
}
