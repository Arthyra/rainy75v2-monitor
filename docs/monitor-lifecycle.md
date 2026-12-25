# Experimental V3 background monitor lifecycle

The runtime remains manually started with independent verified V3 IPS/main
installation provenance and exact wired identity. V4 is model-only; this change
does not enable it, flash firmware, auto-reconnect, or start at Windows login.

## Session behavior
The one owner checks continuity before/after report exchanges and before/after
sensor collection. Windows' read-only GetTickCount64 includes suspend time;
QueryUnbiasedInterruptTime excludes it. Their relative difference detects a
sleep/hibernate interval; a change above 250ms terminates the session. We also
stop on a clock discontinuity (>3s between wall/monotonic elapsed) or 12s gap,
ahead of the device's 15s stale guard. Timer resolution and very short suspend
intervals impose a detection limit. A long scheduler stall or wall clock
adjustment can conservatively stop a session. No claim of OS power-event
notification or detection of every short USB reconnect.

Device identity and WOBHub coexistence checks still run at each transport
operation. During extended report exchanges the existing process check is
repeated before another write at most once per second. Detected WOBHub,
descriptor mismatch, or failed continuity latches the session so later
same-identity reappearance does not authorize more reports. Process checks
cannot atomically exclude another process opening a handle in the interval
between checking and writing; users must keep WOBHub closed. No automatic
restart/reconnect/ENTER, even after a successful USB replug or wake.

On known clean stop, EXIT once and close. On native disarm, uncertain ACK,
disconnection, sleep or interruption, close without further report, rely on
firmware stale/native restoration and require explicit fresh start. No hard
termination of in-flight HID writes. DMA completion is device-reported, not
optical proof. The PC worker remains bounded by the existing 30 minute maximum.

Official Windows clock documentation:
- https://learn.microsoft.com/windows/win32/sysinfo/windows-time
- https://learn.microsoft.com/windows/win32/api/realtimeapiset/nf-realtimeapiset-queryunbiasedinterrupttime

## Sensors, history and CPU cost
Each worker uses its own psutil rate baseline. Counter reset/wrap, missing
source, less than 50ms between reads, or gap over 15s makes that rate unknown
rather than false zero or misleading long-interval average. A real unchanged
counter remains zero. First nonblocking CPU reading is unknown until adequate
baseline; explicit first 250ms sample is valid. Other valid metrics are kept
when one psutil reading fails. HWiNFO Gadget and local LHM retain their existing
freshness gates; no changes to HWiNFO/driver/system settings. Longer preview
intervals can intentionally yield unknown rates rather than misleading
instantaneous values. CPU/GPU unknown values break graph segments.

The GUI uses worker's sample monotonic timestamp, not delayed UI queue-drain
time. Pending events are capped at 128; sensor history remains at most 60s
and 512 observations. When UI stalls, oldest events are dropped, latest and
terminal status retained. No catch-up burst of missed 5s samples.

## Offline checks
New test file tests/test_monitor_lifecycle.py is stdlib unittest, fake-only:
continuity gap/suspend/drift/latching, sleep during collection/after a report,
identity loss/return, WOBHub conflict, 360 samples at 5s simulated cadence,
counter reset/staleness, 10,000 queued samples without unbounded backlog.
Existing V3, serial, GUI controller, and independent runtime mock cases rerun.
Fake-bus CPU measurement is a protocol-overhead sanity check, not an estimate
of actual Windows process, collectors or HID cost. Physical suspend timing,
WOBHub races, real CPU cost and actual screen behavior require separately
authorized physical validation; not performed by this change.
