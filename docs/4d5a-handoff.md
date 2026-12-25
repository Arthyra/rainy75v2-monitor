# 4D5A integrated capacity and stock commit
Historical 4D59 was fully verified and native woodfish accepted before 4D5A.
A7/4D59 and blocker mask0 measured. Actual read-only list: S1.BIN 110080,
S1.GIF 4158, no CAT.BIN. Queued capacity ran but returned CA/2; no
material installation or storage writes. Preserve the known physical 4D59,
4D58, historical V3 and official stock recovery.

Changes: independent read-only BPB and FAT12/16/32 physical-sector scan
in case the mounted cache count is invalid, uses stock 4096-byte disk_read
and two independently initialized allocated buffers, validates geometry,
mirror consistency, read errors/dirty cache and sector address limits. No
mount/format/upload/write. Bounded worker and native/DMA ownership retained.
38 independent actual-stock ARM disk-read scenarios and legacy cache tests.

Real stock BEGIN/DATA/END were executed in ARM with modeled FAT APIs and
hardware; actual END leaves FF/fade2, so only exact success-call origin
mints a deferred selector token. Guard verifies both CRC32s while FAT is
exclusive. Release resumes real stock S1 selector; original loader prefers
GIF over BIN. Original S1.BIN must be preserved, only replace disposable
S1.GIF; original S1.GIF's bytes are not backed up. No arbitrary files,
stock abort automation, main/receiver modification, or unsolicited flash.

Integrated image SHA 5e4b39365e26c3abb6304d4a22687dff31d57f511f20996a12bb375f796f996f,
540672 B, text 25752/32768, BSS 3340/4096, unchanged 13 hook sites and
49 stock area bytes. Separate host v45a_capacity recognizes actual cached
pending state and stable directory, slot_commit regression expects old BIN
untouched, checks stock BEGIN free KiB before each file's data, and no
release on any unexpected file change. Physical actions require explicit operator authorization. The private updater
binds actual verified 4D59 evidence; it is not part of this public tree.

## Single-device physical commissioning (2026-12-25)

- 4D5A IPS-only flash: 8,721 program blocks and 9,655 verify blocks acknowledged,
  then one activation. Normal wired USB identity returned. Main and receiver
  firmware were not programmed. This does not prove all native pages are working.
- The device's real storage scan reported 3,704 KiB free and 4 KiB clusters,
  versus a conservative requirement of 636 KiB for the fixed pair.
  Directory initially contained only S1.BIN (110,080 bytes) and S1.GIF (4,158 bytes).
- Initial asset transfer stopped after DATA sequence 4 when a valid asynchronous
  wired battery notification arrived before the expected E4 reply. No file
  was committed. The outstanding completion was independently observed; one
  operator-approved stock ABORT was acknowledged, then USB was reconnected.
- The retry checks the same device, fresh idle state, capacity and exact directory.
  It consumes only strictly validated, padded stock battery notifications while
  reading the outstanding response, never retransmitting a mutating report.
  It still rejects unknown or malformed packets, insufficient space and any
  unexpected file change. The original S1.BIN is not authorized for deletion.
- Retry actually handled 50 asynchronous battery notifications without replay,
  and the device acknowledged 2,309 CAT data packets. The host's fixed 480-second
  overall timeout expired before CAT END. Read-only E4 observation confirmed
  sequence 2308 and guard F6/0 (failed, zero files committed), owner 4.
  This is a host deadline bug, not proof of a FAT or battery-related failure.
  The user authorized cleanup only and stopped installation for the night.
  The second stock ABORT was acknowledged (4/0/0, guard F7/0); reconnect is
  required to return to native idle. No further upload, erase or flash was made.
- Future separately authorized installation must first verify a fresh native idle
  and unchanged exact directory, then use a measured transfer budget (e.g. 1,200
  seconds total, retaining the existing per-report deadlines, independent device
  continuity guards and fail-closed behavior). Do not attempt to resume F6/F7
  with a partial offset, replay a failed attempt, or automatically retry.
  Both assets and optical acceptance remain unverified.
- Physical asset transfer and optical acceptance are recorded separately.
  Public source remains gated; no real device backend or private binaries,
  artwork, device identifiers or receipts are distributed.

## Successful physical asset installation (2026-12-26 local time)

- After a fresh physical USB reconnect, the actual read-only preflight again
  measured 3704 KiB free, 4 KiB clusters and the unchanged original directory.
- The bounded 1,200-second host session completed all 2,755 data packets,
  both device-side integrity checks and the exact final directory check.
  CAT.BIN = 626,800 B; S1.GIF = 12,164 B; S1.BIN unchanged at 110,080 B.
  The guard acknowledged release. No firmware erase or rewrite was performed.
- At 00:48 local time the operator confirmed that BongoCat appeared on the
  physical LCD, and that the typing display responded again. This is the
  first successful actual V4 cat + typing acceptance on this keyboard.
  All Fn transitions, long-term behavior and live 4D5A telemetry commissioning
  are still separate acceptance tasks; no modified main/receiver firmware.


## Physical monitoring and mode return (2026-12-26)

- Owner confirmed the raincloud page was visible. Native LCD DMA can report
  TRANSITION even on a stock native page. Two read-only preflight attempts
  were blocked by this normal transient state; neither sent ENTER.
- A bounded physical RAM-only session entered the monitor, confirmed all six
  distinct telemetry DMA completions and explicitly exited to NATIVE. The
  operator saw the two provisional CPU/GPU bars and confirmed Fn+- works.
  The observed frame completion gaps were approximately 10 seconds.
- Read-only timing isolated the cost: Gadget/psutil/NVIDIA sample collection
  0.062-0.348 s; full PnP/location validation 2.027-2.063 s versus basic
  identity checking 0.006-0.008 s. Coalescing full metadata checks over four
  seconds while retaining every basic device/boot/continuity check removed
  redundant overhead. A fresh ENTER can be tried only after the exact
  BUSY/4 refusal, which occurs before firmware stores a session; bounded
  to two such refusals. Timeouts or unknown responses never permit replay.
- Optimized session: five actual DMA-completed sequences, completion offsets
  6.38, 11.35, 14.16, 21.84, 24.26 seconds (mean gap 4.47 s, jitter remains).
  The owner pressed Fn+=, and owner CAT was confirmed before the next
  telemetry send. Last transmitted sequence remained the last verified frame;
  no later data report, explicit EXIT, or automatic monitor re-entry occurred.
  BongoCat and original stock features remain intact. No flash or storage write.
- Public gate remains locked for uncommissioned devices; these are one-device
  physical results from the exact separately authorized RAM-only session.
  No auto-start, no key logging, no public live installer. The bar layout is
  a technical placeholder, not an approved visual design.
- At 01:03 local time, the operator confirmed that the current 4D5A woodfish
  page and interactions were normal as well. All four requested modes and
  the Fn controls now have single-device operator acceptance. Extended,
  reconnect and wireless acceptance are separate and remain unverified.
