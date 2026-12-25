import unittest
from uuid import uuid4
import asset_install_dryrun as old
import asset_wire_session as wire
from slot_commit import SlotCommit,expected_directory
from rainy75v2_monitor import v458_capacity as cap
class TestCommit(unittest.TestCase):
 def make(self,deleted=None):
  assets=old.synthetic_assets(b"x"*626800,b"y"*12164)
  previous={"S1.BIN":b"old static","S1.GIF":b"old GIF","S2.BIN":b"keep"}
  i=old.Identity("FAKE/alternate","isolated",1)
  link=old.FakeLink(i,assets,previous=previous,cap=0x4d58,free_bytes=2097152)
  p=old.fake_permit(i,assets,previous=previous,free_bytes=2097152,candidate_sha=cap.MODEL_SHA256,identifier=str(uuid4()))
  receipt=cap.Receipt(cap.MODEL_SHA256,cap.MAIN_089_SHA256,i.path,True,True,p.receipt.receipt_id)
  provider=wire.CacheFixture(link,p,assets,capacity_receipt=receipt,cluster_kib=16)
  stock=link._stock
  def commit(sub,seq,payload):
   file_index=link.file
   reply=stock(sub,seq,payload)
   if sub==3 and file_index==1 and old._parse_ack(reply)[:2]==(3,0) and deleted:link.files.pop(deleted,None)
   return reply
  link._stock=commit
  provider.measure_capacity()
  return provider,assets,{k:len(v) for k,v in previous.items()}
 def test_full_pair_preserves_slot_alternate(self):
  p,a,b=self.make()
  out=SlotCommit(p).transfer(a,b,replace={"S1.GIF"},disposable={"S1.GIF"})
  self.assertEqual(out.chunks,2755)
  self.assertEqual(out.files,{"CAT.BIN":626800,"S1.GIF":12164,"S1.BIN":10,"S2.BIN":4})
  self.assertEqual(p.link.files["S2.BIN"],b"keep")
  self.assertEqual(p.counts[(13,10)],1)
 def test_no_permission_for_replacement(self):
  p,a,b=self.make()
  with self.assertRaisesRegex(wire.Stop,"disposal"):
   SlotCommit(p).transfer(a,b,replace={"S1.GIF"},disposable=set())
  self.assertEqual(p.counts[(13,8)],0)
 def test_other_file_loss_no_release(self):
  for deleted in ("S2.BIN","S1.BIN"):
   p,a,b=self.make(deleted)
   with self.assertRaisesRegex(wire.Stop,"directory differs"):
    SlotCommit(p).transfer(a,b,replace={"S1.GIF"},disposable={"S1.GIF"})
   self.assertEqual(p.counts[(13,10)],0)
 def test_stock_begin_capacity_recheck(self):
  p,a,b=self.make()
  orig=p.send
  def wrong(frame):
   orig(frame)
   if frame[3]==1:p.upcoming=old._ack(1,0,1)
  p.send=wrong
  with self.assertRaisesRegex(wire.Stop,"stock BEGIN reports insufficient"):
   SlotCommit(p).transfer(a,b,replace={"S1.GIF"},disposable={"S1.GIF"})
  self.assertEqual(p.counts[(1,0)],1)
  self.assertEqual(p.counts[(2,0)],0)
  self.assertEqual(p.counts[(13,10)],0)
 def test_existing_cat_not_auto_overwritten(self):
  _,a,b=self.make()
  b["CAT.BIN"]=123
  with self.assertRaises(wire.Stop):expected_directory(a,b,{"S1.BIN","S1.GIF"})
