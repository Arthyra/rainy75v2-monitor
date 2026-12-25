"""Multi-theme 320x172 TFT renderer for Rainy75 V2.

Themes:
  - minimal:  pure-black borderless hardware gauge (NZXT / TE inspired)
  - paper:    warm light e-paper / Braun-style grid with single accent color
  - terminal: crisp monospace CRT/terminal readout with segmented bars
  - bongocat: clean HUD overlay on top of a user-supplied BongoCat/wallpaper image
"""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .history import UsageHistory
from .iceblue import render_iceblue
from .pet_state import PetStatus
from .snapshot import SystemSnapshot

SCREEN_W = 320
SCREEN_H = 172

ThemeName = Literal["iceblue", "minimal", "paper", "terminal", "bongocat"]
ALL_THEMES: tuple[ThemeName, ...] = ("iceblue", "minimal", "paper", "terminal", "bongocat")

_DISPLAY_FONTS = (
    "C:/Windows/Fonts/bahnschrift.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
_MONO_BOLD_FONTS = (
    "C:/Windows/Fonts/consolab.ttf",
    "C:/Windows/Fonts/DejaVuSansMono-Bold.ttf",
    "C:/Windows/Fonts/LiberationMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
)
_MONO_REG_FONTS = (
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/CascadiaMono.ttf",
    "C:/Windows/Fonts/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
)


def _load_first(paths: tuple[str, ...], size: int) -> ImageFont.ImageFont:
    for path in paths:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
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


def _fmt_pct_num(val: float | None) -> str:
    return "--" if val is None else f"{val:.0f}"


def _fmt_temp(val: float | None, degree: bool = True) -> str:
    if val is None:
        return "--°" if degree else "--C"
    return f"{val:.0f}°" if degree else f"{val:.0f}C"


def _fmt_watt(val: float | None) -> str:
    return "--W" if val is None else f"{val:.0f}W"


def _text_w(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def _draw_battery_icon(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    pct: int | None,
    charging: bool | None,
    fg: tuple[int, int, int] | str,
    fill: tuple[int, int, int] | str,
) -> None:
    """Draw a crisp 18x9 pixel-aligned battery glyph."""
    draw.rectangle([x, y, x + 16, y + 9], outline=fg, width=1)
    draw.rectangle([x + 17, y + 3, x + 18, y + 6], fill=fg)
    if pct is not None:
        level = max(0, min(100, pct))
        inner_w = int(round(12 * (level / 100.0)))
        if inner_w > 0:
            draw.rectangle([x + 2, y + 2, x + 2 + inner_w, y + 7], fill=fill)
    elif charging:
        draw.rectangle([x + 2, y + 2, x + 14, y + 7], fill=fill)


def _draw_minimal(snap: SystemSnapshot, pet: PetStatus) -> Image.Image:
    """Style 1: pure-black borderless hardware gauge."""
    bg = "#000000"
    ink = "#F2F4F7"
    muted = "#6E7681"
    line = "#24282E"
    track = "#1C2026"
    accent = "#FF4D3D" if pet.mood == "hot" else ("#FF9F1C" if pet.mood == "busy" else "#E6EDF3")
    caps_bg = "#FF5A36" if snap.caps_lock else "#1C2026"
    caps_fg = "#000000" if snap.caps_lock else "#565E68"

    img = Image.new("RGB", (SCREEN_W, SCREEN_H), bg)
    draw = ImageDraw.Draw(img)

    f_num = _load_first(_DISPLAY_FONTS, 44)
    f_unit = _load_first(_MONO_BOLD_FONTS, 13)
    f_label = _load_first(_MONO_BOLD_FONTS, 11)
    f_meta = _load_first(_MONO_REG_FONTS, 11)
    f_xs = _load_first(_MONO_BOLD_FONTS, 10)

    # Top bar (minimal hairline, no boxed cards)
    draw.text((12, 6), snap.timestamp[:5], fill=ink, font=f_label)
    draw.text((60, 6), snap.kb_mode or "--", fill=muted, font=f_label)

    # CAPS / NUM clean square indicators
    cx = 98
    draw.rectangle([cx, 5, cx + 34, 19], fill=caps_bg)
    draw.text((cx + 5, 6), "CAPS", fill=caps_fg, font=f_xs)
    num_fg = ink if snap.num_lock else "#434A54"
    draw.text((cx + 42, 6), "NUM", fill=num_fg, font=f_xs)

    batt_str = f"{snap.kb_battery_pct}%" if snap.kb_battery_pct is not None else "--%"
    bw = _text_w(draw, batt_str, f_meta)
    draw.text((SCREEN_W - 12 - bw, 6), batt_str, fill=ink, font=f_meta)
    batt_fill = "#3FB950" if (snap.kb_charging or (snap.kb_battery_pct or 0) > 25) else "#FF4D3D"
    _draw_battery_icon(draw, SCREEN_W - 12 - bw - 23, 7, snap.kb_battery_pct, snap.kb_charging, muted, batt_fill)

    draw.line([(0, 24), (SCREEN_W, 24)], fill=line, width=1)
    # Center vertical hairline dividing CPU and GPU
    draw.line([(160, 32), (160, 130)], fill=line, width=1)

    # Left column: CPU / Right column: GPU
    columns = (
        (14, 146, "CPU", snap.cpu_pct, snap.cpu_temp_c, snap.cpu_power_w),
        (174, 306, "GPU", snap.gpu_pct, snap.gpu_temp_c, snap.gpu_power_w),
    )
    for x0, x1, title, pct, temp, watt in columns:
        bar_w = x1 - x0
        draw.text((x0, 34), title, fill=muted, font=f_label)
        tw_text = f"{_fmt_temp(temp)}  {_fmt_watt(watt)}"
        draw.text((x1 - _text_w(draw, tw_text, f_meta), 34), tw_text, fill=ink if temp is not None or watt is not None else muted, font=f_meta)

        val_str = _fmt_pct_num(pct)
        draw.text((x0 - 1, 56), val_str, fill=ink, font=f_num)
        vw = _text_w(draw, val_str, f_num)
        draw.text((x0 + vw + 3, 84), "%", fill=muted, font=f_unit)

        # Sharp 4px linear bar with subtle hot color only when elevated
        draw.rectangle([x0, 114, x1, 119], fill=track)
        if pct is not None:
            fill_col = "#FF4D3D" if (temp is not None and temp >= 85) or pct >= 88 else accent
            fw = int(round(bar_w * max(0.0, min(100.0, pct)) / 100.0))
            if fw:
                draw.rectangle([x0, 114, x0 + fw - 1, 119], fill=fill_col)

    # Bottom metrics strip
    draw.line([(0, 136), (SCREEN_W, 136)], fill=line, width=1)
    ram_str = f"{snap.ram_pct:.0f}%" if snap.ram_pct is not None else "--%"
    if snap.ram_used_gb is not None:
        ram_str += f"  {snap.ram_used_gb:.1f}G"
    draw.text((14, 146), "RAM", fill=muted, font=f_label)
    draw.text((42, 146), ram_str, fill=ink, font=f_meta)

    net_str = f"↓{_fmt_bps(snap.net_down_bps)}  ↑{_fmt_bps(snap.net_up_bps)}"
    draw.text((SCREEN_W - 14 - _text_w(draw, net_str, f_meta), 146), net_str, fill=ink, font=f_meta)

    return img


def _draw_tick_bar(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    segments: int,
    seg_w: int,
    gap: int,
    h: int,
    pct: float | None,
    on_color: str,
    off_color: str,
) -> None:
    filled = 0 if pct is None else int(round(segments * max(0.0, min(100.0, pct)) / 100.0))
    for i in range(segments):
        sx = x + i * (seg_w + gap)
        draw.rectangle([sx, y, sx + seg_w - 1, y + h - 1], fill=on_color if i < filled else off_color)


def _draw_paper(snap: SystemSnapshot, pet: PetStatus) -> Image.Image:
    """Style 2: warm e-paper / Dieter Rams minimal grid with a single vermilion accent."""
    paper = "#EFECE3"
    ink = "#1A1A17"
    muted = "#7B786F"
    rule = "#CFCBC0"
    off = "#DDD9CE"
    accent = "#D1492A"

    img = Image.new("RGB", (SCREEN_W, SCREEN_H), paper)
    draw = ImageDraw.Draw(img)

    f_num = _load_first(_DISPLAY_FONTS, 42)
    f_unit = _load_first(_MONO_BOLD_FONTS, 12)
    f_label = _load_first(_MONO_BOLD_FONTS, 11)
    f_meta = _load_first(_MONO_REG_FONTS, 11)
    f_xs = _load_first(_MONO_BOLD_FONTS, 10)

    # Outer crisp hardware frame
    draw.rectangle([6, 6, SCREEN_W - 7, SCREEN_H - 7], outline=ink, width=1)

    # Top bar
    draw.text((14, 12), snap.timestamp[:5], fill=ink, font=f_label)
    draw.text((62, 12), f"/ {snap.kb_mode or '--'}", fill=muted, font=f_meta)

    cx = 122
    if snap.caps_lock:
        draw.rectangle([cx, 11, cx + 34, 24], fill=accent)
        draw.text((cx + 5, 12), "CAPS", fill=paper, font=f_xs)
    else:
        draw.rectangle([cx, 11, cx + 34, 24], outline=rule, width=1)
        draw.text((cx + 5, 12), "CAPS", fill=muted, font=f_xs)

    batt_str = f"{snap.kb_battery_pct}%" if snap.kb_battery_pct is not None else "--%"
    bw = _text_w(draw, batt_str, f_meta)
    draw.text((SCREEN_W - 14 - bw, 12), batt_str, fill=ink, font=f_meta)
    _draw_battery_icon(draw, SCREEN_W - 14 - bw - 23, 13, snap.kb_battery_pct, snap.kb_charging, ink, accent if (snap.kb_battery_pct or 100) <= 20 else ink)

    draw.line([(6, 30), (SCREEN_W - 7, 30)], fill=ink, width=1)
    draw.line([(160, 30), (160, 130)], fill=rule, width=1)

    # CPU & GPU columns
    for x0, x1, title, pct, temp, watt in (
        (16, 148, "CPU", snap.cpu_pct, snap.cpu_temp_c, snap.cpu_power_w),
        (172, 304, "GPU", snap.gpu_pct, snap.gpu_temp_c, snap.gpu_power_w),
    ):
        draw.text((x0, 39), title, fill=ink, font=f_label)
        tw_text = f"{_fmt_temp(temp)} {_fmt_watt(watt)}"
        draw.text((x1 - _text_w(draw, tw_text, f_meta), 39), tw_text, fill=muted, font=f_meta)

        val_str = _fmt_pct_num(pct)
        is_hot = (temp is not None and temp >= 85) or ((pct or 0) >= 88)
        draw.text((x0 - 1, 58), val_str, fill=accent if is_hot else ink, font=f_num)
        vw = _text_w(draw, val_str, f_num)
        draw.text((x0 + vw + 3, 84), "%", fill=muted, font=f_unit)

        bar_color = accent if is_hot or (pct or 0) >= 65 else ink
        _draw_tick_bar(draw, x0, 113, segments=22, seg_w=4, gap=2, h=8, pct=pct, on_color=bar_color, off_color=off)

    # Bottom strip
    draw.line([(6, 130), (SCREEN_W - 7, 130)], fill=rule, width=1)
    ram_str = f"RAM {snap.ram_pct:.0f}%" if snap.ram_pct is not None else "RAM --%"
    if snap.ram_used_gb is not None and snap.ram_total_gb is not None:
        ram_str += f" ({snap.ram_used_gb:.0f}/{snap.ram_total_gb:.0f}G)"
    draw.text((16, 141), ram_str, fill=ink, font=f_meta)

    net_str = f"DN {_fmt_bps(snap.net_down_bps)}  UP {_fmt_bps(snap.net_up_bps)}"
    draw.text((SCREEN_W - 16 - _text_w(draw, net_str, f_meta), 141), net_str, fill=muted, font=f_meta)

    return img


def _draw_terminal(snap: SystemSnapshot, pet: PetStatus) -> Image.Image:
    """Style 3: retro monospace terminal readout inspired by Turing Terminal theme."""
    bg = "#131614"
    ink = "#D8DFD4"
    dim = "#6F786D"
    green = "#5AE66A"
    amber = "#FFB020"
    red = "#FF5A52"
    bar_bg = "#252B26"

    img = Image.new("RGB", (SCREEN_W, SCREEN_H), bg)
    draw = ImageDraw.Draw(img)

    f_b = _load_first(_MONO_BOLD_FONTS, 12)
    f_r = _load_first(_MONO_REG_FONTS, 12)
    f_sm = _load_first(_MONO_REG_FONTS, 11)

    # Inverted title bar
    draw.rectangle([0, 0, SCREEN_W, 20], fill=ink)
    draw.text((8, 4), f"SYS.MON  {snap.timestamp}", fill=bg, font=f_b)
    batt_str = f"{snap.kb_battery_pct}%" if snap.kb_battery_pct is not None else "--%"
    right_hdr = f"{snap.kb_mode or '--'}  BAT:{batt_str}"
    draw.text((SCREEN_W - 8 - _text_w(draw, right_hdr, f_b), 4), right_hdr, fill=bg, font=f_b)

    def meter_row(y: int, label: str, pct: float | None, right_text: str, temp: float | None = None) -> None:
        # Inverted keycap tag
        draw.rectangle([8, y, 42, y + 16], fill=ink)
        draw.text((13, y + 2), label, fill=bg, font=f_b)

        # Segmented hard-edged bar
        bar_x = 50
        segs = 18
        seg_w, gap = 5, 2
        col = red if (temp is not None and temp >= 85) or ((pct or 0) >= 88) else (amber if (pct or 0) >= 65 else green)
        _draw_tick_bar(draw, bar_x, y + 3, segments=segs, seg_w=seg_w, gap=gap, h=10, pct=pct, on_color=col, off_color=bar_bg)

        draw.text((182, y + 2), right_text, fill=ink, font=f_r)

    cpu_right = f"{_fmt_pct_num(snap.cpu_pct):>3}% {_fmt_temp(snap.cpu_temp_c, False):>3} {_fmt_watt(snap.cpu_power_w):>4}"
    gpu_right = f"{_fmt_pct_num(snap.gpu_pct):>3}% {_fmt_temp(snap.gpu_temp_c, False):>3} {_fmt_watt(snap.gpu_power_w):>4}"
    ram_used = f"{snap.ram_used_gb:.1f}G" if snap.ram_used_gb is not None else "--"
    ram_right = f"{_fmt_pct_num(snap.ram_pct):>3}% {ram_used:>6}"

    meter_row(34, "CPU", snap.cpu_pct, cpu_right, snap.cpu_temp_c)
    meter_row(60, "GPU", snap.gpu_pct, gpu_right, snap.gpu_temp_c)
    meter_row(86, "RAM", snap.ram_pct, ram_right)

    # Dashed divider
    for dx in range(8, SCREEN_W - 8, 6):
        draw.line([(dx, 114), (dx + 3, 114)], fill=dim, width=1)

    draw.text((8, 122), f"NET  DN:{_fmt_bps(snap.net_down_bps):>6}   UP:{_fmt_bps(snap.net_up_bps):>6}", fill=ink, font=f_sm)

    # Bottom inverted key flags
    fy = 148
    draw.line([(0, 143), (SCREEN_W, 143)], fill=dim, width=1)
    if snap.caps_lock:
        draw.rectangle([8, fy, 68, fy + 16], fill=amber)
        draw.text((13, fy + 2), "CAPS:ON", fill=bg, font=f_b)
    else:
        draw.text((8, fy + 2), "CAPS:--", fill=dim, font=f_sm)

    num_txt = "NUM:ON" if snap.num_lock else "NUM:--"
    draw.text((82, fy + 2), num_txt, fill=green if snap.num_lock else dim, font=f_sm)

    state_txt = f"LOAD:{pet.mood.upper()}"
    state_col = red if pet.mood == "hot" else (amber if pet.mood == "busy" else dim)
    draw.text((SCREEN_W - 8 - _text_w(draw, state_txt, f_b), fy + 2), state_txt, fill=state_col, font=f_b)

    return img


def _is_light_region(img: Image.Image, box: tuple[int, int, int, int]) -> bool:
    crop = img.crop(box).convert("L")
    hist = crop.histogram()
    total = sum(hist) or 1
    mean = sum(i * c for i, c in enumerate(hist)) / total
    return mean >= 140


def _draw_bongocat(
    snap: SystemSnapshot,
    pet: PetStatus,
    bg_image_path: Path | None = None,
) -> Image.Image:
    """Style 4: clean HUD strip above a BongoCat or custom wallpaper (never crops ears)."""
    bar_h = 22
    if bg_image_path is not None and bg_image_path.exists():
        raw = Image.open(bg_image_path).convert("RGB")
        is_light = _is_light_region(raw, (0, 0, raw.width, max(1, raw.height // 5)))
        fill_bg = (255, 255, 255) if is_light else (16, 18, 22)
        base = Image.new("RGB", (SCREEN_W, SCREEN_H), fill_bg)
        art = ImageOps.pad(
            raw, (SCREEN_W, SCREEN_H - bar_h), color=fill_bg, method=Image.Resampling.LANCZOS
        )
        base.paste(art, (0, bar_h))
    else:
        is_light = True
        base = Image.new("RGB", (SCREEN_W, SCREEN_H), "#FFFFFF")
        d = ImageDraw.Draw(base)
        hint_font = _load_first(_MONO_REG_FONTS, 12)
        msg = "Pass --bg-image <bongocat.png>"
        d.text(((SCREEN_W - _text_w(d, msg, hint_font)) // 2, 90), msg, fill="#8A8D93", font=hint_font)

    draw = ImageDraw.Draw(base)
    bar_bg = "#F7F7F5" if is_light else "#111317"
    bar_line = "#E2E2DC" if is_light else "#262B33"
    fg = "#191B1F" if is_light else "#F2F4F7"
    muted = "#9AA0A6" if is_light else "#6E7681"
    accent = "#D94E28" if is_light else "#FF5A36"

    draw.rectangle([0, 0, SCREEN_W, bar_h - 1], fill=bar_bg)
    draw.line([(0, bar_h - 1), (SCREEN_W, bar_h - 1)], fill=bar_line, width=1)

    f_b = _load_first(_MONO_BOLD_FONTS, 11)
    f_r = _load_first(_MONO_REG_FONTS, 11)

    cpu_str = f"CPU {_fmt_pct_num(snap.cpu_pct)}%"
    if snap.cpu_temp_c is not None:
        cpu_str += f" {_fmt_temp(snap.cpu_temp_c)}"
    gpu_str = f"GPU {_fmt_pct_num(snap.gpu_pct)}%"
    if snap.gpu_power_w is not None:
        gpu_str += f" {_fmt_watt(snap.gpu_power_w)}"

    draw.text((8, 5), cpu_str, fill=fg, font=f_b)
    sep_x = 8 + _text_w(draw, cpu_str, f_b) + 10
    draw.text((sep_x, 5), "|", fill=muted, font=f_r)
    draw.text((sep_x + 12, 5), gpu_str, fill=fg, font=f_b)

    batt_str = f"{snap.kb_battery_pct}%" if snap.kb_battery_pct is not None else "--%"
    batt_x = SCREEN_W - 8 - _text_w(draw, batt_str, f_r)
    draw.text((batt_x, 5), batt_str, fill=fg, font=f_r)

    if snap.caps_lock:
        cx = batt_x - 42
        draw.rectangle([cx, 4, cx + 34, 18], fill=accent)
        draw.text((cx + 5, 5), "CAPS", fill="#FFFFFF", font=f_b)

    return base


def render_frame(
    snap: SystemSnapshot,
    pet: PetStatus,
    *,
    theme: ThemeName = "iceblue",
    bg_image: Path | None = None,
    history: UsageHistory | None = None,
) -> Image.Image:
    """Render a 320x172 frame in the selected theme."""
    if theme == "iceblue":
        return render_iceblue(snap, history)
    if theme == "minimal":
        return _draw_minimal(snap, pet)
    if theme == "paper":
        return _draw_paper(snap, pet)
    if theme == "terminal":
        return _draw_terminal(snap, pet)
    if theme == "bongocat":
        return _draw_bongocat(snap, pet, bg_image_path=bg_image)
    raise ValueError(f"Unknown theme: {theme}")


def render_contact_sheet(
    snap: SystemSnapshot,
    pet: PetStatus,
    *,
    bg_image: Path | None = None,
    history: UsageHistory | None = None,
) -> Image.Image:
    """Render a two-column comparison sheet of all themes (each 320x172, crisp 2x scale)."""
    pad = 24
    label_h = 26
    tw, th = SCREEN_W * 2, SCREEN_H * 2
    sheet_w = pad * 3 + tw * 2
    rows = (len(ALL_THEMES) + 1) // 2
    sheet_h = pad * (rows + 1) + (th + label_h) * rows
    sheet = Image.new("RGB", (sheet_w, sheet_h), "#0E1013")
    draw = ImageDraw.Draw(sheet)
    f_lbl = _load_first(_MONO_BOLD_FONTS, 14)

    titles = {
        "iceblue": "iceblue   (Quicksand twin dials)",
        "minimal": "1. minimal  (pure-black hardware gauge)",
        "paper": "2. paper    (e-paper / Braun grid)",
        "terminal": "3. terminal (retro CRT monospace)",
        "bongocat": "4. bongocat (clean HUD overlay)",
    }

    for idx, theme in enumerate(ALL_THEMES):
        col = idx % 2
        row = idx // 2
        x = pad + col * (tw + pad)
        y = pad + row * (th + label_h + pad)
        draw.text((x, y), titles[theme], fill="#C9D1D9", font=f_lbl)
        frame = render_frame(snap, pet, theme=theme, bg_image=bg_image, history=history)
        scaled = frame.resize((tw, th), Image.Resampling.NEAREST)
        sheet.paste(scaled, (x, y + label_h))
        draw.rectangle([x - 1, y + label_h - 1, x + tw, y + label_h + th], outline="#30363D", width=1)

    return sheet


def write_html_preview(
    img: Image.Image,
    snap: SystemSnapshot,
    pet: PetStatus,
    out_path: Path,
    *,
    theme: str = "iceblue",
) -> Path:
    """Write a standalone HTML page displaying the rendered preview cleanly."""
    buf = BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    w, h = img.size
    disp_w, disp_h = (w * 3, h * 3) if (w, h) == (SCREEN_W, SCREEN_H) else (w, h)
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Rainy75 V2 Monitor — {theme}</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #0b0d10; color: #d8dee9; display: grid; place-items: center; min-height: 100vh; margin: 0; }}
  .wrap {{ text-align: center; padding: 20px; }}
  img.screen {{ width: {disp_w}px; height: {disp_h}px; max-width: 96vw; height: auto; image-rendering: pixelated; display: block; border-radius: 6px; }}
  p {{ color: #8b949e; font-size: 13px; margin: 12px 0 0; }}
</style>
</head>
<body>
  <div class="wrap">
    <img class="screen" src="data:image/png;base64,{b64}" alt="{theme} preview">
    <p>{theme} · source: <b>{snap.source}</b> · mood: <b>{pet.mood}</b> · caps: <b>{snap.caps_lock}</b></p>
  </div>
</body>
</html>
"""
    out_path.write_text(html, encoding="utf-8")
    return out_path
