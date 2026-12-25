"""Orchestrates hardware collectors: LHM first, then psutil/nvidia-smi fallback."""

from __future__ import annotations

from pathlib import Path
import threading

from ..snapshot import SystemSnapshot
from .hwinfo_gadget import read_hwinfo_snapshot
from .lhm_local import read_local_cpu, default_sensor_path
from .rainy_battery import read_keyboard_battery
from .lhm import DEFAULT_LHM_URL, fetch_lhm
from .nvidia import fetch_nvidia_gpu, fetch_matching_nvidia_gpu
from .psutil_source import PsutilCollector
from .windows_locks import read_lock_keys

_worker_local = threading.local()


def _get_psutil() -> PsutilCollector:
    # Each explicit worker session gets fresh CPU/network baselines.
    if not hasattr(_worker_local,"psutil"):
        _worker_local.psutil=PsutilCollector()
    return _worker_local.psutil


def collect_snapshot(
    *,
    lhm_url: str | None = DEFAULT_LHM_URL,
    enable_nvidia: bool = True,
    cpu_sample_interval: float | None = None,
    kb_state: dict | None = None,
    read_keyboard: bool = False,
    cpu_sensor_file: Path | None = None,
    hwinfo_gadget: bool = False,
) -> SystemSnapshot:
    """Collect a unified SystemSnapshot using LHM first with automatic fallbacks."""
    snap = SystemSnapshot()
    sources: list[str] = []

    gadget_gpu_name = None
    if hwinfo_gadget:
        reading = read_hwinfo_snapshot()
        if reading:
            gadget_data,gadget_gpu_name = reading
            for key, value in gadget_data.items():
                setattr(snap, key, value)
            sources.append("hwinfo-gadget")
        if snap.cpu_temp_c is None or snap.cpu_power_w is None:
            snap.notes.append("HWiNFO Gadget CPU readings missing/stale; falling back.")

    if lhm_url:
        lhm_data = fetch_lhm(lhm_url)
        if lhm_data:
            sources.append("lhm")
            for key, value in lhm_data.items():
                if key.startswith("gpu_") and gadget_gpu_name:
                    continue
                if getattr(snap, key) is None:
                    setattr(snap, key, value)
        else:
            snap.notes.append("LibreHardwareMonitor endpoint unreachable; using fallback.")

    if snap.cpu_temp_c is None or snap.cpu_power_w is None:
        local_data = read_local_cpu(cpu_sensor_file or default_sensor_path())
        if local_data:
            for key, value in local_data.items():
                if value is not None and getattr(snap, key) is None:
                    setattr(snap, key, value)
                    if "lhm-local" not in sources:
                        sources.append("lhm-local")
        if snap.cpu_temp_c is None or snap.cpu_power_w is None:
            snap.notes.append("CPU temperature/package power unavailable: check optional local LHM CPU sensor bridge and its supported driver.")

    ps_data = _get_psutil().read(cpu_sample_interval=cpu_sample_interval)
    used_psutil = False
    for key, value in ps_data.items():
        if value is not None and getattr(snap, key) is None:
            setattr(snap, key, value)
            used_psutil = True
    if used_psutil:
        sources.append("psutil")

    # Only same-device NVIDIA fallback may supplement a partial Gadget GPU.
    # Total VRAM is static for a selected device; do not spawn a new process
    # per frame if Gadget has the other live values.
    nv_data = None
    if enable_nvidia:
        if gadget_gpu_name:
            keys=("gpu_pct","gpu_power_w","gpu_temp_c","gpu_vram_used_gb","gpu_vram_total_gb")
            missing=[key for key in keys if getattr(snap,key) is None]
            if missing:
                nv_data=fetch_matching_nvidia_gpu(
                    gadget_gpu_name,total_only=(missing==["gpu_vram_total_gb"]))
        elif not any(k.startswith("gpu_") and v is not None for k,v in vars(snap).items()):
            nv_data=fetch_nvidia_gpu()
    if nv_data:
        used_nv=False
        for key,value in nv_data.items():
            if value is not None and getattr(snap,key) is None:
                setattr(snap,key,value)
                used_nv=True
        if used_nv:
            sources.append("nvidia-smi")

    locks = read_lock_keys()
    snap.caps_lock = locks["caps_lock"]
    snap.num_lock = locks["num_lock"]
    snap.scroll_lock = locks["scroll_lock"]

    if kb_state is None and read_keyboard:
        kb_state = read_keyboard_battery()
        if kb_state is None:
            snap.notes.append("No Rainy75 V2 battery notification received; no commands sent.")
    if kb_state:
        snap.kb_battery_pct = kb_state.get("battery_pct")
        snap.kb_charging = kb_state.get("charging")
        snap.kb_mode = kb_state.get("mode")

    snap.source = "+".join(sources) if sources else "none"
    return snap
