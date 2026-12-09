"""12-09 MaleCNS v1.0 全部神經元型別的資料卡（自動產生，不含文獻）。
輸出 data/index.json（型別清單：名稱、大類、顆數、分片編號）與 data/cards_XX.json（分片，每片約 50 型）。
每型：大類／class／subclass、顆數與左右、其他資料庫名稱（FlyWire、hemibrain、MANC）、別名、受器、神經、
預測神經傳遞物質（body-neurotransmitters 的 celltype_predicted_nt）、輸入／輸出突觸最多的腦區（syn-points primary）、
上游／下游最多的型別（connectome-weights traced-only，依突觸數）。
第 1 段掃 syn-points（約 10 分鐘），印「第 k/N 批」。"""
import os, json, collections
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.ipc as ipc

F = "/mnt/sda1/work1/male_cns/raw/flat-connectome/"
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "data"); os.makedirs(OUT, exist_ok=True)
ab = pd.read_feather(F + "body-annotations-male-cns-v1.0-minconf-0.5.feather")
ab = ab[ab.type.notna()].copy(); ab["type"] = ab.type.astype(str)
TYPES = sorted(ab.type.unique()); TI = {t: i for i, t in enumerate(TYPES)}; NT = len(TYPES)
bodies = ab.bodyId.values.astype(np.int64); order = np.argsort(bodies); SB = bodies[order]; ST = ab.type.map(TI).values[order]
print("型別", NT, flush=True)

# ---------- 第 1 段：各型別 × 輸入／輸出 × 腦區 的突觸數 ----------
r = ipc.open_file(F + "syn-points-male-cns-v1.0-minconf-0.5.feather"); N = min(r.num_record_batches, int(os.environ.get("NB", 10**9)))
names = None; acc = None
for i in range(N):
    b = r.get_batch(i).select(["kind", "body", "primary"])
    pr = b.column("primary")
    if names is None:
        names = pr.dictionary.to_pylist(); K = len(names) + 1; acc = np.zeros(NT * 2 * K, np.int64)
    body = b.column("body").to_numpy()
    j = np.searchsorted(SB, body); j[j >= len(SB)] = 0; ok = SB[j] == body
    kd = b.column("kind"); kn = kd.dictionary.to_pylist(); kc = kd.indices.to_numpy()
    isout = np.array([n == "PreSyn" for n in kn])[kc]
    pi = pr.indices.to_numpy(zero_copy_only=False)
    pi = np.where(pd.isna(pi), K - 1, pi).astype(np.int64)
    key = (ST[j[ok]].astype(np.int64) * 2 + isout[ok]) * K + pi[ok]
    acc += np.bincount(key, minlength=NT * 2 * K)
    if i % 200 == 0 or i == N - 1:
        print(f"第 1 段 第 {i+1}/{N} 批", flush=True)
acc = acc.reshape(NT, 2, K); RN = names + ["（沒有腦區）"]

# ---------- 第 2 段：型別之間的連結 ----------
w = pd.read_feather(F + "connectome-weights-male-cns-v1.0-minconf-0.5-traced-only.feather", columns=["weight", "type_pre", "type_post"])
w = w.dropna(); w = w.groupby(["type_pre", "type_post"], observed=True).weight.sum().reset_index()
print("第 2 段 型別連結", len(w), flush=True)
up = {t: g.nlargest(8, "weight") for t, g in w.groupby("type_post", observed=True)}
dn = {t: g.nlargest(8, "weight") for t, g in w.groupby("type_pre", observed=True)}
tot_in = w.groupby("type_post", observed=True).weight.sum(); tot_out = w.groupby("type_pre", observed=True).weight.sum()

# ---------- 神經傳遞物質 ----------
nt = pd.read_feather(F + "body-neurotransmitters-male-cns-v1.0.feather", columns=["cell_type", "celltype_predicted_nt", "celltype_predicted_nt_confidence"])
nt = nt.dropna(subset=["cell_type"]).drop_duplicates("cell_type").set_index("cell_type")

def vals(g, c, k=6):
    v = [str(x) for x in g[c].dropna() if str(x) not in ("", "nan", "None")]
    return [x for x, _ in collections.Counter(v).most_common(k)]

cards = {}
for t, g in ab.groupby("type"):
    i = TI[t]; c = {"type": t, "n": len(g)}
    for col, key in [("superclass", "superclass"), ("class", "class"), ("subclass", "subclass"), ("flywireType", "flywire"),
                     ("hemibrainType", "hemibrain"), ("mancType", "manc"), ("synonyms", "synonyms"), ("receptorType", "receptor"),
                     ("entryNerve", "entryNerve"), ("exitNerve", "exitNerve"), ("somaNeuromere", "somaNeuromere"),
                     ("dimorphism", "dimorphism"), ("fruDsx", "fruDsx")]:
        v = vals(g, col)
        if v: c[key] = v
    c["side"] = dict(collections.Counter(str(x) for x in g.somaSide.fillna("?")))
    if t in nt.index and pd.notna(nt.loc[t, "celltype_predicted_nt"]):
        c["nt"] = [nt.loc[t, "celltype_predicted_nt"], round(float(nt.loc[t, "celltype_predicted_nt_confidence"]), 2)]
    for k, lab in ((0, "in"), (1, "out")):
        a = acc[i, k]; s = a.sum(); c[lab + "_syn"] = int(s)
        if s:
            top = np.argsort(-a)[:6]
            c[lab + "_roi"] = [[RN[x], round(a[x] / s, 3)] for x in top if a[x] / s >= 0.02]
    if t in up:
        c["up"] = [[r.type_pre, int(r.weight)] for r in up[t].itertuples()]; c["up_total"] = int(tot_in[t])
    if t in dn:
        c["down"] = [[r.type_post, int(r.weight)] for r in dn[t].itertuples()]; c["down_total"] = int(tot_out[t])
    cards[t] = c

S = 240   # 分片數
shard = {t: k % S for k, t in enumerate(TYPES)}
for s in range(S):
    json.dump({t: cards[t] for t in TYPES if shard[t] == s and t in cards}, open(os.path.join(OUT, f"cards_{s:03d}.json"), "w"),
              ensure_ascii=False, separators=(",", ":"))
json.dump([[t, cards[t].get("superclass", [""])[0], cards[t]["n"], shard[t], cards[t].get("flywire", []), cards[t].get("hemibrain", [])]
           for t in TYPES if t in cards], open(os.path.join(OUT, "index.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print("完成", len(cards), flush=True)
