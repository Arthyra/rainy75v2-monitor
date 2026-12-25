import unittest
from dataclasses import replace
from itertools import count
from asset_install_dryrun import *
from asset_install_dryrun import _parse_ack,_frame,_ack
IDS=count()
class InstallerTests(unittest.TestCase):
 def setup_fake(self,**kwargs):
  a=synthetic_assets(bytes(i%251 for i in range(700)),bytes(i%239 for i in range(500)))
  ident=Identity("FAKE/path","fixture",1)
  prev=kwargs.pop("previous",None);abort=kwargs.pop("abort",False)
  free=kwargs.get("free_bytes",2_000_000)
  l=FakeLink(ident,a,previous=prev,**kwargs)
  p=fake_permit(ident,a,identifier=f"test-{next(IDS)}",previous=prev,free_bytes=free,abort=abort)
  return l,p,a
 def fail_zero(self,l,p,a):
  with self.assertRaises(InstallError):Installer(l,p,a).run()
  self.assertEqual(l.requests,0)
 def test_success_exact_fixed_order_and_no_hardware(self):
  l,p,a=self.setup_fake();r=Installer(l,p,a).run()
  self.assertTrue(r["released"]);self.assertFalse(r["physical_activation_allowed"])
  self.assertEqual(r["data_chunks"],7);self.assertEqual(l.files,{x.name:x.data for x in a})
  self.assertEqual([s for s,_,_ in l.events].count(1),2)
  self.assertEqual([q for s,q,_ in l.events if s==2],[0,1,2,3,0,1,2])
 def test_full_size_synthetic_high_seq(self):
  a=synthetic_assets(bytes(i%251 for i in range(626800)),bytes(i%239 for i in range(12164)))
  ident=Identity("FAKE/path","full-fixture",1);l=FakeLink(ident,a);p=fake_permit(ident,a,identifier=f"test-{next(IDS)}")
  r=Installer(l,p,a).run();self.assertEqual(r["data_chunks"],2755)
  self.assertIn((2,2701,168),l.events);self.assertIn((2,52,100),l.events)
  self.assertFalse(r["exact_private_inputs"])
 def test_stock_wire_fixture_and_checksum(self):
  # Earlier exact stock0.89 model E4 response format fixed 0x0357,
  # plus standard additive checksum. Only synthetic 256B report here.
  legacy=bytes.fromhex("bee40e840400000da7524d5703ed")+bytes(242)
  self.assertEqual(_parse_ack(legacy),(13,0xa7,0x4d52))
  self.assertEqual(_parse_ack(_ack(2,0,2450,False)),(2,0,2450))
  frame=_frame(2,2450,bytes(range(232)))
  self.assertEqual(len(frame),243);self.assertEqual(frame[2],243)
  self.assertEqual(frame[4:6],(2450).to_bytes(2,"little"))
  with self.assertRaises(Uncertain):_parse_ack(b"\0"+legacy)
 def test_exact_pin_rejects_fixture(self):
  _,_,a=self.setup_fake()
  with self.assertRaises(InstallError):exact_assets(a[0].data,a[1].data)
 def test_real_backend_hard_denied(self):
  l,p,a=self.setup_fake()
  with self.assertRaises(PermissionError):Installer(object(),p,a)
  class Proxy(FakeLink):pass
  with self.assertRaises(PermissionError):Installer(Proxy(l.identities[0],a),p,a)
  with self.assertRaises(PermissionError):activate_actual(l,p,a)
  self.assertEqual(l.requests,0)
 def test_wrong_or_multiple_identity(self):
  for kind in ("pid","path","generation","multiple","geometry"):
   l,p,a=self.setup_fake();i=l.identities[0]
   if kind=="multiple":l.identities.append(replace(i,path="FAKE/other"))
   else:l.identities=[replace(i,**{"pid":{"pid":0x3078},"path":{"path":"FAKE/other"},"generation":{"generation":2},"geometry":{"report_payload":64}}[kind])]
   self.fail_zero(l,p,a)
 def test_bad_provenance(self):
  for key,value in (("installed_sha","0"*64),("stock_sha","0"*64),("main_sha","0"*64),("rollback_sha","0"*64),("flash_kib",512),("family",7),("full_expected_byte_verify",False),("normal_reenumeration",False),("ips_only",False),("recovery_verified",False),("main_version","0.71"),("receiver_version","0.49"),("provider","real")):
   l,p,a=self.setup_fake();self.fail_zero(l,replace(p,receipt=replace(p.receipt,**{key:value})),a)
 def test_stale_and_replayed_approval(self):
  l,p,a=self.setup_fake();l.clock=901;self.fail_zero(l,p,a)
  l,p,a=self.setup_fake();Installer(l,p,a).run();n=l.requests
  with self.assertRaises(InstallError):Installer(l,p,a).run()
  self.assertEqual(l.requests,n)
  l2=FakeLink(p.receipt.identity,a);self.fail_zero(l2,p,a)
 def test_approval_scope(self):
  for key,value in (("provider","actual"),("space_checked",False),("exact_pair_approved",False),("exclusive_owner_approved",False),("asset_hashes",("no","no")),("backups",())):
   l,p,a=self.setup_fake();self.fail_zero(l,replace(p,**{key:value}),a)
 def test_missing_backup_and_space(self):
  l,p,a=self.setup_fake(previous={"CAT.BIN":b"old"});self.fail_zero(l,replace(p,backups=(replace(p.backups[0],verified=False),p.backups[1])),a)
  l,p,a=self.setup_fake(previous={"S1.GIF":b"old"});l.files["S1.GIF"]=b"changed";self.fail_zero(l,p,a)
  l,p,a=self.setup_fake(free_bytes=4096);self.fail_zero(l,p,a)
 def test_wrong_capability_and_owner_no_writes(self):
  for kw in ({"cap":0x4d56},{"cap":0x4d54},{"owner":2},{"owner":3},{"owner":1}):
   l,p,a=self.setup_fake(**kw)
   with self.assertRaises(Uncertain):Installer(l,p,a).run()
   self.assertTrue(all(s==13 for s,_,_ in l.events));self.assertNotIn((13,8,0),l.events)
 def test_failed_prepare_no_write(self):
  l,p,a=self.setup_fake();l.state=WRITING
  with self.assertRaises(Uncertain):Installer(l,p,a).run()
  self.assertTrue(all(s==13 for s,_,_ in l.events))
 def test_stale_wrong_malformed_timeout_no_retry_abort_release(self):
  for fault in ("timeout","wrong-seq","bad-checksum","bad-padding","stale","stale-time","wrong-device"):
   l,p,a=self.setup_fake(fail_at=9,failure=fault,abort=True);i=Installer(l,p,a)
   with self.assertRaises(InstallError):i.run()
   self.assertEqual(l.requests,9)
   self.assertTrue(i.uncertain)
   with self.assertRaises(InstallError):i.qualified_abort()
   self.assertEqual(l.requests,9);self.assertNotIn(4,[s for s,_,_ in l.events])
 def test_known_cached_prior_response_discarded_no_retry(self):
  l,p,a=self.setup_fake(fail_at=9,failure="cache-delay")
  r=Installer(l,p,a).run();self.assertTrue(r["released"]);self.assertEqual(l.polls,l.requests+1)
 def test_rejection_explicit_qualified_abort_only(self):
  l,p,a=self.setup_fake(fail_at=9,failure="reject",abort=True);i=Installer(l,p,a)
  with self.assertRaises(Rejected):i.run()
  self.assertFalse(i.uncertain);self.assertTrue(i.rejected);self.assertEqual(l.requests,9)
  self.assertNotIn(4,[s for s,_,_ in l.events])
  r=i.qualified_abort();self.assertTrue(r["model_abort_confirmed"]);self.assertEqual(l.state,ABORTED);self.assertFalse(r["release"])
  with self.assertRaises(InstallError):i.qualified_abort()
 def test_no_abort_without_separate_approval(self):
  l,p,a=self.setup_fake(fail_at=9,failure="reject");i=Installer(l,p,a)
  with self.assertRaises(Rejected):i.run()
  with self.assertRaises(InstallError):i.qualified_abort()
  self.assertEqual(l.requests,9)
 def test_replacement_ack_qualified(self):
  l,p,a=self.setup_fake(previous={"CAT.BIN":b"old"},failure="replace-status",fail_at=7)
  r=Installer(l,p,a).run();self.assertTrue(r["released"])
  l,p,a=self.setup_fake(failure="replace-status",fail_at=7)
  with self.assertRaises(Uncertain):Installer(l,p,a).run()
  self.assertEqual(l.requests,7)
 def test_readback_failure_no_release(self):
  # Control 6; begin7, status8; four data9–12; end13.
  l,p,a=self.setup_fake(fail_at=13,failure="corrupt-file",abort=True);i=Installer(l,p,a)
  with self.assertRaises(Uncertain):i.run()
  self.assertEqual(l.state,FAILED);self.assertFalse(i.finished)
  with self.assertRaises(InstallError):i.qualified_abort()
 def test_malformed_directory_header_no_release(self):
  # Identify exactly where list request is for tested fixture.
  l,p,a=self.setup_fake();Installer(l,p,a).run();idx=next(j+1 for j,(s,_,_) in enumerate(l.events) if s==10)
  l,p,a=self.setup_fake(fail_at=idx,failure="bad-list")
  with self.assertRaises(InstallError):Installer(l,p,a).run()
  self.assertEqual(l.state,COMPLETE)
 def test_other_existing_files_preserved(self):
  old={"S2.GIF":b"personal-fixture","CAT.BIN":b"old","S1.GIF":b"previous"}
  l,p,a=self.setup_fake(previous=old);r=Installer(l,p,a).run();self.assertEqual(l.files["S2.GIF"],old["S2.GIF"])
  self.assertNotIn("S2.GIF",r["confirmed_readback_sizes"])
if __name__=="__main__":unittest.main()
