#!/usr/bin/env python3
"""endguard_apply.py --survey | (install) | --revert -- END WARNING + SAFETY
LOOP on the DECK (tools/endguard/). RAM only, power-cycle = stock.

UTILITY > END WARNING: the screen's edge flashes in a track's last bars.
UTILITY > SAFETY LOOP: the deck loops the last bars instead of running out.

  --survey   READ-ONLY: the module's area (0x09870000..) must read zero
  (none)     write the module (prev words = the live hooks), LW self-test,
             then arm the touch hook and the display hook (atomic LW each)
  --revert   both hooks back (if we are still first on them)

Install it after every other touch and display mod except the screen look
(5w), which chains in front of anything.
"""
import os
import struct
import sys

sys.path.insert(0, "tools")
HOOKS = ((0x08D5278C, "eg_touch", "eg_tprev", "touch"), (0x08C92E20, "eg_flush", "eg_prev", "display"))
OUT = "build/endguard"
AREA = (0x09870000, 0x09871000)
CODE = ((0x08C00000, 0x08F00000), (0x081D8900, 0x081E1000), (0x0972B000, 0x09A00000))    # firmware or one of our modules


def syms(path=f"{OUT}/eg.syms"):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3:
            out[p[2].lstrip("_")] = int(p[0], 16)
    return out


def main():
    arg = next((x for x in sys.argv[1:] if x in ("--survey", "--revert")), "")
    s = syms()
    base, end = s["eg_head"], s["end"]
    img = open(f"{OUT}/eg.bin", "rb").read()
    if base < AREA[0] or end > AREA[1]:
        sys.exit(f"REFUSED: module {base:#x}..{end:#x} outside {AREA[0]:#x}..{AREA[1]:#x}")
    ok_file = os.path.expanduser(f"~/.xdj700_eg_survey_ok.{base:08x}.{end:08x}")
    import hid
    from xdj700_usb_shell import PIONEER_VID, open_deck, drain
    from rgb_overview_apply import br, read_block, send

    def rd32(h, a):
        return struct.unpack("<I", bytes(br(h, a, 4)))[0]

    def lw(h, addr, val):
        q = f"{addr:x},{val:x}LW".encode() + b"\r\x00"
        h.write(q + b"\x00" * (26 - len(q)))
        drain(h, 0.5)

    if not arg and not os.path.exists(ok_file):
        sys.exit(f"REFUSED: run --survey first for {base:#x}")
    cands = [d for d in hid.enumerate()
             if d["vendor_id"] == PIONEER_VID and d["usage"] == 0x01]
    if len(cands) != 1:
        sys.exit(f"found {len(cands)} shell interface(s)")
    h = open_deck(PIONEER_VID, cands[0]["product_id"], 0x01)
    try:
        drain(h, 1.0)
        send(h, "$CDJ", 1.5)
        live = [rd32(h, p) for p, *_ in HOOKS]
        print(f"touch hook = {live[0]:#x}, display hook = {live[1]:#x} (ours {s['eg_touch']:#x} {s['eg_flush']:#x})")
        if arg == "--survey":
            blk = read_block(h, base, end - base)
            nz = [i for i, b in enumerate(blk) if b]
            if nz:
                sys.exit(f"SURVEY FAIL: {len(nz)} nonzero bytes, first at "
                         f"{base + nz[0]:#x} - nothing written")
            open(ok_file, "w").write("zero\n")
            print(f"SURVEY OK: {base:#x}..{end:#x} all zero")
            return 0
        if arg == "--revert":
            done = []
            for (p, ours, prev, name), cur in zip(HOOKS, live):
                if cur != s[ours]:
                    continue
                v = rd32(h, s[prev])
                lw(h, p, v)
                if rd32(h, p) != v:
                    sys.exit(f"FAIL: {name} hook not restored - power-cycle the deck")
                done.append(name)
            print(f"RESULT: reverted ({', '.join(done) or 'nothing was ours'})")
            return 0
        if live == [s[o] for _, o, _, _ in HOOKS]:
            print("RESULT: PASS (already armed)")
            return 0
        want = bytearray(img) + bytes(end - base - len(img))
        cur = read_block(h, base, len(want))
        ours_live = set()
        for (p, ours, prev, name), v in zip(HOOKS, live):
            o = s[prev] - base
            if v == s[ours]:                      # armed by an earlier run: keep what it chains to
                want[o:o + 4] = bytes(cur[o:o + 4])
            elif any(lo <= v < hi for lo, hi in CODE):
                want[o:o + 4] = struct.pack("<I", v)
            else:
                sys.exit(f"FAIL: unknown {name} hook {v:#x} - nothing written")
            ours_live |= set(range(s[prev], s[prev] + 4))
        if s["eg_touch"] in live or s["eg_flush"] in live:
            ours_live |= set(range(base + len(img), end))      # its variables are in use
        bad = [i for i, (a, b) in enumerate(zip(cur, want))
               if a != b and a and base + i not in ours_live]
        if bad:
            sys.exit(f"FAIL: area +{bad[0]:#x} holds foreign data - nothing written")
        if bytes(cur[:len(img)]) != bytes(want[:len(img)]):
            import fastload
            left = fastload.install_region(h, base, bytes(want), fastload.SESSION_BUDGET,
                                           allow_live=sorted(ours_live), cur=cur)
            if left:
                print(f"RESULT: PARTIAL ({left} B left) - run again")
                return 0
        scratch = s["eg_edges"]
        for val in (0x12345678, 0):
            lw(h, scratch, val)
            if rd32(h, scratch) != val:
                sys.exit("FAIL: LW self-test - nothing armed (deck unchanged)")
        for (p, ours, prev, name), v in zip(HOOKS, live):
            if v == s[ours]:
                continue
            lw(h, p, s[ours])
            if rd32(h, p) != s[ours]:
                lw(h, p, v)
                sys.exit(f"FAIL: {name} hook verify - restored")
        print("RESULT: PASS - UTILITY > END WARNING and SAFETY LOOP")
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    sys.exit(main())
