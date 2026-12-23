"""Zero-hook OS lock-key state reader for Windows via GetKeyState."""

from __future__ import annotations

import ctypes
import sys

VK_CAPITAL = 0x14
VK_NUMLOCK = 0x90
VK_SCROLL = 0x91


def read_lock_keys() -> dict[str, bool | None]:
    """Return Caps/Num/Scroll Lock toggle state without installing keyboard hooks."""
    if sys.platform != "win32":
        return {"caps_lock": None, "num_lock": None, "scroll_lock": None}
    try:
        get_key_state = ctypes.windll.user32.GetKeyState
        return {
            "caps_lock": bool(get_key_state(VK_CAPITAL) & 1),
            "num_lock": bool(get_key_state(VK_NUMLOCK) & 1),
            "scroll_lock": bool(get_key_state(VK_SCROLL) & 1),
        }
    except (AttributeError, OSError):
        return {"caps_lock": None, "num_lock": None, "scroll_lock": None}
