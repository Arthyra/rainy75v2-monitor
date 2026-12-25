"""Independent source-interface verification; entirely simulation-only."""
import re
from contextlib import contextmanager
@contextmanager
def raises(kind,match=None):
    try:yield
    except kind as e:
        if match is not None:assert re.search(match,str(e)),str(e)
    else:raise AssertionError("expected exception not raised")
import struct
from rainy75v2_monitor import v3_runtime
from rainy75v2_monitor.monitor_transport import MonitorTransportError, E4_QUERY
from rainy75v2_monitor.monitor_transport_v3_serial import install_serial_polling
from rainy75v2_monitor.snapshot import SystemSnapshot
from test_monitor_transport_v3_serial import CachedBus, initialized
from test_monitor_transport_v3_mock import V3Bus
from test_monitor_transport_v2_mock import ack

class PageOrUSBChange(CachedBus):
    after_first = None
    def write(self, frame, timeout):
        if frame != E4_QUERY:
            fid = struct.unpack_from("<H", frame, 5)[0]
            if self.after_first == "disconnected" and fid == 1:
                raise OSError("mock USB disconnected")
        r = super().write(frame,timeout)
        if self.after_first == "native" and frame != E4_QUERY and fid == 5:
            self.future = ack(0xe3,0)
        return r

def test_native_switch_after_current_dma_stops_runtime_no_remote_exit():
    bus = PageOrUSBChange()
    t=initialized(bus)
    samples=[]
    def processed(i,s,v):
        assert v.confirms_dma_for(s)
        samples.append(s)
        bus.after_first="native"
    with raises(MonitorTransportError,match="native page disarmed"):
        v3_runtime._run(t,lambda **k:SystemSnapshot(),samples=13,
                        clock=bus.clock,sleep=bus.sleep,on_sample=processed)
    assert len(samples)==1
    assert not t.armed
    assert bus.ids().count(4)==1
    assert bus.ids().count(1)==2 # physical switch discovered during second sample, not after.
    assert bus.ids().count(2)==0
    before=bus.ids()
    with raises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
    assert bus.ids()==before

def test_usb_error_after_current_dma_no_replay_and_local_disarm():
    bus=PageOrUSBChange()
    t=initialized(bus)
    samples=[]
    def processed(i,s,v):
        samples.append(s)
        bus.after_first="disconnected"
    with raises(MonitorTransportError):
        v3_runtime._run(t,lambda **k:SystemSnapshot(),samples=13,
                        clock=bus.clock,sleep=bus.sleep,on_sample=processed)
    assert len(samples)==1
    assert not t.armed and not t.connected
    assert bus.ids().count(4)==1
    assert bus.ids().count(1)==1
    assert bus.ids().count(2)==0
    before=bus.ids()
    with raises(MonitorTransportError):t.send_snapshot(SystemSnapshot())
    assert bus.ids()==before

def test_v4_4d56_not_accepted_by_existing_v3_transport():
    bus=V3Bus()
    bus.cap=0x4d56
    t=bus.transport()
    install_serial_polling(t)
    with raises(MonitorTransportError,match="4D54"):
        t.connect()
    assert not t.connected
    with raises(MonitorTransportError):t.enter_monitor()
    assert bus.ids()==[0]

if __name__=="__main__":
    for name,fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn();print("PASS",name)
