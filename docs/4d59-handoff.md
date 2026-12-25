# Historical 4D59 native page/DMA correction
4D59 was subsequently installed and verified on the developer keyboard;
native woodfish was observed. It is now superseded by [4D5A](4d5a-handoff.md).
Actual 4D58: 8721 write ACKs, 9655 verify ACKs twice, ordinary USB identity returned.
Owner confirmed original rain cloud/woodfish/Fn/on/off. Subsequent read-only
capacity ID11 returned BUSY/11 on both native views. No CAT/S1 write.
Stock 0.02 descriptor table 0x0805b3ec classifies 0/1 as native, 2..5 file-backed.
4D58 required page1 and no LCD DMA *at request time*. 4D59 accepts page0/1
only with no GIF, no native fade, no other owner; queues behind active native
DMA, locks out new draws and waits <=1500ms. Does not call FAT until idle;
no automatic retries, file creation, mount, format, or forced transfer.
Successful cached capacity remains valid across ordinary native draw only,
and is invalidated by page/media/monitor changes or actual cache changes.
Storage PREPARE uses same structural gate, worker drains DMA before READY.
ID14/CC exposes a six-bit blocker mask (page/GIF/fade, stock upload,
monitor transition, cat/files, storage owner, LCD DMA); no private memory read.
If stock free cache is uninitialized, still stops. No live capacity measured.
Host separate v459_capacity module accepts observed (13,255,0) pending only,
does not resend the request, and uses stable ID9 between directory words.
Seven ARM regressions passed with the exact private original and cat specimens.
SHA 7f17b9028ec267f68aca97cb5261854d90a3d0e0152547c10cdb07e9945927f9;
540672 bytes, text23632/32768, BSS3244/4096; 49 original bytes in same 13 hooks.
Actual 4D58 must be retained as fallback. Private updater requires fresh actual
4D58 receipt and verified normal return, not the older historical V3 alone.
Do not invoke another erase without explicit operator permission. CAT/S1 remains
private, and real same-link capacity/directory and exact storage approval are
required before any upload. No main or receiver change.
