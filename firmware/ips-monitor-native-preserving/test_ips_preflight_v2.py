"""Offline validation of exact 4D53 model; no transport or hardware."""
from pathlib import Path
import importlib.util,json,os,unittest
path=Path(__file__).parent/'ips_preflight_v2.py'
spec=importlib.util.spec_from_file_location('ips_preflight_v2',path);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class Tests(unittest.TestCase):
 def test_actual_private_model(self):
  stock_path=os.environ.get("RAINY_TEST_OFFLINE_STOCK")
  model_path=os.environ.get("RAINY_TEST_OFFLINE_V2_MODEL")
  if not stock_path or not model_path:self.skipTest("explicit optional offline firmware fixtures not supplied")
  s=Path(stock_path);m=Path(model_path)
  if not s.is_file() or not m.is_file():self.skipTest("private verified inputs not present")
  stock=s.read_bytes();model=m.read_bytes();results=json.loads(path.with_name("model-results.json").read_text(encoding="utf8"));r=v.real_preflight(stock,model,results);self.assertFalse(r["allowed"]);self.assertEqual(r["hook_count"],7);self.assertTrue(r["six_cloud_states_equal"])
  altered=bytearray(model);altered[0]^=1
  with self.assertRaises(v.PreflightError):v.audit_model(stock,bytes(altered),results)
  old_path=os.environ.get("RAINY_TEST_OFFLINE_MODEL")
  old=Path(old_path) if old_path else None
  if old is not None and old.is_file():
   with self.assertRaises(v.PreflightError):v.audit_model(stock,old.read_bytes(),results)
 def test_bad_stock(self):
  with self.assertRaises(v.PreflightError):v.audit_model(b"",b"",{})
if __name__=="__main__":unittest.main(verbosity=2)
