# 4D58 read-only FAT capacity candidate

4D57 has no free-space query. Its LIST snapshot provides logical file
names/sizes only, not free FAT clusters or backups. The historical
1024 KiB MCU program flash measurement is a different device and must
not be used as storage capacity. Never send stock BEGIN to measure space.

The separate 4D58 protocol is implemented in the injected host
`rainy75v2_monitor.v458_capacity`. The candidate is not commissioned.
Default CLI prints no hardware accessed and null free/cluster data; the
live CLI is explicitly blocked. The 4D57/V3 paths are unaffected.
An actual future runner must bind an exact independently verified
same-keyboard 4D58 installation, native acceptance and separate read-only
authorization to an exclusive serial provider with device generation,
suspend/clock continuity, WOBHub conflict and deadline guards. Known hashes,
a copied report, or a self-asserted receipt are not hardware authorization.

## Read-only sequence

1. Verify the exact candidate pin and original main 0.89 against independent
   same-device installation evidence; require explicit read-only approval.
   Start a bounded quiet-drain and negotiate fresh A7/4D58 (OP31 ID0);
   confirm native owner (ID7/EF/0) and idle storage (ID9/F0). When preparing
   a possible installer, request the directory snapshot using the same link
   and recheck native/idle before capacity. Directory lengths are not backups.
2. Native idle must be on the verified safe page for the firmware capacity
   worker. OP31 ID11 queues a single query: ACK status 0/value11.
   Busy or failure stops without repeating ID11.
3. Poll OP31 ID12. Status C8/value0 = pending; C9/value = measured
   available FAT KiB; CA/value = failed/no result and blocks upload. Use a
   fresh distinct ID0 response between ID12 reads, not a same-shaped E4
   reply. Check pending deadline; do not issue concurrent requests.
4. OP31 ID13/CB gives the successful snapshot's FAT cluster size KiB.
   Require power-of-two 4..512 KiB and positive 16-bit free KiB divisible by
   cluster size. Zero, failure, overflow or invalid cluster data leave
   capacity unknown. Read native owner and idle guard again before
   reporting successful inspection.

No operation here writes firmware, uploads an asset, changes page, enters
monitor, deletes, reformats, begins a temporary file, or opens actual HID.
The stock main E4 cache has no transaction identifiers; stale reply barriers
are necessary but cannot prove an independent concurrent writer is absent.
Malformed, ambiguous, unexpected or timed-out replies stop without replay.

## Installer capacity gate

The fixed CAT.BIN (626,800 bytes) and S1.GIF (12,164 bytes) remain separate
from the capacity measurement. Their 638,964 bytes total is not enough to
determine true free space requirements. Round each new file independently
to the measured FAT cluster size, add two clusters for conservative
directory/staging reserve, and count **no** potential reclaim of the
existing CAT/S1. Example required amounts:

| Measured FAT cluster size | Conservative requirement |
|---:|---:|
| 4 KiB | 636 KiB |
| 16 KiB | 672 KiB |
| 128 KiB | 1024 KiB |
| 512 KiB | 2560 KiB |

The one-use `CapacityInspection.install_preflight(observation, receipt=...)`
must pass on the exact same in-memory session for the same provider,
receipt and fresh measurement (maximum five seconds); it consumes the
observation and checks continuity. Unknown, wrong-device, stale, copied
or insufficient measurement prevents the next installer phase.
This is a conservative **capacity prerequisite**, not proof of atomic FAT
close/rename, permission to replace an existing file, transfer authorization,
or sufficient proof that stock BEGIN will succeed. Stock BEGIN must enforce
per-file capacity again after separately approved mutation. Prior exact
byte backup (or explicitly disposable S1), readback integrity, exact
CAT/S1 input pinning, owner lock and all other installer gates are unchanged.
For a future private runner, call `inspect(..., include_directory=True)`
on a single bounded/exclusive provider's send/read methods and session guard.
The `prepare_installer(observation, receipt=..., approved_directory=...)`
seam requires the exact approved directory snapshot from that same link,
then consumes the capacity result and returns the final cached ACK needed
for continuing the serialized transaction. It grants no physical authority.
The existing raw E4 `WireSession` also supports a separate 4D58 fake
fixture with the same cached mailbox for capacity and full transfer. It
requires the exact 4D58 fake candidate/receipt, measured one-use capacity,
matching directory and unchanged modeled free space before PREPARE. Old
4D57 tests remain independent. Binding the private reviewed actual receipt
and the same open, guarded handle, validating live prior byte backups and
actual write/commit/readback ACKs are still required. There is no callable
production upload path. Full-size deterministic synthetic test data passes
all 2,755 frame exchanges; proprietary private artwork is not distributed.

`tests/test_v458_capacity.py` uses an injected fake mailbox and same-session
guard only. It tests delayed cached responses, repeated pending, failure,
owner change, wrong capability, invalid geometry, zero/overflow, exact
cluster threshold, single query, stale/replay/copied/different receipt
rejection and wrong device generation before the installer decision.
No test establishes actual device free space.

## Independent monitor runtime compatibility

The delivered 4D58 firmware pin is
`bdfc957a304b67744c90d5f1b50ced886d8029e8120d4c79ce14cd87c018d0fb`.
Its monitor path still requires owner and exact DMA confirmation; the
previous uncommitted Windows 4D57 runtime pins A7/4D57. A source-only
companion adaptation script can derive distinct 4D58 runtime/serial modules
after integrating the previously reviewed 4D57 physical-lock patch.
It does not overwrite old modules or widen V3/4D57, keeps physical access
hard disabled, and must be regression-tested against the exact Windows
source and firmware model. It has not been applied to the unavailable
Windows checkout.
