"""Command-line entry point for Rainy75 V2 PC monitor prototype."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

from .collectors import collect_snapshot
from .collectors.lhm import DEFAULT_LHM_URL
from .history import UsageHistory
from .collectors.rainy_battery import read_keyboard_battery
from .pet_state import evaluate_pet_mood
from .renderer import ALL_THEMES, render_contact_sheet, render_frame, write_html_preview
from .snapshot import SystemSnapshot
from .telemetry import OfflineTelemetrySession, build_offline_envelope, CANDIDATE_OP

DEFAULT_SAMPLE_INTERVAL = 5.0


def _demo_snapshot(mood: str) -> SystemSnapshot:
    presets = {
        "idle": dict(cpu_pct=8.0, cpu_power_w=9, cpu_temp_c=43, cpu_freq_mhz=1400, gpu_pct=0, gpu_power_w=3, gpu_temp_c=38, gpu_vram_used_gb=.8, gpu_vram_total_gb=8, caps_lock=False, num_lock=True, kb_battery_pct=86, kb_mode="USB"),
        "focus": dict(cpu_pct=34.0, cpu_power_w=38.5, cpu_temp_c=56.0, gpu_pct=28.0, gpu_power_w=42.0, gpu_temp_c=51.0, caps_lock=False, num_lock=True, kb_battery_pct=74, kb_mode="USB"),
        "busy": dict(cpu_pct=74, cpu_power_w=42, cpu_temp_c=67, cpu_freq_mhz=3800, gpu_pct=96, gpu_power_w=105, gpu_temp_c=87, gpu_vram_used_gb=6.4, gpu_vram_total_gb=8, caps_lock=True, num_lock=True, kb_battery_pct=62, kb_mode="2.4G"),
        "hot": dict(cpu_pct=96.0, cpu_power_w=132.0, cpu_temp_c=91.0, gpu_pct=98.0, gpu_power_w=280.0, gpu_temp_c=84.0, caps_lock=True, num_lock=False, kb_battery_pct=48, kb_charging=True, kb_mode="USB"),
    }
    values = presets[mood]
    return SystemSnapshot(
        timestamp="09:58:00",
        ram_pct=59.375 if mood == "idle" else 75.0,
        ram_used_gb=19 if mood == "idle" else 24,
        ram_total_gb=32.0,
        net_down_bps=5 * 1024 if mood == "idle" else 1.2 * 1024 * 1024,
        net_up_bps=(4 if mood == "idle" else 380) * 1024,
        source="demo",
        **values,
    )


# Only the explicitly selected demo has an invented past; one-shot live mode never does.
_DEMO_TRACES = {
    "busy": (
        (18,23,24,32,42,31,50,80,66,68,74,49,55,67,56,81,72,84,65,88,76,73,80,74),
        (10,26,13,39,56,74,85,91,89,94,96,87,96,100,94,85,95,93,98,96,87,97,93,96),
    ),
    "idle": (
        (6,9,11,8,12,30,22,13,8,7,8,27,41,28,11,8,7,5,7,16,9,6,8,8),
        (0,1,2,0,0,0,8,6,3,0,0,0,1,0,0,0,0,3,1,0,0,0,0,0),
    ),
}


def _demo_history(mood: str, snap: SystemSnapshot) -> UsageHistory:
    h = UsageHistory()
    if mood in _DEMO_TRACES:
        cpu, gpu = _DEMO_TRACES[mood]
        for i, (c, g) in enumerate(zip(cpu, gpu)):
            h.add(SystemSnapshot(cpu_pct=c, gpu_pct=g), at=i * 60 / (len(cpu)-1))
    else:
        h.add(snap)
    return h


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rainy75 V2 TFT PC monitor companion")
    sub = parser.add_subparsers(dest="command", required=True)

    p_once = sub.add_parser("once", help="Collect one snapshot and print JSON")
    p_once.add_argument("--lhm-url", default=DEFAULT_LHM_URL, help="LibreHardwareMonitor data.json URL")
    p_once.add_argument("--no-lhm", action="store_true", help="Skip LibreHardwareMonitor HTTP query")
    p_once.add_argument("--no-nvidia", action="store_true", help="Skip nvidia-smi fallback")

    p_once.add_argument("--keyboard", action="store_true", help="Passively listen for a Rainy75 V2 battery report (up to 7s)")
    p_once.add_argument("--cpu-sensor-file", type=Path, default=None)
    p_once.add_argument("--hwinfo-gadget", action="store_true", help="Prefer CPU/NVIDIA GPU metrics from already-enabled HWiNFO Gadget registry output")

    p_prev = sub.add_parser("preview", help="Render a 320x172 PNG (and optional HTML) preview")
    p_prev.add_argument("--theme", choices=ALL_THEMES, default="iceblue", help="Visual theme (default: iceblue)")
    p_prev.add_argument("--all-themes", action="store_true", help="Render a comparison sheet of all themes")
    p_prev.add_argument("--bg-image", type=Path, default=None, help="Background BongoCat/wallpaper image for bongocat theme")
    p_prev.add_argument("--out", type=Path, default=Path("preview.png"), help="Output PNG path")
    p_prev.add_argument("--html", type=Path, default=None, help="Optional HTML preview path")
    p_prev.add_argument("--demo-mood", choices=["idle", "focus", "busy", "hot"], default=None)
    p_prev.add_argument("--lhm-url", default=DEFAULT_LHM_URL)
    p_prev.add_argument("--no-lhm", action="store_true")
    p_prev.add_argument("--no-nvidia", action="store_true")

    p_prev.add_argument("--keyboard", action="store_true", help="Read one passive battery report (up to 7s); no HID commands")
    p_prev.add_argument("--cpu-sensor-file", type=Path, default=None)
    p_prev.add_argument("--hwinfo-gadget", action="store_true", help="Prefer CPU/NVIDIA GPU metrics from already-enabled HWiNFO Gadget registry output")
    p_prev.add_argument("--samples", type=int, default=1, help="Number of real samples before saving (1–3600)")
    p_prev.add_argument("--interval", type=float, default=DEFAULT_SAMPLE_INTERVAL, help="Target seconds between samples (0.2–60, default: 5)")

    p_tel = sub.add_parser("telemetry", help="Dry-run only: emit proposed telemetry frames as JSON; never send HID")
    p_tel.add_argument("--demo-mood", choices=["idle", "focus", "busy", "hot"])
    p_tel.add_argument("--lhm-url", default=DEFAULT_LHM_URL)
    p_tel.add_argument("--no-lhm", action="store_true")
    p_tel.add_argument("--no-nvidia", action="store_true")
    p_tel.add_argument("--cpu-sensor-file", type=Path, default=None)
    p_tel.add_argument("--hwinfo-gadget", action="store_true")
    p_tel.add_argument("--samples", type=int, default=1)
    p_tel.add_argument("--interval", type=float, default=DEFAULT_SAMPLE_INTERVAL)
    p_tel.add_argument("--dry-run", action="store_true", help="Explicitly acknowledge offline-only mode (already the default)")
    args = parser.parse_args(argv)
    samples, interval = getattr(args, "samples", 1), getattr(args, "interval", DEFAULT_SAMPLE_INTERVAL)
    if not 1 <= samples <= 3600 or not math.isfinite(interval) or not 0.2 <= interval <= 60:
        parser.error("--samples must be 1–3600 and --interval must be 0.2–60 seconds")
    if args.command == "telemetry":
        session = OfflineTelemetrySession.create()
        for i in range(samples):
            started = time.monotonic()
            if args.demo_mood:
                snap = _demo_snapshot(args.demo_mood)
            else:
                snap = collect_snapshot(
                    lhm_url=None if args.no_lhm else args.lhm_url,
                    enable_nvidia=not args.no_nvidia,
                    cpu_sample_interval=0.25 if i == 0 else None,
                    cpu_sensor_file=args.cpu_sensor_file,
                    hwinfo_gadget=args.hwinfo_gadget,
                    read_keyboard=False,
                )
            body = session.next_body(snap)
            print(json.dumps({
                "offline": True, "candidate_op": CANDIDATE_OP, "source": snap.source,
                "demo": bool(args.demo_mood), "body_hex": body.hex(),
                "frame_hex": build_offline_envelope(body).hex(),
                "device_output": False,
            }, ensure_ascii=False), flush=True)
            if i + 1 < samples:
                time.sleep(max(0.0, interval - (time.monotonic() - started)))
        return 0

    history = UsageHistory(max_gap=max(6, interval * 2.5))

    if getattr(args, "demo_mood", None):
        if samples != 1:
            parser.error("--samples captures real data and cannot be combined with --demo-mood")
        snap = _demo_snapshot(args.demo_mood)
        history = _demo_history(args.demo_mood, snap)
    else:
        # A full keyboard listener is bounded, once per preview; never delay CPU samples by 7s.
        for i in range(samples):
            started = time.monotonic()
            snap = collect_snapshot(
                lhm_url=None if args.no_lhm else args.lhm_url,
                enable_nvidia=not args.no_nvidia,
                cpu_sample_interval=0.25 if i == 0 else None,
                cpu_sensor_file=args.cpu_sensor_file,
                hwinfo_gadget=args.hwinfo_gadget,
                read_keyboard=False,
            )
            history.add(snap)
            if i + 1 < samples:
                time.sleep(max(0.0, interval - (time.monotonic() - started)))
        if args.keyboard:
            kb = read_keyboard_battery()
            if kb:
                snap.kb_battery_pct = kb["battery_pct"]
                snap.kb_charging = kb["charging"]
                snap.kb_mode = kb["mode"]
            else:
                snap.notes.append("No Rainy75 V2 battery report received; no commands sent.")
    pet = evaluate_pet_mood(snap)

    if args.command == "once":
        payload = snap.to_dict()
        payload["pet"] = {"mood": pet.mood, "label": pet.label, "reason": pet.reason}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.all_themes:
        img = render_contact_sheet(snap, pet, bg_image=args.bg_image, history=history)
        label = "all-themes"
    else:
        img = render_frame(snap, pet, theme=args.theme, bg_image=args.bg_image, history=history)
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
