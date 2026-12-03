#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""條目：三個連結體的非對稱體（AB）與經過它的神經元。產生 scene_flywire.json、scene_malecns.json、scene_banc.json。

用法：python3 make.py   （只需要 numpy、pandas；讀下面 WORK 資料夾裡已經準備好的檔案）

上游步驟（程式都在 WORK = ~/work/fly_brain_symmetry/ab_mb_connectome/ab3d/）：
  1. prep_syn.py   從本機逐突觸表取出 FB 與 AB 的突觸（MaleCNS 有 AB(L)/AB(R) 標記；FlyWire、BANC 的 AB 算在 FB 裡）。
  2. rank_types.py 定出左右 AB，依 AB 內突觸數（突觸前＋突觸後）排細胞類型（輸出 cache/type_rank.csv）。
     FlyWire、BANC 沒有 AB 標記：用 SA1/SA2/SA3 突觸的密度定 AB（abmask.py：1 µm 格子、高斯平滑 1 µm、
     門檻每 µm³ 1 個突觸）。同一做法在 MaleCNS 和官方 AB 標記比對：右 AB 突觸 99.8%、左 AB 92% 被包進來，
     另多包進約 2,100 個 FB 突觸；左右 AB 的分界取突觸沿左右方向分布的空隙，和官方標記 100% 一致。
  3. dl_all.py     從公開雲端下載骨架與外形（不需帳號）：
       MaleCNS v1.0：gs://flyem-male-cns/v1.0/segmentation/skeletons-malecns/skeletons-swc/（8 nm 單位）、
                     rois/fullbrain-roi-v5/mesh/AB(L)、AB(R)、rois/brain-shell-v2.2（nm）
       FlyWire 783：gs://lee-lab_brain-and-nerve-cord-fly-connectome/compiled_data/fafb_783/fafb_fafb_space_swc/（nm）、
                     gs://flywire_neuropil_meshes/whole_neuropil/brain_mesh_v3（nm）
       BANC 888：   同一 BANC 桶 compiled_data/banc_888/banc_banc_space_swc/<id>_skeleton.swc（沒有就用 _l2.swc，nm）、
                     region_outlines/meshes/3（腦部 neuropil 外形，nm）

座標與方向（每個資料集各自的框，不混用；單位 µm）：
  MaleCNS：背側＝−y、前方＝−z、果蠅右側＝−x（AB(R) 的 x 較小；AL(R) 也是）。右手系，照原樣畫。
  FlyWire：背側＝−y、前方＝−z，但標記為右側的腦區（SMP_R 等）x 較大。依前方、背側推出的右側應是 −x，
           代表 FAFB 影像本身是左右鏡像；這裡把 x 取負號，讓畫面是真實的果蠅（右側＝−x）。
  BANC：  背側＝+z、前方＝−y、果蠅右側＝−x（突觸表 side＝right 的點 x 較小）。右手系，照原樣畫。
  三者畫出來都是「右側＝−x」，從正面看（果蠅臉朝向觀看者）時，果蠅右側在畫面左邊。
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
from flylib import lines_item, mesh_item, swc_polylines, write_scene  # noqa: E402  （只用寫 scene 的工具，不讀 /mnt/sda1）

WORK = Path.home() / "work/fly_brain_symmetry/ab_mb_connectome/ab3d"
C, DL = WORK / "cache", WORK / "dl"

TYPES = [  # 類型、顯示名稱、顏色（三個資料集同色）
    ("SA1", "SA1（Janus 神經元）", "#d62728"),
    ("SA2", "SA2（Janus 神經元）", "#ff7f0e"),
    ("SA3", "SA3", "#b8860b"),
    ("SAF", "SAF", "#9467bd"),
    ("vDeltaA_a", "vDeltaA_a（dFB 神經元）", "#2ca02c"),
    ("FS4A", "FS4A", "#17becf"),
    ("FB1B", "FB1B", "#1f5fbf"),
    ("FB1G", "FB1G", "#e377c2"),
]
AB_COL = {"R": "#3a3a3a", "L": "#b5b5b5"}

DS = {
    "flywire": dict(name="FlyWire 783", flipx=True, scale=1e-3, up=[0, -1, 0], front=[0, 0, -1],
                    brain="fw_brain.ngmesh"),
    "malecns": dict(name="MaleCNS v1.0", flipx=False, scale=8e-3, up=[0, -1, 0], front=[0, 0, -1],
                    brain="mcns_brain-shell.ngmesh"),
    "banc": dict(name="BANC 888", flipx=False, scale=1e-3, up=[0, 0, 1], front=[0, -1, 0],
                 brain="banc_brain.ngmesh"),
}


# ---------- 外形 ----------

def read_ngmesh(path):
    """neuroglancer 舊式單一解析度 mesh：uint32 頂點數、float32 頂點、uint32 三角形索引。"""
    b = open(path, "rb").read()
    nv = int(np.frombuffer(b[:4], np.uint32)[0])
    v = np.frombuffer(b[4:4 + nv * 12], np.float32).reshape(-1, 3).astype(float)
    f = np.frombuffer(b[4 + nv * 12:], np.uint32).reshape(-1, 3).astype(np.int64)
    return v, f


def cluster_decimate(v, f, cell):
    """頂點群聚減面：把頂點併到邊長 cell 的格子，刪掉退化三角形。只給半透明參考外形用。"""
    key = np.floor(v / cell).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    nv = np.zeros((len(uniq), 3))
    np.add.at(nv, inv, v)
    nv /= np.bincount(inv, minlength=len(uniq))[:, None]
    nf = inv[f]
    ok = (nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 0] != nf[:, 2])
    nf = np.unique(np.sort(nf[ok], axis=1), axis=0, return_index=True)[1]
    nf = inv[f][ok][np.sort(nf)]
    return nv, nf


def mask_mesh(mask, lo, step, smooth=8):
    """體素遮罩 → 表面三角網（露在外面的體素面），再做 Taubin 平滑。"""
    m = np.pad(mask, 1)
    lo = np.asarray(lo, float) - step
    quads = []
    # 每個方向：體素為真、鄰居為假 → 那一面是表面。四個角的順序讓法向量朝外。
    corners = {
        (0, 1): [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)], (0, -1): [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)],
        (1, 1): [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)], (1, -1): [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
        (2, 1): [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], (2, -1): [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)],
    }
    for (ax, sgn), cs in corners.items():
        nb = np.roll(m, -sgn, axis=ax)
        idx = np.argwhere(m & ~nb)
        quads.append(np.stack([idx + np.array(c) for c in cs], axis=1))
    q = np.concatenate(quads)                        # (n, 4, 3) 角點的整數座標
    uniq, inv = np.unique(q.reshape(-1, 3), axis=0, return_inverse=True)
    inv = inv.reshape(-1, 4)
    f = np.concatenate([inv[:, [0, 1, 2]], inv[:, [0, 2, 3]]])
    v = uniq.astype(float)
    # Taubin 平滑（λ=0.5, μ=−0.53）
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    e = np.unique(np.sort(np.concatenate([e, e[:, ::-1]]), axis=1), axis=0)
    deg = np.bincount(e.ravel(), minlength=len(v)).astype(float)
    for _ in range(smooth):
        for lam in (0.5, -0.53):
            acc = np.zeros_like(v)
            np.add.at(acc, e[:, 0], v[e[:, 1]])
            np.add.at(acc, e[:, 1], v[e[:, 0]])
            v = v + lam * (acc / deg[:, None] - v)
    return lo + v * step, f


# ---------- 座標 ----------

def to_view(xyz, ds):
    p = np.asarray(xyz, float).copy()
    if DS[ds]["flipx"]:
        p[:, 0] = -p[:, 0]
    return p


# ---------- 主程式 ----------

def build(ds):
    cfg = DS[ds]
    up, front = np.array(cfg["up"], float), np.array(cfg["front"], float)
    scr_right = np.cross(up, front)                  # 正面看時畫面的右方
    fly_right = np.array([-1.0, 0, 0])               # 三個資料集畫出來果蠅右側都是 −x（見檔頭）
    assert scr_right @ fly_right < 0, "正面看時果蠅右側應在畫面左邊"

    # AB 外形
    ab_items, ab_cent = [], {}
    if ds == "malecns":
        for side in "RL":
            v, f = read_ngmesh(DL / f"mcns_AB({side}).ngmesh")
            v = to_view(v / 1000.0, ds)
            ab_cent[side] = v.mean(0)
            ab_items.append((side, v, f))
    else:
        z = np.load(C / f"{ds}_abmask.npz")
        mask, lo, step, mid = z["mask"], z["lo"], float(z["step"]), float(z["mid"])
        right_is_hi = bool(z["right_is_hi"])
        xs = lo[0] + (np.arange(mask.shape[0]) + 0.5) * step
        for side in "RL":
            keep = (xs > mid) == (right_is_hi == (side == "R"))
            mm = mask & keep[:, None, None]
            v, f = mask_mesh(mm, lo, step)
            v = to_view(v, ds)
            ab_cent[side] = v.mean(0)
            ab_items.append((side, v, f))
    ab_syn = pd.read_parquet(C / f"{ds}_ab_syn.parquet")
    nsyn = ab_syn.side.value_counts()
    ratio = nsyn.get("R", 0) / max(nsyn.get("L", 0), 1)
    assert (ab_cent["R"] - ab_cent["L"]) @ fly_right > 0, "右 AB 應在果蠅右側"
    ab_group = [mesh_item(f"{'右' if s == 'R' else '左'}側 AB（{nsyn.get(s, 0):,} 個突觸）", v, f,
                          color=AB_COL[s], opacity=1.0) for s, v, f in ab_items]

    # 神經元
    neu = pd.read_csv(C / "neurons.csv")
    neu = neu[neu.dataset == ds]
    src = pd.read_csv(C / "skel_sources.csv")
    have = set(src[(src.dataset == ds) & src.src.notna()].id)
    items, counts = [], {}
    for t, lab, col in TYPES:
        ids = [i for i in neu[neu.btype == t].id if i in have]
        counts[t] = len(ids)
        if not ids:
            continue
        lines = []
        for i in ids:
            a = np.loadtxt(DL / "skel" / ds / f"{i}.swc", comments="#", ndmin=2)
            a[:, 2:5] = to_view(a[:, 2:5] * cfg["scale"], ds)
            lines += swc_polylines(a, keep_every=3 if ds != "banc" else 1)
        it = lines_item(f"{lab}：{len(ids)} 個", lines, color=col)
        it["ref"] = True        # 鏡頭開頁時對準 AB（AB＋方向標示取景），神經元不算；縮小就看得到完整形狀
        if t == "FS4A":
            it["visible"] = False   # FS4A 主要在 FB，很密，會擋住 AB；預設關閉，可在右邊勾選打開
        items.append(it)

    # 方向標示：箭頭指向果蠅右側（旋轉後仍然正確）
    c = (ab_cent["R"] + ab_cent["L"]) / 2
    toward = front * 25.0
    tip = c + fly_right * 55 + toward
    base = c + fly_right * 22 + toward
    head = [np.array([tip, tip - fly_right * 10 + up * 6]), np.array([tip, tip - fly_right * 10 - up * 6])]
    arrow = [np.array([base, tip])] + head
    ori = [lines_item("黑色箭頭：指向果蠅右側", arrow, color="#111111")]

    # 全腦外形（參考物，鏡頭取景不算它）
    bv, bf = read_ngmesh(DL / cfg["brain"])
    bv = bv / 1000.0
    cell = {"malecns": 14.0, "flywire": 12.0, "banc": 8.0}[ds]
    bv, bf = cluster_decimate(bv, bf, cell)
    brain = [mesh_item("全腦外形", to_view(bv, ds), bf, color="#999999", opacity=0.03, ref=True)]

    path = os.path.join(HERE, f"scene_{ds}.json")
    write_scene(path, f"{cfg['name']}：非對稱體與經過它的神經元",
                [{"name": "非對稱體（AB）", "items": ab_group}, {"name": "神經元（依類型）", "items": items},
                 {"name": "方向標示", "items": ori}, {"name": "參考", "items": brain}],
                up=cfg["up"], front=cfg["front"])
    return dict(dataset=ds, name=cfg["name"], synR=int(nsyn.get("R", 0)), synL=int(nsyn.get("L", 0)),
                ratio=round(float(ratio), 2), counts=counts, brain_faces=int(len(bf)),
                mb=round(os.path.getsize(path) / 1e6, 2))


def main():
    info = [build(ds) for ds in ["flywire", "malecns", "banc"]]
    with open(os.path.join(HERE, "info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1)
    for r in info:
        print(r)


if __name__ == "__main__":
    main()
