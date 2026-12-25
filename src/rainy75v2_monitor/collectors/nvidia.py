"""Optional NVIDIA GPU reader via nvidia-smi CLI (no admin or extra package)."""

from __future__ import annotations

import shutil
import subprocess


def _to_float(token: str) -> float | None:
    text = token.strip()
    if not text or text.upper() in ("[N/A]", "N/A", "[NOT SUPPORTED]"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def fetch_nvidia_gpu(timeout: float = 1.0) -> dict[str, float] | None:
    """Query the first NVIDIA GPU via nvidia-smi. Returns None when unavailable."""
    if shutil.which("nvidia-smi") is None:
        return None
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,power.draw,temperature.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    first_line = proc.stdout.strip().splitlines()[0]
    parts = [p.strip() for p in first_line.split(",")]
    if len(parts) < 3:
        return None

    metrics: dict[str, float] = {}
    gpu_pct = _to_float(parts[0])
    gpu_power = _to_float(parts[1])
    gpu_temp = _to_float(parts[2])
    if gpu_pct is not None:
        metrics["gpu_pct"] = gpu_pct
    if gpu_power is not None:
        metrics["gpu_power_w"] = gpu_power
    if gpu_temp is not None:
        metrics["gpu_temp_c"] = gpu_temp
    if len(parts) >= 5:
        for key, raw in zip(("gpu_vram_used_gb", "gpu_vram_total_gb"), parts[3:5]):
            mib = _to_float(raw)
            if mib is not None and mib >= 0:
                metrics[key] = mib / 1024
    return metrics or None


_vram_totals: dict[str,float] = {}


def _gpu_name(name: str) -> str:
    normalized = " ".join(name.replace("®", "").replace("™", "").casefold().split())
    return normalized.removesuffix(" gpu")


def fetch_matching_nvidia_gpu(name: str, *, total_only: bool = False, timeout: float = 1.0) -> dict[str,float] | None:
    """Fill fields only when one NVIDIA row matches the HWiNFO device name."""
    key=_gpu_name(name)
    if total_only and key in _vram_totals:
        return {"gpu_vram_total_gb":_vram_totals[key]}
    if shutil.which("nvidia-smi") is None:
        return None
    try:
        command=["nvidia-smi",
                 "--query-gpu=name,memory.total" if total_only else
                 "--query-gpu=name,utilization.gpu,power.draw,temperature.gpu,memory.used,memory.total",
                 "--format=csv,noheader,nounits"]
        proc=subprocess.run(command,capture_output=True,text=True,timeout=timeout,check=False)
    except (OSError,subprocess.SubprocessError):
        return None
    if proc.returncode!=0:
        return None
    rows=[[p.strip() for p in line.split(",")] for line in proc.stdout.splitlines()]
    rows=[row for row in rows if row and _gpu_name(row[0])==key]
    if len(rows)!=1:
        return None
    row=rows[0]
    fields=("gpu_vram_total_gb",) if total_only else ("gpu_pct","gpu_power_w","gpu_temp_c","gpu_vram_used_gb","gpu_vram_total_gb")
    if len(row)!=len(fields)+1:
        return None
    out={}
    for field,raw in zip(fields,row[1:]):
        value=_to_float(raw)
        if value is None:
            continue
        if field in ("gpu_vram_used_gb","gpu_vram_total_gb"):
            if value<0: continue
            value/=1024
        out[field]=value
    if out.get("gpu_vram_total_gb",0)>0:
        _vram_totals[key]=out["gpu_vram_total_gb"]
    return out or None
