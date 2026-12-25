"""IPS monitor preflight and *mock-only* range/state verification.

No device I/O, transport, opcodes, live updater, CLI, or firmware execution.
The mock accepts explicit synthetic evidence; real capacity/recovery evidence
cannot be manufactured here and therefore real installation is always blocked.
"""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

STOCK_SHA = "32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
RESTORE_PADDED_SHA = "07c743855a1d28611c0fc3f1c4c65d86af0ea767b02049d5f71c91e992c2f8b9"
MONITOR_SHA = "ec36c31f55892075c8ac483ddc5f674c6197ed2742d47a5632c12f7b21f38f45"
VID = 0x36B0
IPS_BOOT_PID = 0x3078
APP_PID = 0x3075
BASE = 0x08004000
STOCK_BYTES = 502925
APP_BYTES = 507904
BANK2_BYTES = 32768
CODE_BYTES = 17732
MONITOR_BYTES = APP_BYTES + BANK2_BYTES
ERASE_END = 0x080C0000
PRESERVED_SETTINGS = (0x080FC000, 0x080FE000, 0x080FF800)
HOOKS = (494102,357816,485182,485216,485220,356994)
PROGRAM_CHUNK = 62
VERIFY_CHUNK = 56

class PreflightError(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise PreflightError(reason)

def digest(data):
    return sha256(data).hexdigest()

def pad_recovery(stock: bytes) -> bytes:
    """Validate exact stock image first; reproduce upstream FF padding."""
    require(len(stock) == STOCK_BYTES and digest(stock) == STOCK_SHA, "unknown recovery source")
    padded = stock + bytes([255]) * (APP_BYTES - len(stock))
    require(digest(padded) == RESTORE_PADDED_SHA, "unexpected recovery padding")
    return padded

def audit_images(stock: bytes, candidate: bytes) -> dict:
    """Review actual private model image, without writing or executing it."""
    padded = pad_recovery(stock)
    require(len(candidate) == MONITOR_BYTES and digest(candidate) == MONITOR_SHA, "unknown monitor image")
    allowed = set()
    for offset in HOOKS:
        require(0 <= offset <= STOCK_BYTES - 4, "invalid hook")
        require(candidate[offset:offset+4] != stock[offset:offset+4], "expected hook unchanged")
        allowed.update(range(offset,offset+4))
    changed = {i for i, (a,b) in enumerate(zip(padded,candidate[:APP_BYTES])) if a!=b}
    require(changed <= allowed, "unapproved change to original application")
    require(candidate[STOCK_BYTES:APP_BYTES] == padded[STOCK_BYTES:], "stock padding changed")
    require(candidate[APP_BYTES+CODE_BYTES:] == bytes([255])*(BANK2_BYTES-CODE_BYTES), "unexpected Bank2 tail")
    require(BASE + MONITOR_BYTES <= ERASE_END < min(PRESERVED_SETTINGS), "invalid boundary")
    return dict(stock_sha256=STOCK_SHA, recovery_padded_sha256=RESTORE_PADDED_SHA,
                candidate_sha256=MONITOR_SHA, actual_changed_stock_bytes=len(changed),
                audited_hooks=list(HOOKS), bank2_offset=APP_BYTES, bank2_bytes=BANK2_BYTES,
                code_bytes=CODE_BYTES, static_audit_passed=True,
                installation_authorized=False, physical_device_accessed=False)

@dataclass(frozen=True)
class Blocked:
    reasons: tuple[str, ...]
    permitted: Literal[False] = False

def real_preflight(stock: bytes, candidate: bytes) -> Blocked:
    """Static audit is valid, but real proof collection is not implemented."""
    audit_images(stock,candidate)
    return Blocked(("Unverified live IPS chip capacity/series and erase boundary",
                    "Unverified device-specific official recovery route/in-APP identity",
                    "No physical update authorization or live executor exists"))

@dataclass(frozen=True)
class SyntheticProof:
    """Fixtures only; never an authorization token or physical measurement."""
    app_vid: int
    app_pid: int
    boot_vid: int
    boot_pid: int
    capacity_kib: int | None
    chip_series: int | None
    erase_end: int | None
    official_recovery_sha: str | None
    recovery_route_reviewed: bool
    same_device_identity: bool
    confirmed_mock_only: bool

@dataclass(frozen=True)
class Span:
    phase: Literal["program", "verify"]
    offset: int
    length: int

@dataclass(frozen=True)
class MockPlan:
    """Byte offset ranges only; not HID packets or a physical operation plan."""
    image_bytes: int
    program: tuple[Span, ...]
    verify: tuple[Span, ...]
    mock_only: Literal[True] = True

def mock_plan(proof: SyntheticProof, image_kind: Literal["candidate", "official-recovery"]) -> MockPlan:
    require(isinstance(proof,SyntheticProof) and proof.confirmed_mock_only is True, "mock evidence required")
    require((proof.app_vid,proof.app_pid)==(VID,APP_PID), "wrong APP target")
    require((proof.boot_vid,proof.boot_pid)==(VID,IPS_BOOT_PID), "wrong IPS target")
    require(proof.same_device_identity is True, "identity unconfirmed")
    require(proof.capacity_kib==1024 and proof.chip_series==13, "IPS hardware unverified/unsupported")
    require(proof.erase_end==ERASE_END and ERASE_END < min(PRESERVED_SETTINGS), "erase boundary unverified")
    require(proof.official_recovery_sha==STOCK_SHA and proof.recovery_route_reviewed is True, "recovery not verified")
    require(image_kind in ("candidate","official-recovery"), "unknown image kind")
    n = MONITOR_BYTES if image_kind=="candidate" else APP_BYTES
    program=tuple(Span("program",i,min(PROGRAM_CHUNK,n-i)) for i in range(0,n,PROGRAM_CHUNK))
    verify=tuple(Span("verify",i,VERIFY_CHUNK) for i in range(0,n-VERIFY_CHUNK+1,VERIFY_CHUNK))
    if verify[-1].offset+VERIFY_CHUNK<n:
        verify += (Span("verify",n-VERIFY_CHUNK,VERIFY_CHUNK),)
    return MockPlan(n,program,verify)

@dataclass(frozen=True)
class MockResult:
    state: Literal["completed","stopped"]
    events: tuple[tuple[str,int,int], ...]
    wrong_target: bool = False

def run_mock(proof: SyntheticProof, image_kind: Literal["candidate","official-recovery"], *,
             fail_at: int | None = None, corrupt_verify: int | None = None) -> MockResult:
    """In-memory reference state machine; no external backend or callback."""
    try:
        plan=mock_plan(proof,image_kind)
    except PreflightError:
        return MockResult("stopped",(),True)
    # Synthetic bytes, unrelated to a vendor or candidate image.
    reference=bytes((i*29+i//256)%256 for i in range(plan.image_bytes))
    simulated=bytearray([255])*plan.image_bytes
    events=[]
    index=0
    def proceed(phase,offset,length):
        nonlocal index
        events.append((phase,offset,length))
        index+=1
        return fail_at is None or index!=fail_at
    # Event models the measured community erase span, NOT wire length; the
    # real command carries only a start address. Memory outside image bytes
    # (including settings) is not simulated and preservation is unproven.
    if not proceed("erase",0,ERASE_END-BASE):
        return MockResult("stopped",tuple(events))
    for span in plan.program:
        if not proceed("program",span.offset,span.length):
            return MockResult("stopped",tuple(events))
        a,b=span.offset,span.offset+span.length
        simulated[a:b]=reference[a:b]
    if corrupt_verify is not None and 0<=corrupt_verify<len(simulated):
        simulated[corrupt_verify]^=1
    for span in plan.verify:
        if not proceed("verify",span.offset,span.length):
            return MockResult("stopped",tuple(events))
        a,b=span.offset,span.offset+span.length
        if simulated[a:b]!=reference[a:b]:
            return MockResult("stopped",tuple(events))
    if not proceed("complete",0,0):
        return MockResult("stopped",tuple(events))
    return MockResult("completed",tuple(events))
