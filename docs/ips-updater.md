# Independent IPS updater adapter (locked, mock tested)

`firmware/ips-monitor/ips_update_adapter.py` models the primary community
[IAP flow](https://github.com/xixiaotiam1219-lab/rainy75v2-tft/blob/7db1f7362571c4c79214d73d11b5dbff317eeb5d/web/hid.mjs#L177-L192) independently.
Its adapter validates exact IPS boot descriptor, path, serial and interface,
pads ID0 reports to 64 payload bytes, sends one erase, sequential confirmed
program reports, a zero-length flush, and verifies every byte with 56-byte
requests and an overlapping final verification request. It has no blind retry.
Wrong identity, multiple matching descriptors, pre-existing reply, short write,
bad/missing ACK, or verify mismatch stops immediately. Successful simulation
holds in bootloader without an END/reboot; upstream sends END without waiting
for an ACK, so activation and post-reboot validation remain separate.
The two-byte ACK has no request ID or independently authenticated readback
hash; ordered model execution cannot prove physical timing or exclude all late
replies. Fake receipt `synthetic=True` is never installed-program proof.

The exact candidate and official padded recovery byte validation are in
`_image_for_operation` and use pinned preflight SHA checks, never permit main
or receiver. `update_actual()` and `_WindowsHidIapLink` both unconditionally refuse through the independent authorization gate; the HIDAPI import in the Windows backend comes after that gate and is unreachable today. The mock adapter accepts only the exact in-memory fake class. There is no command-line activation.

Before a different, explicitly reviewed implementation may enable actual
enumeration/open, it must authenticate externally acquired *specific-device*
1024 KiB effective capacity, family 0x0D, erase end 0x080C0000 and preserved
regions, same-device normal→boot identity and exact report descriptor,
verified official IPS recovery route (not just an available file), planned
operation and immutable candidate/recovery SHA, and separate action-time
authorization. A static device name, USB version, synthetic fixture, or
caller boolean is not evidence. Never auto-enter IAP. The current user unit
has not satisfied these gates. The model has no physical operation permission.

Run `python firmware/ips-monitor/test_ips_update_adapter.py` for the
strictly in-memory complete program/verification and failure injection tests.
Recovery requires the independently reviewed official IPS-only route and
padded stock hash, separate authorization and full VERIFY; the model neither
guarantees storage/setting preservation nor proves recovery on actual hardware.
