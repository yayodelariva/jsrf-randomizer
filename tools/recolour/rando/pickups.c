/* Enemy drops and power-up boxes. A part of rando.c, which includes them all in order (one unit). */

/* cop drops: fn_c6950 (every enemy that drops cans: 2 drops 10 apart) calls the drop object's
 * constructor fn_c6690 (thiscall, 6 args, arg 4 = the position, arg 6 = the can kind) twice; both
 * calls go to the "drop" stub, which calls this with the args and then the constructor (0) or
 * returns (1: the stadium ball moved there instead, as xbe_patch.py enemy_drops "ball").
 * Kinds: 0 yellow, 1 blue (vanilla), 2 / 3 health, 5 a power-up box (fights.md, DROP1-4); drawn equally:
 * cans = yellow / blue / health 2 (1/3 each), items = those + the box + the ball (23 / 23 / 18 / 18 / 18 %) */
typedef void (__attribute__((thiscall)) *ball_reset_t)(void *mgr);
typedef void (__attribute__((thiscall)) *ball_place_t)(void *mgr, u32 pos);
#define BALL_MANAGER ((void *)0x1eb938)
static u32 rd_drop_n;

u32 rando_drop(u32 *args)
{
    static const u8 items[4] = { 0, 1, 2, 5 };   /* (health 2 only: kind 3 is the same can (DG4), two made health twice as likely; user) */
    u32 o = rando_cur.active ? rando_cur.opt[F_DROPS] : 0;
    if (!o)
        return 0;
    rando_init(rando_cur.seed, F_DROPS, rd_drop_n++);
    u32 k = below(o == 1 ? 3 : 100);
    if (o != 1)   /* Random items, in %: yellow 23, blue 23, health 18, box 18, ball 18 (user) */
        k = k < 23 ? 0 : k < 46 ? 1 : k < 64 ? 2 : k < 82 ? 3 : 4;
    /* Kigurumis' first drop is always a blue can (user: a group of 5 armoured ones takes 20+ cans for the armour
     * alone): the drop stub's pushad has fn_c6950's esi = its position arg = the enemy's +0x48 (fn_c8680's /
     * fn_f60c0's `push esi+0x48`), args[-8]; the enemy's vtable 0x1ce980 = Kigurumi (kind 5, fn_e2260), 0x1ceac0 =
     * gun Kigurumi (kind 25, fn_e2f60); args[-1] = the return address: 0xc6a09 after the first drop's call */
    u32 vt = *(const u32 *)((u8 *)(unsigned long)args[-8] - 0x48);
    if (args[-1] == 0xc6a09 && (vt == 0x1ce980 || vt == 0x1ceac0)) {
        args[5] = 1;
        return 0;
    }
    if (k == 4) {
        ((ball_reset_t)0x149b0)(BALL_MANAGER);
        ((ball_place_t)0x14a40)(BALL_MANAGER, args[3]);
        return 1;
    }
    args[5] = items[k];
    return 0;
}

/* the graffiti stop's character page: its draw (fn_115a40, the page object's vtable 0x1d2bb0 [9]) draws each of
 * the 24 portrait sprites (page +0x54[i], made by fn_115770 only for an enabled or the current entry) and the
 * cursor is the pulsing colour of the hovered one, so the cursor on an empty space (IG64) showed nothing (user).
 * The build makes all 24 sprites (0x115842 jne -> jmp) and hooks the loop's `cmp [edi],0; je next` (0x115b54,
 * "cell" stub): 0 = vanilla draw (enabled / current), 1 = next entry; an empty space is drawn only under the
 * cursor, as a dark silhouette and without its name. pause = game object 0x1167, i = the entry, spr = &sprite,
 * pos = its screen position (0x221a48 + 12 i) */
typedef u32 (__attribute__((thiscall)) *page_get_t)(void *pause, u32 page, u32 i);
typedef u32 (__attribute__((thiscall)) *page_cursor_t)(void *pause, u32 page);
typedef void (__attribute__((thiscall)) *spr_colour_t)(void *spr, u32 argb);
typedef void (__attribute__((thiscall)) *spr_draw_t)(void *spr, u32 a, u32 b);
typedef void (__attribute__((fastcall)) *mtx_t)(void *p);
typedef void (*mtx0_t)(void);

u32 rando_char_cell(void *pause, u32 i, void **spr, void *pos)
{
    if (((page_get_t)0x77b90)(pause, 1, i) || ((page_get_t)0x77c10)(pause, 1, i))
        return 0;
    if (((page_cursor_t)0x77b70)(pause, 1) != i)
        return 1;
    u8 *s = *spr;
    ((mtx0_t)0x1ba9c0)();                                  /* (as the vanilla loop: push, the sprite's own, the cell's spot) */
    ((mtx_t)0x1baae0)(*(u8 **)(s + 8) + 0x14);
    ((mtx_t)0x1baaa0)(pos);
    ((spr_colour_t)0x47f40)(s, 0xff202020);
    ((spr_draw_t)(*(void ***)s)[5])(s, 0, 0);
    ((mtx0_t)0x1baa50)();
    return 1;
}

/* power-up boxes: the pickup (0x8e775, the player's contact code) calls this instead of the draw
 * fn_8ae00 (thiscall on the player). The draw picks a slot by the mission header's weights (+412 set
 * A / +444 set B, row = rank - 1, powerups.md); story missions have all zeros, so it always gave
 * item 2, the lightning (user, IG54). A zero row takes rd_pu_weights instead: the cans (items 8, 9)
 * half, the other five 10 each. Multiplayer (weights set) stays vanilla. */
static u8 *game_object(int id);
typedef u32 (__attribute__((thiscall)) *pu_draw_t)(void *player);
typedef u32 (__attribute__((thiscall)) *pu_rand_t)(void *player, u32 n);
typedef void (__attribute__((thiscall)) *pu_weights_t)(void *mission, u32 *out);
static const u32 rd_pu_weights[8] = { 0, 10, 10, 10, 10, 10, 20, 30 };   /* items 1, 2, 3, 4, 6, 7, 8, 9 */

__attribute__((thiscall)) u32 rando_powerup(u8 *player)
{
    u32 w[0x118 / 4] = { 0 }, sum = 0;
    u8 *m = game_object(9);
    if (!m)
        return ((pu_draw_t)0x8ae00)(player);
    ((pu_weights_t)0x4d460)(m, w);
    int row = (int)*(u32 *)(player + 0xfc4) - 1;
    row = row < 0 ? 0 : row > 3 ? 3 : row;
    const u32 *r = w + ((int)*(u32 *)(player + 0xc98) < 0 ? 0x80 : 0) / 4 + 5 + 8 * row;   /* (buf +0x14 / +0x94) */
    for (int k = 0; k < 8; k++)
        sum += r[k];
    if (sum)
        return ((pu_draw_t)0x8ae00)(player);
    u32 x = ((pu_rand_t)0x7f9b0)(player, 100);
    for (int k = 0; k < 8; k++) {
        if (x < rd_pu_weights[k])
            return ((const u32 *)0x20dafc)[k];
        x -= rd_pu_weights[k];
    }
    return 2;
}
