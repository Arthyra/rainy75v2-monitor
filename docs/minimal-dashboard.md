# Visual status: technical placeholders only

C and D have not been approved as final art. Their technical evidence is retained without claiming a visual decision.

# Graphic-only ice-blue monitor — experimental V4 candidates

The device-owner's latest preference is qualitative load visualization rather than precise numbers. **D is the provisional default**, with C an independently built alternative rather than a physical runtime layout switch. Earlier numeric A/B experiments were validated separately but superseded by this design.

- **D**: two wide, thick rounded CPU/GPU load bars, large 25 px Quicksand labels, no percentages or temperature numbers.
- **C**: two bold 114 px rings with the same large CPU/GPU labels centered, no percentages or temperature numbers.
- Valid 0% is an empty track; missing data displays a muted dash. Fill is the actual rounded/clipped proportion (including low values, 50%, and 100%), never a minimum artificial fill. A small orange HOT indicator appears only for a known temperature of at least 85°C; normal loads and temperatures remain ice blue. No decorative metrics, fake values or new third-party artwork.
- Existing V3 host runtime still uses its original detailed display. The desktop GUI labels C/D as **V4 offline build previews** and never claims the physically installed V3 displays these layouts. The original seven-scene cat, rain cloud/native pages, egress/lease/ACK behavior and main-controller firmware remain independent and unchanged.

## Actual offline evidence

Both builds fit the same strict existing 32 KiB code / 4 KiB fixed RAM reservation. Only one layout is compiled.

| Layout | Full text bytes | Fixed RAM bytes | Full model SHA-256 |
|---|---:|---:|---|
| D graphic bars | 20,260 | 3,216 | `8248d82960a33d3c790a2b308e54a91ace5cd7445a794603ef60a9efcd3af919` |
| C graphic rings | 24,716 | 3,216 | `a959af6e7b71e098d9686f37f02c0e2b4358ce938a1e5724aa40c8e39701b494` |

Prior detailed experimental 4D56 model at [e5bd4b8](https://github.com/Arthyra/rainy75v2-monitor/commit/e5bd4b8ae660f6b04ab35aff13702ff6d6bb444b) occupied 31,992 bytes of code. D saves 11,732 bytes; C saves 7,276. New no-art regression models occupy 5,268 and 9,726 bytes respectively (3,076 B state). No protected address range was enlarged. Neither new image is an approved installation.

- Both layouts, with and without private original-cat assets, produced exact expected RGB565 frames in four synthetic ARM specimens (16 total, each 43 LCD strips and matching E2 sequence at DMA completion). Eight corresponding desktop Python preview RGB565 frames match all ARM pixel hashes exactly. Preview needs no compiler/HID; in a cloud benchmark, varied frames averaged about 28 ms D / 22 ms C (not a device FPS claim).
- Each full build preserved all 14 original cat frames byte-for-byte against the original native renderer, 10 stock native cloud/rain frames byte-for-byte, 10 monitor/owner checks, cat/monitor/native round trip, media change while DMA busy, original-cat local key-state wipe, missing/invalid/read-failure asset fallback, and RAM guard canaries.
- Each sustained 20 consecutive synthetic ARM sample updates spaced by 5 seconds, 860 strips per layout, sequence/time rollover and bounded 13-point history. No physical test or optical panel confirmation.
- Evidence: [pixel hash fixture](../firmware/ips-monitor-original-cat-v4/minimal-native-pixels.json), [ARM specimen results](../firmware/ips-monitor-original-cat-v4/minimal-arm-results.json) and [full layout validation](../firmware/ips-monitor-original-cat-v4/validation/).

## Build variants (offline only)

Follow [existing original-cat local input and build instructions](../firmware/ips-monitor-original-cat-v4/README.md). Default renderer is D; to build C, append `-DRAINY_GRAPHIC_C` to the same Clang invocation. Each flag compiles a single variant instead of storing two layouts or modifying a physical mode. The public V4 physical runtime remains gated; the later 4D5A D-bar single-device hardware evidence is in [4D5A acceptance](4d5a-handoff.md). Do not flash a generated model.

The monitor-only alpha data are generated from bundled Quicksand OFL glyphs and procedural arcs; no original cat art or generated upstream cat metadata is included. Reproduction with Python/Pillow 13.0.0 (run from repository root, use a fresh local build directory):

```sh
mkdir -p build
python tools/generate_minimal_monitor_assets.py --variant D --font src/rainy75v2_monitor/fonts/Quicksand-Variable.ttf --out build/monitor_assets.h
python tools/generate_minimal_monitor_assets.py --variant C --font src/rainy75v2_monitor/fonts/Quicksand-Variable.ttf --out build/monitor_assets_c.h
python tools/generate_minimal_preview_assets.py --c build/monitor_assets_c.h --d build/monitor_assets.h --out build/minimal_preview_assets.py
```

Generated monitor tables match the checked-in files byte-for-byte in the test environment. The separately pinned private original-cat build must still obtain compatible external assets lawfully and keep them outside the repo.

Offline ARM model verification (from firmware directory, adjust private files):

```sh
python test_minimal_dashboard_arm.py --stock /private/ips-0.02.bin --elf /private/D-full.elf --variant D --expected minimal-native-pixels.json
python stress_v4_full_model.py --stock /private/ips-0.02.bin --elf /private/D-full.elf --variant D
python test_minimal_dashboard_arm.py --stock /private/ips-0.02.bin --elf /private/C-full.elf --variant C --expected minimal-native-pixels.json
python stress_v4_full_model.py --stock /private/ips-0.02.bin --elf /private/C-full.elf --variant C
```

The earlier `test_monitor_pixel_equivalence.py` and old model JSON in this directory document the previous detailed V4 monitor at e5bd4b8. Its old detailed UI intentionally differed from the two new graphical candidates; those pixel hashes are not expected to match the new visuals.

## Native pages and mode switching

No main-controller/receiver patch, no changed physical keymap. On the single developer's existing V3 keyboard, Fn+= was previously used to rotate through original screen pages, including the S1 placeholder, but V4 has not been installed. After separate explicit operator approval and validation of an exact V4 IPS build plus the matching private marked S1.GIF and CAT.BIN, the original physical page rotation can reach S1; only that correctly marked slot with matching assets enters the original BongoCat owner. Leaving it releases the cat state and restores original page behavior. No PC hook/session is required for the cat.

The host monitor is an independent explicit session; on owner exit it returns to the current native page (and to cat if the correct S1 is selected). Current GUI hardware controls can only enter/exit separately verified V3 4D54. 4D56 remains a historical offline model, while 4D5A was verified through a private device-bound session; the GUI does not pretend to identify native page names or send a stock mode-switch command, and never automatically re-enters after disconnect or physical page change.
