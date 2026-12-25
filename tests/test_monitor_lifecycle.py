"""Pure and fake-I/O lifecycle tests; no actual device, registry or process access."""
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import contextlib

from rainy75v2_monitor.monitor_lifecycle import ContinuityGuard, SessionInterrupted
from rainy75v2_monitor import v3_runtime as runtime
from rainy75v2_monitor.monitor_transport import MonitorTransportError
from rainy75v2_monitor.snapshot import SystemSnapshot
from rainy75v2_monitor import gui_controller as gui
from rainy75v2_monitor.collectors import psutil_source as source
from test_v3_runtime import FakeHid
from test_monitor_transport_v3_serial import CachedBus

class Clocks:
    def __init__(self):self.m=100.;self.w=1000.;self.bias=700.
    def guard(self):return ContinuityGuard(clock=lambda:self.m,wall=lambda:self.w,
                                          suspend_bias=lambda:self.bias)
    def advance(self,seconds):self.m+=seconds;self.w+=seconds

class ContinuityTests(unittest.TestCase):
    def test_normal_cadence_and_latched_gap(self):
        c=Clocks();g=c.guard()
        for _ in range(360):c.advance(5);g.check()
        c.advance(12)
        with self.assertRaisesRegex(SessionInterrupted,"cadence"):g.check()
        with self.assertRaisesRegex(SessionInterrupted,"cadence"):g.check()

    def test_suspend_even_when_monotonic_and_wall_agree(self):
        c=Clocks();g=c.guard();c.advance(2);c.bias+=.5
        with self.assertRaisesRegex(SessionInterrupted,"sleep/resume"):g.check()

    def test_clock_change_without_sleep_signal(self):
        for offset in (-5,5):
            c=Clocks();g=c.guard();c.advance(5);c.w+=offset
            with self.assertRaisesRegex(SessionInterrupted,"clock discontinuity"):g.check()

    def test_invalid_clock_and_repeated_short_bias(self):
        c=Clocks();g=c.guard()
        c.advance(1);c.bias+=.11;g.check()
        c.advance(1);c.bias+=.11;g.check()
        c.advance(1);c.bias+=.11
        with self.assertRaises(SessionInterrupted):g.check()
        c=Clocks();g=c.guard();c.m=float("nan")
        with self.assertRaises(SessionInterrupted):g.check()

class FakeRuntimeTests(unittest.TestCase):
    def open(self,bus=None):
        bus=bus or CachedBus(busy=True,old_dma=True,delayed_fifo=True)
        p=runtime.InstallAssertion(b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#mock","mock-sn",
          runtime.V3_MODEL_SHA256,runtime.MAIN_089_SHA256,"full-image-readback",
          "synthetic test only",runtime.ASSERTION,1800)
        fake=FakeHid(p,bus)
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(sys.modules,{"hid":fake}))
        stack.enter_context(patch.object(runtime.sys,"platform","win32"))
        guard=stack.enter_context(patch.object(runtime,"_wobhub_closed"))
        stack.enter_context(patch.object(runtime,"_location",return_value=(("mock-location",),"mock-container")))
        stack.enter_context(patch.object(runtime,"_read_windows_caps",return_value=(runtime.VID,runtime.PID,runtime.PAGE,runtime.USAGE,257,257,p.serial)))
        stack.enter_context(patch.object(runtime,"windows_suspend_bias_reader",return_value=None))
        t=runtime._open_live(p,explicit_live=True)
        self.addCleanup(t.close)
        t._clock=bus.clock;t._sleep=bus.sleep
        bias=[0.]
        t._io.continuity=ContinuityGuard(clock=bus.clock,wall=bus.clock,suspend_bias=lambda:bias[0])
        t.connect();t.enter_monitor()
        return t,bus,fake,guard,bias

    def test_sleep_during_collection_never_sends_or_exits(self):
        t,bus,fake,guard,bias=self.open()
        before=bus.ids()
        def collect(**k):
            bus.sleep(4);bias[0]+=1
            return SystemSnapshot(cpu_pct=0)
        with self.assertRaises(SessionInterrupted):
            runtime._run(t,collect,samples=2,clock=bus.clock,sleep=bus.sleep)
        self.assertFalse(t.armed);self.assertEqual(bus.ids(),before)
        with self.assertRaises(MonitorTransportError):t.exit_monitor()
        self.assertEqual(bus.ids(),before)

    def test_identity_loss_latches_even_if_same_descriptor_returns(self):
        t,bus,fake,guard,bias=self.open();before=bus.ids()
        fake.multiple=True
        with self.assertRaises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
        self.assertFalse(t.armed);self.assertFalse(t.connected)
        fake.multiple=False
        with self.assertRaises(MonitorTransportError):t.connect()
        self.assertEqual(bus.ids(),before)

    def test_wobhub_starts_between_operations_latches(self):
        t,bus,fake,guard,bias=self.open()
        before=bus.ids()
        guard.side_effect=MonitorTransportError("close WOBHub")
        with self.assertRaises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
        guard.side_effect=None
        with self.assertRaises(MonitorTransportError):t.connect()
        self.assertFalse(t.connected);self.assertEqual(bus.ids(),before)

    def test_suspend_after_write_blocks_following_ack(self):
        t,bus,fake,guard,bias=self.open()
        old=fake.write
        def write(frame):
            n=old(frame)
            # A successfully submitted telemetry may have reached the device.
            # Suspend while its native write is in flight: never send next ACK query.
            if frame[5]==31 and frame[6:8]==b"\x01\x00":
                bias[0]+=1.
            return n
        fake.write=write
        with self.assertRaises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids().count(1),1)
        self.assertEqual(bus.ids().count(3),0)
        self.assertFalse(t.armed)
        with self.assertRaises(MonitorTransportError):t.exit_monitor()
        self.assertEqual(bus.ids().count(2),0)

    def test_thirty_minute_simulated_session_history_and_trace_bounded(self):
        t,bus,fake,guard,bias=self.open()
        samples=[]
        cpu0=time.process_time()
        runtime._run(t,lambda **k:SystemSnapshot(cpu_pct=0,gpu_pct=None),samples=360,
                     clock=bus.clock,sleep=bus.sleep,
                     on_sample=lambda i,seq,v:samples.append((i,seq,v.sequence)))
        cpu_used=time.process_time()-cpu0
        self.assertEqual(len(samples),360)
        self.assertTrue(all(a==b for _,a,b in samples))
        self.assertEqual(bus.ids().count(1),360)
        self.assertLessEqual(len(t.protocol_traces),128)
        self.assertEqual(bus.ids().count(4),1)
        t.exit_monitor();self.assertEqual(bus.ids().count(2),1)
        print(f"\n360 samples/5s simulated cadence, process CPU {cpu_used:.3f}s (fake bus only)")

class SensorAndQueueTests(unittest.TestCase):
    def test_unknown_rate_after_gap_reset_or_source_loss_zero_is_real(self):
        counts=[SimpleNamespace(bytes_recv=100,bytes_sent=100)]
        clock=[100.]
        with patch.object(source.time,"monotonic",side_effect=lambda:clock[0]), \
             patch.object(source.psutil,"net_io_counters",side_effect=lambda **kw:counts[0]), \
             patch.object(source.psutil,"cpu_percent",return_value=0), \
             patch.object(source.psutil,"virtual_memory",return_value=None), \
             patch.object(source.psutil,"cpu_freq",return_value=None):
            s=source.PsutilCollector()
            first=s.read();self.assertIsNone(first["net_down_bps"])
            clock[0]+=5;z=s.read()
            self.assertEqual(z["net_down_bps"],0);self.assertEqual(z["cpu_pct"],0)
            clock[0]+=20;counts[0]=SimpleNamespace(bytes_recv=500,bytes_sent=500)
            self.assertIsNone(s.read()["net_down_bps"])
            clock[0]+=5;counts[0]=SimpleNamespace(bytes_recv=10,bytes_sent=600)
            reset=s.read();self.assertIsNone(reset["net_down_bps"]);self.assertEqual(reset["net_up_bps"],20)
            clock[0]+=5;counts[0]=None;self.assertIsNone(s.read()["net_up_bps"])
            clock[0]+=5;counts[0]=SimpleNamespace(bytes_recv=20,bytes_sent=650)
            self.assertIsNone(s.read()["net_down_bps"])

    def test_preview_backlog_bounded_and_original_sample_times(self):
        c=gui.Controller();c.generation=1
        clock=[0.]
        with patch.object(gui.time,"monotonic",side_effect=lambda:clock[0]):
            for i in range(10000):
                clock[0]=float(i)
                c._emit(1,gui.State.PREVIEW,"sample",snapshot=SystemSnapshot(cpu_pct=0,gpu_pct=None))
            c._emit(1,gui.State.STOPPED,"final",final=True)
            self.assertLessEqual(c.events.qsize(),128)
            c.poll()
        self.assertEqual(c.state,gui.State.STOPPED)
        self.assertLessEqual(len(c.history._samples),61)
        self.assertEqual(c.history._samples[-1].at,9999)
        self.assertEqual(c.history._samples[-1].cpu,0)
        self.assertEqual(c.history.segments("gpu"),[])

if __name__=="__main__":unittest.main()
