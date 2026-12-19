/* Test only: the debug pad, stage tour, sky reload. A part of rando.c, which includes them all in order (one unit). */

static void debug_frame(u32 held, u32 pressed, int title)
{
    u8 *g = GAME_PTR;
    if (rd_fast_cans && g && !title)
        *(u32 *)(g + 0x7868 + 4 * 0x19f) = 1;
    u8 *q = game_object(0x2c);
    if (!rd_marks_on || title || !q) {
        rd_tracing = 0;
        return;
    }
    float *v = (float *)(q + 0xca4);
    if (rd_trace_marks && held & P_LT && pressed & P_LEFT) {   /* (drop the last trace) */
        rd_tracing = 0;
        int k = rd_mark_n;
        while (k && rd_marks[k - 1].trace == 1)
            k--;
        if (k && rd_marks[k - 1].trace == 2)
            rd_mark_n = k - 1;
    }
    int add = 0;
    if (rd_trace_marks && held & P_LT && pressed & P_RIGHT)
        add = (rd_tracing = !rd_tracing) ? 2 : 0;
    if (!rd_trace_marks)
        rd_tracing = 0;
    if (rd_tracing && !add) {
        int k = rd_mark_n - 1;
        if (k < 0 || !rd_marks[k].trace || rd_marks[k].m != (u16)cur_mission())
            rd_tracing = 0;   /* (the last mark undone, or another mission) */
        else {
            float dx = v[0] - rd_marks[k].x, dy = v[1] - rd_marks[k].y, dz = v[2] - rd_marks[k].z;
            if (dx * dx + dy * dy + dz * dz >= TRACE_STEP * TRACE_STEP)
                add = 1;
        }
    }
    if (add && rd_mark_n == RD_MARKS)
        rd_tracing = add = 0;
    int fire = 0;
    if (rd_fire_marks && held & P_LT && pressed & (P_UP | P_DOWN) && !add && rd_mark_n < RD_MARKS) {
        fire = pressed & P_UP ? 2 : 1;
        int pt = 0, k = rd_mark_n - 1;
        while (k >= 0 && (!rd_marks[k].fire || rd_marks[k].m != (u16)cur_mission()))
            k--;
        if (fire == 1 && k >= 0)
            fire_of(k, &pt);
        if (fire == 1 && k < 0)
            fire = 2;   /* (no node yet: this one is) */
        else if (fire == 1 && pt >= 4)
            fire = 0;   /* (4 points already) */
        if (fire) {
            add = 3;
            rd_tracing = 0;
        }
    }
    if (add) {
        rd_marks[rd_mark_n].m = (u16)cur_mission();
        rd_marks[rd_mark_n].x = (short)v[0];
        rd_marks[rd_mark_n].y = (short)v[1];
        rd_marks[rd_mark_n].z = (short)v[2];
        rd_marks[rd_mark_n].a = (short)((*(int *)(q + 0xccc) & 0xFFFF) * 360 / 65536);
        rd_marks[rd_mark_n].drone = 0;
        rd_marks[rd_mark_n].trace = (u8)(add < 3 ? add : 0);
        rd_marks[rd_mark_n].fire = (u8)fire;
        rd_mark_n++;
    }
    if (!(held & P_BACK))
        return;
    if (pressed & (P_X | P_A) && rd_mark_n < RD_MARKS && (pressed & P_X || rd_drone_marks)) {
        rd_marks[rd_mark_n].m = (u16)cur_mission();
        rd_marks[rd_mark_n].x = (short)v[0];
        rd_marks[rd_mark_n].y = (short)v[1];
        rd_marks[rd_mark_n].z = (short)v[2];
        rd_marks[rd_mark_n].a = (short)((*(int *)(q + 0xccc) & 0xFFFF) * 360 / 65536);
        rd_marks[rd_mark_n].drone = (u8)(!rd_drone_marks ? 0 : pressed & P_X ? 1 : 2);
        rd_marks[rd_mark_n].trace = 0;
        rd_marks[rd_mark_n].fire = 0;
        rd_mark_n++;
        rd_tracing = 0;
    }
    if (pressed & P_B && rd_mark_n)
        rd_mark_n--;
    if (pressed & P_Y)   /* (off, marks 1-64, 65-128 when there are) */
        rd_mark_show = rd_mark_show == 2 || (rd_mark_show && rd_mark_n <= 64) ? 0 : rd_mark_show + 1;
}

/* test spec "stage_tour" (user: to see the small stages): RT + Back takes the next mission of the list, whichever mission this is:
 * exit record 0 becomes (252, mission, start 0) and fn_53fb0 takes it. The missions run as they are */
u32 rd_stage_tour = 0;
u16 rd_stage_list[8] = { 0 };   /* (the build's: a VS stage by the story battle file on it, an unchanged VS file draws black, rivals.md "VS maps from the story") */
typedef void (__attribute__((thiscall)) *take_exit_t)(void *obj, u32 k);
static void stage_tour(void)
{
    static u32 next;
    u8 *obj = game_object(9), *ms = obj ? *(u8 **)(obj + 0x1040) : 0;
    u8 *recs = ms ? *(u8 **)(ms + 0x194) : 0;
    if (!recs || !*(u32 *)(ms + 0x198) || !game_object(0xc))
        return;
    wr32le(recs, 252);
    wr32le(recs + 4, rd_stage_list[next++ % 8]);
    wr32le(recs + 8, 0);
    ((take_exit_t)0x53fb0)(obj, 0);
}

/* test spec "sky_cycle" (user, 2026-11-11: a backdrop cycler; the backdrop is drawn by the sky model's layers, item 0's
 * texture ids, so it is cycled with the whole sky): LT + Y = the next of the 20 skies (starting after the one loaded),
 * then the current mission again through exit record 0 = (252, mission, 0) and fn_53fb0, as stage_tour; the load goes
 * through rando_sky_name / rando_sky_dat like Skyboxes (alpha rule included). The mission restarts */
/* the stage request (the resource manager's kind 3 table entry 0x1ec074, normally fn_36050: thiscall (word), ret 4: a
 * stage already in the manager's list [+0x1c4] isn't loaded again, which is why IG106d's LT + Y changed the number and
 * not the sky): with a reload pending, a request for the stage in the list first unloads it (0x365c0, the kind's own
 * unload: its object, buffer, list entry), so the load (and the sky) runs again. Installed only in sky_cycle builds */
u32 rd_sky_reload;
typedef u32 (__attribute__((thiscall)) *stage_req_t)(void *mgr, u32 word);
typedef void (__attribute__((thiscall)) *stage_unload_t)(void *mgr, u32 word);
__attribute__((thiscall)) u32 rando_stage_req(u8 *mgr, u32 word)
{
    if (rd_sky_reload) {
        for (u32 *e = *(u32 **)(mgr + 0x1c4); e; e = (u32 *)e[4])
            if (e[0] == word) {
                rd_sky_reload = 0;
                ((stage_unload_t)0x365c0)(mgr, word);
                break;
            }
    }
    return ((stage_req_t)0x36050)(mgr, word);
}

static void sky_reload(void)
{
    u8 *obj = game_object(9), *ms = obj ? *(u8 **)(obj + 0x1040) : 0;
    u8 *recs = ms ? *(u8 **)(ms + 0x194) : 0;
    if (!recs || !*(u32 *)(ms + 0x198) || !game_object(0xc))
        return;
    int cur = rd_sky_force >= 0 ? rd_sky_force : sky_index(rd_sky_dbg[1]);
    rd_sky_force = (cur + 1) % 20;
    rd_sky_reload = 1;
    wr32le(recs, 252);
    wr32le(recs + 4, cur_mission());
    wr32le(recs + 8, 0);
    ((take_exit_t)0x53fb0)(obj, 0);
}
