"""A small per-session window of measured utilization, in monotonic seconds."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import time

from .snapshot import SystemSnapshot


@dataclass(frozen=True)
class UsageSample:
    at: float
    cpu: float | None
    gpu: float | None


class UsageHistory:
    seconds = 60.0

    def __init__(self, *, max_gap: float = 6.0) -> None:
        self.max_gap = max_gap
        self._samples: deque[UsageSample] = deque(maxlen=512)

    def add(self, snap: SystemSnapshot, *, at: float | None = None) -> None:
        at = time.monotonic() if at is None else at
        if not math.isfinite(at) or (self._samples and at < self._samples[-1].at):
            raise ValueError("history timestamps must be finite and nondecreasing")
        while self._samples and self._samples[0].at < at - self.seconds:
            self._samples.popleft()
        if self._samples and self._samples[-1].at == at:
            self._samples.pop()
        self._samples.append(UsageSample(at, snap.cpu_pct, snap.gpu_pct))

    def segments(self, metric: str) -> list[list[tuple[float, float]]]:
        """Normalize time into [0, 1]; never connect missing values or large gaps."""
        if metric not in ("cpu", "gpu"):
            raise ValueError(metric)
        if not self._samples:
            return []
        end = self._samples[-1].at
        lines: list[list[tuple[float, float]]] = []
        line: list[tuple[float, float]] = []
        last = None
        for sample in self._samples:
            value = getattr(sample, metric)
            if last is not None and sample.at - last > self.max_gap:
                line = []
            last = sample.at
            if value is None or not math.isfinite(value) or not 0 <= value <= 100:
                line = []
                continue
            if not line:
                line = []
                lines.append(line)
            line.append((1 - (end - sample.at) / self.seconds, value))
        return lines
