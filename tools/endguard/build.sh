#!/bin/sh
# END WARNING + SAFETY LOOP module: build/endguard/eg.bin + eg.syms.
# EG_BASE default 0x09870000: the 64 KB between the theme maps and the LINK
# colours (theme maps used it before 2.1.1), inside the loader's bands.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SH=$ROOT/work/sh-tools/bin
OUT=$ROOT/build/endguard
BASE=${EG_BASE:-0x09870000}
LIMIT=0x09871000
mkdir -p "$OUT"
cd "$ROOT/tools/endguard"
DEFS=$("$ROOT/.venv/bin/python" -c "
import sys; sys.path[:0]=['$ROOT','$ROOT/tools']
import mysettings as M
print(f'-DMSOFF={M.MSOFF:#x}u -DMSWARN={M.MSWARN:#x}u -DMSLOOP={M.MSLOOP:#x}u')")
"$SH/sh-elf-gcc" -m4-nofpu -mdiv=call-div1 -ml -Os -Wall -ffreestanding -fno-builtin \
  -ffunction-sections -fdata-sections -nostdlib -Wl,--gc-sections -Wl,-e,_eg_head \
  $DEFS \
  -Wl,--section-start=.entry=$BASE -Wl,-Ttext=$(printf '0x%X' $((BASE + 0x80))) \
  -o "$OUT/eg.elf" eghook.S eg.c -lgcc
"$SH/sh-elf-objcopy" -O binary -j .entry -j .text -j .rodata -j .data "$OUT/eg.elf" "$OUT/eg.bin"
"$SH/sh-elf-nm" "$OUT/eg.elf" | grep -E " (_eg_|_end$)" > "$OUT/eg.syms"
N=$("$SH/sh-elf-objdump" -d "$OUT/eg.elf" | awk -F'\t' 'NF>=3{print $3}' | grep -cE '^(f[a-z.]+|frchg|fschg)\s|fpscr|fpul' || true)
echo "FPU instructions: $N (must be 0)"; [ "$N" = 0 ]
END=$(awk '/ _end$/{print $1}' "$OUT/eg.syms")
[ $((0x$END)) -le $((LIMIT)) ] || { echo "ERROR: end 0x$END past $LIMIT" >&2; exit 1; }
cat "$OUT/eg.syms"; ls -l "$OUT/eg.bin"
