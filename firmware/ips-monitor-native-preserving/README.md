# Native-preserving monitor model v2 (offline only)
This separate source tree does not overwrite the previously verified ec36c31...
model or minimal detector 00242208... . It contains self-authored source and
tests only; no vendor binary, flash package, physical USB or IAP code. Do not
use this model for flashing. Exact stock input remains hash-selected
32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41.
Actual device compatibility, physical DMA timing/interrupt races, bootloader
erase bounds, recovery and real page switching are unverified.

## Behavior
Old implicit monitor version capability A7/4D52 is intentionally incompatible.
OP31 ID0 replies A7/4D53. Explicit ID4 ENTER has outer length 15 and 4-byte
nonzero little-endian session nonce, receives A8/4D53 pending; this is not
proof a monitor page is visible. ID1 telemetry must match this session; if
unarmed or mismatched, returns 04/sequence. ID3 unarmed returns 04/0000.
ID2 exits; no auto-reenter. Host must issue ENTER only on deliberate user
action, never a reconnect/sample. Pending arm expires at 15s without a fresh
recognized full-frame cached wallpaper path, even if telemetry continues.
Monitor is constrained to that path, not all native pages. Static wallpaper
without a subsequent draw may need a user-selected wallpaper refresh and
will otherwise fail closed. Do not claim a true new native menu page.

Original object and full-frame pointer ownership must still match, original
geometry 320x172 and idle LCD. No original pixel buffer mutation. Independent
320x4 RGB565 DMA strip fits in 4KiB audited state reservation, frozen snapshot
per 43-strip frame; strip source reused only after stock LCD_BUSY clears.
Original GUI/misc callbacks always delegate. Only the exact positively observed
cached-wallpaper full draw is deferred during active monitor. LCD controller
draw 0x0805d6f2 native routine takes rectangle and width*height DMA, sets busy
before return; asynchronous hardware semantics not established by emulation.
On exit/stale restore exact untouched wallpaper once idle and still owned; if
owner changed or stock mode command arrives disarm without old wallpaper draw.
Stock native UI owns its new screen transition. Some mode commands that do not
trigger a native redraw could leave last screen pixels until native redraw;
actual device page-transition timing is unverified.
New exact native animation draw event hook 0x0805c2be→0x0805eab0 disarms before
native rendering and passes six arguments unchanged. The original native
renderer and native mood update functions remain byte-identical. Top-level
woodfish path has not been positively identified; no broad replacement of
stock GUI/animation or user assets. This is a model, not proof of full native
functionality on a real unit.

## Evidence
- Previous exact model ec36c31... reproduced five defects: no ENTER before
  implicit takeover, original GUI suppression, exit and stale overwrite not
  exact stock restoration without new full draw, unsolicited reentry after
  stale and mode commands. Old model not modified.
- Detector-only 00242208... original single hook confirmed 16 original
  model checks and 546 additional synthetic non-detector frames delegated
  unchanged at original handler boundary; no GUI hook.
- New model 8 groups: protocol version, no implicit takeover, wrong session,
  malformed CRC, queue busy, duplicate/reorder, full wallpaper gate, 43 strips
  and no busy reuse, stock frame bytes unchanged, explicit/stale exact restore,
  ownership loss, pending expire and native mode command/animation priority.
- Actual original native renderer comparison: four raw mode snapshots and
  six mode2 mood states driven by native state update + synthetic counters;
  identical RGB565 output AND native widget state byte-for-byte original vs
  seven-hook new model (see model-results.json). Full physical UI not tested.
- 15 scenes compare original C full frame vs new full frame and all 43
  independent strips; guard pixels intact. Old actual ARM whole-frame
  reference SHA3a5fe95f8bba71517d342ef8e3da57c269150ee96cd169deeaf2a48b1b3d579f
  exactly equals new ARM strip-composed screen with same synthetic fixture.
  Source-only test report/preview; no firmware image persisted.

## Reproduce cloud offline
Dependencies: ziglang==0.15.2 (only temporary cloud compiler), unicorn==2.1.4;
host GCC; Pillow optional for self-authored monitor preview. Use exact stock
0.02 app input independently obtained from official source. Never include it
in a source repository/archive. No hardware operations.

    gcc -O2 -Wall -Wextra -Werror -Dmonitor_render=monitor_render_original -c reference_monitor_render.c -o /tmp/old-render.o
    gcc -O2 -Wall -Wextra -Werror test_strip_render.c monitor_render.c monitor_state.c /tmp/old-render.o -o /tmp/strip-test
    /tmp/strip-test
    zig cc -target thumb-freestanding-eabi -mcpu=cortex_m4 -mthumb -ffreestanding -fno-builtin -Oz -g -Wall -Wextra -Werror -nostdlib -Wl,-T,monitor.ld,-e,rainy_hook_start,--gc-sections,-u,rainy_hook_ips,-u,rainy_hook_gui,-u,rainy_hook_misc,-u,rainy_hook_cached_draw,-u,rainy_hook_image,-u,rainy_hook_native_draw monitor_ips.c monitor_state.c monitor_render.c -o /tmp/model.elf
    python test_native_model.py /private/official-ips-0.02.bin /tmp/model.elf

The Python test reconstructs image in memory only; optional third argument
exports self-authored monitor screenshot. No install image output.
