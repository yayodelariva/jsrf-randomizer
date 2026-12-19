/* What a run changes in memory, the soul count, a chapter's start. A part of rando.c, which includes them all in order (one unit). */

static void apply_run(void)
{
    if (rd_unlock_table[0] != -2)
        rando_testrun_table(&rando_cur, UNLOCK_TABLE);
    xmus_probe();
    rando_music_table(&rando_cur, rd_music);
    int songs[3];
    rando_db_songs(&rando_cur, songs);
    for (int i = 0; i < 3; i++)   /* (codes 109-111: side B -1) */
        rd_music[18 + 2 * i] = songs[i];
    goal_notes();
    chal_names();
}

/* Start chapter n (test): the story chapter (save_state +4) and game slot 2 = n, level slot 3 = 96:
 * the game loads mssn<n>96, the chapter's opening (a chapter end: slot 4 = 0x60, fn_4f010 loads
 * (slot 2, slot 4)), with the earlier chapters' game flags and unlocks (rd_ch_flags) */
/* the souls collected: save +0xf8 (collected) and +0x118 (what condition 29 counts: collecting
 * sets both, 0x39e80; node 139 copies +0xf8 there, node 138 clears it), 256 bits each */
static u32 soul_count(u32 at)
{
    u32 n = 0;
    for (int i = 0; i < 8; i++)
        for (u32 v = *(u32 *)(SAVE_STATE + at + 4 * i); v; v &= v - 1)
            n++;
    return n;
}

static void souls_adjust(int delta)
{
    u32 *got = (u32 *)(SAVE_STATE + 0xf8), *gate = (u32 *)(SAVE_STATE + 0x118);
    int n = 0;
    while (n < 256 && rd_soul_ids[n] != 0xFF)
        n++;
    for (; delta > 0; delta--) {   /* the first id in story order not collected */
        int i = 0;
        while (i < n && got[rd_soul_ids[i] >> 5] >> (rd_soul_ids[i] & 31) & 1)
            i++;
        if (i == n)
            break;
        got[rd_soul_ids[i] >> 5] |= 1u << (rd_soul_ids[i] & 31);
        gate[rd_soul_ids[i] >> 5] |= 1u << (rd_soul_ids[i] & 31);
    }
    for (; delta < 0; delta++) {   /* the last one collected */
        int i = n - 1;
        while (i >= 0 && !((got[rd_soul_ids[i] >> 5] | gate[rd_soul_ids[i] >> 5]) >> (rd_soul_ids[i] & 31) & 1))
            i--;
        if (i < 0)
            break;
        got[rd_soul_ids[i] >> 5] &= ~(1u << (rd_soul_ids[i] & 31));
        gate[rd_soul_ids[i] >> 5] &= ~(1u << (rd_soul_ids[i] & 31));
    }
    rd_soul_shown = 180;
}

static void chapter_start(u32 n)
{
    u32 on[192], k = 0, done = n == 1 && rd_ch1_end ? 2 : n;   /* (ch1_end: Chapter 1 counted as done, the chapter still 1) */
    for (int i = 0; i < 192 && rd_ch_flags[2 * i] != 0xFFFF; i++)
        if (rd_ch_flags[2 * i] < done)
            on[k++] = rd_ch_flags[2 * i + 1] | 0x80000;
    *(u32 *)(SAVE_STATE + 4) = n;
    GAME_SLOT_SET(GAME_PTR, 2, n);
    GAME_SLOT_SET(GAME_PTR, 3, done != n ? 95 : 96);
    SIGNALS_APPLY(SAVE_STATE, on, k);
    u8 map[32];
    rando_unlock_map(&rando_cur, map);
    for (int i = 0; i < RD_SITES && rd_sites[i].mission != 0xFFFF; i++)
        if (rd_sites[i].kind == SITE_UNLOCK && rd_sites[i].mission / 100 >= 1 && rd_sites[i].mission / 100 < done)
            *(u32 *)(SAVE_STATE + 0x14) |= 1u << map[rd_sites[i].value];
    if (done < 10 && soul_count(0x118) < rd_ch_souls[done])   /* (the story's soul gates up to here) */
        souls_adjust((int)rd_ch_souls[done] - (int)soul_count(0x118));
    if (rd_clutch_test && n == 7 && rando_cur.opt[F_CLUTCH] && rd_clutch.n && rd_clutch.n <= 48) {   /* (test: Clutch's soul) */
        rando_init(rando_cur.seed, F_CLUTCH, 0);
        u32 id = rd_clutch.id[below(rd_clutch.n)];
        ((u32 *)(SAVE_STATE + 0xf8))[id >> 5] |= 1u << (id & 31);
        ((u32 *)(SAVE_STATE + 0x118))[id >> 5] |= 1u << (id & 31);
    }
}
