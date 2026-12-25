# V3 experimental hardware validation

Status: 2026-12-25, single USB-connected Rainy75 V2 developer unit. This is a restricted developer experiment, not a downloadable firmware release or a general compatibility assertion. The standard CLI defaults to dry-run/preview. The separate experimental live runtime requires an independent installed-image assertion and exact compatible device identity; the generic public adapter is tested using simulated devices, not independently on hardware. Device-specific serials, reports with local sensor data, manufacturer bytes, derived binary images and private files are excluded from source control.

## Provenance and installation

- Original official IPS 0.02 input SHA-256 `32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41`.
- Exact V3 candidate SHA-256 `b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094` (540672 bytes). [Source and model](../firmware/ips-monitor-standalone-v3/README.md).
- A separately verified detector-only first stage returned actual 1024 KiB / family 0x0D twice. The owner observed the original cloud on that detector stage. Device-specific bootloader erase bounds were not independently measured; experimental installation used an explicitly acknowledged same-batch assumption and known community bounds.
- On this unit only, V3 IPS-only programming completed 8721 chunks and all-byte VERIFY (9655 chunks); activation returned the original USB device and main release 0.89. The main/receiver firmware were not programmed. Verified-by-expected-data is not a measured flash readback hash. Actual V3 capability returned A7/4D54, initially E3/0000 (unarmed).
- Native mode preservation is tested in the actual ARM model including six cloud states, woodfish data and restoration. Physical observation of every original V3 mode remains a separate test; the live monitor was visually confirmed by the owner in the later session below.

## Live telemetry evidence and known failure

Two discrete, explicitly authorized V3 sessions transmitted real PC samples at a nominal five-second cadence. Both returned four matching D0/ID5 E2 completions, then stopped on the fifth frame without replaying ID1 or ENTER. E2 means firmware reports the completed DMA frame sequence; it is not a photograph of the illuminated panel.

The initial host stopped at GUI processing after seven status polls, despite the 2.5-second absolute timeout. A targeted host-only fix replaced this early fixed-count cutoff; the second session reached the fifth matching D0 at 645.89 ms but hit the similarly bounded ID5 poll limit. In the second trace, queue phase polls increased 3, 4, 5, 6, 7; early responses were previous E2, then the matching new QUEUE. The GUI phase returned repeated same-sequence QUEUE then D0. This is concrete evidence of delayed/stale replies; it is not evidence of a fifth-frame telemetry parser rejection. The stock 0.89 reverse model shows a latest-ACK cache, while physical USB FIFO behavior remains under investigation.

## Host correction and successful bounded hardware session

The corrected host first drains an already queued response without generating new traffic, then allows one E4 request at a time. It does not retransmit ID3 merely because the cached response is a previous E2 or QUEUE; valid pending status is polled with paced re-queries and a 2.5-second elapsed deadline. ID1 and ENTER are never replayed. The exact pure algorithm is available as a [simulation-only public module](../src/rainy75v2_monitor/monitor_transport_v3_serial.py). Device-specific actual adapter and authorization records are not bundled.

A third separately authorized session then completed **13/13 exact matching E2** notifications over 59.96 seconds, with no growing ACK backlog; every frame used one ID1, one ID3, one ID5 and three E4 requests. Snapshot-to-D0 timing was 141–182 ms (median 163.86 ms); ID5 visibility query-to-matching-E2 was 68–100 ms (median 78.11 ms). Real CPU/GPU loads, temperatures, powers and RAM data were available for all samples, with HWiNFO Gadget, psutil and NVIDIA-SMI as the host sources. The keyboard battery/mode HID collector was deliberately not run concurrently; missing fields remain unknown. No more firmware was written.

After the test, the host closed; its lease had already expired, so it did not replay EXIT. One separately authorized read-only CAP/ID5 check returned A7/4D54 and E3/0000 with the same physical device identity, confirming the monitoring session was unarmed. Owner optical confirmation was subsequently obtained in a separate session; long-duration stability and every native page remain separate milestones. No persistent monitor or startup mechanism was enabled.

An additional exact ARM model stress test completed 20/20 consecutive five-second frames, including sample timestamp rollover, sequence rollover, 13-point history cap, native GUI activity and a deliberate fifth-frame 700 ms worker delay. The exact original 0.89 main reverse model repeated 28 E4 reads (7 per phase) without additional UART input and always returned its unconsumed latest ACK cache. Physical USB timing remains distinct from the modeled boundary.


## Owner-visible validation and stop

A subsequent authorized session using the corrected serial host ran continuously at the five-second cadence. The owner explicitly confirmed the physical panel was displaying the dashboard normally. At least ten additional matching E2 frames completed in that session. At the owner’s request the host stopped sampling, issued one EXIT, received its acknowledgment and closed the HID handle. No background process or startup mechanism was enabled. The dense layout still needs a readability redesign.

The generic public Windows runtime is opt-in with an explicit independently checked installation assertion, device selection and exact capability match; its hardware adapter is mock-tested and not a blanket guarantee. Source test results: 105 passed. No firmware binaries, private device credentials, owner visual assets or device-specific installation logs are distributed.
