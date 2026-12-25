"""Fixed 4D57 CAT/S1 transaction, using actual stock E4 cached report bytes.

No device is opened by this module. WireSession operates on an already bound,
exclusive, serialized provider. The only invokable provider shipped here is
in-memory; actual flash/backup/space/authorization gates remain closed.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import hashlib
from pathlib import Path
import re
import struct
from uuid import uuid4

import asset_install_dryrun as old

ACK_READ = bytes.fromhex("be e4 0a 84 04 00 00 34 02 ed").ljust(256, b"\0")
CAP = (13, 0xa7, 0x4d57)
NATIVE, LOCK = (13, 0xef, 0), (13, 0xef, 4)
POLL_LIMIT = 32


class Stop(RuntimeError):
    """The transaction must stop. Never automatically replay, abort or release."""


@dataclass(frozen=True)
class Result:
    files: dict
    chunks: int
    discarded_cached_replies: int
    directory_barriers: int


class WireSession:
    """Single-use fixed transaction; the caller owns external prerequisites.

    send(report) submits once; cached(ACK_READ) returns one raw reply (no
    request token). Both must be bounded by the provider's session deadline.
    A provider must check same device/path/generation/exclusive ownership on
    every operation. A delayed independent writer cannot be detected by E4.
    """
    def __init__(self, provider):
        if type(provider) not in (CacheFixture, CaptureReader):
            raise PermissionError('only offline model or passive capture, no device backend')
        self.provider = provider
        self.cap = provider.cap if type(provider) is CacheFixture else CAP
        self.last = None
        self.used = False
        self.discarded = self.barriers = self.chunks = 0

    def observe(self):
        raw = self.provider.cached(ACK_READ)
        try:
            return old._parse_ack(raw)
        except old.InstallError as exc:
            raise Stop("invalid cached E4 report") from exc

    def exchange(self, sub, n, payload, accept, *, ctrl=False):
        if self.last is None:
            self.last = self.observe()
        prev = self.last
        if accept(prev):
            raise Stop("cached reply already matches; a distinct barrier is required")
        self.provider.send(old._frame(sub, n, payload, 31 if ctrl else None).ljust(256, b"\0"))
        for _ in range(POLL_LIMIT):
            ack = self.observe()
            if ack == prev:
                self.discarded += 1
                continue
            if ack[0] == sub and ack[1] == 255:  # stock pending / not a completion
                continue
            if not accept(ack):
                raise Stop(f"unexpected E4 for sub {sub}, selector {n}: {ack!r}")
            self.last = ack
            return ack
        raise Stop(f"no fresh completion for sub {sub}, selector {n}; no replay")

    def ctrl(self, selector, accept):
        return self.exchange(13, selector, b"", accept, ctrl=True)

    def state(self, pairs):
        return self.ctrl(9, lambda a: a[0] == 13 and (a[1]-0xf0, a[2]) in pairs)

    def settle(self, want, wait):
        for _ in range(POLL_LIMIT):
            result = self.state({want, wait})
            if (result[1]-0xf0, result[2]) == want:
                return
            self.ctrl(7, lambda a: a == LOCK)  # separate consecutive equal ID9 replies
        raise Stop("storage guard did not settle; no release")

    def directory(self, *, initial=False):
        def word(sub, offset):
            return self.exchange(sub, offset, b"", lambda a: a[:2] == (sub, 0))[2]
        header = word(10, 0)
        count, size = divmod(header, 256)
        if (count==0) != (size==0) or (not initial and count<2) or count > 32:
            raise Stop("bad directory header")
        data = bytearray()
        for offset in range(0, size, 2):
            if offset:
                # A LIST word contains no offset. An unchanged previous word
                # is indistinguishable from a new one. ID9 has a different sub
                # and does not rebuild the stock directory snapshot (unlike LIST10).
                if initial:
                    self.ctrl(7, lambda a: a == NATIVE)
                else:
                    self.state({(old.COMPLETE, 2)})
                self.barriers += 1
            data.extend(word(11, offset).to_bytes(2, "little"))
        rows = {}
        for line in bytes(data[:size]).strip().splitlines():
            match = re.fullmatch(rb"([A-Za-z0-9_.-]+)[ \t]+([0-9]+)", line)
            if not match:
                raise Stop("malformed directory")
            name = match[1].decode("ascii").upper()
            if name in rows:
                raise Stop("duplicate directory entry")
            rows[name] = int(match[2])
        if len(rows) != count:
            raise Stop("directory count mismatch")
        return rows

    def transfer(self, assets, before, *, replace):
        # This is deliberately not a public live install function. Deployment
        # needs real prior file backups, FAT space and a verified install receipt.
        if self.used:
            raise Stop("spent session")
        self.used = True
        self.provider.check_permit(assets, before, replace)
        self.last = self.observe()
        if self.last == self.cap:
            self.ctrl(7, lambda a: a == NATIVE)  # force CAP freshness
        self.ctrl(0, lambda a: a == self.cap)
        self.ctrl(7, lambda a: a == NATIVE)
        self.state({(old.IDLE, 0), (old.IDLE, 2)})
        if self.directory(initial=True) != before:
            raise Stop("initial directory differs from authorized backup snapshot")
        self.ctrl(8, lambda a: a == (13, 0, 8))
        self.settle((old.READY, 0), (old.PAUSING, 0))
        self.ctrl(7, lambda a: a == LOCK)
        for i, asset in enumerate(assets):
            existed = asset.name in before
            self.exchange(1, 0, asset.wire_name + struct.pack("<IH", asset.size, asset.crc),
                          lambda a: a[0] == 1 and (a[1] == 0 or (a[1] == 6 and existed and asset.name in replace)))
            self.state({(old.WRITING, i)})
            for offset in range(0, asset.size, old.CHUNK):
                seq = offset // old.CHUNK
                self.exchange(2, seq, asset.data[offset:offset+old.CHUNK], lambda a: a == (2, 0, seq))
                self.chunks += 1
            # Upstream does NOT establish the meaning of END.value. Verify
            # fresh sub3/status0, then firmware readback and directory lengths.
            self.exchange(3, 0, struct.pack("<H", asset.crc), lambda a: a[:2] == (3, 0))
            self.settle((old.COMPLETE if i else old.READY, i+1), (old.VERIFY, i))
        rows = self.directory()
        expected = dict(before)
        expected.update({asset.name: asset.size for asset in assets})
        if rows != expected:
            raise Stop("directory differs from exact expected files; no release")
        self.state({(old.COMPLETE, 2)})
        self.ctrl(10, lambda a: a == (13, 1, 10))
        self.state({(old.IDLE, 2)})
        self.ctrl(7, lambda a: a == NATIVE)
        return Result(rows, self.chunks, self.discarded, self.barriers)


class CacheFixture:
    """Models the *last response only* mailbox in stock 0.89. No custom
    token/timestamp, positive ACK cannot be inferred from a send returning."""
    def __init__(self, link, permit, assets, *, capacity_receipt=None, cluster_kib=None):
        self.guard = old.Installer(link, permit, assets)
        self.link = link
        self.cap = CAP
        self.capacity_receipt = capacity_receipt
        self.cluster_kib = cluster_kib
        self.inspection_open = False
        self.inspection = self.measurement = None
        self.capacity_started = False
        self.capacity_pending = False
        if capacity_receipt is not None:
            from rainy75v2_monitor import v458_capacity as v458
            if (type(capacity_receipt) is not v458.Receipt or
                    capacity_receipt.candidate_sha256 != v458.MODEL_SHA256 or
                    permit.receipt.installed_sha != v458.MODEL_SHA256 or
                    capacity_receipt.identity != link.identities[0].path or
                    capacity_receipt.receipt_id != permit.receipt.receipt_id):
                raise Stop("4D58 fixture candidate/receipt/identity mismatch")
            v458.minimum_allocation(cluster_kib)
            self.cap = v458.CAP
        elif link.cap == 0x4d58:
            raise Stop("4D58 requires same-link capacity fixture")
        self.cache = old._ack(*self.cap)
        self.upcoming = None
        self.reads = 0
        self.active = False
        self.counts = Counter()

    def measure_capacity(self):
        """Use the identical fake mailbox/identity that subsequent transfer uses."""
        from rainy75v2_monitor import v458_capacity as v458
        if self.cap != v458.CAP or self.active or self.inspection_open or self.inspection is not None:
            raise Stop("fresh exact 4D58 capacity fixture required")
        self.inspection_open=True
        queued=[]
        def send(frame):
            if frame == ACK_READ:
                queued.append(self.cached(frame))
            else:
                self.send(frame)
        def read(ms):
            return queued.pop(0) if queued else b""
        def session_guard(receipt):
            self.guard._identity()
            self.guard._time()
            return self.inspection_open and receipt is self.capacity_receipt
        self.inspection=v458.CapacityInspection(send,read,session_guard=session_guard,
                legacy=True,clock=lambda:self.link.clock,
                pause=lambda delay:setattr(self.link,"clock",self.link.clock+delay))
        try:
            self.measurement=self.inspection.inspect(
                self.capacity_receipt,confirmation=v458.CONFIRM,include_directory=True)
            return self.measurement
        except BaseException:
            self.inspection_open=False
            raise

    def check_permit(self, assets, before, replace):
        if self.active or assets != self.guard.assets:
            raise Stop("bad modeled session")
        if before != {k: len(v) for k,v in self.link.files.items()} or replace != {a.name for a in assets if a.name in before}:
            raise Stop("old file snapshot/overwrite permit mismatch")
        if self.capacity_receipt is not None:
            from rainy75v2_monitor import v458_capacity as v458
            if self.inspection is None or self.measurement is None:
                raise Stop("4D58 same-session measured capacity required")
            try:
                self.inspection.prepare_installer(self.measurement,receipt=self.capacity_receipt,
                                                  approved_directory=before)
            finally:
                self.inspection_open=False
            self.guard._authorize(candidate_sha=v458.MODEL_SHA256)
        else:
            self.guard._authorize()
        self.active = True

    def assert_session(self):
        if not self.active and not self.inspection_open:
            raise Stop("session not authorized")
        self.guard._identity()
        self.guard._time()

    def cached(self, report):
        self.assert_session()
        if report != ACK_READ:
            raise Stop("bad E4 request")
        self.link.clock += .01
        if self.upcoming is not None:
            if self.reads:
                self.cache, self.upcoming = self.upcoming, None
            self.reads += 1
        return self.cache

    def send(self, report):
        self.assert_session()
        if self.upcoming is not None or len(report) != 256:
            raise Stop("commands overlap")
        size = report[2]; body = report[:size]
        if any(report[size:]) or report[:2] != b"\xbe\x1a" or size < 11 or body[-1] != 0xed or int.from_bytes(body[-3:-1], "little") != sum(body[3:-3]) & 65535:
            raise Stop("bad raw command")
        sub = body[3]; n = int.from_bytes(body[4:6], "little")
        if self.inspection_open:
            from rainy75v2_monitor import v458_capacity as v458
            if not v458.permitted(report):
                raise Stop("non-read-only report before measured capacity")
        if self.inspection_open and sub==13 and body[4]==31 and body[5] in (11,12,13) and body[6:8]==b"\0\0" and size==11:
            identifier=body[5]
            if identifier==11:
                if self.capacity_started or self.link.owner or self.link.state:
                    reply=old._ack(13,2,11)
                else:
                    self.capacity_started=self.capacity_pending=True
                    reply=old._ack(13,0,11)
            elif identifier==12 and self.capacity_started:
                if self.capacity_pending:
                    self.capacity_pending=False
                    reply=old._ack(13,0xc8,0)
                else:
                    cluster_bytes=self.cluster_kib*1024
                    free_kib=(self.link.free_bytes//cluster_bytes)*self.cluster_kib
                    reply=old._ack(13,0xc9,free_kib) if 0<free_kib<=65535 else old._ack(13,0xca,2)
            elif identifier==13 and self.capacity_started and not self.capacity_pending:
                reply=old._ack(13,0xcb,self.cluster_kib)
            else:
                reply=old._ack(13,0xca,0)
        elif sub == 13 and body[4] == 31 and body[5] in (0,7,8,9,10) and body[6:8] == b"\0\0" and size == 11:
            reply = self.link._control(body[5])
        elif sub in (10,11) and self.link.state == old.IDLE and size == 11:
            # Outside the guard, stock processes read-only directory requests.
            if sub == 10:
                self.link.listing = b''.join(f'{name} {len(data)}\n'.encode('ascii') for name,data in sorted(self.link.files.items()))
                if len(self.link.listing)>255:
                    raise Stop('fixture list exceeds stock header capacity')
                value = len(self.link.listing) | len(self.link.files)<<8
            else:
                value = int.from_bytes(self.link.listing[n:n+2].ljust(2,b'\0'),'little')
            reply = old._ack(sub,0,value)
        elif sub in (1,2,3,10,11) and body[6:8] == b"\0\0":
            reply = self.link._stock(sub,n,body[8:-3])
        else:
            raise Stop("not a fixed store operation")
        self.counts[(sub, body[5] if sub == 13 else n)] += 1
        self.upcoming, self.reads = reply, 0


class CaptureReader:
    """Passive local capture. No supplied code, paths to unpack, or device I/O.
    Events: [relative_ms,'send',sha256_of_256B_padded_command] or
    [relative_ms,'e4',hex_of_256B_E4_response]. Each E4 is exactly one
    ACK_READ exchange. No asset bytes, key data, paths or device IDs needed.
    Wire semantics can be checked but capture provenance cannot be inferred.
    """
    def __init__(self, obj):
        if not isinstance(obj,dict) or obj.get("schema") != "rainy-4d57-wire-v1" or obj.get("candidate") != old.MODEL_SHA:
            raise Stop("unknown capture format or candidate")
        self.before = obj.get("prior")
        events = obj.get("events")
        if (not isinstance(events, list) or not 1 <= len(events) <= 200000
                or not isinstance(self.before, dict) or len(self.before) > 32
                or not all(isinstance(k, str) and re.fullmatch(r"[A-Z0-9_.-]+",k)
                           and type(v) is int and 0 <= v <= 0xffffffff for k,v in self.before.items())):
            raise Stop("invalid capture bounds or initial files")
        self.events = iter(events)
        self.ms = None
        self.pending_at = None

    def check_permit(self, assets, before, replace):
        # Read-only replay can never confer a physical write authorization.
        if self.before != before or self.ms is not None:
            raise Stop("capture scope mismatch")

    def event(self, want):
        event = next(self.events,None)
        if not isinstance(event,list) or len(event)!=3:
            raise Stop("capture ended early or malformed event")
        ms, kind, payload = event
        if (type(ms) is not int or not 0 <= ms <= 900000
                or (self.ms is not None and ms < self.ms)
                or (self.pending_at is not None and want == "e4" and ms-self.pending_at > 8000)
                or kind != want or not isinstance(payload,str)):
            raise Stop("capture timestamp/deadline, order or payload invalid")
        self.ms = ms
        return payload

    def cached(self, report):
        if report != ACK_READ:
            raise Stop("unexpected E4 request")
        raw = self.event("e4")
        if not re.fullmatch(r"[0-9a-fA-F]{512}",raw):
            raise Stop("invalid captured input-report size")
        return bytes.fromhex(raw)

    def send(self, report):
        if self.event("send") != hashlib.sha256(report).hexdigest():
            raise Stop("outbound report digest differs at this command")
        self.pending_at = self.ms

    def end(self):
        missing = object()
        if next(self.events,missing) is not missing:
            raise Stop("unconsumed trailing capture events")


def main(argv=None):
    p = argparse.ArgumentParser(description="Offline raw E4 provider rehearsal; no hardware access.")
    p.add_argument("--cat",type=Path); p.add_argument("--marker",type=Path)
    p.add_argument("--synthetic-fixture",action="store_true")
    p.add_argument("--replay",type=Path,help="passively verify a local exact-order v1 wire capture")
    args = p.parse_args(argv)
    if args.synthetic_fixture and not args.cat and not args.marker:
        assets = old.synthetic_assets(bytes(626800), bytes(12164))
    elif not args.synthetic_fixture and args.cat and args.marker:
        if tuple(x.stat().st_size for x in (args.cat,args.marker)) != (626800,12164):
            p.error("input size does not match 4D57; do not substitute a community release CAT")
        assets = old.exact_assets(args.cat.read_bytes(),args.marker.read_bytes())
    else:
        p.error("supply the exact CAT/S1 pair or a synthetic fixture")
    ident = old.Identity("FAKE/raw-cache","offline",1)
    link = old.FakeLink(ident, assets)
    permit = old.fake_permit(ident,assets,exact=not args.synthetic_fixture,identifier=str(uuid4()))
    if args.replay:
        if args.replay.stat().st_size > 40_000_000:
            p.error("capture exceeds 40MB limit")
        provider = CaptureReader(json.loads(args.replay.read_text(encoding="utf-8")))
        result = WireSession(provider).transfer(assets,provider.before,replace=set(provider.before) & {a.name for a in assets})
        provider.end()
    else:
        result = WireSession(CacheFixture(link,permit,assets)).transfer(assets,{},replace=set())
    print(json.dumps(dict(mode="passive-wire-replay" if args.replay else "offline-raw-e4",exact_private_inputs=not args.synthetic_fixture,
                          actual_device_accessed=False,physical_activation_allowed=False,**vars(result))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
