"""Orchestrates hardware collectors: LHM first, then psutil/nvidia-smi fallback."""

from __future__ import annotations

from ..snapshot import SystemSnapshot
from .lhm import DEFAULT_LHM_URL, fetch_lhm
from .nvidia import fetch_nvidia_gpu
from .psutil_source import PsutilCollector
from .windows_locks import read_lock_keys

_default_psutil: PsutilCollector | None = None


def _get_psutil() -> PsutilCollector:
    global _default_psutil
    if _default_psutil is None:
        _default_psutil = PsutilCollector()
    return _default_psutil


def collect_snapshot(
    *,
    lhm_url: str | None = DEFAULT_LHM_URL,
    enable_nvidia: bool = True,
    cpu_sample_interval: float | None = None,
    kb_state: dict | None = None,
) -> SystemSnapshot:
    """Collect a unified SystemSnapshot using LHM first with automatic fallbacks."""
    snap = SystemSnapshot()
    sources: list[str] = []

    if lhm_url:
        lhm_data = fetch_lhm(lhm_url)
        if lhm_data:
            sources.append("lhm")
            for key, value in lhm_data.items():
                setattr(snap, key, value)
        else:
            snap.notes.append("LibreHardwareMonitor endpoint unreachable; using fallback.")

    ps_data = _get_psutil().read(cpu_sample_interval=cpu_sample_interval)
    used_psutil = False
    for key, value in ps_data.items():
        if getattr(snap, key) is None:
            setattr(snap, key, value)
            used_psutil = True
    if used_psutil:
        sources.append("psutil")

    if enable_nvidia and any(
        getattr(snap, k) is None for k in ("gpu_pct", "gpu_power_w", "gpu_temp_c")
    ):
        nv_data = fetch_nvidia_gpu()
        if nv_data:
            used_nv = False
            for key, value in nv_data.items():
                if getattr(snap, key) is None:
                    setattr(snap, key, value)
                    used_nv = True
            if used_nv:
                sources.append("nvidia-smi")

    locks = read_lock_keys()
    snap.caps_lock = locks["caps_lock"]
    snap.num_lock = locks["num_lock"]
    snap.scroll_lock = locks["scroll_lock"]

    if kb_state:
        snap.kb_battery_pct = kb_state.get("battery_pct")
        snap.kb_charging = kb_state.get("charging")
        snap.kb_mode = kb_state.get("mode")

    snap.source = "+".join(sources) if sources else "none"
    return snap
