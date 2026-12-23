"""Maps hardware metrics to reactive pixel-pet moods and color palettes."""

from __future__ import annotations

from dataclasses import dataclass

from .snapshot import SystemSnapshot


@dataclass(frozen=True)
class ThemePalette:
    bg: str
    card: str
    border: str
    ink: str
    muted: str
    accent: str
    accent_soft: str
    bar_bg: str


@dataclass(frozen=True)
class PetStatus:
    mood: str  # "idle" | "focus" | "busy" | "hot"
    label: str
    reason: str
    palette: ThemePalette


PALETTES: dict[str, ThemePalette] = {
    "idle": ThemePalette(
        bg="#101820",
        card="#17232F",
        border="#2B4257",
        ink="#E6F4FF",
        muted="#84A3BD",
        accent="#5CE1E6",
        accent_soft="#264D5E",
        bar_bg="#1F3142",
    ),
    "focus": ThemePalette(
        bg="#101E1A",
        card="#172B24",
        border="#2C5244",
        ink="#E7FFF4",
        muted="#80B39E",
        accent="#52E59B",
        accent_soft="#214A38",
        bar_bg="#1E392E",
    ),
    "busy": ThemePalette(
        bg="#1F1810",
        card="#2D2216",
        border="#5B4226",
        ink="#FFF4E0",
        muted="#C9A272",
        accent="#FFB020",
        accent_soft="#543814",
        bar_bg="#3A2B1B",
    ),
    "hot": ThemePalette(
        bg="#221114",
        card="#31171D",
        border="#692B38",
        ink="#FFE8EC",
        muted="#C98A96",
        accent="#FF4D6D",
        accent_soft="#5E1D2B",
        bar_bg="#401E26",
    ),
}

MOOD_LABELS: dict[str, str] = {
    "idle": "CHILL",
    "focus": "WORK",
    "busy": "GRIND",
    "hot": "HOT!",
}

_MOOD_RANK = {"idle": 0, "focus": 1, "busy": 2, "hot": 3}


def evaluate_pet_mood(
    snap: SystemSnapshot,
    *,
    previous_mood: str | None = None,
    hysteresis: float = 4.0,
) -> PetStatus:
    """Choose a pet mood from CPU/GPU load and temperature with simple hysteresis."""
    cpu = snap.cpu_pct or 0.0
    gpu = snap.gpu_pct or 0.0
    peak_load = max(cpu, gpu)
    temps = [t for t in (snap.cpu_temp_c, snap.gpu_temp_c) if t is not None]
    peak_temp = max(temps) if temps else None
    powers = [p for p in (snap.cpu_power_w, snap.gpu_power_w) if p is not None]
    total_power = sum(powers) if powers else None

    if peak_temp is not None and peak_temp >= 85:
        mood, reason = "hot", f"Temp {peak_temp:.0f}C"
    elif peak_load >= 88:
        mood, reason = "hot", f"Load {peak_load:.0f}%"
    elif peak_temp is not None and peak_temp >= 72:
        mood, reason = "busy", f"Temp {peak_temp:.0f}C"
    elif peak_load >= 55:
        mood, reason = "busy", f"Load {peak_load:.0f}%"
    elif total_power is not None and total_power >= 120:
        mood, reason = "busy", f"Power {total_power:.0f}W"
    elif peak_load >= 20:
        mood, reason = "focus", f"Load {peak_load:.0f}%"
    else:
        mood, reason = "idle", f"Load {peak_load:.0f}%"

    # Prevent rapid flickering on threshold edges when cooling down.
    if previous_mood in _MOOD_RANK and _MOOD_RANK[mood] < _MOOD_RANK[previous_mood]:
        if previous_mood == "hot":
            stay_hot = (peak_temp is not None and peak_temp >= 85 - hysteresis) or (
                peak_load >= 88 - hysteresis
            )
            if stay_hot:
                mood, reason = "hot", f"{reason} (hold)"
        elif previous_mood == "busy":
            stay_busy = (peak_temp is not None and peak_temp >= 72 - hysteresis) or (
                peak_load >= 55 - hysteresis
            )
            if stay_busy:
                mood, reason = "busy", f"{reason} (hold)"
        elif previous_mood == "focus":
            if peak_load >= 20 - hysteresis:
                mood, reason = "focus", f"{reason} (hold)"

    return PetStatus(
        mood=mood,
        label=MOOD_LABELS[mood],
        reason=reason,
        palette=PALETTES[mood],
    )
