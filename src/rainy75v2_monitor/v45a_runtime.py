"""Experimental Windows wired 4D5A RAM monitor; default is no-device dry run.

Separate from the V3 runtime: its own installed-image assertion (the exact
4D5A + BE17 candidate), capability A7/4D5A and read-only owner queries. A
user-provided independent installed-image assertion is required before any HID
import; it is operator-supplied provenance, not proof from this runtime. The
V3 gate is not widened. No flashing, storage writes, probing unknown/stock
firmware, or arbitrary HID.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import json
import sys
import time

from . import monitor_transport_v45a_serial as serial
from . import v3_runtime as v3
from .monitor_transport import MAIN_089_SHA256, MonitorTransportError
from .monitor_transport_v2_mock import SimulatedNativeMonitorV2
from .v45a_capacity import MODEL_SHA256 as V4_MODEL_SHA256
CAP_V4=0x4D5A
from .snapshot import SystemSnapshot
from .telemetry import OfflineTelemetrySession, build_offline_envelope

VID, PID, PAGE, USAGE, IFACE, RELEASE = v3.VID, v3.PID, v3.PAGE, v3.USAGE, v3.IFACE, v3.RELEASE
ASSERTION = "I independently verified the installed 4D5A IPS image and original main 0.89"
require = v3.require


@dataclass(frozen=True)
class InstallAssertion:
    path: bytes
    serial: str
    installed_sha256: str
    main_sha256: str
    method: str
    verification_ref: str
    confirmation: str
    duration_seconds: int
    allow_legacy_089_checksum: bool = False

    def meets_gate(self):
        return (
          type(self.path) is bytes and b"\0" not in self.path and
          self.path.lower().startswith((b"\\\\?\\hid#vid_36b0&pid_3075&mi_02#", b"\\\\?\\hid#vid_36b0&pid_3075&mi_02&")) and
          type(self.serial) is str and bool(self.serial.strip()) and
          self.installed_sha256 == V4_MODEL_SHA256 and self.main_sha256 == MAIN_089_SHA256 and
          self.method in ("full-image-readback", "verified-program-and-full-byte-verify") and
          type(self.verification_ref) is str and bool(self.verification_ref.strip()) and
          self.confirmation == ASSERTION and type(self.duration_seconds) is int and 15 <= self.duration_seconds <= 1800 and
          type(self.allow_legacy_089_checksum) is bool)


def _caps(p):
    require(type(p) is InstallAssertion and p.meets_gate(), "independent installed 4D5A image assertion required")
    return v3._windows_caps(p.path)


class _Boundary(v3._Boundary):
    # 4D5A reads visibility as a freshness barrier in any lease state.
    OWNER_QUERY_IDS = (serial.VISIBILITY_ID, serial.OWNER_ID)


class _Live45ATransport(v3._LiveV3Transport):
    """Separate physical type bound to the exact 4D5A assertion only."""
    @staticmethod
    def _valid(io, permit):
        return (type(io) is _Boundary and v3._active is io and io.permit is permit and
                type(permit) is InstallAssertion and permit.meets_gate() and
                io.handle is not None and time.monotonic() < io.deadline)


def _physical_commissioning_gate():
    # Operator text, exact known hashes and a user-selected JSON file do not
    # authorize the first commissioning run of a still-unaccepted candidate.
    raise MonitorTransportError("4D5A physical acceptance not commissioned; no HID opened")


def _open_live(p, *, explicit_live=False):
    require(explicit_live is True and type(p) is InstallAssertion and p.meets_gate(),
            "independent installed 4D5A image assertion and explicit live flag required")
    _physical_commissioning_gate()
    require(sys.platform == "win32", "experimental live mode is Windows wired only")
    require(v3._active is None, "one live transport per process")
    v3._wobhub_closed()
    import hid
    location = v3._check_descriptor(hid, p, metadata=True, caps=_caps)
    handle = hid.device()
    try:
        handle.open_path(p.path)
        require(handle.get_serial_number_string() == p.serial, "opened serial mismatch")
        handle.set_nonblocking(False)
        boundary = _Boundary(hid, p, handle, location, time.monotonic() + p.duration_seconds, caps=_caps)
        v3._active = boundary
        result = object.__new__(_Live45ATransport)
        boundary.owner = result
        SimulatedNativeMonitorV2.__init__(result, boundary, p, timeout_seconds=2.5, attempts=7)
        serial.bind(result)
        return result
    except BaseException:
        v3._active = None
        handle.close()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="EXPERIMENTAL live RAM-only 4D5A operation; no firmware flashing")
    parser.add_argument("--read-only", action="store_true", help="with --live: capability and owner only; no ENTER or telemetry")
    parser.add_argument("--serial")
    parser.add_argument("--path", help="Exact Windows HID path including MI_02")
    parser.add_argument("--installed-sha256")
    parser.add_argument("--main-sha256")
    parser.add_argument("--verification-method", choices=["full-image-readback", "verified-program-and-full-byte-verify"])
    parser.add_argument("--verification-ref", help="Your independently verified installation record reference")
    parser.add_argument("--confirm-installation", help="Exact independent verification assertion")
    parser.add_argument("--allow-legacy-089-checksum", action="store_true")
    parser.add_argument("--samples", type=int, default=13)
    parser.add_argument("--max-seconds", type=int, default=120)
    a = parser.parse_args(argv)
    if not 1 <= a.samples <= 360:
        parser.error("samples must be 1..360")
    if not a.live:
        session = OfflineTelemetrySession.create()
        frame = build_offline_envelope(session.next_body(SystemSnapshot()))
        print(json.dumps({"dry_run": True, "device_output": False, "physical_gate_open": False, "capability": "A7/4D5A",
                          "example_frame": frame.hex(), "samples_requested": a.samples}))
        return 0
    if not all((a.path, a.serial, a.installed_sha256, a.main_sha256, a.verification_method,
                a.verification_ref, a.confirm_installation)):
        parser.error("live mode requires exact path, serial, both hashes and independent verification assertion/method/reference")
    if a.read_only:
        a.samples = 1
    if not 15 <= a.max_seconds <= 1800 or a.max_seconds < (a.samples - 1) * 5 + 15:
        parser.error("explicit bounded duration must allow sample schedule plus 15-second margin (15..1800)")
    try:
        p = InstallAssertion(a.path.encode("ascii"), a.serial, a.installed_sha256, a.main_sha256,
                             a.verification_method, a.verification_ref, a.confirm_installation,
                             a.max_seconds, a.allow_legacy_089_checksum)
    except UnicodeEncodeError:
        parser.error("exact ASCII HID path required")
    t = None; idle = False
    try:
        t = _open_live(p, explicit_live=True)
        owner = t.connect()
        if a.read_only:
            print(json.dumps({"capability": f"A7/{CAP_V4:04X}", "owner": owner.name,
                              "dma_or_panel_verified": False}), flush=True)
            return 0
        from .collectors import collect_snapshot
        t.enter_monitor()

        # EXIT on clean completion or Ctrl+C outside an uncertain command.
        # Catch interrupts after successful frame only via a controlled sleep.
        def paced_sleep(duration):
            nonlocal idle
            idle = True
            time.sleep(duration)
            idle = False
        v3._run(t, collect_snapshot, samples=a.samples, sleep=paced_sleep,
                on_sample=lambda i, s, v: print(json.dumps({"sample": i, "sequence": s, "dma_completed": True,
                                                           "owner": t.owner.name}), flush=True))
        t.check_continuity()
        t.exit_monitor()
        return 0
    except KeyboardInterrupt:
        if t is not None and idle and t.armed:
            try:
                t.check_continuity()
                t.exit_monitor()
            except Exception:
                pass
        print("Interrupted; closed without replay. Native stale timeout may restore display.", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"Stopped: {type(e).__name__}: {e}. No automatic re-entry or replay.", file=sys.stderr)
        return 1
    finally:
        if t is not None:
            t.close()


if __name__ == "__main__":
    raise SystemExit(main())
