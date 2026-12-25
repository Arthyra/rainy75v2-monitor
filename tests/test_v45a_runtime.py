"""Fake-only 4D5A public runtime tests; no actual device import/open."""
import contextlib
import dataclasses
import io
import json
import sys
import unittest
from unittest.mock import patch

from rainy75v2_monitor import v3_runtime as v3
from rainy75v2_monitor import v45a_runtime as r
from rainy75v2_monitor.monitor_transport import MonitorTransportError
from rainy75v2_monitor.monitor_transport_v3_mock import V3_MODEL_SHA256
from rainy75v2_monitor.monitor_transport_v4_mock import Owner
from rainy75v2_monitor.monitor_transport_v45a_serial import V4_MODEL_SHA256
from rainy75v2_monitor.protocol import build_be1a
from rainy75v2_monitor.snapshot import SystemSnapshot
from test_monitor_transport_v3_mock import V3Bus
from test_monitor_transport_v45a_serial import Cached45ABus
from test_v3_runtime import FakeHid

PATH = b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#mock"
LIVE = ["--live", "--path", PATH.decode(), "--serial", "mock-sn", "--installed-sha256", V4_MODEL_SHA256,
        "--main-sha256", r.MAIN_089_SHA256, "--verification-method", "full-image-readback",
        "--verification-ref", "mock independent record", "--confirm-installation", r.ASSERTION,
        "--samples", "3", "--max-seconds", "60"]


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.p = r.InstallAssertion(PATH, "mock-sn", V4_MODEL_SHA256, r.MAIN_089_SHA256,
                                    "full-image-readback", "mock independent record", r.ASSERTION, 120)

    def with_fake(self, bus):
        fake = FakeHid(self.p, bus)
        stack = contextlib.ExitStack()
        # Only this synthetic fixture replaces the closed commissioning gate.
        stack.enter_context(patch.object(r, "_physical_commissioning_gate"))
        stack.enter_context(patch.dict(sys.modules, {"hid": fake}))
        stack.enter_context(patch.object(sys, "platform", "win32"))
        stack.enter_context(patch.object(v3, "_wobhub_closed"))
        stack.enter_context(patch.object(v3, "_location", return_value=(("mock-location",), "mock-container")))
        stack.enter_context(patch.object(v3, "_windows_caps", return_value=(r.VID, r.PID, r.PAGE, r.USAGE, 257, 257, "mock-sn")))
        self.addCleanup(stack.close)
        return fake

    def open(self, bus):
        t = r._open_live(self.p, explicit_live=True)
        t._clock = bus.clock
        t._sleep = bus.sleep
        self.addCleanup(t.close)
        return t

    def test_default_dry_run_no_hid_available(self):
        with patch.dict(sys.modules, {"hid": None}), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(r.main([]), 0)
            self.assertIn('"capability": "A7/4D5A"', out.getvalue())
            self.assertIn('"device_output": false', out.getvalue())

    def test_valid_operator_assertion_cannot_unlock_cli_or_backend(self):
        with patch.object(v3, "_wobhub_closed", side_effect=AssertionError("OS access")), \
             patch.dict(sys.modules, {"hid": None}), contextlib.redirect_stderr(io.StringIO()) as err:
            for args in ([], ["--read-only"]):
                self.assertEqual(r.main(LIVE + args), 1)
            self.assertIn("physical acceptance", err.getvalue())
            with self.assertRaisesRegex(MonitorTransportError, "physical acceptance"):
                r._open_live(self.p, explicit_live=True)
            self.assertIsNone(v3._active)

    def test_missing_assertion_or_flag_before_import(self):
        fake = self.with_fake(Cached45ABus())
        with self.assertRaises(MonitorTransportError):
            r._open_live(self.p)
        for key, bad in (("installed_sha256", V3_MODEL_SHA256), ("installed_sha256", "0" * 64),
                         ("main_sha256", "0" * 64), ("confirmation", "yes"),
                         ("method", "reported version"), ("verification_ref", ""), ("path", b"mock"),
                         ("serial", "")):
            with self.assertRaises(MonitorTransportError):
                r._open_live(dataclasses.replace(self.p, **{key: bad}), explicit_live=True)
        self.assertFalse(fake.open_calls)
        self.assertFalse(fake.bus.writes)

    def test_v3_and_457_gates_stay_separate(self):
        fake = self.with_fake(Cached45ABus())
        with self.assertRaises(MonitorTransportError):
            v3._open_live(self.p, explicit_live=True)  # the V3 opener rejects the 4D5A assertion type
        self.assertIsNone(v3._active)
        pv = v3.InstallAssertion(PATH, "mock-sn", V3_MODEL_SHA256, r.MAIN_089_SHA256,
                                 "full-image-readback", "mock independent record", v3.ASSERTION, 120)
        with self.assertRaises(MonitorTransportError):
            r._open_live(pv, explicit_live=True)
        self.assertFalse(fake.open_calls)
        self.assertFalse(fake.bus.writes)

    def test_nonunique_boot_and_wrong_geometry_preopen(self):
        fake = self.with_fake(Cached45ABus())
        fake.multiple = True
        with self.assertRaises(MonitorTransportError):
            r._open_live(self.p, explicit_live=True)
        fake.multiple = False
        fake.boot = True
        with self.assertRaises(MonitorTransportError):
            r._open_live(self.p, explicit_live=True)
        fake.boot = False
        with patch.object(v3, "_windows_caps", return_value=(r.VID, r.PID, r.PAGE, r.USAGE, 65, 65, "mock-sn")):
            with self.assertRaises(MonitorTransportError):
                r._open_live(self.p, explicit_live=True)
        self.assertFalse(fake.open_calls)
        self.assertFalse(fake.bus.writes)

    def test_thirteen_exact_samples_exit_and_read_only_owner(self):
        bus = Cached45ABus(busy=True, old_dma=True, delayed_fifo=True)
        self.with_fake(bus)
        t = self.open(bus)
        t.connect()
        t.enter_monitor()
        count = []
        v3._run(t, lambda **kw: SystemSnapshot(), samples=13, clock=bus.clock, sleep=bus.sleep,
                on_sample=lambda i, s, v: count.append((i, s, v.sequence, t.owner)))
        self.assertEqual(len(count), 13)
        self.assertTrue(all(a == b and owner == Owner.MONITOR for _, a, b, owner in count))
        self.assertEqual(bus.ids().count(1), 13)
        self.assertEqual(bus.ids().count(4), 1)
        self.assertEqual(t.exit_monitor(), Owner.NATIVE)
        self.assertEqual(bus.ids().count(2), 1)
        t.close()
        # One bounded live session through the CLI, then read-only capability
        # and owner: no ENTER and no telemetry.
        bus = Cached45ABus()
        self.with_fake(bus)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(r.main(LIVE + ["--samples", "1"]), 0)
        self.assertEqual([json.loads(line)["dma_completed"] for line in out.getvalue().splitlines()], [True])
        self.assertEqual((bus.ids().count(1), bus.ids().count(4), bus.ids().count(2)), (1, 1, 1))
        bus = Cached45ABus()
        self.with_fake(bus)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(r.main(LIVE + ["--read-only"]), 0)
        report = json.loads(out.getvalue())
        self.assertEqual((report["capability"], report["owner"], report["dma_or_panel_verified"]),
                         ("A7/4D5A", "NATIVE", False))
        self.assertEqual(bus.ids(), [0, 5, 7])
        self.assertIsNone(v3._active)

    def test_fn_page_change_stops_run_without_replay(self):
        bus = Cached45ABus()
        self.with_fake(bus)
        t = self.open(bus)
        t.connect()
        t.enter_monitor()
        bus.native_fn(Owner.CAT)
        with self.assertRaisesRegex(MonitorTransportError, "CAT owns the screen"):
            v3._run(t, lambda **kw: SystemSnapshot(), samples=5, clock=bus.clock, sleep=bus.sleep)
        self.assertNotIn(1, bus.ids())
        self.assertFalse(t.armed)
        self.assertEqual(t.exit_monitor(), Owner.CAT)
        self.assertNotIn(2, bus.ids())  # the firmware already released; no EXIT is sent

    def test_boundary_allowlist_is_read_only_owner_plus_lease_frames(self):
        bus = Cached45ABus()
        self.with_fake(bus)
        t = self.open(bus)
        before = len(bus.writes)
        self.assertEqual(t._io.write_report(build_be1a(31, 5), 100), 256)  # barrier while unarmed
        self.assertEqual(t._io.write_report(build_be1a(31, 7), 100), 256)  # owner query
        for frame in (build_be1a(31, 8), build_be1a(31, 9), build_be1a(31, 10),  # storage control
                      build_be1a(31, 7, b"x"), build_be1a(31, 11), build_be1a(2), build_be1a(5),
                      build_be1a(1, 0, b"CAT     BIN" + bytes(7)), build_be1a(11, 14), build_be1a(13, 0)):
            with self.assertRaises(MonitorTransportError):
                t._io.write_report(frame, 100)
        self.assertEqual(len(bus.writes), before + 2)

    def test_v3_boundary_still_refuses_owner_query(self):
        pv = v3.InstallAssertion(PATH, "mock-sn", V3_MODEL_SHA256, r.MAIN_089_SHA256,
                                 "full-image-readback", "mock independent record", v3.ASSERTION, 120)
        bus = V3Bus()
        fake = FakeHid(pv, bus)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, {"hid": fake}))
            stack.enter_context(patch.object(sys, "platform", "win32"))
            stack.enter_context(patch.object(v3, "_wobhub_closed"))
            stack.enter_context(patch.object(v3, "_location", return_value=(("mock-location",), "mock-container")))
            stack.enter_context(patch.object(v3, "_read_windows_caps", return_value=(r.VID, r.PID, r.PAGE, r.USAGE, 257, 257, "mock-sn")))
            t = v3._open_live(pv, explicit_live=True)
            try:
                with self.assertRaises(MonitorTransportError):
                    t._io.write_report(build_be1a(31, 7), 100)
                with self.assertRaises(MonitorTransportError):
                    t._io.write_report(build_be1a(31, 5), 100)  # no lease: still refused for V3
            finally:
                t.close()
        self.assertFalse(fake.bus.writes)

    def test_read_only_live_still_needs_the_full_assertion(self):
        with patch.dict(sys.modules, {"hid": None}), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                r.main(["--live", "--read-only"])


if __name__ == "__main__":
    unittest.main()
