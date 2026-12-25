"""Cross-platform psutil fallback collector (no admin or drivers needed)."""
from __future__ import annotations

import math
import time
from typing import Any

import psutil

# Do not report a long sleep/idle average as instantaneous throughput.
MAX_RATE_GAP = 15.0
MIN_RATE_GAP = .05
_SENSOR_ERRORS = (AttributeError, NotImplementedError, OSError, RuntimeError, psutil.Error)


def _read_or_none(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except _SENSOR_ERRORS:
        return None


class PsutilCollector:
    """Thread-local, point-in-time readings with fresh rate baselines."""

    def __init__(self) -> None:
        self._last_net = _read_or_none(psutil.net_io_counters, nowrap=False)
        self._last_time = time.monotonic()
        self._last_cpu_time = self._last_time
        # psutil nonblocking CPU samples are per-thread. Prime this worker.
        self._cpu_primed = _read_or_none(psutil.cpu_percent, interval=None) is not None

    def read(self, cpu_sample_interval: float | None = None) -> dict[str, Any]:
        cpu_pct = _read_or_none(psutil.cpu_percent, interval=cpu_sample_interval)
        mem = _read_or_none(psutil.virtual_memory)
        now = time.monotonic()
        cpu_dt = now-self._last_cpu_time
        cpu_valid = (self._cpu_primed and MIN_RATE_GAP<=cpu_dt<=MAX_RATE_GAP
                     or cpu_sample_interval is not None and cpu_sample_interval>0)
        self._cpu_primed = cpu_pct is not None
        self._last_cpu_time = now
        if not cpu_valid or cpu_pct is None or not math.isfinite(cpu_pct) or not 0<=cpu_pct<=100:
            cpu_pct=None
        net = _read_or_none(psutil.net_io_counters, nowrap=False)
        dt = now - self._last_time
        down_bps=up_bps=None
        if self._last_net is not None and net is not None and MIN_RATE_GAP<=dt<=MAX_RATE_GAP:
            down=net.bytes_recv-self._last_net.bytes_recv
            up=net.bytes_sent-self._last_net.bytes_sent
            # A counter reset/wrap is unknown, not a genuine zero rate.
            if down>=0:down_bps=down/dt
            if up>=0:up_bps=up/dt
        self._last_net=net
        self._last_time=now

        freq = _read_or_none(psutil.cpu_freq)
        mhz = freq.current if freq and math.isfinite(freq.current) and freq.current>0 else None
        return {
            "cpu_freq_mhz": mhz,
            "cpu_pct": round(float(cpu_pct),1) if cpu_pct is not None else None,
            "ram_pct": round(float(mem.percent),1) if mem is not None else None,
            "ram_used_gb": round(mem.used/(1024**3),1) if mem is not None else None,
            "ram_total_gb": round(mem.total/(1024**3),1) if mem is not None else None,
            "net_down_bps": down_bps,
            "net_up_bps": up_bps,
        }
