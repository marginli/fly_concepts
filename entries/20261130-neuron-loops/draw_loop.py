#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""神經元迴路畫板：把 MB/neuron_loop 找到的迴路畫成 3D 畫面（views/<id>.json），並登記到 views.json。

迴路 = 沿著「上游→下游」同一方向，經過幾顆不同的神經元後回到起點（A→B→…→A）。資料來自 MB/neuron_loop：
  data/loops_k{K}_thr{THR}{_sensory}{_kMAX}.parquet（欄 n1..nK＝body ID、w1..wK＝n_i→n_{i+1} 的突觸數，最後一條是 nK→n1）
用法（在本資料夾）：
  python3 draw_loop.py --thr 150 --k 8 --sensory --kmax 10 --all            # 該檔每一個迴路各一個畫面
  python3 draw_loop.py --thr 150 --k 8 --sensory --kmax 10 --rank 1,3       # 只畫排第 1、3 個（依最弱連結排序，從 1 起算）
  python3 draw_loop.py --remove ID
每個畫面（views/<id>.json 只存引用；纖維在 neurons/<編號>.json、輪廓在 shared/outline.json，各畫面共用，demo.html 載入時組合）：迴路上每顆神經元的纖維各一色（感覺神經元在名稱標「感覺」），每一條迴路連結的突觸位置畫成同色的點
（A→B 的點＝A 送給 B 的突觸，顏色跟 A），再加腦和腹神經索的淡色輪廓。只支援 MaleCNS。
"""
import argparse, datetime, json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
import flyds as D                                  # noqa: E402
from flylib import mesh_item, lines_item, points_item, write_scene   # noqa: E402

LOOP_DIR = "/home/wanjuli/claude_yilan/MB/neuron_loop/data"
SYN = "/mnt/sda1/work1/male_cns/raw/flat-connectome/syn-partners-male-cns-v1.0-minconf-0.5-traced-only.feather"
# 迴路上第 i 顆的顏色（最多 15 顆；彼此分得開、避開輪廓灰）
COLORS = ["#d62728", "#1f77b4", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2", "#17becf",
          "#bcbd22", "#393b79", "#ad494a", "#637939", "#7b4173", "#3182bd", "#e6550d"]
MAX_PTS = 150_000
INDEX = os.path.join(HERE, "views.json")
is_sensory = lambda sc: "sensory" in str(sc or "")


def edge_synapses(edges):
    """一次掃過 syn-partners，取出每條 (pre, post) 連結的突觸位置（管線框；位置取接收端 post 的點）。"""
    import pyarrow as pa, pyarrow.compute as pc, pyarrow.ipc as ipc
    fr = json.load(open(f"{D.CMU}/A1_maleCNS/mcns/d03_mcns/frame.json"))
    want = set(edges)
    pres = pa.array(sorted({a for a, _ in edges}), pa.int64())
    r = ipc.open_file(pa.memory_map(SYN))
    out = {e: [] for e in edges}
    cols = ["body_pre", "body_post", "x_post", "y_post", "z_post"]
    for i in range(r.num_record_batches):
        b = r.get_batch(i).select(cols)
        b = b.filter(pc.is_in(b.column("body_pre"), value_set=pres))
        if not b.num_rows:
            continue
        pr, po = b.column(0).to_numpy(), b.column(1).to_numpy()
        xyz = np.stack([b.column(c).to_numpy() for c in cols[2:]], 1)
        for k in range(len(pr)):
            e = (int(pr[k]), int(po[k]))
            if e in want:
                out[e].append(xyz[k])
        if i % 200 == 0:
            print(f"  讀突觸 第 {i}/{r.num_record_batches} 批", flush=True)
    sh = np.array(fr["shift_um"])
    return {e: ((np.array(v, float) * fr["swc_voxel_nm"] / 1000.0)[:, fr["perm"]] + sh).astype(np.float32) if v else np.zeros((0, 3), np.float32)
            for e, v in out.items()}


def top3(names_, weights=None):
    """各區（腦 80 區＋腹神經索 24 區）占比前三；分母＝落在任何一區內的部分。"""
    c = {}
    for k, n in enumerate(names_):
        if n:
            c[n] = c.get(n, 0) + (1 if weights is None else weights[k])
    s_in = sum(c.values())
    return [[n, round(v / s_in, 3)] for n, v in sorted(c.items(), key=lambda x: -x[1])[:3]] if s_in else []


def fibre_top(a):
    ids = a[:, 0].astype(np.int64); par = a[:, 6].astype(np.int64); xyz = a[:, 2:5]
    row = {i: k for k, i in enumerate(ids)}
    ck = np.array([k for k in range(len(a)) if par[k] in row], int)
    if not len(ck):
        return []
    pk = np.array([row[par[k]] for k in ck], int)
    return top3(D.mcns_cns_region_names((xyz[ck] + xyz[pk]) / 2), np.linalg.norm(xyz[ck] - xyz[pk], axis=1))


def load_index():
    return json.load(open(INDEX, encoding="utf-8")) if os.path.exists(INDEX) else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--thr", type=int); ap.add_argument("--k", type=int)
    ap.add_argument("--sensory", action="store_true"); ap.add_argument("--kmax", type=int, default=6)
    ap.add_argument("--all", action="store_true"); ap.add_argument("--rank", default="")
    ap.add_argument("--remove")
    a = ap.parse_args()
    ix = load_index()
    if a.remove:
        ix = [v for v in ix if v["id"] != a.remove]
        json.dump(ix, open(INDEX, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        p = os.path.join(HERE, "views", f"{a.remove}.json")
        if os.path.exists(p):
            os.remove(p)
        print("已刪除", a.remove); return
    tag = ("_sensory" if a.sensory else "") + (f"_k{a.kmax}" if a.kmax != 6 else "")
    df = pd.read_parquet(f"{LOOP_DIR}/loops_k{a.k}_thr{a.thr}{tag}.parquet")
    summ = json.load(open(f"{LOOP_DIR}/summary_thr{a.thr}{tag}.json"))
    total = int(summ["total"][str(a.k)])
    ranks = list(range(1, len(df) + 1)) if a.all else [int(x) for x in a.rank.split(",") if x.strip()]
    if not ranks:
        ap.error("要給 --all 或 --rank")
    K = a.k
    loops = []
    for rk in ranks:
        r = df.iloc[rk - 1]
        loops.append((rk, [int(r[f"n{i+1}"]) for i in range(K)], [int(r[f"w{i+1}"]) for i in range(K)]))
    edges = sorted({(ns[i], ns[(i + 1) % K]) for _, ns, _ in loops for i in range(K)})
    print(f"{len(loops)} 個迴路、{len(edges)} 條連結；讀突觸位置……", flush=True)
    esyn = edge_synapses(edges)
    ann = D.annotations("mcns")
    scl = dict(zip(ann["id"].astype(str), ann["superclass"]))
    inst = dict(zip(ann["id"].astype(str), ann["instance"]))
    bv, bf = D.outline_mesh("mcns"); vv, vf = D.mcns_vnc_mesh()
    os.makedirs(os.path.join(HERE, "shared"), exist_ok=True)
    json.dump([mesh_item("腦輪廓", bv, bf, color="#999999", opacity=0.05, ref=True),
               mesh_item("腹神經索輪廓", vv, vf, color="#999999", opacity=0.05, ref=True)],
              open(os.path.join(HERE, "shared", "outline.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    for rk, ns, ws in loops:
        vid = f"mcns-thr{a.thr}{'-sens' if a.sensory else ''}-k{K}-{rk}"
        skel = {n: D.read_skeleton("mcns", n) for n in ns}
        nodes, fib, syn = [], [], []
        for i, n in enumerate(ns):
            t, sd = D.neuron_info("mcns", n)
            sens = is_sensory(scl.get(str(n)))
            lab = f"{i+1}. {t or '無型別'}{('（' + sd + '）') if sd else ''} {n}{'（感覺）' if sens else ''}"
            npath = os.path.join(HERE, "neurons", f"{n}.json")   # 每顆神經元的纖維只存一次，各畫面共用
            if not os.path.exists(npath):
                os.makedirs(os.path.dirname(npath), exist_ok=True)
                json.dump(lines_item("", D.FL.swc_polylines(skel[n], keep_every=1))["seg"], open(npath, "w"), separators=(",", ":"))
            it = lines_item(lab, [], color=COLORS[i % len(COLORS)], width=1.5); del it["seg"]; it["seg_src"] = f"neurons/{n}.json"
            fib.append(it)
            nodes.append(dict(id=n, type=t, side=sd, instance=inst.get(str(n)) or "", superclass=scl.get(str(n)) or "",
                              sensory=sens, color=COLORS[i % len(COLORS)],
                              top=fibre_top(skel[n])))
        for i in range(K):
            e = (ns[i], ns[(i + 1) % K]); p = esyn[e]
            rn = D.mcns_cns_region_names(p)
            nodes[i]["out_top"] = top3(rn); nodes[i]["out_n"] = int(len(p)); nodes[i]["out_in_region"] = int(sum(1 for x in rn if x))
            if len(p):
                syn.append(points_item(f"{i+1}→{(i+1)%K+1}：{ws[i]} 個突觸", p, color=COLORS[i % len(COLORS)], size=6.0, opacity=0.95))
        groups = [{"name": "迴路上的神經元（纖維，依迴路順序編號）", "items": fib},
                  {"name": "迴路連結的突觸位置（顏色跟送出的那顆神經元）", "items": syn},
                  {"name": "參考", "items": [{"src": "shared/outline.json", "idx": 0}, {"src": "shared/outline.json", "idx": 1}]}]
        title = f"門檻 {a.thr}・{K} 節點迴路 第 {rk} 名"
        os.makedirs(os.path.join(HERE, "views"), exist_ok=True)
        write_scene(os.path.join(HERE, "views", f"{vid}.json"), title, groups, up=D.DS["mcns"]["up"], front=D.DS["mcns"]["front"])
        ix = [v for v in ix if v["id"] != vid]
        ix.append(dict(id=vid, title=title, thr=a.thr, k=K, rank=rk, of=total, sensory_only=a.sensory,
                       dataset=D.DS["mcns"]["label"], date=str(datetime.date.today()), nodes=nodes, w=ws,
                       min_w=min(ws), sum_w=sum(ws)))
        print(f"畫面 {vid}：{' → '.join(x['type'] or str(x['id']) for x in nodes)}，最弱 {min(ws)}", flush=True)
    ix.sort(key=lambda v: (v["thr"], v["k"], v["sensory_only"], v["rank"]))
    json.dump(ix, open(INDEX, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
