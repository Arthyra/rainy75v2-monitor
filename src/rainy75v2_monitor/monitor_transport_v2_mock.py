"""Simulation-only host for native-preserving OP31 capability 0x4D53.

No physical backend, HID import, enumeration or CLI registration. The original
0x4D52 transport is unchanged. An ENTER ACK proves only that a session was
armed/pending; it is not evidence that the monitor became visible or that
native-screen restoration has completed.
"""
from __future__ import annotations

import math
import secrets
import struct
import threading
import time
from dataclasses import dataclass

from .monitor_transport import (
    E4_QUERY, MAIN_089_SHA256, MonitorTransportError, SimulatedDevice,
    SimulatedReportIO, STALE_SECONDS, strict_monitor_ack,
)
from .protocol import REPORT_SIZE, build_be1a
from .snapshot import SystemSnapshot
from .telemetry import CANDIDATE_OP, OfflineTelemetrySession, build_offline_envelope

CAP_STATUS = 0xA7
CAP_V2 = 0x4D53
ARMED_ACK = 0xA8
DISARMED = 0x04
QUEUED = 0
BUSY = 2
FORMAT = 3
PROCESSED_OK = 0xD0
ENTER_ID = 4
EXIT_ID = 2
STATUS_ID = 3
# Exact offline-model provenance; NEVER proof of installed firmware.
V2_MODEL_SHA256 = "38288aeb3a02d3d3f6cbce7a37919b076472bbc4a88ba3f7d9d2281bc8dc55e7"
V2_FIXTURE = "native-preserving-monitor-v2-mock"


@dataclass(frozen=True)
class V2SimulationPermit:
    device: SimulatedDevice
    candidate_sha256: str  # Required exact model fixture SHA, not physical evidence.
    authorized: bool = False
    fixture: str = V2_FIXTURE
    main_sha256: str = MAIN_089_SHA256
    allow_legacy_089_checksum: bool = False

    def permits(self, actual: SimulatedDevice) -> bool:
        return (
            self.authorized is True and self.fixture == V2_FIXTURE
            and self.main_sha256 == MAIN_089_SHA256
            and self.candidate_sha256 == V2_MODEL_SHA256
            and type(actual) is SimulatedDevice
            and actual == self.device and actual.supported()
        )


def build_enter_frame(session: int) -> bytes:
    if type(session) is not int or not 1 <= session <= 0xffffffff:
        raise ValueError("nonzero LE u32 session nonce required")
    return build_be1a(CANDIDATE_OP, ENTER_ID, struct.pack("<I", session))


class SimulatedNativeMonitorV2:
    """Explicit mock-only page lease.

    connect() probes only. enter_monitor() is the separate arming action.
    send_snapshot() never negotiates or rearms, and neither ENTER, telemetry
    nor EXIT are replayed. Acknowledgement of telemetry means processing only,
    not visibility, since firmware may still await a native wallpaper frame.
    """

    def __init__(self, io: SimulatedReportIO, permit: V2SimulationPermit, *,
                 clock=time.monotonic, sleep=time.sleep, timeout_seconds=1.5,
                 attempts=5):
        if not self._valid(io, permit):
            raise MonitorTransportError("V2 mock permit/descriptor required")
        if not math.isfinite(timeout_seconds) or not 0.1 <= timeout_seconds <= 5:
            raise ValueError("bounded timeout required")
        if type(attempts) is not int or not 1 <= attempts <= 10:
            raise ValueError("bounded attempts required")
        self._io, self._permit = io, permit
        self._clock, self._sleep = clock, sleep
        self._timeout, self._attempts = timeout_seconds, attempts
        self._capability = False
        self._lease: OfflineTelemetrySession | None = None
        self._last_success: float | None = None
        self._last_sample_ms: int | None = None
        self._retry_after = -math.inf
        self._lock = threading.Lock()

    @staticmethod
    def _valid(io, permit):
        return (type(io) is SimulatedReportIO and type(permit) is V2SimulationPermit
                and permit.permits(io.device))

    @property
    def connected(self) -> bool:
        """Only capability negotiation; never synonymous with armed."""
        return self._capability

    @property
    def armed(self) -> bool:
        """Local lease only; no claim about the visible native page."""
        return (
            self._capability and self._lease is not None
            and self._last_success is not None
            and self._clock() - self._last_success < STALE_SECONDS
        )

    def _disarm(self):
        self._lease = None
        self._last_success = self._last_sample_ms = None

    def _uncertain(self):
        self._disarm()
        self._capability = False
        self._retry_after = max(self._retry_after, self._clock() + STALE_SECONDS)

    def _enter_lock(self):
        if not self._lock.acquire(blocking=False):
            raise MonitorTransportError("another mock operation in progress")
        if not self._valid(self._io, self._permit):
            self._lock.release()
            raise MonitorTransportError("mock descriptor/permit changed")

    def _budget_ms(self, deadline):
        remaining = deadline - self._clock()
        if remaining <= 0:
            raise MonitorTransportError("operation deadline expired")
        return max(1, min(250, int(remaining * 1000)))

    def _send(self, frame, deadline):
        if len(frame) != REPORT_SIZE:
            raise MonitorTransportError("invalid normalized frame length")
        count = self._io.write_report(frame, self._budget_ms(deadline))
        if type(count) is not int or count != REPORT_SIZE:
            raise MonitorTransportError("partial mock write; outcome uncertain")
        self._budget_ms(deadline)

    def _pause(self, deadline):
        self._budget_ms(deadline)
        self._sleep(min(0.03, max(0, deadline-self._clock())))

    def _ack(self, deadline):
        self._send(E4_QUERY, deadline)
        raw = self._io.read_report(self._budget_ms(deadline))
        self._budget_ms(deadline)
        return strict_monitor_ack(raw, allow_legacy_089_checksum=self._permit.allow_legacy_089_checksum)

    def _poll(self, deadline, predicate):
        for _ in range(self._attempts):
            reply = self._ack(deadline)
            if reply is not None and predicate(reply):
                return reply
            self._pause(deadline)
        raise MonitorTransportError("no matching checksum-valid ACK; no command replay")

    def connect(self):
        """Only explicit capability negotiation: no ID4 or ID1."""
        self._enter_lock()
        try:
            if self._capability:
                return
            if self._clock() < self._retry_after:
                raise MonitorTransportError("device stale window has not elapsed")
            self._disarm()
            deadline = self._clock() + self._timeout
            self._send(build_be1a(CANDIDATE_OP, 0), deadline)
            reply = self._poll(deadline, lambda a: a.status == CAP_STATUS)
            if reply.value != CAP_V2:
                raise MonitorTransportError("incompatible capability (requires A7/4D53)")
            self._capability = True
        except Exception as exc:
            self._capability = False
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("capability negotiation failed") from exc
        finally:
            self._lock.release()

    def enter_monitor(self):
        """Explicitly request a new nonzero session; never automatic."""
        self._enter_lock()
        attempted = False
        try:
            if not self._capability:
                raise MonitorTransportError("explicit V2 capability negotiation required")
            if self.armed:
                raise MonitorTransportError("already locally armed; explicit exit first")
            self._disarm()
            if self._clock() < self._retry_after:
                raise MonitorTransportError("device stale window has not elapsed")
            session = OfflineTelemetrySession.create()
            session.sequence = secrets.randbelow(65536)
            deadline = self._clock() + self._timeout
            attempted = True
            self._send(build_enter_frame(session.session), deadline)
            reply = self._poll(deadline, lambda a: (
                (a.status == ARMED_ACK and a.value == CAP_V2)
                or a.status in (DISARMED, BUSY, FORMAT)))
            if reply.status != ARMED_ACK:
                # A BUSY/04/FORMAT refusal is not authority: remain disarmed.
                attempted = False
                raise MonitorTransportError(f"ENTER refused (status {reply.status})")
            self._lease = session
            self._last_success = self._clock()
            return session.session
        except Exception as exc:
            if attempted:
                self._uncertain()
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("ENTER outcome uncertain") from exc
        finally:
            self._lock.release()

    def send_snapshot(self, snapshot: SystemSnapshot) -> int:
        self._enter_lock()
        attempted = False
        explicit_disarm = False
        try:
            if not self.armed or self._lease is None:
                self._disarm()
                raise MonitorTransportError("explicit ENTER required; no telemetry sent")
            sample_ms = int(self._clock() * 1000) & 0xffffffff
            if self._last_sample_ms is not None:
                delta = (sample_ms - self._last_sample_ms) & 0xffffffff
                if not 0 < delta < 0x80000000:
                    raise MonitorTransportError("monotonic sample clock did not advance")
            seq = self._lease.sequence
            frame = build_offline_envelope(self._lease.next_body(snapshot, sample_ms=sample_ms))
            deadline = self._clock() + self._timeout
            attempted = True
            self._send(frame, deadline)
            reply = self._poll(deadline, lambda a: (
                a.value == seq and a.status in (QUEUED, BUSY, FORMAT, DISARMED)))
            if reply.status == DISARMED:
                explicit_disarm = True
                raise MonitorTransportError("native page disarmed telemetry; explicit ENTER required")
            if reply.status != QUEUED:
                raise MonitorTransportError(f"snapshot not queued (status {reply.status})")
            for _ in range(self._attempts):
                self._send(build_be1a(CANDIDATE_OP, STATUS_ID), deadline)
                reply = self._ack(deadline)
                if reply is not None:
                    if reply.status == DISARMED and reply.value == 0:
                        explicit_disarm = True
                        raise MonitorTransportError("native page disarmed session; explicit ENTER required")
                    if reply.value == seq and 0xd0 <= reply.status <= 0xd7:
                        if reply.status != PROCESSED_OK:
                            raise MonitorTransportError(f"GUI rejected snapshot ({reply.status:02x})")
                        self._last_success = self._clock()
                        self._last_sample_ms = sample_ms
                        return seq
                self._pause(deadline)
            raise MonitorTransportError("GUI processing timed out")
        except Exception as exc:
            if explicit_disarm:
                self._disarm()
            elif attempted:
                self._uncertain()
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("snapshot outcome uncertain") from exc
        finally:
            self._lock.release()

    def exit_monitor(self):
        """Explicit EXIT once; success is ACK, not proof of a restored frame."""
        self._enter_lock()
        attempted = False
        try:
            if not self._capability or self._lease is None:
                raise MonitorTransportError("no known local lease to exit")
            deadline = self._clock() + self._timeout
            attempted = True
            self._send(build_be1a(CANDIDATE_OP, EXIT_ID), deadline)
            self._poll(deadline, lambda a: a.status == 1 and a.value == EXIT_ID)
            self._disarm()
        except Exception as exc:
            if attempted:
                self._uncertain()
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("EXIT outcome uncertain") from exc
        finally:
            self._lock.release()

    def disconnect(self):
        """Local only. Never an automatic native-screen report."""
        self._enter_lock()
        try:
            if self._lease is not None:
                self._uncertain()
            else:
                self._capability = False
                self._disarm()
        finally:
            self._lock.release()
