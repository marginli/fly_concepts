"""12-09 MaleCNS 腦 80 區外形，共用檔 shared/regions.json；每個畫面加一組「MaleCNS 腦區」引用它。
左右同名腦區同色；淡色半透明，可在面板逐區開關。draw_paths.py、draw_trees.py 都用 group()。"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "lib"))
import flyds as D                                   # noqa: E402
from flylib import mesh_item                        # noqa: E402
PAL = ["#e07b39", "#3d7fc1", "#3c9d5d", "#8e7cc3", "#e0a939", "#7cc36a", "#d36b8f", "#5bb5c9",
       "#b5895a", "#9c6fd6", "#6f9c3d", "#c9604f"]
F = os.path.join(HERE, "shared", "regions.json")
NAMES = D.names("mcns")


# 12-09 滑鼠移上去顯示的名稱：代號＋英文全名（＋常用中文）＋左右
FULL = {"AL": "antennal lobe 嗅葉", "AME": "accessory medulla 副髓質", "AOTU": "anterior optic tubercle 前視結節",
        "ATL": "antler", "AVLP": "anterior ventrolateral protocerebrum", "BU": "bulb", "MB_CA": "calyx 蕈狀體萼",
        "CAN": "cantle", "CRE": "crepine", "EB": "ellipsoid body 橢圓體", "EPA": "epaulette", "FB": "fan-shaped body 扇形體",
        "FLA": "flange", "GNG": "gnathal ganglia", "GOR": "gorget", "IB": "inferior bridge", "ICL": "inferior clamp",
        "IPS": "inferior posterior slope", "LA": "lamina 視神經節板", "LAL": "lateral accessory lobe", "LH": "lateral horn 側角",
        "LO": "lobula 小葉", "LOP": "lobula plate 小葉板", "ME": "medulla 髓質", "NO": "noduli", "PB": "protocerebral bridge 原腦橋",
        "MB_PED": "pedunculus 蕈狀體柄", "PLP": "posterior lateral protocerebrum", "PRW": "prow",
        "PVLP": "posterior ventrolateral protocerebrum", "SAD": "saddle", "SCL": "superior clamp",
        "SIP": "superior intermediate protocerebrum", "SLP": "superior lateral protocerebrum",
        "SMP": "superior medial protocerebrum", "SPS": "superior posterior slope", "VES": "vest", "WED": "wedge",
        "MB_apL": "蕈狀體 α′ 葉", "MB_aL": "蕈狀體 α 葉", "MB_bpL": "蕈狀體 β′ 葉", "MB_bL": "蕈狀體 β 葉",
        "MB_gL": "蕈狀體 γ 葉", "AB": "asymmetrical body"}


def tip(n):
    b, sd = (n[:-2], n[-1]) if n[-2:] in ("_L", "_R") else (n, "")
    return f"{n}：{FULL.get(b, b)}" + ({"L": "（左）", "R": "（右）"}[sd] if sd else "")


def build():
    if os.path.exists(F):
        return
    base = sorted({n[:-2] if n[-2:] in ("_L", "_R") else n for n in NAMES})
    col = {b: PAL[i % len(PAL)] for i, b in enumerate(base)}
    items = []
    for n in NAMES:
        v, f = D.region_mesh("mcns", n, faces=1500)
        it = mesh_item(n, v, f, color=col[n[:-2] if n[-2:] in ("_L", "_R") else n], opacity=0.12, ref=True)
        it["tip"] = tip(n); items.append(it)
    os.makedirs(os.path.dirname(F), exist_ok=True)
    json.dump(items, open(F, "w"), ensure_ascii=False, separators=(",", ":"))


def used(groups):
    """畫面裡離心突觸點（組名含「離心突觸」、不含「其他」）所在的腦區名集合。"""
    import numpy as np
    from flylib import mcns_region_at
    pts = [np.asarray(it["p"], float).reshape(-1, 3) for g in groups if "離心突觸" in g["name"] and "其他" not in g["name"]
           for it in g["items"] if it.get("p")]
    return {r for r in mcns_region_at(np.vstack(pts)) if r} if pts else set()


def group(groups=None):
    """12-09：預設只顯示本畫面離心突觸所在的腦區，其他腦區列在面板、預設關。"""
    build()
    vis = used(groups) if groups is not None else set(NAMES)
    items = [{"src": "shared/regions.json", "idx": i} | ({} if n in vis else {"visible": False}) for i, n in enumerate(NAMES)]
    return {"name": f"MaleCNS 腦區（{len(NAMES)} 區，左右同名同色；預設只開離心突觸所在的 {len(vis)} 區）", "items": items}


if __name__ == "__main__":   # 把腦區組加到（或更新）現有畫面
    import glob
    for p in glob.glob(os.path.join(HERE, "views", "*.json")):
        s = json.load(open(p, encoding="utf-8"))
        s["groups"] = [x for x in s["groups"] if not x["name"].startswith("MaleCNS 腦區")]
        s["groups"].append(group(s["groups"]))
        json.dump(s, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("腦區檔", round(os.path.getsize(F) / 1e6, 2), "MB")
