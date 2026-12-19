/* A.KU.MU outside its own fight. A part of rando.c, which includes them all in order (one unit). */

/* Akumu's last state in the boss pool (FB4, user FB3: "akumu doesnt disappear when beaten, his body stays the way he was
 * when he died", though the 0xce2ba hide patch was in the XBE and hid him in Chuo, EN7b). [V code] state 28 = fn_ce2a0
 * (thiscall, the state object: +4 actor, +8 state, +0x10 frames): unless actor +0xa4 has 0x2000, count to 60, then
 * +0xa4 |= 0x2020 (0x2002020 with the patch). Suspects: 0x2000 already set before state 28 (then the or never runs), or
 * state 28 never reached in 0812. The build jumps fn_ce2a0 here: the count runs whatever the flags, then 0x2002020;
 * the bench's third line (y 200) shows "AK st <state> n <frames> f <+0xa4>" once state 28 runs (no line = never). */
static char *put_hex8(char *o, u32 v);
static u8 *ak_st;
static u32 ak_flags_in;

/* FB9 (user FB8: "i killed him during his beam attack and the orbs stay in the map and those make the map lag"):
 * [V code] the AI (= state 28's object) keeps his attack's objects at +0x124 (fn_d0530) / +0x128 (fn_d09e0) and effect
 * handles at +0x12c / +0x130 / +0x134; his own code frees them as here (0xcf3db: object_release + _tree; 0xcf624 / 0xce158:
 * fn_60810 on game object 0xe8), but not after a defeat mid-attack. Once, when he's hidden. Effects: fn_60810 looks the
 * handle up in the manager's list, so a stale one does nothing. */
typedef void (__attribute__((thiscall)) *eff_stop_t)(u8 *mgr, u32 handle);
typedef void (__attribute__((thiscall)) *obj_fin_t)(u8 *obj);
#define OBJ_FINISH ((obj_fin_t)0xcfb50)
#define EFF_STOP ((eff_stop_t)0x60810)

static void akumu_cleanup(u8 *ai)
{
    static const u32 vt[2] = { 0x1ce3b8, 0x1ce400 };   /* (fn_d01a0's / fn_d0680's class: only Akumu makes them) */
    for (int f = 0x124; f <= 0x128; f += 4) {
        u32 *h = (u32 *)(ai + f);   /* (+0x128 isn't set by his ctor: the slot range 0x13b3-0x15b3 (fn_d0530 / fn_d09e0's fn_128e0) and the class are checked) */
        u8 *o = *h >= 0x13b3 && *h < 0x15b3 ? game_object((int)*h) : 0;
        if (o && *(u32 *)o == vt[(f - 0x124) / 4]) {   /* (FB10: they end themselves: a release here freed them twice at
                                                          * the mission's end, children of his actor, user: LT + Back to the menu crashed) */
            if (f == 0x124)
                OBJ_FINISH(o);   /* (fn_cfb50: +0x44 = 1, +0x70 |= 2: its update fn_d05c0 releases it, as his 0xcf601) */
            else
                *(float *)(o + 0x70) = 1e9f;   /* (its time past the end: fn_d0800's fn_5e030(.., 1) says done, it releases itself) */
        }
        *h = 0xFFFFFFFFu;
    }
    u8 *fx = game_object(0xe8);
    for (int f = 0x12c; f <= 0x134; f += 4) {
        u32 *h = (u32 *)(ai + f);
        if (fx && *h != 0xFFFFFFFFu)
            EFF_STOP(fx, *h);
        *h = 0xFFFFFFFFu;
    }
}

void __attribute__((thiscall)) rando_akumu_s28(u8 *st)
{
    u8 *a = *(u8 **)(st + 4);
    if (ak_st != st)
        ak_flags_in = *(u32 *)(a + 0xa4);   /* (the flags as state 28 found them) */
    ak_st = st;
    u32 *n = (u32 *)(st + 0x10);
    if (*n <= 60)
        ++*n;
    if (*n > 60) {
        if (!(*(u32 *)(a + 0xa4) & 0x2000000))
            akumu_cleanup(st);
        *(u32 *)(a + 0xa4) |= 0x2002020;
    }
}

/* FB8: FB7's AK line (user): "AK st 28 n 61 in 09000000 f 0b002020": state 28 ran and set 0x2000000, the body stayed:
 * [V code] his draw handler fn_cdcf0 (AI vtable 0x1ce3a0 [2], message 0 = the model, 0x10-0x12 = others) never tests
 * the flag (EN7b's Chuo body went with the next wave's group, not the flag). The build jumps fn_cdcf0 here: a flagged
 * Akumu (0x2000000: only rando_akumu_s28 sets it) draws nothing; else the handler runs (its first 6 bytes in ak_tramp). */
typedef u32 (__attribute__((thiscall)) *ak_draw_t)(u8 *ai, u32 msg);
static u8 ak_tramp[16];

u32 __attribute__((thiscall)) rando_akumu_draw(u8 *ai, u32 msg)
{
    u8 *a = *(u8 **)(ai + 4);
    if (a && (*(u32 *)(a + 0xa4) & 0x2000000))
        return 0;
    if (!ak_tramp[0]) {   /* push esi; mov esi, ecx; mov ecx, [esi+4]; jmp 0xcdcf6 */
        static const u8 head[6] = { 0x56, 0x8b, 0xf1, 0x8b, 0x4e, 0x04 };
        for (int i = 0; i < 6; i++)
            ak_tramp[i] = head[i];
        ak_tramp[6] = 0xe9;
        *(u32 *)(ak_tramp + 7) = 0xcdcf6u - (u32)(ak_tramp + 11);
    }
    return ((ak_draw_t)(void *)ak_tramp)(ai, msg);
}

/* FB11 (user FB9 / FB10: kill -> LT + Back -> main menu crashed; FB10's CRASH.TXT: eip 0x28fc56 = akumu_line reading
 * actor +0xa4 through ak_st after the mission freed his AI (actor read back 0x01540153): the debug line's stale pointer,
 * not the orbs). [V code] the AI's destructor is fn_cec70 (vtable 0x1ce3a0 [4] = fn_cfa70 calls it): the build jumps its
 * first 7 bytes (push -1; push 0x188a18) here; ak_st is dropped when that AI goes, then the dtor runs (ak_dtor_tramp). */
typedef void (__attribute__((thiscall)) *ak_dtor_t)(u8 *ai);
static u8 ak_dtor_tramp[16];

void __attribute__((thiscall)) rando_akumu_dtor(u8 *ai)
{
    if (ai == ak_st)
        ak_st = 0;
    if (!ak_dtor_tramp[0]) {   /* push -1; push 0x188a18; jmp 0xcec77 */
        static const u8 head[7] = { 0x6a, 0xff, 0x68, 0x18, 0x8a, 0x18, 0x00 };
        for (int i = 0; i < 7; i++)
            ak_dtor_tramp[i] = head[i];
        ak_dtor_tramp[7] = 0xe9;
        *(u32 *)(ak_dtor_tramp + 8) = 0xcec77u - (u32)(ak_dtor_tramp + 12);
    }
    ((ak_dtor_t)(void *)ak_dtor_tramp)(ai);
}

static void akumu_line(char *o)
{
    *o = 0;
    if (!ak_st || !ch8_fight(cur_mission()))
        return;
    u8 *a = *(u8 **)(ak_st + 4);
    o = put_num(put(o, "AK st "), (int)*(u32 *)(ak_st + 8));
    o = put_num(put(o, " n "), (int)*(u32 *)(ak_st + 0x10));
    o = put_hex8(put(o, " in "), ak_flags_in);
    put_hex8(put(o, " f "), a ? *(u32 *)(a + 0xa4) : 0);
}
