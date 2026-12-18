# -*- coding: utf-8 -*-
"""FlyCircuit → MaleCNS 對照字典查詢頁的資料檔產生程式。
來源（只在 fly_dictionary 那台工作機上有）：
  ~/work/fly_dictionary/results/dict_flycircuit_malecns.csv   字典（28,648 列，有骨架的神經元）
  ~/work/fly_dictionary/results/image_predictions.parquet      影像預測（91,283 列，全部 FlyCircuit 神經元）
這兩個檔和 Excel 版 dict_flycircuit_malecns.xlsx 的「字典」「影像預測」工作表內容相同。
輸出 data.json：type 名稱用編號代替以縮小檔案；demo.html 讀它在瀏覽器裡查詢。
另讀 ~/fly_data/dict_work/em_meta.parquet（MaleCNS 有骨架的神經元與 type），替每種 type 選一顆代表神經元。
用法：python3 make.py（需要 pandas、pyarrow）；之後跑 make_skel.py、make_vol.py
"""
import json
import math
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.expanduser("~/work/fly_dictionary/results")
CELLTYPES = os.path.join(HERE, "..", "20261209-cell-types", "data", "index.json")

D = pd.read_csv(f"{SRC}/dict_flycircuit_malecns.csv", low_memory=False)
P = pd.read_parquet(f"{SRC}/image_predictions.parquet")
assert set(D.fc) <= set(P.fc)
D = D.set_index("fc")

types, tidx = [], {}


def T(x):
    """type 名稱 → 編號（沒有值回 None）。"""
    if x is None or (isinstance(x, float) and math.isnan(x)) or x is pd.NA or x == "":
        return None
    x = str(x)
    if x not in tidx:
        tidx[x] = len(types); types.append(x)
    return tidx[x]


def num(x, nd=3):
    try:
        if x is None or x is pd.NA or (isinstance(x, float) and math.isnan(x)):
            return None
        return round(float(x), nd)
    except (TypeError, ValueError):
        return None


def iv(x):
    try:
        if x is None or x is pd.NA or (isinstance(x, float) and math.isnan(x)):
            return None
        return int(x)
    except (TypeError, ValueError):
        return None


def s(x):
    if x is None or x is pd.NA or (isinstance(x, float) and math.isnan(x)):
        return None
    x = str(x)
    return x or None


CONF = {"高": 1, "中": 2, "低": 3}
FLAG = {"不支持": 1, "範圍外": 2, "無影像": 3}
LEVEL = {"兩模型一致": 0, "前5名候選": 1, "Fa 前5名候選": 2, "無影像": 3}
notes, nidx = [], {}

rows = []
for r in P.itertuples(index=False):
    note = s(r.note)
    if note and note not in nidx:
        nidx[note] = len(notes); notes.append(note)
    cands = [T(getattr(r, f"cand{k}")) for k in range(1, 6)]
    probs = [num(getattr(r, f"cand{k}_prob")) for k in range(1, 6)]
    row = {
        "f": r.fc, "k": 1 if r.kind == "Fa" else 0,
        "pl": LEVEL.get(r.pred_level), "pt": T(r.pred_type), "rb": T(r.routeB_type), "rp": num(r.routeB_prob),
        "c": cands, "cp": probs, "ca": num(r.cand1_est_agree, 2), "n": nidx.get(note) if note else None,
    }
    if r.fc in D.index:
        d = D.loc[r.fc]
        t5 = [T(x) for x in str(d.em_top5).split(";")] if s(d.em_top5) else None
        p5 = [num(x) for x in str(d.em_top5_probs).split(";")] if s(d.em_top5_probs) else None
        row.update({
            "sw": 2 if d.source == "自動骨架" else 1, "cf": CONF.get(d.confidence), "cfo": CONF.get(s(d.confidence_orig)),
            "bt": T(d.best_type), "bb": iv(d.best_bodyId), "mi": iv(d.mirrored), "sc": num(d.score), "mg": num(d.margin),
            "fw": num(d.fwd), "rv": num(d.rev),
            "st": T(d.second_type), "sb": iv(d.second_bodyId), "ss": num(d.second_score),
            "id": 1 if iv(d.identified_type) == 1 else 0, "ef": FLAG.get(s(d.em_flag)),
            "bo": T(d.best_type_orig), "boi": iv(d.best_bodyId_orig), "so": num(d.score_orig),
            "e1": T(d.em_top1), "e1p": num(d.em_top1_prob), "e5": t5, "e5p": p5,
            "sup": s(d.superclass), "nt": s(d.consensus_nt), "dm": s(d.dimorphism),
            "fwt": s(d.flywireType), "hbt": s(d.hemibrainType),
            "cb": iv(d.contra_best_bodyId), "sat": T(d.soma_alt_type),
            "t5b": s(d.top5_bodyIds), "t5s": s(d.top5_scores), "nst": iv(d.n_fc_same_type),
        })
    rows.append({k: v for k, v in row.items() if v is not None and v != [None] * 5})

known = set()
if os.path.exists(CELLTYPES):
    known = {x[0] for x in json.load(open(CELLTYPES))}
# 每種 type 一顆代表 EM 神經元（沒有骨架的列並排畫用）：
# 字典裡這個 type 最常被當答案的 bodyId；字典沒有這個 type 就取 MaleCNS 中這個 type 的第一顆（右側優先）
EMM = pd.read_parquet(os.path.expanduser("~/fly_data/dict_work/em_meta.parquet"))
freq = D.reset_index().dropna(subset=["best_bodyId"]).groupby("best_type").best_bodyId.agg(lambda s: int(s.value_counts().index[0]))
EMM = EMM.dropna(subset=["type"]).assign(r=lambda e: (e.side != "R").astype(int)).sort_values(["type", "r", "id"])
first = EMM.groupby("type").id.first()
rep = [int(t[5:]) if t.startswith("body:") else int(freq[t]) if t in freq.index else (int(first[t]) if t in first.index else None) for t in types]
out = {"types": types, "linked": [1 if t in known else 0 for t in types], "rep": rep, "notes": notes, "rows": rows,
       "n_dict": int(len(D)), "n_all": int(len(P))}
with open(os.path.join(HERE, "data.json"), "w") as f:
    json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
print("寫出 data.json：", len(rows), "列、", len(types), "種 type；",
      round(os.path.getsize(os.path.join(HERE, "data.json")) / 1e6, 1), "MB")
