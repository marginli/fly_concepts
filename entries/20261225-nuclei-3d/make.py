#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""條目：共軛焦影像裡的細胞核 3D。全部畫在一起＋每顆一個畫面；人工確認過的核另外畫出訓練前、訓練後模型切的樣子。

資料在 ~/work/segmentation/fly（不是連接體資料）。每修完一顆核就重新訓練一輪（nuclei_round.py）：
  fix_tool/init.json           目前這一輪：base（標記資料夾）、locked（確認過的顆數）、round、boundary（模型的邊界圖）、sv（小塊）
  <base>/labels_binned.tif     0＝不是核，1..locked＝人工確認的核，其餘＝模型切的
  segmentation_nuclei/         第 0 輪（還沒有任何人工修正、沒有訓練）
  rounds/rNN_init_before.json  第 NN 輪開始前網頁用的 base＝使用者修那顆核時看到的提案
每顆確認過的核畫四種外形：人工確認的、第 0 輪、確認當時模型的提案、最新模型不貼回人工結果時自己切的
（最後一種模型已經看過這顆的答案，不是公平的測驗）。對應的那一顆＝落在人工範圍內體素最多的編號。

用法（在任何地方）：/home/wanju/work/segmentation/fly/.venv/bin/python make.py   約 3 分鐘（多切一次整疊）
每多確認一顆核、跑完新一輪後重跑，再 build.py、publish.sh。最後會接著跑 slices.py（每顆核的切面圖）。
"""
import colorsys, json, os, sys
import numpy as np
import tifffile
import fast_simplification
from scipy import ndimage as ndi
from skimage.measure import marching_cubes

HERE = os.path.dirname(os.path.abspath(__file__))
SEG = os.path.expanduser("~/work/segmentation/fly")
os.chdir(SEG); sys.path.insert(0, SEG)
XY_UM, Z_UM = 0.346, 0.3525          # 分割用的格子（原始影像 XY 每 6 格合成 1 格）
VOX = XY_UM * XY_UM * Z_UM
FACES = 2500

info = json.load(open("fix_tool/init.json"))
locked, rnd = int(info["locked"]), int(info["round"])
read = lambda d: tifffile.imread(os.path.join(d, "labels_binned.tif")).astype(np.int32)
lab = read(info["base"]); r0 = read("segmentation_nuclei")
nz, ny, nx = lab.shape

free_path = f"rounds/r{rnd:02d}_free.npy"                       # 最新模型自己切、不貼回人工確認的核
if os.path.exists(free_path):
    free = np.load(free_path).astype(np.int32)
else:
    import nuclei_round as NR
    NR.SV = info["sv"]
    free = NR.propose(np.zeros_like(lab), 0, np.load(info["boundary"]).astype(np.float32)); np.save(free_path, free.astype(np.uint16))


def colour(c):
    """和修正網頁同一套顏色（依編號取色相）。"""
    h = (c * 0.61803398875) % 1; s = 0.55 + 0.4 * ((c * 0.3819) % 1)
    r, g, b = colorsys.hsv_to_rgb(h, s, 1.0)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def mesh(vol, c):
    sl = ndi.find_objects((vol == c).astype(np.uint8))[0]
    m = np.pad(vol[sl] == c, 3).astype(np.float32)             # 補邊：碰到影像邊界的核會被切平、封口
    v, f, _, _ = marching_cubes(ndi.gaussian_filter(m, 1.0), 0.5, spacing=(Z_UM, XY_UM, XY_UM))
    if len(f) > FACES:
        v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_count=FACES)
    v = v + (np.array([s.start for s in sl]) - 3) * np.array([Z_UM, XY_UM, XY_UM])
    return {"v": np.round(v[:, ::-1].astype(float).ravel(), 1).tolist(), "f": np.asarray(f, dtype=int).ravel().tolist()}


def describe(vol, c):
    sl = ndi.find_objects((vol == c).astype(np.uint8))[0]
    cut = [n for n, hit in (("頂端", sl[0].start == 0), ("底端", sl[0].stop == nz),
                            ("側邊", sl[1].start == 0 or sl[2].start == 0 or sl[1].stop == ny or sl[2].stop == nx)) if hit]
    return {"vol": round(int((vol == c).sum()) * VOX), "z0": round(sl[0].start * Z_UM, 1), "z1": round(sl[0].stop * Z_UM, 1), "cut": cut}


shapes = {}                                                    # 共用外形：同一顆舊版的核可能對到好幾顆
def other(key, vol, f):
    """vol 裡和 f（一顆核的範圍）重疊最多的那一顆 → 外形索引與重疊率；沒有對應就是 None。"""
    inside = vol[f]; inside = inside[inside > 0]
    if not inside.size:
        return None
    c = int(np.bincount(inside).argmax()); p = vol == c; k = f"{key}_{c}"
    if k not in shapes:
        shapes[k] = mesh(vol, c)
    return {"shape": k, "iou": round(float((p & f).sum() / (p | f).sum()), 3), **describe(vol, c),
            "added": round(int((f & ~p).sum()) * VOX), "removed": round(int((p & ~f).sum()) * VOX)}


pores_path = f"rounds/r{rnd:02d}_pores3d.json"                 # 高信心核孔（~/work/segmentation/fly/pores_3d.py；base 不同就重算）
if not (os.path.exists(pores_path) and json.load(open(pores_path))["base"] == info["base"]):
    import subprocess
    subprocess.run([sys.executable, "pores_3d.py", pores_path], check=True)
PORES = json.load(open(pores_path))["pores"]
LIFT = 0.8                                                     # 畫的時候把點從核的中心軸往外推 0.8 µm，免得一半埋在外形裡


def pores(c, f):
    P = np.array(PORES.get(str(c), []), dtype=float).reshape(-1, 4)
    if not len(P):
        return None
    zz, yy, xx = np.nonzero(f); cx, cy = xx.mean() * XY_UM, yy.mean() * XY_UM
    d = P[:, :2] - [cx, cy]; P[:, :2] += LIFT * d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
    return np.round(P[:, :3], 1).ravel().tolist()


nuclei = []
for c in range(1, int(lab.max()) + 1):
    f = lab == c
    if not f.any():
        continue
    n = {"id": c, "confirmed": c <= locked, "color": colour(c), **describe(lab, c), "mesh": mesh(lab, c), "r0": other("r0", r0, f)}
    if c <= locked:
        before = json.load(open(f"rounds/r{c:02d}_init_before.json"))["base"]      # 第 c 輪確認的就是核 c
        n["prop"] = other(f"p{c}", read(before), f); n["prop"]["round"] = c - 1
        n["after"] = other("free", free, f)
        n["pores"] = pores(c, f)
    nuclei.append(n)
    print(c, "確認" if c <= locked else "未確認", n["vol"], "r0", n["r0"] and n["r0"]["iou"], "提案", n.get("prop", {}).get("iou"), "訓練後", n.get("after", {}) and n.get("after", {}).get("iou"), flush=True)

out = {"round": rnd, "locked": locked, "size": [round(nx * XY_UM, 1), round(ny * XY_UM, 1), round(nz * Z_UM, 1)], "nuclei": nuclei, "shapes": shapes}
p = os.path.join(HERE, "data.json")
json.dump(out, open(p, "w"), ensure_ascii=False, separators=(",", ":"))
for old in ("scene.json", "nuclei.json"):
    if os.path.exists(os.path.join(HERE, old)): os.remove(os.path.join(HERE, old))
print(f"第 {rnd} 輪：確認 {locked} 顆、未確認 {len(nuclei) - locked} 顆；寫出 {p}（{os.path.getsize(p) / 1e6:.2f} MB）")

import subprocess
subprocess.run([sys.executable, os.path.join(HERE, "slices.py")], check=True)
