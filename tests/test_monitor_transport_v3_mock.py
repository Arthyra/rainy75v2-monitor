"""V3 protocol tests: in-memory bus only; no device I/O."""
import dataclasses
import struct
import unittest

from test_monitor_transport_v2_mock import Bus, ack

from rainy75v2_monitor.monitor_transport import (
    E4_QUERY, MonitorTransportError, SimulatedReportIO,
)
from rainy75v2_monitor.monitor_transport_v3_mock import (
    CAP_V3, NO_FRAME, RENDERING, DMA_COMPLETE, UNARMED,
    V3_MODEL_SHA256, V3SimulationPermit, SimulatedNativeMonitorV3,
)
from rainy75v2_monitor.snapshot import SystemSnapshot


class V3Bus(Bus):
    def __init__(self):
        super().__init__()
        self.cap = CAP_V3
        self.permit = V3SimulationPermit(self.device, V3_MODEL_SHA256, authorized=True)
        self.visibility = []
        self.default_visibility = (NO_FRAME,0)
        self.bad_enter_cap = False

    def transport(self, permit=None):
        return SimulatedNativeMonitorV3(
            SimulatedReportIO(self.device,self.write,self.read), permit or self.permit,
            clock=self.clock,sleep=self.sleep,attempts=4)

    def write(self, frame, timeout):
        if frame == E4_QUERY:
            return super().write(frame,timeout)
        fid = struct.unpack_from("<H",frame,5)[0]
        if fid == 4:
            count = super().write(frame,timeout)
            if self.refuse_enter is None and self.fail_id != 4:
                self.response(0xa8,0x4d53 if self.bad_enter_cap else CAP_V3,4)
            return count
        if fid == 5:
            assert len(frame)==256 and frame[2]==11 and frame[4]==31 and 0<timeout<=250
            self.writes.append(frame)
            if self.fail_id == 5:
                return 255
            item=self.visibility.pop(0) if self.visibility else self.default_visibility
            if item is None:
                self.current=None
            else:
                self.response(item[0],item[1],5)
            return 256
        return super().write(frame,timeout)


class V3TransportTests(unittest.TestCase):
    def test_independent_entry_without_wallpaper_and_dma_confirmation(self):
        bus=V3Bus();tr=bus.transport()
        tr.connect()
        self.assertEqual(bus.ids(),[0])
        self.assertFalse(tr.armed)
        with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids(),[0])
        nonce=tr.enter_monitor()
        self.assertEqual(nonce,bus.session)
        self.assertTrue(tr.armed)
        self.assertEqual(bus.ids(),[0,4])
        seq=tr.send_snapshot(SystemSnapshot(cpu_pct=12))
        self.assertEqual(seq,bus.seq)
        # ID3 success is processing only, no ID5 visibility query implicit.
        self.assertEqual(bus.ids(),[0,4,1,3,3])
        bus.visibility=[(NO_FRAME,0),(RENDERING,seq),(DMA_COMPLETE,(seq-1)&65535),(DMA_COMPLETE,seq)]
        status=tr.wait_for_frame(seq,max_checks=4)
        self.assertIsNotNone(status)
        self.assertEqual(status.sequence,seq)
        self.assertTrue(status.confirms_dma_for(seq))
        self.assertEqual(bus.ids().count(5),4)
        self.assertEqual(bus.ids().count(1),1)
        tr.exit_monitor()
        self.assertEqual(bus.ids()[-1],2)
        self.assertFalse(tr.armed)
        bus.default_visibility=(UNARMED,0)
        self.assertEqual(tr.read_visibility().status,UNARMED)

    def test_rejects_v1_and_v2_capability_before_entry(self):
        for old in (0x4d52,0x4d53):
            bus=V3Bus();bus.cap=old;tr=bus.transport()
            with self.assertRaises(MonitorTransportError):tr.connect()
            with self.assertRaises(MonitorTransportError):tr.enter_monitor()
            self.assertEqual(bus.ids(),[0])
        bus=V3Bus();bus.bad_enter_cap=True;tr=bus.transport();tr.connect()
        with self.assertRaises(MonitorTransportError):tr.enter_monitor()
        self.assertFalse(tr.armed)
        self.assertEqual(bus.ids(),[0,4])

    def test_v2_hash_and_simulation_permit_mismatch_block_before_wire(self):
        bus=V3Bus()
        for bad in (
            dataclasses.replace(bus.permit,authorized=False),
            dataclasses.replace(bus.permit,candidate_sha256=None),
            dataclasses.replace(bus.permit,candidate_sha256="0"*64),
            dataclasses.replace(bus.permit,candidate_sha256="38288aeb3a02d3d3f6cbce7a37919b076472bbc4a88ba3f7d9d2281bc8dc55e7"),
            dataclasses.replace(bus.permit,fixture="native-preserving-monitor-v2-mock"),
        ):
            with self.assertRaises(MonitorTransportError):bus.transport(bad)
        self.assertEqual(bus.writes,[])

    def test_wait_requires_latest_processed_sequence_before_any_status_write(self):
        bus=V3Bus();tr=bus.transport();tr.connect();tr.enter_monitor()
        with self.assertRaises(MonitorTransportError):tr.wait_for_frame(0)
        seq=tr.send_snapshot(SystemSnapshot());before=bus.ids()
        with self.assertRaises(MonitorTransportError):tr.wait_for_frame((seq+1)&65535)
        self.assertEqual(bus.ids(),before)

    def test_visibility_pending_and_other_sequence_are_not_completion(self):
        bus=V3Bus();tr=bus.transport();tr.connect();tr.enter_monitor();seq=tr.send_snapshot(SystemSnapshot())
        bus.visibility=[(NO_FRAME,0),(RENDERING,seq),(DMA_COMPLETE,(seq-1)&65535)]
        self.assertIsNone(tr.wait_for_frame(seq,max_checks=3))
        self.assertTrue(tr.armed)
        self.assertEqual(bus.ids().count(1),1)
        self.assertEqual(bus.ids().count(5),3)

    def test_native_disarm_visibility_stops_without_reenter(self):
        bus=V3Bus();tr=bus.transport();tr.connect();tr.enter_monitor();seq=tr.send_snapshot(SystemSnapshot())
        bus.visibility=[(RENDERING,seq),(UNARMED,0)]
        with self.assertRaises(MonitorTransportError):tr.wait_for_frame(seq,max_checks=5)
        self.assertFalse(tr.armed)
        before=bus.ids()
        with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids(),before)
        self.assertEqual(bus.ids().count(4),1)
        self.assertEqual(bus.ids().count(1),1)

    def test_visibility_read_does_not_refresh_stale_window(self):
        bus=V3Bus();tr=bus.transport();tr.connect();tr.enter_monitor()
        bus.sleep(14)
        self.assertEqual(tr.read_visibility().status,NO_FRAME)
        bus.sleep(2)
        self.assertFalse(tr.armed)
        before=bus.ids()
        with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids(),before)

    def test_visibility_for_unknown_lease_or_bad_value_rejected(self):
        for result in ((DMA_COMPLETE,0),(UNARMED,1),(NO_FRAME,2)):
            bus=V3Bus();tr=bus.transport();tr.connect()
            bus.default_visibility=result
            with self.assertRaises(MonitorTransportError):tr.read_visibility()
            self.assertFalse(tr.connected)
            self.assertEqual(bus.ids(),[0,5])

    def test_missing_visibility_ack_fails_closed_no_mutation_replay(self):
        bus=V3Bus();tr=bus.transport();tr.connect();tr.enter_monitor()
        bus.default_visibility=None
        with self.assertRaises(MonitorTransportError):tr.read_visibility()
        self.assertFalse(tr.armed);self.assertFalse(tr.connected)
        self.assertEqual(bus.ids().count(5),1)
        self.assertEqual(bus.ids().count(4),1)
        with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids().count(1),0)

if __name__=="__main__":unittest.main()
