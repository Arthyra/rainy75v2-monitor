"""Offline tests; fixture proof is expressly synthetic."""
import unittest
import os
from dataclasses import replace
from pathlib import Path
from ips_preflight import *

FIXTURE=SyntheticProof(VID,APP_PID,VID,IPS_BOOT_PID,1024,13,ERASE_END,STOCK_SHA,True,True,True)
class Tests(unittest.TestCase):
    def test_all_byte_coverage(self):
        for kind in ("candidate","official-recovery"):
            p=mock_plan(FIXTURE,kind)
            prog=bytearray(p.image_bytes)
            ver=bytearray(p.image_bytes)
            for span in p.program:
                self.assertLessEqual(span.length,62)
                self.assertLessEqual(span.offset+span.length,p.image_bytes)
                for k in range(span.offset,span.offset+span.length): prog[k]+=1
            for span in p.verify:
                self.assertEqual(span.length,56)
                self.assertLessEqual(span.offset+span.length,p.image_bytes)
                for k in range(span.offset,span.offset+span.length): ver[k]+=1
            self.assertEqual(set(prog),{1})
            self.assertNotIn(0,ver)
            self.assertLessEqual(max(ver),2)
            result = run_mock(FIXTURE,kind)
            self.assertEqual(result.state,"completed")
            self.assertEqual(result.events[0], ("erase", 0, ERASE_END-BASE))
            self.assertGreater(result.events[0][2], p.image_bytes)
    def test_no_wrong_target_or_missing_evidence(self):
        for kwargs in (dict(app_vid=0),dict(app_pid=0x3071),dict(boot_pid=0x3079),dict(boot_pid=0x3071),
                       dict(boot_vid=0),dict(capacity_kib=None),dict(capacity_kib=512),dict(chip_series=None),
                       dict(chip_series=12),dict(erase_end=None),dict(erase_end=0x08100000),
                       dict(official_recovery_sha=None),dict(official_recovery_sha="0"*64),
                       dict(recovery_route_reviewed=False),dict(same_device_identity=False),dict(confirmed_mock_only=False)):
            with self.subTest(kwargs=kwargs):
                r=run_mock(replace(FIXTURE,**kwargs),"candidate")
                self.assertEqual(r.state,"stopped")
                self.assertEqual(r.events,())
    def test_failures_stop_no_retry(self):
        plan=mock_plan(FIXTURE,"candidate")
        total=1+len(plan.program)+len(plan.verify)+1
        for index in [1,2,1+len(plan.program),2+len(plan.program),total-1,total]:
            with self.subTest(index=index):
                r=run_mock(FIXTURE,"candidate",fail_at=index)
                self.assertEqual(r.state,"stopped")
                self.assertEqual(len(r.events),index)
    def test_corruption_stops_before_complete(self):
        for offset in [0,MONITOR_BYTES//2,MONITOR_BYTES-1]:
            r=run_mock(FIXTURE,"candidate",corrupt_verify=offset)
            self.assertEqual(r.state,"stopped")
            self.assertNotIn("complete",[e[0] for e in r.events])
    def test_bad_images(self):
        with self.assertRaises(PreflightError): pad_recovery(b"X"*STOCK_BYTES)
        with self.assertRaises(PreflightError): audit_images(b"",b"")
    def test_real_private_images_if_present(self):
        stock_path=os.environ.get("RAINY_TEST_OFFLINE_STOCK")
        model_path=os.environ.get("RAINY_TEST_OFFLINE_MODEL")
        if not stock_path or not model_path:self.skipTest("explicit optional offline firmware fixtures not supplied")
        stock=Path(stock_path)
        candidate=Path(model_path)
        if not (stock.is_file() and candidate.is_file()):self.skipTest("Private verified input files not present")
        a,b=stock.read_bytes(),candidate.read_bytes()
        report=audit_images(a,b)
        self.assertEqual(report["actual_changed_stock_bytes"],22)
        self.assertFalse(real_preflight(a,b).permitted)
        modified=bytearray(b);modified[0]^=1
        with self.assertRaises(PreflightError):audit_images(a,bytes(modified))

if __name__=="__main__":unittest.main(verbosity=2)
