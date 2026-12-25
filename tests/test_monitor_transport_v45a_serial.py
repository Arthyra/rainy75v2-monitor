"""4D5A serialized owner protocol over a cached-E4 bus; in-memory only."""
import dataclasses
import struct
import unittest
from types import SimpleNamespace

from test_monitor_transport_v2_mock import ack
from test_monitor_transport_v3_mock import V3Bus
from rainy75v2_monitor import monitor_transport_v3_serial as v3
from rainy75v2_monitor.monitor_transport import (
    E4_QUERY, MonitorTransportError, SimulatedReportIO,
)
from rainy75v2_monitor.monitor_transport_v3_mock import (
    DMA_COMPLETE, NO_FRAME, RENDERING, UNARMED, V3_MODEL_SHA256, SimulatedNativeMonitorV3,
)
from rainy75v2_monitor.monitor_transport_v4_mock import Owner
from rainy75v2_monitor.monitor_transport_v45a_serial import CAP_V4, V4_MODEL_SHA256
from rainy75v2_monitor.monitor_transport_v45a_serial import (
    OWNER_STATUS, SimulatedNativeMonitorV45A, V45ASimulationPermit, install_serial_polling,
)
from rainy75v2_monitor.snapshot import SystemSnapshot


class Cached45ABus(V3Bus):
    """4D5A firmware owner model behind a stock-0.89-style latest-ACK cache.

    A command's reply replaces the cache only after ``polls`` E4 requests, so
    stale same-shape replies are returned first exactly like the V3 regression
    bus. Owner and visibility follow the 4D5A fixture semantics.
    """
    def __init__(self, *, busy=False, old_dma=False, delayed_fifo=False, polls=5):
        super().__init__()
        self.cap = CAP_V4
        self.permit = V45ASimulationPermit(self.device, V4_MODEL_SHA256, authorized=True)
        self.owner = Owner.NATIVE
        self.default_visibility = (UNARMED, 0)
        self.cache = None
        self.future = None
        self.delay = 0
        self.polls = polls
        self.delayed_fifo = delayed_fifo
        self.busy = busy
        self.old_dma = old_dma
        self.previous = None
        self.gui_per_seq = {}
        self.vis_per_seq = {}
        self.last_sample = None
        self.owner_after_dma = None

    def native_fn(self, destination=Owner.NATIVE):
        """Fixture event only: immediate BE17 disarm, native selection follows."""
        self.session = self.seq = self.last_sample = None
        self.default_visibility = (UNARMED, 0)
        self.owner = destination

    def storage_fixture(self):
        self.native_fn()
        self.owner = Owner.STORAGE

    def advance(self, seconds):
        self.now += seconds
        if self.session is not None and self.now - self.last_sample >= 15:
            self.native_fn()

    def transport(self):
        t = SimulatedNativeMonitorV45A(
            SimulatedReportIO(self.device, self.write, self.read), self.permit,
            clock=self.clock, sleep=self.sleep, attempts=4)
        t._timeout = 2.5
        install_serial_polling(t)
        return t

    def write(self, frame, timeout):
        if frame == E4_QUERY:
            self.writes.append(frame)
            if self.delay:
                self.delay -= 1
            else:
                self.cache = self.future
            self.pending.append(self.cache or ack(255, 0))
            return 256
        prev = self.cache
        fid = struct.unpack_from("<H", frame, 5)[0]
        if fid == 7:
            self.writes.append(frame)
            self.response(OWNER_STATUS, int(self.owner), 7)
            self.future = self.current
            result = 256
        else:
            if fid == 4 and self.refuse_enter is None and self.owner not in (Owner.NATIVE, Owner.CAT):
                self.writes.append(frame)
                self.response(2, 4, 4)
                result = 256
            else:
                result = super().write(frame, timeout)
            self.future = self.current
            self._transition(fid)
        self.delay = self.polls
        self.cache = prev
        if self.delayed_fifo and prev:
            self.pending.extend([prev, prev])
        return result

    def _transition(self, fid):
        def status():
            return self.current[8] if self.current is not None else None
        if fid == 4 and status() == 0xa8:
            self.future = ack(0xa8, self.cap)  # the V3 bus echoes its own capability
            self.owner, self.default_visibility = Owner.TRANSITION, (NO_FRAME, 0)
        if fid == 1 and status() == 0:
            self.owner, self.default_visibility = Owner.TRANSITION, (RENDERING, self.seq)
            self.last_sample = self.now
        if fid == 3 and self.session is not None:
            key = self.seq
            self.gui_per_seq[key] = self.gui_per_seq.get(key, 0) + 1
            if self.busy and self.gui_per_seq[key] == 1:
                self.future = ack(2, key)
            else:
                self.future = ack(0xd0, key)
                self.owner = self.owner_after_dma or Owner.MONITOR
                self.default_visibility = (DMA_COMPLETE, key)
        if fid == 5:
            key = self.seq
            self.vis_per_seq[key] = self.vis_per_seq.get(key, 0) + 1
            stale = self.old_dma and key is not None
            if stale and self.previous is not None and self.vis_per_seq[key] == 1:
                self.future = ack(DMA_COMPLETE, self.previous)
            elif stale and self.vis_per_seq[key] <= 2:
                self.future = ack(RENDERING, key)
            else:
                self.future = ack(*self.default_visibility)
                if self.default_visibility[0] == DMA_COMPLETE:
                    self.previous = key
        if fid == 2 and status() == 1:
            self.owner, self.default_visibility = Owner.NATIVE, (UNARMED, 0)


def entered(bus):
    t = bus.transport()
    t.connect()
    t.enter_monitor()
    return t


def sampled(t, bus, value):
    start = bus.now
    seq = t.send_snapshot(SystemSnapshot(cpu_pct=value))
    status = t.wait_for_frame(seq, max_checks=8)
    bus.now = start + 5.
    return seq, status


class V45ASerialTests(unittest.TestCase):
    def test_owner_is_fresh_and_normal_flow_matches_v4_fixture(self):
        bus = Cached45ABus(busy=True, old_dma=True, delayed_fifo=True)
        t = bus.transport()
        self.assertEqual(t.connect(), Owner.NATIVE)
        self.assertEqual(bus.ids(), [0, 5, 7])
        self.assertFalse(t.armed)
        self.assertEqual(t.enter_monitor(), bus.session)
        self.assertEqual(t.owner, Owner.TRANSITION)
        self.assertEqual(bus.ids().count(4), 1)
        seq, status = sampled(t, bus, 12)
        self.assertEqual(t.owner, Owner.MONITOR)
        self.assertTrue(status.confirms_dma_for(seq))
        self.assertEqual(t.exit_monitor(), Owner.NATIVE)
        self.assertFalse(t.armed)
        self.assertEqual(bus.ids().count(1), 1)
        self.assertEqual(bus.ids().count(2), 1)
        # connect, enter, pre-sample, post-frame, exit-before, exit-after: six
        # owner reads, each preceded by a visibility barrier.
        self.assertEqual(bus.ids().count(7), 6)
        self.assertGreaterEqual(bus.ids().count(5), bus.ids().count(7))

    def test_exit_ack_without_owner_release_is_not_success(self):
        class StillOwned(Cached45ABus):
            def _transition(self, fid):
                super()._transition(fid)
                if fid == 2:
                    self.owner = Owner.MONITOR
        bus = StillOwned()
        t = entered(bus)
        with self.assertRaisesRegex(MonitorTransportError, "release not confirmed"):
            t.exit_monitor()
        self.assertEqual(bus.ids().count(2), 1)
        self.assertFalse(t.armed)

    def test_sixteen_samples_wrap_with_stale_cache_and_fifo(self):
        bus = Cached45ABus(busy=True, old_dma=True, delayed_fifo=True)
        t = entered(bus)
        t._lease.sequence = 65529
        owners = []
        seen = []
        for i in range(16):
            seq, status = sampled(t, bus, i)
            seen.append(seq)
            owners.append(t.owner)
            self.assertTrue(status.confirms_dma_for(seq))
        self.assertEqual(seen, [(65529 + i) & 65535 for i in range(16)])
        self.assertEqual(set(owners), {Owner.MONITOR})
        self.assertEqual(bus.ids().count(1), 16)
        self.assertEqual(bus.ids().count(4), 1)
        t.exit_monitor()
        self.assertEqual(bus.ids().count(2), 1)

    def test_fn_page_change_stops_before_telemetry_and_needs_no_exit(self):
        bus = Cached45ABus()
        t = entered(bus)
        sampled(t, bus, 5)
        bus.native_fn(Owner.CAT)
        with self.assertRaisesRegex(MonitorTransportError, "CAT owns the screen"):
            t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids().count(1), 1)
        self.assertFalse(t.armed)
        self.assertTrue(t._capability)  # clean disarm, not an uncertain outcome
        self.assertEqual(t.read_owner(), Owner.CAT)
        self.assertEqual(t.exit_monitor(), Owner.CAT)
        self.assertEqual(bus.ids().count(2), 0)
        self.assertEqual(t.enter_monitor(), bus.session)  # re-entry from cat is explicit

    def test_storage_lock_and_stale_lease_stop_without_telemetry(self):
        bus = Cached45ABus()
        t = entered(bus)
        sampled(t, bus, 5)
        bus.storage_fixture()
        with self.assertRaisesRegex(MonitorTransportError, "STORAGE owns the screen"):
            t.send_snapshot(SystemSnapshot())
        self.assertEqual(t.exit_monitor(), Owner.STORAGE)
        self.assertEqual(bus.ids().count(1), 1)
        self.assertEqual(bus.ids().count(2), 0)
        with self.assertRaisesRegex(MonitorTransportError, "blocks monitor entry"):
            t.enter_monitor()  # a held storage lock is not released by the host
        bus.owner = Owner.NATIVE  # externally reviewed recovery only
        self.assertEqual(t.enter_monitor(), bus.session)
        sampled(t, bus, 6)
        bus.advance(16)  # the firmware stale guard and the local lease expire together
        with self.assertRaisesRegex(MonitorTransportError, "explicit ENTER required"):
            t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids().count(1), 2)

    def test_disarm_during_frame_and_lost_owner_are_uncertain(self):
        bus = Cached45ABus()
        t = entered(bus)
        seq = t.send_snapshot(SystemSnapshot())
        bus.native_fn()
        with self.assertRaisesRegex(MonitorTransportError, "native page disarmed"):
            t.wait_for_frame(seq)
        # A native page change is the firmware's own clean release, as in V3.
        self.assertFalse(t.armed)
        self.assertTrue(t.connected)
        self.assertEqual(t.read_owner(), Owner.NATIVE)
        bus = Cached45ABus()
        t = entered(bus)
        bus.owner_after_dma = Owner.CAT
        with self.assertRaisesRegex(MonitorTransportError, "no longer owns screen"):
            sampled(t, bus, 3)
        self.assertFalse(t._capability)
        bus = Cached45ABus()
        t = entered(bus)
        sampled(t, bus, 4)
        bus.lose_ack_id = 7
        with self.assertRaisesRegex(MonitorTransportError, "deadline"):
            t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids().count(1), 1)  # the blocked sample sent no telemetry
        self.assertFalse(t._capability)

    def test_wrong_capability_or_owner_blocks_before_enter_or_telemetry(self):
        for cap in (0x4d54, 0x4d56, 0x4d53):
            bus = Cached45ABus()
            bus.cap = cap
            t = bus.transport()
            with self.assertRaisesRegex(MonitorTransportError, "incompatible capability"):
                t.connect()
            self.assertEqual(bus.ids(), [0])
            self.assertFalse(t.connected)
        bus = Cached45ABus()
        t = bus.transport()
        t.connect()
        with self.assertRaisesRegex(MonitorTransportError, "explicit ENTER required"):
            t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids(), [0, 5, 7])
        bus.owner = Owner.STORAGE
        with self.assertRaisesRegex(MonitorTransportError, "blocks monitor entry"):
            t.enter_monitor()
        self.assertNotIn(4, bus.ids())
        bus.native_fn(Owner.CAT)
        self.assertEqual(t.enter_monitor(), bus.session)

    def test_exact_mock_guards_and_v3_tools_stay_separate(self):
        with self.assertRaises(MonitorTransportError):
            install_serial_polling(SimpleNamespace())
        bus = Cached45ABus()
        t = bus.transport()
        with self.assertRaises(MonitorTransportError):
            v3.install_serial_polling(t)  # the V3 installer refuses the 4D5A type
        install_serial_polling(t)
        t.connect()
        with self.assertRaises(MonitorTransportError):
            install_serial_polling(t)     # already connected
        v3t = V3Bus().transport()
        with self.assertRaises(MonitorTransportError):
            install_serial_polling(v3t)
        with self.assertRaises(MonitorTransportError):
            SimulatedNativeMonitorV3(t._io, t._permit, clock=t._clock, sleep=t._sleep)
        with self.assertRaises(MonitorTransportError):
            SimulatedNativeMonitorV45A(t._io, dataclasses.replace(t._permit, candidate_sha256=V3_MODEL_SHA256),
                                       clock=t._clock, sleep=t._sleep)
        self.assertEqual(bus.ids(), [0, 5, 7])


if __name__ == "__main__":
    unittest.main()
