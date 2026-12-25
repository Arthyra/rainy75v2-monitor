"""Public simulation-only regression for the serialized V3 ACK protocol."""
import dataclasses
import struct
import unittest
from types import SimpleNamespace
from test_monitor_transport_v3_mock import V3Bus
from test_monitor_transport_v2_mock import ack
from rainy75v2_monitor.monitor_transport import E4_QUERY, MonitorTransportError
from rainy75v2_monitor.monitor_transport_v3_serial import install_serial_polling
from rainy75v2_monitor.snapshot import SystemSnapshot

class CachedBus(V3Bus):
    def __init__(self,*,mismatch=False,busy=False,old_dma=False,delayed_fifo=False):
        super().__init__()
        self.cache=None
        self.delay=0
        self.future=None
        self.gui_per_seq={}
        self.vis_per_seq={}
        self.previous=None
        self.mismatch=mismatch
        self.busy=busy
        self.old_dma=old_dma
        self.delayed_fifo=delayed_fifo

    def write(self,frame,timeout):
        if frame==E4_QUERY:
            self.writes.append(frame)
            if self.delay:self.delay-=1
            else:self.cache=self.future
            self.pending.append(self.cache or ack(255,0))
            return 256
        prev=self.cache
        fid=struct.unpack_from("<H",frame,5)[0]
        result=super().write(frame,timeout)
        self.future=self.current
        if fid==3:
            key=self.seq
            self.gui_per_seq[key]=self.gui_per_seq.get(key,0)+1
            if self.mismatch:self.future=ack(0,key)
            elif self.busy and self.gui_per_seq[key]==1:self.future=ack(2,key)
            else:self.future=ack(0xd0,key)
        if fid==5:
            key=self.seq
            self.vis_per_seq[key]=self.vis_per_seq.get(key,0)+1
            if self.old_dma and self.previous is not None and self.vis_per_seq[key]==1:
                self.future=ack(0xe2,self.previous)
            elif self.old_dma and self.vis_per_seq[key]<=2:self.future=ack(0xe1,key)
            else:
                self.future=ack(0xe2,key)
                self.previous=key
        self.delay=5
        self.cache=prev
        if self.delayed_fifo and prev:self.pending.extend([prev,prev])
        return result

def initialized(bus):
    t=bus.transport()
    t._timeout=2.5
    install_serial_polling(t)
    t.connect()
    t.enter_monitor()
    return t

class SerialTests(unittest.TestCase):
    def test_sixteen_samples_wrap_with_stale_cache_and_fifo(self):
        bus=CachedBus(busy=True,old_dma=True,delayed_fifo=True)
        t=initialized(bus)
        t._lease.sequence=65529
        expected=[(65529+i)&65535 for i in range(16)]
        seen=[]
        for i in range(16):
            start=bus.now
            seq=t.send_snapshot(SystemSnapshot())
            self.assertTrue(t.wait_for_frame(seq,max_checks=8).confirms_dma_for(seq))
            seen.append(seq)
            bus.now=start+5.
        self.assertEqual(seen,expected)
        self.assertEqual(bus.ids().count(1),16)
        self.assertEqual(bus.ids().count(4),1)
        self.assertEqual(bus.ids().count(3),32)
        self.assertLessEqual(bus.ids().count(5),48)
        t.exit_monitor()
        self.assertEqual(bus.ids().count(2),1)

    def test_stale_queue_only_one_id3_then_deadline(self):
        bus=CachedBus(mismatch=True)
        t=initialized(bus)
        with self.assertRaisesRegex(MonitorTransportError,"deadline"):t.send_snapshot(SystemSnapshot())
        self.assertFalse(t.armed)
        self.assertEqual(bus.ids().count(3),1)
        self.assertEqual(bus.ids().count(1),1)
        self.assertEqual(bus.ids().count(4),1)
        self.assertAlmostEqual(t.last_snapshot_trace["elapsed_ms"],2500,places=2)

    def test_missing_raw_after_one_e4_no_pile(self):
        bus=V3Bus()
        bus.read=lambda timeout:None
        t=bus.transport()
        install_serial_polling(t)
        with self.assertRaisesRegex(MonitorTransportError,"deadline"):t.connect()
        self.assertEqual(bus.ids(),[0])
        self.assertEqual(bus.writes.count(E4_QUERY),1)
        self.assertFalse(t.connected)

    def test_exact_mock_guard_and_no_old_capability(self):
        bus=V3Bus()
        with self.assertRaises(MonitorTransportError):install_serial_polling(SimpleNamespace())
        t=bus.transport(); t._permit=dataclasses.replace(bus.permit,candidate_sha256="0"*64)
        with self.assertRaises(MonitorTransportError):install_serial_polling(t)
        self.assertFalse(bus.writes)
        t=bus.transport();install_serial_polling(t);bus.cap=0x4d53
        with self.assertRaises(MonitorTransportError):t.connect()
        with self.assertRaises(MonitorTransportError):t.enter_monitor()
        self.assertEqual(bus.ids(),[0])
        bus=V3Bus();t=bus.transport();t.connect()
        with self.assertRaises(MonitorTransportError):install_serial_polling(t)

    def test_explicit_entry_and_visibility_sequence(self):
        bus=CachedBus()
        t=bus.transport();install_serial_polling(t);t.connect()
        with self.assertRaises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids(),[0])
        t.enter_monitor();seq=t.send_snapshot(SystemSnapshot())
        before=bus.ids()
        with self.assertRaises(MonitorTransportError):t.wait_for_frame((seq+1)&65535)
        self.assertEqual(bus.ids(),before)
        self.assertTrue(t.wait_for_frame(seq).confirms_dma_for(seq))
        self.assertEqual(bus.ids().count(1),1)

if __name__=="__main__":unittest.main()
