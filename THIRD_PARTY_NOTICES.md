# Third-Party Notices

- **Protocol reference**: The USB HID frame format (`BE 1A` / `BE E4`), `OP 11` query IDs, and `OP 22` / `OP 24` / `OP 28` extension specifications referenced by `src/rainy75v2_monitor/protocol.py` are documented by the community project [`xixiaotiam1219-lab/rainy75v2-tft`](https://github.com/xixiaotiam1219-lab/rainy75v2-tft) (MIT License).
- **Optional hardware sensor source**: [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) is an external, user-installed application queried over its optional local HTTP JSON endpoint (`data.json`). It is not bundled in this repository.
- **Python dependencies**: `psutil` (BSD-3-Clause), `Pillow` (MIT-CMU / HPND), and optional `hidapi` (GPL/BSD/HIDAPI license).
- **Optional BongoCat artwork**: The `bongocat` theme only loads a user-supplied image via `--bg-image`; no third-party cat artwork is bundled in this repository. For compatible assets, see upstream [`ayangweb/BongoCat`](https://github.com/ayangweb/BongoCat) (Apache-2.0) and its artwork attribution notices.

## Quicksand

The bundled, unmodified Quicksand variable font is licensed under the SIL Open Font License 1.1. Full copyright and license: [Quicksand-OFL.txt](src/rainy75v2_monitor/fonts/Quicksand-OFL.txt). The font is not covered by the program's MIT license.

## Offline IPS model

Community protocol and stock-model research: [rainy75v2-tft at 7db1f736](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/tree/7db1f7362571c4c79214d73d11b5dbff317eeb5d), Copyright (c) 2026 xixiaotiam1219-lab, MIT license: [UPSTREAM-LICENSE.txt](firmware/ips-monitor/UPSTREAM-LICENSE.txt). The compact Quicksand-derived glyph atlases in `firmware/ips-monitor/monitor_assets.h` and `firmware/ips-monitor-standalone-v3/monitor_assets.h` use the bundled SIL OFL 1.1 font; see Quicksand notice above. Original manufacturer binaries and generated model images are not distributed.

- **Passive stock battery status**: The independently implemented read-only Windows report decoder references publicly documented factual wire-format observations in BatteryHub [#1126](https://github.com/ferloom/Wireless-Device-Battery-Monitor/issues/1126) and [#1246](https://github.com/ferloom/Wireless-Device-Battery-Monitor/issues/1246); no GPL BatteryHub program code is included.
- **Off-device tools**: ARM and RISC-V validation use externally installed Clang/LLD, Unicorn, Capstone and Pillow. Vendor firmware is an external exact-hash input provided locally by the operator, never part of the source tree, packages, model outputs, or published artifacts. The same restriction applies to reconstructed firmware and private transfer deltas.

## Experimental original on-screen BongoCat integration

The original program is [Toooooooday rainy75v2-bongocat-screen at ca064806](https://github.com/Toooooooday/rainy75v2-bongocat-screen/tree/ca064806d38b6af19f1db8bfae9eb1f6c7fdd464), with the AZ174 fork referenced at [cfb1de5](https://github.com/AZ174/rainy75v2-screen/tree/cfb1de554a2877985bf19e3cff7c6049b1b74c2b). Their program-code MIT license does not blanket-license third-party artwork, original manufacturer firmware, paired generated artwork streams or runtime packages. Original assets are not distributed by this project. See [the original notice](https://github.com/Toooooooday/rainy75v2-bongocat-screen/blob/ca064806d38b6af19f1db8bfae9eb1f6c7fdd464/THIRD_PARTY_NOTICES.md) and [integration design](docs/v4-original-cat-reuse.md).
