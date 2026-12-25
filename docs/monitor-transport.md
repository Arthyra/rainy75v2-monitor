# IPS monitor: host transport contract (simulation only)

> Historical model/preflight stage. The historical V3 evidence is recorded in [V3 hardware validation](v3-hardware-validation.md). See [4D5A](4d5a-handoff.md) for the current single-device milestone. Public V4 hardware output remains gated.

The existing `telemetry --dry-run` remains the public entry point. No
physical enable flag, actual HID calls, firmware upload or production
evidence-authority implementation exists. A code-only separately gated adapter
is described below. The host transport can only be instantiated with an
exact `SimulatedReportIO` instance, `mock://` descriptor and separately
provided `SimulationPermit`. The permit must authorize and identify the
specific simulated candidate (exact offline model SHA and stock main 0.89
SHA), exact descriptor/path, VID 36B0 PID 3075, usage FF60:61, MI_02,
and 257-byte Windows report sizes. A VID/PID match alone cannot authorize
a probe. This fake permit is not evidence of the real keyboard's firmware.

## Modeled protocol flow

- Normalized reports contain exactly 256 payload bytes. For a future reviewed
  Windows adapter, add exactly one leading zero report ID for a 257-byte
  unnumbered report and require a full write. Short writes, timeouts or
  disconnects cannot be interpreted as completion.
- After the explicit mock gate, send OP31 ID0 capability once. Repeated serial
  stock E4 read queries may retrieve ACK sub 0D, status A7, value 4D52; no
  other response enables the session.
- Strictly validate ACK length, report ID, zero padding, frame structure,
  subcommand and checksum. The reverse-path 0.89 model formed E4 reply
  buffers with fixed legacy 0357 instead of the additive checksum; only
  explicit `allow_legacy_089_checksum=True` with the exact verified
  simulated 0.89 main SHA permits that marker. It is not integrity
  verification. There is still no physical USB timing or checksum evidence.
- Send telemetry OP31 ID1 exactly once, with R75M body CRC, fresh nonzero
  session nonce, modulo-65536 sequence and monotonic milliseconds. Require
  QUEUED status 00 and matching sequence, then serial OP31 ID3 status/E4
  read queries. BUSY, a stale ACK, malformed reply, wrong sequence or a
  missing reply do not count as acceptance. Only processed D0 for the same
  sequence is success. Processed D1..D7 mean the IPS parser rejected it.
- Bounds are 0.1–5 seconds overall per operation (default 1.5 s), 250 ms per
  mock read/write, at most 1–10 query attempts (default 5) and nonblocking
  mutual exclusion. These are conservative mock limits, not measured USB
  hardware timing. A callback that returns after the deadline fails closed.
- Never replay ID1 after timeout/lost or ambiguous ACK. Revoke the capability
  and wait a full 15-second receiver stale window before a new negotiation.
  A live session also becomes invalid after 15 seconds with no confirmed
  update. Local disconnect does not send any command; no automatic retry
  or exit message. An ACK includes a sequence but not the host nonce;
  matching sequence/shape plus a fresh capability and randomized sequence
  mitigate stale responses but are not cryptographic authentication.

## Tests and future physical gate

`tests/test_monitor_transport.py` uses only deterministic Python callback
fixtures, never the desktop or a keyboard. It exercises permit and exact
descriptor rejection, strict/legacy ACK parsing, wrong capability, queued
vs processed success, busy and wrong-sequence, partial/lost/report timeout,
GUI rejection, stale re-negotiation and local disconnect. Run
`python -m pytest -q` in the actual repository.

A physical adapter is present as code only; it remains unavailable without
a separate trusted evidence authority and physical permit. Before using it, obtain the
board-specific usable IPS flash capacity and erase-range evidence, exact
device/firmware identity and recovery method; then separately authorize
and verify installation of the exact compatible IPS candidate. Only after
that independent installation evidence may a candidate capability probe be
separately authorized. USB HID ACK structure/padding/checksum and report
length must be established on that physical device. Retain stock 0.89 main
and 0.67 receiver where compatible. No broad probing of stock, automatic
flashing, automatic loop or physical CLI activation is authorized.


## Real adapter code (not activated or validated on hardware)

The separate module `physical_monitor_transport.py` has no import-time
device discovery or opening, and no CLI activation. Its explicitly gated
`PhysicalMonitorTransport.open_confirmed(permit, authority=...)` is only
for a future trusted caller after separately approved hardware validation.
The current revision has an unconditional production interlock:
`_require_live_enablement()` raises before any authority, HID import, open,
descriptor metadata or report I/O. No CLI flag, caller argument or environment
variable overrides it. Only mock unit tests substitute that gate together
with every hardware boundary. The project supplies **no production
implementation of PhysicalEvidenceAuthority**, no permit issuer and no
user-facing factory; replacing the hard interlock requires a separately
reviewed future release with an actual trusted authority.
The authority must independently verify the actual board and consume the
specific user's physical validation authorization; the Python structural
data checks alone cannot prove the facts or authenticate an approval.
Mock objects are not valid real-world evidence.

The physical permit is separate from a simulation permit, time-limited to
at most 15 minutes and one use per authorization reference in the current
process. It binds:

- Actual board-specific stable serial, exact USB path, VID 36B0 / PID 3075,
  FF60:61, MI_02, 257-byte input/output descriptor lengths (including report
  ID). Missing stable serial/descriptor information fails closed rather
  than falling back to a nearby device.
- Exact installed IPS candidate SHA `ec36c31f55892075c8ac483ddc5f674c6197ed2742d47a5632c12f7b21f38f45`
  and main 0.89 provenance. The existing emulator-only file/hash is not
  installation evidence or a permission to flash it. Future evidence may
  be full actual image readback, or independently verified completion of
  full-byte programming/VERIFY of the exact input image bound to this
  device. VERIFY-by-expected-data is not a measured readback SHA.
- Independently verified actual chip family 0D and configured 1024KiB,
  exact bootloader erase range 0x08004000..0x080C0000 (exclusive end),
  independently proven on this board and sufficient for the candidate; no
  merely within-capacity larger range may overlap reserved settings, matching original IPS SHA, recovery
  artifact and verified recovery extent covering the erase range, and
  user data backup evidence. Version numbers, community sample measurements,
  model fixtures, or capability response cannot supply these facts.
- Separate fresh physical validation approval with scoped reference.
  Hardware proof and permit issuance must be done by a trusted future
  workflow, not by setting booleans or copying simulated test fixtures.

After gate and authority acceptance, the code would enumerate that exact
HIDAPI path only (no trial opens), recheck the current Windows descriptor
with zero-access metadata-only handle and verify both report lengths,
usage, VID/PID and stable serial, close metadata handle, then open the exact
HIDAPI path and recheck serial on its handle. It sends nothing on open.
An explicit `connect()` would send candidate capability only after this
installed-candidate proof. ID1 and status ID3 remain blocked in the backend
until exact A7/4D52 capability ACK; all allowed output reports are checked
for shape, command/ID, length and additive checksum (ID1 additionally uses
the telemetry body CRC). No feature-report, upgrade or arbitrary report
interface is exposed.

The backend adds exactly one zero report-ID byte and requires HIDAPI to
report a full 257-byte write. It uses bounded HIDAPI reads (accepting only
full normalized input length or explicit zero ID) and checks elapsed write
time and complete write count. HIDAPI's Python write API does not provide
a cancellable per-write timeout: a stalled call can exceed the logical
deadline, which is detected when it returns. The implementation never
auto-closes in-flight I/O; if an operation is uncertain, it closes only
after the call returns and forbids reopening for at least the receiver's
15-second stale interval. An ambiguous close blocks reopening for the
current process. Process-local interlocks are not a durable hardware
safety guarantee and do not replace a new explicit approval.

All new physical-adapter tests use invented paths/serials and monkeypatched
`hid`, descriptor verifier and authority. No real HIDAPI import, discovery,
device open, driver call, output or feature report was executed. Tests
verify gate rejection before import, descriptor/serial mismatch, exact
report framing, handshake, no replay, stale/cooldown/expiry and no in-flight
close. Hardware timing, actual report padding/legacy checksum, actual
descriptor evidence, capacity/recovery and physical installation verification
remain unresolved until separately authorized.

## V3 serial polling reference (simulation only)

`monitor_transport_v3_serial.py` provides the isolated serial algorithm for
the exact V3 model permit and exact in-memory mock transport. It is not a
hardware adapter or a CLI command. Public use remains dry-run/preview only;
the experimental local manual launcher is separately restricted and is not
distributed.

The algorithm consumes any pending raw ACK before asking for another E4,
allows at most one E4 request in flight, and uses one absolute deadline per
operation. Old cached QUEUED or unknown status cannot authorize another ID3.
A current BUSY or bounded visibility-pending response permits a rate-limited
read-only query after settling. A previous frame's E2 cannot prove the current
frame is complete. ID1 and ENTER are never replayed. The regression tests
model delayed FIFO and cached status, 16 frames at five-second intervals across
sequence rollover, permanent stale responses and missing raw replies. An exact
E2/sequence proves the firmware-reported DMA completion, not optical output.
