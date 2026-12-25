#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""條目：共軛焦影像裡的細胞核 3D（人工確認的＋最新模型切出、還沒確認的）。

資料在 ~/work/segmentation/fly（不是連接體資料）：每修完一顆核就重新訓練一輪，最新一輪的結果在
fix_tool/init.json 的 base 指到的資料夾（labels_binned.tif：0＝不是核，1..locked＝使用者確認過的核，其餘＝模型切的）。
用法：/home/wanju/work/segmentation/fly/.venv/bin/python make.py   （需要 tifffile、scikit-image、fast-simplification）
每多確認一顆核、跑完新一輪後重跑一次，再 build.py、publish.sh。
"""
import colorsys, json, os, sys
import numpy as np
import tifffile
import fast_simplification
from scipy import ndimage as ndi
from skimage.measure import marching_cubes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
from flylib import mesh_item, lines_item, write_scene

SEG = os.path.expanduser("~/work/segmentation/fly")
XY_UM, Z_UM = 0.346, 0.3525          # 分割用的格子（原始影像 XY 每 6 格合成 1 格）
FACES = 2500

info = json.load(open(os.path.join(SEG, "fix_tool", "init.json")))
lab = tifffile.imread(os.path.join(SEG, info["base"], "labels_binned.tif")).astype(np.int32)
locked, rnd = int(info["locked"]), int(info["round"])
nz, ny, nx = lab.shape
size = np.array([nx * XY_UM, ny * XY_UM, nz * Z_UM])


def colour(c):
    """和修正網頁同一套顏色（依編號取色相）。"""
    h = (c * 0.61803398875) % 1; s = 0.55 + 0.4 * ((c * 0.3819) % 1)
    r, g, b = colorsys.hsv_to_rgb(h, s, 1.0)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def mesh(mask, lo):
    m = np.pad(mask, 3).astype(np.float32)                    # 補邊：碰到影像邊界的核會被切平、封口
    v, f, _, _ = marching_cubes(ndi.gaussian_filter(m, 1.0), 0.5, spacing=(Z_UM, XY_UM, XY_UM))
    if len(f) > FACES:
        v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_count=FACES)
    v = v - 3 * np.array([Z_UM, XY_UM, XY_UM]) + np.array(lo) * np.array([Z_UM, XY_UM, XY_UM])
    return v[:, ::-1], f                                      # (z, y, x) → (x, y, z) µm


objs = ndi.find_objects(lab); done, todo, rows = [], [], []
for c in range(1, int(lab.max()) + 1):
    sl = objs[c - 1]
    if sl is None:
        continue
    m = lab[sl] == c; vol = int(m.sum()) * XY_UM * XY_UM * Z_UM
    v, f = mesh(m, [s.start for s in sl])
    cut = [n for n, hit in (("頂端", sl[0].start == 0), ("底端", sl[0].stop == nz),
                            ("側邊", sl[1].start == 0 or sl[2].start == 0 or sl[1].stop == ny or sl[2].stop == nx)) if hit]
    z0, z1 = sl[0].start * Z_UM, sl[0].stop * Z_UM
    ok = c <= locked
    it = mesh_item(f"核 {c}", v, f, color=colour(c), opacity=1.0 if ok else 0.4)
    it["tip"] = (f"核 {c}（{'已確認' if ok else '模型切的，還沒確認'}）｜體積 {vol:,.0f} µm³｜深度 {z0:.0f}–{z1:.0f} µm"
                 + (f"｜被影像{'、'.join(cut)}切掉" if cut else "｜完整"))
    (done if ok else todo).append(it)
    rows.append({"id": c, "confirmed": ok, "volume_um3": round(vol), "z0_um": round(z0, 1), "z1_um": round(z1, 1), "cut": cut})

X, Y, Z = size
c8 = [(x, y, z) for z in (0, Z) for y in (0, Y) for x in (0, X)]
edges = [(0, 1), (1, 3), (3, 2), (2, 0), (4, 5), (5, 7), (7, 6), (6, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
frame = [lines_item("影像範圍（117 × 117 × 79 µm）", [np.array([c8[a], c8[b]]) for a, b in edges], color="#888888")]

write_scene(os.path.join(HERE, "scene.json"), "細胞核 3D",
            [{"name": f"人工確認過的核（{len(done)} 顆，不透明）", "items": done},
             {"name": f"模型切出、還沒確認（{len(todo)} 顆，半透明）", "items": todo},
             {"name": "參考", "items": frame}],
            up=[0, -1, 0], front=[0, 0, -1])                    # 正面＝從影像頂端往下看，和切片畫面同方向
json.dump({"round": rnd, "confirmed": len(done), "unconfirmed": len(todo), "nuclei": rows},
          open(os.path.join(HERE, "nuclei.json"), "w"), ensure_ascii=False, indent=0)
print(f"第 {rnd} 輪：確認 {len(done)} 顆、未確認 {len(todo)} 顆")
