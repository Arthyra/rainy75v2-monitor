"""Inspect a local historical program result; no hardware imports or access."""
from __future__ import annotations

import json
import re
import stat
from pathlib import Path

from .monitor_transport_v4_mock import V4_MODEL_SHA256
from .v458_capacity import MODEL_SHA256 as V458_MODEL_SHA256
from .v459_capacity import MODEL_SHA256 as V459_MODEL_SHA256
from .v45a_capacity import MODEL_SHA256 as V45A_MODEL_SHA256

IMAGE_BYTES = 540672
LIVE_BLOCKED = "V4 device access is locked until same-keyboard physical acceptance."
CAT_REQUIREMENTS = ("The cat needs a verified V4 screen firmware (current 4D5A candidate) and matching CAT.BIN + "
                    "S1.GIF in wallpaper slot 1. On the keyboard, Fn+= cycles to that page. "
                    "A PC preview, installed app or downloaded image does not install the cat.")
NO_RECORD = ("No installation record checked. The app cannot tell which firmware or artwork "
             "is on the keyboard. No device has been opened.")


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field in program result.")
        result[key] = value
    return result


def inspect_program_result(path):
    """Read one selected historical report, never follow fields as references."""
    path = Path(path)
    matches = {("v457","4D57"): V4_MODEL_SHA256, ("v458","4D58"): V458_MODEL_SHA256, ("v459","4D59"): V459_MODEL_SHA256, ("v45a","4D5A"): V45A_MODEL_SHA256}
    match = re.fullmatch(r"(v45[789a])-[0-9a-f]{12}-(4D5[789A])-program-result\.private\.json", path.name)
    if match is None or match.groups() not in matches:
        raise ValueError("Select the private 4D57, 4D58, 4D59 or 4D5A program-result JSON, not an image, attempt or V3 record.")
    candidate, expected = match.group(2), matches[match.groups()]
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Select a regular local result file.")
    with path.open("rb") as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError("Program result exceeds 16 KiB.")
    record = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    if type(record) is not dict:
        raise ValueError("Invalid program-result object.")
    # Exact result produced by the private updater, not a program attempt or
    # operator assertion. This verifies file contents, not provenance or hardware.
    fields = {
        "state": "verified_held_in_bootloader", "reason": None,
        "image_bytes": IMAGE_BYTES, "expected_sha256": expected,
        "program_count": (IMAGE_BYTES + 61) // 62, "verify_count": (IMAGE_BYTES + 55) // 56,
        "erase_requested": True, "erase_acked": True, "flush_acked": True,
        "activation_sent": False, "erase_bounds_verified": False,
        "bank2_region_same_as_installed_v3": True,
    }
    if set(record) != set(fields) | {"elapsed_s"} or any(
        type(record[k]) is not type(v) or record[k] != v for k, v in fields.items()
    ):
        raise ValueError(f"This record does not show a complete verification of the exact {candidate} candidate.")
    elapsed = record["elapsed_s"]
    if type(elapsed) not in (int, float) or not (0 < elapsed < float("inf")):
        raise ValueError("Invalid elapsed time in program result.")
    return (f"This local {candidate} record reports all 540,672 candidate bytes verified before activation. "
            "It does not prove the screen rebooted, still has that image, or has BongoCat assets. "
            "No device access is unlocked.")

# The two user-local files are not shipped in the application. File names
# overlap with community 4358 kits, so size alone isn't enough.
ASSET_PINS = (
    ("CAT.BIN", 626800, "4bc0bd4e6cb2fbecc1a9d79045584a478fc37d0c7caddfc9bbb0bce63f403831"),
    ("S1.GIF", 12164, "76c7fb67f6af1c5c775d5eca1a5977e24c72fce99a13f4c97a813d172c6b6f95"),
)


def default_asset_directory():
    import os
    import sys
    root = os.environ.get("LOCALAPPDATA")
    if sys.platform != "win32" or not root:
        return None
    return Path(root) / "Rainy75V2Monitor" / "handoff-2026-12-25-b8085c5" / "private-cat-assets"


def inspect_assets(folder):
    """Verify only CAT.BIN and S1.GIF in the chosen folder; never recurse/write."""
    from hashlib import sha256
    checks = []
    for name, size, digest in ASSET_PINS:
        path = Path(folder) / name
        try:
            meta = path.lstat()
            if not stat.S_ISREG(meta.st_mode):
                state = "not a regular file"
            elif meta.st_size != size:
                state = "wrong file size for V4"
            else:
                with path.open("rb") as stream:
                    data = stream.read(size + 1)
                state = "matches" if len(data) == size and sha256(data).hexdigest() == digest else "wrong contents for V4"
        except FileNotFoundError:
            state = "not found"
        except OSError:
            state = "could not read"
        checks.append((name, state))
    return tuple(checks)


def asset_summary(checks):
    result = "; ".join(f"{name}: {state}" for name, state in checks)
    if len(checks) == 2 and all(state == "matches" for _, state in checks):
        return result + ". Both files are ready on this computer, not verified on the screen."
    return result + ". The two exact local files are required; nothing was uploaded."
