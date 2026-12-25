import unittest
from dataclasses import replace
from ips_update_adapter import *
from ips_update_adapter import _image_for_operation, _IapAdapter, _WindowsHidIapLink

ID=DeviceIdentity(b"fake-path","fake-serial",2,64,64,0)
class Tests(unittest.TestCase):
    def test_actual_hard_denied(self):
        with self.assertRaises(ActualActivationBlocked):
            update_actual(stock=b"", candidate=b"", operation="monitor",
                          reviewed_device_evidence=True, explicit_operation_approval=True)
        with self.assertRaises(ActualActivationBlocked):run_fake_adapter(object(),MONITOR_BYTES)
        with self.assertRaises(ActualActivationBlocked):_IapAdapter(object(),ID)
        with self.assertRaises(ActualActivationBlocked):_WindowsHidIapLink({},True,"monitor",MONITOR_SHA)
        for kind in ("monitor","official-recovery","main","receiver"):
            with self.assertRaises(PreflightError):_image_for_operation(b"",None,kind)
    def test_complete_full_byte_verify(self):
        for n in (APP_BYTES,MONITOR_BYTES):
            f=FakeHid(ID,n);r=run_fake_adapter(f,n)
            self.assertEqual(r.state,"verified_held_in_bootloader")
            self.assertFalse(r.activation_sent);self.assertTrue(r.synthetic)
            self.assertEqual(f.next_offset,n)
            self.assertEqual(f.memory[:n],bytes((i*29+i//256)%256 for i in range(n)))
            coverage=bytearray(n)
            for off in f.verified_offsets:
                for i in range(off,off+56):coverage[i]=1
            self.assertTrue(all(coverage))
            self.assertEqual(f.memory[n:],b"\xff"*(ERASE_END-BASE-n))
            self.assertTrue(all(p[1]!=0x83 for p in f.writes))
            self.assertTrue(f.closed)
    def test_wrong_pid_path_multiple_report_size(self):
        for kwargs in (dict(descriptor=dict(vendor_id=VID,product_id=0x3079)),
                       dict(descriptor=dict(vendor_id=VID,product_id=0x3071)),
                       dict(descriptor=dict(vendor_id=VID,product_id=IPS_BOOT_PID,usage_page=USAGE_PAGE,
                            usage=USAGE,path=b"unexpected",serial_number=ID.serial_number,interface_number=2)),
                       dict(additional_rows=[{}])):
            f=FakeHid(ID,APP_BYTES,**kwargs);r=run_fake_adapter(f,APP_BYTES)
            self.assertEqual(r.state,"stopped");self.assertFalse(f.opens);self.assertFalse(f.writes)
        f=FakeHid(replace(ID,output_payload=256),APP_BYTES)
        self.assertEqual(run_fake_adapter(f,APP_BYTES).state,"stopped")
        self.assertFalse(f.writes)
    def test_stop_ack_short_write_identity(self):
        for kwargs,expected in ((dict(bad_ack=1),1),(dict(bad_ack=2),2),(dict(fail_write=2),2),
                                (dict(change_after=1),1),(dict(pending_ack=True),0)):
            f=FakeHid(ID,APP_BYTES,**kwargs);r=run_fake_adapter(f,APP_BYTES)
            self.assertEqual(r.state,"stopped");self.assertEqual(len(f.writes),expected)
            self.assertTrue(f.closed)
    def test_last_byte_corruption_stops(self):
        f=FakeHid(ID,APP_BYTES,corrupt_at=APP_BYTES-1);r=run_fake_adapter(f,APP_BYTES)
        self.assertEqual(r.state,"stopped");self.assertFalse(r.activation_sent)
        self.assertEqual(f.verified_offsets[-1],APP_BYTES-56)
        self.assertEqual(f.writes[-1][1],0x82)

if __name__=="__main__":unittest.main(verbosity=2)
