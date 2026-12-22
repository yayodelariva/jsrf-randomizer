/* The enemies of a fight. A part of rando.c, which includes them all in order (one unit). */

/* foot units (randomizer.py randomize_fights): every squad (0, 3, 4, 5) and gun unit (24, 25)
 * of mode 0 a random kind of the six or Hayashi (1: a whole squad's worth, one path point at the
 * unit's spot; IG51-53: "Random foot units" the six only; again all seven since IG54 (user); "Hayashi only" always him) and size 1-5; gun units of mode 1 only swap 24 / 25. A
 * gun unit gets one record per enemy on a ring (rd_ring) in the room the build left (5
 * records per such entry, in entry order); missing enemy files go into the load room. */
#define SPAWN_DIR 76
static const u8 foot_pool[7] = { 0, 3, 4, 5, 24, 25, 1 };

static int is_foot(u32 k) { return k == 0 || k == 3 || k == 4 || k == 5 || k == 24 || k == 25; }

/* is spawn entry e in one of the mission's groups (+92)? Only groups spawn (action 162): 0251's two cop squads and
 * 0451's four are in none, so their files would only fill the memory (99th Street's crash, seed 6d18e8fd, 2026-12-19) */
static int in_a_group(const u8 *d, u32 e)
{
    u32 go = rd32le(d + 92), gn = rd32le(d + 96);
    for (u32 g = 0; g < gn; g++) {
        u32 l = rd32le(d + go + 8 * g), c = rd32le(d + go + 8 * g + 4);
        for (u32 i = 0; i < c; i++)
            if (rd32le(d + l + 4 * i) == e)
                return 1;
    }
    return 0;
}

static void mission_fights(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_FIGHTS])
        return;
    const struct rd_fight *f = 0;
    for (int i = 0; i < 128 && rd_fights[i].mission != 0xFFFF; i++)
        if (rd_fights[i].mission == m)
            f = &rd_fights[i];
    if (!f)
        return;
    rd_fight_edits = 0;
    wr32le(d + 4, rd32le(d + 4) | 0x200);   /* header +4 bit 0x200: the enemy spray gauge (0x1050ae) wherever Hayashi can be drawn (Ch7-8 lack it: 0856, user) */
    u32 off = rd32le(d + SPAWN_DIR), cnt = rd32le(d + SPAWN_DIR + 4), used = 0, j = 0;
    rando_init(r->seed, F_FIGHTS, m);
    for (u32 e = 0; e < cnt; e++) {
        u8 *en = d + off + 20 * e;
        u32 kind = rd32le(en), mode = rd32le(en + 4), count = rd32le(en + 12), list = rd32le(en + 16);
        if (!is_foot(kind) || !count)
            continue;
        if ((kind == 24 || kind == 25) && mode != 0) {
            kind = 24 + below(2);
            wr32le(en, kind);
            if (in_a_group(d, e))
                used |= 1u << kind;
            rd_fight_edits++;
            continue;
        }
        u32 k = foot_pool[below(7)], size = 1 + below(5), room = f->room + 140 * j++;   /* (Hayashi back in the draw: user, after IG53; IG51-53 left him out) */
        if (r->opt[F_FIGHTS] == 2)   /* "Hayashi only" (test): every mode-0 foot unit is Hayashi */
            k = 1;
        if (j > f->n)
            break;
        if (k == 1) {
            for (int b = 0; b < 12; b++)
                d[room + b] = d[list + b];
            wr32le(d + room + 12, 0);
            wr32le(en, k);
            wr32le(en + 12, 1);
            wr32le(en + 16, room);
        } else if (k < 24) {
            wr32le(en, k);
            wr32le(en + 12, 1);
            wr32le(d + list + 24, size);
        } else {
            float x = *(float *)(d + list), y = *(float *)(d + list + 4), z = *(float *)(d + list + 8);
            for (u32 q = 0; q < size; q++) {
                u8 *rc = d + room + 28 * q;
                *(float *)rc = x + rd_ring[size][q][0];
                *(float *)(rc + 4) = y;
                *(float *)(rc + 8) = z + rd_ring[size][q][1];
                for (int b = 12; b < 24; b++)
                    rc[b] = d[list + b];
                wr32le(rc + 24, 3);
            }
            wr32le(en, k);
            wr32le(en + 12, size);
            wr32le(en + 16, room);
        }
        if (in_a_group(d, e))
            used |= 1u << k;
        rd_fight_edits++;
    }
    /* the enemy files the new kinds need */
    u32 lo = rd32le(d + LOAD_DIR), lc = rd32le(d + LOAD_DIR + 4);
    for (u32 k = 0; k < 32; k++) {
        if (!(used >> k & 1))
            continue;
        for (int q = 0; q < 6 && rd_kind_files[k][q] != 0xFF; q++) {
            u32 file = rd_kind_files[k][q], have = 0;
            for (u32 i = 0; i < lc; i++)
                have |= rd32le(d + lo + 32 * i) == 5 && rd32le(d + lo + 32 * i + 4) == file;
            if (have)
                continue;
            u32 at = lo + 32 * lc;
            if (at < f->load_room || at >= f->load_room + 32 * LOAD_ROOM || rd32le(d + at) != 0)
                continue;   /* (no room left) */
            for (int b = 0; b < 32; b++)
                d[at + b] = d[lo + b];
            wr32le(d + at, 5);
            wr32le(d + at + 4, file);
            wr32le(d + at + 12, 0);
            wr32le(d + at + 20, 0);
            lc++;
            wr32le(d + LOAD_DIR + 4, lc);
        }
    }
}
