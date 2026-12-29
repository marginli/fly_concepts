#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""粒線體和核仁的外形 → organelles.json，給 demo.html 疊在細胞核上畫（2026-12-28）。

資料在 ~/work/segmentation/fly：
  粒線體  <mito label tif>（mito_exmseg_full.py 的輸出，原始解析度；>0＝粒線體），細胞核內的一律去掉（標註者的規則）。
          依所在的細胞（cells_binned.tif 的編號）分組，一組一個外形；不在任何細胞裡的另成一組。
          另外一組：標註者在細胞 1 判定為「是」的亮塊（mito/ft/label.npy 的 1、2）。
  核仁    nucleolus/cand.tif＋mine.json：看圖留下、標註者同意的；<prob npy>：我們自己的 3D U-Net 的機率圖（>127＝核仁，只取核內）。
          過濾（2026-12-30，只用在模型找的）：離任何一顆核的表面不到 <near µm> 的部分去掉（標註者的規則：貼著核膜的算核孔），
          去掉之後不到 <min µm³> 的碎塊也去掉。兩個數字不給＝1.2、3；給 0＝不濾。
用法：/home/wanju/work/segmentation/fly/.venv/bin/python make_organelles.py <mito label tif> <mito 模型名稱> <nucleolus prob npy> <cells dir> [near µm] [min µm³]
"""
import json, os, sys
import numpy as np, tifffile, fast_simplification
from scipy import ndimage as ndi
from skimage.measure import marching_cubes

HERE = os.path.dirname(os.path.abspath(__file__)); SEG = os.path.expanduser("~/work/segmentation/fly"); os.chdir(SEG)
XY_UM, Z_UM = 0.346, 0.3525; VOX = XY_UM * XY_UM * Z_UM
mito_f, mito_name, prob_f, cdir = sys.argv[1:5]
cinfo = json.load(open(os.path.join(cdir, "info.json"))); cel = tifffile.imread(os.path.join(cdir, "cells_binned.tif")).astype(np.int32)
nuc = tifffile.imread(os.path.join(cinfo["nuclei"], "labels_binned.tif")).astype(np.int32); Z, H, W = nuc.shape


def binned(a):
    """原始解析度的 0/1 → 分割用的格子（XY 每 6 格合 1 格，過半才算）。"""
    a = a[:, :H * 6, :W * 6]; return a.reshape(a.shape[0], H, 6, W, 6).mean((2, 4)) >= 0.5


def mesh(m, faces, sigma=0.7):
    sl = ndi.find_objects(m.astype(np.uint8))[0]; p = np.pad(m[sl], 3).astype(np.float32)
    v, f, _, _ = marching_cubes(ndi.gaussian_filter(p, sigma), 0.5, spacing=(Z_UM, XY_UM, XY_UM))
    if len(f) > faces: v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_count=faces)
    v = v + (np.array([s.start for s in sl]) - 3) * np.array([Z_UM, XY_UM, XY_UM])
    return {"v": np.round(v[:, ::-1].astype(float).ravel(), 1).tolist(), "f": np.asarray(f, dtype=int).ravel().tolist()}


def mesh_parts(m, faces, minvox=20, lab=None):
    """每個相連的一塊各做一個外形再接起來；parts＝各塊的頂點數（demo.html 依它一塊一色）。小於 minvox 格的不畫。"""
    if lab is None: lab, n = ndi.label(m)                      # lab 有給＝照給的編號分塊（例如標註者判定的每一塊），不看相不相連
    sz = np.bincount(lab.ravel()); V, F, parts, off = [], [], [], 0; tot = sz[1:][sz[1:] >= minvox].sum()
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        if sl is None or sz[i] < minvox: continue
        p = np.pad(lab[sl] == i, 3).astype(np.float32); g = ndi.gaussian_filter(p, 0.7)
        if g.max() <= 0.5: continue
        v, f, _, _ = marching_cubes(g, 0.5, spacing=(Z_UM, XY_UM, XY_UM)); want = max(int(faces * sz[i] / tot), 80)
        if len(f) > want: v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_count=want)
        v = v + (np.array([s.start for s in sl]) - 3) * np.array([Z_UM, XY_UM, XY_UM])
        V.append(v[:, ::-1]); F.append(np.asarray(f) + off); parts.append(len(v)); off += len(v)
    return {"v": np.round(np.concatenate(V).astype(float).ravel(), 1).tolist(), "f": np.concatenate(F).astype(int).ravel().tolist(), "parts": parts}


def count(m, minvox=20):
    lab, n = ndi.label(m); return int((np.bincount(lab.ravel())[1:] >= minvox).sum())


out = {"mito_model": mito_name, "mito": {}, "nucleolus": {}}
# 粒線體
NEAR = float(sys.argv[5]) if len(sys.argv) > 5 else 1.2; MINV = float(sys.argv[6]) if len(sys.argv) > 6 else 3.0
M = binned(tifffile.imread(mito_f) > 0) & (nuc == 0); v0 = int(M.sum())
if NEAR > 0: M &= ndi.distance_transform_edt(nuc == 0, sampling=(Z_UM, XY_UM, XY_UM)) >= NEAR
v1 = int(M.sum())
if MINV > 0:
    lab, n = ndi.label(M); sz = np.bincount(lab.ravel()); sz[0] = 0; M = (sz * VOX >= MINV)[lab]; print("碎塊", int((sz[1:] * VOX < MINV).sum()), "個去掉，留", int((sz[1:] * VOX >= MINV).sum()), "塊")
out["mito_filter"] = {"near_um": NEAR, "min_um3": MINV, "vol_before": round(v0 * VOX), "vol_near_removed": round((v0 - v1) * VOX), "vol_small_removed": round((v1 - int(M.sum())) * VOX), "vol_after": round(int(M.sum()) * VOX)}; print(out["mito_filter"], flush=True)
for c in [int(c) for c in np.unique(cel)[1:]] + [0]:
    m = M & (cel == c)
    if m.sum() < 200: continue
    out["mito"][c] = {"vol": round(int(m.sum()) * VOX), "mesh": mesh_parts(m, 14000 if c else 40000)}; out["mito"][c]["n"] = len(out["mito"][c]["mesh"]["parts"])
    print("粒線體", "細胞 %d" % c if c else "不在任何細胞裡", out["mito"][c]["vol"], "µm³", out["mito"][c]["n"], "塊", flush=True)
L = np.load("mito/ft/label.npy"); I = json.load(open("mito/ft/label.json")); full = np.zeros((Z, H * 6, W * 6), bool)
C1 = np.load("mito/byeye/c1_cand.npy"); J = np.zeros((Z, H, W), np.int32)
for k in I["yes"]:
    full[:] = False; full[:, I["Y0"]:I["Y0"] + L.shape[1], I["X0"]:I["X0"] + L.shape[2]] = (C1 == k) & ((L == 1) | (L == 2)); J[binned(full)] = k
out["mito_judged"] = {"vol": round(int((J > 0).sum()) * VOX), "n": len(I["yes"]), "mesh": mesh_parts(J > 0, 14000, lab=J)}; print("標註者判定的", len(out["mito_judged"]["mesh"]["parts"]), "塊", flush=True)
# 核仁
cand = tifffile.imread("nucleolus/cand.tif"); meta = {o["id"]: o for o in json.load(open("nucleolus/cand.json"))["items"]}; mine = json.load(open("nucleolus/mine.json"))
P = (np.load(prob_f) > 127) & (nuc > 0)
for n in [int(n) for n in np.unique(nuc)[1:]]:
    e = {}
    for k, how in mine.items():
        if meta[int(k)]["nucleus"] == n:
            m = cand == int(k); e["eye"] = {"vol": round(int(m.sum()) * VOX), "pct": round(100 * float(m.sum() / (nuc == n).sum()), 1), "how": how, "mesh": mesh(m, 1500, 1.0)}
    m = P & (nuc == n)
    if m.sum() >= 50: e["model"] = {"vol": round(int(m.sum()) * VOX), "pct": round(100 * float(m.sum() / (nuc == n).sum()), 1), "n": count(m), "mesh": mesh(m, 2500, 0.8)}
    if e: out["nucleolus"][n] = e; print("核仁 核", n, {k: (v["vol"], v["pct"]) for k, v in e.items()}, flush=True)
p = os.path.join(HERE, "organelles.json"); json.dump(out, open(p, "w"), ensure_ascii=False, separators=(",", ":")); print(p, round(os.path.getsize(p) / 1e6, 2), "MB")
