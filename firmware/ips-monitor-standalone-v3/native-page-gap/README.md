# V3 native page-selector gap, isolated offline regression

Base source: f085228229f371118093823f404bbb22b4e1ce60, firmware/ips-monitor-standalone-v3.
Stock IPS 0.02 SHA256 32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41.
Historical V3 SHA256 b28ad79531d923fd061be4c126be69ba73e9f16483d6d008711436da93476094.
New offline-only model SHA256 e3d1f86f7ba308cb27a240ab71b54d103e56ba06c90192c9039b11a036b88a1c.
Candidate ELF SHA256 ee17047ff42465030c53d48fafc9896323046b3a7b81b8de829d78e7095c55c3.
Text 18300 bytes, BSS 3072 bytes. No vendor binary or candidate image is included.

Apply native-page-gap.patch only to a NEW isolated copy of that firmware directory, with patch -p1.
Build with original V3 linker/build instructions and clang19. Keep historical source and physical gate unchanged.
Run portable_model_v3_native_switch.py with stock IPS path, historical ELF and model-dir,
candidate ELF and model-dir. Uses Unicorn and existing V3 model. Reproduces model-results.json
byte-for-byte. No physical calls, no HID, no firmware file generation by this test.
Two extra verified original BL sites: 0805B4EC -> 0805AD42 (immediate native BE17);
0805B064 -> 0805A8F4 (delayed selector). Disarm before delegation; stock functions preserved.
Historical V3 monitor E1 persisted after native BE17 previous/next. New E3 immediately
before the 55 ms fade, no subsequent monitor draw; native pages, brightness and persistence
callbacks unchanged. Existing 10 regressions and 10 native frame equality checks pass.
Actual PWM, selector drawing and NVM operations stubbed. Separate native frame regression
calls actual stock native renderers. Hardware and sleep/restart not tested.

This gap is NOT established as the cause of the observed blackout after Fn+-. The device recovered
after reopening WOBHub then Fn+-. Native main 0.89 detection/wake code evidence only:
15fa7d4e7e54bd989150b8520ec43a73c3fd92bd2ce337c80c4927abecd3bb05.
Presence GPIO probe 0x2A000; awake gating for native previous/next 0x229A6 and 0x22A08;
status read 0x22A6A returns absent/asleep without proving wake. WOBHub exact startup
handshake causing recovery is unverified. No rollback or physical action recommended here.
