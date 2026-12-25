"""Independent synthetic metadata tests; restricted upstream art is not included."""
import binascii
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
import os
from unittest.mock import patch

from import_original_cat import relocate, _checked, verify_marker, checked_output_directory, write_bundle

def fixture():
    payload=b"ABCD"
    text=f"""
#define CAT_SCREEN_REVISION 0x4358u
#define CAT_PAGE_BYTES 4096u
#define CAT_ASSET_BYTES {len(payload)}u
#define CAT_ASSET_CRC 0x{binascii.crc32(payload):08x}u
#define CAT_CLIP_TABLE 1u
static const u8 rain_shade[]={{7,8}};
static const u8 embedded_stream[]={{1,2,3}};
static const u8 sprite_palette[]={{0,0,0,1,2,3}};
static const CatSprite sprites[]={{
  {{0,0,0,0,1,1,0}},
  {{2147483649,1,2,3,4,5,0}},
}};
static const CatKey keys[]={{{{53,1,2,1,2,1,0,1}}}};
static const CatGlyph glyphs[]={{{{40,0,1}}}};
""".encode()
    return payload,text

class Tests(unittest.TestCase):
    def test_relocated_metadata_roundtrip_and_alignment(self):
        original,header=fixture()
        data,h,m=relocate(original,header)
        self.assertEqual(data[:len(original)],original)
        self.assertEqual(data[len(original):len(original)+3],b"\x01\x02\x03")
        self.assertEqual(m["CAT_META_OFFSET"],8)
        meta=data[m["CAT_META_OFFSET"]:]
        self.assertEqual(meta[:6],b"\0\0\0\x01\x02\x03")
        pos=m["CAT_SPRITES_OFFSET"]
        self.assertEqual(struct.unpack_from("<I6H",meta,pos),(0,0,0,0,1,1,0))
        self.assertEqual(struct.unpack_from("<I6H",meta,pos+16),(5,1,2,3,4,5,0))
        self.assertEqual(struct.unpack_from("<3H5Bx",meta,m["CAT_KEYS_OFFSET"]),(53,1,2,1,2,1,0,1))
        self.assertEqual(struct.unpack_from("<H2B",meta,m["CAT_GLYPHS_OFFSET"]),(40,0,1))
        self.assertEqual(m["CAT_ASSET_CRC"],binascii.crc32(data))
        self.assertTrue(all(m[k]%4==0 for k in ("CAT_META_OFFSET","CAT_META_BYTES","CAT_SPRITES_OFFSET","CAT_KEYS_OFFSET","CAT_GLYPHS_OFFSET")))
        self.assertIn(b"#define CAT_CLIP_TABLE 1u",h)
        self.assertNotIn(b"embedded_stream",h)
        self.assertNotIn(b"sprite_palette",h)
    def test_invalid_crc_or_sprite_offset(self):
        original,header=fixture()
        with self.assertRaises(ValueError):relocate(b"ZBCD",header)
        with self.assertRaises(ValueError):
            relocate(original,header.replace(b"2147483649",b"2147483651"))
    def test_exact_hash_guard_and_marker_reject(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory);(d/"x").write_bytes(b"abc")
            spec=(3,hashlib.sha256(b"abc").hexdigest())
            self.assertEqual(_checked(d,"x",spec),b"abc")
            with self.assertRaises(ValueError):_checked(d,"x",(3,"0"*64))
            with self.assertRaises(ValueError):verify_marker(d/"x")

    def test_output_collision_is_non_destructive(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);src=root/"source";src.mkdir()
            sentinel=src/"CAT.BIN";sentinel.write_bytes(b"original")
            with self.assertRaises(FileExistsError):checked_output_directory(src,(src,))
            with self.assertRaises(ValueError):checked_output_directory(src/"new",(src,))
            with self.assertRaises(FileExistsError):write_bundle(src,{"CAT.BIN":b"bad"})
            self.assertEqual(sentinel.read_bytes(),b"original")
            output=checked_output_directory(root/"fresh",(src,))
            write_bundle(output,{"CAT.BIN":b"one","asset-manifest.json":b"done"})
            self.assertEqual((output/"CAT.BIN").read_bytes(),b"one")
            with self.assertRaises(FileExistsError):write_bundle(output,{"CAT.BIN":b"two"})
            self.assertEqual((output/"CAT.BIN").read_bytes(),b"one")

    def test_stage_failure_cleans_only_owned_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);out=root/"fresh"
            real_link=os.link;calls=[]
            def fail_second(source,target):
                calls.append(target)
                if len(calls)==2:raise OSError("synthetic link failure")
                return real_link(source,target)
            with patch("import_original_cat.os.link",side_effect=fail_second):
                with self.assertRaises(OSError):
                    write_bundle(out,{"CAT.BIN":b"a","cat_external.h":b"b","asset-manifest.json":b"c"})
            self.assertFalse(out.exists())

if __name__=="__main__":unittest.main()
