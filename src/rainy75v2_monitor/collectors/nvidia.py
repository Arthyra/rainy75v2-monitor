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
                "--query-gpu=utilization.gpu,power.draw,temperature.gpu",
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
    return metrics or None
