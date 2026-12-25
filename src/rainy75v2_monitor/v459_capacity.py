"""4D59 capacity inspection over an injected, read-only serialized E4 link.

No physical opener: a separately commissioned private runner must eventually
bind a real same-device receipt, exclusivity/continuity and the exact image.
A listing or 4D57 receipt can never act as a measured free-space result.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import time

from . import v457_storage_preflight as old
from .monitor_transport import MAIN_089_SHA256, MonitorTransportError
from .monitor_transport_v4_mock import V4_MODEL_SHA256

CAP = (13, 0xA7, 0x4D59)
# Exact offline firmware build; never a substitute for physical acceptance.
MODEL_SHA256: str | None = "7f17b9028ec267f68aca97cb5261854d90a3d0e0152547c10cdb07e9945927f9"
PENDING = (13, 0xC8, 0)
ASSET_BYTES = tuple(old.TARGETS.values())
CONFIRM = "I approve read-only capacity inspection of this independently verified installed 4D59 IPS"


def permitted(frame):
    """Exactly legacy read-only queries plus the three new fixed controls."""
    return old.permitted(frame) or frame in (
        old.build_be1a(31,11), old.build_be1a(31,12), old.build_be1a(31,13), old.build_be1a(31,14),
    )


def minimum_allocation(cluster_kib):
    """Conservative pair budget, retaining any existing files.

    Round each file to its own cluster; reserve two extra clusters for the
    directory/staging envelope. No credit for a potentially overwritten file.
    This is a preflight lower bound, not a guarantee about FAT commit or
    third-party concurrent access; stock BEGIN is still independently gated.
    """
    old.require(type(cluster_kib) is int and 4 <= cluster_kib <= 512
                and not cluster_kib & (cluster_kib-1),
                "invalid/unreviewed 4D59 FAT cluster geometry")
    cluster = cluster_kib * 1024
    return sum(((n+cluster-1)//cluster)*cluster for n in ASSET_BYTES) + 2*cluster


@dataclass(frozen=True)
class Receipt:
    """Test-fixture provenance; this cannot enable physical access."""
    candidate_sha256: str
    main_sha256: str
    identity: str
    native_accepted: bool
    full_verify: bool
    receipt_id: str


@dataclass(frozen=True)
class CapacityObservation:
    free_kib: int
    cluster_kib: int
    measured_at: float
    receipt: Receipt
    # The actual storage-session object, not a serializable permit.
    session: object
    files: tuple[tuple[str,int],...] | None = None

    @property
    def free_lower_bound_bytes(self):
        return self.free_kib * 1024

    @property
    def required_bytes(self):
        return minimum_allocation(self.cluster_kib)

    @property
    def sufficient(self):
        return self.free_lower_bound_bytes >= self.required_bytes


class CapacityInspection(old.Inspection):
    """Single use; the injected link must ensure no other active HID writer."""
    def __init__(self, send, read, *, session_guard, legacy=False, clock=time.monotonic,
                 pause=time.sleep):
        # A reviewed provider must check current unit, exclusive serialized
        # session, generation, deadline and suspend/process continuity. Test
        # fixtures can model that guard; no real provider is shipped here.
        self.session_guard=session_guard
        self.receipt=None
        self.used = False
        self.observation = None
        def checked_send(frame):
            self.check_session()
            old.require(permitted(frame),"unapproved capacity report")
            return send(frame)
        def checked_read(ms):
            self.check_session()
            result=read(ms)
            self.check_session()
            return result
        super().__init__(checked_send, checked_read, legacy=legacy, clock=clock, pause=pause)

    def check_session(self):
        old.require(self.receipt is not None and self.session_guard(self.receipt) is True,
                    "same-device session/continuity not verified")

    def request(self, frame, match):
        old.require(permitted(frame) and frame!=old.E4_QUERY, "not a permitted 4D59 read-only query")
        old.require(self.prior is not None and not match(self.prior), "ambiguous cached reply; no command")
        self.send(frame)
        deadline = self.clock()+8
        for _ in range(32):
            if self.clock()>=deadline:
                break
            a=self.cached()
            if a==self.prior or (a[0] in (10,11) and a[1]==255) or a==(13,255,0):
                self.pause(.04)
                continue
            old.require(match(a), "unexpected candidate response")
            self.prior=a
            return a
        raise MonitorTransportError("fresh ACK deadline; no replay")

    def owner(self):
        # Native=0 or temporary native LCD transition=3; ID14 differentiates.
        # Neither owner value by itself permits FAT/directory mutation.
        if self.prior and self.prior[:2] == (13,0xEF):
            self.ctrl(0,lambda a:a==CAP)
        a=self.ctrl(7,lambda a:a in ((13,0xEF,0),(13,0xEF,3)))
        flags=self.ctrl(14,lambda r:r[:2]==(13,0xCC))[2]
        old.require(flags in (0,32),"non-DMA storage blockers: "+hex(flags))
        return a

    def directory(self):
        # ID9 is a distinct storage-idle barrier between identical LIST11
        # results. Unlike a native-animation owner query, it cannot fluctuate.
        import re
        h=self.request(old.list_request(10),lambda a:a[:2]==(10,0))[2]
        count,size=divmod(h,256)
        old.require(count<=32 and bool(count)==bool(size),"invalid directory header")
        raw=bytearray()
        for off in range(0,size,2):
            if off:self.idle()
            value=self.request(old.list_request(11,off),lambda a:a[:2]==(11,0))[2]
            raw+=value.to_bytes(2,"little")
        entries={}
        for row in bytes(raw[:size]).strip().splitlines():
            m=re.fullmatch(rb"([A-Za-z0-9_.-]+)[ \t]+([0-9]+)",row)
            old.require(m is not None,"malformed directory")
            name=m[1].decode("ascii").upper()
            old.require(name not in entries,"duplicate directory name")
            entries[name]=int(m[2])
        old.require(len(entries)==count,"directory count mismatch")
        return entries

    def idle(self):
        return self.ctrl(9,lambda a:a in ((13,0xF0,0),(13,0xF0,2)))

    def inspect(self, receipt, *, confirmation, include_directory=False):
        old.require(not self.used, "only one capacity inspection in this session")
        self.used=True
        old.require(type(receipt) is Receipt and MODEL_SHA256 is not None
            and receipt.candidate_sha256 == MODEL_SHA256 != V4_MODEL_SHA256
            and receipt.main_sha256 == MAIN_089_SHA256
            and type(receipt.identity) is str and receipt.identity
            and type(receipt.receipt_id) is str and receipt.receipt_id
            and receipt.full_verify is True and receipt.native_accepted is True
            and confirmation==CONFIRM, "exact commissioned 4D59 receipt and approval required")
        self.receipt=receipt
        self.check_session()
        self.begin()
        # Do not accept a stale capability tuple as current.
        if self.prior==CAP:
            self.owner()
        self.ctrl(0,lambda a:a==CAP)
        self.owner()
        self.idle()
        files=None
        if include_directory is True:
            files=tuple(sorted(self.directory().items()))
            self.owner()
            self.idle()
        self.ctrl(11,lambda a:a==(13,0,11))
        deadline = self.clock()+30
        free=None
        for _ in range(32):
            old.require(self.clock()<deadline,"capacity query deadline; no replay")
            # Each ID12 response can equal a previous result; capability reply
            # always has a different status byte, including while worker pending.
            self.ctrl(0,lambda a:a==CAP)
            a=self.ctrl(12,lambda a:a==PENDING or (a[0]==13 and a[1] in (0xC9,0xCA)))
            if a==PENDING:
                self.pause(.15)
                continue
            old.require(a[1]==0xC9, f"capacity query failed (reason {a[2]})")
            free=a[2]
            break
        old.require(free is not None,"capacity query did not finish; no replay")
        cluster=self.ctrl(13,lambda a:a[0:2]==(13,0xCB))[2]
        minimum_allocation(cluster)
        # Firmware rejects zero/overflow instead of saturating. C9 must
        # represent positive whole clusters, within the exact 16-bit value.
        old.require(0 < free <= 65535 and free % cluster==0,"inconsistent FAT free/cluster geometry")
        self.owner()
        self.idle()
        measured=CapacityObservation(free,cluster,self.clock(),receipt,self,files)
        self.check_session()
        self.observation=measured
        return measured

    def install_preflight(self, observation, *, receipt):
        """Gate the next simulated installer decision; does NOT send reports.

        The same in-memory session must carry the measured result. Never
        grant space based on a detached JSON, different unit or replayed result.
        A future actual installer must re-query on a fresh, exclusive session
        whenever receipt/device/control continuity cannot be established.
        """
        old.require(type(observation) is CapacityObservation
            and observation is self.observation and observation.session is self
            and observation.receipt is receipt
            and 0 <= self.clock()-observation.measured_at <= 5,
            "missing, stale or mismatched capacity measurement")
        self.observation=None  # an attempt consumes the result, success or not
        self.check_session()
        old.require(observation.sufficient,"insufficient measured FAT free space")
        return observation.required_bytes

    def prepare_installer(self, observation, *, receipt, approved_directory):
        """Shared-link handoff seam: no device writes or authorization grant.

        A later separately reviewed installer must bind the same exclusive
        provider, preserve continuity checks, validate local exact assets and
        byte backup/replace authorization, then resume using the fresh cached
        ID9 reply. A capacity+directory result from another HID handle cannot
        reach this gate. No actual transfer provider is currently exposed.
        """
        old.require(type(observation) is CapacityObservation
                    and observation is self.observation
                    and observation.files is not None
                    and type(approved_directory) is dict
                    and tuple(sorted(approved_directory.items()))==observation.files,
                    "capacity and approved directory must come from the same inspection")
        required=self.install_preflight(observation,receipt=receipt)
        return {"candidate":MODEL_SHA256,"required_bytes":required,
                "directory":dict(observation.files),"last_ack":self.prior,
                "physically_authorized":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--live-read-only", action="store_true")
    if p.parse_args(argv).live_read_only:
        p.error("4D59 physical inspection not commissioned; no HID opened")
    print(json.dumps(dict(actual_device_accessed=False, capability="A7/4D59",
                          measured_free_kib=None, measured_cluster_kib=None,
                          writes_permitted=False, candidate_sha256=MODEL_SHA256)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
