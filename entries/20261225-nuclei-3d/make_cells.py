#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""細胞本體（細胞核＋核外到細胞膜）的外形 → cells.json，給 demo.html 疊在細胞核上畫。

細胞膜的工作定義（2026-12-27，標註者決定）：核膜外第一條暗線，尚未證實；見 ~/work/segmentation/fly/reports/核膜外暗線是否為細胞邊界.md。
  <cells dir>/cells_binned.tif  編號＝細胞核的編號；info.json 的 locked_cells＝人工確認過的細胞，其餘是程式切的
用法：/home/wanju/work/segmentation/fly/.venv/bin/python make_cells.py <cells dir（相對 ~/work/segmentation/fly）> <其餘細胞的來源名稱>
每一輪細胞訓練（cells_round.py）之後重跑，再 build.py、publish.sh。約 20 秒。
"""
import json, os, sys
import numpy as np, tifffile, fast_simplification
from scipy import ndimage as ndi
from skimage.measure import marching_cubes

HERE = os.path.dirname(os.path.abspath(__file__)); SEG = os.path.expanduser("~/work/segmentation/fly"); os.chdir(SEG)
XY_UM, Z_UM = 0.346, 0.3525; VOX = XY_UM * XY_UM * Z_UM; FACES = 2500
d = sys.argv[1]; info = json.load(open(os.path.join(d, "info.json"))); locked = set(info.get("locked_cells", []))
lab = tifffile.imread(os.path.join(d, "cells_binned.tif")).astype(np.int32); nuc = tifffile.imread(os.path.join(info["nuclei"], "labels_binned.tif")).astype(np.int32)


def mesh(m):
    sl = ndi.find_objects(m.astype(np.uint8))[0]; p = np.pad(m[sl], 3).astype(np.float32)
    v, f, _, _ = marching_cubes(ndi.gaussian_filter(p, 1.0), 0.5, spacing=(Z_UM, XY_UM, XY_UM))
    if len(f) > FACES: v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_count=FACES)
    v = v + (np.array([s.start for s in sl]) - 3) * np.array([Z_UM, XY_UM, XY_UM])
    return {"v": np.round(v[:, ::-1].astype(float).ravel(), 1).tolist(), "f": np.asarray(f, dtype=int).ravel().tolist()}, sl


cells = {}
for c in np.unique(lab)[1:]:
    m = lab == c; nv = int((nuc == c).sum()); cv = int(m.sum())
    if cv <= nv * 1.02: continue                                   # 沒有切出核外的部分
    ms, sl = mesh(m)
    cells[int(c)] = {"confirmed": int(c) in locked, "vol": round(cv * VOX), "cyto": round((cv - nv) * VOX), "z0": round(sl[0].start * Z_UM, 1), "z1": round(sl[0].stop * Z_UM, 1), "mesh": ms}
    print(c, "確認" if int(c) in locked else "程式切的", cells[int(c)]["vol"], cells[int(c)]["cyto"])
out = {"source": sys.argv[2] if len(sys.argv) > 2 else "", "dir": d, "cells": cells}
p = os.path.join(HERE, "cells.json"); json.dump(out, open(p, "w"), ensure_ascii=False, separators=(",", ":")); print(p, round(os.path.getsize(p) / 1e6, 2), "MB")
