#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""放電模擬畫面：把全腦模擬的結果整理成「類型×左右」節點圖的資料（views/<id>.json），demo.html 讀它來畫。

目前的畫面：
  gus-w050：MaleCNS 0.50 倍模型（Shiu 2024 LIF；嗅葉內部＋7 群群內連結歸零、其他連結 ×0.50），只給味覺神經元輸入，
            左右各 8 種強度（0–400 次/秒），每種組合 10 隻，取輸入 1.5 秒中最後 1 秒的平均放電率。
            模擬程式：bf_port/doublestable/code/gus_grid.py（輸出 out/gus_grid_rates.npz）。

節點＝同一型別、同一側（somaSide，沒有就用 rootSide）的神經元；沒有型別的歸成「(無型別)＋大類」。只收任一組合下平均放電率 > 0 的節點，加上全部味覺節點。
連結＝模型實際用的連結（歸零後；突觸數加總、依上游傳遞物質分興奮／抑制），只存 ≥ MIN_SYN 個突觸的。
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


def main():
    z = np.load(os.path.join(BF, "doublestable/out/gus_grid_rates.npz"))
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
    cnt[m] = 0
    gus = (cls == "gustatory") & np.array(["sensory" in x for x in sup])
    name = np.where(typ != "", typ, "(無型別)" + sup)
    key = pd.Series(name).str.cat(pd.Series(sd), sep="|").values
    df = pd.DataFrame({"key": key, "name": name, "side": sd, "sup": sup, "gus": gus})
    keys, inv = np.unique(key, return_inverse=True)
    K = len(keys); ncell = np.bincount(inv, minlength=K)
    node_rate = np.zeros((K, rates.shape[1]), np.float64)
    np.add.at(node_rate, inv, rates); node_rate /= ncell[:, None]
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
    tmin = {}
    for n_, h in zip(nm, hop):
        if h >= 0: tmin[n_] = min(tmin.get(n_, 99), int(h))
    layer = [tmin.get(n_, -1) for n_ in nm]
    nodes = [dict(t=nm[i], s=sdk[i], c=int(ncell[kk[i]]), g=supk[i], h=layer[i],
                  r=[round(float(x), 1) for x in node_rate[kk[i]]]) for i in range(Nn)]
    edges = [[int(p), int(q), int(n), 1 if w > 0 else (-1 if w < 0 else 0)] for p, q, n, w in e[["p", "q", "n", "w"]].itertuples(index=False)]
    view = dict(id="gus-w050", title="味覺輸入 → 0.50 倍 MaleCNS 模型", LV=LV, nf=int(z["NF"]),
                note="左、右味覺神經元各自的輸入強度（每顆每秒被強迫放電幾次）；其他感覺神經元都沒有輸入。",
                nodes=nodes, edges=edges, min_syn=MIN_SYN)
    os.makedirs(os.path.join(HERE, "views"), exist_ok=True)
    s = json.dumps(view, ensure_ascii=False, separators=(",", ":"))
    open(os.path.join(HERE, "views", "gus-w050.json"), "w", encoding="utf-8").write(s)
    json.dump([{"id": "gus-w050", "title": view["title"], "src": "views/gus-w050.json"}],
              open(os.path.join(HERE, "views.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("層的分布", pd.Series(layer).value_counts().sort_index().to_dict(), "；檔案", round(len(s) / 1e6, 2), "MB", flush=True)


if __name__ == "__main__":
    main()
