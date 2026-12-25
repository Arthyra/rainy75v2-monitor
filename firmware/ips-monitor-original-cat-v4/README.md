# Experimental V4 exact original cat / V3 monitor coexistence

**Historical base source and offline builds (4D56).** Current installed V4 is 4D5A, with single-device physical cat, stock pages, monitor and Fn acceptance. See [current V4 evidence](../../docs/4d5a-handoff.md) and [handoff](../../docs/AGENT-HANDOFF.md). This base-directory build is not 4D5A and must not be flashed as such.

Current source adds the [graphic dashboard D bars (provisional default) / C rings (separate compile-time build)](../../docs/minimal-dashboard.md). The older detailed V4 model tested at e5bd4b8 is a historical baseline below, not the current minimal model hash. Historical V3 (A7/4D54) was the single-device baseline at that stage; the later 4D5A milestone supersedes it. This independent source-only model uses the same stock IPS 0.02 baseline, a new capability A7/4D56 and explicit existing monitor ENTER/EXIT semantics. No original main 0.89 / receiver changes, installer, hardware commands, vendor firmware, private assets or derived firmware image are supplied. No automatic downloading.

## What was reused

The original MIT program at [Toooooooday ca064806](https://github.com/Toooooooday/rainy75v2-bongocat-screen/tree/ca064806d38b6af19f1db8bfae9eb1f6c7fdd464) is the source of the full cat scene, native 320×172 renderer, status bar, input behavior, weather, artwork decoding and original partial LCD scheduling. AZ174's identical original scene demo is described in [the source/visual reference](../../docs/v4-original-cat-reuse.md). `cat_owner.c` is the MIT original renderer adapted for one display owner, metadata in a separately provided CAT.BIN, original button notifications and allocation lifecycle. `cat_game.c/h` retain the original game behavior, with state allocated/released on the cat page. See [CAT_GAME_LICENSE](CAT_GAME_LICENSE) and [UPSTREAM-LICENSE.txt](UPSTREAM-LICENSE.txt). The program MIT grant does not extend to separately copyrighted original art, vendor images, generated pixel data or pre-rendered font sheets. Those are never bundled here.

The display uses the marked S1 GIF plus matched local CAT.BIN only when both validate. The monitor remains standalone, needs no wallpaper, and retains its own explicit lease. The cat renderer detaches and frees caches on switching away; each owner waits for LCD DMA completion. The original local key/card and eight-entry history are volatile on-screen state only, wiped on exit. No PC key hook, raw-key status query, logs, upload or persistence. Missing/corrupt assets are not replaced with fake art. A mid-render file error drops ownership and returns to stock mode. Real hardware performance of the file I/O and allocator is not established by the model.

## Historical base-model offline reconstruction

1. Follow [private original asset preparation](ORIGINAL-CAT-IMPORT.md). Also generate the two original program-cell headers, `cache_font.h` and `ui_assets.h`, into that same **private** original pack directory: using the exact upstream tools and Python/Pillow versions from that guide, call `from assets import ROOT, generate; generate(ROOT/'profiles/keys.json','pink',out/'upstream-art',out)`. This creates additional upstream output in the private directory; none of it goes into the source tree. The generated asset importer separately emits `cat_external.h` and matching CAT.BIN to another private location.
2. Use exact operator-supplied original IPS 0.02 APP SHA-256 `32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41`. No bundled input and no substitute. Reproduce with official LLVM Clang/LLD 19.1.7, from this directory, with paths adjusted to your private files. The linker strictly limits code and state to their existing verified reservations.

```sh
clang-19 --target=arm-none-eabi -mcpu=cortex-m4 -mthumb -ffreestanding -fno-builtin -Oz -Wall -Wextra -Werror -ffunction-sections -fdata-sections -nostdlib --ld-path=ld.lld-19 -Wl,-T,monitor.ld,--gc-sections -I. -I/your/private/original-pack -I/your/private/relocated-pack monitor_ips.c monitor_state.c monitor_render.c cat_owner.c cat_game.c -o /your/private/combined.elf
```

Add `-DRAINY_GRAPHIC_C` to compile the alternate C ring layout rather than default D bars. The no-art build substitutes `cat_owner_stub.c` for `cat_owner.c cat_game.c`, and removes the two private include paths. The stub is specifically for safe reproducible offline monitor regression without original artwork, not an installation option.

3. With Unicorn and Pillow available, run the following offline tests. `test_original_cat_model.py` compares the actual original rebuilt IPS image and original matched CAT.BIN, not an approximate PNG composition. The comparison fixture is the original upstream screen-only rebuild with matching locally generated assets; never flash it. All model image assembly stays in memory.

```sh
python test_v4_full_model.py --stock /your/private/ips-0.02.bin --elf /your/private/combined.elf
python test_original_cat_model.py --stock /your/private/ips-0.02.bin --elf /your/private/combined.elf --assets /your/private/relocated-pack/CAT.BIN --original-image /your/private/upstream-rebuilt/ips.bin --original-assets /your/private/upstream-rebuilt/CAT.BIN
python stress_v4_full_model.py --stock /your/private/ips-0.02.bin --elf /your/private/combined.elf --variant D
python test_minimal_dashboard_arm.py --stock /your/private/ips-0.02.bin --elf /your/private/combined.elf --variant D --expected minimal-native-pixels.json
python test_v4_full_model.py --stock /your/private/ips-0.02.bin --elf /your/private/no-assets.elf
```

## Historical detailed-dashboard baseline (e5bd4b8)

The following measured results apply to the **previous** detailed-dashboard experimental model, not the new C/D builds. See [current minimal-dashboard evidence](../../docs/minimal-dashboard.md) for the new model hashes and results.

- Combined offline image SHA-256 `59693ca9aa526a27686e3c4ff75349c8a54f0de065c46c6b53db3112441e48c4`, ELF `b07c89b450a212bafc3f610d2abcd3ef3e42bf5e321efce77d4cc2ed6e910c2b`. 31,992 bytes of code in 32,768-byte reserved Bank2; 3,216 bytes of fixed state in 4,096-byte reserved RAM. Code end-exclusive 0x08087cf8; state end-exclusive 0x2005fc90. Exactly 11 audited original IPS call sites hooked (no main or receiver); only 40 original program bytes differ. The code and state limits have not been enlarged.
- Complete original cat and HUD, 7 scenes × idle/real stock-key synthetic events: 14 full RGB565 frames identical byte for byte to separately rebuilt original upstream program with matching original local assets.
- 102 complete V3 monitor outputs identical byte for byte against the original V3 host C renderer (0–100% and all unknown); actual ARM model V3 10 behavioral checks retained; 10 stock cloud/digital rain frame hashes equal to unmodified original IPS.
- 20 real ARM model telemetry updates spaced by 5 seconds (including sequence/time rollover), 860 LCD strips and 13-entry current history; 20 matching DMA completion status checks. Cat↔monitor transitions, explicit EXIT, deferred native/media transitions while DMA is busy, local game wipe before free, initial missing/truncated/CRC-mismatch assets, active read failure and RAM boundary canaries all pass.
- Cat bounded heap demand: at most 4,136-byte stock file object + 12,608-byte metadata + two 4,096-byte cache pages + 924-byte game = 25,860 bytes, below the original six-page cache maximum (28,712 bytes). The history decoder reuses the V3 strip storage **only** when ownership changes after DMA. Stock allocator and FAT behavior is stubbed in the model; real-device heap fragmentation and I/O speed remain unverified.
- No-art model: 17,000-byte code, 3,076-byte state; all 10 monitor and 10 stock renderer tests pass. This is not the full cat model.

See [monitor/native results](monitor-native-results.json), [full original scene results](full-cat-final-results.json), [stress results](stress-final-results.json) and [no-art results](no-asset-model-results.json). These are synthetic/offline model evidence, no user data, no optical or physical acceptance. This source-only model deliberately does not supply an updater, automatic S1 replacement, CAT.BIN installation or physical 4D56 host gate. The actual validated V3 firmware/runtime has not changed.
