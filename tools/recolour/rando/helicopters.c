/* Helicopters outside Kibogaoka. A part of rando.c, which includes them all in order (one unit). */

/* Helicopters outside Kibogaoka (FB6, user FB5: "the hellicopters werent attacking me") [V code]: the heli's flight AND
 * attack are paths baked into the Heli file in Kibogaoka's coordinates: spawn fn_e0a20 (count > 1: at the end of path
 * [file +0x14 + 8n], n = point 0's +0xc), the attack check fn_e1240 (the player near the path's end), the swoop
 * fn_e12c0 and the return fn_e0b30 all sample fn_5e110(track, t, 0, out xyz) (+ fn_e12c0's [ai +0xc0] track). The 5 calls
 * come here, esi = the heli AI (each caller's `mov esi, ecx`): a heli whose point 0 carries HELI_MARK at +0x14 (the
 * build's, ch8_pool.heli_records) has its path shifted by point 1's xyz (vanilla point 0 -> the new spot). */
#define HELI_MARK 0x494c4548u   /* ("HELI") */
#define HELR_MARK 0x524c4548u   /* ("HELR", Kibo Helicopters: the path turned (point 1 +16 / +20 = cos, sin) round point 1's xyz,
                                 * the vanilla path's start, and moved onto point 0's xyz, the user's spot) */
typedef void (*path_t)(u8 *track, float t, u32 z, float *out);
#define PATH_SAMPLE ((path_t)0x5e110)

/* The Zero Beat fight's helicopters (FB16-FB18, user 2026-12-16: "cycle arounf shibuya terminal", then "switch them to the
 * vanilla style"): marked "HELC", their points = a circuit: spot, the curve to the next spot, next spot, ...
 * (ch8_pool.ROUTES; spot k of both routes = pair k). Vanilla [V code]: state 4 (fn_e17d0) hovers, aims and fires; 2 (fn_e12c0)
 * turns to the path; 3 flies it (a baked track, 120 frames at 0.5 a frame, ~4 s) and 4 again at its end; it leaves when the
 * player is over 250 away and nearer to the path's other end (fn_e1240). The same here with the circuit's pairs for ends:
 * rando_heli_hover leaves when the player is over 250 from the helicopters and nearer to another pair, the shorter way round,
 * a leg at a time; every sample comes from the leg's curve (FB21: heli_at). Two helicopters: one
 * decision for both, from both routes' spots, once both have arrived (one beaten: its hooks stop, `seen`). */
#define HELC_MARK 0x434c4548u   /* ("HELC") */
#define HELI_NEAR 250.0f   /* (vanilla's, 0x217d44) */
static struct heli_c { u8 *ai, *rec; u32 leg, k, seen, born; int go; } heli_c[2];   /* (legs flown, the spot it is at / leaves, the way: 1 / -1, 0 = stays) */

static struct heli_c *heli_slot(u8 *ai, int spawn)
{
    struct heli_c *s = 0;
    for (int i = 0; i < 2 && !s; i++)
        if (heli_c[i].ai == ai)
            s = &heli_c[i];
    if (!s)   /* (a new one: the slot not taken by a helicopter that spawned in this frame) */
        s = heli_c[0].ai && heli_c[0].born == rd_frame_no && heli_c[0].leg == 0 ? &heli_c[1] : &heli_c[0];
    if (s->ai != ai || spawn) {
        s->ai = ai;
        s->leg = s->k = 0;
        s->go = 0;
        s->born = rd_frame_no;
        s->rec = *(u8 **)(ai + 0x70);
        struct heli_c *o = &heli_c[s == heli_c];
        if (o->born != rd_frame_no)   /* (the last try's: gone) */
            o->ai = 0;
    }
    s->seen = rd_frame_no;
    return s;
}

/* The flight (FB21, user on FB19 / FB20: "the routes they take look scuffed"): a leg = a cubic curve p c d q flown in `frames`
 * (by its length, the pair's longer one: ch8_pool), slow - steady - slow, and the helicopter leans as vanilla's tracks do [V
 * data, fitted on Heli.bin's 8]: up = (0, 1, 0) + 0.00092 x its speed + 0.0013 x its acceleration (units, seconds; level),
 * so forward as it gains speed, back as it brakes, into the turns. Vanilla: 20 degrees mean, 33-42 at most. */
struct heli_leg { const float *p, *c, *d, *q; float frames; };

static u32 heli_leg(const struct heli_c *s, const u8 *rec, u32 n, struct heli_leg *g)   /* (its data: 24 bytes a spot (+16 the leg's frames), 24 the curve's c, d) */
{
    u32 to = (s->k + (s->go < 0 ? n - 1 : 1)) % n;
    const float *l = (const float *)(rec + 48 * (s->go < 0 ? to : s->k));
    g->p = (const float *)(rec + 48 * s->k);
    g->q = (const float *)(rec + 48 * to);
    g->c = l + (s->go < 0 ? 9 : 6);
    g->d = l + (s->go < 0 ? 6 : 9);
    g->frames = l[4] >= 60.0f ? l[4] : 240.0f;
    return to;
}

#define HELI_RAMP 0.35f   /* (the part of the time it gains speed, and brakes) */
static float heli_ease(float t)
{
    int back = t > 0.5f;
    if (back)
        t = 1.0f - t;
    if (t < 0.0f)
        t = 0.0f;
    float x = t * (1.0f / HELI_RAMP);
    t = (t < HELI_RAMP ? HELI_RAMP * x * x * x * (1.0f - 0.5f * x) : t - 0.5f * HELI_RAMP) * (1.0f / (1.0f - HELI_RAMP));
    return back ? 1.0f - t : t;
}

static void heli_at(const struct heli_leg *g, float t, float *o)
{
    float e = heli_ease(t), u = 1.0f - e;
    for (int j = 0; j < 3; j++)
        o[j] = u * u * u * g->p[j] + 3.0f * e * u * (u * g->c[j] + e * g->d[j]) + e * e * e * g->q[j];
}

static u32 heli_ang(float a, float b)
{
    return (u32)((int (*)(float, float))0x14c7d0)(a, b) & 0xFFFF;
}

static void heli_tilt(const struct heli_leg *g, float t, float *out, float tx, float tz)
{
    float a[3], b[3], m[3], l[2], h = 0.02f, sec = 0.02f / 60.0f * g->frames;
    heli_at(g, t - h, a);
    heli_at(g, t, m);
    heli_at(g, t + h, b);
    for (int j = 0; j < 2; j++)
        l[j] = 0.00092f * (b[2 * j] - a[2 * j]) / (2.0f * sec) + 0.0013f * (b[2 * j] - 2.0f * m[2 * j] + a[2 * j]) / (sec * sec);
    float k = rd_sqrt(l[0] * l[0] + l[1] * l[1]);
    if (k > 0.8f) {   /* (39 degrees) */
        l[0] *= 0.8f / k;
        l[1] *= 0.8f / k;
    }
    k = 1.0f / rd_sqrt(1.0f + l[0] * l[0] + l[1] * l[1]);
    float y[3] = { l[0] * k, k, l[1] * k }, z[3], x[3];   /* (the axes: y up, z the tail, x) */
    k = -(tx * y[0] + tz * y[2]);
    z[0] = -tx - k * y[0];
    z[1] = -k * y[1];
    z[2] = -tz - k * y[2];
    k = rd_sqrt(z[0] * z[0] + z[1] * z[1] + z[2] * z[2]);
    if (k < 0.001f)
        k = 0.001f;
    for (int j = 0; j < 3; j++)
        z[j] /= k;
    for (int j = 0; j < 3; j++)
        x[j] = y[(j + 1) % 3] * z[(j + 2) % 3] - y[(j + 2) % 3] * z[(j + 1) % 3];
    k = z[2] < 0.0f ? -1.0f : 1.0f;   /* (the game's order: x, then y, then z; of the two ways to write it the one with small x / z) */
    ((u32 *)out)[3] = heli_ang(k * y[2], k * z[2]);
    ((u32 *)out)[4] = heli_ang(-x[2], k * rd_sqrt(x[0] * x[0] + x[1] * x[1]));
    ((u32 *)out)[5] = heli_ang(k * x[1], k * x[0]);
}

/* (`from`: the call's return address) */
static __attribute__((noinline)) void heli_circuit(u8 *ai, u8 *rec, u32 from, float *out)
{
    u32 n = *(u32 *)(ai + 0x6c) / 2;
    struct heli_c *s = heli_slot(ai, from == 0xe0aa8);
    float f = 0.0f;
    if (from == 0xe1284) {   /* (the player near the path's end? rando_heli_hover's) */
        out[0] = out[1] = out[2] = 1.0e7f;
        return;
    }
    if (from == 0xe0b84)   /* (the leg's end) */
        f = 1.0f;
    else if (from == 0xe153d)   /* (in the air: its clock, 0 -> 119, rando_heli_step) */
        f = *(float *)(ai + 0xc8) * (1.0f / 119.0f);
    struct heli_leg g;
    u32 to = heli_leg(s, rec, n, &g);
    heli_at(&g, f, out);
    float e = heli_ease(f), u = 1.0f - e, tx = 0.0f, tz = 0.0f;
    tx = u * u * (g.c[0] - g.p[0]) + 2.0f * e * u * (g.d[0] - g.c[0]) + e * e * (g.q[0] - g.d[0]);
    tz = u * u * (g.c[2] - g.p[2]) + 2.0f * e * u * (g.d[2] - g.c[2]) + e * e * (g.q[2] - g.d[2]);
    if (from == 0xe153d)
        heli_tilt(&g, f, out, tx, tz);
    else {
        ((u32 *)out)[3] = ((u32 *)out)[5] = 0;
        ((u32 *)out)[4] = heli_ang(-tx, -tz);   /* (its nose is at -z) */
    }
    if (from == 0xe0b84) {
        s->leg++;
        s->k = to;
        s->go = 0;
    }
}

/* 0xe0b4b, the flight's clock (fn_5e030, cdecl: t += 0.5 a frame up to 119): the leg's own length in frames */
u32 rando_heli_step(u8 *track, float *t, float rate, u32 once)
{
    u8 *ai = (u8 *)t - 0xc8, *rec = *(u8 **)(ai + 0x70);
    if (rec && *(u32 *)(rec + 0x14) == HELC_MARK) {
        struct heli_leg g;
        struct heli_c *c = heli_slot(ai, 0), *o = &heli_c[c == heli_c];
        heli_leg(c, rec, *(u32 *)(ai + 0x6c) / 2, &g);
        rate = 119.0f / g.frames;
        if (*t <= 0.0f && o->ai && rd_frame_no - o->seen <= 5 && o->leg == c->leg && o->go
            && (*(u32 *)(o->ai + 8) == 2 || *(u32 *)(o->ai + 8) == 4))   /* (the other still turns: they leave together) */
            return 0;
    }
    return ((u32 (*)(u8 *, float *, float, u32))0x5e030)(track, t, rate, once);
}

static float heli_gap(const float *a, const float *b)   /* (squared) */
{
    float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return x * x + y * y + z * z;
}

/* 0xe187c, the hover's aim (fn_e1110), thiscall */
__attribute__((thiscall)) void rando_heli_hover(u8 *ai)
{
    ((void (__attribute__((thiscall)) *)(u8 *))0xe1110)(ai);
    u8 *rec = *(u8 **)(ai + 0x70);
    if (!rec || *(u32 *)(rec + 0x14) != HELC_MARK)
        return;
    struct heli_c *s = heli_slot(ai, 0), *o = &heli_c[s == heli_c];
    int two = o->ai && rd_frame_no - o->seen <= 5;
    if (two && o->leg != s->leg)   /* (the other is still on its way here) */
        return;
    if (!s->go) {
        const float *pl = (const float *)(*(u8 **)0x257ce4 + 0x7c);   /* (the player, as fn_e1240) */
        u8 *rec2 = two ? o->rec : 0;
        u32 n = *(u32 *)(ai + 0x6c) / 2, best = s->k;
        float here = 0.0f, min = 0.0f;
        for (u32 j = 0; j < n; j++) {   /* (from the spot they are at: a tie stays) */
            u32 k = (s->k + j) % n;
            float g = heli_gap(pl, (float *)(rec + 48 * k)), g2 = rec2 ? heli_gap(pl, (float *)(rec2 + 48 * k)) : g;
            g = g2 < g ? g2 : g;
            if (!j)
                here = min = g;
            else if (g < min) {
                min = g;
                best = k;
            }
        }
        if (here <= HELI_NEAR * HELI_NEAR || best == s->k)
            return;
        s->go = (best + n - s->k) % n <= n / 2 ? 1 : -1;
        if (two)
            o->go = s->go;
    }
    *(u32 *)(ai + 8) = 2;
    *(u32 *)(ai + 0x10) = 0;
}

void rando_heli_path(u8 *track, float t, u32 z, float *out)
{
    u32 esi;   /* (a u32 operand: the host check's 64-bit build takes `mov %esi, r32` too) */
    __asm__ volatile("mov %%esi, %0" : "=r"(esi) : : "memory");
    u8 *ai = (u8 *)(unsigned long)esi;
    u32 from = (u32)(unsigned long)__builtin_return_address(0);
    PATH_SAMPLE(track, t, z, out);
    u8 *rec = ai ? *(u8 **)(ai + 0x70) : 0;
    if (rec && *(u32 *)(rec + 0x14) == HELC_MARK) {
        heli_circuit(ai, rec, from, out);
        return;
    }
    if (rec && *(u32 *)(rec + 0x14) == HELR_MARK) {
        float *p0 = (float *)rec, *pv = (float *)(rec + 24), c = pv[4], sn = pv[5];
        float dx = out[0] - pv[0], dz = out[2] - pv[2];
        out[0] = p0[0] + dx * c + dz * sn;
        out[1] = p0[1] + out[1] - pv[1];
        out[2] = p0[2] + dz * c - dx * sn;
        return;
    }
    if (!rec || *(u32 *)(rec + 0x14) != HELI_MARK)
        return;
    for (int j = 0; j < 3; j++)   /* (point 1 = the shift: only the spawn reads the points, and only point 0's +0xc) */
        out[j] += ((float *)(rec + 24))[j];
}
