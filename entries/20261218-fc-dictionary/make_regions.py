#!/usr/bin/env python3
"""每個骨架的分支落在哪些腦區（make_skel.py 之後、make.py 之前執行）。

讀：
  骨架 SWC（同 make_skel.py：FlyCircuit、自動骨架、MaleCNS；MaleCNS 只算腦的部分）
  腦區標籤 ~/fly_data/dict_work/neuropil_jrc2018u/leaf_label.npy（VFB 上 MaleCNS 的 337 個 ROI，
    JRC2018U 版；每個體素標成包含它的最小 ROI；體素 0.5189 × 0.5189 × 1 µm）與 leaf_names.txt
寫：regions.json {"names": [...], "fc": {名稱: [[區號, %], ...]}, "em": {bodyId: [...]}}

算法：骨架每一段（節點到父節點）取中點查腦區，用段長加總；% 的分母是全部分支長度
  （區號 0 ＝ 不在任何 ROI 裡）。由大到小列，到累計 ≥ 90% 或 5 區為止，只列 ≥ 3% 的區。

用法：/home/wanju/work/fly_dictionary/.venv/bin/python make_regions.py
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import make_skel as MS

H = os.path.expanduser("~")
NP = f"{H}/fly_data/dict_work/neuropil_jrc2018u"
VOX = np.array([0.5189, 0.5189, 1.0])
HERE = os.path.dirname(os.path.abspath(__file__))
_LAB = None


def lab():
    global _LAB
    if _LAB is None:
        _LAB = np.load(f"{NP}/leaf_label.npy", mmap_mode="r")
    return _LAB


def profile(args):
    kind, key, path, cut = args
    try:
        ids, xyz, par = MS.read_swc(path)
        if cut:
            ok = (xyz[:, 1] <= MS.YMAX) & (xyz[:, 2] <= MS.ZMAX)
            ids, xyz, par = ids[ok], xyz[ok], par[ok]
        pos = pd.Series(np.arange(len(ids)), index=ids)
        pk = pos.reindex(par).to_numpy()
        m = ~np.isnan(pk)
        a, b = xyz[m], xyz[pk[m].astype(int)]
        L = np.linalg.norm(a - b, axis=1)
        mid = (a + b) / 2
        v = np.floor(mid / VOX).astype(int)
        A = lab()
        inb = np.all((v >= 0) & (v < np.array(A.shape)), axis=1)
        r = np.zeros(len(v), int)
        r[inb] = A[v[inb, 0], v[inb, 1], v[inb, 2]]
        tot = L.sum()
        if tot <= 0:
            return kind, key, []
        s = np.bincount(r, weights=L) / tot * 100
        out, acc = [], 0.0
        for i in np.argsort(-s):
            if s[i] < 3 or len(out) >= 5 or acc >= 90:
                break
            out.append([int(i), round(float(s[i]))]); acc += s[i]
        return kind, key, out
    except Exception as e:
        return kind, key, f"錯誤：{e}"


def main():
    D = pd.read_csv(MS.DICT, low_memory=False, usecols=["fc", "source", "best_bodyId", "second_bodyId", "best_bodyId_orig"])
    tasks = [("fc", fc, f"{MS.AUTOD}/{fc}.swc" if str(src) != "SWC" else f"{MS.FCD}/{fc}.swc", False) for fc, src in zip(D.fc, D.source)]
    rep = json.load(open(f"{HERE}/core.json"))["rep"]
    bodies = {int(b) for b in rep if b is not None}
    for c in ["best_bodyId", "second_bodyId", "best_bodyId_orig"]:
        bodies |= set(D[c].dropna().astype(np.int64).tolist())
    tasks += [("em", b, f"{MS.EMD}/{b}.swc", True) for b in sorted(bodies)]
    n = len(tasks)
    print(f"共 {n} 個骨架", flush=True)
    res = {"fc": {}, "em": {}}
    fails = []
    with ProcessPoolExecutor(max_workers=90) as ex:
        for i, (kind, key, out) in enumerate(ex.map(profile, tasks, chunksize=64), 1):
            if isinstance(out, str):
                fails.append(f"{key} {out}")
            else:
                res[kind][str(key)] = out
            if i % 5000 == 0 or i == n:
                print(f"第 {i}/{n} 個", flush=True)
    names = open(f"{NP}/leaf_names.txt").read().split("\n")
    names[0] = "（不在任何腦區）"
    # 名稱改成較好讀的寫法：ME_L_layer_02 → ME(L) 第 2 層；只標到大區的體素註明「沒有更細的區」
    import re
    def nice(n):
        m = re.fullmatch(r"(ME|LO|LOP)_([LR])_layer_0?(\d+)", n)
        if m:
            return f"{m[1]}({m[2]}) 第 {m[3]} 層"
        return {"CentralBrain": "中央腦（沒有更細的區）", "Optic(L)": "視葉(L)（沒有更細的區）", "Optic(R)": "視葉(R)（沒有更細的區）"}.get(n, n)
    names = [nice(n) for n in names]
    with open(f"{HERE}/regions.json", "w") as f:
        json.dump({"names": names, **res}, f, separators=(",", ":"))
    print(f"寫出 regions.json：{os.path.getsize(f'{HERE}/regions.json') / 1e6:.1f} MB；失敗 {len(fails)} 個", flush=True)
    for e in fails[:20]:
        print("  失敗", e)


if __name__ == "__main__":
    main()
