"""Fake-only V3 public runtime tests; no actual device import/open."""
import contextlib
import dataclasses
import io
import sys
import unittest
from unittest.mock import patch
from rainy75v2_monitor import v3_runtime as r
from rainy75v2_monitor.monitor_transport import E4_QUERY, MonitorTransportError
from rainy75v2_monitor.monitor_transport_v3_serial import install_serial_polling
from rainy75v2_monitor.protocol import build_be1a
from rainy75v2_monitor.snapshot import SystemSnapshot
from test_monitor_transport_v3_serial import CachedBus
from test_monitor_transport_v3_mock import V3Bus

class FakeHid:
    def __init__(self,p,bus):
        self.p=p;self.bus=bus;self.open_calls=[];self.multiple=False;self.boot=False
        self.closed=False
    def enumerate(self,vid,pid):
        if pid in (0x3078,0x3079):return [{}] if self.boot else []
        row=dict(vendor_id=r.VID,product_id=r.PID,usage_page=r.PAGE,usage=r.USAGE,
                 interface_number=r.IFACE,release_number=r.RELEASE,path=self.p.path,serial_number=self.p.serial)
        return [row,row] if self.multiple else [row]
    def device(self):return self
    def open_path(self,p):self.open_calls.append(p)
    def get_serial_number_string(self):return self.p.serial
    def set_nonblocking(self,a):pass
    def close(self):self.closed=True
    def write(self,report):
        assert report[0]==0 and len(report)==257
        return self.bus.write(report[1:],100)+1
    def read(self,n,timeout_ms):
        raw=self.bus.read(timeout_ms)
        return list(raw) if raw else []

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.p=r.InstallAssertion(b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#mock","mock-sn",
          r.V3_MODEL_SHA256,r.MAIN_089_SHA256,"full-image-readback","mock independent record",r.ASSERTION,120)
    def with_fake(self,bus):
        fake=FakeHid(self.p,bus)
        stack=contextlib.ExitStack()
        stack.enter_context(patch.dict(sys.modules,{"hid":fake}))
        stack.enter_context(patch.object(r.sys,"platform","win32"))
        stack.enter_context(patch.object(r,"_wobhub_closed"))
        stack.enter_context(patch.object(r,"_location",return_value=(("mock-location",),"mock-container")))
        stack.enter_context(patch.object(r,"_read_windows_caps",return_value=(r.VID,r.PID,r.PAGE,r.USAGE,257,257,self.p.serial)))
        self.addCleanup(stack.close)
        return fake
    def open(self,bus):
        t=r._open_live(self.p,explicit_live=True)
        t._clock=bus.clock;t._sleep=bus.sleep
        self.addCleanup(t.close)
        return t
    def test_default_dry_run_no_hid_available(self):
        with patch.dict(sys.modules,{"hid":None}),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(r.main([]),0)
            self.assertIn('"device_output": false',out.getvalue())
    def test_missing_assertion_or_flag_before_import(self):
        with patch.dict(sys.modules,{"hid":None}):
            with self.assertRaises(MonitorTransportError):r._open_live(self.p)
            for key,bad in (("installed_sha256","0"*64),("main_sha256","0"*64),("confirmation","yes"),
                            ("method","reported version"),("verification_ref",""),("path",b"mock"),("serial","")):
                with self.assertRaises(MonitorTransportError):r._open_live(dataclasses.replace(self.p,**{key:bad}),explicit_live=True)
    def test_nonunique_boot_and_wrong_geometry_preopen(self):
        fake=self.with_fake(V3Bus())
        fake.multiple=True
        with self.assertRaises(MonitorTransportError):r._open_live(self.p,explicit_live=True)
        fake.multiple=False;fake.boot=True
        with self.assertRaises(MonitorTransportError):r._open_live(self.p,explicit_live=True)
        fake.boot=False
        with patch.object(r,"_read_windows_caps",return_value=(r.VID,r.PID,r.PAGE,r.USAGE,65,65,self.p.serial)):
            with self.assertRaises(MonitorTransportError):r._open_live(self.p,explicit_live=True)
        self.assertFalse(fake.open_calls);self.assertFalse(fake.bus.writes)
    def test_old_capability_no_entry_or_arbitrary_frames(self):
        bus=V3Bus();bus.cap=0x4d53;fake=self.with_fake(bus);t=self.open(bus)
        with self.assertRaises(MonitorTransportError):install_serial_polling(t)
        with self.assertRaises(MonitorTransportError):t._io.write_report(build_be1a(11,4),100)
        with self.assertRaises(MonitorTransportError):t.connect()
        with self.assertRaises(MonitorTransportError):t.enter_monitor()
        self.assertEqual(bus.ids(),[0])
    def test_thirteen_exact_samples_and_exit(self):
        bus=CachedBus(busy=True,old_dma=True,delayed_fifo=True);fake=self.with_fake(bus)
        t=self.open(bus);t.connect();t.enter_monitor()
        count=[]
        r._run(t,lambda **kw:SystemSnapshot(),samples=13,clock=bus.clock,sleep=bus.sleep,
               on_sample=lambda i,s,v:count.append((i,s,v.sequence)))
        self.assertEqual(len(count),13)
        self.assertTrue(all(a==b for _,a,b in count))
        self.assertEqual(bus.ids().count(1),13);self.assertEqual(bus.ids().count(4),1)
        t.exit_monitor();self.assertEqual(bus.ids().count(2),1)
    def test_changed_location_no_new_report(self):
        bus=V3Bus();self.with_fake(bus);t=self.open(bus);t.connect();t.enter_monitor()
        before=bus.ids()
        with patch.object(r,"_location",return_value=(("different",),"mock-container")):
            with self.assertRaises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
        self.assertEqual(bus.ids(),before)
    def test_permanent_mismatch_no_replay(self):
        bus=CachedBus(mismatch=True);self.with_fake(bus);t=self.open(bus);t.connect();t.enter_monitor()
        with self.assertRaises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
        self.assertFalse(t.armed)
        self.assertEqual(bus.ids().count(1),1);self.assertEqual(bus.ids().count(3),1)
        self.assertEqual(bus.ids().count(4),1)

if __name__=="__main__":unittest.main()
