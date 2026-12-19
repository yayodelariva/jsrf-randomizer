/* Chapter 8 Custom. A part of rando.c, which includes them all in order (one unit). */

/* Chapter 8 "Custom" (user, its own row): the chapter starts just before the Zero Beat fight: the scene mission 0896, the chapter's start, also leaves story flag
 * 0x1e1, which vanilla sets after the train boss (0880): Garage 0800's exit 6 to 0812 opens, and its exits 0-3 close. Its last
 * scene's (227 [274]) output +0x28 is read by nothing; it becomes the flag */
u32 rd_ch8_group = 0;   /* (0812's group of the extra enemies: count 0 in the file; ch8_prep) */
u32 rd_ch8_never = 0;   /* (a list of one signal no node sets; ch8_prep) */
u32 rd_ch8_radio = 0, rd_ch8_radio_delay = 0;   /* (DJ K's radio after Gouji's: its timer's real inputs, 4; ch8_prep) */
u32 rd_ch8_and[2] = { 0, 0 };   /* (the win's inputs + the extra enemies beaten, their count; ch8_prep) */
u32 rd_ch8_n = 0, rd_ch8_nfiles = 0;   /* (the group's enemies; the files: ch8_files) */
u8 rd_ch8_files[8] = { 0 };

extern u32 rd_drone_lab;
static u32 ch8_lab_pick(u8 *d, u8 *grp);
u32 rd_ch8_nav[2] = { 0, 0 };   /* (the movement grid for Hayashi and the cops: the node that switches it on (a traffic node of 0812), its index; ch8_prep) */
extern u32 rd_fb_n, rd_fb_bench;   /* (the pool's fights: rd_fb_picks) */
static void fight_bench_read(const struct rando_run *r, int park);
static u32 fight_bench_group(const struct rando_run *r, u8 *d, u8 *grp);
static int ch8_two;   /* (this read's fight has the 2 drones, one after the other: the win waits for the second too; ch8_drones) */
u32 rd_ch8_air[2] = { 0, 0 };   /* (the first of the 8 jet entries, of the 2 helicopter routes' entries: ch8_air) */
/* (the fight bench's variations, FB14, test only: fb_var) */
enum { FBV_ALL, FBV_NO_TOWER, FBV_NO_ZERO, FBV_PARK, FBV_N };
u32 rd_fb_park[2] = { 0, 0 };   /* (the fight in Raden Park: its file, its group of the extras; rando_ingame.py ch8_park) */
u32 rd_fb_and2[2] = { 0, 0 };   /* (the win's inputs without the Zero Beats', their count) */
static int fb_var;

static int ch8_fight(u32 m)
{
    return m == 812 || (rd_fb_park[0] && m == rd_fb_park[0]);
}

/* 0812 without the tower (its group's count 0; its file stays loaded: Gouji's sheets in the scenes) / without the Zero Beats
 * (their slots' nodes 73 / 75 never run, nor the checks on them, and the win doesn't wait for them) */
static void fight_bench_vary(u8 *d)
{
    if (fb_var == FBV_NO_TOWER)
        wr32le(d + rd32le(d + 92) + 4, 0);
    if (fb_var != FBV_NO_ZERO)
        return;
    for (int b = 372; b <= 380; b += 8) {
        u8 *n = d + rd32le(d + b);
        for (u32 k = rd32le(d + b + 4); k; k--, n += 84) {
            u32 t = rd32le(n + 16), who = rd32le(n + 20);
            if (b == 380 && t == 32 && rd32le(n) == rd_ch8_and[0]) {
                wr32le(n, rd_fb_and2[0]);
                wr32le(n + 4, rd_fb_and2[1] + (u32)ch8_two);
            } else if ((who == 1 || who == 2) && (b == 372 ? t == 73 || t == 75 : t == 2 || t == 16)) {
                wr32le(n, rd_ch8_never);
                wr32le(n + 4, 1);
            }
        }
    }
}

/* the park's file: the pick's enemy files and entries (the rest is the build's) */
static void fight_bench_park(const struct rando_run *r, u8 *d)
{
    fight_bench_read(r, 1);
    u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4);
    for (u32 f = 0; f < rd_ch8_nfiles; f++) {
        u8 *at = d + lo + 32 * cnt++;
        for (int b = 0; b < 32; b++)
            at[b] = d[lo + b];
        wr32le(at, 5);
        wr32le(at + 4, rd_ch8_files[f]);
        wr32le(at + 12, 0);
        wr32le(at + 20, 0);
    }
    wr32le(d + LOAD_DIR + 4, cnt);
    u8 *g = d + rd32le(d + 92) + 8 * rd_fb_park[1];
    wr32le(g + 4, fight_bench_group(r, d, g));
    if (ch8_two) {   /* (the win's AND: its last input, the second drone beaten) */
        u8 *n = d + rd32le(d + 380);
        for (u32 k = rd32le(d + 380 + 4); k; k--, n += 84)
            if (rd32le(n + 16) == 32 && rd32le(n + 12) && rd32le(d + rd32le(n + 8)) == 0x804a8)
                wr32le(n + 4, rd32le(n + 4) + 1);
    }
}

static void mission_ch8(const struct rando_run *r, u8 *d, u32 m)
{
    if (!r->active || !r->opt[F_CH8])
        return;
    if (rd_fb_bench && rd_fb_park[0] && m == rd_fb_park[0]) {
        fight_bench_park(r, d);
        return;
    }
    if (m == 812) {   /* the Zero Beat fight's claw guy, flame chick and Terror Drone (user), and their enemy files */
        if (rd_fb_n)
            fight_bench_read(r, 0);
        u32 lo = rd32le(d + LOAD_DIR), cnt = rd32le(d + LOAD_DIR + 4);
        int from = 0;
        for (u32 k = 0; k < cnt; k++)   /* (user: no cars in this fight, 3.2 MB: their set's request becomes the first enemy file; their nodes never run) */
            if (rd32le(d + lo + 32 * k) == 7 && rd32le(d + lo + 32 * k + 4) == 1
                || rd32le(d + lo + 32 * k) == 12 && rd32le(d + lo + 32 * k + 4) == 0) {   /* (12, 0: People01, 1.29 MB, the pedestrians' file) */
                if (from >= (int)rd_ch8_nfiles) {   /* (fewer files than the 2 requests (the fight bench's "none"): the request goes, the rest move up) */
                    for (u32 j = k; j + 1 < cnt; j++)
                        for (int b = 0; b < 32; b++)
                            d[lo + 32 * j + b] = d[lo + 32 * (j + 1) + b];
                    cnt--;
                    k--;
                    continue;
                }
                wr32le(d + lo + 32 * k, 5);
                wr32le(d + lo + 32 * k + 4, rd_ch8_files[from++]);
            }
        {   /* (user: the goal needs every extra enemy beaten too: the AND of +380 that sets 0x4a8 and 0x4b0, the win) */
            u8 *n = d + rd32le(d + 380);
            for (u32 k = rd32le(d + 380 + 4); k; k--, n += 84)
                if (rd32le(n + 16) == 32 && rd32le(n + 12) && rd32le(d + rd32le(n + 8)) == 0x804a8) {
                    wr32le(n, rd_ch8_and[0]);
                    wr32le(n + 4, rd_ch8_and[1]);
                }
            n = d + rd32le(d + 388);
            for (u32 k = rd32le(d + 388 + 4); k; k--, n += 84)
                if (rd32le(n + 16) == 87 && rd32le(n + 20) == rd_ch8_radio_delay) {
                    wr32le(n, rd_ch8_radio);
                    wr32le(n + 4, 4);
                }
        }
        for (int b = 372; b <= 388; b += 16) {
            u8 *n = d + rd32le(d + b);
            for (u32 k = rd32le(d + b + 4); k; k--, n += 84)
                if (rd32le(n + 16) == (b == 372 ? 166u : 167u) || rd32le(n + 16) == (b == 372 ? 96u : 97u)) {   /* (96, 97: the parked cars, the same set's models) */
                    wr32le(n, rd_ch8_never);
                    wr32le(n + 4, 1);
                }
        }
        for (int b = 372; b <= 388; b += 16) {   /* (user: no pedestrians in this fight: the +156 lists; 102 -> 103, its "remove" finds nothing and still gives the outputs) */
            u8 *n = d + rd32le(d + b);
            for (u32 k = rd32le(d + b + 4); k; k--, n += 84)
                if (rd32le(n + 16) == 102)
                    wr32le(n + 16, 103);
        }
        for (int f = from; f < (int)rd_ch8_nfiles; f++) {
            int have = 0;
            for (u32 k = 0; k < cnt; k++)
                have |= rd32le(d + lo + 32 * k) == 5 && rd32le(d + lo + 32 * k + 4) == rd_ch8_files[f];
            if (have)
                continue;
            u8 *at = d + lo + 32 * cnt;
            for (int b = 0; b < 32; b++)
                at[b] = d[lo + b];
            wr32le(at, 5);
            wr32le(at + 4, rd_ch8_files[f]);
            wr32le(at + 12, 0);
            wr32le(at + 20, 0);
            cnt++;
        }
        wr32le(d + LOAD_DIR + 4, cnt);
        u32 n = rd_ch8_n;
        if (rd_fb_n) {
            n = fight_bench_group(r, d, d + rd32le(d + 92) + 8 * rd_ch8_group);
            u8 *g = d + rd_ch8_nav[0];
            for (int b = 0; b < 84; b += 4)
                wr32le(g + b, 0);
            wr32le(g + 16, 160);
            wr32le(g + 20, rd_ch8_nav[1]);
            if (ch8_two) {   /* (the win's AND, above: its last input too, the second drone beaten) */
                g = d + rd32le(d + 380);
                for (u32 k = rd32le(d + 380 + 4); k; k--, g += 84)
                    if (rd32le(g + 16) == 32 && rd32le(g) == rd_ch8_and[0])
                        wr32le(g + 4, rd_ch8_and[1] + 1);
            }
        }
        if (rd_drone_lab && n == 4)   /* (DL2: the lab's x knob, the extras spawned: their list arm, fire, drone 1, drone 2) */
            n = ch8_lab_pick(d, d + rd32le(d + 92) + 8 * rd_ch8_group);
        wr32le(d + rd32le(d + 92) + 8 * rd_ch8_group + 4, n);
        if (rd_fb_bench)
            fight_bench_vary(d);
        return;
    }
    if (m != 896)
        return;
    u8 *n = d + rd32le(d + 396);
    for (u32 k = rd32le(d + 400); k; k--, n += 84)
        if (rd32le(n + 16) == 227 && rd32le(n + 20) == 274) {
            u8 *b = d + rd32le(n + 8);
            for (u32 i = 0; i < rd32le(n + 12); i++)
                if (rd32le(b + 4 * i) == 0x80028u)
                    wr32le(b + 4 * i, 0x801e1u);
        }
}
