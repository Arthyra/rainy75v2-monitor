# 4D57 host simulation (no device control)

Exact offline candidate from combined storage + BE17 native gap fixes:
`8319a9dd5b21f4c91d27ed6d8c7bc13a1c2558a9f83bf83e33ac2890fe0e54d9`
with exact stock main 0.89 `15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05`.
These identifiers prove which model the fake fixture represents; they do **not**
verify physical installation. Existing physical V3 guard is unchanged.

Run from installed package or using PYTHONPATH=src:

    python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario normal --samples 20
    python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario fn
    python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario cat
    python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario storage
    python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario disconnect
    python -m rainy75v2_monitor.monitor_transport_v4_mock --scenario stale
    python -m pytest -q tests/test_monitor_transport_v4_mock.py

Examples advance simulated time by 5 seconds per sample instantly, rather than
waiting in real time. Inputs are synthetic; the code does not collect real
sensors, discover devices, import HID, connect to Windows/USB, open a user file,
or accept arbitrary I/O callbacks. Only exact in-memory mock descriptor,
permit, and internal bus are accepted; no physical backend or CLI flag exists.
There is no auto-reconnect or automatic ENTER. Operation allowlist 0/1/2/3/4/5/7
only; storage states and native Fn are independent synthetic fixture events,
not write commands. No asset, filesystem or raw protocol sender.

Owner query ID7, EF value: native=0 (specific stock page unknown), monitor=1,
cat=2, transition/DMA=3, storage=4. Every presentation is labelled OFFLINE
SIMULATION and separate from real V3 GUI state. Connection/capability is not
ownership or optical visibility. ENTER is explicit and allowed from native or
cat, not from monitor/transition/storage. ID1 requires active lease and owner
check; ID3 must refer to exact sequence. ID5 E2 verifies only that the *fake*
firmware reports DMA for the latest processed sequence. E3 or changed native,
cat or storage ownership drops the lease, no further telemetry. Invalid ACK,
missing reply, partial write and unknown owner fail closed; no command/query
replay. Synthetic timeout 15 seconds, five-second cadence; stale cannot send,
uncertain reconnect requires stale window and explicit action. Tests cover
sequence wrap, unknown metric validity, 1000 samples with bounded log and
conservative failures. This intentionally immediate in-memory bus is **not**
the actual ARM timing model, does not reproduce real E4 caching, asynchronous
DMA/fade, USB transport timing, or FAT semantics, and does not substitute for
the separately documented ARM or optical tests. It conservatively stops on
ambiguous or unsupported response rather than retrying.

Physical enablement remains blocked: need separately verified exact IPS
candidate provenance and same device/series/capacity/erase boundary/recovery,
explicit operator permission, independent V4 adapter review with real serialized
E4/clock/disconnect behavior and ownership transition validation; separate
authorized asset-storage process/backup with real ACK/list/readback verification.
Do not add candidate to V3 live whitelist or use this fixture as attestation.

The desktop Preview tab offers **V4 owner demo (offline)**, a short synthetic Fn owner transition readout, separate from the real V3 controls. Opening it never contacts a keyboard. The portable executable self-test verifies the same simulation.
