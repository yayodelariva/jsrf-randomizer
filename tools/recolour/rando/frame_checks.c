/* Per-frame checks: Jet Tech scores, the Terror Drones' turns. A part of rando.c, which includes them all in order (one unit). */

/* better Jet Tech: in a Jet Tech run (31SS), every frame, the run's score: the trick points object
 * (game_object([player + 0x8d4]), the player = object 0xc; condition 3's) +0xfa8 = the run total
 * (fn_9bfe0 adds each trick to +0x104c, the combo, and +0xfa8; IG43 screenshots: the [player +
 * 0x16b8] way of fn_73500 is a float here); at the Jet threshold the timer's own finish signal
 * (+0x320 -> end 247, the results) is switched once */
static void tech_check(void)
{
    static const u32 finish[1] = { 0x320 | 0x80000 };
    u32 m = cur_mission(), jet = 0;
    rd_tech_jet = 0;
    if (m < 3100 || m >= 3200)
        return;
    for (int i = 0; i < 16 && rd_tech[i].mission != 0xFFFF; i++)
        if (rd_tech[i].mission == m)
            jet = rd_tech[i].jet;
    u8 *p = game_object(0xc);
    u32 c = p ? *(u32 *)(p + 0x8d4) : 0xFFFFFFFFu;
    u8 *x = c < 0x100 ? game_object((int)c) : 0;
    rd_tech_dbg[0] = m;
    rd_tech_dbg[1] = jet;
    rd_tech_dbg[2] = (p ? 1 : 0) | (x ? 8 : 0);
    rd_tech_dbg[3] = c;
    rd_tech_dbg[4] = x ? *(u32 *)(x + 0x104c) : 0;
    rd_tech_dbg[5] = x ? *(u32 *)(x + 0xfa8) : 0;
    rd_tech_jet = 1;   /* (shows the line) */
    if (!jet || !x || !rando_cur.active || !rando_cur.opt[F_FASTJET])   /* (Fast Jet Tech: a QOL setting since IG60, user) */
        return;
    rd_tech_score = *(u32 *)(x + 0xfa8);
    rd_tech_jet = jet;
    if (!rd_tech_done && rd_tech_score >= jet) {
        SIGNALS_APPLY(SAVE_STATE, finish, 1);
        rd_tech_done = 1;
    }
}

/* the debug block: the last missions read, better Jet Tech's lookup, the run's seed + settings code */
/* the Terror Drone's rails / collision update (fn_e9fe0, every frame from fn_ea570, also once it's beaten; ai +0x14 its
 * position, the rails built from it). Beaten (actor +0xa4: 0x2000000 at the kill, 0x2020 when state 8 shows the wreck,
 * 60 frames later), its rails sink to the wreck spot's y (0x2191ec: -100000 outside 0514, -42 there; rando_mission)
 * only once the player (game object 0x2c +0xca4) is more than DRONE_CLEAR from them, every axis: a player grinding on
 * them as it died stays on them where it died (vanilla) instead of going down with them (user, 2026-11-18: a black
 * screen, movable, until a retry; RANDO_BYTES at 0xe9e3b no longer sinks them at once) */
#define DRONE_CLEAR 150.0f   /* (XM5's 50 ✘, user 2026-12-02: a tester's v0.4 0812 went pitch black while taking a drone down:
                              * a long rail reaches past 50 from the AI's +0x14, so they sank under him; XM4's 150 was ✔) */
int drone_lab_sunk(void);
/* one drone fires at a time (DN2, user 2026-11-30: one drone + no beam nails = acceptable FPS in Chapter 8 Custom's 0812, but
 * keep both drones): the AI's +0x8 state 4 = the charge, its +0x10 counting to 240 (then > 240: the volley), 5 / 6 = the 5 shots
 * (fn_eaa30, every 13 frames). The drone in 5 / 6 or at its charge's last frames owns the turn (seen in the last 2 frames); any
 * other charging drone is held at 239 (+1 a frame: never past 240) and fires right after: the volleys stay apart. One drone:
 * nothing changes. */
static u8 *drone_firing;
static u32 drone_firing_seen, drone_grind_val, drone_grind_seen;
extern u32 rd_frame_no;

static void drone_one_at_a_time(u8 *ai)
{
    u32 st = *(u32 *)(ai + 8);
    int ready = st == 4 && *(int *)(ai + 0x10) >= 0xef;   /* (the charge's last frame: it claims the turn already, so two drones in step
                                                          * (spawned together) don't both fire) */
    int busy = drone_firing && drone_firing != ai && rd_frame_no - drone_firing_seen <= 2;
    if (st == 5 || st == 6 || ready) {
        if (!busy) {
            drone_firing = ai;
            drone_firing_seen = rd_frame_no;
        } else if (ready)
            *(int *)(ai + 0x10) = 0xef;
    }
}

__attribute__((thiscall)) void rando_drone_frame(u8 *ai)
{
    drone_one_at_a_time(ai);
    u8 *act = *(u8 **)(ai + 4), *pl = game_object(0x2c);
    float *at = (float *)(ai + 0x14), sink = ((float *)0x2191e8)[1];
    if (pl) {   /* grinding = the grind's frame count (player +0x105c: +1 a grind frame in the grind code 0x98317, set at a
                 * grind's start 0x9827b) moved in the last 2 frames: never sink rails under a grinding player, any distance */
        u32 g = *(u32 *)(pl + 0x105c);
        if (g != drone_grind_val) {
            drone_grind_val = g;
            drone_grind_seen = rd_frame_no;
        }
    }
    if (act && pl && (*(u32 *)(act + 0xa4) & 0x2002020u) == 0x2002020u && at[1] != sink
        && rd_frame_no - drone_grind_seen > 2) {
        float *p = (float *)(pl + 0xca4), dx = p[0] - at[0], dy = p[1] - at[1], dz = p[2] - at[2];
        if (dx > DRONE_CLEAR || dx < -DRONE_CLEAR || dy > DRONE_CLEAR || dy < -DRONE_CLEAR || dz > DRONE_CLEAR || dz < -DRONE_CLEAR)
            at[1] = sink;
    }
    extern u32 rd_drone_lab;
    if (rd_drone_lab && drone_lab_sunk())   /* (DL4 c, user 2026-11-30: "the slowdowns happen whenever the zero beats get close to the terror
                                             * drones": fn_e9fe0 (its collision fn_178b0 / fn_16240 and 4 rails fn_19570 / fn_162a0, placed from
                                             * the model's matrix) skipped: they stay behind (or are gone if re-added each frame), the drone flies on) */
        return;
    ((void (__attribute__((thiscall)) *)(u8 *))0xe9fe0)(ai);
}
