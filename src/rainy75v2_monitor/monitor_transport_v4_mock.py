"""Exact 4D57 OFFLINE simulation. No HID imports, arbitrary I/O, or live gate.

This in-memory model is not an ARM emulator or installed-firmware evidence.
The existing verified V3 runtime is untouched. Only internal bus callbacks
exist, and the public module CLI has no physical device selection or transport.
"""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
from enum import IntEnum
import json
import struct

from .monitor_transport import (
    E4_QUERY, MAIN_089_SHA256, MonitorTransportError, SimulatedDevice,
    STALE_SECONDS, strict_monitor_ack,
)
from .monitor_transport_v2_mock import build_enter_frame
from .protocol import REPORT_SIZE, build_be1a, sum16
from .snapshot import SystemSnapshot
from .telemetry import (
    CANDIDATE_OP, OfflineTelemetrySession, build_offline_envelope, crc16_ccitt_false,
)

CAP_V4 = 0x4D57
V4_MODEL_SHA256 = "8319a9dd5b21f4c91d27ed6d8c7bc13a1c2558a9f83bf83e33ac2890fe0e54d9"
FIXTURE = "offline-4d57-owner-and-native-switch"
OWNER_ID = 7
OWNER_STATUS = 0xEF
SAMPLE_INTERVAL = 5.0


class Owner(IntEnum):
    NATIVE = 0
    MONITOR = 1
    CAT = 2
    TRANSITION = 3
    STORAGE = 4


@dataclass(frozen=True)
class V4SimulationPermit:
    device: SimulatedDevice
    candidate_sha256: str
    authorized: bool = False
    main_sha256: str = MAIN_089_SHA256
    fixture: str = FIXTURE

    def permits(self, actual):
        return (self.authorized is True and self.fixture == FIXTURE
                and self.candidate_sha256 == V4_MODEL_SHA256
                and self.main_sha256 == MAIN_089_SHA256
                and type(actual) is SimulatedDevice and actual == self.device
                and actual.supported())


def _ack(status, value):
    head = bytes.fromhex("bee40e84040000") + bytes((13, status)) + struct.pack("<H", value)
    return head + struct.pack("<H", sum16(head)) + b"\xed"


class V4SimulationBus:
    """Only this concrete, in-memory endpoint is accepted by V4Simulation.

    Time advances explicitly; fixture events model external native Fn/page,
    disconnect, or an already-held storage lock without constructing commands.
    No file, USB, HID, timers, system process or real hardware is accessed.
    """
    def __init__(self):
        self.device = SimulatedDevice("mock://4d57/MI_02", 0x36b0, 0x3075, 0xff60, 0x61, 2, 257, 257)
        self.now = 0.0
        self.capability = CAP_V4
        self.owner = Owner.NATIVE
        self.session = None
        self.last_sample = None
        self.seq = None
        self.last_validity = None
        self.visibility = (0xe3, 0)
        self.online = True
        self.fail_id = None
        self.drop_reply_id = None
        self.corrupt_reply_id = None
        self.override_reply = None
        self.command_ids = deque(maxlen=256)
        self.counts = {i: 0 for i in (0, 1, 2, 3, 4, 5, 7)}
        self._reply = None
        self._pending = None
        self._last_id = None

    def advance(self, seconds):
        if type(seconds) not in (int, float) or not 0 <= seconds <= 3600:
            raise ValueError("bounded synthetic time required")
        self.now += seconds
        if self.session is not None and self.now - self.last_sample >= STALE_SECONDS:
            self.native_fn(Owner.NATIVE)

    def native_fn(self, destination=Owner.NATIVE):
        """Fixture event only: immediate BE17 disarm, native selection follows."""
        if type(destination) is not Owner or destination not in (Owner.NATIVE, Owner.CAT):
            raise ValueError("native fixture destination required")
        if self.owner == Owner.STORAGE:
            return  # storage lock rejects page changes
        self.session = self.seq = self.last_sample = None
        self.last_validity = None
        self.visibility = (0xe3, 0)
        self.owner = destination

    def storage_fixture(self):
        """Independent fixture representing another owner, never a storage command."""
        self.native_fn()
        self.owner = Owner.STORAGE

    def disconnect_fixture(self):
        self.online = False
        self._pending = self._reply = None

    def _respond(self, status, value, fid):
        if self.override_reply is not None:
            status, value = self.override_reply
            self.override_reply = None
        self._reply = None if fid == self.drop_reply_id else _ack(status, value)
        if self._reply and fid == self.corrupt_reply_id:
            self._reply = self._reply[:11] + b"\x00\x00" + self._reply[13:]

    def _write(self, frame):
        if not self.online:
            raise MonitorTransportError("simulated disconnect")
        if len(frame) != REPORT_SIZE:
            raise MonitorTransportError("invalid mock length")
        if frame == E4_QUERY:
            self._pending = self._reply
            self._reply = None
            return REPORT_SIZE
        fid = struct.unpack_from("<H", frame, 5)[0]
        n = frame[2]
        payload = frame[8:n-3]
        if fid not in self.counts or build_be1a(CANDIDATE_OP, fid, payload) != frame:
            raise MonitorTransportError("unsupported mock operation")
        self.command_ids.append(fid)
        self.counts[fid] += 1
        self._last_id = fid
        if fid == self.fail_id:
            return REPORT_SIZE - 1
        if fid == 0 and not payload:
            self._respond(0xa7, self.capability, fid)
        elif fid == OWNER_ID and not payload:
            self._respond(OWNER_STATUS, int(self.owner), fid)
        elif self.owner == Owner.STORAGE:
            self._respond(2, fid, fid)
        elif fid == 4 and len(payload) == 4:
            nonce = struct.unpack("<I", payload)[0]
            if self.owner not in (Owner.NATIVE, Owner.CAT):
                self._respond(2, 4, fid)
            elif nonce:
                self.session, self.last_sample = nonce, self.now
                self.owner, self.visibility = Owner.TRANSITION, (0xe0, 0)
                self._respond(0xa8, self.capability, fid)
            else:
                self._respond(3, 4, fid)
        elif fid == 1 and len(payload) == 56:
            seq, nonce = struct.unpack_from("<HI", payload, 6)
            if self.session is None or nonce != self.session:
                self._respond(4, seq, fid)
            elif payload[:6] != b"R75M\x01\x38" or crc16_ccitt_false(payload[:54]) != struct.unpack_from("<H", payload, 54)[0]:
                self._respond(3, seq, fid)
            else:
                self.seq, self.last_sample = seq, self.now
                self.last_validity = struct.unpack_from("<I", payload, 12)[0]
                self.owner, self.visibility = Owner.TRANSITION, (0xe1, seq)
                self._respond(0, seq, fid)
        elif fid == 3 and not payload:
            if self.session is None:
                self._respond(4, 0, fid)
            elif self.seq is not None:
                self.owner, self.visibility = Owner.MONITOR, (0xe2, self.seq)
                self._respond(0xd0, self.seq, fid)
            else:
                self._respond(2, 0, fid)
        elif fid == 5 and not payload:
            self._respond(*self.visibility, fid)
        elif fid == 2 and not payload:
            self.native_fn()
            self._respond(1, 2, fid)
        else:
            raise MonitorTransportError("invalid mock operation")
        return REPORT_SIZE

    def _read(self):
        if not self.online:
            raise MonitorTransportError("simulated disconnect")
        response, self._pending = self._pending, None
        return response


@dataclass(frozen=True)
class OfflineOwnerPresentation:
    title: str
    explanation: str
    physical_output: bool = False


def present_owner(owner):
    """Separate explicit simulation display; never updates physical GUI evidence."""
    label = {
        Owner.NATIVE: "Native page (specific page unknown)",
        Owner.MONITOR: "Monitor owner",
        Owner.CAT: "Cat owner",
        Owner.TRANSITION: "Transition / DMA",
        Owner.STORAGE: "Storage lock",
        None: "Unknown owner",
    }[owner]
    return OfflineOwnerPresentation("OFFLINE SIMULATION · " + label,
                                    "Synthetic firmware owner only; no device connected or physical display verified.")


class V4Simulation:
    """One explicit session, no automatic entry, replay or real transport."""

    def __init__(self, bus, permit):
        if type(bus) is not V4SimulationBus or type(permit) is not V4SimulationPermit or not permit.permits(bus.device):
            raise MonitorTransportError("exact 4D57 simulated provenance required; no operation")
        self._bus, self._permit = bus, permit
        self.connected = False
        self.owner = None
        self._lease = None
        self._last_success = None
        self._last_seq = None
        self._sample_time = None
        self._retry_after = float("-inf")

    @property
    def armed(self):
        return (self.connected and self._lease is not None and
                self._bus.now - self._last_success < STALE_SECONDS)

    def _disarm(self):
        self._lease = self._last_success = self._last_seq = self._sample_time = None

    def _uncertain(self):
        self._disarm()
        self.owner = None
        self.connected = False
        self._retry_after = self._bus.now + STALE_SECONDS

    def _request(self, fid, frame=None):
        """Exactly one command, one E4 and one read; never replay stale cache."""
        if not self._permit.permits(self._bus.device):
            self._uncertain()
            raise MonitorTransportError("fixture descriptor changed")
        try:
            frame = build_be1a(CANDIDATE_OP, fid) if frame is None else frame
            if self._bus._write(frame) != REPORT_SIZE or self._bus._write(E4_QUERY) != REPORT_SIZE:
                raise MonitorTransportError("partial synthetic write")
            ack = strict_monitor_ack(self._bus._read())
            if ack is None:
                raise MonitorTransportError("missing or invalid synthetic ACK")
            return ack.status, ack.value
        except Exception as exc:
            self._uncertain()
            if isinstance(exc, MonitorTransportError):
                raise
            raise MonitorTransportError("uncertain simulation outcome") from exc

    def _expect(self, got, expected):
        if got != expected:
            self._uncertain()
            raise MonitorTransportError("unexpected synthetic ACK")

    def connect(self):
        if self.connected:
            raise MonitorTransportError("already negotiated")
        if self._bus.now < self._retry_after:
            raise MonitorTransportError("stale window not elapsed")
        self._expect(self._request(0), (0xa7, CAP_V4))
        self.connected = True
        return self.read_owner()

    def read_owner(self):
        if not self.connected:
            raise MonitorTransportError("explicit capability negotiation required")
        status, value = self._request(OWNER_ID)
        if status != OWNER_STATUS or value not in tuple(Owner):
            self._uncertain()
            raise MonitorTransportError("invalid owner ACK")
        self.owner = Owner(value)
        if self.owner in (Owner.NATIVE, Owner.CAT, Owner.STORAGE) or not self.armed:
            self._disarm()
        return self.owner

    def enter_monitor(self):
        if not self.connected or self.armed or self._bus.now < self._retry_after:
            raise MonitorTransportError("fresh explicit idle lease required")
        if self.read_owner() not in (Owner.NATIVE, Owner.CAT):
            raise MonitorTransportError("current owner blocks monitor entry")
        session = OfflineTelemetrySession.create()
        reply = self._request(4, build_enter_frame(session.session))
        if reply in ((2, 4), (3, 4), (4, 4)):
            raise MonitorTransportError("monitor entry refused")
        self._expect(reply, (0xa8, CAP_V4))
        self._lease, self._last_success = session, self._bus.now
        self.owner = Owner.TRANSITION
        return session.session

    def send_snapshot(self, snapshot):
        if not self.armed:
            self._disarm()
            self.owner = None
            raise MonitorTransportError("explicit ENTER required; no telemetry")
        if self._sample_time is not None and self._bus.now - self._sample_time < SAMPLE_INTERVAL:
            raise MonitorTransportError("five-second sampling cadence required")
        owner = self.read_owner()
        if not self.armed or owner not in (Owner.MONITOR, Owner.TRANSITION):
            raise MonitorTransportError("native/cat/storage takeover; no telemetry sent")
        seq = self._lease.sequence
        frame = build_offline_envelope(self._lease.next_body(snapshot, sample_ms=int(self._bus.now * 1000) & 0xffffffff))
        result = self._request(1, frame)
        if result == (4, seq):
            self._disarm()
            self.owner = None
            raise MonitorTransportError("native Fn disarmed")
        self._expect(result, (0, seq))
        result = self._request(3)
        if result == (4, 0):
            self._disarm()
            self.owner = None
            raise MonitorTransportError("native Fn disarmed")
        self._expect(result, (0xd0, seq))
        self._last_success = self._sample_time = self._bus.now
        self._last_seq = seq
        return seq

    def confirm_frame(self):
        if not self.armed or self._last_seq is None:
            raise MonitorTransportError("active processed sequence required")
        result = self._request(5)
        if result == (0xe3, 0):
            self._disarm()
            self.owner = None
            raise MonitorTransportError("native Fn disarmed")
        if result == (0xe2, self._last_seq):
            if self.read_owner() != Owner.MONITOR:
                if self.armed:
                    self._uncertain()
                raise MonitorTransportError("monitor no longer owns screen")
            return True  # synthetic DMA result, not optical visibility
        if result in ((0xe0, 0), (0xe1, self._last_seq)):
            return False
        self._uncertain()
        raise MonitorTransportError("unattributable visibility ACK")

    def exit_monitor(self):
        if not self.armed or self.read_owner() not in (Owner.MONITOR, Owner.TRANSITION):
            raise MonitorTransportError("no locally known monitor lease to exit")
        self._expect(self._request(2), (1, 2))
        self._disarm()
        return self.read_owner()

    def disconnect(self):
        """Explicit local-only close, no EXIT or device operation."""
        self._uncertain()


def demo(scenario="normal", samples=4):
    bus = V4SimulationBus()
    permit = V4SimulationPermit(bus.device, V4_MODEL_SHA256, authorized=True)
    host = V4Simulation(bus, permit)
    rows = []
    host.connect()
    if scenario == "cat":
        bus.native_fn(Owner.CAT)
    rows.append({"event": "initial-owner", "title": present_owner(host.read_owner()).title})
    host.enter_monitor()
    for i in range(samples):
        if i:
            bus.advance(SAMPLE_INTERVAL if scenario != "stale" else STALE_SECONDS)
        if i == 1:
            if scenario == "fn":
                bus.native_fn(Owner.CAT)
            elif scenario == "storage":
                bus.storage_fixture()
            elif scenario == "disconnect":
                bus.disconnect_fixture()
        try:
            seq = host.send_snapshot(SystemSnapshot(cpu_pct=10 + i, gpu_pct=2 + i, source="synthetic offline"))
            rows.append({"event": "sample", "time_s": bus.now, "sequence": seq,
                         "synthetic_dma": host.confirm_frame(), "title": present_owner(host.owner).title})
        except MonitorTransportError as exc:
            rows.append({"event": "stopped", "reason": str(exc), "title": present_owner(host.owner).title})
            break
    if host.armed:
        host.exit_monitor()
        rows.append({"event": "explicit-exit", "title": present_owner(host.owner).title})
    return {"offline": True, "device_output": False, "candidate_sha256": V4_MODEL_SHA256,
            "scenario": scenario, "rows": rows, "synthetic_command_counts": bus.counts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("normal", "fn", "cat", "storage", "disconnect", "stale"), default="normal")
    parser.add_argument("--samples", type=int, default=4)
    args = parser.parse_args(argv)
    if not 1 <= args.samples <= 1000:
        parser.error("samples must be 1–1000")
    print(json.dumps(demo(args.scenario, args.samples), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
