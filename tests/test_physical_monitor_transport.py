"""Real-adapter construction tests with fully mocked hid and descriptor metadata.

No physical device I/O, even on the permitted path.
"""
from dataclasses import replace
import struct
from types import SimpleNamespace

import pytest

from rainy75v2_monitor import physical_monitor_transport as p
from rainy75v2_monitor.monitor_transport import (
    CAP_STATUS,CAP_VALUE,E4_QUERY,MAIN_089_SHA256,MODEL_SHA256,MonitorTransportError,
    SimulatedDevice,SimulationPermit,
)
from rainy75v2_monitor.protocol import sum16
from rainy75v2_monitor.snapshot import SystemSnapshot


_PRODUCTION_GATE=p._require_live_enablement


def ack(status,value,legacy=False):
    h=bytes.fromhex("bee40e840400000d")+bytes([status])+struct.pack("<H",value)
    return (h+struct.pack("<H",0x357 if legacy else sum16(h))+b"\xed").ljust(256,b"\x00")


class MockHid:
    def __init__(self, device):
        self.expected=device
        self.events=[]
        self.frames=[]
        self.response=None
        self.seq=None
        self.capability=(CAP_STATUS,CAP_VALUE)
        self.legacy=False
        self.partial=False
        self.bad_sequence=False
        self.gui_status=0xd0
        self.row=dict(path=device.path,vendor_id=device.vid,product_id=device.pid,
            serial_number=device.serial_number,usage_page=device.usage_page,
            usage=device.usage,interface_number=device.interface_number)
        self.caps=(device.vid,device.pid,device.usage_page,device.usage,
                   device.input_report_bytes,device.output_report_bytes,device.serial_number)
        self.handle_serial=device.serial_number

    def enumerate(self,vid,pid):
        self.events.append(("enumerate",vid,pid))
        return [self.row]

    def device(self):
        self.events.append(("construct",))
        return self

    def open_path(self,path):
        self.events.append(("open",path))

    def get_serial_number_string(self):
        self.events.append(("handle_serial",))
        return self.handle_serial

    def set_nonblocking(self,value):
        self.events.append(("nonblocking",value))

    def write(self,data):
        assert type(data) is bytes and len(data)==257 and data[0]==0
        frame=data[1:]
        self.frames.append(frame)
        if frame==E4_QUERY:
            pass
        elif frame[4:7]==bytes([31,0,0]):
            self.response=ack(*self.capability,legacy=self.legacy)
        elif frame[4:7]==bytes([31,1,0]):
            self.seq=struct.unpack_from("<H",frame,14)[0]
            if self.partial:return 256
            self.response=ack(0,self.seq,legacy=self.legacy)
        elif frame[4:7]==bytes([31,3,0]):
            self.response=ack(self.gui_status,(self.seq+1)&65535 if self.bad_sequence else self.seq,legacy=self.legacy)
        else:
            pytest.fail("unapproved physical frame")
        return 257

    def read(self,length,timeout_ms):
        assert length==257 and 1<=timeout_ms<=250
        self.events.append(("read",timeout_ms))
        return list(self.response or b"")

    def close(self):
        self.events.append(("close",))

    def send_feature_report(self,*args,**kwargs):
        pytest.fail("feature report forbidden")


class MockAuthority:
    def __init__(self, accept=True):
        self.accept=accept
        self.calls=[]
    def verify_and_consume(self,permit):
        self.calls.append(permit)
        return self.accept


@pytest.fixture
def rig(monkeypatch):
    # This path and serial are invented and MUST NEVER be used with real HID.
    d=p.PhysicalDevice(b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#synthetic-test-only","TEST-ONLY-SERIAL")
    proof=p.PhysicalVerification(d,MODEL_SHA256,MAIN_089_SHA256,
        "verified-program-and-full-byte-verify","synthetic install log",0x0d,1024,
        "synthetic capacity log",p.APP_START,0x080c0000,"synthetic erase log",
        p.STOCK_IPS_SHA256,"a"*64,0x080c0000,"synthetic restore log","synthetic backup ref")
    permit=p.PhysicalValidationPermit(proof,"TEST-APPROVAL",100,200,True,p.VALIDATION_SCOPE)
    t=[110.]
    fake=MockHid(d); imported=[];caps=[]
    def mock_import(name):
        assert name=="hid"
        imported.append(name)
        return fake
    def mock_caps(expected):
        assert expected==d
        caps.append(expected)
        return fake.caps
    monkeypatch.setattr(p,"_require_live_enablement",lambda:None)
    # Fully fake Windows environment, including on Linux CI; no global platform patch.
    monkeypatch.setattr(p,"sys",SimpleNamespace(platform="win32"))
    monkeypatch.setattr(p,"time",SimpleNamespace(time=lambda:t[0],monotonic=lambda:t[0],
        sleep=lambda seconds:t.__setitem__(0,t[0]+seconds)))
    monkeypatch.setattr(p.importlib,"import_module",mock_import)
    monkeypatch.setattr(p,"_read_windows_caps",mock_caps)
    monkeypatch.setattr(p,"_active_serials",set())
    monkeypatch.setattr(p,"_used_approvals",set())
    monkeypatch.setattr(p,"_cooldowns",{})
    return SimpleNamespace(device=d,proof=proof,permit=permit,t=t,fake=fake,
                           imported=imported,caps=caps)


def test_no_import_open_on_missing_or_invalid_evidence(rig):
    authority=MockAuthority()
    bad_proofs=[
        replace(rig.proof,installed_candidate_sha256="0"*64),
        replace(rig.proof,installed_verification_method="version"),
        replace(rig.proof,configured_flash_kib=512),
        replace(rig.proof,chip_family=0x0c),
        replace(rig.proof,erase_end_exclusive=0x08080000),
        replace(rig.proof,erase_end_exclusive=0x08100001),
        replace(rig.proof,erase_end_exclusive=0x080d0000),
        replace(rig.proof,recovery_verification_ref=""),
        replace(rig.proof,recovery_verified_end_exclusive=0x08080000),
        replace(rig.proof,user_data_backup_ref=""),
        replace(rig.proof,device=replace(rig.device,serial_number="")),
        replace(rig.proof,device=replace(rig.device,pid=0x3071)),
        replace(rig.proof,device=replace(rig.device,interface_number=1)),
        replace(rig.proof,device=replace(rig.device,input_report_bytes=65)),
    ]
    permits=[replace(rig.permit,verification=x) for x in bad_proofs]
    permits += [replace(rig.permit,explicit_approved=False),
                replace(rig.permit,scope=""),replace(rig.permit,expires_epoch=109),
                replace(rig.permit,expires_epoch=2000),
                SimulationPermit(SimulatedDevice("mock://x",0x36b0,0x3075,0xff60,0x61,2,257,257),
                                 MODEL_SHA256,MAIN_089_SHA256,True,True)]
    for permit in permits:
        with pytest.raises(MonitorTransportError):
            p.PhysicalMonitorTransport.open_confirmed(permit,authority=authority)
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(rig.permit)
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority(False))
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport()
    assert not rig.imported and not rig.caps and not rig.fake.events
    assert not authority.calls


@pytest.mark.parametrize("mismatch",["path","identity","caps","opened_serial"])
def test_descriptor_change_cannot_output(rig,mismatch):
    if mismatch=="path":rig.fake.row["path"]=b"changed"
    if mismatch=="identity":rig.fake.row["serial_number"]="other"
    if mismatch=="caps":rig.fake.caps=rig.fake.caps[:-3]+(65,257,rig.device.serial_number)
    if mismatch=="opened_serial":rig.fake.handle_serial="other"
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    assert rig.imported==["hid"] and not rig.fake.frames
    if mismatch=="opened_serial":
        assert ("close",) in rig.fake.events
    else:
        assert not any(x[0]=="open" for x in rig.fake.events)


def test_mock_real_adapter_connect_and_exact_report_id(rig):
    tr=p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    assert rig.caps==[rig.device]
    assert ("open",rig.device.path) in rig.fake.events
    assert rig.fake.frames==[]
    with pytest.raises(MonitorTransportError):
        tr.send_snapshot(SystemSnapshot())
    # Premature ID1 attempt closes conservatively; get a fresh permit.
    assert ("close",) in rig.fake.events
    rig.t[0]+=15.1
    tr=p.PhysicalMonitorTransport.open_confirmed(replace(rig.permit,authorization_ref="TEST-SECOND"),authority=MockAuthority())
    tr.connect()
    assert tr.connected
    assert tr.send_snapshot(SystemSnapshot(cpu_pct=1))==rig.fake.seq
    ids=[f[5] for f in rig.fake.frames if f!=E4_QUERY]
    assert ids==[0,1,3]
    before=len(rig.fake.frames)
    tr.disconnect()
    assert not tr.connected and len(rig.fake.frames)==before
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())


@pytest.mark.parametrize("failure",["wrong-cap","legacy-denied","partial","wrong-seq","gui-reject"])
def test_fail_closed_and_never_replay(rig,failure):
    tr=p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    if failure=="wrong-cap":rig.fake.capability=(CAP_STATUS,0)
    if failure=="legacy-denied":rig.fake.legacy=True
    if failure in ("wrong-cap","legacy-denied"):
        with pytest.raises(MonitorTransportError):tr.connect()
        assert not any(f!=E4_QUERY and f[5]==1 for f in rig.fake.frames)
    else:
        tr.connect()
        if failure=="partial":rig.fake.partial=True
        if failure=="wrong-seq":rig.fake.bad_sequence=True
        if failure=="gui-reject":rig.fake.gui_status=0xd6
        with pytest.raises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
        assert sum(f!=E4_QUERY and f[5]==1 for f in rig.fake.frames)==1
    assert not tr.connected and ("close",) in rig.fake.events
    n=len(rig.fake.frames)
    with pytest.raises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(replace(rig.permit,authorization_ref="TEST-NEW"),authority=MockAuthority())
    assert len(rig.fake.frames)==n


def test_legacy_requires_explicit_opt_in_and_permit_expires(rig):
    permit=replace(rig.permit,allow_legacy_089_checksum=True)
    rig.fake.legacy=True
    tr=p.PhysicalMonitorTransport.open_confirmed(permit,authority=MockAuthority())
    tr.connect()
    tr.send_snapshot(SystemSnapshot())
    rig.t[0]=permit.expires_epoch
    n=len(rig.fake.frames)
    with pytest.raises(MonitorTransportError):tr.send_snapshot(SystemSnapshot())
    assert not tr.connected and len(rig.fake.frames)==n and ("close",) in rig.fake.events


def test_explicit_disconnect_does_not_close_inflight_io(rig):
    tr=p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    assert tr._lock.acquire(False)
    try:
        with pytest.raises(MonitorTransportError):tr.disconnect()
        assert ("close",) not in rig.fake.events
    finally:
        tr._lock.release()
    tr.disconnect()
    assert ("close",) in rig.fake.events


def test_old_closed_object_cannot_release_new_active_handle(rig):
    first=p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    first.disconnect()
    rig.t[0]+=15.1
    second=p.PhysicalMonitorTransport.open_confirmed(
        replace(rig.permit,authorization_ref="TEST-NEXT"),authority=MockAuthority())
    first.disconnect()
    assert rig.device.serial_number in p._active_serials
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(
            replace(rig.permit,authorization_ref="TEST-THIRD"),authority=MockAuthority())
    second.disconnect()


def test_ambiguous_close_blocks_future_open(rig,monkeypatch):
    tr=p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    def bad_close():
        raise OSError("simulated close failed")
    monkeypatch.setattr(rig.fake,"close",bad_close)
    with pytest.raises(OSError):tr.disconnect()
    rig.t[0]+=20
    assert p._cooldowns[rig.device.serial_number]==float("inf")
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(
            replace(rig.permit,authorization_ref="TEST-SECOND"),authority=MockAuthority())


def test_production_hard_interlock_precedes_authority_and_import(rig,monkeypatch):
    monkeypatch.setattr(p,"_require_live_enablement",_PRODUCTION_GATE)
    authority=MockAuthority()
    with pytest.raises(MonitorTransportError,match="physical transport is disabled"):
        p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=authority)
    assert not authority.calls and not rig.imported and not rig.caps and not rig.fake.events


def test_non_windows_gate_cannot_import_hid(rig,monkeypatch):
    monkeypatch.setattr(p,"sys",SimpleNamespace(platform="linux"))
    with pytest.raises(MonitorTransportError):
        p.PhysicalMonitorTransport.open_confirmed(rig.permit,authority=MockAuthority())
    assert not rig.imported and not rig.fake.frames
