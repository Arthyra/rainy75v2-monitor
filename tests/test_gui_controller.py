"""Independent fake-only GUI tests. No actual HID module is imported."""
import dataclasses
import threading
import time
import unittest
from unittest.mock import patch
from rainy75v2_monitor import gui_controller as g
from rainy75v2_monitor import v3_runtime as r
from rainy75v2_monitor.snapshot import SystemSnapshot

class Confirmed:
    def __init__(self,seq):self.sequence=seq
    def confirms_dma_for(self,seq):return seq==self.sequence

class Fake:
    def __init__(self,wait=None,fail=None):
        self.connected=False;self.armed=False;self.calls=[]
        self.wait=wait;self.fail=fail;self.inflight=False
        self.at_dma=threading.Event();self.seq=0
    def connect(self):
        self.calls.append("connect");self.connected=True
    def enter_monitor(self):
        self.calls.append("enter");self.armed=True
    def send_snapshot(self,snapshot):
        self.calls.append("send");self.seq+=1;return self.seq
    def wait_for_frame(self,seq,**kwargs):
        self.calls.append("dma");self.inflight=True;self.at_dma.set()
        try:
            if self.wait is not None and not self.wait.wait(3):raise TimeoutError("fixture not released")
            if self.fail=="native":
                self.armed=False;raise RuntimeError("native disarm")
            if self.fail=="usb":
                self.armed=False;self.connected=False;raise OSError("USB unplugged")
            return Confirmed(seq)
        finally:self.inflight=False
    def exit_monitor(self):
        assert not self.inflight
        self.calls.append("exit");self.armed=False
    def close(self):
        assert not self.inflight
        self.calls.append("close");self.connected=False;self.armed=False

def wait_for(pred,timeout=3):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if pred():return True
        time.sleep(.002)
    return pred()

def permit():
    return r.InstallAssertion(b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#mock","fake",
        r.V3_MODEL_SHA256,r.MAIN_089_SHA256,"verified-program-and-full-byte-verify",
        "synthetic fixture, not actual proof",r.ASSERTION,120)

class GUIControllerIndependentTests(unittest.TestCase):
    def start(self,fake,collector=lambda **kw:SystemSnapshot(cpu_pct=12)):
        c=g.Controller(collector=collector,live_open=lambda *a,**k:fake,platform="win32")
        c.start_live(permit(),confirmed=True)
        self.addCleanup(lambda:(c.stop(),wait_for(lambda:not c.busy),c.poll()))
        return c
    def settle(self,c):
        self.assertTrue(wait_for(lambda:not c.busy));c.poll()
    def test_stop_during_collection_no_telemetry(self):
        collecting=threading.Event();release=threading.Event();f=Fake()
        def collect(**kw):
            self.assertFalse(kw["read_keyboard"]);collecting.set();release.wait(3)
            return SystemSnapshot(cpu_pct=12)
        c=self.start(f,collect);self.assertTrue(collecting.wait(2))
        c.stop();self.assertEqual(c.state,g.State.STOPPING)
        self.assertEqual(f.calls,["connect","enter"])
        release.set();self.settle(c)
        self.assertEqual(f.calls,["connect","enter","exit","close"])
        self.assertEqual(c.state,g.State.STOPPED)
    def test_stop_during_dma_wait_finishes_one_before_exit(self):
        release=threading.Event();f=Fake(wait=release)
        c=self.start(f);self.assertTrue(f.at_dma.wait(2));c.stop()
        self.assertEqual(c.state,g.State.STOPPING)
        self.assertNotIn("exit",f.calls);self.assertNotIn("close",f.calls)
        with self.assertRaises(RuntimeError):c.start_live(permit(),confirmed=True)
        release.set();self.settle(c)
        self.assertEqual(f.calls,["connect","enter","send","dma","exit","close"])
        self.assertEqual(c.state,g.State.STOPPED)
    def test_native_disarm_and_usb_disconnect_no_exit_or_retry(self):
        for fail,state in (("native",g.State.DISARMED),("usb",g.State.UNKNOWN)):
            with self.subTest(fail=fail):
                f=Fake(fail=fail);c=self.start(f);self.settle(c)
                self.assertEqual(f.calls,["connect","enter","send","dma","close"])
                self.assertEqual(c.state,state)
                self.assertFalse(c.busy)
    def test_reject_v4_sha_before_fake_open(self):
        called=[]
        c=g.Controller(live_open=lambda *a,**k:called.append(True),platform="win32")
        with self.assertRaises(ValueError):
            c.start_live(dataclasses.replace(permit(),installed_sha256="1"*64),confirmed=True)
        self.assertEqual(called,[])
    def test_old_generation_active_event_ignored(self):
        c=g.Controller(platform="win32")
        c.generation=2;c.state=g.State.STOPPED
        c.events.put(g.Event(1,g.State.STREAMING,"late",SystemSnapshot(cpu_pct=99),123))
        self.assertEqual(c.poll(),[]);self.assertEqual(c.state,g.State.STOPPED)
        self.assertIsNone(c.snapshot)
    def test_final_emitted_while_thread_still_alive_cannot_become_unknown(self):
        c=g.Controller(platform="win32")
        waiting=threading.Event();release=threading.Event()
        def worker(gen,stop,settings):
            c._emit(gen,g.State.STOPPED,"final",final=True);waiting.set();release.wait(3)
        c._start(worker,g.State.CHECKING,"test")
        self.assertTrue(waiting.wait(2));c.poll()
        self.assertEqual(c.state,g.State.STOPPED)
        c.stop()
        release.set();self.settle(c)
        self.assertEqual(c.state,g.State.STOPPED)

if __name__=="__main__":unittest.main()
