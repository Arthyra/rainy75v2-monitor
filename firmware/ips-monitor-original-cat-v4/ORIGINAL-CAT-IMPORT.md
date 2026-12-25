# Private original cat asset preparation

The source-only importer never downloads or distributes artwork, firmware,
or a generated header. It accepts locally supplied, lawfully obtained files
from the exact upstream Toooooooday/rainy75v2-bongocat-screen commit
`ca064806d38b6af19f1db8bfae9eb1f6c7fdd464`. Program source is MIT under
its original notice; artwork and vendor firmware are explicitly excluded
from the blanket MIT license. Do not commit, package or publish the original
or relocated CAT.BIN, S1.GIF, generated cat_assets.h / cat_external.h,
or artwork.

Use the exact pinned source archive as-is. License files are SHA-256 checked
as raw bytes; Git checkout newline conversion, editing, or re-saving a notice
can invalidate the pin. The same applies to the generated header (LF bytes).
Do not bypass the checks to make a different asset set pass.

The asset-only build was independently reproduced with **Python 3.12.16
and Pillow 13.0.0**. It does not require Clang, link any firmware, or use
Windows fonts; existing original rendered glyph layers are read from the
upstream archive. Run this offline with the original archive unpacked in a
private local directory. Create a new private output directory for the
upstream pack first.

```python
from pathlib import Path
import sys

upstream = Path("your-local-upstream-checkout").resolve()
out = Path("your-private-original-pack").resolve()
out.mkdir(exist_ok=False)
sys.path.insert(0, str(upstream / "tools"))
from cat_assets import generate, NATIVE_LAYOUT_LAYERS

generate(upstream / "artwork/original", out / "cat_assets.h", None,
         glyph_folder=upstream / "artwork/glyphs",
         native_layout=NATIVE_LAYOUT_LAYERS)
```

The original pack produces CAT.BIN 611216 bytes, SHA-256
`e3572da9cda3ca3856b7e96cfd2f23d57cee1ff1e0d9c274fb83e4a60b0ac1f4`,
and cat_assets.h 51792 bytes, SHA-256
`6c04d86fa7c0c54012bff73a48267af4c4b5e41b62de2a7c0fb81b3b912da41a`.
The separately supplied exact S1.GIF from upstream images/screen is 12164 bytes,
SHA-256 `76c7fb67f6af1c5c775d5eca1a5977e24c72fce99a13f4c97a813d172c6b6f95`,
320x172 single frame, containing the original four-pixel marker.

Use the importer with a **new nonexistent directory** outside the input,
notices and S1 marker directories, whose parent already exists:

```text
python import_original_cat.py --input your-private-original-pack --notices your-local-upstream-checkout --marker your-local-upstream-checkout/images/screen/S1.GIF --out your-private-relocated-pack --lawful-input
```

It validates all exact input pins, relocates embedded streams and tables without
redrawing or recompressing them, stages output privately and publishes without
overwriting existing files. The completion manifest is written last. A
filesystem that does not support local hardlinks will fail closed. Resulting
CAT.BIN is 626800 bytes (CRC32 9148de6a, SHA-256
`4bc0bd4e6cb2fbecc1a9d79045584a478fc37d0c7caddfc9bbb0bce63f403831`).
The generated header is 6793 bytes, SHA-256
`2a3f2a453e0dd642f7c52309ee64cb6e1654f3f994057d44d4630b75abf2617e`.
The original external stream prefix, embedded stream bytes, palettes, and
all sprite/key/glyph records were independently verified unchanged except
required embedded-stream pointer relocation and C ABI padding.

This is private offline preparation only; neither the marker nor asset is
installed by this tool. Candidate firmware construction and any device
programming are separate tasks. No live support is implied.
