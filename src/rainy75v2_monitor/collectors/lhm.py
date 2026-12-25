"""LibreHardwareMonitor Remote Web Server JSON collector.

Reads the user's optional local HTTP endpoint (default: http://127.0.0.1:8085/data.json)
without bundling drivers or requiring administrator privileges in this tool.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

DEFAULT_LHM_URL = "http://127.0.0.1:8085/data.json"

_NUMBER_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)")


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip()
    if not text:
        return None
    match = _NUMBER_RE.search(text)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def _classify_device(node: dict[str, Any], parent_kind: str | None) -> str | None:
    image_url = str(node.get("ImageURL", "")).lower()
    text = str(node.get("Text", "")).lower()
    if "cpu" in image_url:
        return "cpu"
    if "nvidia" in image_url or "amd" in image_url or "intel" in image_url or "gpu" in image_url:
        if "cpu" not in image_url and "ram" not in image_url and "memory" not in image_url:
            if any(k in text for k in ("geforce", "rtx", "gtx", "radeon", "arc", "gpu", "graphics")):
                return "gpu"
    if "ram" in image_url or "memory" in image_url:
        return "ram"
    if parent_kind is None:
        if "cpu" in text or "ryzen" in text or "intel core" in text:
            return "cpu"
        if any(k in text for k in ("geforce", "rtx", "gtx", "radeon", "graphics")):
            return "gpu"
        if "generic memory" in text or text == "memory":
            return "ram"
    return parent_kind


def parse_lhm_tree(data: dict[str, Any]) -> dict[str, float]:
    """Extract normalized metrics from a LibreHardwareMonitor data.json tree."""
    result: dict[str, float] = {}
    selected_gpu: dict[str, Any] | None = None
    cpu_temp_fallback: float | None = None
    gpu_temp_fallback: float | None = None
    cpu_power_fallback: float | None = None

    def walk(node: dict[str, Any], device_kind: str | None, category: str | None) -> None:
        nonlocal selected_gpu, cpu_temp_fallback, gpu_temp_fallback, cpu_power_fallback

        text = str(node.get("Text", "")).strip()
        text_low = text.lower()
        next_device = _classify_device(node, device_kind)

        if next_device == "gpu" and device_kind != "gpu":
            if selected_gpu is not None:
                return
            selected_gpu = node

        next_category = category
        if text_low in ("load", "powers", "temperatures", "data", "small data", "throughput"):
            next_category = text_low

        value_raw = node.get("Value")
        value = _parse_number(value_raw)
        if value is not None and not node.get("Children"):
            if next_device == "cpu":
                if next_category == "load" and text_low == "cpu total":
                    result["cpu_pct"] = value
                elif next_category == "powers":
                    if "package" in text_low:
                        result["cpu_power_w"] = value
                    elif cpu_power_fallback is None and "total" in text_low:
                        cpu_power_fallback = value
                elif next_category == "temperatures":
                    if any(k in text_low for k in ("package", "tctl/tdie", "tdie", "tctl")):
                        result["cpu_temp_c"] = value
                    elif cpu_temp_fallback is None and "core" in text_low:
                        cpu_temp_fallback = value
            elif next_device == "gpu":
                if next_category == "load" and text_low == "gpu core":
                    result.setdefault("gpu_pct", value)
                elif next_category in ("data", "small data") and text_low in (
                    "gpu memory used", "gpu memory total", "d3d dedicated memory used",
                ):
                    unit = re.search(r"(?i)\b([mg]i?b)\s*$", str(value_raw))
                    if unit and value >= 0:
                        key = "gpu_vram_total_gb" if text_low.endswith("total") else "gpu_vram_used_gb"
                        result.setdefault(key, value / 1024 if unit[1].lower().startswith("m") else value)
                elif next_category == "powers" and ("package" in text_low or "total" in text_low):
                    result.setdefault("gpu_power_w", value)
                elif next_category == "temperatures":
                    if "gpu core" in text_low:
                        result["gpu_temp_c"] = value
                    elif gpu_temp_fallback is None and "hot spot" in text_low:
                        gpu_temp_fallback = value
            elif next_device == "ram":
                if next_category == "load" and text_low == "memory":
                    result["ram_pct"] = value
                elif next_category == "data" and text_low == "memory used":
                    result["ram_used_gb"] = value

        for child in node.get("Children", []) or []:
            if isinstance(child, dict):
                walk(child, next_device, next_category)

    walk(data, None, None)

    if "cpu_power_w" not in result and cpu_power_fallback is not None:
        result["cpu_power_w"] = cpu_power_fallback
    if "cpu_temp_c" not in result and cpu_temp_fallback is not None:
        result["cpu_temp_c"] = cpu_temp_fallback
    if "gpu_temp_c" not in result and gpu_temp_fallback is not None:
        result["gpu_temp_c"] = gpu_temp_fallback

    return result


def fetch_lhm(url: str = DEFAULT_LHM_URL, timeout: float = 0.5) -> dict[str, float] | None:
    """Fetch and parse LibreHardwareMonitor JSON, returning None if unreachable."""
    req = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except (URLError, TimeoutError, OSError, ValueError):
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    parsed = parse_lhm_tree(data)
    return parsed or None
