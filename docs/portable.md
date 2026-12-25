# Portable Windows control center (experimental)

The portable build is a normal folder containing `Rainy75Monitor.exe` and its runtime (`_internal`). Unzip the **entire** folder, then double-click the EXE. No Python installation, administrator prompt, device driver, keyboard update, S1 asset upload, or boot-time registration is required to open the app. Do not move only the EXE out of its folder. It is an unsigned experimental build; check the GitHub Actions artifact hash/source. Do not disable operating-system security features.

The application starts idle. Use PC-only preview/demo without a device; start a live monitor only through the separately verified V3 installation gate and explicit user confirmation. A keyboard's physical Fn page control remains native. This package does not enable V4 live operation; the later 4D5A single-device result is documented in [4D5A acceptance](4d5a-handoff.md). Opening this program does not flash a keyboard, acquire a monitor lease, or run any installer. Closing quits unless the explicitly selected tray preference is enabled; after egress no automatic hardware re-entry occurs. No auto-start is set by the build. The optional Windows login setting, if explicitly used, launches idle only; a portable folder moved after setting it will leave a nonmatching startup entry (the app will not modify a foreign entry). The main GUI preferences may be stored in the current user's local application data directory; the app is installation-free, not a guarantee of zero user-local preference files.

## Build and evidence

The experimental branch's [GitHub Actions workflow](../.github/workflows/portable-windows.yml) builds a Windows x64 portable ZIP on a hosted Windows runner. Only a successful build with the real frozen EXE passing both synthetic startup and GUI smoke tests uploads the ZIP. Actions artifacts expire after 14 days, so this is not a permanent signed distribution or a release. The ZIP includes the build's source SHA, dependency versions, per-file hashes, and executable smoke-test evidence. No proprietary firmware, original cat art, device receipt, local sensor logs, firmware updater, or user image is included.

To rebuild on Windows (official x64 CPython 3.12 with Tcl/Tk and git already available, only a new project-local virtual environment is used):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r tools/requirements-portable.txt
.\.venv\Scripts\python.exe -m pip install --no-deps .
.\.venv\Scripts\python.exe tools/build_portable.py --output dist/portable
Get-FileHash dist/portable/Rainy75Monitor-windows-x64.zip -Algorithm SHA256
```

The build uses PyInstaller one-folder mode, includes font licensing/runtime dependencies, and refuses to overwrite an existing output directory. It does not attempt a cross-compiled Windows executable on Linux. The build script starts the actual Windows EXE twice in a temporary location, using synthetic data and a separate configuration, without HID calls. A source-only equivalent (no real device access) is:

```powershell
python -m rainy75v2_monitor.portable --self-test smoke.json
python -m rainy75v2_monitor.portable --gui-smoke gui-smoke.json
```

Use new report filenames. These run the installed package's actual entry point and never enumerate or open hardware. A successful smoke test confirms packaging, asset loading and GUI idle launch; it is **not** an optical panel test or V4 firmware validation.
