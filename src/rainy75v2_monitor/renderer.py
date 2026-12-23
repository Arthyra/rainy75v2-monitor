"""320x172 TFT preview renderer + 48x48/64x64 reactive pixel-cat cover generator."""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .pet_state import PetStatus, ThemePalette
from .snapshot import SystemSnapshot

SCREEN_W = 320
SCREEN_H = 172


def _load_font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _fmt_bps(bps: float | None) -> str:
    if bps is None:
        return "--"
    if bps >= 1024 * 1024:
        return f"{bps / (1024 * 1024):.1f}M"
    if bps >= 1024:
        return f"{bps / 1024:.0f}K"
    return f"{bps:.0f}B"


def _fmt_num(val: float | None, suffix: str = "", prec: int = 0) -> str:
    if val is None:
        return "--"
    return f"{val:.{prec}f}{suffix}"


# 12x10 original geometric pixel cat sprite templates.
_CAT_SPRITES: dict[str, list[str]] = {
    "idle": [
        "010000000010",
        "011000000110",
        "011111111110",
        "111221122111",
        "111111111111",
        "111113311111",
        "011111111110",
        "001111111100",
        "001100001100",
        "000000000000",
    ],
    "focus": [
        "010000000010",
        "011000000110",
        "011111111110",
        "111411114111",
        "111411114111",
        "111113311111",
        "011111111110",
        "001111111100",
        "001100001100",
        "000000000000",
    ],
    "busy": [
        "010000000010",
        "011000000110",
        "011111111110",
        "114111111411",
        "111411114111",
        "111113311111",
        "011114411110",
        "001111111100",
        "011000000110",
        "000000000000",
    ],
    "hot": [
        "010000000010",
        "011000000110",
        "011111111110",
        "114041140411",
        "111411114111",
        "111113311111",
        "011144441110",
        "001111111100",
        "010100001010",
        "000000000000",
    ],
}


def _draw_cat(
    draw: ImageDraw.ImageDraw,
    mood: str,
    palette: ThemePalette,
    origin_x: int,
    origin_y: int,
    pixel: int,
) -> None:
    sprite = _CAT_SPRITES.get(mood, _CAT_SPRITES["idle"])
    color_map = {
        "1": palette.ink,
        "2": palette.muted,
        "3": palette.accent,
        "4": palette.accent,
    }
    for row_idx, row in enumerate(sprite):
        for col_idx, ch in enumerate(row):
            if ch == "0":
                continue
            color = color_map[ch]
            x0 = origin_x + col_idx * pixel
            y0 = origin_y + row_idx * pixel
            draw.rectangle([x0, y0, x0 + pixel - 1, y0 + pixel - 1], fill=color)

    # Extra tiny mood cues.
    if mood == "idle":
        f = _load_font(max(8, pixel * 2))
        draw.text((origin_x + 11 * pixel, origin_y - 2 * pixel), "zZ", fill=palette.accent, font=f)
    elif mood == "busy":
        # Sweat drop
        sx = origin_x + 12 * pixel
        sy = origin_y + 2 * pixel
        draw.rectangle([sx, sy, sx + pixel - 1, sy + pixel * 2 - 1], fill="#5CE1E6")
    elif mood == "hot":
        # Steam puffs above head
        for dx in (3, 7):
            px = origin_x + dx * pixel
            py = origin_y - pixel * 2
            draw.rectangle([px, py, px + pixel - 1, py + pixel - 1], fill=palette.accent)


def render_pet_cover(pet: PetStatus, size: int = 48) -> Image.Image:
    """Render a compact square pet image suitable for LY1 OP 28 temporary cover."""
    img = Image.new("RGB", (size, size), pet.palette.card)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, size - 1, size - 1], outline=pet.palette.border, width=2)
    pixel = max(2, (size - 12) // 12)
    cat_w = 12 * pixel
    cat_h = 10 * pixel
    ox = (size - cat_w) // 2
    oy = (size - cat_h) // 2 + 2
    _draw_cat(draw, pet.mood, pet.palette, ox, oy, pixel)
    return img


def _draw_bar(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    pct: float | None,
    palette: ThemePalette,
) -> None:
    draw.rounded_rectangle([x, y, x + w, y + h], radius=3, fill=palette.bar_bg)
    if pct is None:
        return
    clamped = max(0.0, min(100.0, pct))
    fill_w = int(round((w - 2) * (clamped / 100.0)))
    if fill_w > 0:
        draw.rounded_rectangle([x + 1, y + 1, x + 1 + fill_w, y + h - 1], radius=2, fill=palette.accent)


def _draw_badge(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    active: bool,
    palette: ThemePalette,
    font: ImageFont.ImageFont,
) -> int:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    w = tw + 10
    bg = palette.accent if active else palette.bar_bg
    fg = palette.bg if active else palette.muted
    draw.rounded_rectangle([x, y, x + w, y + 16], radius=3, fill=bg)
    draw.text((x + 5, y + 2), text, fill=fg, font=font)
    return x + w + 4


def render_frame(snap: SystemSnapshot, pet: PetStatus) -> Image.Image:
    """Render a 320x172 dashboard frame combining PC metrics, locks, keyboard state, and pet."""
    p = pet.palette
    img = Image.new("RGB", (SCREEN_W, SCREEN_H), p.bg)
    draw = ImageDraw.Draw(img)

    f_xs = _load_font(10)
    f_sm = _load_font(11)
    f_md = _load_font(14)
    f_lg = _load_font(18)

    # Top status bar
    draw.rectangle([0, 0, SCREEN_W - 1, 24], fill=p.card)
    draw.line([(0, 24), (SCREEN_W, 24)], fill=p.border, width=1)
    draw.text((8, 5), snap.timestamp, fill=p.ink, font=f_md)

    bx = 82
    mode_label = snap.kb_mode or "USB?"
    bx = _draw_badge(draw, bx, 4, mode_label, bool(snap.kb_mode), p, f_xs)
    bx = _draw_badge(draw, bx, 4, "CAPS", bool(snap.caps_lock), p, f_xs)
    _draw_badge(draw, bx, 4, "NUM", bool(snap.num_lock), p, f_xs)

    batt_text = f"{snap.kb_battery_pct}%" if snap.kb_battery_pct is not None else "--%"
    if snap.kb_charging:
        batt_text = "+" + batt_text
    batt_box = draw.textbbox((0, 0), batt_text, font=f_sm)
    draw.text((SCREEN_W - 8 - (batt_box[2] - batt_box[0]), 6), batt_text, fill=p.ink, font=f_sm)

    # Left card: PC metrics (CPU, GPU, RAM, NET)
    draw.rounded_rectangle([8, 32, 206, 164], radius=8, fill=p.card, outline=p.border, width=1)

    # CPU block
    draw.text((16, 40), "CPU", fill=p.muted, font=f_sm)
    draw.text((48, 36), _fmt_num(snap.cpu_pct, "%"), fill=p.ink, font=f_lg)
    cpu_temp = _fmt_num(snap.cpu_temp_c, "C") if snap.cpu_temp_c is not None else "--C"
    cpu_pwr = _fmt_num(snap.cpu_power_w, "W") if snap.cpu_power_w is not None else "--W"
    draw.text((114, 41), f"{cpu_temp}  {cpu_pwr}", fill=p.accent, font=f_sm)
    _draw_bar(draw, 16, 61, 182, 8, snap.cpu_pct, p)

    # GPU block
    draw.text((16, 78), "GPU", fill=p.muted, font=f_sm)
    draw.text((48, 74), _fmt_num(snap.gpu_pct, "%"), fill=p.ink, font=f_lg)
    gpu_temp = _fmt_num(snap.gpu_temp_c, "C") if snap.gpu_temp_c is not None else "--C"
    gpu_pwr = _fmt_num(snap.gpu_power_w, "W") if snap.gpu_power_w is not None else "--W"
    draw.text((114, 79), f"{gpu_temp}  {gpu_pwr}", fill=p.accent, font=f_sm)
    _draw_bar(draw, 16, 99, 182, 8, snap.gpu_pct, p)

    # RAM block
    ram_detail = (
        f"{snap.ram_used_gb:.1f}/{snap.ram_total_gb:.0f}G"
        if snap.ram_used_gb is not None and snap.ram_total_gb is not None
        else "--"
    )
    draw.text((16, 117), "RAM", fill=p.muted, font=f_sm)
    draw.text((48, 116), _fmt_num(snap.ram_pct, "%"), fill=p.ink, font=f_md)
    draw.text((114, 118), ram_detail, fill=p.muted, font=f_sm)

    # Network block
    draw.text(
        (16, 141),
        f"DN {_fmt_bps(snap.net_down_bps)}   UP {_fmt_bps(snap.net_up_bps)}",
        fill=p.muted,
        font=f_sm,
    )

    # Right card: Reactive Pixel Pet
    draw.rounded_rectangle([214, 32, 312, 164], radius=8, fill=p.card, outline=p.border, width=1)
    _draw_cat(draw, pet.mood, p, origin_x=233, origin_y=52, pixel=5)
    draw.rounded_rectangle([226, 114, 300, 134], radius=4, fill=p.accent_soft)
    lbl_box = draw.textbbox((0, 0), pet.label, font=f_md)
    lw = lbl_box[2] - lbl_box[0]
    draw.text((263 - lw // 2, 116), pet.label, fill=p.ink, font=f_md)

    src_short = snap.source.upper().replace("NVIDIA-SMI", "NV")
    if len(src_short) > 13:
        src_short = src_short[:13]
    src_box = draw.textbbox((0, 0), src_short, font=f_xs)
    sw = src_box[2] - src_box[0]
    draw.text((263 - sw // 2, 143), src_short, fill=p.muted, font=f_xs)

    return img


def write_html_preview(
    img: Image.Image,
    snap: SystemSnapshot,
    pet: PetStatus,
    out_path: Path,
) -> Path:
    """Write a standalone HTML page displaying the 320x172 preview scaled 3x."""
    buf = BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Rainy75 V2 Monitor Preview</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #0b0e12; color: #e5e9f0; display: grid; place-items: center; min-height: 100vh; margin: 0; }}
  .wrap {{ text-align: center; padding: 24px; }}
  .bezel {{ display: inline-block; padding: 14px; background: #1d2229; border-radius: 14px; border: 1px solid #303946; box-shadow: 0 18px 40px rgba(0,0,0,.45); }}
  img.screen {{ width: 960px; height: 516px; image-rendering: pixelated; display: block; border-radius: 6px; }}
  p {{ color: #9aa7b8; font-size: 13px; margin: 12px 0 0; }}
</style>
</head>
<body>
  <div class="wrap">
    <div class="bezel">
      <img class="screen" src="data:image/png;base64,{b64}" alt="320x172 preview">
    </div>
    <p>320×172 (3× preview) · mood: <b>{pet.mood}</b> ({pet.reason}) · source: <b>{snap.source}</b> · caps: <b>{snap.caps_lock}</b></p>
  </div>
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")
    return out_path
