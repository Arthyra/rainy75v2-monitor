"""Command-line entry point for Rainy75 V2 PC monitor prototype."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .collectors import collect_snapshot
from .collectors.lhm import DEFAULT_LHM_URL
from .pet_state import evaluate_pet_mood
from .renderer import ALL_THEMES, render_contact_sheet, render_frame, write_html_preview
from .snapshot import SystemSnapshot


def _demo_snapshot(mood: str) -> SystemSnapshot:
    presets = {
        "idle": dict(cpu_pct=8.0, cpu_power_w=14.2, cpu_temp_c=42.0, gpu_pct=4.0, gpu_power_w=11.0, gpu_temp_c=38.0, caps_lock=False, num_lock=True, kb_battery_pct=86, kb_mode="USB"),
        "focus": dict(cpu_pct=34.0, cpu_power_w=38.5, cpu_temp_c=56.0, gpu_pct=28.0, gpu_power_w=42.0, gpu_temp_c=51.0, caps_lock=False, num_lock=True, kb_battery_pct=74, kb_mode="USB"),
        "busy": dict(cpu_pct=72.0, cpu_power_w=88.0, cpu_temp_c=76.0, gpu_pct=69.0, gpu_power_w=165.0, gpu_temp_c=68.0, caps_lock=True, num_lock=True, kb_battery_pct=62, kb_mode="USB"),
        "hot": dict(cpu_pct=96.0, cpu_power_w=132.0, cpu_temp_c=91.0, gpu_pct=98.0, gpu_power_w=280.0, gpu_temp_c=84.0, caps_lock=True, num_lock=False, kb_battery_pct=48, kb_charging=True, kb_mode="USB"),
    }
    values = presets[mood]
    return SystemSnapshot(
        ram_pct=54.3,
        ram_used_gb=17.4,
        ram_total_gb=32.0,
        net_down_bps=2.4 * 1024 * 1024,
        net_up_bps=380 * 1024,
        source="demo",
        **values,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rainy75 V2 TFT PC monitor companion")
    sub = parser.add_subparsers(dest="command", required=True)

    p_once = sub.add_parser("once", help="Collect one snapshot and print JSON")
    p_once.add_argument("--lhm-url", default=DEFAULT_LHM_URL, help="LibreHardwareMonitor data.json URL")
    p_once.add_argument("--no-lhm", action="store_true", help="Skip LibreHardwareMonitor HTTP query")
    p_once.add_argument("--no-nvidia", action="store_true", help="Skip nvidia-smi fallback")

    p_prev = sub.add_parser("preview", help="Render a 320x172 PNG (and optional HTML) preview")
    p_prev.add_argument("--theme", choices=ALL_THEMES, default="minimal", help="Visual theme")
    p_prev.add_argument("--all-themes", action="store_true", help="Render a 2x2 comparison sheet of all 4 themes")
    p_prev.add_argument("--bg-image", type=Path, default=None, help="Background BongoCat/wallpaper image for bongocat theme")
    p_prev.add_argument("--out", type=Path, default=Path("preview.png"), help="Output PNG path")
    p_prev.add_argument("--html", type=Path, default=None, help="Optional HTML preview path")
    p_prev.add_argument("--demo-mood", choices=["idle", "focus", "busy", "hot"], default=None)
    p_prev.add_argument("--lhm-url", default=DEFAULT_LHM_URL)
    p_prev.add_argument("--no-lhm", action="store_true")
    p_prev.add_argument("--no-nvidia", action="store_true")

    args = parser.parse_args(argv)

    if getattr(args, "demo_mood", None):
        snap = _demo_snapshot(args.demo_mood)
    else:
        snap = collect_snapshot(
            lhm_url=None if args.no_lhm else args.lhm_url,
            enable_nvidia=not args.no_nvidia,
            cpu_sample_interval=0.25,
        )
    pet = evaluate_pet_mood(snap)

    if args.command == "once":
        payload = snap.to_dict()
        payload["pet"] = {"mood": pet.mood, "label": pet.label, "reason": pet.reason}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.all_themes:
        img = render_contact_sheet(snap, pet, bg_image=args.bg_image)
        label = "all-themes"
    else:
        img = render_frame(snap, pet, theme=args.theme, bg_image=args.bg_image)
        label = args.theme

    args.out.parent.mkdir(parents=True, exist_ok=True)
    img.save(args.out)
    print(f"Saved preview PNG: {args.out} ({img.width}x{img.height}, theme={label}, source={snap.source})")
    if args.html:
        args.html.parent.mkdir(parents=True, exist_ok=True)
        write_html_preview(img, snap, pet, args.html, theme=label)
        print(f"Saved preview HTML: {args.html}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
