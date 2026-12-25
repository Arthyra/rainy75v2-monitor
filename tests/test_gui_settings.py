"""No device or real registry operations."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from rainy75v2_monitor.gui_controller import Controller,Settings,State,load_settings,save_settings,mask_snapshot
from rainy75v2_monitor.gui_startup import WindowsStartup
from rainy75v2_monitor.snapshot import SystemSnapshot

class FakeRegistry:
    HKEY_CURRENT_USER=0
    KEY_READ=1
    KEY_SET_VALUE=2
    KEY_QUERY_VALUE=4
    REG_SZ=1
    def __init__(self):self.data={};self.writes=[]
    class Handle:
        def __enter__(self):return self
        def __exit__(self,*a):return False
    def OpenKey(self,*a):return self.Handle()
    CreateKeyEx=OpenKey
    def QueryValueEx(self,key,name):
        if name not in self.data:raise FileNotFoundError()
        return self.data[name]
    def SetValueEx(self,key,name,reserved,kind,value):
        self.data[name]=(value,kind);self.writes.append(("set",name))
    def DeleteValue(self,key,name):
        del self.data[name];self.writes.append(("delete",name))

class SettingsTests(unittest.TestCase):
    def test_default_safe_config_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"settings.json"
            self.assertEqual(load_settings(p),Settings())
            s=Settings(8,("CPU","Memory"),False,False)
            save_settings(s,p);self.assertEqual(load_settings(p),s)
            self.assertNotIn("serial",p.read_text());self.assertNotIn("verification",p.read_text())
            p.write_text('{"preview_interval":-1}')
            self.assertEqual(load_settings(p),Settings())
    def test_mask_missing_is_unknown_and_settings_clear_preview(self):
        s=Settings(metrics=("CPU",))
        snap=mask_snapshot(SystemSnapshot(cpu_pct=12,gpu_pct=44,kb_battery_pct=100),s)
        self.assertEqual(snap.cpu_pct,12);self.assertIsNone(snap.gpu_pct);self.assertIsNone(snap.kb_battery_pct)
        c=Controller()
        c.snapshot=SystemSnapshot(cpu_pct=12,gpu_pct=44)
        c.apply_settings(s)
        self.assertIsNone(c.snapshot)
        self.assertEqual(c.state,State.IDLE)
    def test_graphic_default_and_alternate_build_preview(self):
        self.assertEqual(Settings().candidate_layout,"D")
        self.assertEqual(Settings(candidate_layout="C").candidate_layout,"C")
        with self.assertRaises(ValueError):Settings(candidate_layout="A")
    def test_config_error_handles_invalid_group(self):
        with self.assertRaises(ValueError):Settings(metrics=("UNKNOWN",))
        with self.assertRaises(ValueError):Settings(preview_interval=True)

class StartupTests(unittest.TestCase):
    def test_explicit_enable_disable_idles_only(self):
        f=FakeRegistry();a=WindowsStartup(f,command='"C:\\Python\\pythonw.exe" -m rainy75v2_monitor.gui --idle')
        self.assertEqual(a.status(),"disabled")
        with self.assertRaises(ValueError):a.set_enabled(True)
        self.assertFalse(f.writes)
        self.assertEqual(a.set_enabled(True,confirmed=True),"enabled")
        self.assertEqual(a.set_enabled(False,confirmed=True),"disabled")
        self.assertEqual([w[0] for w in f.writes],["set","delete"])
    def test_foreign_entry_never_modified(self):
        from rainy75v2_monitor.gui_startup import VALUE
        f=FakeRegistry();f.data[VALUE]=("other command",f.REG_SZ)
        a=WindowsStartup(f,command="expected idle")
        with self.assertRaises(RuntimeError):a.set_enabled(False,confirmed=True)
        with self.assertRaises(RuntimeError):a.set_enabled(True,confirmed=True)
        self.assertFalse(f.writes)

if __name__=="__main__":unittest.main()
