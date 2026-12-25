"""Unified snapshot model shared by collectors, pet logic, and renderer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class SystemSnapshot:
    """Point-in-time snapshot of PC metrics, lock keys, and keyboard state."""

    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    # PC performance
    cpu_pct: float | None = None
    cpu_power_w: float | None = None
    cpu_temp_c: float | None = None
    gpu_pct: float | None = None
    gpu_power_w: float | None = None
    gpu_temp_c: float | None = None
    ram_pct: float | None = None
    ram_used_gb: float | None = None
    ram_total_gb: float | None = None
    net_down_bps: float | None = None
    net_up_bps: float | None = None

    # OS lock states (zero-hook read-only)
    caps_lock: bool | None = None
    num_lock: bool | None = None
    scroll_lock: bool | None = None

    # Keyboard state (from OP 11 when USB-connected)
    kb_battery_pct: int | None = None
    kb_charging: bool | None = None
    kb_mode: str | None = None  # "USB" | "2.4G" | "BT1".."BT3"

    # Provenance
    source: str = "none"
    notes: list[str] = field(default_factory=list)

    # Optional readings from the selected hardware; missing is not zero.
    cpu_freq_mhz: float | None = None
    gpu_vram_used_gb: float | None = None
    gpu_vram_total_gb: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
