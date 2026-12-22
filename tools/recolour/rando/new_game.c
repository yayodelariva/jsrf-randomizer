/* New Game: the starter, Test Run unlocks, the tutorial's lesson. A part of rando.c, which includes them all in order (one unit). */

/* ---- New Game / Load / saving ---- */
#define SAVE_STATE ((u8 *)0x1effb0)
#define UNLOCK_TABLE ((int *)0x21c1fc)
typedef void (__attribute__((thiscall)) *slot_set_t)(void *game, u32 slot, u32 value);
#define GAME_SLOT_SET ((slot_set_t)0x127c0)

/* GW10: Clutch's round's scoreboard = the VS portrait one (fn_10c2b0, built for the HUD bits 0x6600000: our +8 has 0x400000);
 * it shows game slot 0x1b6's kind (3 = Graffiti Wars: the tag manager's scores (fn_3e830); 2 / 5 flags) in slot 0x1ba's
 * layout. The story sets them only for its flag / tag battles (fn_ff100: 0x1b6 5 / 6, 0x1bc 1, 0x1bd-0x1bf 0, 0x1ba 4 / 1),
 * so at the round's load: 3 and the story flag battle's rest (the player's side against the rival's) */
void gw_slots(u32 m)
{
    if (!rando_cur.active)
        return;
    for (u32 k = 0; k < rd_gw.n && k < 3; k++)
        if (rd_gw.f[k].m == m) {
            GAME_SLOT_SET(GAME_PTR, 0x1b6, 3);
            GAME_SLOT_SET(GAME_PTR, 0x1bc, 1);
            GAME_SLOT_SET(GAME_PTR, 0x1bd, 0);
            GAME_SLOT_SET(GAME_PTR, 0x1be, 0);
            GAME_SLOT_SET(GAME_PTR, 0x1bf, 0);
            GAME_SLOT_SET(GAME_PTR, 0x1ba, 4);
        }
}

/* a gang's graffiti with the gang, however it was unlocked (user 2026-12-22: No. 120 can't be had when Zero Beat is the starter or
 * a challenge's unlock). The game gives Poison Jam's, the Immortals' and Zero Beat's five only on the Test Run results that
 * unlock them (fn_11a8b0, tables 0x21c234 / 0x21c248 / 0x21c25c, pause list positions 12 / 14 / 19). At every mission read, so
 * saves made before get theirs too. Only the collected list (+0xf8), not the copy the story's soul gates count (+0x118,
 * condition 29: 0250 25, 0700 40): a starter gang doesn't open them early. */
static void gang_graffiti(void)
{
    static const u8 pos[3] = { 12, 14, 19 };
    if (!rando_cur.active)
        return;
    for (int g = 0; g < 3; g++) {
        u32 c = ((const u32 *)0x21c450)[pos[g]];
        if (!(*(u32 *)(SAVE_STATE + 0x14) >> (c & 31) & 1))
            continue;
        for (int i = 0; i < 5; i++) {
            u32 id = ((const u32 *)0x21c234)[5 * g + i];
            ((u32 *)(SAVE_STATE + 0xf8))[id >> 5 & 7] |= 1u << (id & 31);
        }
    }
}

u32 rando_starter(const struct rando_run *r)
{
    int n = pool_len(rd_starters);
    rando_init(r->seed, F_STARTER, 0);
    return n ? rd_starters[below((u32)n)] : 6;
}

void rando_testrun_table(const struct rando_run *r, int *out)
{
    u8 map[32];
    rando_unlock_map(r, map);
    for (int L = 0; L < 14; L++) {
        int p = rd_unlock_table[L];
        out[L] = p;
        if (p < 0 || !r->active || (!r->opt[F_UNLOCKS] && !start_swaps(r)))
            continue;
        int c = map[rd_char_list[p]];
        for (int q = 0; q < 24; q++)
            if (rd_char_list[q] == c)
                out[L] = q;
    }
}

/* tag battles: battle i's file this seed (one of its levels; the battle's own = vanilla) */
u32 rando_tagb_file(const struct rando_run *r, int i)
{
    rando_init(r->seed, rd_tagb[i].feat, rd_tagb[i].battle);
    return rd_tagb[i].file[below(rd_tagb[i].n)];
}

/* hook 0x53fb0 (fn_53fb0(k), thiscall on the mission: take exit record k, [[obj+0x1040]+0x194] + 68 k):
 * a tag / flag battle's or Death Ball round's entrance -> the seed's level's file. Returns k (the record is
 * changed in place) */
typedef void (__attribute__((thiscall)) *signals_t)(void *st, const u32 *list, u32 n);
#define SIGNALS_APPLY ((signals_t)0x39d80)

/* Garage tutorial = one of Roboy's lessons (user, 2026-11-04; docs/roboy_tutorials.md): New Game loads the seed's pick of
 * vanilla 0101 and 3401-3412 (3400 is the vanilla tutorial's copy, user) by the story's slots (2 = chapter 34, 3 = lesson; the save's chapter stays 1). A lesson's end
 * is exit (254, 0, 0), back to a menu that isn't there: while rd_lesson is on it becomes (252, 196, 0) in chapter 1 =
 * the opening's cutscenes 0196, as 0101's end (user), then its own exit to the Garage 0100, with the flags Skip Garage
 * tutorial sets. 252, not 0101's 253: no progress call with the lesson's level in the mission. rd_lesson is off when
 * the same lesson runs later from Roboy's menu, whose exit stays vanilla. 3409's demo exit (251, 3413) stays too. */
u32 rd_tut_cycle = 0;   /* (test spec "tut_cycle": each New Game takes the next of the 13, vanilla first) */
static const u32 tut_done[] = { 0x1 | 0x80000, 0x11 | 0x80000, 0xa | 0x80000, 0xc03 | 0x80000,
                                0xe13 | 0x80000, 0xe3b | 0x80000, 0xe2b | 0x80000 };

/* 0 = vanilla 0101, n = lesson 3400 + n */
u32 rando_tutorial_pick(const struct rando_run *r)
{
    if (!r->opt[F_TUTORIAL])
        return 0;
    rando_init(r->seed, F_TUTORIAL, 1);
    return below(13);
}

static u32 lesson_exit(u8 *obj, u32 k)
{
    u8 *ms = *(u8 **)(obj + 0x1040);
    u8 *recs = ms ? *(u8 **)(ms + 0x194) : 0;
    if (!recs || k >= *(u32 *)(ms + 0x198) || rd32le(recs + 68 * k) != 254)
        return k;
    wr32le(recs + 68 * k, 252);
    wr32le(recs + 68 * k + 4, 196);
    wr32le(recs + 68 * k + 8, 0);
    *(u32 *)(obj + 0x4c) = 1;   /* (an exit keeps the chapter: exits.md) */
    GAME_SLOT_SET(GAME_PTR, 2, 1);
    /* the chapter flags (bank 1, save_state +0x18 .. +0x58) the lesson left are cleared, as a New Game's are before 0101
     * (user, 2026-11-18, seed 000001 = Handplant 3409: its demo 3413's end sets +0x51 (demo seen), which Dogenzaka 0110
     * reads as Beat's race won: exit 5 to the cop fight 0113 right on entering; the only lesson flag in bank 1) */
    for (int i = 0; i < 0x40; i++)
        SAVE_STATE[0x18 + i] = 0;
    SIGNALS_APPLY(SAVE_STATE, tut_done, 7);
    rd_lesson = 0;
    return k;
}
