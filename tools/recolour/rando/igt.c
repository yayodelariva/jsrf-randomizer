/* The in-game time. A part of rando.c, which includes them all in order (one unit). */

/* ---- IGT Timer (v0.8, user 2026-12-10: Gameplay Settings "In-game Timer": an in-game time that counts the cutscenes and
 * slows down with the game when it drops frames; loads not counted, saved with the run, stops on the final boss's win).
 * [V code] as the speedrun IGT mod (fusecavator's "Loadless IGT 2.1", executable.md): one count per game update, fn_123e0
 * (the main loop fn_13a80 calls it once a loop; hooked at 0x12418 as the mod: the QS XBE patches the loop's call), when the game object is in any of the
 * states +0x40 (pause), +0x44, +0x148, +0x14c, +0x150, +0x7820; its +0x48 / +0x4c states (loading) aren't counted.
 * Counted for every run (rando_cur.igt, bit 31 = stopped: igt_final, or rando_exit at 0890's exit 0; off again when a save is loaded), shown when the run's IGT Timer
 * is Top right (above the stamina bar) or Bottom left (as the speedrun mod), in the game's font (IGT1 also had the race
 * timer's own digits, "Game HUD": user 2026-12-10 chose the text). */
static u32 igt_cut_done;   /* (this recorded scene's rest is already counted: rando_cut_skip) */

static int igt_runs(void)
{
    return rando_cur.active && !(rando_cur.igt & 0x80000000u) && !on_title();
}

static void igt_skipped(u32 n)
{
    rando_cur.igt += n;
    rando_cur.igt_skip += n;   /* (shown once the timer stops, as the speedrun mod's "Skipped": user 2026-12-14) */
}

/* A skipped cutscene counts in full (user 2026-12-14; the speedrun IGT mod's rule: "their full duration counts towards the
 * run time"): the frames not watched are added at the skip. The fade after a scene runs either way, so it isn't added.
 * 1. The event scenes (e<nnn>, nodes 49 / 50): the player object's +0x94 = the frame, [+0xdc] + 4 = the length; fn_1e8c0 ends
 * a scene, skipped or at its last frame (then nothing is left to add). Its only call, 0x23910, points here. */
__attribute__((thiscall)) void rando_cut_end(u8 *o)
{
    if (igt_runs() && *(u32 *)(o + 0xdc)) {
        int left = *(int *)(*(u8 **)(o + 0xdc) + 4) - 1 - *(int *)(o + 0x94);
        if (left > 0)
            igt_skipped((u32)left);
    }
    ((__attribute__((thiscall)) void (*)(u8 *))0x1e8c0)(o);
}

/* 2. The scenes played by characters on recorded pads (+228 entries; 0121, 0243 and its copies, 0463 and its copies): end 249
 * leaves them on A / Start (hook 0x57e9d). They end when character 1's recording does (condition 27): its controller, object
 * 0xd, +0x8b4 = 1 while it plays, +0x50 = not started, +0x54 = frames left in the record at +0x58; records of 8 bytes, the
 * first u16 = frames, bit 15 = the last one. */
void rando_cut_skip(void)
{
    u8 *c = game_object(0xd);
    if (igt_cut_done || !igt_runs() || !c || *(u32 *)(c + 0x8b4) != 1)
        return;
    const u16 *r = *(const u16 **)(c + 0x58);
    if (!r)
        return;
    u32 left = *(u32 *)(c + 0x50) ? r[0] & 0x7FFFu : *(u32 *)(c + 0x54);
    for (int i = 0; i < 2048 && !(r[0] & 0x8000u); i++) {
        r += 4;
        left += r[0] & 0x7FFFu;
    }
    if (left < 60 * 60)   /* (the longest is 22 s) */
        igt_skipped(left);
    igt_cut_done = 1;
}

/* The run's end (user, 2026-12-18: the frame the final boss dies, not after his scene). [V code] every enemy's defeat calls
 * fn_c5ad0 in the step that starts its dying state (Akumu 0xcdb1e): actor +0x98 (how many to beat, from its entry, >= 1) goes
 * down, 0 = beaten; the group's "all beaten" (condition 13, flag 0x20) comes 60 frames later for Akumu. The boss group = 0890's
 * group 0, whatever boss the Bosses row put in it: its spawned list, mission object 9 +0x218 -> { handles, count }.
 * A member that's gone counts as neither (they go one by one when the mission is left); a boss alive with the clock
 * stopped = a retry after a defeat: it goes on. */
static void igt_final(void)
{
    u8 *mo = game_object(9);
    const u32 *l = mo ? *(const u32 **)(mo + 0x218) : 0;
    if (!rando_cur.active || on_title() || cur_mission() != 890 || !l || !l[0])
        return;
    u32 dead = 0;
    for (u32 i = 0; i < l[1] && i < 16; i++) {
        u8 *a = game_object(((const int *)l[0])[i]);
        if (!a)
            continue;
        if (*(int *)(a + 0x98) > 0) {
            rando_cur.igt &= 0x7FFFFFFFu;
            return;
        }
        dead = 1;
    }
    if (dead)
        rando_cur.igt |= 0x80000000u;
}

void rando_igt(u8 *g)   /* (hook 0x12418 in fn_123e0, before its state switch: recolour.py RANDO_HOOKS "igt") */
{
    if (!g)
        return;
    if (*(u32 *)(g + 0x48) || *(u32 *)(g + 0x4c))
        igt_cut_done = 0;   /* (loading: the skipped scene is gone) */
    else
        igt_final();
    if (!igt_runs())
        return;
    if (*(u32 *)(g + 0x40) || *(u32 *)(g + 0x44) || *(u32 *)(g + 0x148) || *(u32 *)(g + 0x14c) || *(u32 *)(g + 0x150)
        || *(u32 *)(g + 0x7820))
        rando_cur.igt++;
}

static u32 igt_style(void)   /* (0 hidden, 1 top right, 2 bottom left) */
{
    if (!rando_cur.active || on_title())
        return 0;
    return rando_cur.opt[F_IGT];
}

#define IGT_W 130.0f   /* (~13 px a glyph at 1.0, 10 glyphs) */
static void igt_digits(u32 v, char *d)   /* (H:MM:SS.cc, d[0..8]: h(1-2) m m s s c c; returns in d the digits as numbers) */
{
    u32 cs = (v & 0x7FFFFFFFu) * 100 / 60, s = cs / 100, m = s / 60, h = m / 60;
    d[0] = (char)(h > 9 ? 9 : h);
    d[1] = (char)(m % 60 / 10); d[2] = (char)(m % 10);
    d[3] = (char)(s % 60 / 10); d[4] = (char)(s % 10);
    d[5] = (char)(cs % 100 / 10); d[6] = (char)(cs % 10);
}

#define IGT_SKIP_W 250.0f   /* ("Skipped h:mm:ss.cc": 18 glyphs of ~13 px + a gap) */
static void igt_put(char *o, u32 v)
{
    char d[7];
    igt_digits(v, d);
    *o++ = (char)('0' + d[0]); *o++ = ':';
    *o++ = (char)('0' + d[1]); *o++ = (char)('0' + d[2]); *o++ = ':';
    *o++ = (char)('0' + d[3]); *o++ = (char)('0' + d[4]); *o++ = '.';
    *o++ = (char)('0' + d[5]); *o++ = (char)('0' + d[6]); *o = 0;
}

static void igt_line(float x, float y, u32 col, float sc, const char *line)
{
    DRAW_TEXT(x + 2.0f, y + 2.0f, 1.1f, 0xC0000000u, sc, sc, line);
    DRAW_TEXT(x, y, 1.1f, col, sc, sc, line);
}

static void igt_text(u32 where)   /* (the game's font, a drop shadow; gold once stopped. Top right: right-aligned with the
                                    * stamina bar's right end (x ~585), just above its top (y ~31), user IGT1 TimerHUD.png: it
                                    * overlapped the bar at y 22; bottom left: as the speedrun mod) */
{
    char line[32];
    igt_put(line, rando_cur.igt);
    const float sc = 1.0f, x = where == 1 ? 586.0f - IGT_W : 40.0f, y = where == 1 ? 8.0f : DBG_SHOWN ? 346.0f : 436.0f;   /* (debug builds: above the debug lines, y 376-460) */
    u32 stopped = rando_cur.igt & 0x80000000u, col = stopped ? 0xFFFFD040u : 0xFFFFFFFFu;
    igt_line(x, y, col, sc, line);
    if (!stopped || !rando_cur.igt_skip)
        return;
    /* the run is over: the time of the skipped cutscenes; Top right: left of the timer (the stamina bar is under it),
     * Bottom left: the line above */
    igt_put(put(line, "Skipped "), rando_cur.igt_skip);
    if (where == 1)
        igt_line(x - IGT_SKIP_W, y, 0xFFFFFFFFu, sc, line);
    else
        igt_line(x, y - 24.0f, 0xFFFFFFFFu, sc, line);
}

/* The radio box that stays on screen (vanilla bug, user 2026-12-14: a message interrupted at the wrong moment leaves its box
 * up, until the chapter's end; docs/vanilla.md "The stuck radio box"). The mission keeps, per channel (0 = 191 radio, 2 = 192
 * message), "open" (+0x264 / +0x280) and "the page is done, the chain's next step after its delay" (+0x268 / +0x284).
 * fn_4c400 runs that step whoever the message is now; a new message (191 / 192) sets "open" but left "done" of the one
 * before: the step then ends the NEW one (open = 0) with its box just up, and nothing closes a box that isn't "open". */
void rando_radio(u8 *m)  { *(u32 *)(m + 0x268) = 0; }
void rando_notice(u8 *m) { *(u32 *)(m + 0x284) = 0; }

/* the mission's clean-up closes only the boxes marked open: also drop a message still waiting for its turn (the HUD's
 * queue, +0xc0 + 4 x channel, its text +0xe4 + 24 x channel: it came up after the clean-up) and close any other box */
void rando_radio_end(u8 *m)
{
    (void)m;
    u8 *hud = ((u8 *(__attribute__((thiscall)) *)(u8 *, u32))0x128c0)(GAME_PTR, 0x1165);
    if (!hud)
        return;
    for (u32 c = 0; c < 3; c++) {
        u32 *queue = (u32 *)(hud + 0xc0 + 4 * c), *text = (u32 *)(hud + 0xe4 + 24 * c);
        if (*queue != 0xFFFFFFFF) {
            if (*text)
                ((void (*)(u32))0x4a900)(*text);
            *text = 0;
            *queue = 0xFFFFFFFF;
        }
        ((void (*)(u32))0xfe550)(c);   /* (closes the channel's box, if there's one) */
    }
}
