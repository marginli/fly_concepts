#!/usr/bin/env python3
"""小鼠腦區分法一覽：從 Allen CCFv3（2017 版）的腦區樹與標註體積，產生 regions.json。

用法（需要 numpy、pandas、pynrrd，例如鼠腦專案的 .venv）：
  /home/wanju/work/mouse_lpu/.venv/bin/python make.py
讀的檔案（都在鼠腦 LPU 專案 /home/wanju/work/mouse_lpu）：
  m0/atlas_ccf2017/structure_graph_1.json        Allen 腦區樹（1,327 個節點）
  m0/atlas_ccf2017/annotation_25.nrrd             CCFv3 2017 標註體積，25 µm
  m0/atlas_ccf2017/structure_set_2.json           Allen「Mouse - Coarse」12 大區
  m0/atlas_ccf2017/structure_set_687527945.json   Allen「Mouse Connectivity - Summary」
  m0/atlas_ccf2017/summary_structures_167587189.json  Allen「Brain – Summary Structures」316 區
  m8/b/map.csv、m8/b/regions_summary.csv          本專案的「摘要分區往上一層」101 區
  m8/s、m8/a 與 m7 的結果                          鼠腦 LPU 第 1 版的判定（LPU／hub／兩者皆非）
"""
import json, os
import numpy as np, pandas as pd, nrrd

P = '/home/wanju/work/mouse_lpu'; A = f'{P}/m0/atlas_ccf2017/'
HERE = os.path.dirname(os.path.abspath(__file__))

# 常用中文名（只列報告與本頁提到的；其他區只給 Allen 英文全名）
ZH = {
 'grey': '灰質（全部腦區）', 'root': '全腦', 'CH': '大腦', 'BS': '腦幹', 'CB': '小腦', 'CTX': '大腦皮質', 'CNU': '大腦核',
 'IB': '間腦', 'HB': '後腦', 'CTXpl': '皮質板', 'Isocortex': '等皮質（新皮質）', 'OLF': '嗅區', 'HPF': '海馬結構',
 'CTXsp': '皮質板下', 'STR': '紋狀體', 'PAL': '蒼白球', 'TH': '丘腦', 'HY': '下視丘', 'MB': '中腦', 'P': '橋腦', 'MY': '延腦',
 'HIP': '海馬區', 'CA': '海馬角（CA 區）', 'CA1': '海馬 CA1 區', 'CA2': '海馬 CA2 區', 'CA3': '海馬 CA3 區', 'DG': '齒狀迴',
 'RHP': '海馬旁區', 'ENT': '內嗅皮質', 'ENTm': '內嗅皮質內側區', 'ENTl': '內嗅皮質外側區', 'SUB': '下托', 'ProS': '前下托',
 'PRE': '前下托旁（presubiculum）', 'POST': '後下托', 'PAR': '旁下托',
 'SS': '體感覺皮質', 'SSp': '初級體感覺皮質', 'SSs': '輔助體感覺皮質', 'SSp-bfd': '初級體感覺皮質桶狀區',
 'SSp-m': '初級體感覺皮質口部區', 'SSp-tr': '初級體感覺皮質軀幹區', 'SSp-ll': '初級體感覺皮質下肢區',
 'SSp-ul': '初級體感覺皮質上肢區', 'SSp-n': '初級體感覺皮質鼻部區', 'SSp-un': '初級體感覺皮質未指定區',
 'MO': '運動皮質', 'MOp': '初級運動皮質', 'MOs': '次級運動皮質', 'VIS': '視覺皮質', 'VISp': '初級視覺皮質',
 'AUD': '聽覺皮質', 'RSP': '壓後皮質', 'RSPd': '背側壓後皮質', 'RSPv': '腹側壓後皮質', 'ACA': '前扣帶皮質',
 'AI': '無顆粒島葉皮質', 'PL': '前邊緣皮質', 'ILA': '下邊緣皮質', 'ORB': '眼眶皮質', 'TEa': '顳聯合皮質', 'PTLp': '後頂葉聯合皮質',
 'STRd': '背側紋狀體', 'STRv': '腹側紋狀體', 'CP': '尾殼核', 'ACB': '依核', 'OT': '嗅結節', 'LS': '外側隔', 'LSr': '外側隔吻側部',
 'sAMY': '杏仁核紋狀體樣部', 'CEA': '中央杏仁核', 'SI': '無名質', 'MEZ': '下視丘內側區', 'LZ': '下視丘外側區',
 'LHA': '下視丘外側區（LHA）', 'ARH': '弓狀核', 'PVH': '室旁核', 'AHN': '下視丘前核', 'TU': '結節區', 'ME': '正中隆起',
 'MBmot': '中腦運動相關區', 'MBsen': '中腦感覺相關區', 'SCs': '上丘感覺部', 'PAG': '導水管周圍灰質', 'SNr': '黑質網狀部',
 'VPM': '腹後內側核', 'VPL': '腹後外側核', 'LGd': '外側膝狀體背側核', 'MD': '背內側核', 'RT': '網狀核',
 'MOB': '主嗅球', 'AOB': '副嗅球', 'PIR': '梨狀皮質', 'CLA': '屏狀核', 'fiber tracts': '纖維束（白質）',
}

def load(f):
    d = json.load(open(A + f)); return d['msg'] if isinstance(d, dict) and 'msg' in d else d

def main():
    g = load('structure_graph_1.json')[0]
    nodes = {}
    def walk(n, par, path):
        nodes[n['id']] = dict(id=n['id'], acr=n['acronym'], name=n['name'], parent=par, path=path + [n['acronym']],
                              kids=[c['id'] for c in n.get('children', [])])
        for c in n.get('children', []): walk(c, n['id'], path + [n['acronym']])
    walk(g, None, [])
    a2id = {v['acr']: k for k, v in nodes.items()}
    major = {x['id'] for x in load('structure_set_2.json')}
    summ = {x['id'] for x in load('summary_structures_167587189.json')}
    conn = {x['id'] for x in load('structure_set_687527945.json')}
    bmap = pd.read_csv(f'{P}/m8/b/regions_summary.csv')
    lev101 = {a2id[x] for x in bmap[bmap.kind == 'grey'].acronym if x in a2id}
    # 標註體積：每個最細標籤的體積，往上加給所有祖先（兩側合計）
    ann, _ = nrrd.read(A + 'annotation_25.nrrd'); u, c = np.unique(ann, return_counts=True)
    vox = {int(k): int(v) for k, v in zip(u, c) if k}
    vol = {k: 0 for k in nodes}
    for k, v in vox.items():
        for acr in nodes[k]['path']: vol[a2id[acr]] += v
    # 鼠腦 LPU 第 1 版判定
    def verdict(level, tp):
        r = pd.read_csv(f'{P}/m8/{level}/region_ln.csv'); df = pd.read_csv(tp)
        cnt = df.tract_b.value_counts(); big = set(cnt.index[cnt >= 3]); d = df[df.tract_b.isin(big)]
        keys = set(d.A) | set(d.B)
        return {row.acronym: ('LPU' if row['ln_k0.55'] >= 10 else ('hub' if row['index'] * 2 in keys else '兩者皆非'))
                for _, row in r.iterrows()}
    v328 = verdict('s', f'{P}/m7/tract_paths.csv.gz'); vfin = verdict('a', f'{P}/m8/a/m7/tract_paths.csv.gz')
    amap = pd.read_csv(f'{P}/m8/a/map.csv'); old = pd.read_csv(f'{P}/m2/regions_summary.csv')
    grp = dict(zip(old.acronym, amap.set_index('old').new_acronym.reindex(old['index']).values))
    out = []
    for k, n in nodes.items():
        p = n['path']; isgrey = 'grey' in p
        if not (isgrey or n['acr'] in ('root', 'fiber tracts')): continue
        mj = next((x for x in p if a2id[x] in major), '')
        e = dict(acr=n['acr'], name=n['name'], zh=ZH.get(n['acr'], ''), parent=nodes[n['parent']]['acr'] if n['parent'] else '',
                 path=p, depth=len(p) - 1, nkids=len(n['kids']), major=mj, vol=round(vol[k] * 25**3 / 1e9, 3),
                 s12=k in major, s101=k in lev101, s293=k in conn, s316=k in summ, fine=k in vox)
        un = n['acr'] + '-unassigned'
        if un in v328: e['unassigned'] = round(vox.get(k, 0) * 25**3 / 1e9, 3)
        for acr in [n['acr'], un]:
            if acr in v328:
                e.setdefault('lpu', []).append(dict(r=acr, v328=v328[acr], group=grp.get(acr, acr), vfin=vfin.get(grp.get(acr, acr), '')))
        out.append(e)
    S = dict(n_nodes=len(nodes), n_grey=sum(1 for n in nodes.values() if 'grey' in n['path']), n_annot=len(vox),
             n_annot_grey=sum(1 for k in vox if 'grey' in nodes[k]['path']), n12=len(major), n293=len(conn), n316=len(summ),
             n101=len(lev101) + 13, depth_counts={})
    for n in nodes.values():
        if 'grey' in n['path']: d = len(n['path']) - 1; S['depth_counts'][d] = S['depth_counts'].get(d, 0) + 1
    json.dump(dict(stats=S, regions=out), open(f'{HERE}/regions.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(json.dumps(S, ensure_ascii=False)); print('regions', len(out), os.path.getsize(f'{HERE}/regions.json') // 1024, 'KB')

if __name__ == '__main__':
    main()
