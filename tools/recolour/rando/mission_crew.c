/* The characters in a mission: unlock spots, the opening, radio faces, gangs. A part of rando.c, which includes them all in order (one unit). */

static void mission_unlocks(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_UNLOCKS] && !start_swaps(r))
        return;
    u8 map[32];
    rando_unlock_map(r, map);
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {
        const struct rd_site *s = &rd_sites[i];
        if (s->mission != m)
            continue;
        u8 *p = d + s->offset;
        if (s->kind == SITE_UNLOCK) {
            if (rd32le(p) == s->value)
                wr32le(p, map[s->value]);
        } else if (r->opt[F_UNLOCKS] && (s->kind == SITE_RIVAL || s->kind == SITE_SPOT)
                   && map[s->value] != s->value) {
            /* a rival (node 73) or a talk-spot challenger (spot character entry [0]) */
            if (rd32le(p) != s->value)
                continue;
            u8 c = map[s->value];
            wr32le(p, c);
            if (!(load_free(m, s->value) && replace_load(d, 2, s->value, c)))
                add_char_load(d, m, c);
            if (c < 24 && s->value < 24 && has_load(d, 13, rd_char_icon[s->value]))   /* the HUD icon too (Jazz in Death Ball; user) */
                add_load(d, m, 13, rd_char_icon[c]);
        } else if (r->opt[F_UNLOCKS] && s->kind == SITE_CSCENE && map[s->value] != s->value && has_load(d, 2, s->value)) {
            /* a challenger in the mission's event scenes only (Cube in the Bottom Point's Chapter 3 scenes 0370 e046 / e047;
             * user 2026-12-12): its model; rando_event_edit swaps the actor, talk_speakers its lines */
            u8 c = map[s->value];
            if (!(load_free(m, s->value) && replace_load(d, 2, s->value, c)))
                add_char_load(d, m, c);
        }
    }
}

/* the opening (0196, after the Garage tutorial: scenes e202 / e203 with Corn, Gum and Yoyo): a random starter plays
 * Yoyo's part. Yoyo as the player shares his model with the scenes'; a starter next to the scenes' Yoyo was ~1 MB more
 * and 0196's stage chunk (Stg08_05.dat, 2140 KB) failed to load: the disc error (user, IG61c, seed 0332f94e) */
#define OPENING 196
static int opening_char(const struct rando_run *r, u32 m)
{
    if (m != OPENING || !r->active || !r->opt[F_STARTER])
        return -1;
    u32 s = rando_starter(r);
    return s != 6 ? (int)s : -1;
}

/* who plays vanilla character c in mission m's scenes, talks and model loads: the starter Yoyo in the opening; the
 * crew's picks Corn / Gum in the Garage tutorial 0101, the opening and the finale 0811 / 0812 (e100); else -1 */
static int crew_char(const struct rando_run *r, int k);
static int cast_char(const struct rando_run *r, u32 m, u32 c)
{
    if (!r->active || !r->opt[F_STARTER])
        return -1;
    if (c == 6)
        return opening_char(r, m);
    if ((c == 1 || c == 2) && (m == 101 || m == OPENING || m == 811 || m == 812))   /* (+ the finale's e100: Corn) */
        return crew_char(r, (int)c - 1);
    if (c == ROBOY)   /* (Roboy's part: where he stands, SITE_CREW) */
        for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++)
            if (rd_sites[i].mission == m && rd_sites[i].kind == SITE_CREW)
                return crew_char(r, 2);
    return -1;
}

static int cast_any(const struct rando_run *r, u32 m)
{
    return cast_char(r, m, 6) >= 0 || cast_char(r, m, 1) >= 0 || cast_char(r, m, 2) >= 0 || cast_char(r, m, ROBOY) >= 0;
}

/* Roboy's part: his talk-spot entries (SITE_CREW) -> the pick, his model load (2, 19) -> the pick's (every Roboy entry
 * of those missions is one: no other use of his model there) */
static int unlock_into(const struct rando_run *r, u32 m, u32 c);
static int list_pos(u32 c);
static const u8 speaker_of[24];
static int speaker(u32 c)
{
    int p = list_pos(c);
    return p >= 0 && p < 24 ? speaker_of[p] : -1;
}

/* SITE_RADIO (user, IG71: the radio portraits stayed Gum's / Roboy's): a radio message (node 191) whose portrait,
 * args[7] (a speaker index: the icon Media\Disp\charicon\char<nn>.dat, load (13, nn)), is a crew member's: Gum's (1)
 * in 0101, Roboy's (35) in the Garages and the move tutorials -> the pick's, and its icon load follows */
static void mission_radio(const struct rando_run *r, u8 *d, u32 m)
{
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {
        const struct rd_site *e = &rd_sites[i];
        int z = e->mission == m && e->kind == SITE_RADIO ? cast_char(r, m, e->value) : -1;
        int a = speaker(e->value), b = z >= 0 ? speaker((u32)z) : -1;
        if (b < 0 || a < 0 || rd32le(d + e->offset) != (u32)a)
            continue;
        wr32le(d + e->offset, (u32)b);
        if (!replace_load(d, 13, (u32)a, (u32)b))
            add_load(d, m, 13, (u32)b);
    }
}

static void mission_crew(const struct rando_run *r, u8 *d, u32 m)
{
    int n = 0;
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {   /* (Roboy's spots, and Corn's / Gum's in 0101: a
                                                                               * spot whose character isn't loaded froze 0101's load, IG70) */
        const struct rd_site *e = &rd_sites[i];
        int z = e->mission == m && e->kind == SITE_CREW ? cast_char(r, m, e->value) : -1;
        if (z >= 0 && rd32le(d + e->offset) == e->value) {
            wr32le(d + e->offset, (u32)z);
            n += e->value == ROBOY;
        }
    }
    mission_radio(r, d, m);
    if (n && unlock_into(r, m, ROBOY))   /* (a challenger turned into Roboy there (Clutch at 0700's spot 25) keeps his model) */
        add_char_load(d, m, (u32)cast_char(r, m, ROBOY));
    else if (n)
        replace_load(d, 2, ROBOY, (u32)cast_char(r, m, ROBOY));
}

static void mission_opening(const struct rando_run *r, u8 *d, u32 m)
{
    for (u32 c = 1; c <= 6; c += c == 2 ? 4 : 1) {   /* (Corn, Gum, Yoyo) */
        int s = cast_char(r, m, c);
        if (s >= 0)
            replace_load(d, 2, c, (u32)s);
    }
}

/* the gangs' talk missions (their talk spots' crowd, e.g. Rapid 99 in 0250 before the flag battle
 * 0252; user) -> the encounter */
#define RD_GANG_KEYS 64
struct rd_gkey { u16 mission, encounter; u8 gang, pad[3]; } rd_gang_keys[RD_GANG_KEYS] = { { 0xFFFF, 0, 0, { 0 } } };

/* a tag battle's file in another level (rd_tagb) -> the battle, a talk mission -> its encounter: the
 * gang's pick is the encounter's */
static u32 gang_key(u32 m, u32 c)   /* (per gang: 0510 shows the three Death Ball teams; c 0xFF = any) */
{
    for (int i = 0; i < RD_GANG_KEYS && rd_gang_keys[i].mission != 0xFFFF; i++)
        if (rd_gang_keys[i].mission == m && (c == 0xFF || rd_gang_keys[i].gang == c))
            return rd_gang_keys[i].encounter;
    for (int i = 0; i < RD_TAGB && rd_tagb[i].battle != 0xFFFF; i++)
        for (int j = 0; j < rd_tagb[i].n; j++)
            if (rd_tagb[i].file[j] == m)
                return rd_tagb[i].battle;
    return m;
}

/* the character a gang (vanilla id v) is in mission m: one of the other 23 (stream (seed, gangs, the
 * encounter)) */
static u32 gang_char(const struct rando_run *r, u32 m, u32 v)
{
    if (r->opt[F_UNLOCKS]) {   /* the gang's stand-in of the unlock map: never a challenger's, the teammate's or the starter's (user) */
        u8 map[32];
        rando_unlock_map(r, map);
        return v < 32 ? map[v] : v;
    }
    rando_init(r->seed, F_GANGS, gang_key(m, v));
    u32 c = below(23);
    return c >= v ? c + 1 : c;
}

/* 1 when a challenger swapped in mission m (Character unlocks) became c: c's model is that challenger's now too */
static int unlock_into(const struct rando_run *r, u32 m, u32 c)
{
    if (!r->opt[F_UNLOCKS])
        return 0;
    u8 map[32];
    rando_unlock_map(r, map);
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++)
        if (rd_sites[i].mission == m && (rd_sites[i].kind == SITE_RIVAL || rd_sites[i].kind == SITE_SPOT || rd_sites[i].kind == SITE_CSCENE)
            && rd_sites[i].value != c && map[rd_sites[i].value] == c)
            return 1;
    return 0;
}

/* rival gangs (user): the encounters with Poison Jam (Shibuya 0121, Chuo 0232, Rokkaku-dai 0242, the
 * Bottom Point 0371), Rapid 99 (99th Street 0252) and the Immortals (0472, Highway Zero 0481, 99th
 * Street 0756 / 0956): their node 73 / 79 [slot, id] sites (SITE_GANG) get one of the other 23
 * characters (stream (seed, gangs, mission): the whole gang the same), its model in place of the
 * vanilla one where nothing unswapped uses that (SITE_FREE; its scenes are swapped too), else next to it */
static void mission_gangs(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_GANGS])
        return;
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {
        const struct rd_site *s = &rd_sites[i];
        if (s->mission == m && s->kind == SITE_GSCENE && has_load(d, 2, s->value)) {   /* a gang in the mission's event scenes only (0370 e046 ...): its model */
            u32 c = gang_char(r, m, s->value);
            if (!(load_free(m, s->value) && !unlock_into(r, m, s->value) && replace_load(d, 2, s->value, c)))
                add_char_load(d, m, c);
        }
        if (s->mission != m || s->kind != SITE_GANG || rd32le(d + s->offset) != s->value)
            continue;
        u32 c = gang_char(r, m, s->value);
        wr32le(d + s->offset, c);
        /* (its model, in place of the gang's when free; none where the mission never loads the gang's: Poison Jam's spots in
         * Rhyth's 0340 / 0425 / 0630 / 0730 / 0830 have no (2, 12), so vanilla never shows them (user: no needless models)) */
        if (!has_load(d, 2, s->value))
            ;
        else if (!(load_free(m, s->value) && !unlock_into(r, m, s->value) && replace_load(d, 2, s->value, c)))
            add_char_load(d, m, c);
        if (c < 24 && has_load(d, 13, rd_char_icon[s->value]))   /* (user: 0252's HUD lost Rapid 99's icon) */
            add_load(d, m, 13, rd_char_icon[c]);
    }
}


/* the Death Ball radio (user, IG74: portraits and names stayed vanilla): who the character is there */
#define JAZZ 21
#define GARAM 8   /* (his halfpipe / Handplant test 0361's radio follows his stand-in too: user 2026-12-08) */
static int db_radio_char(const struct rando_run *r, u32 m, u32 c)
{
    if (c == JAZZ || c == GARAM) {   /* (the teammate: the practice 0515; Garam's halfpipe test 0361) */
        u8 map[32];
        if (!r->opt[F_UNLOCKS])
            return -1;
        rando_unlock_map(r, map);
        return map[c];
    }
    return r->opt[F_GANGS] ? (int)gang_char(r, m, c) : -1;
}

/* every `from` in the text at p -> `to`; the build's slot has room for the longest name per mention */
static void text_swap(u8 *p, const char *from, const char *to)
{
    static u8 old[1024];
    u32 n = 0, k = 0, fl = 0;
    while (p[n] && n < sizeof old - 1) {
        old[n] = p[n];
        n++;
    }
    old[n] = 0;
    while (from[fl])
        fl++;
    for (u32 i = 0; i < n; ) {
        u32 j = 0;
        while (j < fl && old[i + j] == (u8)from[j])
            j++;
        if (j == fl) {
            for (const char *t = to; *t; t++)
                p[k++] = (u8)*t;
            i += fl;
        } else {
            p[k++] = old[i++];
        }
    }
    p[k] = 0;
}

/* SITE_DBRADIO: a 191's portrait (args[7]: a speaker, the icon load (13, it)); SITE_DBTEXT: an English text naming them */
static void mission_db_radio(const struct rando_run *r, u8 *d, u32 m)
{
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {
        const struct rd_site *s = &rd_sites[i];
        if (s->mission != m || (s->kind != SITE_DBRADIO && s->kind != SITE_DBTEXT))
            continue;
        int z = db_radio_char(r, m, s->value);
        if (z < 0 || (u32)z == s->value)
            continue;
        if (s->kind == SITE_DBTEXT) {
            text_swap(d + s->offset, rd_names[s->value], rd_names[z]);
        } else {
            int a = speaker(s->value), b = speaker((u32)z);
            if (b >= 0 && rd32le(d + s->offset) == (u32)a) {
                wr32le(d + s->offset, (u32)b);
                add_load(d, m, 13, (u32)b);
            }
        }
    }
}
