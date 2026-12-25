"""Explicit Windows login registration; launch is always idle, never live."""
from pathlib import Path
import subprocess
import importlib.metadata
import sys

VALUE="Rainy75V2Monitor"
KEY=r"Software\Microsoft\Windows\CurrentVersion\Run"

def idle_command(executable=None):
    if getattr(sys, "frozen", False):
        exe=Path(executable or sys.executable)
        if not exe.is_absolute() or not exe.is_file():
            raise ValueError("absolute existing portable executable required")
        return subprocess.list2cmdline([str(exe),"--idle"])
    if executable is None:
        try:importlib.metadata.distribution("rainy75v2-monitor")
        except importlib.metadata.PackageNotFoundError as e:
            raise ValueError("Install package before registering login startup; source-only PYTHONPATH is not sufficient") from e
    exe=Path(executable or sys.executable)
    if not exe.is_absolute() or not exe.is_file():
        raise ValueError("absolute existing Python executable required")
    if sys.platform=="win32" and exe.with_name("pythonw.exe").is_file():
        exe=exe.with_name("pythonw.exe")
    return subprocess.list2cmdline([str(exe),"-m","rainy75v2_monitor.gui","--idle"])

class WindowsStartup:
    def __init__(self,registry=None,command=None):
        if registry is None:
            if sys.platform!="win32":raise RuntimeError("Windows only")
            import winreg
            registry=winreg
        self.r=registry
        self.command=command or idle_command()

    def status(self):
        try:
            with self.r.OpenKey(self.r.HKEY_CURRENT_USER,KEY,0,self.r.KEY_READ) as key:
                value,kind=self.r.QueryValueEx(key,VALUE)
            return "enabled" if value==self.command and kind==self.r.REG_SZ else "other"
        except FileNotFoundError:return "disabled"

    def set_enabled(self,enabled,*,confirmed=False):
        if confirmed is not True or type(enabled) is not bool:
            raise ValueError("explicit consent is required")
        current=self.status()
        if current=="other":raise RuntimeError("unrecognized existing entry; not modified")
        if enabled and current=="disabled":
            with self.r.CreateKeyEx(self.r.HKEY_CURRENT_USER,KEY,0,self.r.KEY_SET_VALUE|self.r.KEY_QUERY_VALUE) as key:
                try:self.r.QueryValueEx(key,VALUE)
                except FileNotFoundError:self.r.SetValueEx(key,VALUE,0,self.r.REG_SZ,self.command)
                else:raise RuntimeError("Startup entry changed; not modified")
        elif not enabled and current=="enabled":
            with self.r.OpenKey(self.r.HKEY_CURRENT_USER,KEY,0,self.r.KEY_SET_VALUE|self.r.KEY_QUERY_VALUE) as key:
                value,kind=self.r.QueryValueEx(key,VALUE)
                if value!=self.command or kind!=self.r.REG_SZ:raise RuntimeError("Startup entry changed; not modified")
                self.r.DeleteValue(key,VALUE)
        return self.status()
