"""LPU 之間的感覺流量 3D 頁（2026-12-24）：產生 data.json、mesh.json、ln.json，給 demo.html 讀。

資料：MaleCNS v1.0（traced-only、minconf 0.5）＋董人龍 MaleCNS LPU 正式版（2026-12-18，分割層）。
需要另一個專案已經算好的檔（這個程式不重算）：
- centrifugal_neuron/data_lpu_step2/unit_groups.csv：分割層單位 → 站（同一官方腦區切出的塊併成一站）
- centrifugal_neuron/data_lpu_step2/unit_counts.parquet：每顆神經元 × 單位的輸入、輸出突觸數
- centrifugal_neuron/data_lpu_mod/neuron_absorb.parquet：每顆神經元的五種感覺組成（往上游回溯，λ＝1）
- centrifugal_neuron/data_lpu_mod/lpu_modality_class.csv：51 站的感覺分類
流量（使用者 12-24 定「分感覺的流量」）：
- 非感覺神經元 n 從 A 站送到 B 站的流量＝（n 在 A 的輸入 ÷ n 在全部站與腹神經索的輸入）× n 在 B 的輸出突觸數 × n 的感覺組成。A≠B。
- 感覺神經元：從「感覺入口（種類, 側）」送到每一站的流量＝它在該站的輸出突觸數，全部算它自己的感覺。
- 腹神經索當一個節點，可送可收。
執行：/home/wanju/work/centrifugal_neuron/.venv/bin/python make.py（約 3 分鐘）。"""
import json, os, re, time
import numpy as np, pandas as pd
import pyarrow as pa, pyarrow.compute as pc, pyarrow.feather as F
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter
from skimage.measure import marching_cubes
import fast_simplification

t0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__)) + '/'
B = '/home/wanju/work/centrifugal_neuron/centrifugal_neuron/'
RL = B + 'data_lpu_rl/給團隊_MaleCNS_LPU結果_正式版_20261218/'
D = '/home/wanju/fly_data/male_cns/raw/flat-connectome/'
SK = '/home/wanju/fly_data/male_cns/skeletons_jrc2018u/'
MODS = ['視覺', '嗅覺', '聽覺與機械', '味覺', '其他']
MID_X = 387.5            # 中線（µm）；資料集左側在 x 大的那邊
rng = np.random.default_rng(0)
def say(*a): print(f'[{time.time()-t0:6.1f}s]', *a, flush=True)

# ---------- 站
GU = pd.read_csv(B + 'data_lpu_step2/unit_groups.csv')
CL = pd.read_csv(B + 'data_lpu_mod/lpu_modality_class.csv')
ST = list(CL.station)
u2g = dict(zip(GU.unit, GU.group))
U = pd.read_csv(RL + '1_單位清單_分割層.csv')
vnc_units = set(U.名字[U.區域 == '腹神經索'])

# ---------- 立體外形（小格地圖 → marching cubes → 減面）
z = np.load(RL + '3_小格地圖_2.5um.npz')
split = z['split']; names = [str(x) for x in z['split_names']]
org = z['origin_um'].astype(float); vox = float(z['voxel_um'])
id2g = np.zeros(len(names), np.int16)            # 編號 → 站序號＋1（0＝不是站）
for i, n in enumerate(names):
    g = u2g.get(n)
    if g in ST: id2g[i] = ST.index(g) + 1
G = id2g[split]
say('小格地圖', split.shape)

def mesh_of(mask, sigma, faces):
    idx = np.argwhere(mask); lo = np.maximum(idx.min(0) - 3, 0); hi = idx.max(0) + 4
    sub = gaussian_filter(mask[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]].astype(np.float32), sigma)
    sub = np.pad(sub, 1)
    v, f, _, _ = marching_cubes(sub, 0.5)
    v = (v - 1 + lo + 0.5) * vox + org
    if len(f) > faces:
        v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), 1 - faces / len(f))
    return v, f

meshes = {}; cent = {}; nvox = {}
for k, s in enumerate(ST):
    m = G == k + 1
    nvox[s] = int(m.sum())
    if nvox[s] == 0: say('沒有格子：', s); continue
    cent[s] = (np.argwhere(m).mean(0) + 0.5) * vox + org
    v, f = mesh_of(m, 1.0, 2500)
    meshes[s] = {'v': np.round(v * 10).astype(int).ravel().tolist(), 'f': f.astype(int).ravel().tolist()}
say('站的外形', len(meshes), '面數合計', sum(len(x['f']) // 3 for x in meshes.values()))
brain_ids = [i for i, n in enumerate(names) if n in set(U.名字[U.區域 == '腦'])]
allm = np.isin(split, brain_ids)          # 只用腦部的格子（小格地圖也含腹神經索）
ov, of = mesh_of(allm, 3.0, 6000)
brain_c = (np.argwhere(allm).mean(0) + 0.5) * vox + org
bpts = (np.argwhere(allm[::4, ::4, ::4]) * 4 + 0.5) * vox + org
say('全腦輪廓', len(of))

# ---------- 讀資料
ann = pd.read_feather(D + 'body-annotations-male-cns-v1.0-minconf-0.5.feather').set_index('bodyId')
sens = ann.superclass.fillna('').str.contains('sensory')
def spath(c, t):
    c, t = str(c), str(t)
    if c == 'visual' or t == 'HBeyelet': return '視覺'
    if c in ('olfactory', 'thermosensory', 'hygrosensory'): return '嗅覺'
    if t.startswith('JO') or c.startswith('mechano'): return '聽覺與機械'
    if c in ('gustatory', 'chemosensory'): return '味覺'
    return '其他'
smod = pd.Series([spath(c, t) for c, t in zip(ann['class'], ann.type)], index=ann.index)
X = pd.read_parquet(B + 'data_lpu_mod/neuron_absorb.parquet')[MODS]
d = pd.read_parquet(B + 'data_lpu_step2/unit_counts.parquet')
d['node'] = d.unit.map(lambda u: u2g.get(u) if u2g.get(u) in ST else ('腹神經索' if u in vnc_units else None))
d = d[d.node.notna()].groupby(['body', 'node'])[['n_in', 'n_out']].sum().reset_index()
d['sens'] = d.body.map(sens).fillna(False).astype(bool)
say('神經元×節點', len(d))

# ---------- 感覺神經元：入口 → 站
ds = d[d.sens & (d.n_out > 0) & d.node.isin(ST)].copy()
ds['mod'] = ds.body.map(smod)
cx = {s: cent[s][0] for s in cent}
ds['wx'] = ds.node.map(cx) * ds.n_out
side_x = ds.groupby('body').wx.sum() / ds.groupby('body').n_out.sum()
rs = ann.rootSide.reindex(side_x.index)
side = pd.Series(np.where(rs.isin(['L', 'R']), rs, np.where(side_x > MID_X, 'L', 'R')), index=side_x.index)
ds['src'] = ds['mod'] + '入口(' + ds.body.map(side) + ')'
E_s = ds.groupby(['src', 'node', 'mod']).n_out.sum().reset_index()

# ---------- 非感覺神經元：A → B
dn = d[~d.sens & d.body.isin(X.index)]
tin = dn.groupby('body').n_in.sum()
I = dn[dn.n_in > 0][['body', 'node', 'n_in']].copy(); I['fin'] = I.n_in / I.body.map(tin)
O_ = dn[dn.n_out > 0][['body', 'node', 'n_out']]
P = I.merge(O_, on='body', suffixes=('_a', '_b')); P = P[P.node_a != P.node_b]
w = (P.fin * P.n_out).values[:, None] * X.reindex(P.body).values
P = pd.concat([P[['node_a', 'node_b']].reset_index(drop=True), pd.DataFrame(w, columns=MODS)], axis=1)
E_n = P.groupby(['node_a', 'node_b'])[MODS].sum().reset_index()
say('站對', len(E_n), '流量合計', round(E_n[MODS].values.sum()))

edges = []
for r in E_n.itertuples(index=False):
    f = [float(getattr(r, m)) for m in MODS]
    if sum(f) >= 20: edges.append([r.node_a, r.node_b, [round(x, 1) for x in f]])
EW = E_s.pivot_table(index=['src', 'node'], columns='mod', values='n_out', fill_value=0).reindex(columns=MODS, fill_value=0)
for (src, node), row in EW.iterrows():
    if row.sum() >= 20: edges.append([src, node, [float(x) for x in row.values]])
say('畫出的連結（≥ 20）', len(edges))

# ---------- 節點位置
nodes = []
for r in CL.itertuples(index=False):
    if r.station not in cent: continue
    comp = [float(getattr(r, '組成_' + m)) for m in MODS]
    key = '多感覺匯集' if r.類別 == '多感覺匯集' else r.偏向
    nodes.append({'id': r.station, 'kind': 'station', 'label': r.標籤, 'color': key, 'cls': r.類別, 'bias': r.偏向,
                  'ratio': float(r.偏離比例), 'conc': float(r.集中度), 'comp': comp, 'pos': np.round(cent[r.station], 1).tolist()})
for src, g in E_s.groupby('src'):
    a = sum(cent[n] * w for n, w in zip(g.node, g.n_out)) / g.n_out.sum()
    # 入口放在正面平面上（只用左右、上下方向往外推，前後位置照該感覺的落點），左右至少分開一些
    v = a - brain_c; v[2] = 0; sgn = 1 if src.endswith('(L)') else -1
    ANG = {'視覺': 0, '聽覺與機械': 28, '味覺': 52, '其他': 72}      # 正面平面上往下幾度（示意位置，左右對稱）
    m0 = src.split('入口')[0]
    if m0 in ANG:
        th = np.radians(ANG[m0]); v = np.array([sgn * np.cos(th), np.sin(th), 0.0])   # y 往下為正
    else:
        v[0] += sgn * 0.35 * np.linalg.norm(v)
    u = v / np.linalg.norm(v)
    reach = ((bpts - brain_c) @ u).max()
    pos = brain_c + u * (reach + 35); pos[2] = a[2]
    m = src.split('入口')[0]
    if m == '嗅覺':                               # 觸角神經從嗅葉正前方進腦
        pos = a.copy(); pos[2] = bpts[:, 2].min() - 40; pos[0] += sgn * 25
    nodes.append({'id': src, 'kind': 'entry', 'color': m, 'pos': np.round(pos, 1).tolist(),
                  'n_neuron': int(ds[ds.src == src].body.nunique())})
gng = cent.get('GNG', brain_c)
nodes.append({'id': '腹神經索', 'kind': 'vnc', 'color': '其他', 'pos': [MID_X, float(bpts[:, 1].max() + 45), float(gng[2])]})

# ---------- LN 纖維：骨架（JRC2018U 框）→ 原生 µm（仿射＋局部修正，用 LN 的突觸點擬合）
ln = pd.read_csv(RL + '2_LN名單_分割層.csv'); ln = ln[ln.區域 == '腦'].copy()
ln['st'] = ln.所屬單位.map(u2g); ln = ln[ln.st.isin(ST)].drop_duplicates('bodyId')
ln = ln[[os.path.exists(SK + f'{b}.swc') for b in ln.bodyId]]
def swc(b): return np.loadtxt(SK + f'{b}.swc', comments='#', ndmin=2)
fit_ids = rng.choice(ln.bodyId.values, 1500, replace=False)
chk_ids = rng.choice(np.setdiff1d(ln.bodyId.values, fit_ids), 300, replace=False)
t = F.read_table(D + 'syn-partners-male-cns-v1.0-minconf-0.5-traced-only.feather', columns=['x_pre', 'y_pre', 'z_pre', 'body_pre'])
t = t.filter(pc.is_in(t['body_pre'], value_set=pa.array(np.r_[fit_ids, chk_ids], pa.int64()))).to_pandas().drop_duplicates()
S = {b: g[['x_pre', 'y_pre', 'z_pre']].values * 0.008 for b, g in t.groupby('body_pre')}
SKL = {b: swc(b)[:, 2:5] for b in np.r_[fit_ids, chk_ids]}
keep = [b for b in fit_ids if b in S and len(S[b]) >= 20]
A1 = lambda p: np.c_[p, np.ones(len(p))]
M, *_ = np.linalg.lstsq(np.array([A1(SKL[b].mean(0, keepdims=True))[0] for b in keep]), np.array([S[b].mean(0) for b in keep]), rcond=None)
ident = lambda p: p
def pairs(f):
    XA, YY = [], []
    for b in keep:
        tr = cKDTree(f(A1(SKL[b]) @ M)); s = S[b][rng.choice(len(S[b]), min(200, len(S[b])), replace=False)]
        _, i = tr.query(s); XA.append(SKL[b][i]); YY.append(s)
    return np.vstack(XA), np.vstack(YY)
for it in range(6):
    XA, YY = pairs(ident); M, *_ = np.linalg.lstsq(A1(XA), YY, rcond=None)
def make_field(P0, R0):
    tr = cKDTree(P0)
    def f(p):
        dd, ii = tr.query(p, k=64); ww = np.exp(-(dd / 15.0) ** 2) + 1e-9
        return p + (R0[ii] * ww[..., None]).sum(1) / ww.sum(1)[:, None]
    return f
field = ident
for it in range(3):
    XA, YY = pairs(field); P0 = A1(XA) @ M; field = make_field(P0, YY - P0)
def to_nat(p): return field(A1(p) @ M)
res = []
for b in chk_ids:
    if b in S and len(S[b]) >= 20:
        res.append(cKDTree(to_nat(SKL[b])).query(S[b])[0])
res = np.concatenate(res)
fit_note = f'未參與擬合的 {len(chk_ids)} 顆 LN：突觸點到最近骨架點的距離中位數 {np.median(res):.1f} µm、第 90 百分位 {np.percentile(res, 90):.1f} µm'
say(fit_note)

LN_BUDGET, PER_CAP = 6000, 400                 # 每站骨架點數上限；每顆 LN 抽稀到最多約 400 點
def thin(a, step):
    """沿纖維抽稀：保留根、分岔點，以及離上一個保留點的纖維長度 ≥ step µm 的點；短於 step/2 的末端小枝丟掉。"""
    ids = a[:, 0].astype(int); par = a[:, 6].astype(int); xyz = a[:, 2:5]
    idx = {v: k for k, v in enumerate(ids)}; ch = [[] for _ in ids]; roots = []
    for k, q in enumerate(par):
        (ch[idx[q]].append(k) if q in idx else roots.append(k))
    keep, link = [], []                           # link：(保留點, 它的保留祖先)
    for r in roots:
        st = [(r, -1, 0.0)]
        while st:
            k, anc, dist = st.pop()
            nb = len(ch[k]); leaf = nb == 0
            if anc < 0 or nb > 1 or dist >= step or (leaf and dist >= step / 2):
                me = len(keep); keep.append(k)
                if anc >= 0: link.append((me, anc))
                anc, dist = me, 0.0
            for c in ch[k]:
                st.append((c, anc, dist + float(np.linalg.norm(xyz[c] - xyz[k]))))
    return xyz[keep], link
lnout = {}
for s, g in ln.groupby('st'):
    g = g.sample(frac=1, random_state=0)
    g['r'] = g.groupby('細胞型別').cumcount(); g = g.sort_values('r', kind='stable')   # 先每型一顆，再第二顆…
    pts, segs, n_used, types, npt = [], [], 0, set(), 0
    for b, ty in zip(g.bodyId, g.細胞型別):
        a = swc(b)
        if len(a) < 2: continue
        step = 2.0
        while True:
            xyz, link = thin(a, step)
            if len(xyz) <= PER_CAP or step > 64: break
            step *= 2
        if npt + len(xyz) > LN_BUDGET and n_used > 0: continue
        segs += [v for m_, an in link for v in (npt + m_, npt + an)]
        pts.append(to_nat(xyz)); npt += len(xyz); n_used += 1
        if isinstance(ty, str): types.add(ty)
        if npt >= LN_BUDGET - 50: break
    if not pts: continue
    lnout[s] = {'v': np.round(np.vstack(pts) * 10).astype(int).ravel().tolist(), 's': segs,
                'n_used': n_used, 'n_ln': int(len(g)), 'n_type_used': len(types), 'n_type': int(g.細胞型別.nunique())}
say('LN 纖維', len(lnout), '站，點數', sum(len(x['v']) // 3 for x in lnout.values()))

# ---------- 寫檔
json.dump({'mods': MODS, 'nodes': nodes, 'edges': edges, 'fit_note': fit_note, 'mid_x': MID_X,
           'brain_c': np.round(brain_c, 1).tolist()}, open(HERE + 'data.json', 'w'), ensure_ascii=False, separators=(',', ':'))
json.dump({'stations': meshes, 'outline': {'v': np.round(ov * 10).astype(int).ravel().tolist(), 'f': of.astype(int).ravel().tolist()}},
          open(HERE + 'mesh.json', 'w'), separators=(',', ':'))
json.dump(lnout, open(HERE + 'ln.json', 'w'), ensure_ascii=False, separators=(',', ':'))
for f in ['data.json', 'mesh.json', 'ln.json']: say(f, round(os.path.getsize(HERE + f) / 1e6, 2), 'MB')
