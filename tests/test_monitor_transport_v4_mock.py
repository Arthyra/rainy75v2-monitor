"""Strict simulated 4D57 runtime; never instantiate actual I/O."""
import dataclasses
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from rainy75v2_monitor.monitor_transport import MonitorTransportError, SimulatedReportIO
from rainy75v2_monitor.monitor_transport_v3_mock import V3_MODEL_SHA256, V3SimulationPermit
from rainy75v2_monitor.monitor_transport_v4_mock import *
from rainy75v2_monitor.snapshot import SystemSnapshot


class V4Tests(unittest.TestCase):
    def fixture(self):
        b = V4SimulationBus()
        return b, V4SimulationPermit(b.device, V4_MODEL_SHA256, authorized=True)

    def host(self, *, entered=False):
        b, p = self.fixture()
        h = V4Simulation(b, p)
        h.connect()
        if entered:
            h.enter_monitor()
        return b, h

    def test_exact_permit_refuses_old_and_foreign_no_io(self):
        b, p = self.fixture()
        bad = [dataclasses.replace(p, authorized=False), dataclasses.replace(p, candidate_sha256=V3_MODEL_SHA256),
               dataclasses.replace(p, main_sha256="0"*64), dataclasses.replace(p, fixture="physical"),
               V3SimulationPermit(b.device, V3_MODEL_SHA256, authorized=True)]
        for item in bad:
            with self.assertRaises(MonitorTransportError):
                V4Simulation(b, item)
        def forbidden(*args):
            self.fail("arbitrary callback invoked")
        with self.assertRaises(MonitorTransportError):
            V4Simulation(SimulatedReportIO(b.device, forbidden, forbidden), p)
        self.assertEqual(list(b.command_ids), [])

    def test_old_capability_fails_before_owner_or_enter(self):
        for cap in (0x4d52, 0x4d53, 0x4d54, 0x4d56):
            b, p = self.fixture()
            b.capability = cap
            h = V4Simulation(b, p)
            with self.assertRaises(MonitorTransportError):
                h.connect()
            with self.assertRaises(MonitorTransportError):
                h.enter_monitor()
            self.assertEqual(list(b.command_ids), [0])

    def test_explicit_enter_and_five_second_cadence(self):
        b, h = self.host()
        self.assertEqual(h.owner, Owner.NATIVE)
        self.assertFalse(h.armed)
        with self.assertRaises(MonitorTransportError):
            h.send_snapshot(SystemSnapshot())
        self.assertEqual(list(b.command_ids), [0, 7])
        h.enter_monitor()
        self.assertEqual(h.owner, Owner.TRANSITION)
        for i in range(20):
            seq = h.send_snapshot(SystemSnapshot(cpu_pct=i))
            self.assertEqual(seq, b.seq)
            self.assertTrue(h.confirm_frame())
            self.assertEqual(h.owner, Owner.MONITOR)
            with self.assertRaises(MonitorTransportError):
                h.send_snapshot(SystemSnapshot())
            b.advance(5)
        self.assertEqual(h.exit_monitor(), Owner.NATIVE)
        self.assertFalse(h.armed)
        self.assertEqual(b.counts[1], 20)
        self.assertEqual(b.counts[4], 1)
        self.assertEqual(b.counts[2], 1)

    def test_fn_exit_before_sample_and_no_reentry(self):
        b, h = self.host(entered=True)
        h.send_snapshot(SystemSnapshot())
        self.assertTrue(h.confirm_frame())
        b.native_fn(Owner.CAT)
        b.advance(5)
        with self.assertRaises(MonitorTransportError):
            h.send_snapshot(SystemSnapshot())
        self.assertFalse(h.armed)
        self.assertEqual(h.owner, Owner.CAT)
        self.assertEqual(b.counts[1], 1)
        for action in (h.exit_monitor, h.confirm_frame, lambda: h.send_snapshot(SystemSnapshot())):
            with self.assertRaises(MonitorTransportError):
                action()
        self.assertEqual(b.counts[4], 1)
        self.assertEqual(b.counts[2], 0)

    def test_e3_during_visibility(self):
        b, h = self.host(entered=True)
        h.send_snapshot(SystemSnapshot())
        b.native_fn()
        with self.assertRaisesRegex(MonitorTransportError, "Fn disarmed"):
            h.confirm_frame()
        self.assertFalse(h.armed)
        self.assertEqual(b.counts[4], 1)

    def test_cat_explicit_monitor_entry_allowed(self):
        b, h = self.host()
        b.native_fn(Owner.CAT)
        self.assertEqual(h.read_owner(), Owner.CAT)
        h.enter_monitor()
        h.send_snapshot(SystemSnapshot())
        self.assertTrue(h.confirm_frame())

    def test_storage_and_transition_block_explicit_enter(self):
        for owner in (Owner.STORAGE, Owner.TRANSITION, Owner.MONITOR):
            b, h = self.host()
            b.owner = owner
            with self.assertRaises(MonitorTransportError):
                h.enter_monitor()
            self.assertEqual(b.counts[4], 0)
        b, h = self.host(entered=True)
        b.storage_fixture()
        with self.assertRaises(MonitorTransportError):
            h.send_snapshot(SystemSnapshot())
        self.assertEqual(h.owner, Owner.STORAGE)
        self.assertFalse(h.armed)
        self.assertEqual(b.counts[1], 0)

    def test_bad_owner_and_malformed_ack_fail_closed(self):
        for setting, value in (("override_reply", (0xef, 5)), ("override_reply", (0xa7, CAP_V4)),
                               ("drop_reply_id", 7), ("corrupt_reply_id", 7), ("fail_id", 7)):
            b, h = self.host(entered=True)
            setattr(b, setting, value)
            with self.assertRaises(MonitorTransportError):
                h.read_owner()
            self.assertFalse(h.armed)
            self.assertFalse(h.connected)
            self.assertIsNone(h.owner)
            before = list(b.command_ids)
            with self.assertRaises(MonitorTransportError):
                h.connect()
            self.assertEqual(before, list(b.command_ids))

    def test_bad_snapshot_ack_no_replay(self):
        b, h = self.host(entered=True)
        b.drop_reply_id = 1
        with self.assertRaises(MonitorTransportError):
            h.send_snapshot(SystemSnapshot())
        self.assertFalse(h.armed)
        self.assertEqual(b.counts[1], 1)
        self.assertEqual(b.counts[3], 0)

    def test_disconnect_stale_and_explicit_local_close(self):
        b, h = self.host(entered=True)
        h.send_snapshot(SystemSnapshot())
        b.disconnect_fixture()
        b.advance(5)
        with self.assertRaises(MonitorTransportError):
            h.send_snapshot(SystemSnapshot())
        self.assertFalse(h.connected)
        self.assertIsNone(h.owner)
        self.assertEqual(b.counts[1], 1)
        b, h = self.host(entered=True)
        b.advance(15)
        with self.assertRaises(MonitorTransportError):
            h.send_snapshot(SystemSnapshot())
        self.assertFalse(h.armed)
        self.assertIsNone(h.owner)
        h.disconnect()
        self.assertEqual(b.counts[2], 0)

    def test_bounded_long_session_sequence_wrap_and_unknown_metrics(self):
        b, h = self.host(entered=True)
        h._lease.sequence = 65535  # force wrap in this synthetic fixture only
        for i in range(1000):
            seq = h.send_snapshot(SystemSnapshot(cpu_pct=None, gpu_pct=0))
            self.assertEqual(seq, (65535+i)&65535)
            self.assertEqual(b.last_validity & 0x11, 0x10)  # unknown CPU, known zero GPU
            self.assertTrue(h.confirm_frame())
            b.advance(5)
        self.assertEqual(b.counts[1], 1000)
        self.assertEqual(len(b.command_ids), 256)
        self.assertEqual(h.exit_monitor(), Owner.NATIVE)

    def test_demo_and_cli_no_physical_output(self):
        for scenario in ("normal", "cat", "fn", "storage", "disconnect", "stale"):
            row = demo(scenario)
            self.assertTrue(row["offline"])
            self.assertFalse(row["device_output"])
            self.assertEqual(row["synthetic_command_counts"][4], 1)
            self.assertTrue(all("OFFLINE SIMULATION" in item["title"] for item in row["rows"]))
        proc = subprocess.run([sys.executable, "-m", "rainy75v2_monitor.monitor_transport_v4_mock", "--scenario", "fn"],
                              check=True, capture_output=True, text=True,
                              env={**os.environ,"PYTHONPATH":str(Path(__file__).resolve().parents[1]/"src")})
        row = json.loads(proc.stdout)
        self.assertEqual(row["rows"][-1]["event"], "stopped")
        self.assertFalse(row["device_output"])

if __name__ == "__main__":
    unittest.main()
