"""IPS-only experimental IAP adapter, physical activation hard-disabled.

Protocol facts from pinned community MIT source web/hid.mjs FlashClient:
https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/web/hid.mjs#L177-L192
No actual HID import, auto-enter IAP, command-line entry, or device execution.
"""
from dataclasses import dataclass
import struct
from ips_preflight import (
    VID, IPS_BOOT_PID, APP_PID, BASE, APP_BYTES, MONITOR_BYTES,
    ERASE_END, STOCK_SHA, MONITOR_SHA, RESTORE_PADDED_SHA,
    PROGRAM_CHUNK, VERIFY_CHUNK, PreflightError, digest, pad_recovery, audit_images,
)

REPORT_PAYLOAD = 64
REPORT_ID = 0
IAP_BASE = 0x4000  # application address relative to IPS flash, per upstream TARGETS
USAGE_PAGE = 0xFF60
USAGE = 0x61
ERASE_TIMEOUT_MS = 20000
ACK_TIMEOUT_MS = 5000

class ActualActivationBlocked(RuntimeError): pass
class UpdateStopped(RuntimeError): pass

@dataclass(frozen=True)
class DeviceIdentity:
    """Externally verified mapping from normal-mode identity to exact boot path.
    Current project has no trusted collector for this evidence.
    """
    path: bytes
    serial_number: str
    interface_number: int
    input_payload: int
    output_payload: int
    report_id: int

@dataclass(frozen=True)
class Result:
    state: str
    program_count: int
    verification_count: int
    reason: str | None = None
    activation_sent: bool = False
    synthetic: bool = True  # Not installed-program evidence or a physical receipt.

def _require_actual_authorization(reviewed_device_evidence, explicit_operation_approval, operation, image_sha):
    # No trusted provider exists. Never return identity from supplied dictionaries,
    # booleans or synthetic fixtures. Future reviewed provider must authenticate
    # both evidence and one-time action-specific approval.
    raise ActualActivationBlocked("Live IPS updater disabled: no verified external evidence/approval gate")

def update_actual(*, stock: bytes, candidate: bytes | None = None, operation=None,
                  reviewed_device_evidence=None, explicit_operation_approval=None):
    """Hard-deny before even constructing/importing a physical backend.

    External attestation and an action-time authorization mechanism have not
    been implemented. Dictionaries, booleans, synthetic fixtures and a
    caller's claim of approval cannot unlock this entry. A future implementation
    must independently authenticate actual capacity/series/erase-end, normal to
    boot identity and descriptor, prior verified stock recovery route, specific
    immutable image digest and operation; then separately approve physical I/O.
    """
    # The 4D52 monitor image is a superseded archive, not an install target.
    # Even if a future authorization provider is added for recovery, old
    # monitor bytes must never reach the live updater.
    if operation == "monitor":
        raise ActualActivationBlocked("Legacy 4D52 monitor is superseded; no physical installation")
    # Lock before processing any backend-related arguments, including import.
    expected_sha=MONITOR_SHA if operation=="monitor" else RESTORE_PADDED_SHA
    _require_actual_authorization(reviewed_device_evidence,explicit_operation_approval,operation,expected_sha)
    image=_image_for_operation(stock,candidate,operation)
    adapter=_WindowsHidIapLink(reviewed_device_evidence,explicit_operation_approval,operation,digest(image))
    return _execute(adapter,image)

def _image_for_operation(stock: bytes, candidate: bytes | None, operation: str) -> bytes:
    """Only the exact audited monitor or the exact padded official recovery."""
    if operation == "monitor":
        if candidate is None:
            raise PreflightError("monitor candidate absent")
        audit_images(stock,candidate)
        return bytes(candidate)
    if operation == "official-recovery":
        if candidate is not None:
            raise PreflightError("ambiguous recovery request")
        return pad_recovery(stock)
    raise PreflightError("unknown IPS operation")

def _select_descriptor(hid, expected: DeviceIdentity) -> dict:
    """Unique, exact match; no fallback, main/receiver never enumerated."""
    if (not isinstance(expected.path, bytes) or not expected.path or
        not expected.serial_number or expected.interface_number < 0 or
        (expected.input_payload,expected.output_payload,expected.report_id)!=(64,64,0)):
        raise UpdateStopped("unconfirmed descriptor or boot identity")
    rows=list(hid.enumerate(VID,IPS_BOOT_PID))
    if len(rows)!=1:
        raise UpdateStopped("missing or ambiguous IPS boot target")
    d=rows[0]
    # HIDAPI metadata alone does not prove report sizes; actual activation
    # must have separately verified raw report descriptor evidence.
    if (d.get("vendor_id"),d.get("product_id"),d.get("usage_page"),d.get("usage"))!=(VID,IPS_BOOT_PID,USAGE_PAGE,USAGE):
        raise UpdateStopped("wrong IPS target or collection")
    if (d.get("path"),d.get("serial_number"),d.get("interface_number")) != (
            expected.path,expected.serial_number,expected.interface_number):
        raise UpdateStopped("boot identity/path changed")
    return d

class _IapAdapter:
    """Transport code, reachable in this revision only via the exact fake class."""
    def __init__(self, hid, identity):
        if type(hid) is not FakeHid:
            raise ActualActivationBlocked("Physical backend wiring is not enabled")
        self.hid=hid;self.identity=identity;self.dev=None
    def open(self):
        _select_descriptor(self.hid,self.identity)
        self.dev=self.hid.device()
        try:
            self.dev.open_path(self.identity.path)
            self.dev.set_nonblocking(False)
            _select_descriptor(self.hid,self.identity)
        except BaseException:
            self.close()
            raise
    def close(self):
        if self.dev is not None:
            try:self.dev.close()
            finally:self.dev=None
    def exchange(self, data, timeout_ms):
        if len(data)>REPORT_PAYLOAD or not data:
            raise UpdateStopped("invalid report size")
        _select_descriptor(self.hid,self.identity)
        # Unnumbered hidapi report has ID0 prefix on writes. Input payload
        # follows upstream status: at least 2 and at most 64 bytes, first two 0.
        if bytes(self.dev.read(REPORT_PAYLOAD,timeout_ms=1)):
            raise UpdateStopped("unexpected pending ACK before write")
        packet=bytes([REPORT_ID])+data+bytes(REPORT_PAYLOAD-len(data))
        if self.dev.write(packet)!=len(packet):
            raise UpdateStopped("short write or transport error")
        reply=bytes(self.dev.read(REPORT_PAYLOAD,timeout_ms=timeout_ms))
        if not 2<=len(reply)<=REPORT_PAYLOAD or reply[:2]!=b"\x00\x00":
            raise UpdateStopped("missing, malformed or rejected ACK")
        _select_descriptor(self.hid,self.identity)

class _WindowsHidIapLink(_IapAdapter):
    """Actual HIDAPI backend code; construction is hard denied today.

    Future authorization provider must return a trusted identity containing
    verified APP->boot mapping plus descriptor evidence, not inferred from
    enumeration. This constructor independently requires authorization
    before lazy import; no CLI or caller-injected physical transport.
    """
    def __init__(self, reviewed_device_evidence, explicit_operation_approval, operation, image_sha):
        identity=_require_actual_authorization(reviewed_device_evidence,explicit_operation_approval,operation,image_sha)
        if not isinstance(identity,DeviceIdentity):
            raise ActualActivationBlocked("Authorization did not yield verified identity")
        import hid
        self.hid=hid;self.identity=identity;self.dev=None

def _execute(adapter, image):
    """Never send END: upstream does not await a correlated END reply."""
    n=len(image)
    if n not in (APP_BYTES,MONITOR_BYTES) or IAP_BASE+n>ERASE_END-0x08000000:
        return Result("stopped",0,0,"image geometry rejected")
    programmed=verified=0
    try:
        adapter.open()
        adapter.exchange(struct.pack("<BBI",0x81,0,IAP_BASE),ERASE_TIMEOUT_MS)
        for off in range(0,n,PROGRAM_CHUNK):
            block=image[off:off+PROGRAM_CHUNK]
            adapter.exchange(bytes([0x80,len(block)])+block,ACK_TIMEOUT_MS)
            programmed+=1
        adapter.exchange(bytes([0x80,0]),ACK_TIMEOUT_MS)
        offsets=list(range(0,n-VERIFY_CHUNK+1,VERIFY_CHUNK))
        if offsets[-1]+VERIFY_CHUNK<n:offsets.append(n-VERIFY_CHUNK)
        for off in offsets:
            payload=image[off:off+VERIFY_CHUNK]
            adapter.exchange(struct.pack("<BBI",0x82,VERIFY_CHUNK,IAP_BASE+off)+payload,ACK_TIMEOUT_MS)
            verified+=1
        return Result("verified_held_in_bootloader",programmed,verified)
    except Exception as e:
        return Result("stopped",programmed,verified,str(e))
    finally:
        try:adapter.close()
        except Exception:pass

class FakeHid:
    """Synthetic HID library, in-memory. No handles, native modules or device IO."""
    def __init__(self, identity, image_bytes, *, fail_write=None, bad_ack=None,
                 change_after=None, corrupt_at=None, additional_rows=(), descriptor=None,
                 pending_ack=False):
        self.identity=identity;self.image_bytes=image_bytes;self.writes=[]
        self.enumerations=0;self.opens=[];self.closed=False
        self.fail_write=fail_write;self.bad_ack=bad_ack;self.change_after=change_after
        self.corrupt_at=corrupt_at;self.additional_rows=additional_rows;self.pending_ack=pending_ack
        self.row=descriptor or dict(vendor_id=VID,product_id=IPS_BOOT_PID,
            usage_page=USAGE_PAGE,usage=USAGE,path=identity.path,
            serial_number=identity.serial_number,interface_number=identity.interface_number)
        self.memory=bytearray(b"\xff"*(ERASE_END-BASE));self.next_offset=0
        self.pending=False;self.flushed=False;self.last_ack=b"";self.verified_offsets=[]
    def enumerate(self, vid, pid):
        assert (vid,pid)==(VID,IPS_BOOT_PID)
        self.enumerations+=1
        if self.change_after is not None and len(self.writes)>=self.change_after:
            return [dict(self.row,path=b"changed")]
        return [self.row,*self.additional_rows]
    def device(self):return self
    def open_path(self,path):self.opens.append(path)
    def set_nonblocking(self,value):assert value is False
    def close(self):self.closed=True
    def write(self,packet):
        assert len(packet)==65 and packet[0]==0
        packet=bytes(packet);self.writes.append(packet)
        index=len(self.writes)
        if self.fail_write==index:return 64
        p=packet[1:];op=p[0];length=p[1]
        self.last_ack=b"\x00\x00";self.pending=True
        if op==0x81:
            assert index==1 and struct.unpack_from("<I",p,2)[0]==IAP_BASE
            self.memory[:]=b"\xff"*len(self.memory)
        elif op==0x80:
            if length==0:
                assert self.next_offset==self.image_bytes
                self.flushed=True
                if self.corrupt_at is not None:self.memory[self.corrupt_at]^=1
            else:
                assert not self.flushed and 1<=length<=62
                self.memory[self.next_offset:self.next_offset+length]=p[2:2+length]
                self.next_offset+=length
        elif op==0x82:
            assert self.flushed and length==56
            off=struct.unpack_from("<I",p,2)[0]-IAP_BASE
            assert 0<=off<=self.image_bytes-length
            self.verified_offsets.append(off)
            if self.memory[off:off+length]!=p[6:6+length]:self.last_ack=b"\x01\x00"
        else:raise AssertionError("Unsupported mock operation (including END)")
        if self.bad_ack==index:self.last_ack=b"\x01\x00"
        return len(packet)
    def read(self,n,timeout_ms):
        assert n==64 and timeout_ms in (1,ACK_TIMEOUT_MS,ERASE_TIMEOUT_MS)
        if self.pending_ack:
            self.pending_ack=False;return b"\x00\x00"
        if not self.pending:return b""
        self.pending=False;return self.last_ack

def run_fake_adapter(fake: FakeHid, image_bytes: int) -> Result:
    """Strict mock-only runner; synthetic contents never represent vendor data."""
    if type(fake) is not FakeHid:
        raise ActualActivationBlocked("Only the exact in-memory fake type is accepted")
    if image_bytes not in (APP_BYTES,MONITOR_BYTES) or fake.image_bytes!=image_bytes:
        raise PreflightError("invalid mock size")
    image=bytes((i*29+i//256)%256 for i in range(image_bytes))
    return _execute(_IapAdapter(fake,fake.identity),image)
