#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每顆核三張切面圖：原始影像、人工標註、最新模型標註（同一層、同一個裁切範圍）。

切面＝這顆核面積最大的那一層（確認過的核看人工範圍，未確認的看模型範圍）。
影像取自原始 CZI（XY 沒有縮小），上下各一層平均（共 3 層）降雜訊，裁切範圍內自己拉對比。
輪廓是分割用的格子（XY 縮 6 倍）上的範圍放大回來畫的。
  人工標註圖：fix_tool/init.json 的 base 裡 1..locked；未確認的核沒有這張
  模型標註圖：確認過的核用 rounds/rNN_free.npy（最新模型不貼回人工結果自己切的，make.py 產生），
              未確認的核用 base 本身
粗線＝這顆核，細白線＝同一層其他的核。左下白色橫線＝10 µm。

用法：/home/wanju/work/segmentation/fly/.venv/bin/python slices.py   （make.py 跑完會自動接著跑）
輸出：slices/nXX_{raw,human,model}.webp、slices.json
"""
import glob, json, os, sys
import czifile
import numpy as np
import tifffile
from PIL import Image, ImageDraw
from skimage.measure import find_contours

HERE = os.path.dirname(os.path.abspath(__file__))
SEG = os.path.expanduser("~/work/segmentation/fly")
os.chdir(SEG)
BIN, XY_UM, Z_UM, OUT_PX = 6, 0.346, 0.3525, 440
HUMAN, MODEL = (255, 212, 0), (86, 180, 233)                      # 人工輪廓：黃；模型輪廓：淺藍（每顆核都一樣）

info = json.load(open("fix_tool/init.json"))
locked, rnd = int(info["locked"]), int(info["round"])
lab = tifffile.imread(os.path.join(info["base"], "labels_binned.tif")).astype(np.int32)
free = np.load(f"rounds/r{rnd:02d}_free.npy").astype(np.int32)
raw = np.squeeze(czifile.imread(glob.glob("KC/*.czi")[0]))
nz, ny, nx = lab.shape
os.makedirs(os.path.join(HERE, "slices"), exist_ok=True)
for old in glob.glob(os.path.join(HERE, "slices", "*.webp")):
    os.remove(old)


def outline(draw, mask, y0, x0, k, colour, width):
    """mask（整層、分割格子）的輪廓畫到裁切後的圖上；k＝分割格子一格在圖上的像素數。"""
    for c in find_contours(np.pad(mask, 1).astype(float), 0.5):
        pts = [((x - 1 + 0.5 - x0) * k, (y - 1 + 0.5 - y0) * k) for y, x in c]
        draw.line(pts, fill=colour, width=width, joint="curve")


def panel(grey, k, y0, x0, layer=None, target=0, colour=None):
    im = Image.fromarray(grey).convert("RGB"); d = ImageDraw.Draw(im)
    if layer is not None:
        for c in np.unique(layer):
            if c and c != target:
                outline(d, layer == c, y0, x0, k, (255, 255, 255), 1)
        if target and (layer == target).any():
            outline(d, layer == target, y0, x0, k, colour, 3)
    bar = 10 / XY_UM * k; h = im.size[1]
    d.line([(12, h - 14), (12 + bar, h - 14)], fill=(255, 255, 255), width=4)
    return im


out = {}
for c in range(1, int(lab.max()) + 1):
    f = lab == c
    if not f.any():
        continue
    z = int(f.sum((1, 2)).argmax())                                # 面積最大的一層
    if c <= locked:
        inside = free[f]; inside = inside[inside > 0]
        mc = int(np.bincount(inside).argmax()) if inside.size else 0   # 和 make.py 的 other() 同一個對應
        mlayer = free[z]
    else:
        mc, mlayer = c, lab[z]
    both = f[z] | ((mlayer == mc) if mc else False)
    ys, xs = np.nonzero(both)
    side = max(ys.max() - ys.min() + 1, xs.max() - xs.min() + 1); side = min(int(side * 1.5) + 12, ny, nx)
    y0 = int(np.clip((ys.min() + ys.max() + 1 - side) // 2, 0, ny - side)); x0 = int(np.clip((xs.min() + xs.max() + 1 - side) // 2, 0, nx - side))
    s = raw[max(z - 1, 0):z + 2, y0 * BIN:(y0 + side) * BIN, x0 * BIN:(x0 + side) * BIN].mean(0, dtype=np.float32)
    lo, hi = np.percentile(s, (0.5, 99.7))
    g = Image.fromarray((np.clip((s - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)).resize((OUT_PX, OUT_PX), Image.LANCZOS)
    g = np.asarray(g); k = OUT_PX / side
    files = {"raw": panel(g, k, y0, x0)}
    if c <= locked:
        files["human"] = panel(g, k, y0, x0, np.where(lab[z] <= locked, lab[z], 0), c, HUMAN)
    files["model"] = panel(g, k, y0, x0, mlayer, mc, MODEL)
    for name, im in files.items():
        im.save(os.path.join(HERE, "slices", f"n{c:02d}_{name}.webp"), quality=82)
    out[c] = {"z": z, "depth": round(z * Z_UM, 1), "width": round(side * XY_UM, 1), "human": c <= locked,
              "area_h": round(int(f[z].sum()) * XY_UM ** 2) if c <= locked else None,
              "area_m": round(int((mlayer == mc).sum()) * XY_UM ** 2) if mc else 0}
    print(c, out[c], flush=True)

json.dump({"round": rnd, "planes": nz, "nuclei": out}, open(os.path.join(HERE, "slices.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print("寫出", len(out), "顆核的切面圖")
