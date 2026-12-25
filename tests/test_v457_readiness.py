import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rainy75v2_monitor import v457_readiness as r


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "v457-012345abcdef-4D57-program-result.private.json"
        self.fixture = dict(state="verified_held_in_bootloader", reason=None,
            image_bytes=540672, expected_sha256=r.V4_MODEL_SHA256,
            program_count=8721, verify_count=9655,
            erase_requested=True, erase_acked=True, flush_acked=True,
            activation_sent=False, erase_bounds_verified=False,
            bank2_region_same_as_installed_v3=True, elapsed_s=45.)

    def check(self, **change):
        self.path.write_text(json.dumps(dict(self.fixture, **change)), encoding="utf-8")
        return r.inspect_program_result(self.path)

    def test_historical_report_only(self):
        with patch.dict("sys.modules", {"hid": None}):
            result = self.check()
        self.assertIn("before activation",result)
        self.assertIn("does not prove",result)
        self.assertIn("No device access is unlocked",result)

    def test_failed_short_other_image_synthetic_or_malformed(self):
        for changes in ({"state":"stopped"}, {"image_bytes":540671}, {"verify_count":9654},
                        {"flush_acked":1}, {"activation_sent":True}, {"expected_sha256":"0"*64},
                        {"synthetic":False}, {"elapsed_s":float("nan")}, {"elapsed_s":True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.check(**changes)
        for contents in ('{"state":"x","state":"y"}', " " * 17000, "[]"):
            self.path.write_text(contents,encoding="utf-8")
            with self.assertRaises(ValueError):
                r.inspect_program_result(self.path)

    def test_new_4d58_program_record_must_match_exact_4d58_hash(self):
        self.path=self.path.with_name("v458-012345abcdef-4D58-program-result.private.json")
        self.assertIn("4D58 record",self.check(expected_sha256=r.V458_MODEL_SHA256))
        with self.assertRaises(ValueError):
            self.check(expected_sha256=r.V4_MODEL_SHA256)
        self.path=self.path.with_name("v457-012345abcdef-4D58-program-result.private.json")
        with self.assertRaises(ValueError):
            self.check(expected_sha256=r.V458_MODEL_SHA256)

    def test_4d5a_record_remains_read_only(self):
        self.path=self.path.with_name("v45a-012345abcdef-4D5A-program-result.private.json")
        result=self.check(expected_sha256=r.V45A_MODEL_SHA256)
        self.assertIn("4D5A record",result)
        self.assertIn("No device access is unlocked",result)
        with self.assertRaises(ValueError):
            self.check(expected_sha256=r.V459_MODEL_SHA256)

    def test_never_reads_wrong_name(self):
        self.path=self.path.with_name("v3-activation-result.private.json")
        with self.assertRaisesRegex(ValueError, "Select the private 4D57"):
            r.inspect_program_result(self.path)

    def test_local_assets_are_fixed_and_not_identified_by_name_or_size(self):
        from hashlib import sha256
        folder=self.path.parent
        self.assertIn("not found",r.asset_summary(r.inspect_assets(folder)))
        (folder/"CAT.BIN").write_bytes(b"wrong")
        (folder/"S1.GIF").write_bytes(b"\0"*12164)
        result=r.asset_summary(r.inspect_assets(folder))
        self.assertIn("wrong file size",result)
        self.assertIn("wrong contents",result)
        with patch.object(r,"ASSET_PINS",(("CAT.BIN",5,sha256(b"wrong").hexdigest()),
                                        ("S1.GIF",12164,sha256(b"\0"*12164).hexdigest()))):
            self.assertIn("not verified on the screen",r.asset_summary(r.inspect_assets(folder)))

    def test_sibling_subfolder_not_followed(self):
        folder=self.path.parent
        (folder/"subfolder").mkdir()
        (folder/"subfolder"/"CAT.BIN").write_bytes(b"x")
        self.assertEqual(r.inspect_assets(folder),(("CAT.BIN","not found"),("S1.GIF","not found")))
