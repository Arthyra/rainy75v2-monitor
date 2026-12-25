"""R75M candidate handshake tests; every byte traverses an in-memory fake bus."""
from __future__ import annotations

import dataclasses
import struct
import unittest

from rainy75v2_monitor.monitor_transport import (
    CAP_STATUS, CAP_VALUE, E4_QUERY, MAIN_089_SHA256, MODEL_SHA256,
    MonitorTransportError, SimulatedDevice, SimulatedMonitorTransport,
    SimulatedReportIO, SimulationPermit, strict_monitor_ack,
)
from rainy75v2_monitor.protocol import sum16
from rainy75v2_monitor.snapshot import SystemSnapshot


def ack(status, value, *, sub=0x0d, legacy=False):
    header=bytes.fromhex("bee40e84040000")+bytes((sub,status))+struct.pack("<H",value)
    return header+struct.pack("<H",0x0357 if legacy else sum16(header))+b"\xed"


class FakeBus:
    def __init__(self):
        self.now=100.
        self.device=SimulatedDevice("mock://rainy75/MI_02",0x36b0,0x3075,0xff60,0x61,2,257,257)
        self.permit=SimulationPermit(self.device,MODEL_SHA256,MAIN_089_SHA256,True,True)
        self.writes=[]
        self.responses=[]
        self.current=None
        self.seq=None
        self.capability=(CAP_STATUS,CAP_VALUE)
        self.legacy=False
        self.queue_status=0
        self.gui_status=[2,0xd0]
        self.lose_data_ack=False
        self.bad_gui_seq=False
        self.partial_data=False

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def write(self, frame, timeout):
        assert len(frame)==256 and 0<timeout<=250
        self.writes.append(frame)
        if frame==E4_QUERY:
            self.responses.append(self.current)
        elif frame[4]==31 and frame[5:7]==b"\x00\x00":
            self.current=ack(*self.capability,legacy=self.legacy)
        elif frame[4]==31 and frame[5:7]==b"\x01\x00":
            self.seq=struct.unpack_from("<H",frame,14)[0]
            if self.partial_data:
                return 255
            self.current=None if self.lose_data_ack else ack(self.queue_status,self.seq,legacy=self.legacy)
        elif frame[4]==31 and frame[5:7]==b"\x03\x00":
            status=self.gui_status.pop(0) if len(self.gui_status)>1 else self.gui_status[0]
            self.current=ack(status,(self.seq+1)&65535 if self.bad_gui_seq else self.seq,legacy=self.legacy)
        else:
            raise AssertionError("Unexpected mock output")
        return 256

    def read(self, timeout):
        assert 0<timeout<=250
        return self.responses.pop(0) if self.responses else None

    def transport(self, permit=None, *, attempts=4):
        return SimulatedMonitorTransport(SimulatedReportIO(self.device,self.write,self.read),
            permit or self.permit, clock=self.clock, sleep=self.sleep, attempts=attempts)

    def ids(self, id):
        return sum(f!=E4_QUERY and f[4]==31 and f[5:7]==struct.pack("<H",id) for f in self.writes)


class GateAndTransportTests(unittest.TestCase):
    def test_all_gates_no_probe(self):
        bus=FakeBus()
        for bad in (
            dataclasses.replace(bus.permit,authorized=False),
            dataclasses.replace(bus.permit,verified_candidate=False),
            dataclasses.replace(bus.permit,candidate_sha256="0"*64),
            dataclasses.replace(bus.permit,main_sha256="0"*64),
            dataclasses.replace(bus.permit,device=dataclasses.replace(bus.device,path="mock://wrong")),
        ):
            with self.assertRaises(MonitorTransportError):
                bus.transport(bad)
        for wrong in (
            dataclasses.replace(bus.device,pid=0x3071),
            dataclasses.replace(bus.device,usage=0x62),
            dataclasses.replace(bus.device,interface_number=1),
            dataclasses.replace(bus.device,output_report_bytes=65),
            dataclasses.replace(bus.device,path="physical://HID"),
        ):
            with self.assertRaises(MonitorTransportError):
                SimulatedMonitorTransport(SimulatedReportIO(wrong,bus.write,bus.read),
                    dataclasses.replace(bus.permit,device=wrong))
        with self.assertRaises(MonitorTransportError):
            SimulatedMonitorTransport(bus,bus.permit)
        self.assertEqual(bus.writes,[])

    def test_ack_shape_and_legacy_opt_in(self):
        good=ack(CAP_STATUS,CAP_VALUE)
        self.assertIsNotNone(strict_monitor_ack(good))
        self.assertIsNotNone(strict_monitor_ack(good.ljust(256,b"\x00")))
        self.assertIsNotNone(strict_monitor_ack(b"\x00"+good.ljust(256,b"\x00")))
        self.assertIsNone(strict_monitor_ack(good+b"\x00"))
        self.assertIsNone(strict_monitor_ack(good.ljust(255,b"\x00")+b"x"))
        self.assertIsNone(strict_monitor_ack(ack(CAP_STATUS,CAP_VALUE,sub=12)))
        bad=bytearray(good);bad[8]^=1
        self.assertIsNone(strict_monitor_ack(bytes(bad)))
        legacy=ack(CAP_STATUS,CAP_VALUE,legacy=True)
        self.assertIsNone(strict_monitor_ack(legacy))
        self.assertTrue(strict_monitor_ack(legacy,allow_legacy_089_checksum=True).legacy_fixed_checksum)

    def test_exact_handshake_then_gui_d0(self):
        bus=FakeBus(); tr=bus.transport()
        with self.assertRaises(MonitorTransportError):
            tr.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.writes,[])
        tr.connect(); self.assertTrue(tr.connected)
        tr.connect(); self.assertEqual(bus.ids(0),1)
        seq=tr.send_snapshot(SystemSnapshot(cpu_pct=12))
        self.assertEqual(seq,bus.seq)
        self.assertEqual(bus.ids(1),1)
        self.assertEqual(bus.ids(3),2)  # BUSY then processed
        self.assertTrue(tr.connected)
        bus.sleep(5)
        self.assertEqual(tr.send_snapshot(SystemSnapshot(cpu_pct=0)),(seq+1)&65535)
        self.assertEqual(bus.ids(1),2)

    def test_stock_or_corrupt_capability_refuses_snapshot(self):
        for status,value in ((0,0),(CAP_STATUS,0x1234),(0xA6,CAP_VALUE)):
            bus=FakeBus();bus.capability=(status,value);tr=bus.transport()
            with self.assertRaises(MonitorTransportError):tr.connect()
            self.assertFalse(tr.connected)
            with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
            self.assertEqual(bus.ids(0),1)
            self.assertEqual(bus.ids(1),0)
        bus=FakeBus();bus.legacy=True
        with self.assertRaises(MonitorTransportError):bus.transport().connect()
        tr=bus.transport(dataclasses.replace(bus.permit,allow_legacy_089_checksum=True))
        tr.connect();self.assertTrue(tr.connected)
        tr.send_snapshot(SystemSnapshot())

    def test_ambiguous_or_rejected_snapshot_never_replayed(self):
        for case in ("missing","busy","wrongseq","gui_error","partial"):
            bus=FakeBus();tr=bus.transport();tr.connect()
            if case=="missing":bus.lose_data_ack=True
            if case=="busy":bus.queue_status=2
            if case=="wrongseq":bus.bad_gui_seq=True
            if case=="gui_error":bus.gui_status=[0xd6]
            if case=="partial":bus.partial_data=True
            with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
            self.assertFalse(tr.connected)
            self.assertEqual(bus.ids(1),1)
            old=len(bus.writes)
            with self.assertRaises(MonitorTransportError):tr.connect()
            with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
            self.assertEqual(len(bus.writes),old)
            bus.sleep(15.001)
            bus.lose_data_ack=bus.bad_gui_seq=bus.partial_data=False
            bus.queue_status=0;bus.gui_status=[0xd0]
            tr.connect();tr.send_snapshot(SystemSnapshot())
            self.assertEqual(bus.ids(1),2)
            self.assertEqual(bus.ids(0),2)

    def test_stale_connection_revokes_capability_and_disconnection_local(self):
        bus=FakeBus();tr=bus.transport();tr.connect()
        tr.send_snapshot(SystemSnapshot())
        bus.sleep(15)
        self.assertFalse(tr.connected)
        before=len(bus.writes)
        with self.assertRaises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
        self.assertEqual(len(bus.writes),before)
        tr.connect();tr.send_snapshot(SystemSnapshot())
        before=len(bus.writes)
        tr.disconnect()
        self.assertFalse(tr.connected)
        self.assertEqual(len(bus.writes),before)
        with self.assertRaises(MonitorTransportError):tr.connect()
        bus.sleep(15)
        tr.connect()

    def test_deadline_fails_closed_even_if_mock_returns_ack_late(self):
        bus=FakeBus()
        def delayed(timeout):
            bus.sleep(2)
            return bus.read(timeout)
        tr=SimulatedMonitorTransport(
            SimulatedReportIO(bus.device,bus.write,delayed),bus.permit,
            clock=bus.clock,sleep=bus.sleep,timeout_seconds=.1)
        with self.assertRaises(MonitorTransportError):tr.connect()
        self.assertFalse(tr.connected)
        self.assertEqual(bus.ids(1),0)


if __name__=="__main__":
    unittest.main()
