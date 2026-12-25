"""V2 host wire and fail-closed tests; no physical I/O."""
import dataclasses
import struct
import unittest

from rainy75v2_monitor.monitor_transport import (
    E4_QUERY, MonitorTransportError, SimulatedDevice, SimulatedReportIO,
)
from rainy75v2_monitor.monitor_transport_v2_mock import (
    ARMED_ACK, CAP_STATUS, CAP_V2, DISARMED, SimulatedNativeMonitorV2,
    V2_MODEL_SHA256, V2SimulationPermit, build_enter_frame,
)
from rainy75v2_monitor.protocol import sum16
from rainy75v2_monitor.snapshot import SystemSnapshot
from rainy75v2_monitor.telemetry import crc16_ccitt_false


def ack(status, value, *, legacy=False):
    header = bytes.fromhex("bee40e84040000") + bytes((13, status)) + struct.pack("<H", value)
    return header + struct.pack("<H", 0x0357 if legacy else sum16(header)) + b"\xed"


class Bus:
    def __init__(self):
        self.now = 100.0
        self.device = SimulatedDevice("mock://native-v2/MI_02", 0x36b0, 0x3075, 0xff60, 0x61, 2, 257, 257)
        self.permit = V2SimulationPermit(self.device, V2_MODEL_SHA256, authorized=True)
        self.writes = []
        self.pending = []
        self.cap = CAP_V2
        self.current = None
        self.session = None
        self.seq = None
        self.refuse_enter = None
        self.fail_id = None
        self.disarm_when_status = False
        self.bad_seq = False
        self.legacy = False
        self.lose_ack_id = None
        self.busy_once = True

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def response(self, s, v, op):
        self.current = None if self.lose_ack_id == op else ack(s, v, legacy=self.legacy)

    def write(self, frame, timeout):
        self.writes.append(frame)
        assert len(frame) == 256 and 0 < timeout <= 250
        if frame == E4_QUERY:
            self.pending.append(self.current)
            return 256
        assert frame[:2] == b"\xbe\x1a" and frame[4] == 31
        fid = struct.unpack_from("<H", frame, 5)[0]
        if self.fail_id is not None and fid == self.fail_id:
            return 255
        if fid == 0:
            self.response(CAP_STATUS, self.cap, fid)
        elif fid == 4:
            assert frame[2] == 15
            nonce = struct.unpack_from("<I", frame, 8)[0]
            assert nonce
            if self.refuse_enter is not None:
                self.response(self.refuse_enter, 0, fid)
            else:
                self.session = nonce
                self.response(ARMED_ACK, CAP_V2, fid)
        elif fid == 1:
            body = frame[8:64]
            assert frame[2] == 67 and body[:6] == b"R75M\x01\x38"
            assert struct.unpack_from("<H", body, 54)[0] == crc16_ccitt_false(body[:54])
            self.seq, nonce = struct.unpack_from("<HI", body, 6)
            self.response(0 if self.session == nonce else DISARMED, self.seq, fid)
        elif fid == 3:
            if self.disarm_when_status:
                self.session = None
            if self.session is None:
                self.response(DISARMED, 0, fid)
            elif self.busy_once:
                self.busy_once = False
                self.response(2, self.seq, fid)
            else:
                self.response(0xd0, (self.seq + self.bad_seq) & 65535, fid)
        elif fid == 2:
            assert frame[2] == 11
            self.session = None
            self.response(1, 2, fid)
        else:
            raise AssertionError("unknown report")
        return 256

    def read(self, timeout):
        assert 0 < timeout <= 250
        return self.pending.pop(0) if self.pending else None

    def transport(self, permit=None):
        return SimulatedNativeMonitorV2(
            SimulatedReportIO(self.device, self.write, self.read),
            permit or self.permit, clock=self.clock, sleep=self.sleep, attempts=4)

    def ids(self):
        return [struct.unpack_from("<H", f, 5)[0] for f in self.writes if f != E4_QUERY]


class NativeV2Tests(unittest.TestCase):
    def test_wire_enter_and_nonce_validation(self):
        frame = build_enter_frame(0x12345678)
        self.assertEqual(frame[:8], bytes.fromhex("be1a0f0d1f040000"))
        self.assertEqual(frame[8:12], bytes.fromhex("78563412"))
        self.assertEqual(struct.unpack_from("<H", frame, 12)[0], sum16(frame[3:12]))
        self.assertEqual(frame[14], 0xed)
        self.assertEqual(len(frame), 256)
        self.assertFalse(any(frame[15:]))
        for bad in (0, -1, 2**32, True):
            with self.assertRaises(ValueError):
                build_enter_frame(bad)

    def test_capability_only_then_explicit_enter_snapshot_exit(self):
        b = Bus(); tr = b.transport()
        with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
        self.assertEqual(b.ids(), [])
        tr.connect()
        self.assertTrue(tr.connected)
        self.assertFalse(tr.armed)
        self.assertEqual(b.ids(), [0])
        with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
        self.assertEqual(b.ids(), [0])
        nonce = tr.enter_monitor()
        self.assertEqual(nonce, b.session)
        self.assertTrue(tr.armed)
        self.assertEqual(b.ids(), [0,4])
        with self.assertRaises(MonitorTransportError): tr.enter_monitor()
        seq = tr.send_snapshot(SystemSnapshot(cpu_pct=12))
        self.assertEqual(seq, b.seq)
        self.assertEqual(b.ids(), [0,4,1,3,3])
        b.sleep(5)
        self.assertEqual(tr.send_snapshot(SystemSnapshot()), (seq+1)&65535)
        tr.exit_monitor()
        self.assertFalse(tr.armed)
        self.assertEqual(b.ids()[-1], 2)
        count = b.ids().count(1)
        with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
        self.assertEqual(b.ids().count(1), count)

    def test_old_version_and_invalid_permit_refused(self):
        b = Bus()
        with self.assertRaises(MonitorTransportError):
            b.transport(dataclasses.replace(b.permit, authorized=False))
        self.assertFalse(b.writes)
        b.cap = 0x4d52
        tr = b.transport()
        with self.assertRaises(MonitorTransportError): tr.connect()
        with self.assertRaises(MonitorTransportError): tr.enter_monitor()
        self.assertEqual(b.ids(), [0])
        self.assertFalse(tr.armed)
        self.assertFalse(tr.connected)

    def test_exact_v2_candidate_sha_fixture_required_before_any_write(self):
        b = Bus()
        for mismatch in ("", "0" * 64, "ec36c31f55892075c8ac483ddc5f674c6197ed2742d47a5632c12f7b21f38f45"):
            with self.assertRaises(MonitorTransportError):
                b.transport(dataclasses.replace(b.permit, candidate_sha256=mismatch))
        self.assertEqual(b.writes, [])
        tr = b.transport()
        tr.connect()
        self.assertEqual(b.ids(), [0])

    def test_busy_enter_not_armed_and_no_retry(self):
        for status in (2,3,4):
            b = Bus(); tr = b.transport(); tr.connect(); b.refuse_enter = status
            with self.assertRaises(MonitorTransportError): tr.enter_monitor()
            with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
            self.assertEqual(b.ids(), [0,4])
            self.assertFalse(tr.armed)

    def test_disarmed_queue_or_status_requires_new_enter(self):
        for where in ("queue","during-status"):
            b = Bus(); tr = b.transport(); tr.connect(); first = tr.enter_monitor()
            if where == "queue": b.session = None
            else: b.disarm_when_status = True
            with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
            before = b.ids()
            self.assertFalse(tr.armed)
            with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
            self.assertEqual(b.ids(), before)
            self.assertEqual(b.ids().count(4), 1)
            b.disarm_when_status = False
            nonce = tr.enter_monitor()
            self.assertNotEqual(first, nonce)
            self.assertTrue(tr.armed)

    def test_expiry_does_not_reenter(self):
        b = Bus(); tr = b.transport(); tr.connect(); tr.enter_monitor()
        b.sleep(15.01)
        self.assertFalse(tr.armed)
        before = b.ids()
        with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
        self.assertEqual(b.ids(), before)
        # Simulate firmware's independent timeout too.
        b.session = None
        tr.enter_monitor()
        self.assertEqual(b.ids().count(4), 2)

    def test_partial_or_lost_mutation_never_replays(self):
        for fid in (4,1,2):
            for fail in ("partial","lost"):
                b = Bus(); tr = b.transport(); tr.connect()
                if fid != 4: tr.enter_monitor()
                if fail == "partial": b.fail_id = fid
                else: b.lose_ack_id = fid
                action = {4:tr.enter_monitor, 1:lambda:tr.send_snapshot(SystemSnapshot()),2:tr.exit_monitor}[fid]
                with self.assertRaises(MonitorTransportError): action()
                self.assertEqual(b.ids().count(fid),1)
                self.assertFalse(tr.armed)
                self.assertFalse(tr.connected)
                with self.assertRaises(MonitorTransportError): tr.connect()
                self.assertEqual(b.ids().count(0),1)
                with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
                self.assertEqual(b.ids().count(fid),1)

    def test_wrong_processed_seq_never_accepted(self):
        b = Bus(); tr = b.transport(); tr.connect(); tr.enter_monitor()
        b.bad_seq = True
        with self.assertRaises(MonitorTransportError): tr.send_snapshot(SystemSnapshot())
        self.assertFalse(tr.armed)
        self.assertEqual(b.ids().count(1),1)

    def test_legacy_requires_opt_in(self):
        b = Bus(); b.legacy = True
        with self.assertRaises(MonitorTransportError): b.transport().connect()
        tr = b.transport(dataclasses.replace(b.permit, allow_legacy_089_checksum=True))
        tr.connect(); tr.enter_monitor(); tr.send_snapshot(SystemSnapshot()); tr.exit_monitor()
        self.assertFalse(tr.armed)

    def test_disconnect_is_local(self):
        b = Bus(); tr = b.transport(); tr.connect(); tr.enter_monitor()
        before=b.ids(); tr.disconnect()
        self.assertEqual(b.ids(), before)
        self.assertFalse(tr.armed)


if __name__ == "__main__":
    unittest.main()
