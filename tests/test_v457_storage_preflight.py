"""No physical HID tests. Use an injected exact descriptor + cached mailbox."""
import dataclasses
import sys
import types
import unittest
from unittest.mock import patch
from rainy75v2_monitor import v457_storage_preflight as p


class Hid:
    def __init__(self, files=None,cap=0x4d57, owner=0):
        self.files=files if files is not None else {"S1.GIF":234,"S2.GIF":1000}
        self.cap,self.owner=cap,owner
        self.cache=(13,0xa7,cap)
        self.queued=[]
        self.commands=[]
        self.opened=False

    def open_path(self,path): self.opened=True
    def close(self): self.opened=False
    def get_serial_number_string(self): return "MOCK"
    def set_nonblocking(self,n): pass
    def read(self,count,timeout_ms): return self.queued.pop(0) if self.queued else []
    def write(self,packet):
        assert self.opened and len(packet)==257 and packet[0]==0
        report=packet[1:]
        assert p.permitted(report)
        if report==p.E4_QUERY:
            s,st,v=self.cache
            a=bytes([0xbe,0xe4,14,0x84,4,0,0,s,st,v&255,v>>8])
            # Legacy 0.89 fixed checksum with padded report ID 0.
            self.queued.append(b"\x00"+(a+b"\x57\x03\xed").ljust(256,b"\0"))
        else:
            sub=report[3]
            if sub==13:
                index=report[5]
                self.commands.append((sub,index))
                self.cache={0:(13,0xa7,self.cap),7:(13,0xef,self.owner),9:(13,0xf0,0)}[index]
            elif sub==10:
                self.commands.append((10,0))
                self.listing=b"".join(f"{n} {s}\n".encode() for n,s in self.files.items())
                self.cache=(10,0,len(self.listing)|(len(self.files)<<8))
            elif sub==11:
                off=report[4]
                self.commands.append((11,off))
                self.cache=(11,0,int.from_bytes(self.listing[off:off+2].ljust(2,b"\0"),"little"))
            else: raise AssertionError("mutation!")
        return 257


@dataclasses.dataclass
class Assertion:
    path:bytes=b"FAKE"
    serial:str="MOCK"
    installed_sha256:str=p.V4_MODEL_SHA256
    main_sha256:str=p.MAIN_089_SHA256
    duration_seconds:int=90
    allow_legacy_089_checksum:bool=True
    verified:bool=True
    def meets_gate(self):return self.verified


class ReadOnlyTests(unittest.TestCase):
    def call(self,h,permit=None,confirmation=p.CONFIRM,disposable=True):
        mockv4=types.SimpleNamespace(InstallAssertion=Assertion,_caps=lambda *a:None)
        fake=types.SimpleNamespace(device=lambda:h)
        # Actual Windows opener and send/read/close path is used, but every
        # external descriptor/clock provider and HID handle is a fake.
        with patch.dict(sys.modules,{"hid":fake,"rainy75v2_monitor.v457_runtime":mockv4}), \
             patch("rainy75v2_monitor.v457_runtime",mockv4,create=True), \
             patch.object(p.sys,"platform","win32"), \
             patch.object(p.v3,"_check_descriptor",return_value="fake location"), \
             patch.object(p.v3,"_wobhub_closed"), \
             patch.object(p,"windows_suspend_bias_reader",return_value=None):
            return p.inspect_live(permit or Assertion(),confirmation=confirmation,disposable_s1=disposable)

    def test_fake_hid_read_only(self):
        h=Hid();r=self.call(h)
        self.assertEqual(r["files"],h.files)
        self.assertEqual(r["disposably_authorized_targets"],["S1.GIF"])
        self.assertFalse(r["backup_required_for"])
        self.assertIsNone(r["storage_free_bytes"])
        self.assertFalse(r["writes_permitted"])
        self.assertFalse(h.opened)
        self.assertEqual(h.commands[0],(13,7)) # stale capability barrier
        for i,c in enumerate(h.commands):
            if c[0]==11 and c[1]:
                self.assertEqual(h.commands[i-1],(13,7))

    def test_explicit_denial(self):
        for pmt,phrase in [(Assertion(verified=False),p.CONFIRM),(Assertion(installed_sha256="BAD"),p.CONFIRM),(Assertion(),"")]:
            h=Hid()
            with self.assertRaises(p.MonitorTransportError):self.call(h,pmt,phrase)
            self.assertFalse(h.commands)
            self.assertFalse(h.opened)

    def test_wrong_capability_stops_before_list(self):
        h=Hid(cap=0x4358)
        with self.assertRaises(p.MonitorTransportError):self.call(h)
        self.assertEqual(h.commands,[(13,0)])
        self.assertFalse(h.opened)

    def test_non_native_stops(self):
        h=Hid(owner=2)
        with self.assertRaises(p.MonitorTransportError):self.call(h)
        self.assertFalse(any(c[0] in (10,11) for c in h.commands))

    def test_other_file_nooverwrite_and_no_backup_inference(self):
        h=Hid({"CAT.BIN":5,"S1.GIF":9})
        r=self.call(h,disposable=False)
        self.assertEqual(r["backup_required_for"],["CAT.BIN","S1.GIF"])
        self.assertFalse(r["disposably_authorized_targets"])

    def test_no_legacy_checksum_unless_explicit(self):
        h=Hid()
        with self.assertRaises(p.MonitorTransportError):self.call(h,Assertion(allow_legacy_089_checksum=False))
        self.assertFalse(h.commands)

    def test_public_cli_never_uses_asserted_hash_as_physical_proof(self):
        with patch.object(p,"inspect_live") as live, self.assertRaises(SystemExit) as stopped:
            p.main(["--live-read-only","--confirm-inspection",p.CONFIRM,
                    "--path","claimed","--serial","claimed",
                    "--installed-sha256",p.V4_MODEL_SHA256,"--main-sha256",p.MAIN_089_SHA256,
                    "--verification-method","verified-program-and-full-byte-verify",
                    "--verification-ref","claimed","--confirm-installation","claimed"])
        self.assertEqual(stopped.exception.code,2)
        live.assert_not_called()

    def test_explicit_frame_allowlist(self):
        for n in (1,2,3,4,5,8,10,13,14,15):
            self.assertFalse(p.permitted(p.build_be1a(31,n)))
        self.assertFalse(p.permitted(p.build_be1a(11,14)))
        self.assertFalse(p.permitted(b"\xbe\xfc\x05\0\xed".ljust(256,b"\0")))

if __name__=="__main__":unittest.main()
