"""Read-only V4 storage inspection. Default never touches HID.
Import/invoke the live opener only after the exact 4D57 IPS was programmed,
verified/read back, normal mode restored and inspection separately approved.
No file writes, prepare, ENTER, EXIT, boot or firmware operations.
"""
from __future__ import annotations
import argparse
import json
import re
import struct
import sys
import time

from .protocol import build_be1a, parse_e4_ack
from .monitor_transport import E4_QUERY, MAIN_089_SHA256, MonitorTransportError
from .monitor_transport_v4_mock import V4_MODEL_SHA256
from . import v3_runtime as v3
from .monitor_lifecycle import ContinuityGuard, windows_suspend_bias_reader

CONFIRM = "I approve read-only inspection of this independently verified installed 4D57 IPS"
CAP = (13, 0xa7, 0x4d57)
OWNER_NATIVE = (13, 0xef, 0)
TARGETS = {"CAT.BIN":626800, "S1.GIF":12164}


def require(value,reason):
    if not value:
        raise MonitorTransportError(reason)


def list_request(sub, offset=0):
    require((sub==10 and offset==0) or (sub==11 and 0<=offset<255 and offset%2==0),
            "invalid stock list read")
    b=bytes((sub,offset,0,0,0))
    return (b"\xbe\x1a\x0b"+b+struct.pack("<H",sum(b))+b"\xed").ljust(256,b"\0")


def permitted(frame):
    if frame in (E4_QUERY,build_be1a(31,0),build_be1a(31,7),build_be1a(31,9),list_request(10)):
        return True
    return (type(frame) is bytes and len(frame)==256 and frame[3]==11
            and frame[4]<255 and frame[4]%2==0 and frame==list_request(11,frame[4]))


def ack_tuple(raw, legacy):
    if len(raw)==257 and raw[0]==0:
        raw=raw[1:]
    require(len(raw)==256 and not any(raw[14:]),"wrong E4 size or padding")
    ack=parse_e4_ack(raw)
    require(ack is not None and (ack.checksum_valid or (legacy and ack.legacy_fixed_checksum)),
            "bad E4 format/checksum")
    return ack.sub,ack.status,ack.value


class Inspection:
    def __init__(self, send, read, *, legacy=False, clock=time.monotonic, pause=time.sleep):
        self.send,self.read,self.legacy,self.clock,self.pause=send,read,legacy,clock,pause
        self.prior=None

    def cached(self):
        self.send(E4_QUERY)
        limit=self.clock()+2
        for _ in range(10):
            r=self.read(200)
            if r:
                return ack_tuple(bytes(r),self.legacy)
            if self.clock()>=limit:
                break
        raise MonitorTransportError("E4 read timeout; no replay")

    def begin(self):
        # One quiet input FIFO before any requests. Never drain an unbounded
        # stream. Thereafter all E4 reads have exactly one outstanding request.
        for _ in range(32):
            if not self.read(12):
                self.prior=self.cached()
                return
        raise MonitorTransportError("input FIFO busy; no commands")

    def request(self,frame,match):
        require(permitted(frame) and frame!=E4_QUERY,"not a permitted read-only query")
        require(self.prior is not None and not match(self.prior),"ambiguous cached reply; no command")
        self.send(frame)
        deadline=self.clock()+8
        for _ in range(32):
            if self.clock()>=deadline:
                break
            a=self.cached()
            if a==self.prior or (a[0] in (10,11) and a[1]==255):
                self.pause(.04)
                continue
            require(match(a),"unexpected stock/candidate response")
            self.prior=a
            return a
        raise MonitorTransportError("fresh ACK deadline; no replay")

    def ctrl(self,i,match):
        return self.request(build_be1a(31,i),match)

    def owner(self):
        return self.ctrl(7,lambda a:a==OWNER_NATIVE)

    def directory(self):
        h=self.request(list_request(10),lambda a:a[:2]==(10,0))[2]
        count,size=divmod(h,256)
        require(count<=32 and bool(count)==bool(size),"invalid directory header")
        raw=bytearray()
        for off in range(0,size,2):
            if off:
                self.owner()   # LIST11 does not echo its offset
            v=self.request(list_request(11,off),lambda a:a[:2]==(11,0))[2]
            raw+=v.to_bytes(2,"little")
        entries={}
        for row in bytes(raw[:size]).strip().splitlines():
            m=re.fullmatch(rb"([A-Za-z0-9_.-]+)[ \t]+([0-9]+)",row)
            require(m is not None,"malformed directory")
            name=m[1].decode("ascii").upper()
            require(name not in entries,"duplicate directory name")
            entries[name]=int(m[2])
        require(len(entries)==count,"directory count mismatch")
        return entries

    def run(self, *, disposable_s1=False):
        self.begin()
        if self.prior==CAP:
            self.owner()
        self.ctrl(0,lambda a:a==CAP)
        self.owner()
        self.ctrl(9,lambda a:a in ((13,0xf0,0),(13,0xf0,2)))
        entries=self.directory()
        self.owner()
        self.ctrl(9,lambda a:a in ((13,0xf0,0),(13,0xf0,2)))
        return dict(capability="A7/4D57",owner="native",guard="idle",files=entries,
            listed_bytes=sum(entries.values()),new_pair_bytes=sum(TARGETS.values()),
            existing_targets={k:entries[k] for k in TARGETS if k in entries},
            disposably_authorized_targets=["S1.GIF"] if disposable_s1 and "S1.GIF" in entries else [],
            backup_required_for=[k for k in TARGETS if k in entries and not (disposable_s1 and k=="S1.GIF")],
            chip_capacity_current=None,storage_free_bytes=None,
            writes_permitted=False,notes="directory lengths are not FAT space or byte_backup proof")


def inspect_live(p,*,confirmation,disposable_s1=False):
    """Use the existing exact 4D57 identity/metadata gate. No live mutation.
    API accepts the *other agent's* independent InstallAssertion type.
    """
    require(confirmation==CONFIRM,"explicit read-only inspection authorization missing")
    from . import v457_runtime as v4
    require(type(p) is v4.InstallAssertion and p.meets_gate() and
            p.installed_sha256==V4_MODEL_SHA256 and p.main_sha256==MAIN_089_SHA256,
            "independently verified installed 4D57 IPS/stock main required")
    require(sys.platform=="win32" and v3._active is None,"Windows wired single session required")
    v3._wobhub_closed()
    import hid
    location=v3._check_descriptor(hid,p,metadata=True,caps=v4._caps)
    handle=hid.device()
    sentinel=object()
    v3._active=sentinel
    deadline=time.monotonic()+min(p.duration_seconds,90)
    try:
        handle.open_path(p.path)
        require(handle.get_serial_number_string()==p.serial,"opened serial mismatch")
        handle.set_nonblocking(False)
        continuity=ContinuityGuard(suspend_bias=windows_suspend_bias_reader())
        last_process=last_metadata=time.monotonic()
        def guard():
            nonlocal last_process,last_metadata
            continuity.check()
            require(v3._active is sentinel and time.monotonic()<deadline,"expired or overlapping inspection")
            now=time.monotonic()
            if now-last_process>=1:
                v3._wobhub_closed()
                last_process=time.monotonic()
            metadata=now-last_metadata>=4
            v3._check_descriptor(hid,p,metadata=metadata,location=location if metadata else None,caps=v4._caps)
            if metadata:
                last_metadata=time.monotonic()
            continuity.check()
        def send(report):
            require(permitted(report),"forbidden operation before HID")
            guard()
            started=time.monotonic()
            n=handle.write(b"\x00"+report)
            continuity.check()
            require(type(n) is int and n==257 and time.monotonic()-started<=.25,"late or partial HID write")
        def read(ms):
            guard()
            require(type(ms) is int and 1<=ms<=250,"bounded HID read required")
            raw=bytes(handle.read(257,timeout_ms=ms))
            continuity.check()
            return raw
        result=Inspection(send,read,legacy=p.allow_legacy_089_checksum).run(disposable_s1=disposable_s1)
        v3._check_descriptor(hid,p,metadata=True,location=location,caps=v4._caps)
        continuity.check()
        return dict(mode="physical-read-only-observation",**result)
    finally:
        try:handle.close()
        finally:
            if v3._active is sentinel:v3._active=None


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live-read-only",action="store_true")
    p.add_argument("--confirm-inspection")
    p.add_argument("--path");p.add_argument("--serial")
    p.add_argument("--installed-sha256");p.add_argument("--main-sha256")
    p.add_argument("--verification-method",choices=["full-image-readback","verified-program-and-full-byte-verify"])
    p.add_argument("--verification-ref");p.add_argument("--confirm-installation")
    p.add_argument("--allow-legacy-089-checksum",action="store_true")
    p.add_argument("--disposable-s1",action="store_true",help="record approved loss of S1 only; no write")
    a=p.parse_args(argv)
    if not a.live_read_only:
        print(json.dumps(dict(actual_device_accessed=False,live_write=False,
            available=["capability","owner","guard","directory name/length"],unavailable=["current chip capacity","FAT free space","backup bytes"])))
        return 0
    # Until physical commissioning on the exact unit, an operator-entered
    # hash/reference is NOT independent evidence of the installed image.
    # The specific read-only opener above is exercised with fake HID only;
    # a separately reviewed private runner may bind an actual receipt later.
    p.error("4D57 physical inspection not enabled in this build; no HID opened")

if __name__=="__main__":
    raise SystemExit(main())
