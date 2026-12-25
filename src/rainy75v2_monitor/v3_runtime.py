"""Experimental Windows wired V3 RAM monitor; default is no-device dry run.

A user-provided independent installed-image assertion is required before
any HID import. It is provenance supplied by the operator, NOT proof from
this runtime. No flashing, probing unknown/stock firmware, or arbitrary HID.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import json
import re
import struct
import subprocess
import sys
import time
from types import MethodType
from collections import deque

from .monitor_transport import E4_QUERY, MAIN_089_SHA256, MonitorTransportError
from .monitor_transport_v3_mock import V3_MODEL_SHA256, SimulatedNativeMonitorV3, build_enter_frame
from . import monitor_transport_v3_serial as serial
from .protocol import build_be1a
from .telemetry import build_offline_envelope, OfflineTelemetrySession
from .snapshot import SystemSnapshot
from .monitor_lifecycle import ContinuityGuard, windows_suspend_bias_reader, SessionInterrupted

VID,PID,PAGE,USAGE,IFACE=0x36b0,0x3075,0xff60,0x61,2
RELEASE=0x59
ASSERTION="I independently verified the installed V3 IPS image and original main 0.89"
_active=None
def require(ok,message):
    if not ok:raise MonitorTransportError(message)

@dataclass(frozen=True)
class InstallAssertion:
    path: bytes
    serial: str
    installed_sha256: str
    main_sha256: str
    method: str
    verification_ref: str
    confirmation: str
    duration_seconds: int
    allow_legacy_089_checksum: bool=False

    def meets_gate(self):
        return (
          type(self.path) is bytes and b"\0" not in self.path and
          self.path.lower().startswith((b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#",b"\\\\?\\hid#vid_36b0&pid_3075&mi_02&")) and
          type(self.serial) is str and bool(self.serial.strip()) and
          self.installed_sha256==V3_MODEL_SHA256 and self.main_sha256==MAIN_089_SHA256 and
          self.method in ("full-image-readback","verified-program-and-full-byte-verify") and
          type(self.verification_ref) is str and bool(self.verification_ref.strip()) and
          self.confirmation==ASSERTION and type(self.duration_seconds) is int and 15<=self.duration_seconds<=1800 and
          type(self.allow_legacy_089_checksum) is bool)

def _location():
    script=r"""
$p=@(Get-PnpDevice -PresentOnly | Where-Object {$_.InstanceId -like 'USB\VID_36B0&PID_3075\*'})
if($p.Count-ne 1 -or $p[0].Status-ne 'OK'){throw 'normal USB identity not unique/OK'}
$props=Get-PnpDeviceProperty -InstanceId $p[0].InstanceId -KeyName 'DEVPKEY_Device_LocationPaths','DEVPKEY_Device_ContainerId' -ErrorAction Stop
[ordered]@{paths=@(($props|Where-Object {$_.KeyName -eq 'DEVPKEY_Device_LocationPaths'}).Data);container=[string](($props|Where-Object {$_.KeyName -eq 'DEVPKEY_Device_ContainerId'}).Data)}|ConvertTo-Json -Compress
"""
    p=subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",script],
                     capture_output=True,text=True,encoding="utf8",errors="replace",check=True,timeout=12)
    data=json.loads(p.stdout)
    require(bool(data["paths"]) and bool(data["container"]),"physical location unavailable")
    return tuple(sorted(data["paths"])),data["container"].lower()

def _wobhub_closed():
    p=subprocess.run(["tasklist","/FI","IMAGENAME eq WOBHub.exe","/FO","CSV","/NH"],
                     capture_output=True,text=True,errors="replace",check=True,timeout=8)
    require("wobhub.exe" not in p.stdout.lower(),"close WOBHub before live monitoring")

def _check_descriptor(module,p,*,metadata=False,location=None,caps=None):
    rows=[r for r in module.enumerate(VID,PID) if (r.get("usage_page"),r.get("usage"),r.get("interface_number"))==(PAGE,USAGE,IFACE)]
    require(len(rows)==1,"wired vendor collection not unique")
    require(not module.enumerate(VID,0x3078) and not module.enumerate(VID,0x3079),"boot device present")
    row=rows[0]
    values=tuple(row.get(k) for k in ("vendor_id","product_id","usage_page","usage","interface_number","release_number","path","serial_number"))
    require(values==(VID,PID,PAGE,USAGE,IFACE,RELEASE,p.path,p.serial),"selected wired descriptor does not match")
    if metadata:
        # A separate candidate runtime passes its own gated reader here.
        require((caps or _read_windows_caps)(p)==(VID,PID,PAGE,USAGE,257,257,p.serial),"exact descriptor geometry/serial mismatch")
        current=_location()
        require(location is None or current==location,"physical USB location changed")
        return current

def _read_windows_caps(expected: InstallAssertion) -> tuple[int,int,int,int,int,int,str]:
    """V3-gated exact-path descriptor read; see _windows_caps."""
    require(type(expected) is InstallAssertion and expected.meets_gate(), "independent installed-image assertion required")
    return _windows_caps(expected.path)

def _windows_caps(path: bytes) -> tuple[int,int,int,int,int,int,str]:
    """Metadata-only exact-path recheck after authorization, no reports.

    Open a zero-access handle only to read HID attributes, HIDP_CAPS and
    serial; always close it before opening the HIDAPI transport handle.
    The caller must gate its own installed-image assertion first.
    """
    if sys.platform != "win32":
        raise MonitorTransportError("Windows-only descriptor validation")
    import ctypes as c
    from ctypes import wintypes as w
    class Attr(c.Structure):
        _fields_=[("size",w.ULONG),("vid",w.USHORT),("pid",w.USHORT),("version",w.USHORT)]
    class Caps(c.Structure):
        _fields_=[("usage",w.USHORT),("page",w.USHORT),("in_size",w.USHORT),
                  ("out_size",w.USHORT),("feature_size",w.USHORT),("rest",w.USHORT*27)]
    k=c.WinDLL("kernel32",use_last_error=True)
    h=c.WinDLL("hid",use_last_error=True)
    def bind(lib,name,restype,*args):
        f=getattr(lib,name);f.restype=restype;f.argtypes=args;return f
    open_file=bind(k,"CreateFileW",w.HANDLE,w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE)
    close=bind(k,"CloseHandle",w.BOOL,w.HANDLE)
    attrs=bind(h,"HidD_GetAttributes",w.BOOL,w.HANDLE,c.POINTER(Attr))
    prep=bind(h,"HidD_GetPreparsedData",w.BOOL,w.HANDLE,c.POINTER(c.c_void_p))
    free=bind(h,"HidD_FreePreparsedData",w.BOOL,c.c_void_p)
    caps_fn=bind(h,"HidP_GetCaps",c.c_long,c.c_void_p,c.POINTER(Caps))
    serial=bind(h,"HidD_GetSerialNumberString",w.BOOL,w.HANDLE,c.c_void_p,w.ULONG)
    handle=open_file(path.decode("ascii"),0,3,None,3,0,None)
    if handle in (None,c.c_void_p(-1).value):
        raise MonitorTransportError("could not recheck exact HID descriptor")
    try:
        a=Attr();a.size=c.sizeof(a)
        if not attrs(handle,c.byref(a)):
            raise MonitorTransportError("HID attributes unavailable")
        p=c.c_void_p()
        if not prep(handle,c.byref(p)):
            raise MonitorTransportError("HID descriptor unavailable")
        try:
            cap=Caps()
            if caps_fn(p,c.byref(cap))!=0x110000:
                raise MonitorTransportError("HID caps unavailable")
        finally:
            free(p)
        buf=c.create_unicode_buffer(256)
        if not serial(handle,buf,c.sizeof(buf)):
            raise MonitorTransportError("stable serial unavailable; physical gate closed")
        return a.vid,a.pid,cap.page,cap.usage,cap.in_size,cap.out_size,buf.value
    finally:
        close(handle)



class _Boundary:
    # Extra read-only OP31 IDs a separate candidate subclass may send; V3 has none.
    OWNER_QUERY_IDS=()
    def __init__(self,module,p,handle,location,deadline,caps=None):
        self.module,self.permit,self.handle,self.location,self.deadline=module,p,handle,location,deadline
        self.caps=caps
        self.owner=None
        self.cap_attempted=self.enter_attempted=False
        self.last_id1_sequence=None
        self.continuity=ContinuityGuard(suspend_bias=windows_suspend_bias_reader())
        self.last_process_check=None

    def _guard(self,*,write=False,metadata=False):
        try:
            self.continuity.check()
            require(_active is self and self.handle is not None and time.monotonic()<self.deadline,
                    "closed or expired live transport")
            # Always check at operation entry; recheck during a slow serialized
            # exchange at most once per second before transmitting another report.
            if metadata or (write and (self.last_process_check is None or
                    time.monotonic()-self.last_process_check>=1.0)):
                try:_wobhub_closed()
                except Exception:
                    self.continuity.invalidate("WOBHub conflict or process check unavailable")
                    raise
                self.last_process_check=time.monotonic()
            try:
                _check_descriptor(self.module,self.permit,metadata=metadata,
                                  location=self.location if metadata else None,caps=self.caps)
            except Exception:
                self.continuity.invalidate("wired device identity no longer verified")
                raise
            self.continuity.check()
        except Exception as e:
            self.continuity.invalidate("device identity/process/continuity check failed")
            if self.owner is not None:self.owner._uncertain()
            raise SessionInterrupted(self.continuity.reason) from e

    def write_report(self,frame,timeout_ms):
        self._guard(write=True)
        require(type(frame) is bytes and len(frame)==256 and 1<=timeout_ms<=250,"invalid report")
        if frame!=E4_QUERY:
            fid=struct.unpack_from("<H",frame,5)[0]
            if fid==0:
                require(not self.cap_attempted and frame==build_be1a(31,0),"only one explicit capability probe")
                self.cap_attempted=True
            elif fid in self.OWNER_QUERY_IDS:
                require(frame==build_be1a(31,fid),"read-only candidate query only")
            elif fid==4:
                require(self.owner.connected and not self.enter_attempted and frame==build_enter_frame(struct.unpack_from("<I",frame,8)[0]),"only one explicit V3 ENTER")
                self.enter_attempted=True
            elif fid==1:
                seq=struct.unpack_from("<H",frame,14)[0]
                require(self.owner.armed and self.owner._lease is not None
                        and struct.unpack_from("<I",frame,16)[0]==self.owner._lease.session
                        and seq==((self.owner._lease.sequence-1)&65535)
                        and (self.last_id1_sequence is None or seq==((self.last_id1_sequence+1)&65535))
                        and frame==build_offline_envelope(frame[8:64]),"next same-session valid telemetry only")
                self.last_id1_sequence=seq
            elif fid==5:
                require(self.owner.armed and type(getattr(self.owner,"_last_processed_sequence",None)) is int
                        and frame==build_be1a(31,5),"latest processed sequence required")
            elif fid in (2,3):
                require(self.owner.connected and self.owner._lease is not None and frame==build_be1a(31,fid),"active lease required")
            else:raise MonitorTransportError("unapproved frame type")
        started=time.monotonic()
        n=self.handle.write(b"\x00"+frame)
        self.continuity.check()
        require(type(n) is int and n==257 and (time.monotonic()-started)*1000<=timeout_ms,
                "partial or late write; delivery uncertain")
        return 256

    def read_report(self,timeout_ms):
        self._guard()
        require(1<=timeout_ms<=250,"invalid read timeout")
        raw=bytes(self.handle.read(257,timeout_ms=timeout_ms))
        self.continuity.check()
        return raw or None

class _LiveV3Transport(SimulatedNativeMonitorV3):
    """Separate physical type; the public mock installer still rejects it."""
    def __init__(self,*a,**k):raise MonitorTransportError("explicit gated opener required")
    @staticmethod
    def _valid(io,permit):
        return (type(io) is _Boundary and _active is io and io.permit is permit and
                type(permit) is InstallAssertion and permit.meets_gate() and
                io.handle is not None and time.monotonic()<io.deadline)
    def _enter_lock(self):
        super()._enter_lock()
        try:
            self._io._guard(metadata=True)
        except BaseException:
            self._lock.release()
            raise
    def check_continuity(self):
        """Owner-only, read clocks; no device report or automatic re-entry."""
        try:self._io.continuity.check()
        except SessionInterrupted:
            self._uncertain()
            raise

    def close(self):
        global _active
        require(self._lock.acquire(blocking=False),"operation in flight")
        try:
            if _active is self._io:
                try:self._io.handle.close()
                finally:
                    self._io.handle=None
                    _active=None
                    self._disarm();self._capability=False
        finally:self._lock.release()

def _open_live(p,*,explicit_live=False):
    global _active
    require(explicit_live is True and type(p) is InstallAssertion and p.meets_gate(),
            "independent installed-image assertion and explicit live flag required")
    require(sys.platform=="win32","experimental live mode is Windows wired only")
    require(_active is None,"one live transport per process")
    _wobhub_closed()
    import hid
    location=_check_descriptor(hid,p,metadata=True)
    handle=hid.device()
    try:
        handle.open_path(p.path)
        require(handle.get_serial_number_string()==p.serial,"opened serial mismatch")
        handle.set_nonblocking(False)
        boundary=_Boundary(hid,p,handle,location,time.monotonic()+p.duration_seconds)
        _active=boundary
        result=object.__new__(_LiveV3Transport)
        boundary.owner=result
        SimulatedNativeMonitorV3.__init__(result,boundary,p,timeout_seconds=2.5,attempts=7)
        # Same pure serial algorithm as mock, applied only by this separate,
        # verified actual boundary (never by widening the mock install guard).
        for fn in (serial.connect,serial.enter_monitor,serial.send_snapshot,
                   serial.read_visibility,serial.wait_for_frame,serial.exit_monitor):
            setattr(result,fn.__name__,MethodType(fn,result))
        result.protocol_traces=deque(maxlen=128)
        result.last_snapshot_trace=None;result._last_confirmed_dma=None
        return result
    except BaseException:
        _active=None
        handle.close()
        raise

def _run(t,collector,*,samples,clock=time.monotonic,sleep=time.sleep,on_sample=None):
    require(type(samples) is int and 1<=samples<=360,"bounded sample count required")
    check=getattr(t,"check_continuity",lambda:None)
    for index in range(samples):
        check()
        require(t.armed,"monitor lease no longer active")
        start=clock()
        snapshot=collector(hwinfo_gadget=True,lhm_url=None,read_keyboard=False,
                           cpu_sample_interval=.25 if index==0 else None)
        check()
        require(t.armed,"monitor lease expired during collection")
        seq=t.send_snapshot(snapshot)
        status=t.wait_for_frame(seq,max_checks=8,interval=.10)
        require(status is not None and status.confirms_dma_for(seq),"DMA completion missing; stop")
        check()
        if on_sample:on_sample(index,seq,status)
        if index+1<samples:sleep(max(0.,5.-(clock()-start)))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="EXPERIMENTAL live RAM-only operation; no firmware flashing")
    parser.add_argument("--serial")
    parser.add_argument("--path",help="Exact Windows HID path including MI_02")
    parser.add_argument("--installed-sha256")
    parser.add_argument("--main-sha256")
    parser.add_argument("--verification-method",choices=["full-image-readback","verified-program-and-full-byte-verify"])
    parser.add_argument("--verification-ref",help="Your independently verified installation record reference")
    parser.add_argument("--confirm-installation",help="Exact independent verification assertion")
    parser.add_argument("--allow-legacy-089-checksum",action="store_true")
    parser.add_argument("--samples",type=int,default=13)
    parser.add_argument("--max-seconds",type=int,default=120)
    a=parser.parse_args(argv)
    if not 1<=a.samples<=360:parser.error("samples must be 1..360")
    if not a.live:
        session=OfflineTelemetrySession.create()
        frame=build_offline_envelope(session.next_body(SystemSnapshot()))
        print(json.dumps({"dry_run":True,"device_output":False,"example_frame":frame.hex(),"samples_requested":a.samples}))
        return 0
    if not all((a.path,a.serial,a.installed_sha256,a.main_sha256,a.verification_method,a.verification_ref,a.confirm_installation)):
        parser.error("live mode requires exact path, serial, both hashes and independent verification assertion/method/reference")
    if not 15<=a.max_seconds<=1800 or a.max_seconds<(a.samples-1)*5+15:
        parser.error("explicit bounded duration must allow sample schedule plus 15-second margin (15..1800)")
    try:p=InstallAssertion(a.path.encode("ascii"),a.serial,a.installed_sha256,a.main_sha256,
        a.verification_method,a.verification_ref,a.confirm_installation,a.max_seconds,a.allow_legacy_089_checksum)
    except UnicodeEncodeError:parser.error("exact ASCII HID path required")
    t=None; idle=False
    try:
        t=_open_live(p,explicit_live=True)
        from .collectors import collect_snapshot
        t.connect()
        t.enter_monitor()
        # EXIT on clean completion or Ctrl+C outside an uncertain command.
        # Catch interrupts after successful frame only via a controlled sleep.
        def paced_sleep(duration):
            nonlocal idle
            idle=True
            time.sleep(duration)
            idle=False
        _run(t,collect_snapshot,samples=a.samples,sleep=paced_sleep,
             on_sample=lambda i,s,v: print(json.dumps({"sample":i,"sequence":s,"dma_completed":True}),flush=True))
        t.check_continuity()
        t.exit_monitor()
        return 0
    except KeyboardInterrupt:
        if t is not None and idle and t.armed:
            try:
                t.check_continuity()
                t.exit_monitor()
            except Exception:pass
        print("Interrupted; closed without replay. Native stale timeout may restore display.",file=sys.stderr)
        return 130
    except Exception as e:
        print(f"Stopped: {type(e).__name__}: {e}. No automatic re-entry or replay.",file=sys.stderr)
        return 1
    finally:
        if t is not None:t.close()

if __name__=="__main__":raise SystemExit(main())
