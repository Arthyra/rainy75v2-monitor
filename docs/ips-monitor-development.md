# IPS monitoring model (offline only)

> Historical model/preflight stage. The historical V3 evidence is recorded in [V3 hardware validation](v3-hardware-validation.md). See [4D5A](4d5a-handoff.md) for the current single-device milestone. Public V4 hardware output remains gated.

Status, 2026-12-25: **software candidate modeled, physical flash blocked**. Do not load the model image with WOBHub, enter IAP, send test HID packets or install it. The repository ships only source, reproducible tests and evidence, not original manufacturer firmware, patched firmware, ELF or a release image. Existing host preview and passive keyboard battery reads remain available.

## Device and capacity gate

- Normal WOBHub 2.0.15 screen: Rainy75 V2, wired USB, 100%, main v0.89, IPS v0.02. Existing stock HID enumeration identifies VID 36B0 / PID 3075. Official package 20261211-1beta2 pairs main 0.89 with receiver 0.67 and IPS 0.02. No hardware capacity was visible. The main and receiver are intentionally unchanged.
- Manufacturer [IPS 0.02 upgrade input](https://www.wobwxe.com/firmware/rainy75v2/20261211-1beta2/ips.bin), 502925 bytes, SHA256 `32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41`, matches installed WOBHub assets and the community baseline. [Main 0.89](https://www.wobwxe.com/firmware/rainy75v2/20261211-1beta2/main-core.bin), SHA256 `15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05`. Exact input hashes are enforced, but a matching version/hash is not proof of chip capacity or of a personal backup.
- Community [compatibility notes](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/compatibility.md) and [lyrics notes](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/lyrics.md) describe one 1024KiB AT32F435 sample with 4MiB external flash. Bank2 extension requires 1024KiB internal flash and supported family 0x0D. The [chip family specification](https://www.arterychip.com/en/product/AT32F435.jsp) lists capacities affected by SKU and option-byte configurations (256/448/960/1024/1984/4032 KB); consult the [datasheet](https://www.arterychip.com/download/DS/DS_AT32F435_437_V2.12_EN.pdf) for nominal part capacities. Physical marking and configured usable memory are distinct. A sample from another board is not evidence for this device. Here 512KiB is an address-bound illustration, not a claim that a specific 512KiB AT32F435 SKU exists.
- Community OP11 ID14/15 capacity/family reporting is part of custom IPS firmware, not a stock, no-flash way to determine capacity. The public recovery protocol documents programming/erase/verify/end, not an arbitrary original-bootloader read of F_SIZE. In the installed stock app, no supported flash-capacity query was identified: normal UI exposes firmware versions, and the unrelated rainyrt-hardware-check bundle contains key-test logic but no flash/firmware/screen/sensor references or capacity query marker. This is a negative search, not proof that no undisclosed diagnostic exists.
- The official app payload + assumed 16KiB boot area = 519309 bytes, still below 512KiB. Its size cannot prove 1024KiB. The community Bank1 ordinary-patch slot is 4976 bytes (0x0807ec90..0x08080000); this candidate uses 17732 bytes of code/rodata, exceeding that slot by 12756 bytes. It assumes space in Bank2 beginning 0x08080000 and a separate 288-byte state region. Reclaiming stock code or pretending the image works on a smaller effective flash layout is unsafe. A much more limited status page with small bitmap glyphs could be researched separately within that budget, but is not the approved design, is not proven to fit and would still require a flash. Do not start that development just to infer capacity.
- A detector-only Bank1 patch would require two physical flash operations (diagnostic and final). The community basic IPS image is 507904 bytes; plus the 16KiB boot region this is exactly 512KiB. But its documented [IAP erase request](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/docs/protocol.md#5-iap-%E7%83%A7%E5%BD%95%E5%8D%8F%E8%AE%AE%E4%B8%8E-flash-%E5%B8%83%E5%B1%80) specifies only a start address, not an erase length; the community 1024KiB unit erases through 0x080C0000. This exceeds 0x08080000, the 512KiB endpoint. The behavior of the actual bootloader on a smaller-capacity chip is unproven. A small image alone does not bound the erase range; even an otherwise perfect read-only diagnostic cannot guarantee safe installation. A separate detector-only offline model was later evaluated; it is not a released update image or a recommendation to flash. See the preflight notes: the model cannot verify the actual bootloader erase extent.
- Before any physical flash, obtain reliable board-specific capacity/family evidence, ideally vendor confirmation for the exact hardware revision/serial, or qualified read-only hardware inspection (part marking is evidence of nominal capacity, not configured usable memory or bootloader erase range). No undocumented live query, disassembly or IAP has been attempted. If the capacity evidence cannot be obtained, the correct outcome is to remain on the host preview.
- Future hardware validation requires separate explicit authorization; a documented recovery path for the exact user hardware revision and saved personal configuration/wallpaper must be available before starting. The manufacturer IPS package above is a recovery input candidate, not guaranteed recovery and not a personal flash dump. Never downgrade main/receiver to fit this model or presume an unrecoverable screen can be restored.

## Offline design

PC samples every five seconds by default. Existing collectors supply valid optional fields; unavailable data remains unknown. The PC produces a compact, versioned 56-byte R75M v1 body, sequence and session, validity bitmap, sample timestamp, and CRC16/CCITT-FALSE. The `telemetry --dry-run` command never opens HID or writes a report. Synthetic demo input is explicitly marked; live sampling does not synthesize a history. Sampling continues independently of any physical display capability.

The candidate allocates experimental OP31 solely in the offline model. ID0 reports distinctive status A7/value 4D52; ID1 queues validated snapshots; ID2 exits; ID3 returns modeled status. TX/ACK data is strictly distinguished from actual USB transport. Malformed inner/outer lengths, incorrect CRC, out-of-order/duplicate frames and session clashes cannot update the displayed state. The fixed-size history contains up to 13 real samples at timestamps within a 60-second window. The active session expires after 15 seconds; the next valid session may reconnect. Unknown samples and zero values are different. No user hardware operation is exposed here.

The IPS renderer uses approved 320×172 ice-blue dual-ring design, Quicksand 700 numerals/620 labels, rounded raincloud, high-temperature-only warning text, optional CPU/GPU/RAM/VRAM/network and keyboard information. Compact 4-bit glyph atlas and fixed RGB565 drawing primitives use the existing borrowed stock framebuffer rather than allocate a second 110080-byte framebuffer. Valid display updates are deferred while DMA owns the buffer. On timeout the values are cleared once on the idle borrowed surface; stock GUI resumes and the next native full frame is restored. If the native static wallpaper emits no new full frame, its immediate physical redraw timing is unverified. Existing stock queries and non-monitor commands delegate to their original handlers.

## Reproducible offline tests

Host tests (Windows, existing editable install / PYTHONPATH configured):

```powershell
$env:PYTHONPATH = 'src'
python -m pytest -q
python firmware/ips-monitor/test_monitor_render.py
python -m rainy75v2_monitor telemetry --dry-run --demo-mood busy --samples 1
python -m rainy75v2_monitor telemetry --dry-run --hwinfo-gadget --no-lhm --samples 2
```

The second telemetry command reads the host's current data and writes only text output; it neither enables HWiNFO nor connects to the keyboard.

Disposable Linux environment, tested Clang/LLD 19.1.7, Python Unicorn 2.1.4, Capstone 5.0.9 and Pillow 13.0.0; obtain exact manufacturer inputs yourself in a temporary directory, outside the repository. The builder generates an **emulator-only** model with exact stock SHA verification, six stock hook assertions and strict ELF address bounds; it is not an updater or a physical image release.

```sh
python firmware/ips-monitor/build_monitor_model.py --stock /tmp/ips-002.bin --out /tmp/r75m-model --clang /path/to/clang --lld /path/to/ld.lld
python firmware/ips-monitor/monitor_model_test.py --build /tmp/r75m-model
python firmware/ips-monitor/verify_stock089_ack.py --stock /tmp/main-089.bin
```

Model artifacts are never committed; they contain manufacturer bytes and must not be redistributed. Native model image SHA and results in the [build manifest](ips-monitor-model-manifest.json), [ARM test results](ips-monitor-model-results.json) and [reverse path ACK results](ips-monitor-ack-results.json).

Verified offline:
- Both unmodified 0.71 and 0.89 main machine-code dispatchers, queues and UART worker passed 16/16 forward-port tests; see [earlier evidence](stock-forwarding-model-2026-12-25.json).
- Actual Cortex-M machine code entered via six patched original 0.02 branch-link sites with GUI/LCD/DMA/UART boundary models: capability, valid queue/ACK, bad CRC/length, duplicate/out-of-order/session rejection, 13-sample history, native RGB565 framebuffer/canary, DMA ownership, stale mode, new session, explicit exit, and delegated stock query.
- 0.89 actual RISC-V reverse collector accepted 3/3 short IPS ACKs and stored matching bytes. Modeling the vendor-specific seven-byte memory-copy boundary permits 3/3 expected host E4 response buffers to be formed by original dispatcher. Unsupported vendor USB instructions remain afterwards; this is **not** a physical USB ACK or proof of USB timing. Legacy 5703 checksum marker is recorded by the host ACK parser.
- Candidate code 17732 bytes, state 288 bytes, no additional full framebuffer. Actual ARM-rendered 320×172 RGB565 frame SHA256 `533776cbb1c0d4b9c57018d70773106bd97039cc9d14f40f7178b397a1a8bc9e`. Host model comparisons quantify visual similarity; neither image is a physical photo.

Not yet verified: exact board flash/SRAM layout, real physical execution/USB LCD DMA timing/ACK, wallpaper native refresh timing, actual stability/rollback on this unit, physical device writes and live 5-second display loop. A future release must keep the host transport disabled until authenticated-by-protocol capability, capacity and supported hardware checks are all resolved; stock hardware must not receive experimental telemetry.

## Attribution

The implementation uses community MIT protocol and documented stock-model research at commit [7db1f736](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/tree/7db1f7362571c4c79214d73d11b5dbff317eeb5d); full upstream license is [included](../firmware/ips-monitor/UPSTREAM-LICENSE.txt). The glyph atlas derives from the bundled Quicksand variable font under SIL OFL 1.1, with the original copyright and [license](../src/rainy75v2_monitor/fonts/Quicksand-OFL.txt). Model code, test results and source-derived glyphs are included; manufacturer binary input is not.
