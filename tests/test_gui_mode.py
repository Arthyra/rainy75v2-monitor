"""Mode ownership presentation has no hardware path or invented page identity."""
import unittest
from types import SimpleNamespace
from rainy75v2_monitor.gui_controller import State
from rainy75v2_monitor.gui_mode import ModeCoordinator,HostSession

def state(generation=0,kind="none",status=State.IDLE,busy=False,seq=None,platform="win32"):
    return SimpleNamespace(generation=generation,sample_kind=kind,state=status,
                           busy=busy,sequence=seq,platform=platform)

class ModeTests(unittest.TestCase):
    def test_idle_preview_and_demo_do_not_observe_hardware(self):
        m=ModeCoordinator()
        for item in (state(),state(1,"preview",State.PREVIEW,True),state(2,"demo",State.DEMO)):
            p=m.present(item)
            self.assertEqual(m.host,HostSession.NOT_CHECKED)
            self.assertEqual(p.title,"Keyboard not checked")
            self.assertIn("Fn+=",p.native_hint)
            self.assertIn("not enabled",p.cat_hint)
        self.assertTrue(m.present(state(2,"demo",State.DEMO)).start_enabled)
        self.assertFalse(m.present(state(3,"preview",State.PREVIEW,True)).start_enabled)

    def test_confirmed_monitor_only_after_frame(self):
        m=ModeCoordinator()
        self.assertEqual(m.present(state(1,"v3",State.CHECKING,True)).title,"Checking monitor")
        self.assertEqual(m.present(state(1,"v3",State.ARMED,True)).title,"Starting monitor")
        p=m.present(state(1,"v3",State.STREAMING,True,17))
        self.assertEqual(m.host,HostSession.LAST_FRAME)
        self.assertIn("Physical display not observed",p.explanation)
        self.assertEqual(m.last_sequence,17)
        self.assertEqual(p.stop_text,"Stop monitor")
        self.assertFalse(p.start_enabled)

    def test_physical_fn_disarm_does_not_identify_page_or_restart(self):
        m=ModeCoordinator()
        m.present(state(1,"v3",State.STREAMING,True,23))
        p=m.present(state(1,"v3",State.DISARMED,False))
        self.assertEqual(m.host,HostSession.INACTIVE)
        self.assertIn("Current keyboard page unknown",p.explanation)
        self.assertIn("not take over again automatically",p.explanation)
        self.assertTrue(p.start_enabled) # only a new explicit user action
        self.assertFalse(p.stop_enabled)
        # Preview/demo retains evidence of previous inactive lease.
        m.present(state(2,"demo",State.DEMO))
        self.assertEqual(m.host,HostSession.INACTIVE)

    def test_disconnect_retains_unknown_and_manual_reentry(self):
        m=ModeCoordinator()
        m.present(state(1,"v3",State.STREAMING,True,23))
        p=m.present(state(1,"v3",State.UNKNOWN,False))
        self.assertEqual(m.host,HostSession.UNKNOWN)
        self.assertIn("uncertain",p.explanation)
        m.present(state(2,"preview",State.PREVIEW,True))
        self.assertEqual(m.host,HostSession.UNKNOWN)
        m.present(state(2,"preview",State.STOPPED,False))
        self.assertEqual(m.host,HostSession.UNKNOWN)
        # New host generation can only be supplied by explicit controller start.
        m.present(state(3,"v3",State.CHECKING,True))
        self.assertEqual(m.host,HostSession.CHECKING)
        m.present(state(1,"v3",State.STREAMING,True,99))
        self.assertEqual(m.host,HostSession.CHECKING)

    def test_stop_ownership_and_platform_gate(self):
        m=ModeCoordinator()
        p=m.present(state(1,"v3",State.STOPPING,True))
        self.assertEqual(p.title,"Stopping monitor")
        p=m.present(state(1,"v3",State.STOPPED,False))
        self.assertIn("Current keyboard page unknown",p.explanation)
        self.assertFalse(p.stop_enabled)
        self.assertFalse(m.present(state(2,platform="linux")).start_enabled)
        self.assertFalse(m.present(state(3),quitting=True).start_enabled)

if __name__=="__main__":unittest.main()


class VerificationImportTests(unittest.TestCase):
    def test_local_file_schema_never_starts_device(self):
        import json,tempfile
        from pathlib import Path
        from rainy75v2_monitor.gui_mode import load_verification_file
        from rainy75v2_monitor.v3_runtime import V3_MODEL_SHA256,MAIN_089_SHA256
        data={"path":r"\\?\hid#vid_36b0&pid_3075&mi_02#fake", "serial":"fixture-serial", "installed_sha256":V3_MODEL_SHA256,"main_sha256":MAIN_089_SHA256,"method":"full-image-readback","verification_ref":"fixture only","allow_legacy_089_checksum":False}
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.json";path.write_text(json.dumps(data),encoding="utf-8")
            self.assertEqual(load_verification_file(path),data)
            data["installed_sha256"]="0"*64;path.write_text(json.dumps(data),encoding="utf-8")
            with self.assertRaises(ValueError):load_verification_file(path)
            data["installed_sha256"]=V3_MODEL_SHA256;data["confirmation"]="bad";path.write_text(json.dumps(data),encoding="utf-8")
            with self.assertRaises(ValueError):load_verification_file(path)
