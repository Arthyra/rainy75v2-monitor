"""Build a Windows x64 one-folder EXE. No drivers, firmware, or device access."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "Rainy75Monitor"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def copy_licenses(folder):
    dst = folder / "licenses"
    dst.mkdir()
    for name in ("Pillow", "psutil", "hidapi", "pystray", "six", "PyInstaller", "packaging", "pefile", "pywin32-ctypes", "altgraph", "pyinstaller-hooks-contrib", "setuptools"):
        dist = md.distribution(name)
        d = dst / name
        d.mkdir()
        for f in dist.files or ():
            if any(k in f.name.lower() for k in ("license", "copying", "notice")) or "licenses" in f.parts:
                source = Path(dist.locate_file(f))
                if source.is_file():
                    # Keep basenames distinct across package subdirectories.
                    shutil.copyfile(source, d / "__".join(f.parts))
        if not any(d.iterdir()):
            raise RuntimeError(f"No license files found for bundled dependency {name}")
    python = Path(sys.base_prefix) / "LICENSE.txt"
    if not python.is_file():
        raise RuntimeError("CPython license not found in the official Windows installation")
    shutil.copyfile(python, dst / "Python-LICENSE.txt")
    for p in (Path(sys.base_prefix) / "tcl").glob("*/license.terms"):
        shutil.copyfile(p, dst / (p.parent.name + "-license.terms"))
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "DISCLAIMER.md"):
        shutil.copyfile(ROOT / name, folder / name)
    shutil.copyfile(ROOT / "docs" / "portable.md", folder / "README-portable.md")
    shutil.copyfile(ROOT / "src/rainy75v2_monitor/fonts/Quicksand-OFL.txt", dst / "Quicksand-OFL.txt")


def build(output: Path):
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("Run the Windows x64 build on actual Windows CPython; cross-building is not supported.")
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Use the tested Windows x64 CPython 3.12 build environment.")
    output = output.resolve()
    if output.exists():
        raise SystemExit(f"Output already exists: {output}. Use a fresh path; nothing is overwritten.")
    output.mkdir(parents=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="rainy75-portable-build-") as temp:
        t = Path(temp)
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed", "--noupx",
            "--name", NAME, "--distpath", str(t/"dist"), "--workpath", str(t/"work"), "--specpath", str(t/"spec"),
            "--paths", str(ROOT/"src"), "--collect-data", "rainy75v2_monitor", "--copy-metadata", "rainy75v2-monitor",
            "--hidden-import", "hid", "--hidden-import", "pystray._win32", "--hidden-import", "PIL._tkinter_finder",
            str(ROOT/"tools/portable_entry.py")
        ], cwd=ROOT, check=True, timeout=360)
        folder = t / "dist" / NAME
        exe = folder / f"{NAME}.exe"
        if not exe.is_file():
            raise RuntimeError("Portable executable was not generated")
        for argument, report in (("--self-test", "self-test.json"), ("--gui-smoke", "gui-smoke.json")):
            p = t / report
            # Real EXE, different cwd, clean synthetic config, no device.
            subprocess.run([str(exe), argument, str(p)], cwd=t, timeout=60, check=True)
            result = json.loads(p.read_text(encoding="utf-8"))
            if not (result.get("ok") is True and result.get("frozen") is True and result.get("no_hardware") is True):
                raise RuntimeError(f"Executable smoke failed: {report}")
            if argument == "--gui-smoke" and result.get("gui") is not True:
                raise RuntimeError("GUI smoke was not actually executed")
            shutil.copyfile(p, folder / report)
        copy_licenses(folder)
        metadata = {
            "source_commit": commit, "source_dirty": bool(dirty), "python": sys.version.split()[0],
            "platform": "windows-x64", "tested": ["frozen synthetic self-test", "frozen idle GUI smoke"],
            "dependencies": {p.metadata["Name"]: p.version for p in md.distributions()},
            "note": "No real keyboard or installed firmware was tested; no firmware/updater/private assets included."
        }
        (folder/"BUILD-METADATA.json").write_text(json.dumps(metadata, indent=2, sort_keys=True)+"\n", encoding="utf-8")
        files = sorted(p for p in folder.rglob("*") if p.is_file())
        (folder/"SHA256SUMS.txt").write_text("".join(f"{sha(p)}  {p.relative_to(folder).as_posix()}\n" for p in files), encoding="utf-8")
        zip_path = output / f"{NAME}-windows-x64.zip"
        with zipfile.ZipFile(zip_path, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in sorted(folder.rglob("*")):
                if p.is_file():
                    z.write(p, (Path(NAME)/p.relative_to(folder)).as_posix())
        (output/"SHA256SUMS.txt").write_text(f"{sha(zip_path)}  {zip_path.name}\n", encoding="utf-8")
        shutil.copyfile(folder/"self-test.json", output/"self-test.json")
        shutil.copyfile(folder/"gui-smoke.json", output/"gui-smoke.json")
        print(f"Built and smoke-tested {zip_path.name} ({zip_path.stat().st_size:,} bytes); SHA256 {sha(zip_path)}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT/"dist"/"portable")
    args = p.parse_args()
    build(args.output)

if __name__ == "__main__":
    main()
