#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""離心路徑畫板：加總 % 樹。依 cfn_paths.xlsx 的「加總樹」工作表，從起點往感覺端展開，每層挑收到最多離心突觸的幾顆。
樹的計算在 MB/centrifugal_neuron/scripts/sum_tree.py（build_tree）。用法：python3 draw_trees.py [--only T1,T2]
輸出 views/<編號>.json，並把 kind="tree" 的項目寫進 views.json（路徑項目不動）；xlsx「加總樹」的自動欄重算覆寫。"""
import argparse, datetime, json, os, sys
import numpy as np, openpyxl
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, "/home/wanjuli/claude_yilan/MB/centrifugal_neuron/scripts")
import draw_paths as P                                   # noqa: E402
from draw_paths import D, lines_item, points_item, write_scene   # noqa: E402
os.environ.setdefault("CFN_VER", P.VER)   # 12-15 樹也用新主名單（2,749 顆）
import regions; import sum_tree as T                                     # noqa: E402

COLORS = P.COLORS + ["#31a354"]
SHEET = "加總樹"
AUTO = ["起點型別（自動）", "能維持的加總 %（自動）", "各層神經元（自動）", "各層沒畫到的（自動）"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); a = ap.parse_args()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    wb = openpyxl.load_workbook(P.XLSX); ws = wb[SHEET]; hdr = [c.value for c in ws[1]]
    rows = []
    for r in range(2, ws.max_row + 1):
        v = {h: ws.cell(r, j + 1).value for j, h in enumerate(hdr) if h}
        if v.get("編號") and v.get("起點（bodyId）"):
            rows.append(dict(row=r, tid=str(v["編號"]).strip(), name=str(v.get("名稱") or ""), note=str(v.get("備註") or ""),
                             root=int(str(v["起點（bodyId）"]).strip()), pw=str(v["感覺路徑（視覺／嗅覺／聽覺與機械感覺）"]).strip(),
                             L=int(v["段數"]), cap=int(v.get("每層最多幾顆") or 5)))
    ann = D.annotations("mcns")
    P.QUAL.update(int(i) for i, sc, t in zip(ann["id"], ann["superclass"], ann["type"]) if P.is_sensory(sc) or str(t or "").startswith(("AMMC", "SAD", "WED")))
    scl = dict(zip(ann["id"].astype(str), ann["superclass"]))
    ix = json.load(open(P.INDEX, encoding="utf-8")) if os.path.exists(P.INDEX) else []
    keep_ids = {t["tid"] for t in rows}
    ix = [v for v in ix if v.get("kind") != "tree" or v["id"] in keep_ids]
    auto = {}
    trees = {}
    for t in rows:
        print(f"{t['tid']}：計算樹……", flush=True)
        trees[t["tid"]] = T.build_tree(t["root"], t["pw"], t["L"], t["cap"])
    edges = sorted({(e["b"], e["a"]) for tr in trees.values() for e in tr["edges"]})
    esyn = P.edge_synapses(edges) if edges else {}
    ecomp = P.edge_comp(edges) if edges else {}   # 12-09 突觸落在接收方的部位
    for t in rows:
        tr = trees[t["tid"]]; m = T.PW[t["pw"]]; mname = {"視覺": "視覺", "嗅覺": "嗅覺", "機械": "聽覺與機械感覺"}[m]
        nodes, fib, synb = [], [], []
        col = {}
        for li, layer in enumerate(tr["layers"]):
            for nd in layer:
                i = len(nodes); c = COLORS[i % len(COLORS)]; col[nd["id"]] = c
                tname, sd = D.neuron_info("mcns", nd["id"])
                node = dict(id=nd["id"], layer=li, k_in=nd["k_in"], type=tname or "", side=sd or "", color=c,
                            superclass=scl.get(str(nd["id"])) or "", sensory=P.is_sensory(scl.get(str(nd["id"]))),
                            out_all=int(T.OUT.get(nd["id"], 0) or 0), handoff_n=nd.get("handoff_n"), handoff_f=nd.get("handoff_f"))
                if not only or t["tid"] in only:
                    sk = D.read_skeleton("mcns", nd["id"])
                    npath = os.path.join(HERE, "neurons", f"{nd['id']}.json")
                    if not os.path.exists(npath):
                        json.dump(lines_item("", D.FL.swc_polylines(sk, keep_every=1))["seg"], open(npath, "w"), separators=(",", ":"))
                    it = lines_item(f"第 {li} 層 {tname or '無型別'}{('（' + sd + '）') if sd else ''} {nd['id']}", [], color=c, width=1.5)
                    del it["seg"]; it["seg_src"] = f"neurons/{nd['id']}.json"; fib.append(it)
                    node["top"] = P.fibre_top(sk)
                nodes.append(node)
        name = {n["id"]: (n["type"] or str(n["id"])) for n in nodes}
        for e in tr["edges"]:
            xyz, rois = esyn[(e["b"], e["a"])]
            sel = np.array([bool(r) and any(mm == mname and k == e["k"] for mm, k in P.stations(r, e["a"])) for r in rois], bool) if len(rois) else np.zeros(0, bool)
            # 只畫落在這一段指定站的離心突觸
            e["shown"] = int(sel.sum())
            e["comp"] = P.comp_count(ecomp[(e["b"], e["a"])], sel)
            if sel.any():
                synb.append(points_item(f"{name[e['b']]}→{name[e['a']]}：{e['n']} 個", xyz[sel], color=col[e["b"]], size=5.0, opacity=0.9))
        auto[t["row"]] = [nodes[0]["type"] or "無型別", f"{tr['X']*100:.2f}%",
                          "；".join("第 %d 層：" % li + "、".join(name[nd["id"]] for nd in layer) for li, layer in enumerate(tr["layers"])),
                          "；".join(f"第 {i+1} 層另 {r['n_more']} 顆、{r['syn_more']} 個突觸" for i, r in enumerate(tr["rest"]))]
        if only and t["tid"] not in only:
            continue
        groups = [{"name": "樹上的神經元（纖維，依層編號）", "items": fib},
                  {"name": "各段離心突觸（顏色跟送出的那顆神經元）", "items": synb},
                  {"name": "參考", "items": [{"src": "shared/outline.json", "idx": 0}, {"src": "shared/outline.json", "idx": 1}]}]
        groups.append(regions.group(groups))   # 12-09 預設只開離心突觸所在腦區
        title = f"{t['tid']}　{t['name']}"
        write_scene(os.path.join(HERE, "views", f"{t['tid']}.json"), title, groups, up=D.DS["mcns"]["up"], front=D.DS["mcns"]["front"])
        ix = [v for v in ix if v["id"] != t["tid"]]
        ix.append(dict(id=t["tid"], kind="tree", name=t["name"], note=t["note"], title=title, dataset=D.DS["mcns"]["label"],
                       date=str(datetime.date.today()), pathways=[mname], L=t["L"], cap=t["cap"], X=tr["X"],
                       nodes=nodes, edges=tr["edges"], rest=tr["rest"]))
        print(f"畫面 {t['tid']}：{auto[t['row']][2]}", flush=True)
    json.dump(ix, open(P.INDEX, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r, vals in auto.items():
        for h, v in zip(AUTO, vals):
            if h in hdr:
                ws.cell(r, hdr.index(h) + 1, v)
    wb.save(P.XLSX); print("xlsx 加總樹自動欄已更新")


if __name__ == "__main__":
    main()
