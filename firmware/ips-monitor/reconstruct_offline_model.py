"""Reconstruct the same offline model from an already-verified private delta.
No transport, no HID, no update API. Never send the generated file to a device.
Only use the private output directory outside any repository.
"""
import argparse
import base64
import hashlib
import json
import zlib
from pathlib import Path

STOCK_SHA = "32defab7902e57eb972a577fc6cbf3a7e57bc772d59b99f11038370412b77f41"
MODEL_SHA = "ec36c31f55892075c8ac483ddc5f674c6197ed2742d47a5632c12f7b21f38f45"
EXPECTED_HOOKS = {494102, 357816, 485182, 485216, 485220, 356994}
APP_SIZE = 507904
MODEL_SIZE = 540672

def digest(data):
    return hashlib.sha256(data).hexdigest()

def reconstruct(stock, delta):
    if len(stock) != 502925 or digest(stock) != STOCK_SHA:
        raise ValueError("Wrong stock version")
    if delta["stock"] != STOCK_SHA or delta["image"] != MODEL_SHA:
        raise ValueError("Wrong delta provenance")
    hooks = delta["hooks"]
    if len(hooks) != 6 or {offset for offset, _ in hooks} != EXPECTED_HOOKS:
        raise ValueError("Wrong hook geometry")
    if delta["extension_offset"] != APP_SIZE or delta["extension_size"] != MODEL_SIZE - APP_SIZE:
        raise ValueError("Wrong extension geometry")
    data = bytearray(stock)
    for offset, encoded in hooks:
        replacement = bytes.fromhex(encoded)
        if len(replacement) != 4:
            raise ValueError("Wrong hook length")
        data[offset:offset+4] = replacement
    data.extend(b"\xff" * (APP_SIZE - len(data)))
    extension = zlib.decompress(base64.b64decode(delta["extension_zlib_base64"], validate=True))
    if len(extension) != MODEL_SIZE - APP_SIZE:
        raise ValueError("Wrong extension length")
    data.extend(extension)
    result = bytes(data)
    if len(result) != MODEL_SIZE or digest(result) != MODEL_SHA:
        raise ValueError("Final model mismatch")
    return result

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stock", required=True, type=Path)
    p.add_argument("--delta", required=True, type=Path)
    p.add_argument("--out-dir", required=True, type=Path)
    args = p.parse_args()
    out = args.out_dir.resolve()
    if any((p / ".git").exists() for p in [out, *out.parents]):
        raise ValueError("Refusing repository-local binary output")
    data = reconstruct(args.stock.read_bytes(), json.loads(args.delta.read_text(encoding="utf8")))
    target = out / "offline-model.NOT-FLASH.img"
    if target.exists() and target.read_bytes() != data:
        raise FileExistsError("Different existing model; refusing overwrite")
    out.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        target.write_bytes(data)
    print(json.dumps({"model_sha256": digest(data), "bytes": len(data), "physical_device_accessed": False}))
