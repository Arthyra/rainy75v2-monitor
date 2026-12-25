"""Shared serial handshake and simulation-only public host transport.

No HID import, enumeration, backend factory, device opening or CLI hook.
This code cannot authorize a physical test. Real report I/O requires a
separate reviewed adapter and verified hardware/capacity/firmware evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import secrets
import threading
import time
from typing import Callable, Protocol

from .protocol import E4Ack, PID, REPORT_SIZE, USAGE, USAGE_PAGE, VID, build_be1a, parse_e4_ack
from .snapshot import SystemSnapshot
from .telemetry import CANDIDATE_OP, OfflineTelemetrySession, build_offline_capability_probe, build_offline_envelope

MODEL_SHA256 = "ec36c31f55892075c8ac483ddc5f674c6197ed2742d47a5632c12f7b21f38f45"
MAIN_089_SHA256 = "15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05"
E4_QUERY = bytes.fromhex("bee40a840400003402ed").ljust(REPORT_SIZE, b"\x00")
CAP_STATUS, CAP_VALUE = 0xA7, 0x4D52
QUEUED, BUSY, FORMAT = 0, 2, 3
PROCESSED_OK, STATUS_ID = 0xD0, 3
STALE_SECONDS = 15.0


class MonitorTransportError(RuntimeError):
    """Any ambiguous command outcome fails closed."""


@dataclass(frozen=True)
class SimulatedDevice:
    """Descriptor and exact path fixture; never read from physical hardware."""
    path: str
    vid: int
    pid: int
    usage_page: int
    usage: int
    interface_number: int
    input_report_bytes: int
    output_report_bytes: int

    def supported(self) -> bool:
        return (
            isinstance(self.path, str) and self.path.startswith("mock://")
            and len(self.path) > len("mock://")
            and (self.vid, self.pid, self.usage_page, self.usage,
                 self.interface_number, self.input_report_bytes, self.output_report_bytes)
            == (VID, PID, USAGE_PAGE, USAGE, 2, REPORT_SIZE+1, REPORT_SIZE+1)
        )


@dataclass(frozen=True)
class SimulationPermit:
    """Explicit simulation evidence; not proof of any physical installed code."""
    device: SimulatedDevice
    candidate_sha256: str
    main_sha256: str
    authorized: bool = False
    verified_candidate: bool = False
    allow_legacy_089_checksum: bool = False

    def permits(self, actual: SimulatedDevice) -> bool:
        return (
            self.authorized is True and self.verified_candidate is True
            and self.device == actual and actual.supported()
            and self.candidate_sha256 == MODEL_SHA256
            and self.main_sha256 == MAIN_089_SHA256
        )


class FutureReportBoundary(Protocol):
    """Specification only; separately gated adapter is not exposed by CLI.

    Normalized output is 256 payload bytes with no report ID. Future Windows
    adapter adds exactly one zero report ID for an unnumbered 257B report,
    checks full write count, and must serialize reads/writes with real timeouts.
    """
    def write_report(self, frame: bytes, timeout_ms: int) -> int: ...
    def read_report(self, timeout_ms: int) -> bytes | None: ...


@dataclass(frozen=True)
class SimulatedReportIO:
    """Mock callback bus; only this exact class and mock:// path are accepted."""
    device: SimulatedDevice
    write_report: Callable[[bytes, int], int]
    read_report: Callable[[int], bytes | None]


def strict_monitor_ack(raw: bytes | None, *, allow_legacy_089_checksum: bool = False) -> E4Ack | None:
    """Validate full E4 shape including padding, subcommand and checksum."""
    if not isinstance(raw, bytes):
        return None
    if len(raw) == REPORT_SIZE+1 and raw[0] == 0:
        raw = raw[1:]
    if len(raw) == REPORT_SIZE:
        if any(raw[14:]):
            return None
        raw = raw[:14]
    if len(raw) != 14:
        return None
    ack = parse_e4_ack(raw)
    if ack is None or ack.sub != 0x0D:
        return None
    if not ack.checksum_valid and not (
        allow_legacy_089_checksum is True and ack.legacy_fixed_checksum
    ):
        return None
    return ack


class _SerialMonitorTransport:
    """Private common serial candidate protocol; base permit policy refuses all.

    ID1 is never retried. Unexpected results/timeout after an ID1 attempt
    require a new capability proof after a full device stale window.
    """
    def __init__(self, io: SimulatedReportIO, permit: SimulationPermit, *,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep,
                 timeout_seconds: float = 1.5, attempts: int = 5):
        if not self._permit_current(io, permit):
            raise MonitorTransportError("candidate/interface evidence or authorization missing; no probe")
        if not math.isfinite(timeout_seconds) or not .1 <= timeout_seconds <= 5.0:
            raise ValueError("bounded timeout required (0.1..5s)")
        if type(attempts) is not int or not 1 <= attempts <= 10:
            raise ValueError("attempts out of range")
        self._io, self._permit = io, permit
        self._clock, self._sleep = clock, sleep
        self._timeout, self._attempts = timeout_seconds, attempts
        self._session: OfflineTelemetrySession | None = None
        self._last_sample_ms: int | None = None
        self._last_success: float | None = None
        self._reconnect_after = -math.inf
        self._lock = threading.Lock()

    def _permit_current(self, io, permit) -> bool:
        # The shared implementation has no usable default permit policy.
        return False

    @property
    def connected(self) -> bool:
        return (self._session is not None and self._last_success is not None
                and self._clock()-self._last_success < STALE_SECONDS)

    def _reset(self, *, uncertain: bool) -> None:
        self._session = None
        self._last_sample_ms = self._last_success = None
        if uncertain:
            self._reconnect_after = max(self._reconnect_after, self._clock()+STALE_SECONDS)

    def _enter(self) -> None:
        if not self._lock.acquire(blocking=False):
            raise MonitorTransportError("another operation in progress")
        if not self._permit_current(self._io, self._permit):
            self._lock.release()
            raise MonitorTransportError("permit or descriptor mismatch")

    def disconnect(self) -> None:
        """Local-only reset, never sends ID2/close to any device."""
        self._enter()
        try:
            self._reset(uncertain=self._session is not None)
        finally:
            self._lock.release()

    def _budget_ms(self, deadline: float) -> int:
        remaining = deadline-self._clock()
        if remaining <= 0:
            raise MonitorTransportError("operation deadline expired")
        return max(1, min(250, int(remaining*1000)))

    def _send(self, frame: bytes, deadline: float) -> None:
        if len(frame) != REPORT_SIZE:
            raise MonitorTransportError("invalid normalized output size")
        count = self._io.write_report(frame, self._budget_ms(deadline))
        if type(count) is not int or count != REPORT_SIZE:
            raise MonitorTransportError("partial mock write; delivery uncertain")
        self._budget_ms(deadline)

    def _pause(self, deadline: float) -> None:
        self._budget_ms(deadline)
        self._sleep(min(.03, deadline-self._clock()))

    def _report_ack(self, deadline: float) -> E4Ack | None:
        self._send(E4_QUERY, deadline)
        raw = self._io.read_report(self._budget_ms(deadline))
        self._budget_ms(deadline)
        return strict_monitor_ack(raw, allow_legacy_089_checksum=self._permit.allow_legacy_089_checksum)

    def _poll_ack(self, deadline: float, predicate: Callable[[E4Ack],bool]) -> E4Ack:
        # Serial query/read only. No re-sending capability or ID1.
        for _ in range(self._attempts):
            ack = self._report_ack(deadline)
            if ack is not None and predicate(ack):
                return ack
            self._pause(deadline)
        raise MonitorTransportError("no matching/checksum-valid ACK; no command replay")

    def connect(self) -> None:
        """Synthetic ID0 once, followed by exact A7/4D52/read verification."""
        self._enter()
        try:
            if self.connected:
                return
            if self._clock() < self._reconnect_after:
                raise MonitorTransportError("device stale window has not elapsed")
            self._reset(uncertain=False)
            deadline = self._clock()+self._timeout
            self._send(build_offline_capability_probe(), deadline)
            self._poll_ack(deadline, lambda a: a.status == CAP_STATUS and a.value == CAP_VALUE)
            self._session = OfflineTelemetrySession.create()
            self._session.sequence = secrets.randbelow(65536)
            self._last_success = self._clock()
        except Exception as exc:
            self._reset(uncertain=False)
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("capability negotiation failed") from exc
        finally:
            self._lock.release()

    def send_snapshot(self, snapshot: SystemSnapshot) -> int:
        """ID1 once; require QUEUED with same seq, then GUI-processed D0."""
        self._enter()
        mutation_attempted = False
        try:
            if not self.connected or self._session is None:
                self._reset(uncertain=False)
                raise MonitorTransportError("fresh capability negotiation required")
            sample_ms = int(self._clock()*1000)&0xffffffff
            if self._last_sample_ms is not None:
                delta = (sample_ms-self._last_sample_ms)&0xffffffff
                if not 0 < delta < 0x80000000:
                    raise MonitorTransportError("monotonic sample clock did not advance")
            seq = self._session.sequence
            body = self._session.next_body(snapshot, sample_ms=sample_ms)
            frame = build_offline_envelope(body)
            deadline = self._clock()+self._timeout
            mutation_attempted = True
            self._send(frame,deadline)
            initial=self._poll_ack(deadline,lambda a: a.value == seq and a.status in (QUEUED,BUSY,FORMAT))
            if initial.status != QUEUED:
                raise MonitorTransportError(f"snapshot not queued (status {initial.status})")
            for _ in range(self._attempts):
                # ID3 is read-only status. A previous QUEUED, stale sequence,
                # lost report or BUSY cannot be interpreted as acceptance.
                self._send(build_be1a(CANDIDATE_OP, STATUS_ID),deadline)
                reply=self._report_ack(deadline)
                if reply is not None and reply.value == seq and 0xd0 <= reply.status <= 0xd7:
                    if reply.status != PROCESSED_OK:
                        raise MonitorTransportError(f"GUI rejected snapshot (0x{reply.status:02x})")
                    self._last_success=self._clock()
                    self._last_sample_ms=sample_ms
                    return seq
                self._pause(deadline)
            raise MonitorTransportError("GUI processing timed out")
        except Exception as exc:
            if mutation_attempted:
                self._reset(uncertain=True)
            if isinstance(exc,MonitorTransportError):
                raise
            raise MonitorTransportError("snapshot delivery uncertain") from exc
        finally:
            self._lock.release()


class SimulatedMonitorTransport(_SerialMonitorTransport):
    """The only public transport accepting simulation evidence and mock:// I/O."""

    def _permit_current(self, io, permit) -> bool:
        return (
            type(io) is SimulatedReportIO and type(permit) is SimulationPermit
            and permit.permits(io.device)
        )
