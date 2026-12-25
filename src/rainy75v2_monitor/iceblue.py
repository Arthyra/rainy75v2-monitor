"""Ice-blue dashboard: supersampled geometry and native-size Quicksand type."""
from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from io import BytesIO
import math

from PIL import Image, ImageDraw, ImageFont

from .history import UsageHistory
from .snapshot import SystemSnapshot

W, H, S = 320, 172, 4
BG, FG, ICE, TRACE = "#0e1d29", "#e6f2fa", "#a6dce9", "#7fc7db"
MUT, LABEL, TRACK, LINE = "#91afbf", "#7692a2", "#304956", "#304654"
HOT, FILL = "#f4b77a", "#183540"
NA = "—"


@lru_cache(maxsize=1)
def _font_bytes() -> bytes:
    return files(__package__).joinpath("fonts").joinpath("Quicksand-Variable.ttf").read_bytes()


@lru_cache(maxsize=48)
def _font(size: int, weight: int):
    font = ImageFont.truetype(BytesIO(_font_bytes()), size)
    font.set_variation_by_axes([weight])
    return font


def _valid(v):
    return v is not None and math.isfinite(v)


def _pct(v):
    return round(v) if _valid(v) and 0 <= v <= 100 else None


def _measure(v, suffix: str, precision: int = 0):
    return f"{v:.{precision}f}{suffix}" if _valid(v) else NA


def _rate(v):
    if not _valid(v) or v < 0:
        return NA
    for unit in ("B/s", "KB/s", "MB/s", "GB/s", "TB/s"):
        if v < 1024 or unit == "TB/s":
            return f"{v:.0f} {unit}" if v >= 10 or float(v).is_integer() else f"{v:.1f} {unit}"
        v /= 1024


def _pair(used, total, suffix, decimals):
    if not (_valid(used) and _valid(total) and 0 <= used <= total and total > 0):
        return NA
    used_text = "<0.1" if decimals and 0 < used < .05 else f"{used:.{decimals}f}"
    total_text = f"{total:.1f}".removesuffix(".0")
    return f"{used_text}/{total_text}{suffix}"


def _rect(coords):
    return tuple(round(n * S) for n in coords)


def _line(draw, points, color, width=1):
    draw.line([_rect(p) for p in points], fill=color, width=max(1, round(width*S)), joint="curve")


def _bezier(draw, start, segments):
    pts = [start]
    for p1, p2, p3 in segments:
        p0 = pts[-1]
        for i in range(1, 25):
            t = i / 24
            k = 1 - t
            pts.append(tuple(k**3*p0[j] + 3*k*k*t*p1[j] + 3*k*t*t*p2[j] + t**3*p3[j] for j in (0, 1)))
    draw.polygon([_rect(p) for p in pts], fill=ICE)


@lru_cache(maxsize=1)
def _background():
    geom = Image.new("RGB", (W*S, H*S), BG)
    d = ImageDraw.Draw(geom)
    _bezier(d, (13,17), [((7.9,17),(6.7,11.8),(11.4,9.8)),((11.7,7.2),(14.3,6.1),(17,7.2)),((20.1,3.4),(25.7,4.7),(26.2,9.2)),((31.7,10.7),(31.3,17.1),(26.7,17.6)),((23,17.7),(17,17.7),(13,17))])
    for x in (13,19,25):
        _bezier(d,(x+1.1,18.8), [((x+2.8,20.6),(x+2.4,23.3),(x+.2,23.7)),((x-2.1,24),(x-2.8,21.5),(x-1,20.1)),((x-.1,19.5),(x+.6,19.1),(x+1.1,18.8))])
    for y, width in ((27,.8),(139,.85)):
        _line(d, [(10,y),(310,y)], LINE, width)
    return geom


def render_iceblue(snap: SystemSnapshot, history: UsageHistory | None = None) -> Image.Image:
    geom = _background().copy()
    d = ImageDraw.Draw(geom)
    jobs = []

    def text(x, y, value, size, color=FG, weight=700, anchor="lt", limit=None):
        # Constrain by measured glyph width; preserve normal-size approved labels.
        f = _font(size, weight)
        while limit and f.getlength(value) > limit and size > 8:
            size -= 1
            f = _font(size, weight)
        if limit and f.getlength(value) > limit:
            value = NA
        jobs.append(((round(x), round(y)), value, f, color, anchor))

    mode = snap.kb_mode if snap.kb_mode in ("USB","2.4G","BT","BT1","BT2","BT3") else NA
    text(39,8,mode,10,MUT,limit=32)
    battery = _pct(snap.kb_battery_pct)
    d.rounded_rectangle(_rect((73,9,89,17)), radius=S, outline=MUT, width=S)
    d.rectangle(_rect((90,11.5,91,14.5)), fill=MUT)
    if battery:
        d.rectangle(_rect((75,11,75+12*battery/100,15)),fill=ICE)
    text(94,8,NA if battery is None else f"{battery}%",10)
    if snap.caps_lock:
        text(142,8,"CAPS",10,ICE)
    if snap.num_lock:
        text(177,8,"NUM",10,MUT,620)
    text(309,5,snap.timestamp[:5],17,anchor="rt",limit=70)

    if history is None:
        history = UsageHistory()
        history.add(snap)

    for x, title, pct, temp, watts, third in (
        (10, "CPU", snap.cpu_pct, snap.cpu_temp_c, snap.cpu_power_w,
         _measure(snap.cpu_freq_mhz / 1000 if _valid(snap.cpu_freq_mhz) else None, " GHz", 1)),
        (166, "GPU", snap.gpu_pct, snap.gpu_temp_c, snap.gpu_power_w,
         _pair(snap.gpu_vram_used_gb, snap.gpu_vram_total_gb, "G", 1)),
    ):
        cx, cy, r = x+33, 66, 32.5
        box = _rect((cx-r,cy-r,cx+r,cy+r))
        d.arc(box,135,405,fill=TRACK,width=round(5.1*S))
        val = _pct(pct)
        if val is not None and pct > 0 and val > 0:
            d.arc(box,135,135+270*pct/100,fill=ICE,width=round(5.1*S))
        text(cx,46,title,10,MUT,anchor="mt")
        if val is None:
            text(cx,59,NA,26,anchor="mt")
        else:
            size = 26
            v = str(val)
            suffix_w = _font(10,620).getlength("%")
            limit = 44 if val == 100 else 52  # lower-right % stays inside the curved stroke
            while _font(size,700).getlength(v)+2+suffix_w > limit:
                size -= 1
            nw = _font(size,700).getlength(v)
            left = cx - (nw + 2 + suffix_w)/2
            text(left,59,v,size)
            text(left+nw+2,72,"%",10,MUT,620)
        text(x+142,36,_measure(temp,"°C"),13,HOT if _valid(temp) and temp >= 85 else FG,anchor="rt",limit=70)
        text(x+142,57,_measure(watts," W"),13,anchor="rt",limit=70)
        if title == "GPU":
            text(x+70,81,"VRAM",8,LABEL,620)
        text(x+142,78,third,12 if title=="GPU" else 13,anchor="rt",limit=46 if title=="GPU" else 72)
        x0, x1, y0, y1 = x+1, x+143, 105, 132
        _line(d, [(x0,120),(x1,120)], "#203747", .6)
        _line(d, [(x0,y1),(x1,y1)], LINE, .7)
        for segment in history.segments(title.lower()):
            pts = [(x0+t*(x1-x0), y1-(y1-y0)*v/100) for t,v in segment]
            if len(pts) >= 2:
                d.polygon([_rect((pts[0][0],y1)), *[_rect(p) for p in pts], _rect((pts[-1][0],y1))], fill=FILL)
                _line(d,pts,TRACE,1.15)
            if len(pts) == 1 or segment[-1][0] == 1:
                px, py = pts[-1]
                d.ellipse(_rect((px-1.25,py-1.25,px+1.25,py+1.25)),fill=ICE)
        text(x+1,96,"60s",9,LABEL,620)

    ram = _pair(snap.ram_used_gb, snap.ram_total_gb, " GB", 0)
    for x, label, value, limit in (
        (10,"RAM",ram,105), (124,"DOWN",_rate(snap.net_down_bps),90), (222,"UP",_rate(snap.net_up_bps),90),
    ):
        text(x,143,label,10,LABEL,620)
        text(x,155,value,14,limit=limit)
    out = geom.resize((W,H),Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(out)
    for xy, value, font, color, anchor in jobs:
        draw.text(xy,value,fill=color,font=font,anchor=anchor)
    return out
