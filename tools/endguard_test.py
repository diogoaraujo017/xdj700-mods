#!/usr/bin/env python3
"""endguard_test.py -- UTILITY > END WARNING and SAFETY LOOP (tools/endguard).

Runs the REAL compiled module (eg.elf) on a bare SH-4 against a made-up track:
no firmware, no deck. The deck's side is a few lines of Python: it takes the
BEAT LOOP pad out of the key memory and plays the loop. Checked: the loop starts
on the right "1", with the right length, once per run-in; everything it must
leave alone; the edge's bars, colours and beat; the fills in the drawing list.
Needs the SH compiler and the built modules (build.sh of endguard and utility).
Run: .venv/bin/python tools/endguard_test.py [loop | edge | list | rows]
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path[:0] = [".", "tools"]
import hide_beats_test as H                            # noqa: E402
import mysettings as MS                                # noqa: E402
from hide_beats_test import Box, chk                   # noqa: E402

UN = 0xA0000000
SYSMS, POSL, LEN, CNT, TAB, PREV = 0x0B704A80, 0x0C0E6D18, 0x0BA3C050, 0x0BA3C05C, 0x0BA3C060, 0x0BA3BCCC
REC, SLIP, KEYB, KIND, TRK = 0x0BA6D0E4, 0x0B6C3E4C, 0x0B6C7A28, 0x0B6C3E7C, 0x09D246D4
BEAT = 468.75
SIZE = {0xA: 4, 0xB: 8, 0xC: 16}
SIZE2 = {8: 4, 5: 8, 7: 16}
AMBER, RED = 0xFC00, 0xF800


class Deck(Box):
    """a track of `beats` beats at 128 BPM with `quiet` silent beats at its end"""
    def __init__(self, beats=400, quiet=0, first=0, tail=300, warn=0, loop=1):
        super().__init__("build/endguard/eg.elf", 0x09870000)
        m = self.m
        self.ms, self.t, self.rate, self.takes, self.kind = 0.0, 100_000, 1.0, True, 0
        self.loops = []                                # (first beat, beats) the deck was asked for
        self.loop, self.n, self.busy, self.pressed = None, beats, 0, []
        ln = beats * BEAT + tail
        self.len = ln
        m.w32(LEN, int(ln * 3 / 20)); m.w32(CNT, beats); m.w32(TRK, 7)
        for i in range(beats):
            m.w32(TAB + 8 * i, round(i * BEAT)); m.w32(TAB + 8 * i + 4, (i - first) % 4 + 1)
        for c in range(400):
            m.w8(PREV + 2 * c, 25 if (c + 1) * ln / 400 <= (beats - quiet) * BEAT + tail else 1)
        m.w8(MS.MSWARN, warn); m.w8(MS.MSLOOP, loop); m.w8(MS.MSOFF, 0)
        m.w32(SLIP, 0); m.w32(KIND, 0); m.w32(REC, 0)

    beat = property(lambda s: s.ms / BEAT)

    def go(self, beat):
        self.ms = beat * BEAT

    def play(self, beats, step=12, see=None):
        """`step` ms per panel frame (a deck: about 3)"""
        n = 0
        while n * step < beats * BEAT:
            n += 1
            self.t += step
            if self.ms < self.len: self.ms += step * self.rate
            if self.loop and self.ms >= self.loop[0] + self.loop[1] * BEAT: self.ms -= self.loop[1] * BEAT
            m = self.m
            m.w32(SYSMS, self.t); m.w32(POSL, int(self.ms * 3 / 20))
            m.w16(KEYB + 80, 0); m.w16(KEYB + 82, 0)   # the panel parser: a fresh key picture
            self.call("eg_tick")
            k, code = m.r16(KEYB + 80), m.r16(KEYB + 82)
            if k: self.pressed.append(self.beat)
            if k and self.takes and not self.loop and self.beat >= self.busy:
                size = (SIZE2 if self.kind else SIZE)[code]
                assert size == 1 << k - 2, (k, code)
                self.loop = (self.ms, size); m.w32(REC, 0x68)
                self.loops.append((round(self.beat, 1), size))
            if see is not None: see.append((self.beat, m.r32(self.sy["eg_draw"])))

    def leave(self):                                   # RELOOP/EXIT
        self.loop = None; self.m.w32(REC, 0x64)


def near(got, want):
    return len(got) == len(want) and all(b == d and c <= a < c + 0.2 for (a, b), (c, d) in zip(got, want))


def loop():
    def one(what, want, start=350, run=60, prep=None, **k):
        d = Deck(**k); d.go(start)
        if prep: prep(d)
        d.play(run)
        chk(f"{what}: {d.loops}", near(d.loops, want))
        return d
    # 400 beats: the last "1" is beat 396, so 4 bars start at 380
    one("4 bars", [(380, 16)], start=372, run=40)
    one("2 bars", [(388, 8)], start=380, run=30, loop=2)
    one("1 bar", [(392, 4)], start=384, run=30, loop=3)
    one("SAFETY LOOP off: nothing", [], start=372, run=30, loop=0)
    one("bars that start on another beat", [(382, 16)], start=374, run=16, first=2)
    one("40 silent beats at the end: loops the music, not the silence", [(344, 16)], start=332, run=20, quiet=40)
    d = one("half the waveform still missing: nothing in the middle of the track", [], start=192, run=20, prep=lambda d: [d.m.w8(PREV + 2 * c, 0) for c in range(200, 400)])
    chk("  and no edge", d.m.r32(d.sy["eg_draw"]) == 0)
    one("the pads' other table", [(380, 16)], start=374, run=12, prep=lambda d: (setattr(d, "kind", 1), d.m.w32(KIND, 1)))
    one("MODS OFF: nothing", [], start=372, run=30, prep=lambda d: d.m.w8(MS.MSOFF, 1))
    one("SLIP: nothing", [], start=372, run=30, prep=lambda d: d.m.w32(SLIP, 1))
    one("no beat grid: nothing", [], start=372, run=30, prep=lambda d: d.m.w32(CNT, 0))
    one("jumped in 11 beats before the end: what fits", [(388, 8)], start=385, run=14)
    one("jumped in 5 beats before the end: 1 bar", [(392, 4)], start=389.5, run=12)
    d = one("paused in front of it: nothing", [], start=379.9, run=6, prep=lambda d: setattr(d, "rate", 0))
    chk("  and no edge", d.m.r32(d.sy["eg_draw"]) == 0)
    one("backwards over it: nothing", [], start=381.5, run=4, prep=lambda d: setattr(d, "rate", -1))

    d = one("held for a long time", [(380, 16)], start=374, run=60)
    chk("  the edge is steady red meanwhile", d.m.r32(d.sy["eg_draw"]) == 16 << 16 | RED)
    d.leave(); d.play(20)
    chk(f"left with RELOOP/EXIT: the track plays to its end: {d.loops}", len(d.loops) == 1 and d.ms >= d.len)
    d.go(372); d.play(12)
    chk(f"gone back before it: armed again: {d.loops}", near(d.loops, [(380, 16)] * 2))
    d.leave(); d.m.w32(TRK, 8); d.m.w32(LEN, d.m.r32(LEN) - 1); d.go(376); d.play(8)
    chk(f"another track: armed: {d.loops}", len(d.loops) == 3)

    d = Deck(); d.go(376); d.loop = (376 * BEAT, 8); d.m.w32(REC, 0x68); d.play(20)
    chk("the DJ's own loop is left alone", not d.loops)
    d.go(376); d.play(3); d.leave(); d.play(20)
    chk(f"  left before the last bars: the safety loop comes: {d.loops}", near(d.loops, [(380, 16)]))
    def mark(d, beat): d.m.w32(REC, 0x40); d.m.w32(REC + 4, int(beat * BEAT * 3 / 20)); d.m.w32(REC + 8, 0xFFFFFFFF)     # noqa: E704 (LOOP IN)
    d = Deck(); d.go(376); d.play(1); mark(d, 377); d.play(9); chk("LOOP IN just before it, still open 6 beats later: nothing", not d.loops and not d.pressed)
    d.loop = (377 * BEAT, 9); d.m.w32(REC, 0x68); d.m.w32(REC + 8, int(386 * BEAT * 3 / 20)); d.play(20)
    chk("  LOOP OUT: the DJ's loop plays", not d.pressed)
    see = []; d.play(3, see=see); chk("  and the edge flashes on, not steady", any(v == 0 for _, v in see))
    d.go(383); d.play(1); d.leave(); d.play(20)
    chk("  left past the point where ours starts: the track plays to its end", not d.pressed and d.ms >= d.len)
    d = Deck(); d.go(376); mark(d, 377); d.play(26); chk(f"LOOP IN and never LOOP OUT: the last bar: {d.loops}", near(d.loops, [(392, 4)]))
    d = Deck(); d.go(376); mark(d, 200); d.play(8); chk(f"LOOP IN long ago, as a cue: as always: {d.loops}", near(d.loops, [(380, 16)]))
    d = one("refused once: taken on the same beat", [(380.3, 16)], start=374, run=12, prep=lambda d: setattr(d, "busy", 380.1))
    chk(f"  and pressed twice, not more ({len(d.pressed)} frames: 4 + 2)", len(d.pressed) == 6)
    d = one("paused right after a refused press: nothing more", [], start=379, run=1.1, prep=lambda d: setattr(d, "takes", False))
    n = len(d.pressed); d.rate = 0; d.play(4); chk("  no press while it stands", len(d.pressed) == n)
    d = Deck(); d.takes = False; d.go(376); d.play(6); d.takes = True; d.play(8)
    chk(f"a press the deck did not take: again on the next \"1\": {d.loops}", near(d.loops, [(384, 8)]))


def edge():
    def lit(d, a, b):
        see = []; d.go(a); d.play(b - a, step=30, see=see)
        out = []
        for x, v in see:
            if v and (not out or out[-1][1] != v or x - out[-1][2] > 0.2): out.append([x, v, x])
            elif v: out[-1][2] = x
        return [(round(x, 1), v >> 16, v & 0xFFFF, round(y - x, 1)) for x, v, y in out]
    at = lambda r: [int(x) for x, *_ in r]             # noqa: E731
    d = Deck(loop=0)                                   # end = beat 396; 32 bars before it = 268
    r = lit(d, 260, 284)
    chk(f"32 bars: once a bar from beat 268: {r}", at(r) == [268, 272, 276, 280] and all(w == 16 and c == AMBER for _, w, c, _ in r))
    r = lit(d, 332, 340)
    chk(f"16 bars: every 2nd beat: {r}", at(r) == [332, 334, 336, 338] and all(y < 0.6 for *_, y in r))
    r = lit(d, 364, 372)
    chk(f"8 bars: every beat, wide, red: {r}", at(r) == list(range(364, 372)) and all(w == 24 and c == RED for _, w, c, _ in r))
    r = lit(d, 397, 398.9)
    chk(f"after the last \"1\": still: {r}", len(r) == 2)
    for v, first in ((1, 332), (2, 364)):
        r = lit(Deck(loop=0, warn=v), first - 8, first + 2)
        chk(f"END WARNING {('32', '16', '8')[v]} BARS starts at {first}: {r}", at(r)[:1] == [first])
    chk("END WARNING OFF: nothing", not lit(Deck(loop=0, warn=3), 380, 390))
    d = Deck(loop=0); d.m.w8(MS.MSOFF, 1)
    chk("MODS OFF: nothing", not lit(d, 380, 390))
    d = Deck(loop=0, beats=64)
    chk("a short track: only in its second half", not lit(d, 0, 28) and lit(d, 40, 44))
    d = Deck(loop=0); d.go(380); d.play(3.2, step=30); d.rate = 0; d.play(2, step=30)
    chk("paused: gone", d.m.r32(d.sy["eg_draw"]) == 0)


def lists():
    d = Deck(); m = d.m
    REQ, L = 0x0A000100, 0xAE760000
    body = [0x18000000, 0xD0, 0x031F01DF, 0x40000000, 0]
    def put(dst, words=body, room=0x0E768000):         # noqa: E306
        w = words + [0x12000001, 0]
        for i, x in enumerate(w): m.w32(L + 4 * i, x)
        for i in range(40): m.w32(L + 4 * (len(w) + i), 0xDEAD0000)
        m.w32(REQ, L); m.w32(REQ + 4, 0x0E760000); m.w32(REQ + 8, room); m.w32(REQ + 12, dst); m.w32(REQ - 4, L + 4 * len(w))
        d.call("eg_edge", 0, REQ)
        return [m.r32(L + 4 * i) for i in range((m.r32(REQ - 4) - L) // 4)]
    same = body + [0x12000001, 0]
    d.set("eg_draw", 0)
    chk("no edge: the list is untouched", put(0x0E780000) == same)
    d.set("eg_draw", 24 << 16 | RED)
    chk("a list into the UI layer: untouched", put(0xA9D52B00) == same)
    chk("no room in the list's memory: untouched", put(0x0E780000, room=0x0E760040) == same)
    for fb in (0x0E780000, 0x0E83B800):
        w = put(fb)
        assert w[:5] == body and w[5:8] == [0x18000000, 0x88, 0] and w[-2:] == [0x12000001, 0], [hex(x) for x in w]
        px = {}
        for i in range(8, len(w) - 2, 6):
            op, rop, c, lr, ud, a = w[i:i + 6]
            assert (op, rop, c) == (0xA0002000, 0xCC, RED)
            x, y = a >> 16, a & 0xFFFF
            for yy in range(y - (ud >> 16), y + (ud & 0xFFFF) + 1):
                for xx in range(x - (lr >> 16), x + (lr & 0xFFFF) + 1): px[xx, yy] = px.get((xx, yy), 0) + 1
        want = {(x, y) for x in range(800) for y in range(480) if x < 24 or x >= 776 or y < 24 or y >= 456}
        chk(f"picture {fb:#x}: exactly the edge, every pixel once", set(px) == want and set(px.values()) == {1})
    # a PC-relative load in a delay slot is an illegal instruction on the deck, not in the emulator
    import subprocess
    dis = subprocess.check_output(["work/sh-tools/bin/sh-elf-objdump", "-d", "build/endguard/eg.elf"], text=True)
    ops, pool = [], set()
    for x in dis.splitlines():
        f = x.split("\t")
        if len(f) < 3 or not f[0].strip().endswith(":"): continue
        a = int(f[0].strip()[:-1], 16)
        q = re.match(r"([0-9a-f]+) <", f[3]) if len(f) > 3 and f[2].startswith("mov") else None
        if a not in pool:                              # (constants between the functions are not code)
            if q: pool.update(range(int(q[1], 16), int(q[1], 16) + (2 if f[2] == "mov.w" else 4)))
            ops.append((f[2].strip(), bool(q)))
    bad = [a for (a, _), (_, q) in zip(ops, ops[1:]) if q and a in ("bra", "bsr", "jmp", "jsr", "rts", "braf", "bsrf", "bt.s", "bf.s", "bt/s", "bf/s", "rte")]
    chk(f"no PC-relative load in a delay slot {bad}", not bad)


def rows():
    import utility as U
    b = Box("build/utility/ut.elf", 0x09794000)
    m = b.m
    m.w16(0x08DD0C6E, 0x000B); m.w16(0x08DD0C70, 0xE001)     # the deck's draw routine: just returns
    def text(a):
        s = ""
        while m.r16(a): s += chr(m.r16(a)); a += 2
        return s
    for nm, ad, want in (("END WARNING", MS.MSWARN, ["32 BARS", "16 BARS", "8 BARS", "OFF"]),
                         ("SAFETY LOOP", MS.MSLOOP, ["OFF", "4 BARS", "2 BARS", "1 BAR"])):
        r = b.sy["ut_tab"] + U.REC * (U.STOCK_N + U.ROWS.index(nm))
        val = lambda i: text(m.r32(m.r32(r + 4) + 4 * i))    # noqa: E731
        m.w32(0x09870000, 0); b.call("ut_draw", r, 0)
        chk(f"{nm} without the module: NOT INSTALLED", val(0) == "NOT INSTALLED" and m.r32(r + 8) == 1)
        m.w32(0x09870000, 0x31444745); b.call("ut_draw", r, 0)
        got = [val(i) for i in range(m.r32(r + 8))]
        chk(f"{nm}: {got}, starts at {val(m.r32(r + 12))}", got == want and m.r32(r + 12) == 0)
        for v in (3, 2, 1, 0):
            m.w32(r + 16, v); b.call("ut_commit", r); m.w32(r + 16, 0xFFFFFFFF); b.call("ut_draw", r, 0)
            chk(f" {nm} {want[v]}", m.r8(ad) == v and m.r32(r + 12) == v)


def main():
    parts = dict(loop=loop, edge=edge, list=lists, rows=rows)
    for n in sys.argv[1:] or parts: parts[n]()
    print("RESULT:", "PASS" if not H.bad else f"{H.bad} FAILED")
    return H.bad != 0


if __name__ == "__main__":
    sys.exit(main())
