/* The speakers of talks and cutscenes. A part of rando.c, which includes them all in order (one unit). */

static char *put_hex8(char *o, u32 v)
{
    for (int k = 28; k >= 0; k -= 4)
        *o++ = "0123456789abcdef"[v >> k & 15];   /* (lower case: b / d don't pass for 8 / 0, user) */
    *o = 0;
    return o;
}

/* a talk's speakers (TE<id>.bin, and the talk an event scene carries in its chunk 2): words 4-8 =
 * the page counts per language c[0..4], from word 9 the pages' line counts (sum c), then the
 * pages' speakers (sum c; pause-list positions, 0x21c450: Beat 0, Gum 1, Corn 2, Combo 3, Boogie
 * 4, ...: the name under the text). In mission m every speaker that is a challenger swapped
 * there (its rival / talk-spot sites, Unlocks "Shuffle + rivals") becomes the new character */
static int list_pos(u32 c)
{
    for (int q = 0; q < 24; q++)
        if (rd_char_list[q] == (int)c)
            return q;
    return -1;
}

/* pause-list position -> speaker (the XBE's table at 0x21c4b0; the speaker names 0x20c8bc: 0-18 =
 * the pause list up to Pots, then DJ K, police, ..., Zero Beat 34, Roboy 35, NT-3000 39, Gouji 40, A.KU.MU 41) */
static const u8 speaker_of[24] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18,
                                   34, 35, 39, 40, 41 };

/* a swap c -> nc into the speaker map (old speaker -> new; the first swap of a speaker wins). The map is applied
 * once, to the talk's original speakers: swapped one after another, two swaps chained (user: Jazz's Death Ball
 * slot as the Love Shockers, then the Love Shockers gang as A.KU.MU, spoke as A.KU.MU) */
static void swap_speaker(signed char *to, u32 c, u32 nc)
{
    int a = list_pos(c), z = list_pos(nc);
    if (a < 0 || z < 0 || a > 23 || z > 23)
        return;
    if (to[speaker_of[a]] < 0)
        to[speaker_of[a]] = (signed char)speaker_of[z];
}

/* the speakers of a talk in mission m: a swapped challenger's (Character unlocks) and a swapped gang's
 * (Rival gangs; user, IG59: Rapid 99's voice at 99th Street's talk spot) */
static void talk_speakers(const struct rando_run *r, u8 *t, u32 m)
{
    int open = cast_any(r, m);
    if (!(r->opt[F_UNLOCKS] || r->opt[F_GANGS] || open) || (m >= 1000 && !open) || rd32le(t) != 20)   /* (the move tutorials: Roboy's lines) */
        return;
    u32 n = 0;
    for (int k = 0; k < 5; k++)
        n += rd32le(t + 16 + 4 * k);
    if (n > 64)
        return;
    u8 map[32];
    signed char to[48];
    for (int k = 0; k < 48; k++)
        to[k] = -1;
    if (r->opt[F_UNLOCKS])
        rando_unlock_map(r, map);
    static const u8 crew[4] = { 1, 2, 6, ROBOY };
    for (int k = 0; open && k < 4; k++)   /* (the crew's lines: Yoyo's the starter's in the opening, Corn's / Gum's / Roboy's their picks') */
        if (cast_char(r, m, crew[k]) >= 0)
            swap_speaker(to, crew[k], (u32)cast_char(r, m, crew[k]));
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {
        const struct rd_site *s = &rd_sites[i];
        u32 c = s->value;
        if (s->mission != m)
            continue;
        if (r->opt[F_UNLOCKS] && (s->kind == SITE_RIVAL || s->kind == SITE_SPOT || s->kind == SITE_CSCENE) && map[c] != c)
            swap_speaker(to, c, map[c]);
        else if (r->opt[F_GANGS] && (s->kind == SITE_GANG || s->kind == SITE_GSCENE))
            swap_speaker(to, c, gang_char(r, m, c));
    }
    for (u32 p = 0; p < n; p++) {
        u32 v = rd32le(t + 36 + 4 * (n + p));
        if (v < 48 && to[v] >= 0)
            wr32le(t + 36 + 4 * (n + p), (u32)to[v]);
    }
}

/* the challengers' join talks (TE<id>.bin): id -> the vanilla character (Beat, Combo, Rhyth, Garam,
 * Boogie, Jazz, Soda, Cube, Clutch); their last English page is `"<name>" has joined you!$r$e$r` */
static const u16 join_talk[9][2] = { { 20, 0 }, { 34, 3 }, { 46, 4 }, { 67, 8 }, { 76, 9 },
                                     { 105, 21 }, { 107, 5 }, { 125, 10 }, { 138, 20 } };
#define TALK_ROOM 4000   /* (the read buffer is VirtualAlloc'd, 4 KB pages; these files are < 700 bytes) */

/* a talk event's buffer b (talk id): the join line names the character the unlock now gives.
 * The parser (fn_38530) splits pages by counting $r, so the line may grow: the tail is rewritten
 * with a 0 after it */
/* a talk's text old -> now (nn characters; the rest moves, a 0 after: the parser stops there) */
static void talk_replace(u8 *b, const char *old, const char *now, int nn)
{
    int lo = 0;
    while (old[lo]) lo++;
    for (int i = 0; i + lo < TALK_ROOM; i++) {
        int j = 0;
        while (j < lo && b[i + j] == (u8)old[j]) j++;
        if (j < lo)
            continue;
        int end = i + lo;
        while (end < TALK_ROOM && b[end]) end++;
        int rest = end - (i + lo);
        if (end >= TALK_ROOM || end - lo + nn >= TALK_ROOM)
            return;
        static u8 tmp[TALK_ROOM];
        for (int c = 0; c < rest; c++)
            tmp[c] = b[i + lo + c];
        for (int c = 0; c < nn; c++)
            b[i + c] = (u8)now[c];
        for (int c = 0; c < rest; c++)
            b[i + nn + c] = tmp[c];
        b[i + nn + rest] = 0;
        return;
    }
}

/* talk id's lines that name swapped characters (rd_nt_talks: a file's last pages first, so the offsets hold; the pages'
 * count stays, the parser counts $r) */
static void talk_names_in(const struct rando_run *r, u8 *b, u32 id, u32 m, u32 room)
{
    for (int i = 0; i < NT_TALKS && rd_nt_talks[i].id != 0xFFFF; i++) {
        const struct rd_nt_talk *t = &rd_nt_talks[i];
        u32 n = t->id == id ? nt_expand(r, m, rd_nt_txt + t->tpl, nt_buf) : 0, end = t->off + t->len;
        if (!n)
            continue;
        while (end < room && b[end]) end++;
        u32 rest = end - (t->off + t->len);
        if (end >= room || t->off + n + rest >= room)
            continue;
        u8 *s = b + t->off + t->len, *q = b + t->off + n;
        if (q > s)
            for (u32 k = rest; k--; )
                q[k] = s[k];
        else
            for (u32 k = 0; k < rest; k++)
                q[k] = s[k];
        q[rest] = 0;
        for (u32 k = 0; k < n; k++)
            b[t->off + k] = nt_buf[k];
    }
}

static void talk_names(const struct rando_run *r, u8 *b, u32 id, u32 m)
{
    talk_names_in(r, b, id, m, TALK_ROOM);
}

/* NT3 (user 2026-12-14: the cutscenes' subtitles name the randomized characters too; e010 first, a trial): the subtitles are
 * chunk 2 of the scene file, packed between its records (no room to grow). The read buffer is the whole file in VirtualAlloc'd
 * 4 KB pages, the chain of records ends at the file's size: the record + chunk are copied past the end, record 1 points at the
 * copy (its next = record 3 as before), and the names go in there. The loader follows its 12 records by their links (0x2ae5f-
 * 0x2af4b, no end check) and copies each page up to its $r (fn_29f50, the length from the text, not the chunk's header), then
 * frees the buffer. Not enough room in the last page: the vanilla text */
static void scene_names(const struct rando_run *r, u8 *b, u32 m)
{
    if (rd32le(b + 4) < 4)
        return;
    u32 ch[5], size = 0x10, n = rd32le(b + 4), id = 0;
    for (u32 k = 0; k < n; k++) {
        if (k < 4)
            ch[k] = size;
        size = rd32le(b + size + 4);
    }
    for (int i = 0; i < NT_SCENES && rd_nt_scenes[i].size; i++)
        if (rd_nt_scenes[i].size == size)
            id = rd_nt_scenes[i].id;
    if (!id)
        return;
    u32 r1 = ch[1], r2 = ch[2], r3 = ch[3], cap = (size + 0xFFFu) & ~0xFFFu, ln = r3 - r2;
    if (r3 <= r2 || size + ln + 0x40 > cap)
        return;
    int any = 0;
    for (int i = 0; i < NT_TALKS && rd_nt_talks[i].id != 0xFFFF; i++)
        any |= rd_nt_talks[i].id == id && nt_expand(r, m, rd_nt_txt + rd_nt_talks[i].tpl, nt_buf) != 0;
    if (!any)
        return;
    for (u32 k = 0; k < ln; k++)
        b[size + k] = b[r2 + k];
    wr32le(b + size, size + 0x10);
    wr32le(b + r1 + 4, size);
    talk_names_in(r, b + size + 0x30, id, m, cap - (size + 0x30));
}

/* Clutch souls (0700 / 0796; the page counts kept: the parser counts $r): TE123 (no soul yet) - its "go find 40 more
 * Graffiti Souls" page -> the soul and its area; TE127 (the soul delivered, user) - "collected this many" / "'em" / "these" -> "it" */
static void clutch_talk(const struct rando_run *r, u8 *b, u32 id)
{
    if (!rd_clutch.n || rd_clutch.n > 48)
        return;
    if (id == 127) {
        static const char now[] = "Heh... You actually collected$nit, huh.$rLemme see it real quick.$nThanks. I'll just take it...$r";
        talk_replace(b, "Heh... You actually collected$nthis many, huh.$rLemme see 'em real quick.$nThanks. I'll just take these...$r",
                     now, (int)sizeof now - 1);
        return;
    }
    rando_init(r->seed, F_CLUTCH, 0);
    char now[80];
    int nn = clutch_text(now, below(rd_clutch.n), 0);
    talk_replace(b, "Tell ya what... go find $g40$nmore Graffiti Souls.$r", now, nn);
}

void rando_talk_edit(const struct rando_run *r, u8 *b, u32 id, u32 m)
{
    if (!b || !r->active)
        return;
    talk_speakers(r, b, m);
    if ((id == 123 || id == 127) && r->opt[F_CLUTCH] && (m == 700 || m == 796))
        clutch_talk(r, b, id);
    talk_names(r, b, id, m);
    if (!r->opt[F_UNLOCKS] && !start_swaps(r))
        return;
    int c = -1;
    for (int k = 0; k < 9; k++)
        if (join_talk[k][0] == id)
            c = join_talk[k][1];
    if (c < 0)
        return;
    u8 map[32];
    rando_unlock_map(r, map);
    if (map[c] == c)
        return;
    static const char tail[] = "\" has joined you!$r$e$r";
    const char *old = rd_names[c], *now = rd_names[map[c]];
    int lo = 0;
    while (old[lo]) lo++;
    for (int i = 0; i + lo + 24 < TALK_ROOM; i++) {
        if (b[i] != '"')
            continue;
        int j = 0;
        while (j < lo && b[i + 1 + j] == (u8)old[j]) j++;
        if (j < lo)
            continue;
        int t = 0;
        while (tail[t] && b[i + 1 + lo + t] == (u8)tail[t]) t++;
        if (tail[t])
            continue;
        u8 *o = b + i + 1;
        for (int k = 0; now[k]; k++)
            *o++ = (u8)now[k];
        for (int k = 0; tail[k]; k++)
            *o++ = (u8)tail[k];
        *o = 0;
        return;
    }
}

/* hook 0x38973 (fn_38890 state 1: the talk file read, before fn_38530 parses it): obj = ebx */
void rando_talk(u8 *obj)
{
    rando_talk_edit(&rando_cur, *(u8 **)(obj + 0x750), *(u32 *)(obj + 0x1578), cur_mission());
}

/* event scenes (Media/Event/Event/eNNN.dat, MULT: u32 count at +4, records from +0x10, each
 * +4 = the next one's offset): a character actor is `..., 2, character id, 0` right before its
 * model's editor path "D:\\EventEditor\\...\\name.mdb" (beat.mdb 0, conbo.mdb 3, bis.mdb 4,
 * garam.mdb 8, cube.mdb 10, pjam.mdb 12). In a mission where a challenger is swapped (a rival or
 * talk-spot site of it), its scenes show the new character, whose model that mission loads */
#define EVENT_ROOM 0x10000
void rando_event_edit(const struct rando_run *r, u8 *b, u32 m)
{
    int open = cast_any(r, m);
    if (!b || !r->active || !(r->opt[F_UNLOCKS] || r->opt[F_GANGS] || open) || m >= 1000 || rd32le(b) != 0x544c554du)   /* "MULT" */
        return;
    u32 n = rd32le(b + 4), end = 0x10;
    for (u32 k = 0; k < n && k < 64 && end < EVENT_ROOM; k++)
        end = rd32le(b + end + 4);
    if (end > EVENT_ROOM)   /* (a big scene, e.g. e094 1.5 MB: the actors are in its first chunk; the file is read whole) */
        end = EVENT_ROOM;
    u8 map[32];
    if (r->opt[F_UNLOCKS])
        rando_unlock_map(r, map);
    static const char tag[] = "D:\\EventEditor\\";
    for (u32 o = 12; o + 16 < end; o++) {
        int t = 0;
        while (tag[t] && b[o + t] == (u8)tag[t]) t++;
        if (tag[t] || rd32le(b + o - 12) != 2 || rd32le(b + o - 4) != 0)
            continue;
        u32 c = rd32le(b + o - 8);
        if (c >= 32)
            continue;
        int swapped = 0, gang = 0;
        for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++) {
            swapped |= rd_sites[i].mission == m && rd_sites[i].value == c
                       && (rd_sites[i].kind == SITE_RIVAL || rd_sites[i].kind == SITE_SPOT || rd_sites[i].kind == SITE_CSCENE);
            gang |= rd_sites[i].mission == m && rd_sites[i].value == c && (rd_sites[i].kind == SITE_GANG || rd_sites[i].kind == SITE_GSCENE);
        }
        if (open && cast_char(r, m, c) >= 0)   /* (the crew: the starter as Yoyo, the picks as Corn / Gum) */
            wr32le(b + o - 8, (u32)cast_char(r, m, c));
        else if (r->opt[F_UNLOCKS] && swapped && map[c] != c)
            wr32le(b + o - 8, map[c]);
        else if (r->opt[F_GANGS] && gang)   /* (a swapped gang's scenes: Zero Beat's e094 in 0875; user, IG59c) */
            wr32le(b + o - 8, gang_char(r, m, c));
    }
    /* chunk 2 (record 2: +0 its NORM chunk; NORM +4 = 1 when it has data, the data at +0x20):
     * the scene's subtitles, a talk */
    u32 rec = 0x10;
    for (int k = 0; k < 2 && rec < end; k++)
        rec = rd32le(b + rec + 4);
    if (n > 2 && rec + 16 <= end) {
        u32 ch = rd32le(b + rec);
        if (ch + 0x20 + 36 + 4 * 64 < end && rd32le(b + ch + 4) == 1 && rd32le(b + ch + 0x20) == 20)
            talk_speakers(r, b + ch + 0x20, m);
    }
    scene_names(r, b, m);
}

/* hook 0x2ae5f (the event loader's state 1: the .dat read, before its chunks are parsed): obj = ebp */
void rando_event(u8 *obj)
{
    rando_event_edit(&rando_cur, *(u8 **)(obj + 0x750), cur_mission());
}
