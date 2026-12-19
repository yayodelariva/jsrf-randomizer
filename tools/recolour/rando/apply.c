/* Every edit of one mission (rando_apply). A part of rando.c, which includes them all in order (one unit). */

/* Jazz practice skip (QOL, user): the Death Ball practice vs Jazz (0515) ends a minute after the pass and the last radio
 * (condition 0 [0, 120, 130]: save timer 0 at 120 s; nodes 88 / 85 reset and start it): its 120 -> 0. rd_practice = the
 * word's offset (the build: 177760) */
u32 rd_practice = 0;

static void mission_practice(const struct rando_run *r, u8 *d, u32 m)
{
    if (m == 515 && r->opt[F_PRACTICE] && rd_practice && rd32le(d + rd_practice) == 120)
        wr32le(d + rd_practice, 0);
}

/* a lesson played as the Garage tutorial (rd_lesson, below) has no Roboy to talk to between its scenes (user: his talk spot 3,
 * TE217 "You wanna stop already?", condition 4 [0, 3] -> end 230, would skip the tutorial): 388's 100 [3] becomes 101 [3],
 * which removes nothing and still switches the outputs. Roboy's menu keeps him: it's the way out there. 3406's second
 * 100 [3] stays (user, IG99): its last step is that same spot, "You're done already?", which ends the lesson; the quit
 * is off by then (condition 4 needs -0x488) */
static u32 rd_lesson;

static void mission_lesson(u8 *d, u32 m)
{
    u8 *n = d + rd32le(d + 388);
    for (u32 k = rd32le(d + 392); k; k--, n += 84)
        if (rd32le(n + 16) == 100 && rd32le(n + 20) == 3) {
            wr32le(n + 16, 101);
            if (m == 3406)
                return;
        }
}

static void mission_guides(const struct rando_run *r, u8 *d, u32 m);   /* (Level exits' arrows, below) */
static void mission_bosses(const struct rando_run *r, u8 *d, u32 m);   /* (Bosses, v0.8: below) */
static void mission_skates(const struct rando_run *r, u8 *d, u32 m);   /* (Level exits Same levels: the moved story exits' auto-skates, below) */
static void mission_tokyo(const struct rando_run *r, u8 *d, u32 m);   /* (TL1: Ch8's Tokyo Line door, below) */

/* every edit of mission m (0-999: mssn0000-0999) for run r; native tests call it too */
void rando_apply(const struct rando_run *r, u8 *d, u32 m)
{
    rd_sw_base = rd_tank_goal = 0;   /* (only a tank mission sets them: mission_tanks, mission_tank_switches) */
    if (m >= 1000) {   /* (the move tutorials 3400-3413: Roboy's part only) */
        if (r->active) {
            mission_crew(r, d, m);
            mission_names(r, d, m);
        }
        if (r->active && rd_lesson && m >= 3400 && m <= 3412)
            mission_lesson(d, m);
        return;
    }
    mission_tags(r, d, m);   /* (also without a run: the size variants leave the list) */
    if (!r->active)
        return;
    mission_cans(r, d, m);
    mission_souls(r, d, m);
    mission_unlocks(r, d, m);
    mission_opening(r, d, m);
    mission_crew(r, d, m);
    mission_tutorial(r, d, m);
    mission_fights(r, d, m);
    mission_goals(r, d, m);
    mission_banners(r, d, m);
    mission_chals(r, d, m);
    mission_traffic(r, d, m);
    mission_people(r, d, m);
    mission_switches(r, d, m);
    mission_army(r, d, m);
    mission_spot(r, d, m);
    mission_kibo(r, d, m);
    mission_clutch(r, d, m);
    mission_tanks(r, d, m);
    mission_gangs(r, d, m);
    mission_db_radio(r, d, m);
    mission_names(r, d, m);
    mission_guides(r, d, m);
    mission_skates(r, d, m);
    mission_tokyo(r, d, m);
    mission_practice(r, d, m);
    mission_ch8(r, d, m);   /* (last: after the gangs' load requests, its slots are after theirs) */
    mission_bosses(r, d, m);   /* (after every load request edit: it may move the list's tail up) */
}
