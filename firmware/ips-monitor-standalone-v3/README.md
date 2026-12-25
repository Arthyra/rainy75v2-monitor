# Standalone monitor V3 offline experiment

The reproducible model itself performs no physical flash or device access. A separate
single-unit IPS experiment is recorded in [hardware validation](../../docs/v3-hardware-validation.md).
Candidate constructed in memory from verified
factory IPS 0.02 SHA 32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41.
Never distribute the stock input, model image or executable. Screen main/receiver untouched.
Source derives from project V2 and independently inspected exact factory call boundaries.

Empty wallpaper slots are not decoded surfaces: native stock mode selector 0x0805a8f4
checks wallpaper existence (0x080595fc) and falls back to page 1. V2 therefore required a
fresh cached wallpaper frame and could expire without drawing. V3 does not need any slot.
Stock GUI/misc callbacks still execute. The stock cloud render and state machine are unchanged.
Only the real output call sites are suppressed during explicit active telemetry; native LVGL
flush-ready is invoked on a suppressed transfer to release the native draw buffer.

## Exact hooks
See test_v3_model.py SITES, hash-selected stock BL instructions verified before replacement.
New output paths: 0x0805ac1a (initial direct wallpaper), 0x0805b282 (cached wallpaper),
0x0807ad3c (native LVGL flush; original 0x0805d68a), physical page-select 0x0805ad30.
Actual LVGL readiness 0x0802a85e clears the driver buffer's pending fields. Native driver
pointer saved at 0x20001c68; global LCD_BUSY 0x20001c6c. No native buffer is mutated.
Monitor uses 43 4-row DMA strips, own 2560B pixel buffer; no reuse until actual busy clear.
EXIT/stale/physical page selection disarm and restore current live root (actual
0x0802b0bc(0), native invalidation 0x080305c2) or current valid original wallpaper
framebuffer. No stale saved previous-page pixels, no wallpaper upload/read/write.

## Wire
OP31 ID0 A7/4D54; explicit ENTER ID4 (4-byte LE session) A8/4D54.
ID1 existing R75M 56-byte packet, ID3 existing processed D0+n status, ID2 EXIT.
ID5 visibility: E0/0 armed but waiting; E1/frame sequence while rendering, E2/sequence
only after all 43 strips complete and LCD_BUSY clears on subsequent worker turn,
E3/0 unarmed. Model visibility is DMA completion, not optical hardware confirmation.

## Repro
Portable official Debian LLVM 19.1.7-3~deb12u1, freestanding Cortex-M4 Thumb:
clang-19 --target=arm-none-eabi -mcpu=cortex-m4 -mthumb -ffreestanding -fno-builtin -Oz -Wall -Wextra -Werror -nostdlib --ld-path=ld.lld-19 -Wl,-T,monitor.ld -I. monitor_ips.c monitor_render.c monitor_state.c -o ../monitor-v3.elf
Private local input ../ips-stock.bin exact hash. python test_v3_model.py with Unicorn and
Pillow creates model image in memory, never writes firmware; outputs model-results JSON and preview.
Model: ten behavioral cases, actual stock active root lookup and lvgl_flush_ready executed,
10 exact stock cloud/digital-rain renderer frames identical between unmodified and candidate.
LCD DMA/IRQ, whole GUI refresh and physical panel are modeled boundaries; active-root
invalidate call and next modeled stock flush are tested, not a claim real hardware restores.
Woodfish artwork and native code unchanged by byte audit; exact full lifecycle not modeled.
