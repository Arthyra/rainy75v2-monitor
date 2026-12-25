import copy
import hashlib
import unittest
from unittest.mock import patch
from uuid import uuid4

import asset_install_dryrun as old
import asset_wire_session as wire


from rainy75v2_monitor import v458_capacity as v458


class Wire458Tests(unittest.TestCase):
    def setup_fixture(self,*,free_bytes=2_097_152,previous=None,assets=None):
        # Full-length deterministic synthetic bytes for protocol coverage;
        # private artwork is never embedded in source or tests.
        a=assets or old.synthetic_assets(b"x"*626800,b"y"*12164)
        previous=previous or {"S1.GIF":b"disposable fixture","X.BMP":b"other"}
        ident=old.Identity("FAKE/wire458","isolated",1)
        link=old.FakeLink(ident,a,previous=previous,cap=0x4d58,free_bytes=free_bytes)
        permit=old.fake_permit(ident,a,identifier=str(uuid4()),previous=previous,
                               free_bytes=free_bytes,candidate_sha=v458.MODEL_SHA256)
        receipt=v458.Receipt(v458.MODEL_SHA256,v458.MAIN_089_SHA256,ident.path,
                              True,True,permit.receipt.receipt_id)
        provider=wire.CacheFixture(link,permit,a,capacity_receipt=receipt,cluster_kib=16)
        self.provider,self.assets,self.before,self.replace=provider,a,{k:len(v) for k,v in previous.items()},{"S1.GIF"}
        self.wire=wire.WireSession(provider)
        return provider
    def run_it(self):
        return self.wire.transfer(self.assets,self.before,replace=self.replace)
    def test_same_mailbox_capacity_then_full_cat_s1_transfer(self):
        p=self.setup_fixture()
        measured=p.measure_capacity()
        self.assertEqual((measured.free_kib,measured.cluster_kib),(2048,16))
        self.assertEqual(p.counts[(13,11)],1)
        self.assertEqual(p.counts[(13,12)],2)
        self.assertEqual(p.counts[(13,13)],1)
        self.assertEqual(p.counts[(13,8)],0)
        self.assertEqual(p.counts[(1,0)],0)
        self.assertEqual(p.counts[(2,0)],0)
        out=self.run_it()
        self.assertEqual(out.chunks,2755)
        self.assertEqual(p.link.files["CAT.BIN"],self.assets[0].data)
        self.assertEqual(p.link.files["S1.GIF"],self.assets[1].data)
        self.assertEqual(p.link.files["X.BMP"],b"other")
        self.assertEqual(p.link.state,old.IDLE)
        self.assertEqual(p.counts[(13,8)],1)
        with self.assertRaises(wire.Stop):self.run_it()
    def test_missing_measured_capacity_cannot_prepare(self):
        p=self.setup_fixture()
        with self.assertRaisesRegex(wire.Stop,"measured capacity"):
            self.run_it()
        self.assertFalse(p.counts)
    def test_insufficient_measurement_cannot_prepare(self):
        p=self.setup_fixture(free_bytes=655_360)
        o=p.measure_capacity()
        self.assertFalse(o.sufficient)
        with self.assertRaisesRegex(v458.MonitorTransportError,"insufficient"):
            self.run_it()
        self.assertFalse(p.counts[(13,8)])
    def test_space_changed_after_measurement_cannot_prepare(self):
        p=self.setup_fixture()
        p.measure_capacity();p.link.free_bytes-=16384
        with self.assertRaisesRegex(old.InstallError,"space"):
            self.run_it()
        self.assertFalse(p.counts[(13,8)])
    def test_4d57_fake_receipt_rejected_for_4d58(self):
        p=self.setup_fixture()
        import dataclasses
        bad=dataclasses.replace(p.guard.permit,receipt=dataclasses.replace(
            p.guard.permit.receipt,installed_sha=old.MODEL_SHA))
        with self.assertRaises(wire.Stop):
            wire.CacheFixture(p.link,bad,p.guard.assets,
                capacity_receipt=p.capacity_receipt,cluster_kib=16)


class WireTests(unittest.TestCase):
    def new(self, previous=None, **opts):
        a = old.synthetic_assets(bytes(range(200))*2,bytes(range(200))*3)
        oldfiles = previous or {}
        i = old.Identity('FAKE/wire','isolated',1)
        l = old.FakeLink(i,a,previous=oldfiles,**opts)
        p = old.fake_permit(i,a,identifier=str(uuid4()),previous=oldfiles,free_bytes=l.free_bytes)
        self.provider = wire.CacheFixture(l,p,a)
        self.session = wire.WireSession(self.provider)
        self.assets = a
        self.before = {k:len(v) for k,v in oldfiles.items()}
        self.replace = set(self.before) & {x.name for x in a}
        return self.provider

    def run_it(self):
        return self.session.transfer(self.assets,self.before,replace=self.replace)

    def capture(self):
        p = self.new({'S1.GIF':b'old','X.BMP':b'other'})
        events = []
        send,read = p.send,p.cached
        def write(b):
            events.append([len(events)*10,'send',hashlib.sha256(b).hexdigest()])
            return send(b)
        def cached(b):
            r=read(b)
            events.append([len(events)*10,'e4',r.hex()])
            return r
        with patch.object(p,'send',write),patch.object(p,'cached',cached):
            self.run_it()
        return dict(schema='rainy-4d57-wire-v1',candidate=old.MODEL_SHA,prior=self.before,events=events)

    def replay(self, obj):
        r = wire.CaptureReader(obj)
        result = wire.WireSession(r).transfer(self.assets,self.before,replace=self.replace)
        r.end()
        return result

    def test_independent_passive_replay(self):
        c=self.capture()
        r=self.replay(c)
        self.assertGreater(r.directory_barriers,0)
        self.assertGreater(r.discarded_cached_replies,r.chunks)
        self.assertEqual(r.files,{'S1.GIF':600,'X.BMP':5,'CAT.BIN':400})

    def test_cache_timeout_no_write_replay_or_cleanup(self):
        p = self.new()
        callback=p.cached
        def stuck(report):
            if p.counts[(2,0)]:
                return p.cache
            return callback(report)
        with patch.object(p,'cached',stuck),self.assertRaisesRegex(wire.Stop,'fresh'):
            self.run_it()
        self.assertEqual(p.counts[(2,0)],1)
        self.assertEqual(p.counts[(3,0)]+p.counts[(4,0)]+p.counts[(13,10)],0)
        with self.assertRaisesRegex(wire.Stop,'spent'):
            self.run_it()

    def test_wrong_data_sequence_is_not_progress(self):
        p=self.new()
        send=p.send
        def wrong(b):
            send(b)
            if b[3]==2: p.upcoming=old._ack(2,0,981)
        with patch.object(p,'send',wrong), self.assertRaisesRegex(wire.Stop,'unexpected E4'):
            self.run_it()
        self.assertEqual(p.counts[(2,1)],0)

    def test_corrupt_disk_no_release(self):
        p=self.new()
        send=p.send
        def bad(b):
            send(b)
            if b[3]==3: p.link.files['CAT.BIN']=b'damaged'
        with patch.object(p,'send',bad),self.assertRaises(wire.Stop):
            self.run_it()
        self.assertFalse(p.counts[(13,10)])

    def test_unapproved_overwrite(self):
        p=self.new({'S1.GIF':b'mine'})
        self.replace=set()
        with self.assertRaisesRegex(wire.Stop,'snapshot/overwrite'):
            self.run_it()
        self.assertFalse(p.counts)

    def test_insufficient_space_no_prepare(self):
        p=self.new(free_bytes=1024)
        with self.assertRaisesRegex(old.InstallError,'space'):
            self.run_it()
        self.assertFalse(p.counts)

    def test_wrong_capability_no_prepare(self):
        p=self.new(cap=0x4358)
        with self.assertRaisesRegex(wire.Stop,'unexpected E4'):
            self.run_it()
        self.assertFalse(p.counts[(13,8)])

    def test_busy_owner_no_prepare(self):
        p=self.new(owner=2)
        with self.assertRaises(wire.Stop):
            self.run_it()
        self.assertFalse(p.counts[(13,8)])

    def test_unrelated_file_size_change_no_release(self):
        p=self.new({'X.BMP':b'keep me'})
        send=p.send
        def change(b):
            if b[3]==10 and p.link.state==old.COMPLETE: p.link.files['X.BMP']=b'x'
            send(b)
        with patch.object(p,'send',change), self.assertRaisesRegex(wire.Stop,'directory differs'):
            self.run_it()
        self.assertFalse(p.counts[(13,10)])

    def test_unexpected_external_cache_change(self):
        p=self.new()
        read=p.cached
        def outsider(b):
            if p.counts[(1,0)]: return old._ack(13,0xef,1)
            return read(b)
        with patch.object(p,'cached',outsider),self.assertRaises(wire.Stop):
            self.run_it()
        self.assertFalse(p.counts[(2,0)])

    def test_capture_fail_closed_on_missing_extra_digest_checksum_or_deadline(self):
        c=self.capture()
        index = next(i for i,e in enumerate(c['events']) if e[1]=='send')
        for kind in ('missing','extra','digest','checksum','deadline'):
            with self.subTest(kind=kind):
                d=copy.deepcopy(c)
                e=d['events']
                if kind=='missing': e.pop()
                if kind=='extra': e.append(None)
                if kind=='digest': e[index][2]='f'*64
                if kind=='checksum': e[0][2]='0'*512
                if kind=='deadline': e[index+1][0]=e[index][0]+8001
                with self.assertRaises(wire.Stop):
                    self.replay(d)

    def test_backend_gate(self):
        with self.assertRaises(PermissionError):
            wire.WireSession(object())


if __name__ == '__main__':
    unittest.main()
