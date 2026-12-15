#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""離心路徑畫板：畫 cfn_paths.xlsx「路徑」工作表中「資料集」欄是 FlyWire 或 BANC 的列（12-13 加）。
MaleCNS 的列仍由 draw_paths.py 畫；兩支程式都保留對方在 views.json 的項目。

和 MaleCNS 版的差別：
- 表格數字取自分析資料夾（MB/centrifugal_neuron_flywire/data、MB/centrifugal_neuron_banc/data）：
  pairs.parquet（各段每個腦區的突觸數，只含腦內）、back_pairs70.parquet（離心突觸，定義 1–3）、def3_counts.parquet（全身輸出）。
- 突觸點位置：flyds.synapse_pairs（FlyWire syn_w5、BANC 突觸表）。大點／小點：這一對在某腦區沒有離心突觸，落在那區的點畫小點，其他畫大點
  （點的腦區用 flyds.region_at 判定，只比腦區名、不比左右）。點數和表上的突觸數可能不同（FlyWire 的點來自另一份突觸偵測表）。
- 部位（軸突／樹突）：只有最後一段（接收方是感覺神經元）有，來自骨架切法（post_pairs.parquet，navis）；其他段是「—」。
- 腦區底圖：該資料自己的腦區（shared/regions_<ds>.json）。
用法（在本資料夾）：python3 draw_paths_ds.py [--only P37-FW,P37-BANC]
"""
import argparse, datetime, json, os, re, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
sys.path.insert(0, HERE)
import flyds as D                                                     # noqa: E402
from flylib import mesh_item, lines_item, points_item, write_scene   # noqa: E402
from draw_paths import XLSX, COLORS, INDEX, AUTO, is_sensory, stations, pathways, read_paths, roi_top   # noqa: E402
from regions import FULL, PAL                                         # noqa: E402

MB = "/home/wanjuli/claude_yilan/MB"
DATA = {"fw": f"{MB}/centrifugal_neuron_flywire/data/", "banc": f"{MB}/centrifugal_neuron_banc/data/"}
# 標籤名 → 分析用的腦區名（只比基本名）：AMMC 併入 SAD；蕈狀體各部改成分析的寫法
LBL = {"AMMC": "SAD", "MB_CA": "CA", "MB_PED": "PED", "MB_ML": "bL", "MB_VL": "aL", "GA": "LAL"}
lab_base = lambda n: LBL.get(re.sub(r"_[LR]$", "", n), re.sub(r"_[LR]$", "", n))
roi_base = lambda r: r[:-3] if r[-3:] in ("(L)", "(R)") else r


def region_names(ds, pts):
    if not len(pts):
        return []
    nm = D.names(ds); v = D.region_at(ds, pts)
    return [nm[i - 1] if i > 0 else "" for i in v]


def fibre_top(ds, sk):
    ids = sk[:, 0].astype(np.int64); par = sk[:, 6].astype(np.int64); xyz = sk[:, 2:5]
    row = {i: k for k, i in enumerate(ids)}
    ck = np.array([k for k in range(len(sk)) if par[k] in row], int)
    if not len(ck):
        return []
    pk = np.array([row[par[k]] for k in ck], int)
    nm = region_names(ds, (xyz[ck] + xyz[pk]) / 2); w = np.linalg.norm(xyz[ck] - xyz[pk], axis=1)
    c = {}
    for n, x in zip(nm, w):
        if n:
            c[n] = c.get(n, 0) + x
    s = sum(c.values())
    return [[n, round(v / s, 3)] for n, v in sorted(c.items(), key=lambda t: -t[1])[:3]] if s else []


def shared_files(ds):
    """shared/outline_<ds>.json（全腦輪廓）、shared/regions_<ds>.json（各腦區，左右同名同色、有 tip）。"""
    os.makedirs(os.path.join(HERE, "shared"), exist_ok=True)
    fo = os.path.join(HERE, "shared", f"outline_{ds}.json")
    if not os.path.exists(fo):
        v, f = D.outline_mesh(ds)
        json.dump([mesh_item("輪廓", v, f, color="#999999", opacity=0.05, ref=True)], open(fo, "w"), ensure_ascii=False, separators=(",", ":"))
    fr = os.path.join(HERE, "shared", f"regions_{ds}.json")
    if not os.path.exists(fr):
        nm = D.names(ds)
        base = sorted({re.sub(r"_[LR]$", "", n) for n in nm})
        col = {b: PAL[i % len(PAL)] for i, b in enumerate(base)}
        items = []
        for n in nm:
            b = re.sub(r"_[LR]$", "", n)
            v, f = D.region_mesh(ds, n, faces=1500)
            it = mesh_item(n, v, f, color=col[b], opacity=0.12, ref=True)
            it["tip"] = f"{n}：{FULL.get(b, b)}" + ({"L": "（左）", "R": "（右）"}.get(n[-1], "") if n[-2:] in ("_L", "_R") else "")
            items.append(it)
        json.dump(items, open(fr, "w"), ensure_ascii=False, separators=(",", ":"))


def regions_group(ds, pts):
    nm = D.names(ds)
    vis = {n for n in region_names(ds, pts) if n} if len(pts) else set()
    items = [{"src": f"shared/regions_{ds}.json", "idx": i} | ({} if n in vis else {"visible": False}) for i, n in enumerate(nm)]
    return {"name": f"{D.DS[ds]['label']} 腦區（{len(nm)} 區，左右同名同色；預設只開離心突觸所在的 {len(vis)} 區）", "items": items}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default="")
    a = ap.parse_args()
    paths_all, _ = read_paths()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    todo = [p for p in paths_all if p["ds"] != "mcns" and (not only or p["pid"] in only)]
    if not todo:
        print("沒有 FlyWire／BANC 的列"); return
    ix = {v["id"]: v for v in (json.load(open(INDEX, encoding="utf-8")) if os.path.exists(INDEX) else [])}
    auto = {}
    for ds in ("fw", "banc"):
        P = [p for p in todo if p["ds"] == ds]
        if not P:
            continue
        shared_files(ds)
        dd = DATA[ds]
        edges = {(p["ids"][i], p["ids"][i + 1]) for p in P for i in range(len(p["ids"]) - 1)}
        pre_ids = {e[0] for e in edges}; post_ids = {e[1] for e in edges}
        pr = pd.read_parquet(dd + "pairs.parquet", filters=[("pre", "in", list(pre_ids))]); pr = pr[pr.post.isin(post_ids)]
        bk = pd.read_parquet(dd + "back_pairs70.parquet", filters=[("b", "in", list(pre_ids))]); bk = bk[bk.a.isin(post_ids)]
        pp = pd.read_parquet(dd + "post_pairs.parquet")
        if os.path.exists(dd + "post_pairs_extra.parquet"):   # 12-15 補切（第三、四組路徑的末段感覺神經元）；原表沒有的感覺神經元才用補切的
            ex = pd.read_parquet(dd + "post_pairs_extra.parquet"); ex = ex[~ex.body.isin(set(pp.body))]
            pp = pd.concat([pp, ex], ignore_index=True)
        pp = pp[pp.pre.isin(pre_ids) & pp.body.isin(post_ids)]
        outall = pd.read_parquet(dd + "def3_counts.parquet").out_all
        ann = D.annotations(ds); scl = dict(zip(ann["id"], ann["superclass"]))
        for p in P:
            ns = p["ids"]; K = len(ns)
            nodes, fib, synb, syno, segs, seg_st, allb = [], [], [], [], [], [], []
            for i, n in enumerate(ns):
                t, sd = D.neuron_info(ds, n); col = COLORS[i % len(COLORS)]
                nd = dict(id=str(n), type=t or "", side=sd or "", instance=t or "", superclass=scl.get(str(n)) or "",
                          sensory=is_sensory(scl.get(str(n))), color=col, out_all=int(outall.get(n, 0) or 0))
                sk = D.read_skeleton(ds, n)
                npath = os.path.join(HERE, "neurons", f"{ds}_{n}.json")
                if not os.path.exists(npath):
                    json.dump(lines_item("", D.FL.swc_polylines(sk, keep_every=1))["seg"], open(npath, "w"), separators=(",", ":"))
                lab = f"{i+1}. {t or '無型別'}{('（' + sd + '）') if sd else ''} {n}{'（感覺）' if nd['sensory'] else ''}"
                it = lines_item(lab, [], color=col, width=1.5); del it["seg"]; it["seg_src"] = f"neurons/{ds}_{n}.json"
                fib.append(it); nd["top"] = fibre_top(ds, sk); nodes.append(nd)
            for i in range(K - 1):
                b, x = ns[i], ns[i + 1]
                e_all = pr[(pr.pre == b) & (pr.post == x)]; e_bk = bk[(bk.b == b) & (bk.a == x)]
                nb = int(e_bk.n.sum()); oa = nodes[i]["out_all"]
                seg_st.append({mk for r in e_bk.roi for mk in stations(r)})
                back_top = [[r, round(v / nb, 3)] for r, v in e_bk.groupby("roi").n.sum().sort_values(ascending=False).head(3).items()] if nb else []
                c = None
                if nodes[i + 1]["sensory"]:
                    g = pp[(pp.pre == b) & (pp.body == x)].groupby("comp").n.sum()
                    ax, de = int(g.get("axon", 0)), int(g.get("dendrite", 0)); lk = int(g.get("linker", 0)); tot = int(g.sum())
                    c = dict(ax=ax, de=de, ot=tot - ax - de, lk=lk, cb=0, un=tot - ax - de - lk)
                segs.append(dict(n=int(e_all.n.sum()), back=nb, frac=(nb / oa if oa else None), back_top=back_top, comp=c))
                xyz, ot = D.synapse_pairs(ds, b, "pre")
                xyz = xyz[ot == x]
                if len(xyz):
                    xyz = np.unique(xyz, axis=0)
                    nonback = {roi_base(r) for r in set(e_all.roi) - set(e_bk.roi)}
                    isb = np.array([lab_base(r) not in nonback for r in region_names(ds, xyz)], bool) if nb else np.zeros(len(xyz), bool)
                    if isb.any():
                        synb.append(points_item(f"{i+1}→{i+2}：離心突觸 {nb} 個（點 {int(isb.sum())} 個）", xyz[isb], color=nodes[i]["color"], size=6.0, opacity=0.95))
                        allb.append(xyz[isb])
                    if (~isb).any():
                        syno.append(points_item(f"{i+1}→{i+2}：其他突觸（點 {int((~isb).sum())} 個）", xyz[~isb], color=nodes[i]["color"], size=2.5, opacity=0.35))
            fmt = lambda f: "—" if f is None else f"{f*100:.1f}%"
            pw = pathways(seg_st, last_sens=nodes[-1]["sensory"])
            auto[p["row"]] = ["、".join(pw) or "無（各段不在同一路徑逐段往前）", " → ".join(nd["type"] or "無型別" for nd in nodes),
                              "；".join(str(s["n"]) for s in segs), "；".join(str(s["back"]) for s in segs),
                              "；".join(fmt(s["frac"]) for s in segs),
                              "；".join("、".join(f"{r} {v*100:.0f}%" for r, v in s["back_top"]) or "—" for s in segs)]
            groups = [{"name": "路徑上的神經元（纖維，依訊號方向編號）", "items": fib},
                      {"name": "離心突觸（大點，顏色跟送出的那顆神經元）", "items": synb},
                      {"name": "同一段的其他突觸（小淡點）", "items": syno},
                      {"name": "參考", "items": [{"src": f"shared/outline_{ds}.json", "idx": 0}]}]
            groups.append(regions_group(ds, np.vstack(allb) if allb else np.zeros((0, 3))))
            title = f"{p['pid']}　{p['name']}"
            write_scene(os.path.join(HERE, "views", f"{p['pid']}.json"), title, groups, up=D.DS[ds]["up"], front=D.DS[ds]["front"])
            ix[p["pid"]] = dict(id=p["pid"], name=p["name"], note=p["note"], title=title, dataset=D.DS[ds]["label"], ds=ds, comp_src="skeleton",
                                date=str(datetime.date.today()), nodes=nodes, segs=segs, pathways=pw)
            print(f"畫面 {p['pid']}（{auto[p['row']][0]}）：{auto[p['row']][1]}，各段突觸 {auto[p['row']][2]}，離心 {auto[p['row']][3]}", flush=True)
    trees = [v for v in ix.values() if v.get("kind") == "tree"]
    order = [p["pid"] for p in paths_all]
    json.dump([ix[k] for k in order if k in ix] + trees, open(INDEX, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    import openpyxl, shutil
    shutil.copy(XLSX, XLSX.replace(".xlsx", ".bak.xlsx"))
    wb = openpyxl.load_workbook(XLSX); ws = wb["路徑"]; hdr = [c.value for c in ws[1]]
    for r, vals in auto.items():
        for h, v in zip(AUTO, vals):
            if h in hdr:
                ws.cell(r, hdr.index(h) + 1, v)
    wb.save(XLSX); print("xlsx 自動欄已更新")


if __name__ == "__main__":
    main()
