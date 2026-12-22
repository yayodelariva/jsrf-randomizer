/* The mission read hook. A part of rando.c, which includes them all in order (one unit). */

static void gang_graffiti(void);   /* (new_game.c) */

/* hook 0x3059d: obj = the loader (esi) */
void rando_mission(u8 *obj)
{
    u32 v = *(u32 *)(obj + 0x1a8);
    u8 *buf = *(u8 **)(*(u8 **)(obj + 0x1a0) + 4);
    u32 m = mission_id(v), used = m;
    u8 flag = ' ';
    rd_fight_edits = 0xFF;
    if (buf && m < 1000) {
        u32 h = 0x811c9dc5u;
        for (int i = 0; i < FP_LEN; i++)
            h = (h ^ buf[i]) * 0x01000193u;
        int own = -1, hit = -1, hits = 0, below = -1;
        for (int i = 0; i < RD_FPS && rd_fps[i].m != 0xFFFF; i++) {
            if (rd_fps[i].m == m)
                own = i;
            if (rd_fps[i].h == h) {
                hit = i;
                hits++;
                if (rd_fps[i].m + 100 == m)
                    below = i;
            }
        }
        if (hits > 1 && below >= 0) {   /* (files alike in their first bytes: the id - 100 seen in game) */
            hit = below;
            hits = 1;
        }
        if (own < 0 || rd_fps[own].h != h) {
            if (hits == 1) {
                used = rd_fps[hit].m;   /* the file is another mission's: edit it as that one */
                flag = '>';
            } else {
                used = 0xFFFF;          /* unknown / ambiguous: leave it vanilla */
                flag = '?';
            }
        }
    }
    {
        extern float rd_akumu_leash;
        rd_akumu_leash = ch8_fight(used) ? 450.0f : 200.0f;   /* (vanilla 200; the Zero Beat fight's Akumu
                                                                     * ch8_pool.AKUMU_RADIUS; a boss fight's: mission_bosses) */
    }
    rd_cur_mission = buf ? used : 0xFFFF;
    rd_cur_raw = m;
    rd_tech_done = 0;
    gang_graffiti();
    extern void unrail_drop(void);
    unrail_drop();   /* (a door's rail end never reaches the next level's arrival) */
    extern u32 rd_gw_armed_reset(void);
    rd_gw_armed_reset();
    /* (the Terror Drone beaten (state 8, fn_e9e20): after 60 frames it becomes its wreck model at a fixed spot of 0514's
     * stage (.data 0x2191e8, + 3 smokes; enemies.md), but its collision stayed where it died (user: "grindable but
     * invisible"); RANDO_BYTES (recolour.py) moves the collision with the spot's y: outside 0514 far below the level) */
    ((float *)0x2191e8)[1] = m == 514 ? -42.0f : -100000.0f;   /* (the y its rails sink to: rando_drone_frame) */
    if (buf && used != 0xFFFF) {
        rando_apply(&rando_cur, buf, used);
        clutch_sync(used, buf);
        extern void gw_slots(u32 m);
        gw_slots(used);
        goal_rescue(used, buf);
        rd_frz_last_load = used;
        if (used == 750) {   /* (0750 read, a retry too: the FRZ devices' counter from 0. RS5 reset on any read: something is read
                              * between the phases, so the red devices counted as blue again, user 2026-11-21) */
            rd_frz_blue = rd_frz_red = 0;
            rd_frz_resets++;
        }
        mission_drones(buf, used);
    }
    extern u32 rd_mem_low;
    rd_mem_low = 0xFFFFFFFFu;   /* (the free memory's low: per mission; mem_poll) */
    extern u32 rd_rate_low;
    rd_rate_low = 0xFFFFFFFFu;
    rd_log[rd_log_n % 8].m = (u16)m;
    rd_log[rd_log_n % 8].used = (u16)used;
    rd_log[rd_log_n % 8].flag = flag;
    rd_log[rd_log_n % 8].active = (u8)(rando_cur.active != 0);
    rd_log[rd_log_n % 8].fights = (u8)rd_fight_edits;
    rd_log_n++;
}
