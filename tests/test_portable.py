"""No-device, no-registry tests for the real desktop launcher."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from rainy75v2_monitor.portable import main, self_test
from rainy75v2_monitor.gui_startup import idle_command

class PortableTests(unittest.TestCase):
    def test_no_device_selftest(self):
        r = self_test()
        self.assertTrue(r["ok"] and r["no_hardware"])
        self.assertEqual(set(r["native_frames"]), {"C", "D", "V3"})
    def test_explicit_new_report_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)/"test.json"
            self.assertEqual(main(["--self-test", str(p)]), 0)
            original = p.read_bytes()
            self.assertTrue(json.loads(original)["ok"])
            with self.assertRaises(FileExistsError):
                main(["--self-test", str(p)])
            self.assertEqual(p.read_bytes(), original)
    def test_frozen_startup_command_never_python_module_or_live(self):
        with tempfile.TemporaryDirectory() as td:
            exe = Path(td)/"Rainy75 Monitor.exe"; exe.touch()
            with patch("sys.frozen", True, create=True):
                cmd = idle_command(exe)
            self.assertEqual(cmd, f'"{exe}" --idle')
            self.assertNotIn("-m", cmd)

if __name__ == "__main__":
    unittest.main()
