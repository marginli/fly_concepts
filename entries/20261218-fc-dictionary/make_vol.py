#!/usr/bin/env python3
"""沒有骨架的 FlyCircuit 神經元：從未配準的 3D 影像抽成點雲，給網頁並排畫（make.py 之後執行）。

讀：~/work/fly_data/FlyCircuit_90K/*/<名稱>_seg001.am.gz（Amira 格式，單一通道，只有神經元本身）
寫：vol/vol_<k>.bin＋vol_<k>.json（SHARDS 個分片；索引 {名稱: [位移, 長度, 格寬 µm]}）

做法：
  1. 亮度 ≥ 非零體素亮度中位數的體素當成神經元。
  2. 依神經元自己的範圍切成格子（最長邊 G 格），每格有點就留一點。
     點數超過 MAXPTS 就把格子加粗（G 改小），直到不超過。
  3. 格子編號 i + G·j + G²·k 排序後存差值（varint，見 packlib.py）。
座標：影像原本的 x（右）、y（下）、z（深），未配準，和標準腦沒有對齊。

用法：/home/wanju/work/fly_dictionary/.venv/bin/python make_vol.py [只做前 n 個]
"""
import glob
import gzip
import os
import re
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from packlib import SHARDS, shard_of, varints, write_shards

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = "/home/wanju/work/fly_data/FlyCircuit_90K"
INV = os.path.expanduser("~/work/fly_dictionary/results/fc_inventory.parquet")
OUT = os.path.join(HERE, "vol")
GS = [128, 96, 72, 56, 44]
MAXPTS = 1500


def read_am(path):
    raw = gzip.open(path, "rb").read(); i = raw.index(b"# Data section follows"); head = raw[:i].decode("latin1")
    dims = [int(x) for x in re.search(r"define Lattice (\d+) (\d+) (\d+)", head).groups()]
    bb = [float(x) for x in re.search(r"BoundingBox ([^,\n]+)", head).group(1).split()]
    body = raw[i:]; j = body.index(b"@1\n") + 3; data = body[j:]
    if "HxZip" in head:
        data = zlib.decompressobj().decompress(data)
    dt = "<u2" if "ushort" in head else ("<f4" if "float" in head else "u1"); n = int(np.prod(dims))
    return np.frombuffer(data[: n * np.dtype(dt).itemsize], dtype=dt).reshape(dims[2], dims[1], dims[0]), bb


def one(name):
    try:
        f = glob.glob(f"{ROOT}/*/{name}_seg001.am.gz")
        if not f:
            return name, None, "沒有 3D 影像"
        v, bb = read_am(f[0])
        nz, ny, nx = v.shape
        nzv = v[v > 0]
        if len(nzv) == 0:
            return name, None, "影像全黑"
        z, y, x = np.nonzero(v >= np.median(nzv))
        sp = np.array([(bb[1] - bb[0]) / max(nx - 1, 1), (bb[3] - bb[2]) / max(ny - 1, 1), (bb[5] - bb[4]) / max(nz - 1, 1)])
        P = np.c_[x, y, z] * sp
        P -= P.min(0)
        ext = float(P.max()) or 1.0
        for G in GS:
            unit = ext / (G - 1)
            g = np.floor(P / unit).astype(np.int64)
            lin = np.unique(g[:, 0] + G * g[:, 1] + G * G * g[:, 2])   # 已排序
            if len(lin) <= MAXPTS or G == GS[-1]:
                break
        d = np.diff(np.r_[0, lin])
        return name, (bytes(varints([G, len(lin)] + d.tolist())), round(unit, 4)), None
    except Exception as e:
        return name, None, f"{e}"


def main():
    I = pd.read_parquet(INV)
    names = sorted(I[I.swc != 1].index)
    if len(sys.argv) > 1:
        names = names[: int(sys.argv[1])]
    n = len(names)
    print(f"共 {n} 個沒有骨架的神經元", flush=True)
    os.makedirs(OUT, exist_ok=True)
    store = [dict() for _ in range(SHARDS)]
    fails = []
    with ProcessPoolExecutor(max_workers=90) as ex:
        for i, (name, rec, err) in enumerate(ex.map(one, names, chunksize=16), 1):
            if err:
                fails.append(f"{name}: {err}")
            else:
                store[shard_of(name)][name] = rec
            if i % 2000 == 0 or i == n:
                print(f"第 {i}/{n} 個", flush=True)
    for fn in os.listdir(OUT):
        os.remove(f"{OUT}/{fn}")
    total = write_shards(OUT, "vol", store)
    print(f"寫出 {OUT}：{total / 1e6:.1f} MB；失敗 {len(fails)} 個", flush=True)
    with open(f"{OUT}/failed.txt", "w") as f:
        f.write("\n".join(fails))
    for e in fails[:20]:
        print("  失敗", e)


if __name__ == "__main__":
    main()
