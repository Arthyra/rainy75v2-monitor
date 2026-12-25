# Desktop GUI

The lightweight Tkinter companion is separate from firmware installation.
Install the Python package in a normal interpreter with Tk support:

```powershell
python -m pip install .
python -m rainy75v2_monitor.gui
```

For a no-device synthetic visual test, use `python -m rainy75v2_monitor.gui --demo --config <temporary-settings.json>`. This reads only the isolated preference path; saving preferences writes only that path.

The compact Control tab opens idle by default; the Preview tab is separate and does not render while hidden. It shows unknown data until explicitly choosing
PC preview or Demo, and does not open, enumerate or send a report to a
keyboard. Demo values are synthetic. PC preview collects existing host
sensors, without keyboard HID, and uses the pixel-exact V4 minimal candidate
renderer. Layout D (graphic bars) is the provisional default offline preview; C (graphic rings) is a separate build candidate, not a hardware mode toggle. V4 is an offline candidate only; it is not regarded as an actual
installed device. The GUI preview does not prove physical screen appearance.

Start Monitor is available only on Windows and requires an independently
verified exact V3 4D54 IPS image, original main 0.89 and selected wired HID
path, serial, verification method and reference. Enter your actual evidence
in the explicit verification dialog; neither a displayed version nor the
app's assertion proves installation. A second confirmation starts one
bounded session. V3 physical output remains its existing Ice blue monitor
layout, not V4 minimal. The GUI holds installation details only in memory. To avoid retyping an existing independent verification, the Start dialog supports selecting a local JSON file with exactly `path`, `serial`, `installed_sha256`, `main_sha256`, `method`, `verification_ref` (all strings) and `allow_legacy_089_checksum` (boolean). This import never reads or changes the keyboard and is not independent proof by itself; use only actual verification records, never share them publicly. The checkbox and separate Start confirmation remain required for each session.
No flasher, arbitrary report sender, stock page-switch command, automatic
entry, or firmware update is included.

A confirmed V3 session collects every five seconds, reports actual
firmware DMA completion only for the current sequence and stops on the first
anomaly. Stop and Quit cooperatively wait for the current operation. A clean
known lease receives at most one explicit EXIT; an uncertain operation closes
without replay. If a HID write stalls, the interface stays in Stopping rather
than forcing termination; the underlying Python HIDAPI cannot cancel a
pending write. Native page controls on the keyboard remain independent.
A disarmed/unknown status does not identify a cat/native page. Reconnection
requires explicit fresh authorization; the app never automatically probes or
re-enters after disconnect.

Settings persist only preview interval, metric groups, HWiNFO preference,
tray preference and offline candidate layout. Disabled groups become unknown
values; they do not change firmware layout. Settings apply to a new sample,
and the previous displayed sample is cleared. PC preview interval defaults
to five seconds, configurable independently of the fixed five-second V3
monitor cadence. App configuration never stores the verification path,
serial, image hash evidence, or session authorization.

For optional Windows tray operation:
```powershell
python -m pip install ".[tray]"
```
Tray behavior defaults to off. If pystray is unavailable or does not become
ready, the window remains visible. A tray Quit stops the current session
cooperatively. Windows login startup is separately controlled in Settings,
requires an installed package and explicit confirmation, and launches the
app idle only. It does not send HID reports or resume monitoring. The GUI
will not overwrite an unrelated existing startup entry.

This GUI controller and Windows startup helper have fake-only tests. No
physical hardware or real startup registry was used during desktop GUI
development. The public gated live V3 runtime remains experimental.

See [monitor lifecycle](monitor-lifecycle.md) for sleep, USB and conflict handling and [portable Windows package](portable.md) for the installation-free build.

The Preview tab additionally exposes an explicitly offline owner/Fn demo from [4D57 host simulation](4d57-host-offline.md). It does not query a device or change actual V3 evidence.

## V4 commissioning view

**Control → V4 / BongoCat** is available even without a keyboard. It explains what is needed on the actual screen and reads only a local, user-selected 4D57, 4D58, 4D59 or 4D5A program-result JSON, without opening, probing or modifying a device. A matching historical report verifies only the reported image, byte count, block counts, and completed pre-activation stage. It does not prove a normal boot, installed artwork, a physical cat page or same-device commissioning. It cannot enable hardware access. Only after independent per-device physical acceptance should a future release allow a live V4 session. The existing V3 action, its own evidence gate and separate confirmation are unchanged.

Check local artwork validates the fixed CAT.BIN and S1.GIF lengths and SHA-256 on the computer. On Windows it defaults to the private handoff asset folder, or use Choose folder. Nothing is copied, uploaded or installed; a similarly named 4358 CAT.BIN is not interchangeable.
