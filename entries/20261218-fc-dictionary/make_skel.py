#!/usr/bin/env python3
"""產生網頁疊圖用的骨架小檔（make.py 之後執行）。

讀：
  FlyCircuit SWC（JRC2018U µm）  ~/fly_data/flycircuit_jrc2018u/<fc>.swc
  自動骨架（76 個）               ~/fly_data/dict_work/warp_swc/<fc>.swc
  MaleCNS SWC（JRC2018U µm）     ~/fly_data/male_cns/skeletons_jrc2018u/<bodyId>.swc
  腦區標籤體積（JRC2018U）        ~/fly_data/dict_work/neuropil_jrc2018u/leaf_label.npy
寫：
  skel/fc_<k>.bin＋fc_<k>.json、skel/em_<k>.bin＋em_<k>.json（各 SHARDS 個分片；
      .json 是索引 {id: [位移, 長度]}，.bin 是資料）
  skel/brain.json（腦表面抽點，當參考輪廓）

資料格式（varint，見 packlib.py）：折線數；每條折線：點數，再來每點 x、y、z
  （0.5 µm 整數；第一點絕對座標，之後是和前一點的差，zigzag 編碼）。
抽點：先剪掉短於 5 µm 的末端小枝，再保留根、分叉點、末端，其餘沿路每 3 µm 留一點。
MaleCNS 只留腦的部分（y ≤ 280、z ≤ 175，和 NBLAST 用的範圍相同）。
FlyCircuit 不鏡像；字典 mirrored=1 的列由網頁把 x 換成 627.38 − x。

用法：/home/wanju/work/fly_dictionary/.venv/bin/python make_skel.py
"""
import json, os, zlib, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from packlib import SHARDS, shard_of, enc_lines, write_shards

H = os.path.expanduser("~")
FCD = f"{H}/fly_data/flycircuit_jrc2018u"
AUTOD = f"{H}/fly_data/dict_work/warp_swc"
EMD = f"{H}/fly_data/male_cns/skeletons_jrc2018u"
LABEL = f"{H}/fly_data/dict_work/neuropil_jrc2018u/leaf_label.npy"
DICT = f"{H}/work/fly_dictionary/results/dict_flycircuit_malecns.csv"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skel")
STEP = 3.0          # µm
Q = 2               # 1 單位 = 0.5 µm
TWIG = 5.0          # µm：短於此的末端小枝剪掉（影像描出的骨架有很多小刺）
YMAX, ZMAX = 280.0, 175.0


def read_swc(path):
    d = pd.read_csv(path, sep=r"\s+", comment="#", header=None, usecols=[0, 2, 3, 4, 6],
                    names=["id", "x", "y", "z", "p"]).dropna()
    return d["id"].to_numpy(np.int64), d[["x", "y", "z"]].to_numpy(float), d["p"].to_numpy(np.int64)


def polylines(path, cut):
    ids, xyz, par = read_swc(path)
    if cut:
        ok = (xyz[:, 1] <= YMAX) & (xyz[:, 2] <= ZMAX)
        ids, xyz, par = ids[ok], xyz[ok], par[ok]
    if len(ids) == 0:
        return []
    pos = {int(i): k for k, i in enumerate(ids)}
    pk = np.array([pos.get(int(p), -1) for p in par])
    kids = [[] for _ in ids]
    for k, p in enumerate(pk):
        if p >= 0:
            kids[p].append(k)
    # 剪末端小枝：從每個末端往上走到分叉點，長度 < TWIG 就整段拿掉（只剪一輪）
    alive = np.ones(len(ids), bool)
    for leaf in [k for k in range(len(ids)) if not kids[k]]:
        path, L, k = [leaf], 0.0, leaf
        while pk[k] >= 0 and len(kids[pk[k]]) == 1:
            L += float(np.linalg.norm(xyz[k] - xyz[pk[k]])); k = pk[k]; path.append(k)
        if pk[k] >= 0 and len(kids[pk[k]]) > 1:
            L += float(np.linalg.norm(xyz[k] - xyz[pk[k]]))
            if L < TWIG:
                alive[path] = False
    kids = [[c for c in kids[k] if alive[c]] for k in range(len(ids))]
    out = []
    stack = [(None, r) for r in np.flatnonzero((pk < 0) & alive)]
    while stack:
        start, k = stack.pop()
        line = [start] if start is not None else []
        line.append(k)
        acc = 0.0
        while len(kids[k]) == 1:
            n = kids[k][0]
            acc += float(np.linalg.norm(xyz[n] - xyz[k]))
            k = n
            if len(kids[k]) != 1:
                break
            if acc >= STEP:
                line.append(k); acc = 0.0
        if line[-1] != k:
            line.append(k)
        for c in kids[k]:
            stack.append((k, c))
        if len(line) >= 2:
            q = np.rint(xyz[line] * Q).astype(np.int64)
            d = np.vstack([q[:1], np.diff(q, axis=0)])
            out.append(d.ravel().tolist())
    return out


def job(args):
    kind, key, path, cut = args
    try:
        return kind, key, polylines(path, cut), None
    except Exception as e:  # 記下失敗，不默默略過
        return kind, key, None, f"{path}: {e}"


def brain_points():
    a = np.load(LABEL, mmap_mode="r")
    m = np.asarray(a) > 0
    inner = m.copy()
    for ax in range(3):
        inner &= np.roll(m, 1, ax) & np.roll(m, -1, ax)
    surf = np.argwhere(m & ~inner) * np.array([0.5189, 0.5189, 1.0])
    g = np.floor(surf / 7.0).astype(int)          # 每 7 µm 格留一點
    _, first = np.unique(g, axis=0, return_index=True)
    p = np.rint(surf[first] * Q).astype(int)
    return p.ravel().tolist()


def main():
    D = pd.read_csv(DICT, low_memory=False, usecols=["fc", "source", "best_bodyId", "second_bodyId", "best_bodyId_orig"])
    tasks = []
    for fc, src in zip(D.fc, D.source):
        path = f"{AUTOD}/{fc}.swc" if str(src) != "SWC" else f"{FCD}/{fc}.swc"
        tasks.append(("fc", fc, path, False))
    rep = json.load(open(os.path.join(os.path.dirname(OUT), "data.json")))["rep"]
    bodies = {int(b) for b in rep if b is not None}
    for c in ["best_bodyId", "second_bodyId", "best_bodyId_orig"]:
        bodies |= set(D[c].dropna().astype(np.int64).tolist())
    for b in sorted(bodies):
        tasks.append(("em", b, f"{EMD}/{b}.swc", True))
    n = len(tasks)
    print(f"共 {n} 個骨架（FlyCircuit {len(D)}、MaleCNS {len(bodies)}）", flush=True)
    os.makedirs(OUT, exist_ok=True)
    store = {"fc": [dict() for _ in range(SHARDS)], "em": [dict() for _ in range(SHARDS)]}
    fails = []
    with ProcessPoolExecutor(max_workers=90) as ex:
        for i, (kind, key, pl, err) in enumerate(ex.map(job, tasks, chunksize=64), 1):
            if err:
                fails.append(err)
            else:
                store[kind][shard_of(key)][str(key)] = pl
            if i % 5000 == 0 or i == n:
                print(f"第 {i}/{n} 個", flush=True)
    for fn in os.listdir(OUT):
        if fn.startswith(("fc_", "em_")):
            os.remove(f"{OUT}/{fn}")
    total = 0
    for kind in store:
        total += write_shards(OUT, kind, [{k: enc_lines(v) for k, v in d.items()} for d in store[kind]])
    with open(f"{OUT}/brain.json", "w") as f:
        json.dump(brain_points(), f, separators=(",", ":"))
    print(f"寫出 {OUT}：{total / 1e6:.1f} MB；失敗 {len(fails)} 個", flush=True)
    for e in fails[:20]:
        print("  失敗", e)
    if fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
