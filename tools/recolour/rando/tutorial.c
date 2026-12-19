/* The Garage tutorial's amounts and texts. A part of rando.c, which includes them all in order (one unit). */

/* the Garage tutorial (mssn0101): the steps' amounts and Roboy's texts. The build ships the
 * file with every text in a slot of its own (the vanilla text, room for the longest number),
 * the steps' counter reset fix and the boost count patch (xbe_patch boost_count); here the
 * amounts are drawn and the texts written from their templates (0x01 i = step i's amount,
 * 0x02 i singular 0x03 plural 0x03 = by step i's amount) */
#define TUTORIAL 101

void rando_tutorial_values(const struct rando_run *r, int *v)
{
    rando_init(r->seed, F_TUTORIAL, 0);
    for (int i = 0; i < 8 && rd_tut_steps[i].offset; i++) {
        const struct rd_step *st = &rd_tut_steps[i];
        v[i] = st->lo + (int)below((u32)(st->hi - st->lo + 1));
        if (st->more && i && v[i] <= v[i - 1])
            v[i] = v[i - 1] + 1;
    }
}

static void mission_tutorial(const struct rando_run *r, u8 *d, u32 m)
{
    if (m != TUTORIAL || !r->opt[F_TUTORIAL] || !rd_tut_steps[0].offset)
        return;
    int v[8];
    rando_tutorial_values(r, v);
    for (int i = 0; i < 8 && rd_tut_steps[i].offset; i++) {
        u8 *p = d + rd_tut_steps[i].offset;
        if (rd_tut_steps[i].kind == 0)
            *(float *)p = (float)v[i];
        else
            wr32le(p, (u32)(rd_tut_steps[i].kind == 2 ? v[i] - 1 : v[i]));
    }
    const u8 *t = rd_tut_texts;
    while (rd32le(t)) {
        u32 slot = rd32le(t), room = t[4] | t[5] << 8, n = t[6] | t[7] << 8;
        const u8 *tp = t + 8, *end = tp + n;
        u8 *o = d + slot, *lim = o + room - 1;
        while (tp < end && o < lim) {
            if (*tp == 1) {
                char num[12];
                put_num(num, v[tp[1]]);
                for (char *c = num; *c && o < lim; c++)
                    *o++ = (u8)*c;
                tp += 2;
            } else if (*tp == 2) {
                int one = v[tp[1]] == 1;
                tp += 2;
                for (int part = 0; part < 2; part++) {
                    while (tp < end && *tp != 3) {
                        if (one == !part && o < lim)
                            *o++ = *tp;
                        tp++;
                    }
                    tp++;
                }
            } else {
                *o++ = *tp++;
            }
        }
        *o = 0;
        t += 8 + ((n + 3) & ~3u);
    }
}
