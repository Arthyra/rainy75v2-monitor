# Rainy75 V2 Monitor

**English** | [简体中文](README.zh-CN.md)

An experimental, source-only project for the **WOB Rainy75 V2 320×172 IPS display**. It combines the original typing companion BongoCat, the factory raincloud and electronic woodfish, and live PC performance monitoring on the same screen. The keyboard main controller and receiver remain stock.

> **V4 / 4D5A — four modes verified on one physical keyboard, 2026-12-26.** This is an experimental engineering milestone, not a universal firmware release or a ready-to-flash download.

## V4 at a glance

| Mode / feature | Physical acceptance |
| --- | --- |
| Original BongoCat scene | Visible on the LCD; typing response confirmed |
| Factory raincloud and woodfish | Both pages and interactions confirmed |
| PC performance monitor | CPU/GPU graphic bars, six DMA-completed frames, normal exit; five further optimized frames averaged 4.47 s apart |
| Screen controls | Fn+= switched from monitoring to BongoCat without the host reclaiming the display; Fn+- off/on confirmed |
| Storage | 3,704 KiB free measured; both cat assets installed and integrity-checked, original S1.BIN preserved |

Only the IPS firmware was changed. Main 0.89 and receiver 0.67 were not programmed. The exact image, physical evidence, and remaining restrictions are in [4D5A hardware acceptance](docs/4d5a-handoff.md).

**Not yet verified:** other hardware batches, wireless live monitoring, long-duration stability, and all reconnect cases. The CPU/GPU bars are a technical placeholder, not the final visual design.

## PC-side features

- Optional HWiNFO Gadget and LibreHardwareMonitor collectors; psutil and NVIDIA-SMI fallbacks. Missing readings remain unknown rather than zero.
- CPU/GPU utilization, temperature, power, memory and network readings where supported.
- Lock-key states and passive keyboard battery notifications; no global key hooks or PC-side raw keystroke logging.
- Five 320×172 PC-only preview themes, 60-second real sample history, and an idle-by-default desktop companion.
- V4 native monitor and storage ownership, serialized acknowledgments, safe mode return and verified asset integrity.

PC previews are not screenshots of the native firmware UI. The desktop preview and public V4 tools do **not** provide a one-click firmware installer or enable uncommissioned physical V4 devices.

## Try the PC tools (Windows PowerShell)

```powershell
python -m pip install -e ".[dev]"
python -m rainy75v2_monitor once
python -m rainy75v2_monitor preview --hwinfo-gadget --no-lhm --out preview.png
python -m rainy75v2_monitor preview --samples 13 --out history.png
python -m rainy75v2_monitor.gui
python -m pytest -q
```

Use HWiNFO Gadget only if HWiNFO is already running and reporting the requested sensors. See [Windows sensor setup and preview guide (Chinese)](docs/sensors-and-preview.md). No driver or startup setting is changed by these commands. The latest host regression at acceptance was **252 tests plus 56 subtests**; the storage dry-run suite earlier passed 42 tests plus 5 subtests.

## Development and documentation

- [V4 4D5A physical evidence](docs/4d5a-handoff.md)
- [Current agent handoff and safety boundaries](docs/AGENT-HANDOFF.md)
- [Original BongoCat integration](docs/v4-original-cat-reuse.md)
- [Firmware source and historical model builds](firmware/ips-monitor-original-cat-v4/README.md)
- [Desktop control center](docs/desktop-gui.md) · [portable packaging](docs/portable.md)
- [Historical V3 hardware validation](docs/v3-hardware-validation.md)

The V4 milestone is kept separate from the historical V3 baseline and the Python package version (`0.1.0`). Future work: better on-screen readability, a unified page lifecycle, reproducible public commissioning, and broader reliability testing. No further physical action is implied by downloading the source.

## License and acknowledgments

Our source code is [MIT licensed](LICENSE). Community references: [rainy75v2-tft](https://github.com/xixiaotiam1219-lab/rainy75v2-tft), [Toooooooday/rainy75v2-bongocat-screen](https://github.com/Toooooooday/rainy75v2-bongocat-screen), and [AZ174/rainy75v2-screen](https://github.com/AZ174/rainy75v2-screen). The original BongoCat program is reused under its applicable source license; third-party artwork and vendor firmware are not covered by our MIT license and are **not distributed here**. No vendor BIN, proprietary images/deltas, private receipts, or user-local cat assets are included. See [third-party notices](THIRD_PARTY_NOTICES.md) and [disclaimer](DISCLAIMER.md).
