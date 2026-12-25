"""Fail-closed, one-session continuity checks. No device access or auto-retry."""
from __future__ import annotations

import math
import os
import time

from .monitor_transport import MonitorTransportError

# Firmware lease expires after 15s. Stop earlier; never catch up missed samples.
MAX_CONTINUITY_GAP = 12.0
MAX_CLOCK_DIVERGENCE = 3.0
MAX_SUSPEND_BIAS_CHANGE = .25


class SessionInterrupted(MonitorTransportError):
    """This session cannot safely continue. Close; explicit fresh start only."""


def windows_suspend_bias_reader():
    """Return elapsed suspended time (relative deltas only), or None off Windows.

    Microsoft documents GetTickCount64 including sleep/hibernation, whereas
    QueryUnbiasedInterruptTime excludes them. Read-only clock APIs, no service.
    """
    if os.name != "nt":
        return None
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL("kernel32", use_last_error=True)
    ticks = k.GetTickCount64
    ticks.argtypes=[]; ticks.restype=c.c_ulonglong
    unbiased = k.QueryUnbiasedInterruptTime
    unbiased.argtypes=[c.POINTER(c.c_ulonglong)]; unbiased.restype=w.BOOL
    def read():
        a=c.c_ulonglong()
        if not unbiased(c.byref(a)):
            raise OSError("Windows unbiased interrupt time unavailable")
        return ticks()/1000.0 - a.value/10_000_000.0
    return read


class ContinuityGuard:
    """Latch a stale/suspend/clock interruption; never reset on this lease.

    Intended to be called only by the one transport owner. Delay detection is
    conservative; a large scheduler stall or wall-clock adjustment also stops.
    """
    def __init__(self, *, clock=None, wall=None, suspend_bias=None):
        self.clock=clock or time.monotonic
        self.wall=wall or time.time
        self.suspend_bias=suspend_bias
        self.reason=None
        self.last=self._read()
        self.initial_suspend_bias=self.last[2]

    def _read(self):
        try:
            values=(self.clock(),self.wall(),self.suspend_bias() if self.suspend_bias else None)
            if not all(math.isfinite(v) for v in values[:2]) or (values[2] is not None and not math.isfinite(values[2])):
                raise ValueError("nonfinite clock")
            return values
        except Exception as e:
            self.invalidate("continuity clock unavailable")
            raise SessionInterrupted(self.reason) from e

    def invalidate(self, reason):
        if self.reason is None:
            self.reason=reason

    def check(self):
        if self.reason is not None:
            raise SessionInterrupted(self.reason)
        current=self._read()
        dm=current[0]-self.last[0]
        dw=current[1]-self.last[1]
        ds=None if current[2] is None else current[2]-self.initial_suspend_bias
        if ds is not None and abs(ds)>MAX_SUSPEND_BIAS_CHANGE:
            self.invalidate("Windows sleep/resume detected; explicit new session required")
        elif dm<0 or dw<0 or abs(dm-dw)>MAX_CLOCK_DIVERGENCE:
            self.invalidate("clock discontinuity; explicit new session required")
        elif max(dm,dw)>=MAX_CONTINUITY_GAP:
            self.invalidate("monitor cadence interrupted; explicit new session required")
        if self.reason is not None:
            raise SessionInterrupted(self.reason)
        self.last=current
