/* Cars and people. A part of rando.c, which includes them all in order (one unit). */

/* traffic (docs/executable.md "Traffic"): one car = a node 166 in the load list (+372), args [route,
 * speed (float, units a frame), distance along the route, car type]. Each car's type is drawn from
 * the types the mission's own cars use (sorted; the loaded car set's, never a missing model), key =
 * its place among the mission's cars (every mission of a level has the same cars); "Cars + speeds"
 * also times each route's speeds by one factor (key 0x10000 + the route: its cars keep their spacing) */
static const float traffic_speed[7] = { 0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 1.75f, 2.0f };
#define TRAFFIC_TYPES 16

static void mission_traffic(const struct rando_run *r, u8 *d, u32 m)
{
    (void)m;
    if (!r->opt[F_TRAFFIC])
        return;
    u32 lo = rd32le(d + 372), cnt = rd32le(d + 376), pool[TRAFFIC_TYPES], car = 0;
    int np = 0;
    for (u32 i = 0; i < cnt; i++) {
        const u8 *n = d + lo + 84 * i;
        if (rd32le(n + 16) != 166)
            continue;
        u32 t = rd32le(n + 32);
        int k = 0;
        while (k < np && pool[k] < t)
            k++;
        if ((k < np && pool[k] == t) || np == TRAFFIC_TYPES)
            continue;
        for (int j = np++; j > k; j--)
            pool[j] = pool[j - 1];
        pool[k] = t;
    }
    for (u32 i = 0; np && i < cnt; i++) {
        u8 *n = d + lo + 84 * i;
        if (rd32le(n + 16) != 166)
            continue;
        rando_init(r->seed, F_TRAFFIC, car++);
        wr32le(n + 32, pool[below((u32)np)]);
        if (r->opt[F_TRAFFIC] == 2) {
            union { u32 u; float f; } v;
            rando_init(r->seed, F_TRAFFIC, 0x10000 + rd32le(n + 20));
            v.u = rd32le(n + 24);
            v.f *= traffic_speed[below(7)];
            wr32le(n + 24, v.u);
        }
    }
}

/* Pedestrians (user: "include everything", then "a random mix per level"; docs/people.md): the +156 lists' 20-byte records
 * (u8 model, u8 motion, u8 flag, u8 path points, path, 0, yaw, 0), each list ended by a 0xff record. People01 (load (12, 0))
 * holds every model wherever there are lists, and the game picks the class (33 / 34 pigeons) and a dog's / cat's reactions by
 * the model. Each level (the header's stage word, as mission_header.stage_of) draws its mix, stream (seed, F_PEOPLE, 0x10000 +
 * stage): a standing person -> dog 0-45 %, cat 0-45 %, on one point pigeon 0-30 % (cut to what's left of 100); a walker
 * (26-29) runs (32-35) 0-75 %; a pigeon -> cat 0-15 %, dog 0-15 %, standing person 0-15 %; a dog / cat -> standing person
 * 0-60 %. Then per list, stream (seed, F_PEOPLE, mission * 16 + list), the records in order: one roll of 100 each; a
 * person also a random person model, a pigeon a random grey, a dog / cat any dog or cat. Animals only stand (their motions
 * have speed 0), pigeons ignore paths (one point only) */
static const u8 people_stand[15] = { 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 23, 24, 25, 30, 31 };   /* (not 16-21: sitting) */
static u8 people_model(void) { u32 k = below(37); return (u8)(k < 33 ? k : k + 2); }   /* 0-32, 35-38 */
static void people_animal(u8 *e, int cat)
{
    e[0] = (u8)((cat ? 44 : 40) + below(4));
    e[1] = (u8)((cat ? 38 : 36) + below(2));
}

static void mission_people(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->opt[F_PEOPLE])
        return;
    u32 lo = rd32le(d + 156), cnt = rd32le(d + 160), v = rd32le(d);
    if (!cnt)
        return;
    rando_init(r->seed, F_PEOPLE, 0x10000 + (v >> 16) % 10 * 10 + (v & 0xFFFF) % 10);
    u32 dog = below(46), cat = dog + below(46), pig = below(31), run = below(76);
    u32 p_cat = below(16), p_dog = p_cat + below(16), p_man = p_dog + below(16), back = below(61);
    pig = cat + pig > 100 ? 100 : cat + pig;
    for (u32 k = 0; k < cnt; k++) {
        u8 *e = d + rd32le(d + lo + 8 * k);
        rando_init(r->seed, F_PEOPLE, m * 16 + k);
        for (u32 j = rd32le(d + lo + 8 * k + 4); j && e[0] != 0xFF; j--, e += 20) {
            u32 roll = below(100), md = e[0], mo = e[1];
            if (md == 33 || md == 34) {   /* pigeon */
                if (roll < p_cat)
                    people_animal(e, 1);
                else if (roll < p_dog)
                    people_animal(e, 0);
                else if (roll < p_man) {
                    e[0] = people_model();
                    e[1] = people_stand[below(15)];
                } else
                    e[0] = (u8)(33 + below(2));
            } else if (md >= 40 && md <= 47) {   /* dog / cat */
                if (roll < back) {
                    e[0] = people_model();
                    e[1] = people_stand[below(15)];
                } else
                    people_animal(e, (int)below(2));
            } else if (md < 39) {   /* person */
                int walk = mo <= 5 || (mo >= 26 && mo <= 35);
                if (!walk && roll < dog)
                    people_animal(e, 0);
                else if (!walk && roll < cat)
                    people_animal(e, 1);
                else if (!walk && e[3] == 1 && roll < pig) {
                    e[0] = (u8)(33 + below(2));
                    e[1] = 22;
                } else {
                    e[0] = people_model();
                    if (mo >= 26 && mo <= 29 && roll < run)
                        e[1] = (u8)(32 + below(4));
                }
            }
        }
    }
}
