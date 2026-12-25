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
from .collectors.rainy_battery import is_padded_wired_battery_notification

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
    FULL_METADATA_INTERVAL = 4.0

    def _guard(self, *, write=False, metadata=False):
        # Each call still performs the parent continuity, exact HID identity,
        # boot-node and process checks. Only the expensive full PnP/location
        # query is coalesced across adjacent operations on this same handle.
        # Refresh only at operation boundaries, outside the ACK deadline.
        # Failure never refreshes the timestamp or permits a report.
        last = getattr(self, "_last_full_metadata", None)
        full = metadata and (last is None or time.monotonic() - last >= self.FULL_METADATA_INTERVAL)
        super()._guard(write=write, metadata=full)
        if full:
            self._last_full_metadata = time.monotonic()

    def read_report(self, timeout_ms):
        # A valid asynchronous battery notification is not the outstanding E4.
        # Keep reading within the original window; never resend the request.
        require(1 <= timeout_ms <= 250, "invalid read timeout")
        end = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < end:
            raw = super().read_report(max(1, min(timeout_ms, int((end-time.monotonic())*1000))))
            if raw is None or not is_padded_wired_battery_notification(raw):
                return raw
        return None

    def permit_fresh_enter_after_busy(self, transport):
        # Original 4D5A firmware returns BUSY before assigning a session
        # or requesting ENTER when native LCD DMA is still active. A fresh
        # request is safe only after that exact observed refusal, never
        # after timeout, malformed ACK, partial write, or a live lease.
        trace = transport.protocol_traces[-1] if transport.protocol_traces else {}
        acks = trace.get("acks", ())
        commands = trace.get("commands", ())
        busy_retries = getattr(self, "_busy_enter_retries", 0)
        require(self.owner is transport and self.enter_attempted and transport.connected
                and not transport.armed and self.last_id1_sequence is None
                and busy_retries < 2 and trace.get("phase") == "enter"
                and trace.get("result") == "ENTER refused (02)"
                and [c["id"] for c in commands] == [5, 7, 4]
                and len(acks) >= 3 and acks[-1].get("status") == 2
                and acks[-1].get("value") == 4 and acks[-1].get("raw_received") is True
                and any(a.get("status") == 0xef and a.get("value") in (0, 2) for a in acks[:-1]),
                "no proven BUSY refusal or retry budget exhausted")
        self._guard(metadata=True)
        self._busy_enter_retries = busy_retries + 1
        self.enter_attempted = False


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


def _enter_when_ready(t, *, max_checks=20, pause=time.sleep):
    # Native animation and ENTER can race even after a fresh owner check.
    # Never retry a command with uncertain delivery; only a checked BUSY
    # refusal, or a read-only precondition rejection before any ENTER.
    require(type(max_checks) is int and 1 <= max_checks <= 20, "bounded entry checks")
    for _ in range(max_checks):
        try:
            return t.enter_monitor()
        except MonitorTransportError as exc:
            b = t._io
            if b.enter_attempted and str(exc) == "ENTER refused (02)":
                b.permit_fresh_enter_after_busy(t)
            elif b.enter_attempted or str(exc) != "current owner blocks monitor entry":
                raise
            pause(.12)
    raise MonitorTransportError("native LCD remained busy; no accepted ENTER")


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
        _enter_when_ready(t)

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
