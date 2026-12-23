from pathlib import Path

from PIL import Image

from rainy75v2_monitor.pet_state import evaluate_pet_mood
from rainy75v2_monitor.renderer import (
    ALL_THEMES,
    SCREEN_H,
    SCREEN_W,
    render_contact_sheet,
    render_frame,
)
from rainy75v2_monitor.snapshot import SystemSnapshot


def test_render_all_themes_and_missing_fields(tmp_path: Path):
    empty = SystemSnapshot(source="none")
    empty_pet = evaluate_pet_mood(empty)
    for theme in ALL_THEMES:
        img = render_frame(empty, empty_pet, theme=theme)
        assert img.size == (SCREEN_W, SCREEN_H)

    # Test bongocat overlay with a synthetic white wallpaper
    bg = tmp_path / "cat.png"
    Image.new("RGB", (320, 172), (250, 250, 250)).save(bg)

    snap = SystemSnapshot(
        cpu_pct=68.0,
        cpu_power_w=82.0,
        cpu_temp_c=74.0,
        gpu_pct=55.0,
        gpu_power_w=145.0,
        gpu_temp_c=66.0,
        ram_pct=52.0,
        ram_used_gb=16.6,
        ram_total_gb=32.0,
        net_down_bps=1024 * 800,
        net_up_bps=1024 * 120,
        caps_lock=True,
        num_lock=True,
        kb_battery_pct=84,
        kb_mode="USB",
        source="demo",
    )
    pet = evaluate_pet_mood(snap)
    for theme in ALL_THEMES:
        img = render_frame(snap, pet, theme=theme, bg_image=bg)
        assert img.size == (SCREEN_W, SCREEN_H)

    sheet = render_contact_sheet(snap, pet, bg_image=bg)
    assert sheet.width > SCREEN_W * 2 and sheet.height > SCREEN_H * 2
