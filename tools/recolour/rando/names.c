/* The randomized characters' names in the English texts. A part of rando.c, which includes them all in order (one unit). */

/* ---- The names in the English lines (user 2026-12-14: "make all the text in the game reference the right randomized
 * characters"; talks, goals, radio) ----
 * The build's tables (tools/nametext.py): rd_nt_txt = templates (u32 mask of the vanilla characters named, u8 wrap width,
 * the text with slots: code 1 name, 2 its possessive, 3 / 4 the gang ("the Immortals", "the Gouji crew"; 4 at a
 * sentence's start), 5 / 6 their possessives, 7 a verb's two forms (each ended by 8); then 0x10 + the character); rd_nt_sites =
 * the missions' slots (the vanilla text, with room); rd_nt_talks = whole pages of a talk file, a file's last first. A line
 * none of whose characters is swapped stays vanilla's. */
#define NT_SITES 384
#define NT_TALKS 96   /* (64 until NT4's scene lines) */
#define NT_TXT 8192
#define NT_MAX 700
struct rd_nt_site { u16 mission, tpl; u32 offset; } rd_nt_sites[NT_SITES] = { { 0xFFFF, 0, 0 } };
struct rd_nt_talk { u16 id, off, len, tpl; } rd_nt_talks[NT_TALKS] = { { 0xFFFF, 0, 0, 0 } };
/* NT3: the event scenes with subtitle lines (id 0x8000 | scene in rd_nt_talks): known by the file's size (unique, the build
 * checks); size 0 ends the list */
#define NT_SCENES 16
struct rd_nt_scene { u32 size, id; } rd_nt_scenes[NT_SCENES] = { { 0, 0 } };
u8 rd_nt_txt[NT_TXT] = { 1 };

/* who vanilla character c is in mission m: a gang its pick (without Character unlocks only in its own encounters: the
 * pick changes from one to the next), Corn / Gum / Roboy their parts' picks, a challenger the unlock map's */
static u32 nt_who(const struct rando_run *r, u32 m, u32 c)
{
    if (c == 11 || c == 12 || c == 14 || c == 15 || c == 16 || c == 23) {
        if (!r->opt[F_GANGS])
            return c;
        if (r->opt[F_UNLOCKS])
            return gang_char(r, m, c);
        for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++)
            if (rd_sites[i].mission == m && rd_sites[i].value == c && (rd_sites[i].kind == SITE_GANG || rd_sites[i].kind == SITE_GSCENE))
                return gang_char(r, m, c);
        return c;
    }
    if (c == 1 || c == 2 || c == ROBOY) {
        int z = r->opt[F_STARTER] ? crew_char(r, c == ROBOY ? 2 : (int)c - 1) : -1;
        return z >= 0 ? (u32)z : c;
    }
    if (!r->opt[F_UNLOCKS])
        return c;
    u8 map[32];
    rando_unlock_map(r, map);
    return map[c];
}

static u32 nt_put(u8 *o, u32 n, const char *s)
{
    while (*s && n < NT_MAX - 1)
        o[n++] = (u8)*s++;
    return n;
}

/* $n at the last space before a line passes w ($c<d> 3 bytes, the other codes 2: no width; $n / $r / $a start a line) */
static u32 nt_wrap(u8 *o, u32 n, u32 w)
{
    u32 col = 0, spcol = 0;
    int sp = -1;
    for (u32 i = 0; i < n; ) {
        if (o[i] == '$' && i + 1 < n) {
            u8 k = o[i + 1];
            if (k == 'n' || k == 'r' || k == 'a') {
                col = 0;
                sp = -1;
            }
            i += k == 'c' ? 3 : 2;
            continue;
        }
        col++;
        if (o[i] == ' ') {
            sp = (int)i;
            spcol = col;
        } else if (col > w && sp >= 0 && n < NT_MAX - 1) {
            for (u32 j = n; j > (u32)sp + 1; j--)
                o[j] = o[j - 1];
            o[sp] = '$';
            o[sp + 1] = 'n';
            n++;
            i++;
            col -= spcol;
            sp = -1;
        }
        i++;
    }
    return n;
}

/* template t for mission m into o (NT_MAX): its length, 0 = nobody in it is swapped */
static u32 nt_expand(const struct rando_run *r, u32 m, const u8 *t, u8 *o)
{
    u32 mask = rd32le(t), w = t[4], n = 0;
    int any = 0;
    u8 who[24];
    for (u32 c = 0; c < 24; c++)
        if (mask >> c & 1) {
            who[c] = (u8)nt_who(r, m, c);
            any |= who[c] != c;
        }
    if (!any)
        return 0;
    for (t += 5; *t && n < NT_MAX - 1; ) {
        u32 k = *t;
        if (k > 7) {
            o[n++] = *t++;
            continue;
        }
        u32 c = who[(t[1] - 0x10) % 24];
        int many = c == 11 || c == 13 || c == 14 || c == 15;
        t += 2;
        if (k == 7) {
            for (int f = 0; f < 2; f++, t++)
                for (; *t && *t != 8; t++)
                    if (f == many && n < NT_MAX - 1)
                        o[n++] = *t;
            continue;
        }
        int gang = k >= 3, plain = c == 12 || c == 16 || c == 23;
        if (gang && !plain)
            n = nt_put(o, n, k == 4 || k == 6 ? "The " : "the ");
        n = nt_put(o, n, rd_names[c]);
        if (gang && c == 13)
            n = nt_put(o, n, "s");
        else if (gang && !plain && !many)
            n = nt_put(o, n, " crew");
        if (k == 2 || k >= 5)
            n = nt_put(o, n, o[n - 1] == 's' ? "'" : "'s");
    }
    return w ? nt_wrap(o, n, w) : n;
}

static u8 nt_buf[NT_MAX + 2];

static void mission_names(const struct rando_run *r, u8 *d, u32 m)
{
    for (int i = 0; i < NT_SITES && rd_nt_sites[i].mission != 0xFFFF; i++) {
        if (rd_nt_sites[i].mission != m)
            continue;
        u32 n = nt_expand(r, m, rd_nt_txt + rd_nt_sites[i].tpl, nt_buf);
        u8 *p = d + rd_nt_sites[i].offset;
        for (u32 k = 0; k < n; k++)
            p[k] = nt_buf[k];
        if (n)
            p[n] = 0;
    }
}
