/* Main goals, street challenge values, their texts. A part of rando.c, which includes them all in order (one unit). */

/* main goals (randomizer.py randomize_goals): the 8 "spray every tag" story missions, built
 * with every goal in (rando_ingame.py goals_prep); the seed picks one of graffiti (vanilla),
 * tape, the 3 free-standing souls (records 5-7), one of them, all souls; the AND's inputs, the
 * radio message's input + text and the GG-notebook line follow */
enum { G_GRAFFITI, G_TAPE, G_DEFAULT, G_RANDOM, G_ALL, G_CHAL, G_UNLOCK, G_FIGHTS, G_STOPS, G_SPECIAL };
#define RANDOM_WITH 4   /* (Main goals Random: 1 in RANDOM_WITH missions keep the graffiti (+ a goal), user: "less than 50-50") */
/* (G_SPECIAL, user 2026-11-20: "Unlock the Special Challenge and collect its Graffiti Soul": the 5th street challenge (it opens
 * after the other 4) and its soul, record 4 (T[4]); rd_goal.sp = 1 where slot 4 is a special one, not the sewers' 2nd
 * points challenge: 0110, 0120, 0230, 0240, 0250, 0450, 0460, 0470) */
/* (G_STOPS, user 2026-11-20: "Spray the Graffiti Stops" in the levels with 2 or more (0240, 0460, 0470 two, the sewers 0360
 * three; the tags of own id 0-2, size class 5, which the game's own count and "every tag sprayed" skip): rd_goal.ns = how
 * many, stopf = a bank-3 save flag | ON that stops_frame sets once all are sprayed (the AND's input); each stop sprayed
 * shows the game's "n / N" counter with the stops' numbers (hook 0x8dd7a, rando_stop_spray)) */
/* (G_FIGHTS, user 2026-11-20: "Win all the fights in this area" (99th Street: both spotlight fights and Hayashi before
 * Rapid 99): the levels whose fights the police radio arms before the main goal; rd_goal.fights = each fight's win
 * save flag | ON (goals_prep FIGHT_GOALS), gate = 99th Street's Hayashi chain input (+0x109 -> +0x3c0)) */
/* (G_UNLOCK, user 2026-11-20: "Unlock the secret character in this area": only the goal missions with an optional
 * character challenge in their area, rd_goal.unl = its "unlocked" save flag | ON (0240 Rhyth 0x52, 0460 Boogie 0x5a,
 * goals_prep unlock_flag); those draw 1 in 7, the others keep their 1 in 6 (their goals unchanged)) */

/* the goal of rd_goals[g]; *k = the soul record (random); *nog = no graffiti needed (Main goals
 * "No graffiti", or "Random" 3 times in 4: the goal alone, user) */
int rando_goal(const struct rando_run *r, int g, int *k, int *nog)
{
    const struct rd_goal *q = &rd_goals[g];
    *k = -1;
    *nog = 0;
    if (!r->active || !r->opt[F_GOALS])
        return G_GRAFFITI;
    rando_init(r->seed, F_GOALS, q->mission);
    /* (user, 2026-11-20: "Graffiti + extra goal" = always the graffiti and an extra goal; "No graffiti" = a goal alone;
     * "Random" = a goal alone, the graffiti (plain or + a goal) only 1 in RANDOM_WITH. The fights and
     * the Graffiti Stops only alone. Each draw is even over the kinds the mission has (no fallbacks)) */
    u32 mode = r->opt[F_GOALS];   /* 1 graffiti + extra goal, 2 no graffiti, 3 random */
    *nog = mode == 2 || (mode == 3 && below(RANDOM_WITH) != 0);
    int c[8], nc = 0;   /* (the challenge souls: records with a street challenge) */
    for (u32 i = 0; i < q->n && i < 8; i++)
        if (q->ck[i])
            c[nc++] = (int)i;
    int pool[10], np = 0;
    if (mode == 3 && !*nog)   /* (Random's graffiti side: plain graffiti too, user) */
        pool[np++] = G_GRAFFITI;
    if (q->tape)
        pool[np++] = G_TAPE;
    if (q->n) {
        pool[np++] = G_DEFAULT;
        pool[np++] = G_RANDOM;
        pool[np++] = G_ALL;
    }
    if (nc)
        pool[np++] = G_CHAL;
    if (q->unl)
        pool[np++] = G_UNLOCK;
    if (q->sp)
        pool[np++] = G_SPECIAL;
    if (*nog && q->nf)
        pool[np++] = G_FIGHTS;
    if (q->ns >= 2 && (*nog || !q->main))   /* (the Graffiti Stops: with the graffiti too (user), not after the sewers' switches) */
        pool[np++] = G_STOPS;
    if (!np) {
        *nog = 0;
        return G_GRAFFITI;
    }
    int kind = pool[below((u32)np)];
    if (kind == G_GRAFFITI)
        return G_GRAFFITI;
    if (kind == G_CHAL)
        *k = c[below((u32)nc)];
    if (kind == G_RANDOM) {
        nc = 0;
        for (u32 i = 5; i < 8 && i < q->n; i++)
            c[nc++] = (int)i;
        if (!nc)
            for (u32 i = 0; i < q->n; i++)
                c[nc++] = (int)i;
        *k = c[below((u32)nc)];
    }
    return kind;
}

/* a soul's number as the game shows it: "No. 001" (Roboy's picker numbers designs id + 1) */
static char *put_soul_no(char *o, int id, int upper)
{
    int v = id + 1;
    o = put(o, upper ? "NO. " : "No. ");
    *o++ = (char)('0' + v / 100 % 10);
    *o++ = (char)('0' + v / 10 % 10);
    *o++ = (char)('0' + v % 10);
    *o = 0;
    return o;
}

/* a street challenge's name (rd_goal.ck): "Points 1" / "Points 2" where a level has both */
static char *put_chal(char *o, const struct rd_goal *q, int k, int upper)
{
    static const char *const names[6][2] = { { "", "" }, { "Grind Combo", "GRIND COMBO" }, { "Air Combo", "AIR COMBO" },
                                             { "Tricks", "TRICKS" }, { "Points", "POINTS" }, { "Points 2", "POINTS 2" } };
    int c = q->ck[k], two = 0;
    for (int i = 0; i < 8; i++)
        two |= q->ck[i] == 5;
    if (c == 4 && two)
        return put(o, upper ? "POINTS 1" : "Points 1");
    return put(o, names[c][upper]);
}

/* "Win the fight in this area!" / "Win all 3 fights in this area!" (cap: the first letter; upper: the radio's) */
static char *put_fights(char *o, const struct rd_goal *q, int cap, int upper)
{
    if (upper)
        return q->nf == 1 ? put(o, "NOW WIN THE FIGHT IN THIS AREA") : q->nf == 2 ? put(o, "NOW WIN BOTH FIGHTS IN THIS AREA")
                          : put(put_num(put(o, "NOW WIN ALL "), (int)q->nf), " FIGHTS IN THIS AREA");
    o = put(o, cap ? "W" : "w");
    return q->nf == 1 ? put(o, "in the fight in this area!") : q->nf == 2 ? put(o, "in both fights in this area!")
                      : put(put_num(put(o, "in all "), (int)q->nf), " fights in this area!");
}

/* "Spray both Graffiti Stops!" / "Spray all 3 Graffiti Stops!" (cap: the first letter; upper: the radio's) */
static char *put_stops(char *o, const struct rd_goal *q, int cap, int upper)
{
    if (upper)
        return q->ns == 2 ? put(o, "NOW SPRAY BOTH GRAFFITI STOPS") : put(put_num(put(o, "NOW SPRAY ALL "), (int)q->ns), " GRAFFITI STOPS");
    o = put(o, cap ? "S" : "s");
    return q->ns == 2 ? put(o, "pray both Graffiti Stops!") : put(put_num(put(o, "pray all "), (int)q->ns), " Graffiti Stops!");
}

/* the radio text (0) / the GG-notebook line (1, nog: without the graffiti) of a goal */
char *rando_goal_text(char *o, int kind, int k, const struct rd_goal *q, int note, int nog)
{
    if (note && nog)
        return kind == G_TAPE ? put(o, "Grab the mystery tape!")
             : kind == G_DEFAULT ? put(o, "Grab all 3 default souls!")
             : kind == G_RANDOM ? put_soul_no(put(o, "Find default soul "), (int)q->ids[k], 0)
             : kind == G_CHAL ? put(put_chal(put(o, "Complete "), q, k, 0), " and collect the Graffiti Soul")
             : kind == G_UNLOCK ? put(o, "Unlock the secret character in this area!")
             : kind == G_FIGHTS ? put_fights(o, q, 1, 0)
             : kind == G_STOPS ? put_stops(o, q, 1, 0)
             : kind == G_SPECIAL ? put(o, "Unlock the Special Challenge and collect its Graffiti Soul!")
             : put(put_num(put(o, "Grab all "), (int)q->n), " graffiti souls!");
    /* (main 1 = the sewers' switches, 0360: "Spray the switches, then ...") */
    const char *first = q->main ? "Spray the switches, then " : "Spray it all, then ";
    if (kind == G_TAPE)
        return note ? put(put(o, first), "grab the tape!") : put(o, "NOW GRAB THE MYSTERY TAPE");
    if (kind == G_DEFAULT)
        return note ? put(put(o, first), "grab all 3 default souls!") : put(o, "NOW GRAB ALL 3 DEFAULT SOULS");
    if (kind == G_CHAL)
        return note ? put(put_chal(put(put(o, first), "complete "), q, k, 0), " and collect the Graffiti Soul")
                    : put(put_chal(put(o, "NOW COMPLETE "), q, k, 1), " AND COLLECT THE GRAFFITI SOUL");
    if (kind == G_UNLOCK)
        return note ? put(put(o, first), "unlock the secret character in this area!")
                    : put(o, "NOW UNLOCK THE SECRET CHARACTER IN THIS AREA");
    if (kind == G_FIGHTS)
        return note ? put_fights(put(put(o, first), ""), q, 0, 0) : put_fights(o, q, 0, 1);
    if (kind == G_STOPS)
        return note ? put_stops(put(o, first), q, 0, 0) : put_stops(o, q, 0, 1);
    if (kind == G_SPECIAL)
        return note ? put(put(o, first), "unlock the Special Challenge and collect its Graffiti Soul!")
                    : put(o, "NOW UNLOCK THE SPECIAL CHALLENGE AND COLLECT ITS GRAFFITI SOUL");
    if (kind == G_RANDOM) {
        o = note ? put(put(o, first), "find default soul ") : put(o, "NOW FIND DEFAULT SOUL ");
        return put_soul_no(o, (int)q->ids[k], !note);
    }
    if (kind == G_ALL) {
        o = note ? put(put(o, first), "grab ") : put(o, "NOW GRAB ALL ");
        o = put_num(o, (int)q->n);
        return put(o, note ? " souls!" : " GRAFFITI SOULS");
    }
    *o = 0;
    return o;
}

/* word wrap (user, IG59g: the challenge-soul goal's lines ran off the screen): the game's text draw (fn_3d5d0 ->
 * the glyph loop fn_3cf20) breaks a line at "$n"; a break before a word that would pass w visible characters
 * ($c<d> colour codes don't count); with page, every page-th break is "$a$r" (the radio box's next page) */
#define WRAP_NOTE 40
#define WRAP_RADIO 28
static char *wrap(char *o, const char *s, int w, int page)
{
    int col = 0, lines = 1;
    while (*s) {
        const char *e = s;
        int n = 0;
        while (*e && *e != ' ') {
            if (e[0] == '$' && e[1] == 'c' && e[2]) { e += 3; continue; }
            e++, n++;
        }
        if (col && col + 1 + n > w) {
            o = put(o, page && lines % page == 0 ? "$a$r" : "$n");
            lines++;
            col = 0;
        } else if (col) {
            *o++ = ' ';
            col++;
        }
        while (s < e)
            *o++ = *s++;
        col += n;
        while (*s == ' ')
            s++;
    }
    *o = 0;
    return o;
}

/* the level-start banners of the goal missions' "spray every tag" texts (node 239: args[1] = the English
 * string; the centre-screen one is a type-192 message, goal | BANNER_MSG, its text ending "$r$e$r")
 * (rando_ingame.py banner_prep: a 64-byte slot each): the goal's GG-notebook text when randomized */
#define BANNER_MSG 0x8000
struct rd_banner { u16 mission, goal; u32 arg, slot; } rd_banners[64] = { { 0xFFFF, 0, 0, 0 } };

static void mission_banners(const struct rando_run *r, u8 *d, u32 m)
{
    for (int i = 0; i < 64 && rd_banners[i].mission != 0xFFFF; i++) {
        const struct rd_banner *b = &rd_banners[i];
        if (b->mission != m)
            continue;
        int g = b->goal & ~BANNER_MSG, k, nog, kind = rando_goal(r, g, &k, &nog);
        if (kind == G_GRAFFITI)
            continue;
        char t[96], u[96];
        const char *end = b->goal & BANNER_MSG ? "$r$e$r" : "";
        rando_goal_text(u, kind, k, &rd_goals[g], 1, nog);
        wrap(t, u, WRAP_NOTE, 0);
        int n = 0, e = 0;
        while (end[e]) e++;
        while (t[n] && n < 95 - e)   /* (the build's slot: 96 bytes) */ { d[b->slot + n] = (u8)t[n]; n++; }
        for (int i = 0; i < e; i++) d[b->slot + n++] = (u8)end[i];
        d[b->slot + n] = 0;
        wr32le(d + b->arg, b->slot);
    }
}

static void mission_goals(const struct rando_run *r, u8 *d, u32 m)
{
    for (int g = 0; g < 12 && rd_goals[g].mission != 0xFFFF; g++) {
        const struct rd_goal *q = &rd_goals[g];
        if (q->mission != m)
            continue;
        int k, nog, kind = rando_goal(r, g, &k, &nog);
        u32 n = 2;
        u8 *a = d + q->and_a;
        if (kind == G_TAPE)
            wr32le(a + 4 * n++, q->tape);
        else if (kind == G_DEFAULT) {
            for (u32 i = 5; i < 8 && i < q->n; i++)
                wr32le(a + 4 * n++, q->T[i]);
        } else if (kind == G_RANDOM || kind == G_CHAL)
            wr32le(a + 4 * n++, q->T[k]);
        else if (kind == G_ALL)
            for (u32 i = 0; i < q->n; i++)
                wr32le(a + 4 * n++, q->T[i]);
        else if (kind == G_UNLOCK)
            wr32le(a + 4 * n++, q->unl);
        else if (kind == G_FIGHTS) {
            for (u32 i = 0; i < q->nf && i < 4; i++)
                wr32le(a + 4 * n++, q->fights[i]);
            if (q->gate[0])   /* (99th Street: Hayashi's chain armed by the radio, not the graffiti step) */
                wr32le(d + q->gate[0], q->gate[1]);
        } else if (kind == G_STOPS)
            wr32le(a + 4 * n++, q->stopf);
        else if (kind == G_SPECIAL)
            wr32le(a + 4 * n++, q->T[4]);
        if (kind == G_GRAFFITI)
            return;   /* (the file's own: vanilla) */
        wr32le(d + q->and_cnt, n);
        if (nog) {   /* the AND's S and the soul checks' input S -> D (off until the story starts); no radio */
            wr32le(a, q->D);
            if (q->armed) {   /* (the sewers, user IG61: 0360's story only goes on after the first switch (condition 12
                               * [0, 0, 1] -> cutscene 44, groups 2 / 3, radio 45); count 0 = no switch needed, and the
                               * AND waits for that step's save flag 0xef9) */
                for (int i = 0; i < 2; i++)
                    if (q->first[i])
                        wr32le(d + q->first[i], 0);
                wr32le(a, q->armed);
            }
            for (u32 i = 0; i < q->n && i < 8; i++)
                wr32le(d + q->tin[i], q->D);
            return;
        }
        wr32le(d + q->msg_in, q->S);
        char t[96];
        rando_goal_text(put(t, q->main ? "$c5SWITCHES DONE! " : "$c5GRAFFITI DONE! "), kind, k, q, 0, 0);
        put(wrap((char *)d + q->text, t, WRAP_RADIO, 2), "$c1$r$e$r");
        return;
    }
}

/* street challenges (Street challenges "Random amounts", user): per level (stream (seed, chal, stage))
 * the grind combo / air combo / tricks / points targets of challenges 1-4 (mission_extras.challenges:
 * condition 34 [19] float N at +28, 34 [20] float N - 1, 6 [N] / 3 [N] at +24) from the level's own
 * ranges (user: per level, so they stay completable; rando_ingame.py CHAL_RANGES; points in 10,000s;
 * a level without ranges stays vanilla); the Start-menu names (the English name table's fields, as
 * goal_notes) follow at New Game / Load */
#define CHAL_STAGES 48
struct rd_chal { u16 mission, stage; u32 off[5]; } rd_chals[192] = { { 0xFFFF, 0, { 0 } } };
/* per stage, kinds grind, air, tricks, points, points 2 (the 5th challenge when it is a 2nd points target:
 * the two Sewage levels, stages 21 / 23; its name in the row's route field) */
u32 rd_chal_van[CHAL_STAGES][5] = { { 0 } };   /* vanilla targets; [0] = 0: no challenges */
u32 rd_chal_row[CHAL_STAGES][5] = { { 0 } };   /* the name fields' addresses (0: no row / no points 2) */
u32 rd_chal_ptr[CHAL_STAGES][5] = { { 0 } };   /* their vanilla strings */
static char rd_chal_name[CHAL_STAGES][5][24];
u8 rd_chal_lo[2][CHAL_STAGES][5] = { { { 0 } } }, rd_chal_hi[2][CHAL_STAGES][5] = { { { 0 } } };   /* [Difficulty: 0 Normal (CHAL_RANGES_NORMAL), 1 Hard (CHAL_RANGES)]; hi[0] = 0: no ranges; hi[4] = 0: no points 2 */

/* Street challenges "Random amounts": the ranges by Difficulty (user, 2026-11-21): Normal ~half of vanilla to slightly
 * over it (air -1 / vanilla / +1), Hard vanilla and up */
#define CHAL_ON(r) ((r)->opt[F_CHAL])

/* 0: the level keeps its vanilla targets; v[4] = 0: no points 2 */
int rando_chal_values(const struct rando_run *r, u32 st, u32 *v)
{
    const u32 d = r->opt[F_DIFF] ? 1 : 0;
    if (st >= CHAL_STAGES || !rd_chal_hi[d][st][0])
        return 0;
    rando_init(r->seed, F_CHAL, st);
    for (int k = 0; k < 5; k++)
        v[k] = k == 4 && !rd_chal_hi[d][st][4] ? 0
             : rd_chal_lo[d][st][k] + below((u32)(rd_chal_hi[d][st][k] - rd_chal_lo[d][st][k] + 1));
    v[3] *= 10000;
    v[4] *= 10000;
    return 1;
}

static void mission_chals(const struct rando_run *r, u8 *d, u32 m)
{
    if (!CHAL_ON(r))
        return;
    for (int i = 0; i < 192 && rd_chals[i].mission != 0xFFFF; i++) {
        const struct rd_chal *c = &rd_chals[i];
        if (c->mission != m || c->stage >= CHAL_STAGES)
            continue;
        u32 v[5];
        if (!rando_chal_values(r, c->stage, v))
            return;
        union { float f; u32 u; } g = { (float)v[0] }, a = { (float)(v[1] - 1) };
        wr32le(d + c->off[0] + 28, g.u);
        wr32le(d + c->off[1] + 28, a.u);
        wr32le(d + c->off[2] + 24, v[2]);
        wr32le(d + c->off[3] + 24, v[3]);
        if (v[4] && c->off[4])
            wr32le(d + c->off[4] + 24, v[4]);
        return;
    }
}

static void chal_names(void)
{
    for (u32 st = 0; st < CHAL_STAGES; st++) {
        if (!rd_chal_van[st][0] || !rd_chal_row[st][0])
            continue;
        u32 v[5];
        int on = rando_cur.active && CHAL_ON(&rando_cur) && rando_chal_values(&rando_cur, st, v);
        for (int k = 0; k < 5; k++) {
            char *o = rd_chal_name[st][k];
            if (!rd_chal_row[st][k])
                continue;
            if (!on || (k == 4 && !v[4])) {
                *(u32 *)rd_chal_row[st][k] = rd_chal_ptr[st][k];
                continue;
            }
            if (k == 0) put_num(put(o, "Grind Combo x "), (int)v[0]);
            else if (k == 1) put_num(put(o, "Air Combo x "), (int)v[1]);
            else if (k == 2) put(put_num(o, (int)v[2]), " TRICKS");
            else put_num(o, (int)v[k]);
            *(u32 *)rd_chal_row[st][k] = (u32)o;
        }
    }
}

/* the GG-notebook lines (New Game / Load) */
static void goal_notes(void)
{
    for (int g = 0; g < 12 && rd_goals[g].mission != 0xFFFF; g++) {
        const struct rd_goal *q = &rd_goals[g];
        int k, nog, kind = rando_goal(&rando_cur, g, &k, &nog);
        if (!q->row_va)
            continue;
        if (kind == G_GRAFFITI) {
            *(u32 *)q->row_va = q->row_ptr;
        } else {
            char t[96];
            rando_goal_text(t, kind, k, q, 1, nog);
            wrap(rd_goal_note[g], t, WRAP_NOTE, 0);
            *(u32 *)q->row_va = (u32)rd_goal_note[g];
        }
    }
}
