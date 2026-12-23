# Third-Party Notices

- **Protocol reference**: The USB HID frame format (`BE 1A` / `BE E4`), `OP 11` query IDs, and `OP 22` / `OP 24` / `OP 28` extension specifications referenced by `src/rainy75v2_monitor/protocol.py` are documented by the community project [`xixiaotiam1219-lab/rainy75v2-tft`](https://github.com/xixiaotiam1219-lab/rainy75v2-tft) (MIT License).
- **Optional hardware sensor source**: [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) is an external, user-installed application queried over its optional local HTTP JSON endpoint (`data.json`). It is not bundled in this repository.
- **Python dependencies**: `psutil` (BSD-3-Clause), `Pillow` (MIT-CMU / HPND), and optional `hidapi` (GPL/BSD/HIDAPI license).
- **Optional BongoCat artwork**: The `bongocat` theme only loads a user-supplied image via `--bg-image`; no third-party cat artwork is bundled in this repository. For compatible assets, see upstream [`ayangweb/BongoCat`](https://github.com/ayangweb/BongoCat) (Apache-2.0) and its artwork attribution notices.
