"""Cross-platform psutil fallback collector (no admin or drivers needed)."""

from __future__ import annotations

import time
from typing import Any

import psutil


class PsutilCollector:
    """Stateful psutil reader for CPU%, RAM, and network throughput (B/s)."""

    def __init__(self) -> None:
        self._last_net = psutil.net_io_counters()
        self._last_time = time.monotonic()
        # Prime non-blocking cpu_percent measurement
        psutil.cpu_percent(interval=None)

    def read(self, cpu_sample_interval: float | None = None) -> dict[str, Any]:
        cpu_pct = psutil.cpu_percent(interval=cpu_sample_interval)
        mem = psutil.virtual_memory()
        now = time.monotonic()
        net = psutil.net_io_counters()
        dt = max(now - self._last_time, 1e-3)
        down_bps = max(0.0, (net.bytes_recv - self._last_net.bytes_recv) / dt)
        up_bps = max(0.0, (net.bytes_sent - self._last_net.bytes_sent) / dt)
        self._last_net = net
        self._last_time = now

        try:
            freq = psutil.cpu_freq()
            mhz = freq.current if freq and freq.current > 0 else None
        except (AttributeError, NotImplementedError, OSError, RuntimeError, psutil.Error):
            mhz = None

        return {
            "cpu_freq_mhz": mhz,
            "cpu_pct": round(float(cpu_pct), 1),
            "ram_pct": round(float(mem.percent), 1),
            "ram_used_gb": round(mem.used / (1024**3), 1),
            "ram_total_gb": round(mem.total / (1024**3), 1),
            "net_down_bps": round(down_bps, 1),
            "net_up_bps": round(up_bps, 1),
        }
