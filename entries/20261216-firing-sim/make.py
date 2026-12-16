#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""放電模擬畫面：把全腦模擬的結果整理成「類型×左右」節點圖的資料（views/<id>.json），demo.html 讀它來畫。

目前的畫面：
  gus-w030(-super)：原始 MaleCNS（Shiu 2024 LIF），不歸零，全部連結 ×0.30（64 組撤掉後 5 秒都 0/10 持續放電），只給味覺神經元輸入，
            左右各 8 種強度（0–400 次/秒），每種組合 10 隻，取輸入 1.5 秒中最後 1 秒的平均放電率。
            模擬程式：bf_port/doublestable/code/gus_grid.py（WSCALE=0.30 ZERO=0 POST=5，輸出 out/gus_grid_w030_rates.npz；×0.35 版 w035）。舊的 0.50 倍歸零版用 out/gus_grid_rates.npz。

兩種畫面：type＝同一型別、同一側（somaSide，沒有就用 rootSide）的神經元，沒有型別的歸成「(無型別)＋大類」；super＝同一大類（superclass）、同一側，味覺神經元每側合成一個「味覺」節點。
節點存三種放電量：r＝全部神經元平均、ra＝只算有放電者的平均、f＝放電中（>0）的比例。只收任一組合下平均放電率 > 0 的節點，加上全部味覺節點。
連結＝模型實際用的連結（有歸零的畫面扣掉歸零的；突觸數加總、依上游傳遞物質分興奮／抑制），只存 ≥ MIN_SYN 個突觸的。
層＝從味覺節點出發，沿興奮連結（≥ LAYER_SYN 個突觸）最少幾步到達；同一型別左右取較小值，讓左右對齊。
用 bf_port 的 .venv 執行：/home/wanju/work/from_desktopTC/back_firing_port_20261118/extracted/bf_port/MB_simulation/.venv/bin/python make.py
"""
import json, os, sys
from collections import deque
import numpy as np, pandas as pd

BF = "/home/wanju/work/from_desktopTC/back_firing_port_20261118/extracted/bf_port"
sys.path.insert(0, os.path.join(BF, "MB_simulation", "sim"))
import connectome as C   # noqa: E402
HERE = os.path.dirname(os.path.abspath(__file__))
MIN_SYN, LAYER_SYN = 5, 5
SIGN = {"acetylcholine": 1.0, "dopamine": 1.0, "serotonin": 1.0, "octopamine": 1.0, "gaba": -1.0, "glutamate": -1.0, "histamine": -1.0}


SUPN = {"cb_intrinsic": "腦內", "vnc_intrinsic": "腹神經索內", "ol_intrinsic": "視葉內", "descending_neuron": "下行", "ascending_neuron": "上行",
        "vnc_motor": "腹神經索運動", "cb_motor": "腦運動", "visual_projection": "視覺投射", "visual_centrifugal": "視覺離心", "endocrine": "內分泌",
        "vnc_efferent": "腹神經索傳出", "cb_efferent": "腦傳出", "cb_sensory": "其他感覺（腦）", "vnc_sensory": "其他感覺（腹神經索）",
        "sensory_ascending": "其他感覺（上行）", "ol_sensory": "視覺感覺", "vnc_sensory_tbc": "其他感覺（待確認）", "cb_endocrine": "腦內分泌", "vnc_endocrine": "腹神經索內分泌",
        "efferent_ascending": "傳出（上行）", "efferent_descending": "傳出（下行）", "": "(無大類)"}
# (畫面編號, 分組, 標題, 模擬結果檔, 是否歸零)。12-16 晚使用者改用原始 MaleCNS、不歸零、全部連結 ×0.35（0.50 倍歸零版從選單拿掉）
# 12-16 再改 ×0.30：×0.35 在「右 400、左 20／100」撤掉後有 1/10、4/10 停不下來；×0.30 全部 64 組 0/10
VIEWS = [("gus-w030-super", "super", "味覺輸入 → MaleCNS ×0.30（大類層級）", "gus_grid_w030_rates.npz", False),
         ("gus-w030", "type", "味覺輸入 → MaleCNS ×0.30（細胞型別層級）", "gus_grid_w030_rates.npz", False)]


def main():
    out = []
    for vid, grp, title, npz, zero in VIEWS:
        out.append(build(vid, grp, title, npz, zero))
    json.dump(out, open(os.path.join(HERE, "views.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def build(vid, grp, title, npz, zero):
    z = np.load(os.path.join(BF, "doublestable/out", npz))
    rates, LV, ids = z["rates"], z["LV"].tolist(), z["ids"]
    C.SIGN.clear(); C.SIGN.update(SIGN)
    cn = C.load_malecns()
    assert (np.asarray(cn.ids) == ids).all()
    a = pd.read_feather(C.MC + "body-annotations-male-cns-v1.0-minconf-0.5.feather").set_index("bodyId").reindex(ids)
    typ = a["type"].fillna("").astype(str).values; sup = a["superclass"].fillna("").astype(str).values
    cls = a["class"].fillna("").astype(str).values
    # 側別：先用細胞本體所在側（somaSide；中樞神經元才有），沒有再用軸突進入側（rootSide；感覺神經元才有）
    so, ro = a["somaSide"].fillna("").astype(str).values, a["rootSide"].fillna("").astype(str).values
    sd = np.where(np.isin(so, ["L", "R"]), so, np.where(np.isin(ro, ["L", "R"]), ro, "C"))
    # 模型的連結：嗅葉內部＋7 群群內歸零（同 gus_grid.py／search19.py）
    cnt = cn.count.astype(np.float64).copy()
    al = (cls == "ALLN") | (cls == "ALPN"); m = al[cn.pre] & al[cn.post]
    pos = {str(x): i for i, x in enumerate(ids)}
    for gp in json.load(open(os.path.join(BF, "doublestable/out/iter_malecns_groups_skip.json"))):
        inn = np.zeros(len(ids), bool); inn[[pos[str(x)] for x in gp]] = True; m |= inn[cn.pre] & inn[cn.post]
    if zero: cnt[m] = 0
    gus = (cls == "gustatory") & np.array(["sensory" in x for x in sup])
    if grp == "type":
        name = np.where(typ != "", typ, "(無型別)" + sup)
    else:   # 大類：味覺神經元合成一個，其他依 superclass
        name = np.array(["味覺" if g_ else SUPN.get(x, x) for g_, x in zip(gus, sup)])
    key = pd.Series(name).str.cat(pd.Series(sd), sep="|").values
    df = pd.DataFrame({"key": key, "name": name, "side": sd, "sup": sup, "gus": gus})
    keys, inv = np.unique(key, return_inverse=True)
    K = len(keys); ncell = np.bincount(inv, minlength=K)
    node_rate = np.zeros((K, rates.shape[1]), np.float64)
    np.add.at(node_rate, inv, rates)
    node_act = np.zeros((K, rates.shape[1]), np.float64); np.add.at(node_act, inv, (rates > 0).astype(np.float64))
    node_ra = np.where(node_act > 0, node_rate / np.maximum(node_act, 1), 0.0)
    node_rate /= ncell[:, None]; node_frac = node_act / ncell[:, None]
    is_gus = np.bincount(inv, weights=gus.astype(float), minlength=K) > 0
    keep = (node_rate.max(1) > 0) | is_gus
    kidx = np.full(K, -1); kidx[keep] = np.arange(keep.sum())
    print("節點", int(keep.sum()), "（味覺", int((keep & is_gus).sum()), "）", flush=True)
    # 連結：類型×側 層級加總
    pk, qk = kidx[inv[cn.pre]], kidx[inv[cn.post]]
    ok = (pk >= 0) & (qk >= 0) & (cnt > 0)
    e = pd.DataFrame({"p": pk[ok], "q": qk[ok], "w": cnt[ok] * cn.sign[cn.pre[ok]], "n": cnt[ok]})
    e = e.groupby(["p", "q"], as_index=False).agg(n=("n", "sum"), w=("w", "sum"))
    e = e[(e.n >= MIN_SYN) & (e.p != e.q)]
    print("連結（≥", MIN_SYN, "突觸）", len(e), flush=True)
    # 層：沿興奮連結 BFS
    kk = np.nonzero(keep)[0]; Nn = len(kk)
    adj = [[] for _ in range(Nn)]
    for p, q in e[(e.w > 0) & (e.n >= LAYER_SYN)][["p", "q"]].itertuples(index=False):
        adj[p].append(q)
    hop = np.full(Nn, -1); dq = deque()
    for i in np.nonzero(is_gus[kk])[0]:
        hop[i] = 0; dq.append(i)
    while dq:
        u = dq.popleft()
        for v in adj[u]:
            if hop[v] < 0: hop[v] = hop[u] + 1; dq.append(v)
    nm = [keys[k].split("|")[0] for k in kk]; sdk = [keys[k].split("|")[1] for k in kk]
    supk = df.groupby("key").sup.agg(lambda x: x.mode().iloc[0]).reindex(keys[kk]).values
    if grp != "type":
        supk = np.array(["gustatory" if n_.split("|")[0] == "味覺" else x for n_, x in zip(keys[kk], supk)])
    tmin = {}
    for n_, h in zip(nm, hop):
        if h >= 0: tmin[n_] = min(tmin.get(n_, 99), int(h))
    layer = [tmin.get(n_, -1) for n_ in nm]
    nodes = [dict(t=nm[i], s=sdk[i], c=int(ncell[kk[i]]), g=supk[i], h=layer[i],
                  r=[round(float(x), 1 if grp == "type" else 2) for x in node_rate[kk[i]]],
                  ra=[round(float(x), 1) for x in node_ra[kk[i]]], f=[round(float(x), 2 if grp == "type" else 4) for x in node_frac[kk[i]]]) for i in range(Nn)]
    edges = [[int(p), int(q), int(n), 1 if w > 0 else (-1 if w < 0 else 0)] for p, q, n, w in e[["p", "q", "n", "w"]].itertuples(index=False)]
    view = dict(id=vid, title=title, grp=grp, LV=LV, nf=int(z["NF"]),
                note="左、右味覺神經元各自的輸入強度（每顆每秒被強迫放電幾次）；其他感覺神經元都沒有輸入。",
                nodes=nodes, edges=edges, min_syn=MIN_SYN)
    os.makedirs(os.path.join(HERE, "views"), exist_ok=True)
    s = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(HERE, "views", vid + ".json"), "w", encoding="utf-8").write(s)
    print(vid, "層的分布", pd.Series(layer).value_counts().sort_index().to_dict(), "；檔案", round(len(s) / 1e6, 2), "MB", flush=True)
    return {"id": vid, "title": title, "src": f"views/{vid}.json"}


if __name__ == "__main__":
    main()
