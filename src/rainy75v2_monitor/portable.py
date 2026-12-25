"""Portable desktop entry point. Default launch is idle; smoke tests never use HID."""
from __future__ import annotations

import argparse
import hashlib
import importlib.resources
import json
from pathlib import Path
import sys
import tempfile


def self_test(gui: bool = False) -> dict:
    """Validate the bundled dependencies/assets using only synthetic input."""
    import tkinter as tk
    import psutil
    from PIL import Image
    from . import __version__
    from .gui_controller import Controller, Settings, State
    from .snapshot import SystemSnapshot
    from .minimal_preview import render_minimal
    from .iceblue import render_iceblue
    from .monitor_transport_v4_mock import demo as v4_demo

    pkg = importlib.resources.files("rainy75v2_monitor")
    for name in ("fonts/Quicksand-Variable.ttf", "fonts/Quicksand-OFL.txt", "collectors/read_lhm_cpu.ps1"):
        if not pkg.joinpath(*name.split("/")).read_bytes():
            raise RuntimeError(f"Missing bundled resource: {name}")
    snap = SystemSnapshot(cpu_pct=71, gpu_pct=94, cpu_temp_c=60, gpu_temp_c=72, source="synthetic smoke")
    images = {"C": render_minimal(snap, layout="C"), "D": render_minimal(snap, layout="D"), "V3": render_iceblue(snap)}
    if any(not isinstance(i, Image.Image) or i.size != (320, 172) for i in images.values()):
        raise RuntimeError("Unexpected preview size")
    def forbidden(*args, **kwargs):
        raise AssertionError("Portable smoke test attempted hardware access")
    ctl = Controller(Settings(), collector=forbidden, live_open=forbidden)
    if ctl.state != State.IDLE or ctl.busy:
        raise AssertionError("Controller did not start idle")
    ctl.start_demo()
    if ctl.state != State.DEMO or ctl.busy:
        raise AssertionError("Synthetic demo was not local")
    ctl.stop()
    if ctl.busy:
        raise AssertionError("Synthetic demo did not stop")
    v4 = v4_demo("fn",3)
    if not v4["offline"] or v4["device_output"] or v4["rows"][-1]["event"]!="stopped":
        raise AssertionError("Offline V4 owner/Fn demo failed or was not isolated")
    result = {
        "ok": True, "version": __version__, "platform": sys.platform,
        "frozen": bool(getattr(sys, "frozen", False)),
        "python": sys.version.split()[0], "tk": tk.TkVersion,
        "psutil": psutil.__version__, "no_hardware": True, "offline_v4_owner_demo": True,
        "native_frames": {name: hashlib.sha256(i.convert("RGB").tobytes()).hexdigest() for name, i in images.items()},
    }
    if sys.platform == "win32" and result["frozen"]:
        # Import binary deps; no calls to enumerate, open, or render to a device.
        import hid
        import pystray
        if not callable(hid.enumerate) or not hasattr(pystray, "Icon"):
            raise RuntimeError("Missing Windows optional dependencies")
        result["windows_dependencies"] = True
    if gui:
        from .gui import App
        with tempfile.TemporaryDirectory(prefix="rainy75-smoke-") as temp:
            root = tk.Tk()
            try:
                ctl = Controller(Settings(), collector=forbidden, live_open=forbidden)
                app = App(root, controller=ctl, config=Path(temp) / "settings.json")
                root.update_idletasks()
                root.update()
                if ctl.state != State.IDLE or ctl.busy:
                    raise AssertionError("GUI launch not idle")
                readiness = app._v4_readiness()
                if readiness is None or not readiness.winfo_exists() or ctl.busy or ctl.state != State.IDLE:
                    raise AssertionError("Offline V4 readiness screen did not leave the device idle")
                readiness.destroy()
                result["v457_readiness_offline"] = True
                app.tabs.select(app.preview_tab)
                app._demo()
                root.update_idletasks()
                root.update()
                if ctl.state != State.DEMO or app._native_frame is None or app._native_frame.size != (320, 172):
                    raise AssertionError("GUI demo not available or not rendered")
                ctl.request_close()
                if ctl.busy:
                    raise AssertionError("GUI demo did not close")
                result["gui"] = True
                result["window"] = [root.winfo_width(), root.winfo_height()]
            finally:
                root.destroy()
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--self-test", type=Path, metavar="FILE", help="write synthetic self-test JSON; no hardware access")
    group.add_argument("--gui-smoke", type=Path, metavar="FILE", help="open and close the synthetic GUI; no hardware access")
    args, rest = parser.parse_known_args(argv)
    report = args.self_test or args.gui_smoke
    if report is not None:
        if rest:
            parser.error("smoke test cannot be combined with other options")
        # Windowed executable has no stdout; explicit output path signals success.
        try:
            data = self_test(gui=args.gui_smoke is not None)
        except Exception as exc:
            data = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        # Never overwrite existing user data or report a stale success.
        with report.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
        return 0 if data["ok"] else 1
    from .gui import main as gui_main
    return gui_main(rest)


if __name__ == "__main__":
    raise SystemExit(main())
