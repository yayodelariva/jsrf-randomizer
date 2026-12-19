/* Billboards. A part of rando.c, which includes them all in order (one unit). */

/* Billboards (Cosmetic, user, IG60g; docs/stage_textures.md): the 4 billboard sheets (512 x 512 DXT1 atlases) in the
 * stage chunk files; the build ships rd_bb_n variants of each (stage_tex.py variants: every ad slot a random ad
 * of all sheets' ads), the pixels only, as D:\Media\Stage\rdbb<id>_<vv>.bin. Hooks 0x364cb (fn_36280's state 7) and 0x366d8 (fn_36640, the levels' chunk loader, IG60h; state 1: chunk +0x1dc's file read into +0x1d8, before fn_6b390 parses it; obj = the loader, esi): every site of
 * that stage (+0x1d4: chapter digit << 16 | level digit, as fn_36210's name) and chunk gets the seed's variant read
 * over the sheet's pixels (the header checked first) */
#define RD_BB 48   /* (29 sites with 7 sheets) */
struct rd_bb { u8 stage, chunk, sheet, pad; u32 off; } rd_bb[RD_BB] = { { 0xFF } };
u32 rd_bb_id[8] = { 0 }, rd_bb_size[8] = { 0 }, rd_bb_w[8] = { 0 }, rd_bb_n = 0;   /* (rd_bb_w: the variants' width: a copy of another size is left alone, IG68) */   /* (per sheet: 5 since 99th Street, user) */

u32 rando_bb_variant(const struct rando_run *r, u32 sheet)
{
    rando_init(r->seed, F_BILLBOARDS, sheet);
    return rd_bb_n ? below(rd_bb_n) : 0;
}

/* (the billboards' diagnostic, IG60h (the BB line, off the debug block since IG60k; user): calls, the last call's +0x1d4 / chunk, the
 * active / option gate, sites of that stage + chunk, the header word there, headers ok, opens ok, the bytes read) */
u32 rd_bb_dbg[9];
u32 rd_bb_diag = 0;   /* (spec "bb_diag", test builds only: the BB line above MEM; user, IG66: 99th Street's fist sheet vanilla) */

/* a loaded file's billboard sites (stage st, chunk k: rd_bb) get the seed's variant read over their pixels */
static void bb_patch(u32 st, u32 k, u8 *buf)
{
    for (int i = 0; buf && i < RD_BB && rd_bb[i].stage != 0xFF; i++) {
        const struct rd_bb *e = &rd_bb[i];
        if (e->stage != st || e->chunk != k || e->sheet >= 8)   /* (was > 3: IG64's sheets 4-6 never loaded; user, 99th Street vanilla) */
            continue;
        rd_bb_dbg[4]++;
        rd_bb_dbg[5] = rd32le(buf + e->off);
        if (rd32le(buf + e->off) != rd_bb_id[e->sheet] || rd32le(buf + e->off + 4) || rd32le(buf + e->off + 20) != rd_bb_w[e->sheet])   /* (256: the Secondary Stadium's; StgObj43's fist sheet 256 vs 512) */
            continue;
        rd_bb_dbg[6]++;
        static const char hex[] = "0123456789abcdef";
        char path[48], *o = put(path, "D:\\Media\\Stage\\rdbb");
        for (int s = 28; s >= 0; s -= 4)
            *o++ = hex[rd_bb_id[e->sheet] >> s & 15];
        u32 var = rando_bb_variant(&rando_cur, e->sheet);
        *o++ = '_';
        *o++ = (char)('0' + var / 10 % 10);
        *o++ = (char)('0' + var % 10);
        put(o, ".bin");
        void *h = CreateFileA(path, 0x80000000u, 1, 0, 3, 0x80, 0);
        if (bad_handle(h))
            continue;
        rd_bb_dbg[7]++;
        u32 n = 0;
        ReadFile(h, buf + e->off + 32, rd_bb_size[e->sheet], &n, 0);
        rd_bb_dbg[8] = n;
        CloseHandle(h);
    }
}

void rando_stage_chunk(u8 *obj)
{
    rd_bb_dbg[0]++;
    rd_bb_dbg[1] = *(u32 *)(obj + 0x1d4);
    rd_bb_dbg[2] = *(u32 *)(obj + 0x1dc);
    rd_bb_dbg[3] = (rando_cur.active ? 1 : 0) | (rando_cur.opt[F_BILLBOARDS] ? 2 : 0) | (rd_bb_n ? 4 : 0);
    if (!rando_cur.active || !rando_cur.opt[F_BILLBOARDS] || !rd_bb_n)
        return;
    u32 v = *(u32 *)(obj + 0x1d4), st = (v >> 16) % 10 * 10 + (v & 0xFFFF) % 10, k = *(u32 *)(obj + 0x1dc);
    bb_patch(st, k, *(u8 **)(obj + 0x1d8));
}
