/* SPOILER.TXT. A part of rando.c, which includes them all in order (one unit). */

/* ---- SPOILER.TXT (v0.9, user 2026-12-12: "lets make the spoiler log feature"; no setting to turn it off) ----
 * Every rando build, debug or not: New Game and loading a slot with a run write T:\SPOILER.TXT (E:\TDATA\5345000a\:
 * the patcher's log buttons copy it out, FTP on a real Xbox) from the very picks the game uses (the same functions
 * as the missions' edits), so it can't disagree with the run. The names the build knows come in rd_sp
 * (rando_ingame.py spoiler_table). Written through a 512-byte buffer (memory); the native check calls
 * rando_spoiler_text into a caller's buffer instead (rando_ingame.py cspoiler). Gameplay picks only: the cosmetic
 * ones (colours, music, skies, ...) are listed as settings. */
#define SP_TXT 1600
struct rd_sp {
    u16 lvl[64], lesson[12], arch[16];   /* (offsets into txt, 0 = none: level / VS map names by stage id, the lessons, the archetypes) */
    u8 area[14], goal_stage[12], venue[RD_TAGB][13], soul_n[16], soul_stage[16], soul_ids[16][24];
    u8 stat[12];   /* (Random per stat: [0..8] the shown stats' rd_arch_offs indices (0xFF none), [10..11] a u16 mask: bit k = a float) */
    char txt[SP_TXT];
} rd_sp = { { 0 }, { 0 }, { 0 }, { 0 }, { 0 }, { { 0 } }, { 0 }, { 0 }, { { 0 } }, { 0 }, { 0 } };

static char spf_mem[512];
static char *spf_out;
static u32 spf_n, spf_cap, spf_col;
static void *spf_h;

static void spf_flush(void)
{
    if (spf_h && spf_n) {
        u32 done = 0;
        WriteFile(spf_h, spf_out, spf_n, &done, 0);
        spf_n = 0;
    }
}

static void spf_c(char c)
{
    if (spf_n >= spf_cap) {
        if (!spf_h)
            return;
        spf_flush();
    }
    spf_out[spf_n++] = c;
    spf_col = c == '\n' ? 0 : spf_col + 1;
}

static void spf_s(const char *s) { while (*s) spf_c(*s++); }
static void spf_nl(void) { spf_c('\r'); spf_c('\n'); }
static void spf_pad(u32 col) { do spf_c(' '); while (spf_col < col); }   /* (at least one space) */
static void spf_num(int v) { char b[16]; put_num(b, v); spf_s(b); }
static void spf_soul(int id) { char b[16]; put_soul_no(b, id, 0); spf_s(b); }
static void spf_head(const char *s) { spf_nl(); spf_s("== "); spf_s(s); spf_s(" =="); spf_nl(); }
static const char *sp_lvl(u32 st) { return st < 64 && rd_sp.lvl[st] && rd_sp.lvl[st] < SP_TXT ? rd_sp.txt + rd_sp.lvl[st] : "?"; }
static const char *sp_name(int c) { return c >= 0 && c < 24 ? rd_names[c] : "?"; }
static void spf_poss(const char *nm)   /* "Beat's", "Love Shockers'" */
{
    spf_s(nm);
    int n = 0;
    while (nm[n])
        n++;
    spf_s(n && nm[n - 1] == 's' ? "'" : "'s");
}

static void spf_mission(u32 m)   /* "Chapter 2 (0231)" */
{
    spf_s("Chapter ");
    spf_num((int)(m / 100));
    spf_s(" (");
    spf_c((char)('0' + m / 1000 % 10));
    spf_c((char)('0' + m / 100 % 10));
    spf_c((char)('0' + m / 10 % 10));
    spf_c((char)('0' + m % 10));
    spf_c(')');
}

static void sp_settings(const struct rando_run *r)
{
    char b[24];
    spf_s("Seed ");
    put_hex8(b, r->seed);
    spf_s(b);
    spf_nl();
    spf_s("Settings code ");
    for (int pg = 0; pg < PN_PAGES - 1; pg++) {
        if (pg)
            spf_s("  ");
        for (int i = 0; i < pn_page_n[pg]; i++) {
            if (i && i % PN_CODE_GROUP == 0)
                spf_c('-');   /* (as the panel's code page) */
            spf_c((char)('0' + r->opt[pn_pages[pg][i]]));
        }
    }
    spf_nl();
    for (int pg = 0; pg < PN_PAGES - 1; pg++) {
        spf_head(pn_page_name[pg] + 3);
        for (int i = 0; i < pn_page_n[pg]; i++) {
            u32 f = pn_pages[pg][i];
            if (f == F_KIBO && !rd_kibo_row)
                continue;
            spf_s("  ");
            spf_s(opt_rows[f]);
            spf_pad(26);
            spf_s(r->opt[f] < 4 && opt_names[f][r->opt[f]] ? opt_names[f][r->opt[f]] : "?");
            spf_nl();
        }
    }
}

static void sp_start(const struct rando_run *r)
{
    spf_head("Start");
    u32 st = r->opt[F_STARTER] ? rando_starter(r) : 6;
    spf_s("Starting character: ");
    spf_s(sp_name((int)st));
    spf_nl();
    int sw = starter_swap(r);
    if (sw >= 0) {
        spf_s("Yoyo starts locked and takes ");
        spf_poss(sp_name(sw));
        spf_s(" unlock");
        spf_nl();
    }
    for (int k = 0; k < 2; k++) {
        int x = crew_char(r, k);
        if (x < 0)
            continue;
        const char *who = k ? "Gum" : "Corn", *tk = st == (u32)k + 1 ? "Yoyo" : who;
        spf_s(who);
        spf_s("'s part (Garage tutorial, opening, finale): ");
        spf_s(sp_name(x));
        spf_s(", unlocked at New Game in ");
        spf_s(who);
        spf_s("'s place");
        if (crew_swap(r, k) >= 0) {
            spf_s("; ");
            spf_s(tk);
            spf_s(" takes ");
            spf_poss(sp_name(x));
            spf_s(" unlock");
            if (tk[0] == 'Y')
                spf_s(" (Yoyo starts locked)");
        }
        spf_nl();
    }
    int ro = crew_char(r, 2);
    if (ro >= 0) {
        spf_s("Roboy's part (the Garages, the move tutorials; looks only): ");
        spf_s(sp_name(ro));
        spf_nl();
    }
    spf_s("Garage tutorial: ");
    u32 n = rando_tutorial_pick(r);
    if (r->opt[F_SKIPTUT])
        spf_s("skipped (New Game starts in the Garage)");
    else if (n && n <= 12 && rd_sp.lesson[n - 1]) {
        spf_s("Roboy's lesson \"");
        spf_s(rd_sp.txt + rd_sp.lesson[n - 1]);
        spf_s("\", then the opening and the Garage");
    } else
        spf_s(r->opt[F_TUTORIAL] ? "the vanilla one, its step counts random" : "vanilla");
    spf_nl();
}

static void sp_unlocks(const struct rando_run *r)
{
    u8 map[32];
    int sw = starter_swap(r);
    if (!r->opt[F_UNLOCKS] && !start_swaps(r))
        return;
    rando_unlock_map(r, map);
    spf_head("Character unlocks (story and in-level challenges)");
    for (int i = 0; i < RD_POOL && rd_node_pool[i] != 0xFF; i++) {
        u32 c = rd_node_pool[i];
        if (!r->opt[F_UNLOCKS] && map[c] == c)   /* (Unlocks off: only the starter's / crew's swaps) */
            continue;
        spf_s("  ");
        spf_poss(sp_name((int)c));
        spf_s(" challenge");
        spf_pad(26);
        spf_s("-> unlocks ");
        spf_s(sp_name(map[c]));
        spf_nl();
    }
    if (!r->opt[F_UNLOCKS] && sw < 0)
        return;
    int tr[14];
    rando_testrun_table(r, tr);
    spf_head("Test Run unlocks (Jet rank in every Test Run of the level)");
    for (int L = 0; L < 14; L++) {
        int p = rd_unlock_table[L];
        if (p < 0 || p >= 24 || tr[L] < 0 || tr[L] >= 24 || (!r->opt[F_UNLOCKS] && tr[L] == p))
            continue;
        spf_s("  ");
        spf_s(sp_lvl(rd_sp.area[L]));
        spf_pad(42);
        spf_s(sp_name(rd_char_list[p]));
        spf_pad(58);
        spf_s("-> ");
        spf_s(sp_name(rd_char_list[tr[L]]));
        spf_nl();
    }
}

/* Fixed map / Same levels: per level (in the order the chapters bring them), each door's link from the first chapter it
 * leads somewhere ("from Chapter n" past 1; "story" = a story event opens it then), and a chapter where it leads
 * elsewhere (the story exits: Ch7 into the FRZ, Ch8 into Terminal) */
static void sp_exits_map(const struct rando_run *r)
{
    static u8 link[MAP_NCH][RD_SLOTS], dest[MAP_NCH][RD_SLOTS], seen[64];
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    spf_head("Level exits (one map for the whole game; \"story\" = after a story event; a door not listed brings you back)");
    for (u32 ci = 0; ci < MAP_NCH; ci++) {
        rando_links(r, ci, link[ci]);
        for (u32 s = 0; s < n; s++) {
            int lock = 0;
            u32 q = slot_use(s, ci) ? sp_dest_in(r, ci, link[ci], s, 0, &lock) : 0xFF;
            dest[ci][s] = (u8)(q == 0xFF ? 0xFF : (q & 0x7F) | (lock ? 0x80 : 0));
        }
    }
    for (int i = 0; i < 64; i++)
        seen[i] = 0;
    for (u32 c0 = 0; c0 < MAP_NCH; c0++)
        for (int l = 0; l < 16 && rd_map_levels[c0][l] != 0xFF; l++) {
            u8 st = rd_map_levels[c0][l];
            if (seen[st & 63]++)
                continue;
            spf_s("  ");
            spf_s(sp_lvl(st));
            spf_nl();
            for (u32 s = 0; s < n; s++) {
                if (rd_slots[s].stage != st)
                    continue;
                u32 first = MAP_NCH;
                for (u32 ci = 0; ci < MAP_NCH && first == MAP_NCH; ci++)
                    if (dest[ci][s] != 0xFF)
                        first = ci;
                if (first == MAP_NCH)
                    continue;
                u8 d0 = dest[first][s];
                spf_s("    door ");
                spf_s(rd_door_lbl[s]);
                spf_pad(24);
                spf_s("-> ");
                spf_s(sp_lvl(rd_slots[d0 & 0x7F].stage));
                if (first || d0 & 0x80) {
                    spf_s("  (");
                    if (first) {
                        spf_s("from Chapter ");
                        spf_num(map_ch[first]);
                    }
                    spf_s(d0 & 0x80 ? (first ? ", story)" : "story)") : ")");
                }
                for (u32 ci = first + 1; ci < MAP_NCH; ci++) {   /* (a chapter where it leads elsewhere, or is shut) */
                    u8 d = dest[ci][s];
                    if (d == 0xFF && dest[ci - 1][s] != 0xFF && slot_use(s, ci)) {
                        spf_s("; Chapter ");
                        spf_num(map_ch[ci]);
                        spf_s(": brings you back");
                        continue;
                    }
                    if (d == 0xFF || (d & 0x7F) == (d0 & 0x7F) || rd_slots[d & 0x7F].stage == rd_slots[d0 & 0x7F].stage)
                        continue;
                    spf_s("; Chapter ");
                    spf_num(map_ch[ci]);
                    spf_s(": -> ");
                    spf_s(sp_lvl(rd_slots[d & 0x7F].stage));
                    if (d & 0x80)
                        spf_s(" (story)");
                }
                spf_nl();
            }
        }
}

static void sp_exits(const struct rando_run *r)
{
    static u8 link[RD_SLOTS], prev[RD_SLOTS];   /* (prev: the door's last listed dest | 0x80 gated; 0xFE = not usable) */
    if (!r->opt[F_EXITS])
        return;
    if (r->opt[F_EXITS] != 1) {   /* (Fixed map / Same levels: one map for the whole game, user 2026-12-12: no chapters) */
        sp_exits_map(r);
        return;
    }
    spf_head("Level exits (each door's level; \"story\" = after a story event; later chapters: only the doors that change)");
    u32 n = rd_slot_n < RD_SLOTS ? rd_slot_n : RD_SLOTS;
    for (u32 s = 0; s < RD_SLOTS; s++)
        prev[s] = 0xFE;
    for (u32 ci = 0; ci < MAP_NCH; ci++) {
        rando_links(r, ci, link);
        spf_s("Chapter ");
        spf_num(map_ch[ci]);
        spf_nl();
        int shown = 0;
        for (int l = 0; l < 16 && rd_map_levels[ci][l] != 0xFF; l++) {
            u8 st = rd_map_levels[ci][l];
            int head = 0;
            for (u32 s = 0; s < n; s++) {
                if (rd_slots[s].stage != st || !slot_use(s, ci))
                    continue;
                int lock;
                u32 q = sp_dest_in(r, ci, link, s, 0, &lock);
                u8 now = (u8)((q == 0xFF ? 0x7F : q) | (lock ? 0x80 : 0));
                if (now == prev[s])
                    continue;
                prev[s] = now;
                if (!head++) {
                    spf_s("  ");
                    spf_s(sp_lvl(st));
                    spf_nl();
                }
                shown = 1;
                spf_s("    door ");
                spf_s(rd_door_lbl[s]);
                spf_pad(24);
                if (q == 0xFF)
                    spf_s("brings you back");
                else {
                    spf_s("-> ");
                    spf_s(sp_lvl(rd_slots[q].stage));
                    if (lock)
                        spf_s("  (story)");
                }
                spf_nl();
            }
        }
        if (!shown) {
            spf_s("  (no changes)");
            spf_nl();
        }
    }
}

static void sp_goals(const struct rando_run *r)
{
    char b[160];
    if (!r->opt[F_GOALS])
        return;
    spf_head("Main goals (what ends each level's story part)");
    for (int g = 0; g < 12 && rd_goals[g].mission != 0xFFFF; g++) {
        const struct rd_goal *q = &rd_goals[g];
        int k, nog, kind = rando_goal(r, g, &k, &nog);
        spf_s("  ");
        spf_mission(q->mission);
        spf_s(" ");
        spf_s(sp_lvl(rd_sp.goal_stage[g]));
        spf_s(": ");
        if (kind == G_GRAFFITI)
            spf_s(q->main ? "spray the switches (vanilla)" : "spray every tag (vanilla)");
        else {
            spf_s(nog ? (q->main ? "no switches needed: " : "no graffiti needed: ") : q->main ? "spray the switches, then: " : "spray every tag, then: ");
            rando_goal_text(b, kind, k, q, 1, 1);
            spf_s(b);
        }
        spf_nl();
    }
}

static void sp_souls(const struct rando_run *r)
{
    u8 perm[16];
    if (!r->opt[F_SOULS] && !r->opt[F_TAPE])
        return;
    spf_head(r->opt[F_SOULS] == 2 ? "Graffiti souls and tape (souls at new spots)" : "Graffiti souls and tape (\"at No. X\" = at soul No. X's vanilla spot)");
    for (u32 lv = 0; lv < 16; lv++) {
        int n = rd_sp.soul_n[lv];
        if (!n || n > 16)
            continue;
        const u8 *id = rd_sp.soul_ids[lv];
        int tk = rando_soul_plan(r, lv, n, perm), any = 0;
        spf_s("  ");
        spf_s(sp_lvl(rd_sp.soul_stage[lv]));
        spf_nl();
        if (tk >= 0) {
            spf_s("    Tape: ");
            if (r->opt[F_SOULS] == 2) {
                spf_s("swaps with soul ");
                spf_soul(id[tk]);
                spf_s(" (at its new spot)");
            } else {
                spf_s("at ");
                spf_soul(id[perm[tk]]);
                spf_s("; soul ");
                spf_soul(id[tk]);
                spf_s(" at the tape's spot");
            }
            spf_nl();
        }
        if (r->opt[F_SOULS] != 1)
            continue;
        spf_s("    Souls:");
        for (int k = 0; k < n; k++) {
            if (perm[k] == k || k == tk)
                continue;
            if (any && spf_col > 96) {
                spf_c(',');
                spf_nl();
                spf_s("          ");
            } else
                spf_s(any ? ", " : " ");
            any++;
            spf_soul(id[k]);
            spf_s(" at ");
            spf_soul(id[perm[k]]);
        }
        spf_nl();
    }
}

static void sp_chals(const struct rando_run *r)
{
    static const char *const lab[5] = { "grind combo x", "air combo x", "tricks", "points", "points 2" };
    u32 v[5];
    if (!r->opt[F_CHAL])
        return;
    spf_head(r->opt[F_DIFF] ? "Street challenges (Hard; vanilla in brackets)" : "Street challenges (Normal; vanilla in brackets)");
    for (u32 st = 0; st < CHAL_STAGES; st++) {
        if (!rd_chal_van[st][0] || !rando_chal_values(r, st, v))
            continue;
        spf_s("  ");
        spf_s(sp_lvl(st));
        spf_pad(42);
        for (int k = 0, f = 0; k < 5; k++) {
            if (!v[k])
                continue;
            spf_s(f++ ? ", " : "");
            spf_s(lab[k]);
            spf_c(' ');
            spf_num((int)v[k]);
            spf_s(" (");
            spf_num((int)rd_chal_van[st][k]);
            spf_c(')');
        }
        spf_nl();
    }
}

static void sp_venues(const struct rando_run *r)
{
    static const u8 feats[4] = { F_TAGB, F_FLAGB, F_DBALL, F_RACES };
    static const char *const heads[4] = { "Tag battles (where each story tag battle is held)", "Flag battles (where each story flag battle is held)",
                                          "Death Ball (where each Chapter 5 round is held)", "Races (where each story race is held)" };
    for (int f = 0; f < 4; f++) {
        if (!r->opt[feats[f]])
            continue;
        spf_head(heads[f]);
        for (int i = 0; i < RD_TAGB && rd_tagb[i].battle != 0xFFFF; i++) {
            if (rd_tagb[i].feat != feats[f])
                continue;
            u32 file = rando_tagb_file(r, i), j = 0;
            while (j < rd_tagb[i].n && j < 12 && rd_tagb[i].file[j] != file)
                j++;
            spf_s("  ");
            spf_mission(rd_tagb[i].battle);
            spf_s(" ");
            spf_s(sp_lvl(rd_sp.venue[i][0]));
            spf_pad(58);
            spf_s("-> ");
            spf_s(j < 12 ? sp_lvl(rd_sp.venue[i][1 + j]) : "?");
            if (j == rd_tagb[i].own)
                spf_s(" (vanilla)");
            spf_nl();
        }
    }
}

static void sp_bosses(const struct rando_run *r)
{
    static const u16 big_m[BS_BIG] = { 231, 451, 514, 751, 890 };   /* (story order) */
    static const char *const big_at[BS_BIG] = { "Chuo Street (after the tanks)", "Hikage Street (the Terror Drone)",
                                                "the stadium (after the races)", "the FRZ tower", "the final fight" };
    static const u16 mini_m[4] = { 122, 251, 241, 471 };
    static const char *const mini_at[4] = { "Shibuya Terminal (the cop fight)", "99th Street", "Rokkaku-dai Heights (round 2)",
                                            "SDPP (after the entrance's cops)" };
    for (int pass = 0; pass < 2; pass++) {
        if (!r->opt[pass ? F_MINIBOSS : F_BOSSPOOL])
            continue;
        spf_head(pass ? "Mini bosses (Hayashi's fights)" : r->opt[F_BOSSPOOL] == 1 ? "Bosses (shuffled: no boss twice)" : "Bosses (random: repeats possible)");
        for (int k = 0; k < (pass ? 4 : BS_BIG); k++) {
            u32 m = pass ? mini_m[k] : big_m[k];
            for (u32 i = pass ? BS_BIG : 0; i < (pass ? BS_FIGHTS : BS_BIG) && i < rd_bs_n; i++) {
                if (rd_bs[i].m != m)
                    continue;
                int p = bs_pick(r, i);
                p = p < 0 ? rd_bs[i].vanilla : p;
                spf_s("  ");
                spf_mission(m);
                spf_s(" ");
                spf_s(pass ? mini_at[k] : big_at[k]);
                spf_pad(56);
                spf_s(p >= 0 && p < BS_PICKS ? bs_names[p] : "?");
                if (p == rd_bs[i].vanilla)
                    spf_s(" (vanilla)");
                spf_nl();
            }
        }
    }
}

static void sp_fights(const struct rando_run *r)
{
    u8 pick[ARMY_N + SPOT_N + KIBO_N];
    int zb = ch8_pick(r);
    if (zb >= 0) {
        spf_head("Chapter 8 (the Zero Beat fight's extra enemies)");
        spf_s("  ");
        spf_s(rd_fb_words[zb]);
        spf_nl();
    }
    if (r->opt[F_BOSSES] && rd_army.mission != 0xFFFF) {
        u32 car, n = army_draw(r, &car, pick);
        spf_head("Chuo Tanks (Chuo Street's Chapter 2 tank fight)");
        spf_s(car ? "  a car fight: " : "  a tank fight: ");
        spf_num((int)n);
        spf_s(car ? " of 6 golden rhino cars" : " of 12 tanks");
        spf_nl();
    }
    if (r->opt[F_SPOT] && rd_spot[0].mission != 0xFFFF) {
        spf_head("99th Spotlights (99th Street's Chapter 2 spotlight fight)");
        for (u32 s = 0; s < 2; s++) {
            if (!rd_spot[s].n || rd_spot[s].n > SPOT_N)
                continue;
            u32 n = spot_draw(r, s, pick);
            spf_s(s ? "  dark side (east): " : "  light side (west): ");
            spf_num((int)n);
            spf_s(" of ");
            spf_num((int)rd_spot[s].n);
            spf_s(" lights");
            spf_nl();
        }
    }
    if (rd_kibo_row && r->opt[F_KIBO] && rd_kibo.n && rd_kibo.n <= KIBO_N) {
        u32 n = kibo_draw(r, pick), jets = 0;
        for (u32 k = 0; k < rd_kibo.n; k++)
            jets += pick[k] == 2;
        spf_head("Kibo Helicopters (Kibogaoka Hill's Chapter 4 helicopter fight)");
        spf_s("  ");
        spf_num((int)n);
        spf_s(" of ");
        spf_num((int)rd_kibo.n);
        spf_s(" spots: ");
        spf_num((int)(n - jets));
        spf_s(n - jets == 1 ? " helicopter, " : " helicopters, ");
        spf_num((int)jets);
        spf_s(jets == 1 ? " jet" : " jets");
        spf_nl();
    }
}

static void sp_story(const struct rando_run *r)
{
    static const u16 secs[17] = { 0, 360, 384, 408, 432, 456, 480, 504, 528, 552, 576, 600, 624, 648, 672, 696, 720 };   /* (mission_switches) */
    if (r->opt[F_SWITCHES]) {
        spf_head("Sewer switches (Chapter 3)");
        spf_s("  spray ");
        spf_num((int)switch_draw(r, 0));
        spf_s(" of the vanilla 10");
        spf_nl();
    }
    if (r->opt[F_TANKS]) {
        u32 total = 0;
        for (u32 nl = 0; nl < TANK_LEVELS && rd_tanks[nl].mission != 0xFFFF; nl++) {   /* (tank_plan's count: no draws) */
            const struct rd_tank *e = &rd_tanks[nl];
            u32 n = e->pool + (e->mix ? e->n : 0);
            n = n < TANK_MAX ? n : TANK_MAX;
            total += (e->mix ? 0 : e->n) + (e->room < n ? e->room : n);
        }
        rando_init(r->seed, F_TANKS, 0);
        u32 g = tank_goals[below(7)];
        g = g < total ? g : total;
        spf_head("Noise Tanks (Chapter 6 cleanup)");
        spf_s("  destroy ");
        spf_num((int)g);
        spf_s(" of ");
        spf_num((int)total);
        spf_s(" (vanilla 200 of 411)");
        spf_nl();
    }
    if (r->opt[F_CLUTCH] && rd_clutch.n && rd_clutch.n <= 48) {
        u8 map[32];
        u32 k = clutch_pick(r);
        rando_unlock_map(r, map);
        spf_head("Clutch mission (Chapter 7)");
        spf_s("  Clutch asks for default soul ");
        spf_soul(rd_clutch.id[k]);
        spf_s(" (");
        spf_s(sp_lvl(rd_clutch.slv[k] < 16 ? rd_sp.soul_stage[rd_clutch.slv[k]] : 0xFF));
        spf_s(") instead of 40 souls");
        spf_nl();
        spf_s("  the chase: ");
        spf_s(sp_name(map[20]));
        spf_s(" in Clutch's place");
        spf_nl();
    }
    if (r->opt[F_DEVICES]) {
        spf_head("FRZ devices (Chapter 7)");
        for (int s = 1; s < 3; s++) {
            u32 n = switch_draw(r, s);
            spf_s(s == 1 ? "  blue: spray " : "  red: spray ");
            spf_num((int)n);
            spf_s(" of 16 spots (blue and red), timer ");
            const u32 tm = FRZ_TIME(r, secs, n);
            spf_num(tm / 60);
            spf_c(':');
            spf_c((char)('0' + tm % 60 / 10));
            spf_c((char)('0' + tm % 60 % 10));
            spf_nl();
        }
    }
}

#define SP_STATS 9
static void sp_arch(const struct rando_run *r)
{
    static const char *const lab[SP_STATS] = { "health", "spray cans", "spray speed", "graffiti stamina", "acceleration",
                                               "climbing", "slow steering", "turning", "grind magnet" };
    const u32 lower = 1u << 2 | 1u << 5;   /* (spray delay (seconds between shots), uphill drag: lower is better, so 100% = the lowest) */
    if (r->opt[F_ARCH] == 2) {   /* (user 2026-12-12: each stat against the highest value any character has) */
        static u32 vals[96];
        u32 fmask = rd_sp.stat[10] | (u32)rd_sp.stat[11] << 8;
        spf_head("Stat archetypes (random per stat: each stat against the best any character has, 100% = the best)");
        for (u32 c = 0; c < 24; c++) {
            if (!rando_stat_mix(c, r->seed, vals))
                continue;
            spf_s("  ");
            spf_s(sp_name((int)c));
            spf_pad(18);
            for (int k = 0; k < SP_STATS; k++) {
                u32 i = rd_sp.stat[k];
                if (i >= 96)
                    continue;
                if (k == 5) {   /* (two lines: the movement stats under) */
                    spf_c(',');
                    spf_nl();
                    spf_pad(18);
                } else if (k)
                    spf_s(", ");
                spf_s(lab[k]);
                spf_c(' ');
                float v = 0.0f, best = 0.0f;
                int low = lower >> k & 1;
                for (u32 a = 0; a <= rd_arch_count; a++) {   /* (a = rd_arch_count: the run's value) */
                    u32 raw = a < rd_arch_count ? rd_arch_vals[a][i] : vals[i];
                    float x = fmask >> k & 1 ? *(float *)&raw : (float)(int)raw;
                    if (a == rd_arch_count)
                        v = x;
                    else if (a == 0 || (low ? x < best : x > best))
                        best = x;
                }
                float pc = low ? (v > 0.0f ? best * 100.0f / v : 0.0f) : (best > 0.0f ? v * 100.0f / best : 0.0f);
                spf_num((int)(pc + 0.5f));
                spf_c('%');
            }
            spf_nl();
        }
        return;
    }
    if (!r->opt[F_ARCH])
        return;
    spf_head("Stat archetypes (who plays like whom)");
    for (u32 c = 0; c < 24; c++) {
        int a = rando_arch_pick(r, c);
        if (a < 0 || a >= 16 || !rd_sp.arch[a])
            continue;
        spf_s("  ");
        spf_s(sp_name((int)c));
        spf_pad(18);
        spf_s("plays like ");
        spf_s(rd_sp.txt + rd_sp.arch[a]);
        spf_nl();
    }
}

static void sp_write(const struct rando_run *r)
{
    spf_col = 0;
    spf_s("JSRF RANDOMIZER SPOILER LOG  ");
    for (int i = 0; i < 63 && rd_label[i]; i++)
        spf_c(rd_label[i] == '\n' ? ' ' : rd_label[i]);
    spf_nl();
    sp_settings(r);
    sp_start(r);
    sp_unlocks(r);
    sp_exits(r);
    sp_goals(r);
    sp_souls(r);
    sp_chals(r);
    sp_venues(r);
    sp_bosses(r);
    sp_fights(r);
    sp_story(r);
    sp_arch(r);
}

/* the native check: the text into out (cap bytes, cut there); returns its length */
u32 rando_spoiler_text(const struct rando_run *r, char *out, u32 cap)
{
    spf_h = 0;
    spf_out = out;
    spf_cap = cap;
    spf_n = 0;
    sp_write(r);
    return spf_n;
}

/* the game: T:\SPOILER.TXT for the running game's run (New Game, a slot loaded) */
static void rando_spoiler_file(void)
{
    if (!rando_cur.active)
        return;
    void *h = CreateFileA("T:\\SPOILER.TXT", 0x40000000u, 0, 0, 2, 0x80, 0);   /* (GENERIC_WRITE, CREATE_ALWAYS) */
    if (bad_handle(h))
        return;
    spf_h = h;
    spf_out = spf_mem;
    spf_cap = sizeof spf_mem;
    spf_n = 0;
    sp_write(&rando_cur);
    spf_flush();
    CloseHandle(h);
    spf_h = 0;
}
