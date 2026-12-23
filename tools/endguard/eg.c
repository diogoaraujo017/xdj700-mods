/* eg.c -- UTILITY > END WARNING and UTILITY > SAFETY LOOP.
 *
 * END WARNING: in the last 32 (16, 8) bars of the playing track the edge of the
 * whole screen flashes on the beat, on every screen, BROWSE too. First once a
 * bar, from 16 bars on every 2nd beat, in the last 8 bars every beat, wide, red.
 *
 * SAFETY LOOP: a track that is about to run out loops its last 4 (2, 1) bars.
 * It is the deck's own BEAT LOOP, pressed for the DJ on the "1", so RELOOP/EXIT,
 * the pads and the loop's own display work as always. Once per run-in: leave the
 * loop and the track plays to its end; go back before it and it is armed again.
 * Not in SLIP (there a beat loop only lasts while the pad is held).
 * The DJ's own loop goes first (real decks, 2026-12-23): one that plays in the
 * run-in counts as this run-in's loop, and after LOOP IN we wait for LOOP OUT
 * until only the last bar is left.
 *
 * "The end" is the last "1" of the beat grid that still has sound before it
 * (the track's small waveform, 400 columns), not the end of the file. Tracks
 * without a beat grid (not analyzed) get neither.
 *
 * The deck puts every picture together from the start (its UI layer over the
 * whole screen, then the live layers), so the edge is four more fills at the
 * end of those lists: nothing has to be put back. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define R8(a)  (*(volatile u8 *)(a))
#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define UNCACHED(a) (((a) & 0x1FFFFFFFu) | 0xA0000000u)

#if !defined(MSOFF) || !defined(MSWARN) || !defined(MSLOOP)
#error MSOFF MSWARN MSLOOP (tools/endguard/build.sh)
#endif
#define SYSMS    R32(0xAB704A80u)       /* 1 ms clock */
#define POSL     R32(0xAC0E6D18u)       /* play position, 1/150 s (written by the audio chip) */
#define TRACKID  0x09D246D4u
#define LEN150   0x0BA3C050u            /* track length, 1/150 s, 0 = none */
#define BEATCNT  0x0BA3C05Cu            /* the beat grid: count ... */
#define BEATTAB  0x0BA3C060u            /*   {u32 ms, u32 beat in the bar 1..4} */
#define PREVIEW  0x0BA3BCCCu            /* 400 x {height 0..31, whiteness} */
#define LOOPREC  0x0BA6D0E4u            /* flags (8 = a loop is playing), in, out */
#define SLIPW    0x0B6C3E4Cu            /* SLIP, 1 = on */
#define KEYB     0x0B6C7A28u            /* keys: +80 = BEAT LOOP pad 1.., +82 = its loop code */
#define LOOPKIND 0x0B6C3E7Cu            /* which of the two code tables the pads use (0x08DD08F2) */
#define FB_LO    0x0E780000u            /* the two display pictures */
#define FB_HI    0x0E8F7000u
#define PRESS    4                      /* panel frames a pad is held */
#define STOPPED  300u                   /* ms without a new position = not playing */
#define STEADY   1000u                  /* ms of plain forward play before the deck is touched */

u32 eg_draw;                            /* the edge now: width << 16 | colour, 0 = none */
u32 eg_loops, eg_edges;                 /* diagnostics: pads pressed, lists drawn into */
u32 eg_end, eg_n;                       /* beat number of the end (0 = unknown), beats in the grid */
static u32 trk, scan_t, last_p, last_t, run_t;
static int last_i;
static u32 press, pad;                  /* frames still to hold, pad 4 5 6 = 4 8 16 beats */
static int again;                       /* the beat a refused press may still be repeated on */
static u32 fired;                       /* this run-in had its loop: 1 ours, 2 the DJ's own */

static u32 at(u32 i)  { return R32(UNCACHED(BEATTAB + 8u * i)); }
static u32 bar(u32 i) { return R32(UNCACHED(BEATTAB + 8u * i + 4u)); }

/* the last "1" with sound up to it */
static void find_end(u32 len, u32 n)
{
    u32 top = 0, c, ms = len * 20u / 3u, i = n;
    eg_end = 0;
    for (c = 0; c < 400; c++) { u32 h = R8(UNCACHED(PREVIEW + 2u * c)) & 31u; if (h > top) top = h; }
    if (top) {
        c = 400;
        while (c && (R8(UNCACHED(PREVIEW + 2u * c - 2u)) & 31u) <= top / 8u) c--;
        if (c >= 300 && c < 400) ms = ms / 400u * c;                 /* more than a quarter silent: the waveform is not all there yet */
    }
    if (ms + 250u > len * 20u / 3u) ms = len * 20u / 3u - 250u;      /* room for the loop's end */
    while (i && at(i - 1) > ms) i--;
    for (c = 0; i && c < 4; c++, i--) if (bar(i - 1) == 1u) { eg_end = i - 1; return; }
}

/* LOOP IN pressed in the last 16 bars and no LOOP OUT yet (an older one was only a cue) */
static int open_in(int i, u32 ms)
{
    u32 in = R32(LOOPREC + 4u);
    if (in == 0xFFFFFFFFu || R32(LOOPREC + 8u) != 0xFFFFFFFFu) return 0;
    in = in * 20u / 3u;
    return in <= ms && in >= (i > 64 ? at((u32)i - 64u) : 0u);
}

/* the BEAT LOOP pad, as the deck's own pad handler leaves it */
static void hold_pad(void)
{
    static const u8 code[2][3] = {{0xA, 0xB, 0xC}, {8, 5, 7}};
    if (!press) return;
    press--;
    if (R16(KEYB + 80)) return;                                     /* the DJ is on a pad */
    R16(KEYB + 80) = (u16)pad;
    R16(KEYB + 82) = code[R32(LOOPKIND) != 0][pad - 4];
}

static u32 edge(int i, u32 ms)
{
    static const u8 bars[4] = {32, 16, 8, 0};
    u32 w = bars[R8(MSWARN) & 3u] * 4u, d, half;
    int rem = (int)eg_end - i;
    if (w > eg_end / 2u) w = eg_end / 2u;                           /* short track: its second half */
    if (rem > (int)w || !w) return 0;
    if (fired == 1u && (R32(LOOPREC) & 8u)) return 16u << 16 | 0xF800u;   /* held by the loop: steady */
    d = i + 1 < (int)eg_n ? at((u32)i + 1u) - at((u32)i) : 500u;
    half = ms - at((u32)i) < d / 2u;
    if (rem <= 32) return half ? 24u << 16 | 0xF800u : 0;
    if (rem <= 64) return half && (bar((u32)i) & 1u) ? 16u << 16 | 0xFC00u : 0;
    return bar((u32)i) == 1u ? 16u << 16 | 0xFC00u : 0;
}

void eg_tick(void)
{
    static const u8 beats[4] = {0, 16, 8, 4};
    u32 t = SYSMS, p = POSL, len = R32(UNCACHED(LEN150)), n = R32(UNCACHED(BEATCNT)), id, ms, lo, hi, on, k;
    int i, dp;
    if (R8(MSOFF) || !len || n < 32u || n > 20000u) { eg_draw = 0; press = 0; trk = 0; eg_end = 0; return; }
    hold_pad();
    id = (R32(UNCACHED(TRACKID)) * 31u + len) * 31u + n;
    if (!id) id = 1;
    if (id != trk) { trk = id; fired = 0; press = pad = 0; last_i = -9; run_t = t; scan_t = t - 5000u; }
    if (t - scan_t > 2000u) { u32 e = eg_end; scan_t = t; eg_n = n; find_end(len, n); if (e != eg_end) run_t = t; }      /* grid and waveform arrive after the track */
    dp = (int)(p - last_p);
    if (dp) {
        if (dp < 0 || dp > 75) run_t = t;                           /* a jump, not play */
        last_p = p; last_t = t;
    } else if (t - last_t > STOPPED) run_t = t;
    if (!eg_end || t - last_t > STOPPED) { eg_draw = 0; return; }
    ms = p * 20u / 3u;
    for (lo = 0, hi = n; lo < hi; ) { u32 m = (lo + hi) / 2u; if (at(m) <= ms) lo = m + 1; else hi = m; }
    i = lo ? (int)lo - 1 : 0;
    on = R32(LOOPREC) & 8u;
    k = beats[R8(MSLOOP) & 3u];
    if (pad && on) { fired = 1; pad = 0; press = 0; }               /* the deck took it */
    if (k && on && fired != 1u) fired = i + (int)k >= (int)eg_end ? 2u : 0u;      /* the DJ's own: where it is left counts */
    if (i + (int)k + 4 < (int)eg_end) fired = 0;                    /* back before it: armed again */
    if (k && !fired && !on && !press && i == last_i + 1 && bar((u32)i) == 1u && t - run_t > STEADY
        && R32(SLIPW) != 1u && i + (int)k >= (int)eg_end
        && (i + 4 >= (int)eg_end || !open_in(i, ms))) {
        while (k > 2u && i + (int)k > (int)eg_end) k /= 2u;         /* came in late: what still fits */
        if (k >= 4u) { pad = k == 16u ? 6u : k == 8u ? 5u : 4u; press = PRESS; again = i; eg_loops++; hold_pad(); }
    }
    /* not taken (the deck was busy reading): once more, still on the same beat. A loop that
     * starts a little late is as long as it should be, so it stays in time */
    if (pad && !fired && !on && !press && again == i && ms - at((u32)i) >= 120u && ms - at((u32)i) < 250u && R32(SLIPW) != 1u) {
        again = -1; press = PRESS; eg_loops++; hold_pad();
    }
    last_i = i;
    eg_draw = edge(i, ms);
}

/* four fills at the end of a list that draws into the display picture */
static u32 fill(u32 w, u32 c, u32 x, u32 y, u32 wd, u32 h)
{
    R32(w) = 0xA0002000u; R32(w + 4) = 0xCCu; R32(w + 8) = c;
    R32(w + 12) = (wd / 2u) << 16 | (wd - wd / 2u - 1u);            /* left | right, up | down of the middle */
    R32(w + 16) = (h / 2u) << 16 | (h - h / 2u - 1u);
    R32(w + 20) = (x + wd / 2u) << 16 | (y + h / 2u);
    return w + 24;
}
void eg_edge(u32 dev, u32 req)
{
    u32 v = eg_draw, l, end, dst, b = v >> 16, c = v & 0xFFFFu, w;
    (void)dev;
    if (!v) return;
    l = R32(req); end = R32(req - 4); dst = R32(req + 12) & 0x1FFFFFFFu;
    if (dst < FB_LO || dst >= FB_HI || l >> 29 != 5u || end < l + 8u || (end - l) & 3u) return;
    if ((end & 0x1FFFFFFFu) + 128u > R32(req + 8) || R32(req + 8) - (l & 0x1FFFFFFFu) > 0x10000u) return;     /* the list's memory */
    if (R32(end - 8) != 0x12000001u || R32(end - 4)) return;        /* the end mark every list has */
    w = end - 8;
    R32(w) = 0x18000000u; R32(w + 4) = 0x88u; R32(w + 8) = 0; w += 12;
    w = fill(w, c, 0, 0, 800, b);
    w = fill(w, c, 0, 480u - b, 800, b);
    w = fill(w, c, 0, b, b, 480u - 2u * b);
    w = fill(w, c, 800u - b, b, b, 480u - 2u * b);
    R32(w) = 0x12000001u; R32(w + 4) = 0;
    R32(req - 4) = w + 8;
    eg_edges++;
}
