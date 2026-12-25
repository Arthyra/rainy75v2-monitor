import unittest
from asset_storage_mock import *
from asset_storage_mock import _plan
import dataclasses

class Tests(unittest.TestCase):
 def evidence(self):
  return SyntheticEvidence(*([True]*10))
 def pair(self):
  a=b'a'*626800;b=b'b'*12164
  return [(_plan(CAT_NAME,a),a),(_plan(S1_NAME,b),b)]
 def test_block_missing(self):
  e=self.evidence()
  for f in dataclasses.fields(e):
   with self.assertRaises(PermissionError):MockStorage(dataclasses.replace(e,**{f.name:False}))
 def test_no_actual(self):
  with self.assertRaises(PermissionError):activate_actual()
 def test_proof_and_complete(self):
  p=self.pair();m=MockStorage(self.evidence());ev=m.run(p)
  for entry,data in p:
   evs=[x for x in ev if x[0]=='data' and x[1]==entry.fat_83_name]
   self.assertEqual([x[2] for x in evs],list(range(entry.chunks)))
   self.assertEqual(sum(x[3] for x in evs),len(data));self.assertEqual(evs[-1][3],entry.final_chunk_bytes)
   self.assertEqual(m.stored[entry.fat_83_name],data)
  self.assertEqual(p[0][0].chunks,2702);self.assertEqual(p[0][0].final_chunk_bytes,168)
  self.assertEqual(p[1][0].chunks,53);self.assertEqual(p[1][0].final_chunk_bytes,100)
 def test_failure_stops_no_retry(self):
  p=self.pair()
  for at in (1,2,3,50,2704,2705,2706,2707,2757,2763):
   m=MockStorage(self.evidence(),fail_at=at)
   with self.assertRaises(MockFailure):m.run(p)
   self.assertEqual(len(m.events),at)
   with self.assertRaises(MockFailure):m.event("no_retry",CAT_NAME)
 def test_bad_asset_pin(self):
  with self.assertRaises(ValueError):exact_plan(b'a'*626800,b'b'*12164)
 def test_plan_tamper_preblocked(self):
  p=self.pair();m=MockStorage(self.evidence())
  p[1]=(p[1][0],b'x'*12164)
  with self.assertRaises(ValueError):m.run(p)
  self.assertEqual(m.events,[])
 def test_wrong_file_order(self):
  m=MockStorage(self.evidence())
  with self.assertRaises(ValueError):m.run(self.pair()[::-1])
  self.assertEqual(m.events,[])
if __name__=='__main__':unittest.main()
