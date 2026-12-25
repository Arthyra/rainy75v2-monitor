"""Read the optional local CPU-only LibreHardwareMonitor bridge output."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import time


def default_sensor_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Rainy75V2Monitor" / "cpu-sensors.json"


def read_local_cpu(path: Path, *, now: float | None = None) -> dict[str, float] | None:
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            return None
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("provider") != "LibreHardwareMonitor":
            return None
        ts = data["unix_time"]
        age = (time.time() if now is None else now) - ts
        if not math.isfinite(age) or not -1 <= age <= 10:
            return None
        out = {}
        for k, low, high in (("cpu_temp_c", -30, 150), ("cpu_power_w", 0.001, 2000)):
            v = data.get(k)
            if isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v) and low<=v<=high:
                out[k] = float(v)
        return out or None
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None
