"""Future, explicitly gated Windows HID adapter. CODE ONLY, not activated.

No module import performs discovery/open/I/O. There is no CLI path or permit
issuer. PhysicalVerification values must come from separately approved,
board-specific independent evidence; these structural checks cannot vouch for
the truth of such evidence. No firmware update or feature-report API is here.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib
import math
import re
import struct
import sys
import threading
import time
from typing import Protocol

from .monitor_transport import (
    E4_QUERY, MAIN_089_SHA256, MODEL_SHA256, STALE_SECONDS, MonitorTransportError,
    _SerialMonitorTransport,
)
from .protocol import PID, REPORT_SIZE, USAGE, USAGE_PAGE, VID, sum16
from .telemetry import CANDIDATE_OP, build_offline_envelope

STOCK_IPS_SHA256 = "32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
APP_START = 0x08004000
MODEL_BYTES = 540672
CAPACITY_1024_END = 0x08100000
SUPPORTED_ERASE_END = 0x080C0000
VALIDATION_SCOPE = "post-flash-one-device-display-validation"


def _sha(value: str) -> bool:
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None and value != "0"*64


def _ref(value: str) -> bool:
    return isinstance(value,str) and bool(value.strip())


@dataclass(frozen=True)
class PhysicalDevice:
    path: bytes
    serial_number: str
    vid: int = VID
    pid: int = PID
    usage_page: int = USAGE_PAGE
    usage: int = USAGE
    interface_number: int = 2
    input_report_bytes: int = REPORT_SIZE+1
    output_report_bytes: int = REPORT_SIZE+1

    def supported(self) -> bool:
        return (
            isinstance(self.path,bytes) and b"\0" not in self.path
            and self.path.lower().startswith((b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#", b"\\\\?\\hid#vid_36b0&pid_3075&mi_02&"))
            and isinstance(self.serial_number,str) and bool(self.serial_number.strip())
            and (self.vid,self.pid,self.usage_page,self.usage,self.interface_number,
                 self.input_report_bytes,self.output_report_bytes)
                == (VID,PID,USAGE_PAGE,USAGE,2,REPORT_SIZE+1,REPORT_SIZE+1)
        )


@dataclass(frozen=True)
class PhysicalVerification:
    """Externally verified evidence for this exact board; not a detector.

    Installed SHA is full-image installation provenance: a trusted actual
    readback, OR complete expected-data program/VERIFY evidence tied to the
    exact candidate input. VERIFY does not expose a measured readback hash.
    Never infer provenance from version, VID/PID, a file on disk or capability.
    Board capacity and erase-range verification must be independently supplied;
    community sample measurements cannot satisfy this evidence.
    """
    device: PhysicalDevice
    installed_candidate_sha256: str
    main_sha256: str
    installed_verification_method: str
    installed_verification_ref: str
    chip_family: int
    configured_flash_kib: int
    capacity_verification_ref: str
    erase_start: int
    erase_end_exclusive: int
    erase_verification_ref: str
    stock_ips_sha256: str
    recovery_artifact_sha256: str
    recovery_verified_end_exclusive: int
    recovery_verification_ref: str
    user_data_backup_ref: str

    def meets_gate(self) -> bool:
        return (
            type(self.device) is PhysicalDevice and self.device.supported()
            and self.installed_candidate_sha256 == MODEL_SHA256
            and self.main_sha256 == MAIN_089_SHA256
            and self.installed_verification_method in (
                "full-image-readback", "verified-program-and-full-readback", "verified-program-and-full-byte-verify")
            and _ref(self.installed_verification_ref)
            and self.chip_family == 0x0D and self.configured_flash_kib == 1024
            and _ref(self.capacity_verification_ref)
            and type(self.erase_start) is int and type(self.erase_end_exclusive) is int
            and self.erase_start == APP_START
            and self.erase_end_exclusive == SUPPORTED_ERASE_END
            and APP_START+MODEL_BYTES <= self.erase_end_exclusive
            and _ref(self.erase_verification_ref)
            and self.stock_ips_sha256 == STOCK_IPS_SHA256
            and _sha(self.recovery_artifact_sha256)
            and type(self.recovery_verified_end_exclusive) is int
            and self.erase_end_exclusive <= self.recovery_verified_end_exclusive <= CAPACITY_1024_END
            and _ref(self.recovery_verification_ref)
            and _ref(self.user_data_backup_ref)
        )


@dataclass(frozen=True)
class PhysicalValidationPermit:
    """Fresh, separate physical validation authorization. Never auto-issued."""
    verification: PhysicalVerification
    authorization_ref: str
    issued_epoch: float
    expires_epoch: float
    explicit_approved: bool = False
    scope: str = ""
    allow_legacy_089_checksum: bool = False

    def permits(self, actual: PhysicalDevice) -> bool:
        now=time.time()
        return (
            self.explicit_approved is True and self.scope == VALIDATION_SCOPE
            and _ref(self.authorization_ref)
            and isinstance(self.issued_epoch,(int,float)) and not isinstance(self.issued_epoch,bool)
            and isinstance(self.expires_epoch,(int,float)) and not isinstance(self.expires_epoch,bool)
            and math.isfinite(self.issued_epoch) and math.isfinite(self.expires_epoch)
            and self.issued_epoch <= now < self.expires_epoch
            and 0 < self.expires_epoch-self.issued_epoch <= 900
            and type(self.verification) is PhysicalVerification and self.verification.meets_gate()
            and self.verification.device == actual
        )


class PhysicalEvidenceAuthority(Protocol):
    """Future trusted verifier/approval consumer; no implementation supplied.

    Must independently verify all evidence against the actual device,
    consuming the user's separate physical validation authorization. Merely
    asserting True from a caller-supplied fixture is not a valid authority.
    """
    def verify_and_consume(self, permit: PhysicalValidationPermit) -> bool: ...


def _read_windows_caps(expected: PhysicalDevice) -> tuple[int,int,int,int,int,int,str]:
    """Metadata-only exact-path recheck after authorization, no reports.

    Open a zero-access handle only to read HID attributes, HIDP_CAPS and
    serial; always close it before opening the HIDAPI transport handle.
    """
    _require_live_enablement()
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
    handle=open_file(expected.path.decode("ascii"),0,3,None,3,0,None)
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


class _HidApiBoundary:
    """Private physical I/O, created only by open_confirmed with a valid permit."""
    def __init__(self, device: PhysicalDevice, handle, permit: PhysicalValidationPermit):
        self.device=device
        self._handle=handle
        self._permit=permit
        self.capability_verified=False

    def _assert_open(self) -> None:
        _require_live_enablement()
        if self._handle is None or not self._permit.permits(self.device):
            raise MonitorTransportError("physical permit expired or handle closed")

    def write_report(self, frame: bytes, timeout_ms: int) -> int:
        self._assert_open()
        if type(frame) is not bytes or len(frame)!=REPORT_SIZE or not 1<=timeout_ms<=250:
            raise MonitorTransportError("invalid normalized report")
        if frame!=E4_QUERY:
            length=frame[2]
            if (frame[:2]!=b"\xbe\x1a" or frame[3]!=0x0d or frame[4]!=CANDIDATE_OP
                or frame[6:8]!=b"\x00\x00" or length not in (11,67)
                or frame[length-1]!=0xed or any(frame[length:])
                or struct.unpack_from("<H",frame,length-3)[0]!=sum16(frame[3:length-3])):
                raise MonitorTransportError("unapproved physical frame type")
            id_value=frame[5]
            if id_value==0 and length==11:
                self.capability_verified=False
            elif id_value==1 and length==67 and self.capability_verified:
                if build_offline_envelope(frame[8:64])!=frame:
                    raise MonitorTransportError("invalid telemetry body")
            elif id_value==3 and length==11 and self.capability_verified:
                pass
            else:
                raise MonitorTransportError("fresh capability required; frame refused")
        # hidapi write has no Python-level cancellation timeout. Never claim
        # a strict cancellable deadline; measure elapsed and fail closed.
        started=time.monotonic()
        count=self._handle.write(b"\x00"+frame)
        if type(count) is not int or count!=REPORT_SIZE+1:
            raise MonitorTransportError("partial 257-byte HID write; delivery uncertain")
        if (time.monotonic()-started)*1000 > timeout_ms:
            raise MonitorTransportError("HID write exceeded deadline; delivery uncertain")
        return REPORT_SIZE

    def read_report(self, timeout_ms: int) -> bytes | None:
        self._assert_open()
        if not 1<=timeout_ms<=250:
            raise MonitorTransportError("invalid read timeout")
        raw=bytes(self._handle.read(REPORT_SIZE+1,timeout_ms=timeout_ms))
        if not raw:
            return None
        # Reject unexpected lengths; the physical path is not yet characterized.
        if len(raw)==REPORT_SIZE or (len(raw)==REPORT_SIZE+1 and raw[0]==0):
            return raw
        return None

    def close(self) -> None:
        handle,self._handle=self._handle,None
        self.capability_verified=False
        if handle is not None:
            handle.close()


_guard_lock=threading.Lock()
_active_serials:set[str]=set()
_used_approvals:set[str]=set()
_cooldowns:dict[str,float]={}


def _enumerate_exact(module, expected: PhysicalDevice) -> None:
    _require_live_enablement()
    rows=[r for r in module.enumerate(VID,PID) if r.get("path")==expected.path]
    if len(rows)!=1:
        raise MonitorTransportError("exact HID path not uniquely enumerated")
    row=rows[0]
    end={ "vendor_id":expected.vid,"product_id":expected.pid,
          "usage_page":expected.usage_page,"usage":expected.usage,
          "interface_number":expected.interface_number,
          "serial_number":expected.serial_number }
    if any(row.get(k)!=v for k,v in end.items()):
        raise MonitorTransportError("exact HID identity mismatch")
    actual=_read_windows_caps(expected)
    if actual!=(expected.vid,expected.pid,expected.usage_page,expected.usage,
                expected.input_report_bytes,expected.output_report_bytes,expected.serial_number):
        raise MonitorTransportError("current report descriptor/serial mismatch")


def _require_live_enablement() -> None:
    """Hard production interlock: no physical I/O is enabled in this revision.

    A later reviewed release may replace this only after actual hardware,
    installed firmware and trusted authorization workflow are established.
    Unit tests substitute this function while also mocking all HID metadata
    and transport boundaries. No caller parameter or environment switch exists.
    """
    raise MonitorTransportError("physical transport is disabled in this experimental revision")


class PhysicalMonitorTransport(_SerialMonitorTransport):
    """Code-only physical candidate transport. No permit issuer or CLI entry.

    Only open_confirmed can construct it. A new separately approved permit
    is required after close; process-local cooldown supplements receiver stale
    handling, not a durable hardware interlock.
    """
    def __init__(self,*args,**kwargs):
        raise MonitorTransportError("use separately authorized open_confirmed; no default physical path")

    def _permit_current(self, io, permit) -> bool:
        return (
            type(io) is _HidApiBoundary and type(permit) is PhysicalValidationPermit
            and io._handle is not None and permit.permits(io.device)
        )

    @classmethod
    def open_confirmed(cls,permit: PhysicalValidationPermit, *, authority: PhysicalEvidenceAuthority | None = None) -> PhysicalMonitorTransport:
        _require_live_enablement()  # Must precede authority, import, and any metadata I/O.
        if type(permit) is not PhysicalValidationPermit or type(permit.verification) is not PhysicalVerification:
            raise MonitorTransportError("separate physical permit required; no HID import")
        device=permit.verification.device
        if type(device) is not PhysicalDevice or not permit.permits(device) or sys.platform!="win32":
            raise MonitorTransportError("physical evidence/approval/platform gate failed; no HID import")
        # No production authority is exported by this repository. It must
        # come from a separate trusted verification/approval workflow.
        if authority is None or not callable(getattr(authority,"verify_and_consume",None)):
            raise MonitorTransportError("trusted physical evidence authority required; no HID import")
        try:
            accepted=authority.verify_and_consume(permit)
        except Exception as exc:
            raise MonitorTransportError("external physical evidence/approval unavailable; no HID import") from exc
        if accepted is not True or not permit.permits(device):
            raise MonitorTransportError("external physical evidence/approval rejected; no HID import")
        with _guard_lock:
            if (device.serial_number in _active_serials or permit.authorization_ref in _used_approvals
                or time.monotonic()<_cooldowns.get(device.serial_number,-math.inf)):
                raise MonitorTransportError("already active, used authorization or unresolved device cooldown")
            _active_serials.add(device.serial_number)
            _used_approvals.add(permit.authorization_ref)
        handle=None
        try:
            module=importlib.import_module("hid")
            _enumerate_exact(module,device)
            if not permit.permits(device):
                raise MonitorTransportError("authorization expired before open")
            handle=module.device()
            handle.open_path(device.path)
            if handle.get_serial_number_string()!=device.serial_number:
                raise MonitorTransportError("opened HID handle serial mismatch")
            handle.set_nonblocking(False)
            # Do not send even ID0 yet. Caller explicitly calls connect().
            boundary=_HidApiBoundary(device,handle,permit)
            result=object.__new__(cls)
            _SerialMonitorTransport.__init__(result,boundary,permit,clock=time.monotonic,sleep=time.sleep)
            return result
        except Exception as exc:
            close_failed=False
            try:
                if handle is not None:
                    handle.close()
            except Exception:
                close_failed=True
            finally:
                with _guard_lock:
                    _active_serials.discard(device.serial_number)
                    if close_failed:_cooldowns[device.serial_number]=math.inf
            if isinstance(exc,MonitorTransportError):
                raise
            raise MonitorTransportError("physical open failed; authorization consumed") from exc

    @property
    def connected(self) -> bool:
        return super().connected and self._permit_current(self._io,self._permit)

    def _close_after_failure(self, *, require_idle: bool = False):
        # This may be called on permit expiry, so release without requiring it.
        if not self._lock.acquire(blocking=False):
            if require_idle:
                raise MonitorTransportError("HID operation in progress; close only after I/O returns")
            return
        try:
            if self._io._handle is None:
                # An old already-closed object must not release a new
                # connection's serial reservation.
                return
            serial=self._io.device.serial_number
            self._reset(uncertain=True)
            close_failed=False
            try:
                self._io.close()
            except Exception:
                close_failed=True
                raise
            finally:
                with _guard_lock:
                    _cooldowns[serial]=math.inf if close_failed else max(
                        _cooldowns.get(serial,-math.inf),self._reconnect_after)
                    _active_serials.discard(serial)
        finally:
            self._lock.release()

    def connect(self) -> None:
        try:
            super().connect()
            if not self.connected:
                raise MonitorTransportError("physical authorization expired after capability negotiation")
            self._io.capability_verified=True
        except Exception:
            self._close_after_failure()
            raise

    def send_snapshot(self,snapshot) -> int:
        try:
            return super().send_snapshot(snapshot)
        except Exception:
            if not self.connected or not self._permit_current(self._io,self._permit):
                self._close_after_failure()
            raise

    def disconnect(self) -> None:
        """Close handle locally after I/O, require fresh permission; no report."""
        self._close_after_failure(require_idle=True)
