"""Consume HWiNFO's user-enabled Gadget registry output (no shared memory).

Measurements are matched to one CPU package and a single NVIDIA GPU. This provider never creates or writes a
registry key, enables Gadget reporting, starts HWiNFO or changes its settings.
See https://www.hwinfo.com/forum/threads/missing-vsb-folder-in-registry.8899/
"""
from __future__ import annotations

import math
import re
import sys
import time

import psutil

REGISTRY_PATH = r"Software\HWiNFO64\VSB"
FRESH_FOR_SECONDS = 15
_EPOCH_DELTA = 11644473600.0
_NUMBER = r"[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)"
_GPU_GROUP = re.compile(r"^GPU\s*\[#(\d+)\]\s*:\s*(NVIDIA\s+.+)$", re.I)
_CPU_GROUP = re.compile(r"^CPU\s*\[#(\d+)\]\s*:", re.I)
_TEMPERATURES = ("cpu package", "cpu package temperature", "cpu (tctl/tdie)", "cpu tctl/tdie", "core (tctl/tdie)")
_POWERS = ("cpu package power", "cpu package", "package power")


def _number(raw) -> float | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        result = float(raw)
    elif isinstance(raw, str) and re.fullmatch(_NUMBER, raw.strip()):
        result = float(raw.strip().replace(",", "."))
    else:
        return None
    return result if math.isfinite(result) else None


def _read_metric(values: dict, suffix: str, unit: str) -> float | None:
    # The same label can occur in several sensor groups and different units.
    formatted = values.get("Value" + suffix)
    if not isinstance(formatted, str):
        return None
    match = re.fullmatch(r"\s*(" + _NUMBER + r")\s*" + unit + r"\s*", formatted, re.I)
    if not match:
        return None
    raw = values.get("ValueRaw" + suffix)
    return _number(raw) if raw is not None else _number(match[1])


def parse_cpu_metrics(values: dict) -> dict[str, float]:
    """Resolve by the sensor group, exact label and physical units, not indices."""
    candidates: dict[int, dict[str, tuple[int, float]]] = {}
    for name, label in values.items():
        suffix = name.removeprefix("Label")
        if name == suffix or not suffix.isdigit() or not isinstance(label, str):
            continue
        sensor = values.get("Sensor" + suffix)
        group = _CPU_GROUP.match(sensor) if isinstance(sensor, str) else None
        if group is None:
            continue
        label = label.strip().casefold()
        for field, names, unit, low, high in (
            ("cpu_temp_c", _TEMPERATURES, "°C", -30, 150),
            ("cpu_power_w", _POWERS, "W", 0.001, 2000),
            ("cpu_pct", ("total cpu usage",), "%", 0, 100),
            ("cpu_freq_mhz", ("average effective clock",), "MHz", 0, 15000),
        ):
            if label not in names:
                continue
            v = _read_metric(values, suffix, unit)
            if v is None or not low <= v <= high:
                continue
            device = candidates.setdefault(int(group[1]), {})
            rank = names.index(label)
            # Same-rank, conflicting sensor entries are ambiguous rather than
            # a random last-index-wins choice.
            old = device.get(field)
            if old is None or rank < old[0]:
                device[field] = (rank, v)
            elif rank == old[0] and old[1] != v:
                device[field] = (rank, float("nan"))
    if not candidates:
        return {}
    # Only one CPU package; never mix e.g. package #0 temperature and #1 power.
    chosen = candidates[min(candidates)]
    return {k:v for k, (_,v) in chosen.items() if math.isfinite(v)}



def parse_gpu_metrics(values: dict) -> tuple[dict[str, float], str | None]:
    """Prefer a single NVIDIA device, with no merging across adapters."""
    devices: dict[tuple[int,str], dict[str, tuple[int,float]]] = {}
    specs = (
        ("gpu_pct", ("gpu core load", "gpu utilization"), "%", 0, 100, 1),
        ("gpu_temp_c", ("gpu temperature",), "°C", -30, 150, 1),
        ("gpu_power_w", ("gpu power", "gpu total board power"), "W", 0, 2000, 1),
        ("gpu_vram_used_gb", ("dedicated gpu memory usage", "gpu d3d memory dedicated", "dedicated gpu memory used", "gpu memory allocated"), "MB|MiB", 0, 2**21, 1/1024),
        ("gpu_vram_used_gb", ("dedicated gpu memory usage", "gpu d3d memory dedicated", "dedicated gpu memory used", "gpu memory allocated"), "GB|GiB", 0, 2048, 1),
        ("gpu_vram_total_gb", ("dedicated gpu memory total", "gpu dedicated memory total", "gpu memory total"), "MB|MiB", 1, 2**21, 1/1024),
        ("gpu_vram_total_gb", ("dedicated gpu memory total", "gpu dedicated memory total", "gpu memory total"), "GB|GiB", .001, 2048, 1),
    )
    for name,label in values.items():
        suffix=name.removeprefix("Label")
        if name == suffix or not suffix.isdigit() or not isinstance(label,str):
            continue
        sensor=values.get("Sensor"+suffix)
        group=_GPU_GROUP.fullmatch(sensor.strip()) if isinstance(sensor,str) else None
        if not group:
            continue
        label=label.strip().casefold()
        for field,names,unit,low,high,scale in specs:
            if label not in names:
                continue
            v=_read_metric(values,suffix,"(?:"+unit+")")
            if v is None or not low<=v<=high:
                continue
            key=(int(group[1]),group[2])
            device=devices.setdefault(key,{})
            rank=names.index(label)
            v*=scale
            old=device.get(field)
            if old is None or rank<old[0]:
                device[field]=(rank,v)
            elif rank==old[0] and old[1]!=v:
                device[field]=(rank,float("nan"))
    if not devices:
        return {},None
    # Multiple NVIDIA adapters are possible. Prefer the device with greatest
    # coverage, then stable index, and use only its data.
    (idx,name),device=min(devices.items(),key=lambda pair:(-len(pair[1]),pair[0]))
    return {k:v for k,(_,v) in device.items() if math.isfinite(v)},name


def _publisher_start() -> float | None:
    """Reject absent or ambiguous HWiNFO publishers, including stale registry values."""
    publishers = []
    for proc in psutil.process_iter(("name",)):
        name = proc.info.get("name") or ""
        if name.casefold() in ("hwinfo64.exe", "hwinfo.exe", "hwinfoarm64.exe"):
            start = proc.create_time()
            if start is None:
                return None
            publishers.append(start)
    return publishers[0] if len(publishers) == 1 else None


def _read_registry() -> tuple[dict, float] | None:
    if sys.platform != "win32":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_PATH, 0, winreg.KEY_READ) as key:
            for _ in range(3):
                _, count, stamp = winreg.QueryInfoKey(key)
                if count > 30000:
                    return None
                data = {}
                for i in range(count):
                    name, value, _ = winreg.EnumValue(key, i)
                    data[name] = value
                if winreg.QueryInfoKey(key)[2] == stamp:
                    return data, stamp / 10_000_000 - _EPOCH_DELTA
    except (OSError, ValueError):
        return None
    return None


def read_hwinfo_snapshot(*, now: float | None = None) -> tuple[dict[str,float], str | None] | None:
    try:
        item = _read_registry()
        if item is None:
            return None
        data, modified = item
        current = time.time() if now is None else now
        age = current - modified
        # HWiNFO deliberately doesn't rewrite unchanged Gadget values. A
        # conservative 15s window avoids serving indefinitely stale values
        # when publication is disabled, even if the publisher process stays open.
        if not -1 <= age <= FRESH_FOR_SECONDS:
            return None
        start = _publisher_start()
        if start is None or modified < start - 1:
            return None
        cpu=parse_cpu_metrics(data)
        gpu,name=parse_gpu_metrics(data)
        return (cpu|gpu,name) if cpu or gpu else None
    except (OSError, ValueError, psutil.Error):
        return None


def read_hwinfo_cpu(*, now: float | None = None) -> dict[str,float] | None:
    result = read_hwinfo_snapshot(now=now)
    return {k:v for k,v in result[0].items() if k.startswith("cpu_")} or None if result else None
