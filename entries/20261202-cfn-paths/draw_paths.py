#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""離心路徑畫板：依 MB/centrifugal_neuron/paths/cfn_paths.xlsx 的「路徑」工作表，把每一條路徑畫成 3D 畫面。

每列一條路徑：神經元編號（MaleCNS bodyId，依訊號方向，用 → 分隔）。每一段＝前一顆送給後一顆的全部突觸；
其中「離心突觸」依 centrifugal_station 報告的定義 1–3（X=70%、接收方至少 5 個輸出）。12-15 起用新主名單的規則（SAD 寬鬆版，2,749 顆；資料 data_def3_v1210_novis5_sadx/back_pairs70_minA5.parquet）。
用法（在本資料夾）：python3 draw_paths.py            # 全部重畫，並把 xlsx 的「自動」欄重算覆寫（原檔先備份成 .bak.xlsx）
                   python3 draw_paths.py --only P3   # 只畫某幾條（逗號分隔），自動欄仍全部重算
輸出：views/<編號>.json（引用 neurons/、shared/ 的共用檔）、views.json。本程式只畫 MaleCNS 的列；
12-13 起「資料集」欄是 FlyWire／BANC 的列由 draw_paths_ds.py 畫，這裡保留它們在 views.json 的項目。
"""
import argparse, datetime, json, os, re, shutil, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
import flyds as D                                  # noqa: E402
import regions   # noqa: E402  12-09 MaleCNS 腦區底圖
from flylib import mesh_item, lines_item, points_item, write_scene   # noqa: E402

CFN = "/home/wanjuli/claude_yilan/MB/centrifugal_neuron"
XLSX = f"{CFN}/paths/cfn_paths.xlsx"
VER = "data_def3_v1210_novis5_sadx"   # 12-15 新主名單（2,749 顆）；舊版是 data_def3（數字）＋ data_chain（離心突觸）
SYN = "/mnt/sda1/work1/male_cns/raw/flat-connectome/syn-partners-male-cns-v1.0-minconf-0.5-traced-only.feather"
COLORS = ["#d62728", "#1f77b4", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2", "#17becf",
          "#bcbd22", "#393b79", "#ad494a", "#637939", "#7b4173", "#3182bd", "#e6550d"]
INDEX = os.path.join(HERE, "views.json")
AUTO = ["感覺路徑（自動）", "型別（自動）", "各段突觸總數（自動）", "各段離心突觸數（自動）", "各段離心突觸占送出方全身輸出（自動）", "各段離心突觸最多的腦區（自動）"]
is_sensory = lambda sc: "sensory" in str(sc or "")
# 站別（同 centrifugal_station 報告 2.1、2.3；與 MB/centrifugal_neuron/scripts/chain_station.py 相同）
ST = {"視覺": ({"LA": 1, "ME": 2, "AME": 2, "LO": 3, "LOP": 3}, 4), "嗅覺": ({"AL": 1, "CA": 2, "LH": 2}, 3), "聽覺與機械感覺": ({"SAD": 1, "WED": 2}, 3)}
_base = lambda r: r[:-3] if r[-3:] in ("(L)", "(R)") else r
QUAL = set()   # 12-15 SAD 寬鬆版：SAD 的突觸只有接收方是感覺神經元或 AMMC*/SAD*/WED* 型別時才算聽覺與機械第 1 站（main() 填入）
def stations(r, a=None):
    """一個腦區在各感覺路徑的站（明列＝只那條；GNG/PRW＝只算視覺第 4 站；其他＝各路徑最後一站）。
    SAD 且接收方 a 不合格：不屬聽覺與機械任何一站，算視覺、嗅覺最後一站（同 chain_station.py）。"""
    b = _base(r)
    if b == "SAD" and a is not None and QUAL and a not in QUAL:
        return [("視覺", ST["視覺"][1]), ("嗅覺", ST["嗅覺"][1])]
    for m, (d, last) in ST.items():
        if b in d:
            return [(m, d[b])]
    if b in ("GNG", "PRW"):
        return [("視覺", 4)]
    return [(m, last) for m, (d, last) in ST.items()]
def pathways(seg_st, last_sens=False):
    """seg_st：每段一個集合 {(路徑, 站)}。回傳能讓各段的站在同一路徑一段比一段前面的路徑。
    last_sens：最後一段的接收方是感覺神經元時（規則 B），這一段的站可以等於上一段。"""
    ok = []
    for m in ST:
        prev = [99]
        for j, S in enumerate(seg_st):
            ks = sorted({k for mm, k in S if mm == m})
            # 這一段可選的站：比上一段可選的最大站小（規則 B：最後一段送給感覺神經元時可以相等）
            eq = last_sens and j == len(seg_st) - 1
            ks = [k for k in ks if (k <= max(prev) if eq else k < max(prev))]
            if not ks:
                break
            prev = ks
        else:
            ok.append(m)
    return ok


def read_paths():
    import openpyxl
    ws = openpyxl.load_workbook(XLSX)["路徑"]
    hdr = [c.value for c in ws[1]]
    out = []
    for r in range(2, ws.max_row + 1):
        row = {h: ws.cell(r, j + 1).value for j, h in enumerate(hdr) if h}
        pid = str(row.get("編號") or "").strip()
        ids = [int(x) for x in re.findall(r"\d+", str(row.get("神經元編號（依訊號方向，用 → 分隔）") or ""))]
        ds = {"FlyWire": "fw", "BANC": "banc"}.get(str(row.get("資料集") or "").strip(), "mcns")   # 12-13 空白＝MaleCNS
        if pid and len(ids) >= 2:
            out.append(dict(pid=pid, name=str(row.get("名稱") or ""), note=str(row.get("備註") or ""), ids=ids, row=r, ds=ds))
        elif pid or ids:
            print(f"第 {r} 列略過：編號或神經元編號不完整（至少兩顆）")
    return out, hdr


def edge_synapses(edges):
    """一次掃過 syn-partners：每條 (pre, post) 的突觸位置（管線框，取接收端 post 點）與所在腦區（primary_post）。"""
    import pyarrow as pa, pyarrow.compute as pc, pyarrow.ipc as ipc
    fr = json.load(open(f"{D.CMU}/A1_maleCNS/mcns/d03_mcns/frame.json"))
    want = set(edges)
    pres = pa.array(sorted({a for a, _ in edges}), pa.int64())
    r = ipc.open_file(pa.memory_map(SYN))
    out = {e: ([], []) for e in edges}
    cols = ["body_pre", "body_post", "x_post", "y_post", "z_post", "primary_post"]
    N = r.num_record_batches
    for i in range(N):
        b = r.get_batch(i).select(cols)
        b = b.filter(pc.is_in(b.column("body_pre"), value_set=pres))
        if b.num_rows:
            pr, po = b.column(0).to_numpy(), b.column(1).to_numpy()
            xyz = np.stack([b.column(c).to_numpy() for c in cols[2:5]], 1)
            roi = b.column(5).to_pylist()
            for k in range(len(pr)):
                e = (int(pr[k]), int(po[k]))
                if e in want:
                    out[e][0].append(xyz[k]); out[e][1].append(roi[k])
        if i % 200 == 0:
            print(f"  讀突觸 第 {i}/{N} 批", flush=True)
    sh = np.array(fr["shift_um"])
    conv = lambda v: ((np.array(v, float) * fr["swc_voxel_nm"] / 1000.0)[:, fr["perm"]] + sh).astype(np.float32) if v else np.zeros((0, 3), np.float32)
    for e, v in out.items():
        EDGE_RAW[e] = np.array(v[0], np.int64).reshape(-1, 3)
    return {e: (conv(v[0]), v[1]) for e, v in out.items()}


EDGE_RAW = {}   # (pre, post) → 突觸接收端原始座標（syn-partners x/y/z_post），給 edge_comp 對部位用
PTS = "/mnt/sda1/work1/male_cns/raw/flat-connectome/syn-points-male-cns-v1.0-minconf-0.5.feather"
COMP_CACHE = os.path.expanduser("~/.cache/fly_concepts/cfn_comp_cache.json")


def edge_comp(edges):
    """12-09 每條 (pre, post) 的每個突觸落在接收方 MaleCNS 哪個部位（syn-points 的 compartment：axon／dendrite／linker…）。
    用 (x, y, z, 接收方) 對上 syn-points 的 PostSyn 點；對不到記 no_point。結果快取，沒算過的邊才掃 syn-points（約數分鐘）。"""
    import pyarrow as pa, pyarrow.compute as pc, pyarrow.ipc as ipc
    cache = json.load(open(COMP_CACHE)) if os.path.exists(COMP_CACHE) else {}
    need = [e for e in edges if f"{e[0]}-{e[1]}" not in cache]
    if need:
        key = lambda x, y, z, b: (x.astype(np.int64) | (y.astype(np.int64) << 21) | (z.astype(np.int64) << 42), b)
        bodies = sorted({a for _, a in need})
        lut = {}
        r = ipc.open_file(pa.memory_map(PTS)); N = r.num_record_batches
        bs = pa.array(bodies, pa.int64())
        for i in range(N):
            b = r.get_batch(i).select(["x", "y", "z", "kind", "body", "compartment"])
            b = b.filter(pc.and_(pc.is_in(b.column("body"), value_set=bs), pc.equal(b.column("kind").cast(pa.string()), "PostSyn")))
            if b.num_rows:
                k, bd = key(b.column("x").to_numpy(), b.column("y").to_numpy(), b.column("z").to_numpy(), b.column("body").to_numpy())
                for kk, bb, cc in zip(k, bd, b.column("compartment").cast(pa.string()).to_pylist()):
                    lut[(int(bb), int(kk))] = cc
            if i % 200 == 0:
                print(f"  讀突觸部位 第 {i}/{N} 批", flush=True)
        for e in need:
            raw = EDGE_RAW.get(e, np.zeros((0, 3), np.int64))
            k = raw[:, 0] | (raw[:, 1] << 21) | (raw[:, 2] << 42)
            cache[f"{e[0]}-{e[1]}"] = [lut.get((e[1], int(x)), "no_point") for x in k]
        os.makedirs(os.path.dirname(COMP_CACHE), exist_ok=True)
        json.dump(cache, open(COMP_CACHE, "w"))
    return {e: cache[f"{e[0]}-{e[1]}"] for e in edges}


def comp_count(comps, mask):
    c = [x for x, m in zip(comps, mask) if m]
    return dict(ax=sum(x == "axon" for x in c), de=sum(x == "dendrite" for x in c), ot=sum(x not in ("axon", "dendrite") for x in c),
                lk=sum(x == "linker" for x in c), cb=sum(x == "cell-body-fiber" for x in c),
                un=sum(x not in ("axon", "dendrite", "linker", "cell-body-fiber") for x in c))   # 12-09 其他再拆：連接段／細胞體纖維／沒有標


def fibre_top(a):
    ids = a[:, 0].astype(np.int64); par = a[:, 6].astype(np.int64); xyz = a[:, 2:5]
    row = {i: k for k, i in enumerate(ids)}
    ck = np.array([k for k in range(len(a)) if par[k] in row], int)
    if not len(ck):
        return []
    pk = np.array([row[par[k]] for k in ck], int)
    nm = D.mcns_cns_region_names((xyz[ck] + xyz[pk]) / 2); w = np.linalg.norm(xyz[ck] - xyz[pk], axis=1)
    c = {}
    for n, x in zip(nm, w):
        if n:
            c[n] = c.get(n, 0) + x
    s = sum(c.values())
    return [[n, round(v / s, 3)] for n, v in sorted(c.items(), key=lambda t: -t[1])[:3]] if s else []


def roi_top(rois):
    c = {}
    for x in rois:
        c[x or "未分區"] = c.get(x or "未分區", 0) + 1
    s = sum(c.values())
    return [[n, round(v / s, 3)] for n, v in sorted(c.items(), key=lambda t: -t[1])[:3]] if s else []


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default="")
    a = ap.parse_args()
    paths_all, hdr = read_paths()
    paths = [p for p in paths_all if p["ds"] == "mcns"]
    if not paths:
        print("xlsx 裡沒有可畫的路徑"); return
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    edges = sorted({(p["ids"][i], p["ids"][i + 1]) for p in paths for i in range(len(p["ids"]) - 1)})
    print(f"{len(paths)} 條路徑、{len(edges)} 段；讀突觸……", flush=True)
    esyn = edge_synapses(edges)
    ecomp = edge_comp(edges)
    bp = pd.read_parquet(f"{CFN}/{VER}/back_pairs70_minA5.parquet")
    bp = bp[bp.b.isin({e[0] for e in edges}) & bp.a.isin({e[1] for e in edges})]
    back = {(int(b), int(x), r) for b, x, r in zip(bp.b, bp.a, bp.roi)}
    outall = pd.read_parquet(f"{CFN}/{VER}/def3_counts_minA5.parquet").out_all
    ann = D.annotations("mcns")
    QUAL.update(int(i) for i, sc, t in zip(ann["id"], ann["superclass"], ann["type"]) if is_sensory(sc) or str(t or "").startswith(("AMMC", "SAD", "WED")))
    scl = dict(zip(ann["id"].astype(str), ann["superclass"])); inst = dict(zip(ann["id"].astype(str), ann["instance"]))
    bv, bf = D.outline_mesh("mcns"); vv, vf = D.mcns_vnc_mesh()
    os.makedirs(os.path.join(HERE, "shared"), exist_ok=True)
    json.dump([mesh_item("腦輪廓", bv, bf, color="#999999", opacity=0.05, ref=True),
               mesh_item("腹神經索輪廓", vv, vf, color="#999999", opacity=0.05, ref=True)],
              open(os.path.join(HERE, "shared", "outline.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    ix = {v["id"]: v for v in (json.load(open(INDEX, encoding="utf-8")) if os.path.exists(INDEX) else [])}
    trees = [v for v in ix.values() if v.get("kind") == "tree"]               # 加總樹由 draw_trees.py 管，這裡原樣保留
    ix = {k: v for k, v in ix.items() if k in {p["pid"] for p in paths_all}}  # xlsx 刪掉的路徑，網頁也拿掉（FlyWire／BANC 列原樣保留）
    auto = {}
    for p in paths:
        ns = p["ids"]; K = len(ns)
        nodes, fib, synb, syno, segs, seg_st = [], [], [], [], [], []
        for i, n in enumerate(ns):
            t, sd = D.neuron_info("mcns", n)
            col = COLORS[i % len(COLORS)]
            nd = dict(id=n, type=t or "", side=sd or "", instance=inst.get(str(n)) or "", superclass=scl.get(str(n)) or "",
                      sensory=is_sensory(scl.get(str(n))), color=col, out_all=int(outall.get(n, 0) or 0))
            if p["pid"] in only or not only:
                sk = D.read_skeleton("mcns", n)
                npath = os.path.join(HERE, "neurons", f"{n}.json")
                if not os.path.exists(npath):
                    os.makedirs(os.path.dirname(npath), exist_ok=True)
                    json.dump(lines_item("", D.FL.swc_polylines(sk, keep_every=1))["seg"], open(npath, "w"), separators=(",", ":"))
                lab = f"{i+1}. {t or '無型別'}{('（' + sd + '）') if sd else ''} {n}{'（感覺）' if nd['sensory'] else ''}"
                it = lines_item(lab, [], color=col, width=1.5); del it["seg"]; it["seg_src"] = f"neurons/{n}.json"
                fib.append(it); nd["top"] = fibre_top(sk)
            nodes.append(nd)
        for i in range(K - 1):
            e = (ns[i], ns[i + 1]); xyz, rois = esyn[e]
            isb = np.array([(e[0], e[1], r) in back for r in rois], bool) if len(rois) else np.zeros(0, bool)
            nb = int(isb.sum()); oa = nodes[i]["out_all"]
            seg_st.append({mk for r, f in zip(rois, isb) if f and r for mk in stations(r, e[1])})
            segs.append(dict(n=len(rois), back=nb, frac=(nb / oa if oa else None), back_top=roi_top([r for r, f in zip(rois, isb) if f]),
                             comp=comp_count(ecomp[e], isb)))
            if len(rois):
                if nb:
                    synb.append(points_item(f"{i+1}→{i+2}：離心突觸 {nb} 個", xyz[isb], color=nodes[i]["color"], size=6.0, opacity=0.95))
                if nb < len(rois):
                    syno.append(points_item(f"{i+1}→{i+2}：其他突觸 {len(rois)-nb} 個", xyz[~isb], color=nodes[i]["color"], size=2.5, opacity=0.35))
        fmt = lambda f: "—" if f is None else f"{f*100:.1f}%"
        pw = pathways(seg_st, last_sens=nodes[-1]["sensory"])
        auto[p["row"]] = ["、".join(pw) or "無（各段不在同一路徑逐段往前）"," → ".join(nd["type"] or "無型別" for nd in nodes),
                          "；".join(str(s["n"]) for s in segs), "；".join(str(s["back"]) for s in segs),
                          "；".join(fmt(s["frac"]) for s in segs),
                          "；".join("、".join(f"{r} {v*100:.0f}%" for r, v in s["back_top"]) or "—" for s in segs)]
        if only and p["pid"] not in only:
            continue
        groups = [{"name": "路徑上的神經元（纖維，依訊號方向編號）", "items": fib},
                  {"name": "離心突觸（大點，顏色跟送出的那顆神經元）", "items": synb},
                  {"name": "同一段的其他突觸（小淡點）", "items": syno},
                  {"name": "參考", "items": [{"src": "shared/outline.json", "idx": 0}, {"src": "shared/outline.json", "idx": 1}]}]
        groups.append(regions.group(groups))   # 12-09 預設只開離心突觸所在腦區
        title = f"{p['pid']}　{p['name']}"
        os.makedirs(os.path.join(HERE, "views"), exist_ok=True)
        write_scene(os.path.join(HERE, "views", f"{p['pid']}.json"), title, groups, up=D.DS["mcns"]["up"], front=D.DS["mcns"]["front"])
        ix[p["pid"]] = dict(id=p["pid"], name=p["name"], note=p["note"], title=title, dataset=D.DS["mcns"]["label"],
                            date=str(datetime.date.today()), nodes=nodes, segs=segs, pathways=pw)
        print(f"畫面 {p['pid']}（{auto[p['row']][0]}）：{auto[p['row']][1]}，離心突觸 {auto[p['row']][3]}", flush=True)
    order = [p["pid"] for p in paths_all]
    json.dump([ix[k] for k in order if k in ix] + trees, open(INDEX, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 自動欄寫回 xlsx（先備份）
    import openpyxl
    shutil.copy(XLSX, XLSX.replace(".xlsx", ".bak.xlsx"))
    wb = openpyxl.load_workbook(XLSX); ws = wb["路徑"]
    hdr = [c.value for c in ws[1]]
    for r, vals in auto.items():
        for h, v in zip(AUTO, vals):
            if h in hdr:
                ws.cell(r, hdr.index(h) + 1, v)
    wb.save(XLSX); print("xlsx 自動欄已更新")


if __name__ == "__main__":
    main()
