# 4D57 read-only storage inspection

After the separate exact installation of 4D57 is actually verified and native
controls are confirmed, this module can perform one read-only inspection
under explicit operator authorization. It uses the existing
v457_runtime.InstallAssertion, _caps and V3 descriptor/location/process
checks (requires the parameterized v3_runtime.py currently in the Windows
working tree). No device discovery or HID import occurs by default.

    python -m rainy75v2_monitor.v457_storage_preflight
    python -m pytest tests/test_v457_storage_preflight.py -q

The public CLI deliberately rejects live access even with supplied hashes
and verification references. The bounded opener is provided for independent
review and synthetic HID testing. After actual same-unit full verification,
native page acceptance and separate read-only approval, a private
operator-controlled runner may bind the real installation receipt to
`inspect_live`. Do not treat a claimed JSON or text reference as physical
evidence. There is no upload option.

Read-only outbound reports are precisely E4 ACK read, candidate OP31
ID0/7/9, and stock LIST10/LIST11 offset queries. The first cached report is
read before sending a distinct query; directory word reads alternate with
the read-only native owner reply. A missing, malformed, changed or
ambiguous response stops, without automatic retries or later writes.
Checks: one wired descriptor at the same location, WOBHub closed, process
session lock, elapsed deadline and suspend/clock continuity. These checks
reduce, but cannot prove absence of other concurrent HID writers.

Outputs: candidate A7/4D57, native owner, idle guard, complete names/sizes,
existing replace targets, required byte backups vs disposable S1 only,
total *listed logical file bytes*. Listing does not prove contents,
remaining FAT capacity, cluster allocation, hidden files, staging space
or device physical flash capacity. Old 1024 KiB family13 *MCU program
flash* detector result cannot substitute for external media capacity.

No proven non-mutating free-space or byte-read command was established by
the pinned community installer (it discovers insufficient capacity through
the mutating stock BEGIN reply status 4). BEGIN is not a read-only probe and
must never be used solely to measure capacity. Physical preflight therefore
returns storage_free_bytes=null and writes_permitted=false. Possible next
steps: identify a documented and independently audited actual read-only
stock storage capacity command (e.g. official UI/backend), or add and
validate a narrow IPS-only read-only FAT free-cluster query in a separately
built candidate. A verified provider-reported free-byte figure must include
staging/cluster overhead; do not derive free bytes from LIST subtraction.

Consent to discard S1 removes the byte-backup requirement for that exact
slot only. It does NOT permit replacing preexisting CAT.BIN or touching
other files, invent space proof, or authorize flash/transfer. Real write
gates and firmware rollback requirements remain unchanged.

Seven fake HID tests exercise opener, explicit assertion, legacy checksum
scope, full list, directory freshness barrier, no mutation frame allowlist,
wrong candidate, non-native state and disposable-slot semantics. The fake
provider supplies no physical receipt and does not establish real ACK or
FAT behavior.
