# Experimental V4 4D58 continuation (2026-12-25)

**Historical development stage.** 4D58 was later installed and verified on the
developer keyboard; native pages and Fn controls were confirmed. It has since
been superseded by [4D5A](4d5a-handoff.md). The 4D57 candidate and stock/V3
rollback evidence are preserved. Main 0.89 and receiver 0.67 are not modified.

## What changed

- Exact predecessor 4D57+BE17: SHA256
  `8319a9dd5b21f4c91d27ed6d8c7bc13a1c2558a9f83bf83e33ac2890fe0e54d9`.
- 4D58: 540672 B, SHA256
  `bdfc957a304b67744c90d5f1b50ced886d8029e8120d4c79ce14cd87c018d0fb`.
  Bank2 text 23144/32768 B; private state 3240/4096 B; 45 original
  bytes differ only in the same 13 hook sites. Original art is unmodified.
- The original FAT free helper is invoked only on a valid mounted cached
  path. ID11 starts one idle-native query; ID12 returns pending, exact
  free KiB, or failure; ID13 returns the corresponding cluster size.
  No format, mount, file upload, delete, or arbitrary HID command is used
  to learn capacity. Missing/invalid/cache churn is failure, not zero
  bytes of measured capacity. See [capacity model](../firmware/ips-monitor-original-cat-v4/capacity-4d58/README.md).
- Preserve the existing exact CAT.BIN (626800 B) and S1.GIF (12164 B);
  they are already generated and tested. Do not download the community
  installer again, do not substitute its different CAT.BIN, do not
  publish lawfully retained personal artwork or original firmware.
- The original CAT/S1 stock-format frames and 4D57 model remain the basis
  for transfer; see [host preflight](4d58-capacity-preflight.md).

## Next real-device steps (operator present)

1. Bring the existing experimental Windows checkout up to date **without
   discarding the prior uncommitted runtime/updater work**. Apply the
   guarded local patches, validate current exact 4D58 candidate and the
   historical rollback images. Run tests and the actual GUI smoke using
   the intended Windows Python / frozen build. Do not install from the
   unrelated community flasher.
2. Reconfirm normal same-unit wired screen identity, stable power, WOBHub
   closed and original recovery; obtain separate specific IPS-only
   approval, program exact new image, verify all bytes, and only then
   activate. Follow the prior staged physical acceptance procedure with
   the 4D58 identity and updated exact private runner, not the old pin.
3. Verify native screen, cloud, woodfish and native page controls; then
   inspect live exact 4D58 capability and read-only capacity+directory
   with exclusive same-unit continuity. The user previously accepted
   loss of the old wallpaper, but still require exact disposable S1
   scope and separately approved CAT/S1 transfer, sufficient measured
   space, no writes to other slots, and on-disk verification.
4. After actual transfer, validate physical CAT on marked S1, then
   monitor in bounded five-second updates and native Fn exit. Do not
   enable automatic startup or background writes until separately
   approved and verified. Keep all original backups.

The new firmware's 5 effective/23 invalid or busy capacity cases, 14
original-cat visual frame hashes, original native 10 cases, 4 dashboard
specimens, BE17 native switch, 2755 storage data frames with 11 failure
cases, and 20 five-second updates have all passed **offline**. Actual
current FAT free space, physical transport timing, real commit/readback,
the Windows integration and actual panel response remain unverified.
Do not conflate the offline simulation with user-device operation.
