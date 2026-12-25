# 4D58 cached FAT capacity extension (offline IPS model, no flash permit)

Apply the existing storage-4D57 and native-switch-4d57 patches first to the
hash-pinned original cat/monitor source as documented. Apply this separate
patch with -p1 in that resulting source directory. Never overwrite the
physical V3 rollback or the validated offline 4D57 model. The only changed
firmware source is monitor_ips.c. No main/receiver modifications, new hook,
or reservation expansion. Test-only changes pin the new default D
candidate, preserving all previous regression assertions and moving the
RAM canary precisely to the new BSS end; the C variant is not validated
for 4D58.

Protocol (same outer BE1A/op31 framing):
- ID0: A7/4D58. ID11, exactly empty payload, requests one cached FAT
  capacity measurement. Returns 00/11 (scheduled) or 02/11 busy; no
  auto-retry. While pending/executing, owner ID7 reports transition 3.
- ID12: C8/0 pending; C9/positive 16-bit free KiB on success; CA/reason
  (0 no observation, 1 unsafe worker, 2 unknown/invalid/zero/overflow
  cache, 3 helper/cache mismatch, 4 invalidated observation).
- ID13: CB/cluster KiB only after successful, still-valid snapshot; else CA.
  No further FAT call. Query only after ID12 succeeded.

Queued capacity temporarily owns the GUI/image/FAT worker boundary and
blocks other native page changes, stock media commands and monitor/storage
entry. It is permitted only when native non-GIF page1 is idle, no pending
or active render, no stock upload, cat file/object fully released. Unlike
stock legacy BEGIN, this never starts an upload, creates temp files, or
enters mount/format. The worker rechecks all preconditions and invokes the
existing original 0.02 helper at 0x080594c0 only on validated mounted
drive0 cache. It checks its pointer and RAM range, FAT type, drive id,
physical positive aligned device byte capacity, cluster sectors power of
two in 1..128, valid cluster counts within device capacity and positive
non-overflow free KiB <=65535. Stock cached helper arithmetic was observed
to shift by 12 before converting to KiB; bounds prevent overflow. Post-call
it matches the independent arithmetic result and cache fields, then
releases the temporary lock. ID12/13 recheck current cache/idle status;
mode/stock command changes invalidate it. Unknown cache never triggers
a blocking physical rescan. Zero is failure (stock helper conflates zero
free and error). No absolute truth about actual FAT integrity inferred.

The current firmware image was reconstructed **only offline** from exact
original IPS0.02, pinned original licensed program and private matched
assets using existing LLVM/LLD 19.1.7 command. Combined exact default D:
540672 bytes, SHA256 bdfc957a304b67744c90d5f1b50ced886d8029e8120d4c79ce14cd87c018d0fb,
23144 text bytes/32768, 3240 BSS bytes/4096, 45 original-stock bytes
changed at the existing 13 checked BL hook sites. No original stock or
private image/delta/art is in this archive.

Test command in patched source directory (stock and assets supplied by
owner privately):
    python test_capacity_arm.py --stock /private/factory/ips-0.02.bin --elf /private/4d58.elf --cat /private/relocated-pack/CAT.BIN --marker /private/original-build/screen/S1.GIF

Seven bounded regression scripts: capacity (5 positive cases including
65532 KiB and 512 KiB clusters; 23 invalid/busy cases, pending and stale
state tests), stock LVGL/monitor native behavior, original cat reference,
BE17 native switch, dashboard D, storage guard 2755 DATA, stress 20
five-second samples. Capacity tests execute actual stock ARM helper and
getfree cached path with synthetic mounted memory; physical disk,
uncached hardware, FAT commit and USB timing remain unproven. Do not
interpret this as a physical approval or claim actual device free space.

Separate host inspection must measure same live candidate, require
explicit user authorization, exact file list and conservative cluster
rounded allocation without assuming reclaim of old slots. The full
CAT/S1 transfer still requires exact real provider behavior, rollback,
host/firmware gate checks and explicit authorization. A rejected cache
requires external diagnosis rather than an automatic mount, BEGIN or
unverified alternative.
