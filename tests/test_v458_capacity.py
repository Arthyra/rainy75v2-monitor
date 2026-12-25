"""Fake cached E4 mailbox; no actual HID, writes or device enumeration."""
import dataclasses
import unittest
from unittest.mock import patch
from rainy75v2_monitor import v458_capacity as c

HASH="b"*64

class Link:
    def __init__(self, free=2048, cluster=16, pending=2, cap=0x4D58, owner=0,
                 busy=False, failed=False, stall=False, end_owner=0):
        self.cache=(13,0xA7,cap)
        self.free,self.cluster,self.pending,self.cap,self.owner=free,cluster,pending,cap,owner
        self.busy,self.failed,self.stall,self.end_owner=busy,failed,stall,end_owner
        self.clock=0.; self.valid_session=True; self.commands=[]; self.queued=[]; self.future=None;self.lag=0

    def pause(self,t):self.clock+=t
    def send(self,frame):
        assert c.permitted(frame)
        if frame==c.old.E4_QUERY:
            if self.lag:
                self.lag-=1
            elif self.future is not None:
                self.cache=self.future;self.future=None
            s,st,v=self.cache
            a=bytes([0xbe,0xe4,14,0x84,4,0,0,s,st,v&255,v>>8])
            self.queued.append((a+b"\x57\x03\xed").ljust(256,b"\0"))
            return
        if frame[3]==10:
            self.future=(10,0,7|(1<<8));self.lag=2;return
        if frame[3]==11:
            off=frame[4]
            self.future=(11,0,int.from_bytes(b"X.BMP 2"[off:off+2].ljust(2,b"\0"),"little"))
            self.lag=2;return
        n=frame[5]
        self.commands.append(n)
        if n==0:a=(13,0xa7,self.cap)
        elif n==7:a=(13,0xef,self.owner)
        elif n==9:a=(13,0xf0,0)
        elif n==11:
            a=(13,2 if self.busy else 0,11)
            self.owner=3
        elif n==12:
            if self.pending or self.stall:
                self.pending=max(0,self.pending-1);a=c.PENDING
            else:
                self.owner=self.end_owner
                a=(13,0xca if self.failed else 0xc9,3 if self.failed else self.free)
        elif n==13:a=(13,0xcb,self.cluster)
        else:raise AssertionError("not a read-only control")
        self.future=a
        self.lag=2

    def read(self,ms):
        self.clock+=ms/1000
        return self.queued.pop(0) if self.queued else b""

class Tests(unittest.TestCase):
    def setUp(self):
        self.p=c.Receipt(HASH,c.MAIN_089_SHA256,"fixture",True,True,"fixture-only")
        k=patch.object(c,"MODEL_SHA256",HASH);k.start();self.addCleanup(k.stop)
    def setup_link(self,**kw):
        link=Link(**kw)
        q=c.CapacityInspection(link.send,link.read,session_guard=lambda receipt: link.valid_session and receipt is self.p,legacy=True,clock=lambda:link.clock,pause=link.pause)
        return link,q
    def measure(self,q):
        return q.inspect(self.p,confirmation=c.CONFIRM)
    def test_cached_pending_success_and_budget(self):
        l,q=self.setup_link()
        o=self.measure(q)
        self.assertEqual((o.free_kib,o.cluster_kib),(2048,16))
        self.assertTrue(o.sufficient)
        self.assertEqual(o.required_bytes,39*16384+16384+32768)
        self.assertEqual(l.commands.count(11),1)
        self.assertEqual(l.commands.count(12),3)
        for i,n in enumerate(l.commands):
            if n==12:self.assertEqual(l.commands[i-1],0)
        self.assertEqual(q.install_preflight(o,receipt=self.p),o.required_bytes)
        with self.assertRaises(c.MonitorTransportError):q.install_preflight(o,receipt=self.p)
    def test_real_stock_pending_control_reply(self):
        l,q=self.setup_link()
        original=l.send
        def send(frame):
            original(frame)
            if frame[3]==13:
                l.cache=(13,255,0)
        l.send=send
        q=c.CapacityInspection(l.send,l.read,session_guard=lambda receipt:receipt is self.p,legacy=True,clock=lambda:l.clock,pause=l.pause)
        self.assertEqual(self.measure(q).free_kib,2048)
        self.assertEqual(l.commands.count(11),1)

    def test_insufficient_space(self):
        for free in (32,624,640):
            with self.subTest(free=free):
                _,q=self.setup_link(free=free)
                o=self.measure(q);self.assertEqual(o.free_kib,free)
                self.assertFalse(o.sufficient)
                with self.assertRaisesRegex(c.MonitorTransportError,"insufficient"):q.install_preflight(o,receipt=self.p)
    def test_exact_cluster_budget(self):
        for cluster,kiB in ((4,636),(16,672),(128,1024),(512,2560)):
            self.assertEqual(c.minimum_allocation(cluster),kiB*1024)
            _,q=self.setup_link(free=kiB,cluster=cluster)
            self.assertTrue(self.measure(q).sufficient)
            _,q=self.setup_link(free=kiB-cluster,cluster=cluster)
            self.assertFalse(self.measure(q).sufficient)
    def test_fail_closed_no_later_query(self):
        for kw in (dict(cap=0x4d57),dict(owner=2),dict(busy=True),dict(failed=True),dict(stall=True),dict(cluster=0),dict(cluster=7),dict(cluster=1024),dict(free=999),dict(free=65535),dict(free=0),dict(end_owner=2)):
            with self.subTest(kw=kw):
                l,q=self.setup_link(**kw)
                with self.assertRaises(c.MonitorTransportError):self.measure(q)
                self.assertLessEqual(l.commands.count(11),1)
                if kw.keys() & {"cap","owner","busy","failed","stall"}:self.assertNotIn(13,l.commands)
                with self.assertRaises(c.MonitorTransportError):self.measure(q)
    def test_exact_same_session_and_fresh_only(self):
        l,q=self.setup_link();o=self.measure(q)
        _,other=self.setup_link()
        with self.assertRaises(c.MonitorTransportError):other.install_preflight(o,receipt=self.p)
        with self.assertRaises(c.MonitorTransportError):q.install_preflight(dataclasses.replace(o),receipt=self.p)
        with self.assertRaises(c.MonitorTransportError):q.install_preflight(o,receipt=dataclasses.replace(self.p))
        l.clock+=5.1
        with self.assertRaises(c.MonitorTransportError):q.install_preflight(o,receipt=self.p)
    def test_directory_capacity_same_link_handoff(self):
        l,q=self.setup_link()
        o=q.inspect(self.p,confirmation=c.CONFIRM,include_directory=True)
        self.assertEqual(o.files,(("X.BMP",2),))
        with self.assertRaises(c.MonitorTransportError):
            q.prepare_installer(o,receipt=self.p,approved_directory={"X.BMP":3})
        cleared=q.prepare_installer(o,receipt=self.p,approved_directory={"X.BMP":2})
        self.assertEqual(cleared["last_ack"],(13,0xf0,0))
        self.assertFalse(cleared["physically_authorized"])
        with self.assertRaises(c.MonitorTransportError):
            q.prepare_installer(o,receipt=self.p,approved_directory={"X.BMP":2})

    def test_device_generation_changes_before_gate(self):
        l,q=self.setup_link();o=self.measure(q)
        l.valid_session=False
        with self.assertRaisesRegex(c.MonitorTransportError,"same-device"):q.install_preflight(o,receipt=self.p)
        l.valid_session=True
        with self.assertRaises(c.MonitorTransportError):q.install_preflight(o,receipt=self.p)

    def test_unpinned_candidate_and_old_candidate_blocked(self):
        for h in (None,c.V4_MODEL_SHA256):
            with patch.object(c,"MODEL_SHA256",h):
                l,q=self.setup_link()
                with self.assertRaises(c.MonitorTransportError):self.measure(q)
                self.assertFalse(l.commands)
    def test_no_extra_controls_or_payload(self):
        for n in (1,2,3,4,5,8,10,14,15):
            self.assertFalse(c.permitted(c.old.build_be1a(31,n)))
        self.assertFalse(c.permitted(c.old.build_be1a(31,11,b"other")))
        with patch.dict("sys.modules",{"hid":None}),self.assertRaises(SystemExit):c.main(["--live-read-only"])
