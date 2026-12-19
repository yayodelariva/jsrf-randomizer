/* Characters' stats, tricks, the Garage's bars. A part of rando.c, which includes them all in order (one unit). */

/* archetypes: a character's stats block (<name>.bin, right after it is read: hooks 0x3227e
 * and 0x32e94) gets another archetype's values */
int rando_arch_pick(const struct rando_run *r, u32 c)
{
    if (c >= 24 || rd_arch_own[c] == 0xFF || rd_arch_count < 2)
        return -1;
    rando_init(r->seed, F_ARCH, c);
    int k = (int)below(rd_arch_count - 1);
    return k >= rd_arch_own[c] ? k + 1 : k;
}

/* Stat archetypes "Random per stat" (user, 2026-11-20): each stat on its own gets one of the distinct values the
 * archetypes have there, every value equally likely; stream (seed, archetypes, 0x100 + c). A movement set-1 field
 * (offset = the one before + 0x98) follows its set-0 pick: the set-1 value of the first archetype with that set-0 value */
static int rando_stat_mix(u32 c, u32 seed, u32 *out)
{
    if (c >= 24 || rd_arch_own[c] == 0xFF || rd_arch_count < 1)
        return 0;
    rando_init(seed, F_ARCH, 0x100 + c);
    u32 prev = 0;
    for (int i = 0; i < 96 && rd_arch_offs[i] != 0xFFFF; i++) {
        u32 v = rd_arch_vals[0][i];
        if (i > 0 && rd_arch_offs[i] == rd_arch_offs[i - 1] + 0x98u) {
            for (u32 a = 0; a < rd_arch_count; a++)
                if (rd_arch_vals[a][i - 1] == prev) {
                    v = rd_arch_vals[a][i];
                    break;
                }
        } else {
            u32 d[16], nd = 0;
            for (u32 a = 0; a < rd_arch_count; a++) {
                u32 x = rd_arch_vals[a][i], k = 0;
                while (k < nd && d[k] != x)
                    k++;
                if (k == nd)
                    d[nd++] = x;
            }
            v = d[below(nd)];
        }
        out[i] = v;
        prev = v;
    }
    return 1;
}

/* the stats character c gets in this run (raw, per rd_arch_offs entry): 0 = its own (Stat archetypes Vanilla, not playable) */
static int rando_char_vals(const struct rando_run *r, u32 c, u32 *out)
{
    if (!r->opt[F_ARCH])
        return 0;
    if (r->opt[F_ARCH] == 2)
        return rando_stat_mix(c, r->seed, out);
    int a = rando_arch_pick(r, c);
    if (a < 0)
        return 0;
    for (int i = 0; i < 96; i++)
        out[i] = rd_arch_vals[a][i];
    return 1;
}

/* the Garage's stat bars (user, 2026-11-20): Media\Disp\map\stage00.bin holds 24 rows (the Garage list's order, rd_char_list)
 * of 7 floats at rd_bar_off: stamina, G-stamina, spray (cans), graffiti (spray delay), accel, cornering, grind. Each bar of a
 * randomized character = the average vanilla bar of the characters with its stat value (rd_bar_key / rd_bar_val per bar,
 * stat rd_bar_stat = its rd_arch_offs index); a bar with a second stat (rd_bar_stat2, 0xFF none) keys on the pair
 * (rd_bar_key2): the cornering bar = air turn (turn_rate), then ground cornering (steer_slow) (vanilla: Beat 0.6/91 -> 0.72,
 * Garam 0.6/72 -> 0.58; user, 2026-11-21); the hook: fn_33b70 after the file is read and fixed up (0x35739) */
u32 rd_bar_off = 0;
u8 rd_bar_stat[8] = { 0 };
u8 rd_bar_stat2[8] = { 0 };
u8 rd_bar_n[8] = { 0 };
u32 rd_bar_key[7][32] = { { 0 } };
u32 rd_bar_key2[7][32] = { { 0 } };
u32 rd_bar_val[7][32] = { { 0 } };
u32 rd_bar_check[2] = { 0 };   /* (row 0's and row 23's first float, vanilla: the file is the one the build read) */

void rando_garage_bars(const struct rando_run *r, u8 *buf)
{
    if (!r->active || !r->opt[F_ARCH] || !rd_bar_off)
        return;
    u8 *t = buf + rd_bar_off;
    if (rd32le(t) != rd_bar_check[0] || rd32le(t + 23 * 28) != rd_bar_check[1])
        return;
    u32 v[96];
    for (int k = 0; k < 24; k++) {
        u32 c = (u32)rd_char_list[k];
        if (!rando_char_vals(r, c, v))
            continue;
        for (int b = 0; b < 7; b++)
            for (int j = 0; j < rd_bar_n[b]; j++)
                if (rd_bar_key[b][j] == v[rd_bar_stat[b]] && (rd_bar_stat2[b] == 0xFF || rd_bar_key2[b][j] == v[rd_bar_stat2[b]])) {
                    wr32le(t + 28 * k + 4 * b, rd_bar_val[b][j]);
                    break;
                }
    }
}

void rando_stage_disp(u8 *loader)
{
    u32 *stage = *(u32 **)(loader + 0x1688);
    u8 *buf = *(u8 **)(loader + 0x1698);
    if (stage && buf && *stage == 0)
        rando_garage_bars(&rando_cur, buf);
}

/* air tricks (Air tricks "Random", user; docs/tricks.md): item 3 of <name>.bin (the trick tables, resource
 * (1, c, 7): player +0x5c = +0x40) holds per trick number 2 trick ids (forward, backward); numbers 32-35 =
 * X presses 1-4, 36-39 = Y presses 1-4 (✔ TK4: the table decides the trick and its name, any body type).
 * Each of the 16 gets an id from its button's part of the pool (every id a vanilla character uses there), stream (seed, tricks, c) */
u8 rd_trick_pool[96] = { 0 };
u32 rd_trick_n = 0;
u32 rd_trick_nx = 0;   /* (the pool: the X ids, then the Y ids; 47 and 89 are in both) */

static u8 *bin_item(u8 *buf, int k)
{
    u32 o = 16;
    for (int i = 0; i < k; i++)
        o += 16 + rd32le(buf + o + 8);
    u8 *nb = buf + o + 16;
    return nb + rd32le(nb + 16);   /* (the NORM's first entry) */
}

/* the animations (user, IG74: the names changed, not the moves): a trick's motion is the character's own slot, by press and
 * variant (trick_slot, in the table's order; 0x20e910 maps the descriptors' 38-45, 85-92 to 117-132), and the id only names it.
 * RdTricks.bin (rando_ingame.trick_bank) holds per (id, word) a vanilla character's motion, TRICK_FULL bytes each; it is read over
 * the slot, in the .bin just loaded. A 6376-byte slot (no root rotation in vanilla) takes the first 6376 bytes: the entry's
 * least-moving bone's rotation is stored last, and that bone (rd_trick_drop) loses its track */
#define TRICK_FULL 6664u
#define TRICK_SHORT 6376u
u8 rd_trick_idx[150] = { 0 };    /* (id - 23) * 2 + word: its entry */
u8 rd_trick_drop[150] = { 0 };   /* per entry the bone to drop in a short slot (255: fits) */
u8 *rd_trick_mem = 0;            /* (the native check: the file's bytes) */
static const u8 trick_slot[16] = { 129, 117, 130, 118, 131, 119, 132, 120, 121, 125, 122, 126, 123, 127, 124, 128 };

static void bin_trick_motions(u8 *buf, const u8 *ids)
{
    u32 o = 16;
    for (int i = 0; i < 1; i++)
        o += 16 + rd32le(buf + o + 8);
    u8 *nb = buf + o + 16, *dst[16];
    u32 size[16], pos = 16;
    for (u32 k = 0; k <= 132; k++) {
        for (int i = 0; i < 16; i++)
            if (trick_slot[i] == k) {
                dst[i] = nb + rd32le(nb + pos);
                size[i] = rd32le(nb + pos + 8);
            }
        pos = rd32le(nb + pos + 4);
    }
    void *h = 0;
    if (!rd_trick_mem) {
        h = CreateFileA("D:\\Media\\Player\\RdTricks.bin", 0x80000000u, 1, 0, 3, 0x80, 0);
        if (bad_handle(h))
            return;
    }
    for (int i = 0; i < 16; i++) {
        u32 e = rd_trick_idx[(ids[i] - 23) * 2 + (i & 1)], n = size[i] < TRICK_FULL ? TRICK_SHORT : TRICK_FULL, done = 0;
        if (rd_trick_mem) {
            for (u32 b = 0; b < n; b++)
                dst[i][b] = rd_trick_mem[e * TRICK_FULL + b];
        } else {
            SetFilePointer(h, e * TRICK_FULL, 0, 0);
            ReadFile(h, dst[i], n, &done, 0);
        }
        if (n == TRICK_SHORT && rd_trick_drop[e] != 255) {
            u8 *bone = dst[i] + 8 + 16 * rd_trick_drop[e];
            wr32le(bone, rd32le(bone) & ~0x10u);
            wr32le(bone + 8, 0);
        }
    }
    if (h)
        CloseHandle(h);
}

static void bin_tricks(const struct rando_run *r, u8 *buf, u32 c)
{
    if (!r->opt[F_TRICKS] || !rd_trick_n || rd32le(buf) != 0x544c554du || rd32le(buf + 4) != 4)
        return;
    u8 *t = bin_item(buf, 3) + 0x40 + 8 * 32, ids[16];
    rando_init(r->seed, F_TRICKS, c);
    for (int i = 0; i < 16; i++) {   /* (user: a press draws from what any vanilla character has on that button) */
        ids[i] = i < 8 ? rd_trick_pool[below(rd_trick_nx)] : rd_trick_pool[rd_trick_nx + below(rd_trick_n - rd_trick_nx)];
        wr32le(t + 4 * i, ids[i]);
    }
    bin_trick_motions(buf, ids);
    /* grind tricks (user): item 3's first 6 words, a set 0-5 per stance: the first trick by each button and at the grind's start
     * (fn_a0490, fn_a0400, 0xa03c7); stream (seed, tricks, 0x100 + c) */
    u8 *g = bin_item(buf, 3);
    rando_init(r->seed, F_TRICKS, 0x100 + c);
    for (int i = 0; i < 6; i++)
        wr32le(g + 4 * i, below(6));
}

void rando_bin_apply(const struct rando_run *r, u8 *buf, u32 c)
{
    if (!r->active || c >= 24)
        return;
    bin_tricks(r, buf, c);
    if (!r->opt[F_ARCH] || !rd_arch_block[c])
        return;
    u8 *b = buf + rd_arch_block[c];
    if (rd32le(b + rd_arch_offs[0]) != rd_arch_check[c])
        return;
    u32 v[96];
    if (!rando_char_vals(r, c, v))
        return;
    for (int i = 0; i < 96 && rd_arch_offs[i] != 0xFFFF; i++)
        wr32le(b + rd_arch_offs[i], v[i]);
}

void rando_player_bin(u8 *loader)
{
    u8 *entry = *(u8 **)(loader + 0x1ec);
    u32 c = *(u32 *)(loader + 0x260) & 0xFF;
    if (entry && *(u8 **)(entry + 0x118))
        rando_bin_apply(&rando_cur, *(u8 **)(entry + 0x118), c);
}
