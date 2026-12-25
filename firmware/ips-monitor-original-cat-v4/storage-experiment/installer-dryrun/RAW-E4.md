# Raw E4 adapter and passive capture check for 4D57 (no physical activation)

The earlier installer model attaches a synthetic token, current generation and
timestamp to each reply. Stock main 0.89 does not. This companion drives
the fixed CAT/S1 transaction over full 256-byte reports and reads only the
stock cached E4 envelope. It is NOT a live storage backend, firmware updater
or generic file writer. It neither opens a keyboard nor derives permission
to write from user-supplied JSON; the original physical gate is unchanged.

Compatible stock protocol facts come from Toooooooday
`ca064806d38b6af19f1db8bfae9eb1f6c7fdd464`, web/hid.mjs,
web/cat-install.mjs and web/protocol.mjs. The public V4 adapter does not
imitate its 4358 identity, call its control(2/5), or run its flasher. The
community 4358.1 release CAT.BIN is **not** this candidate's relocated pack;
do not rename it or skip the existing hash pins. The original S1 marker matches.

Run from this directory:

    python asset_wire_session.py --synthetic-fixture
    python asset_wire_session.py --cat /private/CAT.BIN --marker /private/S1.GIF
    python -m unittest test_asset_wire_session
    python verify_stock_vectors.py /pinned/web/protocol.mjs /private/CAT.BIN /private/S1.GIF

Only the upstream codec whose exact SHA256 is built into the independent
Node/Python comparison is loaded. Results with the pinned original private
files: 2,755 DATA + two BEGIN + two END reports match upstream byte-for-byte
as a stream (256B zero-padded reports, SHA256
`de81816d0ad6e2768ab12d16789872d5bddc4c91c35f76b81d7cd007359ed98b`).
No artwork, image, capture, generated binary or device identity is bundled.

The host serializes each exchange, intentionally obtains different observable
ACK types before otherwise-indistinguishable queries, discards the actual
previous value while waiting, and never resends mutating commands or recovers
automatically. DATA must echo its exact 16-bit sequence. END.value is not
assumed to be a file length: wait for stock success, the *firmware's* on-disk
size/CRC/close verification (ID9 and completed-file count), then compare the
full directory of names/lengths including unchanged entries. LIST11 doesn't
echo its offset; between words use distinct ID9/owner barriers, not a fake
offset echo, guessed sleep or extra LIST10 that rebuilds the listing. Idle
preflight also reads the directory before contacting ID8. The directory is
not a byte backup. In particular, arbitrary stock files cannot be read back
or free space proven with this community list operation alone.

For an **already recorded isolated session**, add `--replay local.json`.
Schema: `{"schema":"rainy-4d57-wire-v1","candidate":"<combined 4D57 SHA256>",
"prior":{"S1.GIF":1234},"events":[...]}`; entries are chronological
`[relative_ms,"send","sha256-of-entire-padded-report"]` or
`[relative_ms,"e4","hex-of-entire-256B-reply"]` from a single serialized
ACK_READ exchange. No HID path, serial, raw key information, artwork or
outbound bytes need be recorded. Partial/extra events, wrong digest, wrong
cache sequence, malformed ACKs and expired requests are rejected. A replay
is a consistency check, NOT evidence of actual device access, identity,
operator consent, durable backups or the provenance of the file. Do not
publish private captures. There is no capture or transfer daemon here.

Before any physical writing a separate real provider must independently
bind the exact installed IPS, unique descriptor and exclusive session,
bounded polling/drain/deadline, real recoverable backups or validated
absence, sufficient space and operator authorization. A different process can
produce indistinguishable cached responses; even a successful simulated
transfer and a faithfully reconstructed transcript prove neither physical
FAT behavior nor visual success. Do not auto-accept a real write when these
conditions cannot be demonstrated.
