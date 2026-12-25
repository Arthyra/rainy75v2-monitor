"""Provisional simulation-only V3 host: independent monitor page + DMA status.

No HID import, discovery, physical backend, CLI, or device I/O. Extends the
tested V2 *simulation-only* lease logic without changing the V2 module. The
new exact 4D54 capability never accepts V2/4D53. Visibility status is firmware
DMA completion evidence for a sequence, not proof of illuminated LCD pixels.
"""
from __future__ import annotations

from dataclasses import dataclass
import secrets

from .monitor_transport import (
    MAIN_089_SHA256, MonitorTransportError, SimulatedDevice, SimulatedReportIO,
)
from .monitor_transport_v2_mock import (
    SimulatedNativeMonitorV2, CAP_STATUS, ARMED_ACK, DISARMED, BUSY, FORMAT,
    build_enter_frame,
)
from .protocol import build_be1a
from .telemetry import CANDIDATE_OP, OfflineTelemetrySession

CAP_V3 = 0x4D54
VISIBILITY_ID = 5
NO_FRAME, RENDERING, DMA_COMPLETE, UNARMED = 0xe0, 0xe1, 0xe2, 0xe3
# Exact final off-device ARM model provenance, never installed firmware proof.
V3_MODEL_SHA256 = "b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094"
V3_FIXTURE = "independent-native-preserving-monitor-v3-mock"


@dataclass(frozen=True)
class V3SimulationPermit:
    device: SimulatedDevice
    candidate_sha256: str
    authorized: bool = False
    fixture: str = V3_FIXTURE
    main_sha256: str = MAIN_089_SHA256
    allow_legacy_089_checksum: bool = False

    def permits(self, actual: SimulatedDevice) -> bool:
        return (
            self.authorized is True and self.fixture == V3_FIXTURE
            and self.candidate_sha256 == V3_MODEL_SHA256
            and self.main_sha256 == MAIN_089_SHA256
            and type(actual) is SimulatedDevice
            and self.device == actual and actual.supported()
        )


@dataclass(frozen=True)
class FrameVisibility:
    """One V3 ID5 reply; optical visibility is never asserted."""
    status: int
    sequence: int | None

    @property
    def dma_complete(self) -> bool:
        return self.status == DMA_COMPLETE

    def confirms_dma_for(self, sequence: int) -> bool:
        return self.dma_complete and self.sequence == sequence


class SimulatedNativeMonitorV3(SimulatedNativeMonitorV2):
    """Mock-only V3 page lease, explicit ENTER/EXIT and separate DMA readback."""

    @staticmethod
    def _valid(io, permit):
        return (type(io) is SimulatedReportIO and type(permit) is V3SimulationPermit
                and permit.permits(io.device))

    def _disarm(self):
        super()._disarm()
        self._last_processed_sequence = None

    def send_snapshot(self, snapshot):
        sequence = super().send_snapshot(snapshot)
        self._last_processed_sequence = sequence
        return sequence

    def connect(self):
        """Negotiate exact A7/4D54 without arming or sending telemetry."""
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
            if reply.value != CAP_V3:
                raise MonitorTransportError("incompatible capability (requires A7/4D54)")
            self._capability = True
        except Exception as exc:
            self._capability = False
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("V3 capability negotiation failed") from exc
        finally:
            self._lock.release()

    def enter_monitor(self):
        """Explicitly arm a new nonzero session: ACK is not a completed image."""
        self._enter_lock()
        attempted = False
        try:
            if not self._capability:
                raise MonitorTransportError("explicit V3 capability negotiation required")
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
                (a.status == ARMED_ACK and a.value == CAP_V3)
                or a.status in (DISARMED, BUSY, FORMAT)))
            if reply.status != ARMED_ACK:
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

    def read_visibility(self) -> FrameVisibility:
        """Read ID5 E0/E1/E2/E3 separately from ID3 telemetry processing.

        This does not extend the lease TTL, re-arm, send telemetry, or claim
        optical visibility. An unarmed response locally disarms. A frame from
        an unknown lease is rejected rather than claimed as ours.
        """
        self._enter_lock()
        attempted = False
        try:
            if not self._capability:
                raise MonitorTransportError("explicit V3 capability negotiation required")
            deadline = self._clock() + self._timeout
            attempted = True
            self._send(build_be1a(CANDIDATE_OP, VISIBILITY_ID), deadline)
            reply = self._poll(deadline, lambda a: a.status in (
                NO_FRAME, RENDERING, DMA_COMPLETE, UNARMED))
            if reply.status in (NO_FRAME, UNARMED) and reply.value != 0:
                raise MonitorTransportError("invalid V3 visibility value")
            if reply.status == UNARMED:
                self._disarm()
                return FrameVisibility(UNARMED, None)
            if not self.armed:
                raise MonitorTransportError("visibility response not attributable to active local lease")
            return FrameVisibility(reply.status, None if reply.status == NO_FRAME else reply.value)
        except Exception as exc:
            if attempted:
                self._uncertain()
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("visibility status uncertain") from exc
        finally:
            self._lock.release()

    def wait_for_frame(self, sequence: int, *, max_checks=10, interval=0.10) -> FrameVisibility | None:
        """Bounded explicit read-only polling, exact-sequence DMA evidence only.

        A valid E0/E1 or E2 for a different frame is NOT confirmation. Returns
        None after bounded checks without proof; unarmed stops immediately.
        Never replays telemetry, enters, exits, or changes screen state.
        """
        if type(sequence) is not int or not 0 <= sequence <= 65535:
            raise ValueError("invalid expected sequence")
        if type(max_checks) is not int or not 1 <= max_checks <= 100:
            raise ValueError("bounded checks required")
        if type(interval) not in (int,float) or not .03 <= interval <= 1:
            raise ValueError("bounded polling interval required")
        if not self.armed:
            raise MonitorTransportError("explicit active V3 lease required")
        if sequence != getattr(self, "_last_processed_sequence", None):
            raise MonitorTransportError("no latest processed snapshot matching expected sequence")
        for i in range(max_checks):
            status = self.read_visibility()
            if status.status == UNARMED:
                raise MonitorTransportError("native page disarmed session; explicit new ENTER required")
            if status.confirms_dma_for(sequence):
                return status
            if i+1 < max_checks:
                self._sleep(interval)
        return None
