/* Graffiti spots. A part of rando.c, which includes them all in order (one unit). */

/* tags: a level shows 1 to all of its tag spots outside the Graffiti Stops, drawn from all of them whatever their vanilla
 * group (stream (seed, tags, level * 16 + the level's first chapter), chapter = the file's hundreds): a drawn tag keeps
 * group 0 / 1 (shown from the first visit), a group 2 one (Chapter 7 on) gets 0 or 1; the rest leave the tag list (their
 * object and .dat record stay). The Stops' group (the last) is kept. TK1 (user 2026-12-16: "graffiti gets unsprayed every
 * chapter, i want the randomizer to match the vanilla behaviour"): the same tags in every chapter, and they stay sprayed. Vanilla [V
 * code + data]: the save keeps them; in Chapters 7-9 the main levels' (4 groups) load list unsprays group 1 once (node 136
 * [1, 0], guard = a bank 2 flag per level: never again in 8 / 9) and shows group 2, its new tags: here 0 to all of the spots
 * not drawn yet (stream ... + 7). Was: a new draw and every tag unsprayed, each chapter (IG11) */
#define VAR_MARK 0x100   /* a size variant's list entry: word 0 = VAR_MARK | class (rando_ingame.py) */
static int popc(u32 x) { int n = 0; for (; x; x &= x - 1) n++; return n; }

static u32 tag_first(int lv)   /* (the level's first chapter) */
{
    u32 m = 100;
    while (m < 999 && rd_tag_set[m] != lv)
        m++;
    return m / 100;
}

/* grp[q]: 0 / 1 (the group a Chapter 7 tag gets), 2 (new in Chapter 7) or 0xFF (left out); size[q]: 0xFF = vanilla, else
 * the class of the variant the tag takes */
static void tag_plan(const struct rando_run *r, int lv, u32 ch, u8 *grp, u8 *size)
{
    const struct rd_tagl *L = &rd_tag_levels[lv];
    int n = L->n;
    u8 ord[TAG_IDS];
    rando_init(r->seed, F_TAGS, (u32)lv * 16 + tag_first(lv));
    int count = 1 + (int)below((u32)n);
    if (r->opt[F_TAGS] == 3)   /* "One spot (test)": a single tag, the draw's first, and one more from Chapter 7 (user: back for testing) */
        count = 1;
    for (int i = 0; i < n; i++)
        ord[i] = (u8)i;
    shuffle_u8(ord, n);
    for (int i = 0; i < n; i++)
        grp[i] = (u8)below(2);
    for (int i = 0; i < n; i++) {
        u32 vs = rd_tag_var[lv][i];
        size[i] = 0xFF;
        if (vs) {
            int k = (int)below((u32)(1 + popc(vs)));
            for (int c = 0; c < 8 && k; c++)
                if (vs >> c & 1 && --k == 0 && r->opt[F_TAGS] == 2)
                    size[i] = (u8)c;
        }
    }
    /* (the first `count` of the order that may show: a tag barred in any of Chapters 1-6 goes out, its place to the next one) */
    for (int k = 0; k < n; k++) {
        if (rd_tag_bar[lv][ord[k]] & 0x7F && !r->opt[F_DIFF])   /* (Difficulty Hard: barred tags in the pool, user 2026-11-21) */
            grp[ord[k]] = 0xFF;
        else if (count > 0)
            count--;
        else
            grp[ord[k]] = 0xFF;
    }
    if (ch < 7 || L->ng != 4)
        return;
    int left = 0;   /* (Chapter 7 on: the new ones) */
    for (int i = 0; i < n; i++)
        if (grp[i] == 0xFF && !(rd_tag_bar[lv][i] >> 7 && !r->opt[F_DIFF]))
            ord[left++] = (u8)i;
    rando_init(r->seed, F_TAGS, (u32)lv * 16 + 7);
    count = (int)below((u32)left + 1);
    if (r->opt[F_TAGS] == 3)
        count = left > 0;
    shuffle_u8(ord, left);
    for (int k = 0; k < count; k++)
        grp[ord[k]] = 2;
}

#define TAG_GROUPS 68
/* always (a run or not): the size variants leave the list; tags on: the chapter's draw */
static void mission_tags(const struct rando_run *r, u8 *d, u32 m)
{
    u32 lv = rd_tag_set[m];
    if (lv == 0xFF)
        return;
    const struct rd_tagl *L = &rd_tag_levels[lv];
    u32 table = rd32le(d + TAG_GROUPS), ng = rd32le(d + TAG_GROUPS + 4);
    if (ng != L->ng)
        return;
    u32 base = rd32le(d + table), total = 0;
    for (u32 k = 0; k < ng; k++) {
        if (rd32le(d + table + 8 * k) != base + 12 * total)
            return;   /* (not one contiguous list) */
        total += rd32le(d + table + 8 * k + 4);
    }
    if (total > 256)
        return;
    static u8 ents[256 * 12], eg[256], ek[256];
    u8 grp[TAG_IDS], size[TAG_IDS], vgroup[TAG_IDS];
    u32 have[TAG_IDS];   /* the variant classes this file has, per tag */
    int on = r->active && r->opt[F_TAGS], any = 0;
    for (int q = 0; q < L->n; q++) {
        have[q] = 0;
        vgroup[q] = 0xFF;
    }
    for (u32 k = 0, i = 0; k < ng; k++)
        for (u32 j = 0; j < rd32le(d + table + 8 * k + 4); j++, i++) {
            u8 *e = d + base + 12 * i;
            for (int b = 0; b < 12; b++)
                ents[12 * i + b] = e[b];
            ek[i] = (u8)k;
            u32 w0 = rd32le(e), gid = rd32le(e + 4);
            if (k + 1 < ng)
                for (int q = 0; q < L->n; q++)
                    if (L->ids[q] == gid) {
                        if (w0 & VAR_MARK) {
                            have[q] |= 1u << (w0 & 0xFF);
                            any = 1;
                        } else
                            vgroup[q] = (u8)k;
                    }
        }
    if (!on && !any)
        return;
    if (on)
        tag_plan(r, (int)lv, m / 100, grp, size);
    for (u32 i = 0; i < total; i++) {
        u8 *e = ents + 12 * i;
        u32 k = ek[i], w0 = rd32le(e), gid = rd32le(e + 4);
        int q = -1;
        for (int x = 0; x < L->n; x++)
            if (L->ids[x] == gid)
                q = x;
        eg[i] = 0xFF;
        if (k + 1 == ng)
            eg[i] = (u8)k;
        else if (w0 & VAR_MARK) {
            if (on && q >= 0 && grp[q] != 0xFF && size[q] == (w0 & 0xFF) && vgroup[q] != 0xFF) {
                wr32le(e, 0);
                eg[i] = (u8)(ng == 2 ? 0 : vgroup[q] < 2 && grp[q] != 2 ? vgroup[q] : grp[q]);
            }
        } else if (!on || q < 0)
            eg[i] = (u8)k;
        else if (grp[q] != 0xFF && !(size[q] != 0xFF && have[q] >> size[q] & 1))
            eg[i] = (u8)(ng == 2 ? 0 : k < 2 && grp[q] != 2 ? k : grp[q]);
    }
    u32 pos = base;
    for (u32 k = 0; k < ng; k++) {
        u32 cnt = 0;
        wr32le(d + table + 8 * k, pos);
        for (u32 i = 0; i < total; i++)
            if (eg[i] == k) {
                for (int b = 0; b < 12; b++)
                    d[pos + b] = ents[12 * i + b];
                pos += 12;
                cnt++;
            }
        wr32le(d + table + 8 * k + 4, cnt);
    }
    for (; pos < base + 12 * total; pos++)
        d[pos] = 0;
}

/* the save's tag states (save_state +0x178: 16 levels x 80 own ids x 8 bytes, all ones = never sprayed, 0x3aed0): kept from
 * chapter to chapter as vanilla since TK1 (the run's tag_mark, when a level was last cleared, has no use now; its place in
 * the save file stays) */
#define TAG_STATES ((u8 *)0x1effb0 + 0x178)

/* a goal mission loaded with every tag of its list already sprayed (a save between the last
 * tag and the goal: condition 8 only fires as a tag is sprayed, IG12) gets its S save flag
 * set here. Sprayed = the tag's layer bits all 0 in its save entry (3 bits per layer, the
 * layers = the tag object's sub-marker count +160: tiny / SS 1, S 3, M 6, L 10; from the
 * QS saves) */
static void goal_rescue(u32 m, const u8 *d)
{
    if (m >= 1000 || !rando_cur.active || !rando_cur.opt[F_GOALS])
        return;
    for (int g = 0; g < 12 && rd_goals[g].mission != 0xFFFF; g++) {
        const struct rd_goal *q = &rd_goals[g];
        int k, nog;
        if (q->mission != m || q->main || rando_goal(&rando_cur, g, &k, &nog) == G_GRAFFITI || nog)
            continue;   /* (the switches: no tag states to read; S, a save flag, is set as the last one is sprayed) */
        u32 lv = rd_tag_set[m];
        if (lv == 0xFF)
            return;
        u32 table = rd32le(d + TAG_GROUPS), ng = rd32le(d + TAG_GROUPS + 4);
        u32 upto = ng == 4 ? (m / 100 >= 7 ? 3 : 2) : 1, n = 0;   /* (the groups this chapter shows) */
        for (u32 gi = 0; gi < upto && gi < ng; gi++) {
            u32 st = rd32le(d + table + 8 * gi), cnt = rd32le(d + table + 8 * gi + 4);
            for (u32 j = 0; j < cnt; j++, n++) {
                const u8 *e = d + st + 12 * j;
                u32 gid = rd32le(e + 4), layers = rd32le(d + rd32le(e + 8) + 160);
                u32 mask = layers >= 11 ? 0xFFFFFFFFu : (1u << (3 * layers)) - 1;
                if (gid >= 80 || *(u32 *)(TAG_STATES + 0x280 * rd_tag_levels[lv].save + 8 * gid) & mask)
                    return;   /* (one not sprayed) */
            }
        }
        if (!n)
            return;
        u32 id = (q->S & 0x7FFFF) >> 3;
        *(u32 *)((u8 *)0x1effb0 + 0x98 + 4 * (id >> 5)) |= 1u << (id & 31);   /* (bank 3: fn_39b50) */
        return;
    }
}
