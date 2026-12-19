/* Free physical memory: MmQueryStatistics (xboxkrnl ordinal 181; not in the game's imports, so found through the kernel's PE
 * export table at 0x80010000). Shared by rando.c (mem_poll) and mods/trr/trr.c (mem_free); needs u8 / u32. */
struct mm_stats { u32 len, total, avail, vcommit, vreserve, cache, pool, stack, image; };   /* (avail: 4 KB pages) */
typedef u32 (__attribute__((stdcall)) *mm_query_t)(struct mm_stats *s);   /* (0 = done) */

static inline __attribute__((always_inline)) void mm_find(mm_query_t *query)   /* (unchanged: no kernel there, Cxbx-Reloaded) */
{
    u8 *k = (u8 *)0x80010000u;
    if (k[0] == 'M' && k[1] == 'Z') {
        u8 *pe = k + *(u32 *)(k + 0x3c), *e = k + *(u32 *)(pe + 0x78);
        u32 base = *(u32 *)(e + 0x10), n = *(u32 *)(e + 0x14), *f = (u32 *)(k + *(u32 *)(e + 0x1c));
        if (*(u32 *)pe == 0x4550 && 181 >= base && 181 - base < n)
            *query = (mm_query_t)(k + f[181 - base]);
    }
}
