"""骨架與點雲的壓縮格式（make_skel.py、make_vol.py 共用；demo.html 的 readVarints 解碼）。
無號 varint：每位元組低 7 位是資料，最高位 1 表示還有下一個位元組。
有號數先 zigzag：0,-1,1,-2… → 0,1,2,3…"""
import json
import os
import zlib

SHARDS = 256


def shard_of(key):
    return zlib.crc32(str(key).encode()) % SHARDS


def varints(vals):
    out = bytearray()
    for v in vals:
        v = int(v)
        while v >= 0x80:
            out.append((v & 0x7F) | 0x80); v >>= 7
        out.append(v)
    return out


def zz(v):
    return (v << 1) if v >= 0 else ((-v << 1) - 1)


def enc_lines(lines):
    """lines：每條是 [x0,y0,z0,dx,dy,dz,...]（整數）。"""
    vals = [len(lines)]
    for a in lines:
        vals.append(len(a) // 3)
        vals.extend(zz(x) for x in a)
    return bytes(varints(vals))


def write_shards(out_dir, kind, shards):
    """shards：SHARDS 個 {id: bytes}；寫 <kind>_<k>.bin 與索引 <kind>_<k>.json。回傳總位元組。"""
    total = 0
    for s, d in enumerate(shards):
        idx, buf = {}, bytearray()
        for k, b in d.items():
            idx[k] = [len(buf), len(b)] if not isinstance(b, tuple) else [len(buf), len(b[0])] + list(b[1:])
            buf += b if not isinstance(b, tuple) else b[0]
        with open(f"{out_dir}/{kind}_{s}.bin", "wb") as f:
            f.write(buf)
        with open(f"{out_dir}/{kind}_{s}.json", "w") as f:
            json.dump(idx, f, separators=(",", ":"))
        total += len(buf) + os.path.getsize(f"{out_dir}/{kind}_{s}.json")
    return total
