"""4D5A serialized host algorithm over cached E4 replies.

The same drain / one-E4-in-flight discipline as the validated V3 serial
module, plus the 4D5A read-only ID7 owner query. Stock 0.89 caches only the
latest (sub, status, value) ACK, so two consecutive owner replies cannot be
told apart: an owner value is trusted only after an ID5 visibility reply was
consumed first and status EF then appeared. Firmware remains the authority on
ownership; a native Fn/page change disarms its own lease and later ID1/ID3/ID5
replies report that. No HID import, device opening or CLI activation here.
"""
from collections import deque
from dataclasses import dataclass
from types import MethodType
import secrets

from .monitor_transport import (
    MAIN_089_SHA256, MonitorTransportError, SimulatedDevice, SimulatedReportIO,
)
from .monitor_transport_v2_mock import (
    ARMED_ACK, BUSY, CAP_STATUS, DISARMED, FORMAT, SimulatedNativeMonitorV2, build_enter_frame,
)
from . import monitor_transport_v3_serial as v3
from .monitor_transport_v3_mock import NO_FRAME, UNARMED, VISIBILITY_ID
from .monitor_transport_v4_mock import Owner, OWNER_ID, OWNER_STATUS
from .v45a_capacity import MODEL_SHA256 as V4_MODEL_SHA256
CAP_V4=0x4D5A
from .protocol import build_be1a
from .telemetry import OfflineTelemetrySession

FIXTURE = "independent-4d5a-owner-serial-mock"
OWNERS = tuple(Owner)


@dataclass(frozen=True)
class V45ASimulationPermit:
    device: SimulatedDevice
    candidate_sha256: str
    authorized: bool = False
    fixture: str = FIXTURE
    main_sha256: str = MAIN_089_SHA256
    allow_legacy_089_checksum: bool = False

    def permits(self, actual):
        return (self.authorized is True and self.fixture == FIXTURE
                and self.candidate_sha256 == V4_MODEL_SHA256
                and self.main_sha256 == MAIN_089_SHA256
                and type(actual) is SimulatedDevice and self.device == actual and actual.supported())


class SimulatedNativeMonitorV45A(SimulatedNativeMonitorV2):
    """Mock-only 4D5A lease; the serial functions are bound by the caller."""

    @staticmethod
    def _valid(io, permit):
        return (type(io) is SimulatedReportIO and type(permit) is V45ASimulationPermit
                and permit.permits(io.device))

    def _disarm(self):
        super()._disarm()
        self._last_processed_sequence = None


def bind(t):
    """Attach the 4D5A functions; the caller has already gated the object."""
    for fn in (connect, read_owner, enter_monitor, send_snapshot, wait_for_frame, exit_monitor):
        setattr(t, fn.__name__, MethodType(fn, t))
    t.read_visibility = MethodType(v3.read_visibility, t)
    t.protocol_traces = deque(maxlen=128)
    t.last_snapshot_trace = None
    t._last_confirmed_dma = None
    t.owner = None


def install_serial_polling(t):
    if (type(t) is not SimulatedNativeMonitorV45A or t.connected or t._lease is not None
            or not t._valid(t._io, t._permit)):
        raise MonitorTransportError("fresh exact simulated 4D5A transport required")
    bind(t)


def _owner_query(t, tr, start, deadline):
    """Fresh owner inside an operation; releases a lease the firmware dropped."""
    # Barrier: visibility always answers E0..E3, so a following EF must be new.
    v3._command(t, tr, start, deadline, VISIBILITY_ID)
    v3._wait_ack(t, tr, start, deadline, lambda a: NO_FRAME <= a.status <= UNARMED)
    v3._command(t, tr, start, deadline, OWNER_ID)
    a = v3._wait_ack(t, tr, start, deadline, lambda a: a.status == OWNER_STATUS)
    if a.value not in OWNERS:
        raise MonitorTransportError(f"invalid owner value {a.value:04x}")
    t.owner = Owner(a.value)
    if t.owner not in (Owner.MONITOR, Owner.TRANSITION) or not t.armed:
        t._disarm()
    return t.owner


def read_owner(self):
    """Read-only owner query. No lease change, no automatic entry or exit."""
    self._enter_lock()
    tr, start, d = v3._trace(self, "owner")
    try:
        owner = _owner_query(self, tr, start, d)
        v3._finish(self, tr, start, f"owner {owner.name}")
        return owner
    except Exception as e:
        self._uncertain()
        v3._finish(self, tr, start, str(e))
        if isinstance(e, MonitorTransportError):
            raise
        raise MonitorTransportError("owner query uncertain") from e
    finally:
        self._lock.release()


def connect(self):
    self._enter_lock()
    tr, start, d = v3._trace(self, "capability")
    try:
        if self._capability:
            v3._finish(self, tr, start, "already connected")
        else:
            if self._clock() < self._retry_after:
                raise MonitorTransportError("device stale window has not elapsed")
            self._disarm()
            v3._command(self, tr, start, d, 0)
            a = v3._wait_ack(self, tr, start, d, lambda a: a.status == CAP_STATUS)
            if a.value != CAP_V4:
                raise MonitorTransportError(f"incompatible capability (requires A7/4D5A, got {a.value:04x})")
            self._capability = True
            v3._finish(self, tr, start, "connected")
    except Exception as e:
        self._capability = False
        v3._finish(self, tr, start, str(e))
        if isinstance(e, MonitorTransportError):
            raise
        raise MonitorTransportError("4D5A capability negotiation failed") from e
    finally:
        self._lock.release()
    return self.read_owner()


def enter_monitor(self):
    self._enter_lock()
    tr, start, d = v3._trace(self, "enter")
    attempted = False
    try:
        if not self._capability:
            raise MonitorTransportError("explicit 4D5A capability negotiation required")
        if self.armed:
            raise MonitorTransportError("already locally armed")
        self._disarm()
        if self._clock() < self._retry_after:
            raise MonitorTransportError("device stale window has not elapsed")
        if _owner_query(self, tr, start, d) not in (Owner.NATIVE, Owner.CAT):
            raise MonitorTransportError("current owner blocks monitor entry")
        session = OfflineTelemetrySession.create()
        session.sequence = secrets.randbelow(65536)
        attempted = True
        v3._command(self, tr, start, d, 4, build_enter_frame(session.session))
        a = v3._wait_ack(self, tr, start, d, lambda a: (a.status == ARMED_ACK and a.value == CAP_V4)
                    or (a.status in (BUSY, FORMAT, DISARMED) and a.value == 4))
        if a.status != ARMED_ACK:
            attempted = False
            raise MonitorTransportError(f"ENTER refused ({a.status:02x})")
        self._lease = session
        self._last_success = self._clock()
        self.owner = Owner.TRANSITION
        v3._finish(self, tr, start, "armed")
        return session.session
    except Exception as e:
        if attempted:
            self._uncertain()
        v3._finish(self, tr, start, str(e))
        if isinstance(e, MonitorTransportError):
            raise
        raise MonitorTransportError("ENTER outcome uncertain") from e
    finally:
        self._lock.release()


def send_snapshot(self, snapshot):
    self._enter_lock()
    tr, start, d = v3._trace(self, "owner")
    try:
        if not self.armed:
            self._disarm()
            raise MonitorTransportError("explicit ENTER required; no telemetry sent")
        try:
            owner = _owner_query(self, tr, start, d)
        except Exception:
            self._uncertain()
            raise
        if owner not in (Owner.MONITOR, Owner.TRANSITION):
            raise MonitorTransportError(f"{owner.name} owns the screen; no telemetry sent")
        v3._finish(self, tr, start, "owner ok")
    except Exception as e:
        if isinstance(e, MonitorTransportError):
            raise
        raise MonitorTransportError("owner query uncertain") from e
    finally:
        self._lock.release()
    seq = v3.send_snapshot(self, snapshot)
    if self.armed:
        self.owner = Owner.TRANSITION
    return seq


def wait_for_frame(self, sequence, *, max_checks=10, interval=.10):
    status = v3.wait_for_frame(self, sequence, max_checks=max_checks, interval=interval)
    if status is not None and self.read_owner() != Owner.MONITOR:
        self._uncertain()
        raise MonitorTransportError("monitor no longer owns screen")
    return status


def exit_monitor(self):
    """One EXIT only while the lease is ours; otherwise report the current owner."""
    self._enter_lock()
    tr, start, d = v3._trace(self, "exit")
    try:
        if not self._capability:
            raise MonitorTransportError("no capability; nothing to exit")
        if _owner_query(self, tr, start, d) not in (Owner.MONITOR, Owner.TRANSITION) or not self.armed:
            v3._finish(self, tr, start, "already released")
            return self.owner
        v3._command(self, tr, start, d, 2)
        v3._wait_ack(self, tr, start, d, lambda a: a.status == 1 and a.value == 2)
        self._disarm()
        self._last_confirmed_dma = None
        owner = _owner_query(self, tr, start, d)
        if owner in (Owner.MONITOR, Owner.TRANSITION):
            raise MonitorTransportError("EXIT acknowledged but monitor release not confirmed; no replay")
        v3._finish(self, tr, start, "exit acknowledged")
        return owner
    except Exception as e:
        self._uncertain()
        v3._finish(self, tr, start, str(e))
        if isinstance(e, MonitorTransportError):
            raise
        raise MonitorTransportError("EXIT outcome uncertain") from e
    finally:
        self._lock.release()
