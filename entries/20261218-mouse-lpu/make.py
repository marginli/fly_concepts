#!/usr/bin/env python3
"""鼠腦 LPU 結果頁：把一版報告（report.md＋圖＋docx）放進 v<版本>/，並更新 versions.json。

用法（要有 markdown 套件，例如鼠腦專案的 .venv）：
  python make.py --ver v1 --label "第 1 版：M0–M8（328 區，16 個 LPU）" --date 2026-12-18 \
      --md /home/wanju/work/mouse_lpu/report/report.md --docx /home/wanju/work/mouse_lpu/report/mouse_lpu_report_20261218.docx
同一個 --ver 再跑一次會覆蓋那一版；新版本排在選單最前面。
網頁版拿掉報告的「附錄：檔案位置」（只對本機有用）。
"""
import argparse, json, os, re, shutil
import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
NUM = {c: i + 1 for i, c in enumerate('一二三四五六七八九')}


def cn(x):
    """中文數字 1–19：一…九、十、十一…"""
    if x == '十': return 10
    if x.startswith('十'): return 10 + NUM[x[1]]
    return NUM[x]


REGF = os.path.join(HERE, '..', '20261218-mouse-brain-regions', 'regions.json')
SKIP = {'B', 'RL'}   # 「讀法 B」「同事 RL」不是腦區


def link_regions(html):
    """內文的 Allen 腦區縮寫（例如 CA1、SSp-bfd、HY-unassigned）連到腦區分法頁；標題與既有連結內不動。"""
    if not os.path.exists(REGF): return html
    acr = {r['acr'] for r in json.load(open(REGF, encoding='utf-8'))['regions']} - SKIP
    tok = re.compile(r'(?<![A-Za-z0-9\-/])([A-Za-z][A-Za-z0-9\-/]*)(?![A-Za-z0-9\-/])')
    def sub(m):
        t = m.group(1); base = t[:-len('-unassigned')] if t.endswith('-unassigned') else t
        if base not in acr: return t
        return f'<a class="rg" href="../20261218-mouse-brain-regions/?r={base}" target="_top" title="看 {base} 在各種分法裡的位置">{t}</a>'
    parts = re.split(r'(<h[1-6][^>]*>.*?</h[1-6]>|<a\b.*?</a>|<[^>]+>)', html, flags=re.S)
    for k in range(0, len(parts), 2):
        parts[k] = tok.sub(sub, parts[k])
    return ''.join(parts)


def link_sections(html):
    """網頁版不寫「第幾節」：大標題加 id，名詞表每列加 id，內文的「第 X 節」換成指向該節（或該名詞）的連結，連結文字用節名。"""
    titles = {}
    def h2(m):
        t = m.group(1); mm = re.match(r'([一二三四五六七八九十]+)、(.*)', t)
        if not mm: return m.group(0)
        n = cn(mm.group(1)); titles[n] = re.sub(r'（M[0-9M–、]+）$', '', mm.group(2)).strip()
        return f'<h2 id="s{n}">{t}</h2>'
    html = re.sub(r'<h2>(.*?)</h2>', h2, html)
    i = html.find('id="s3"'); j = html.find('<h2', i + 1)
    terms = {}
    def tr(m):
        term = re.sub(r'（.*', '', m.group(1)).strip(); terms[term] = 1
        return f'<tr id="t-{term}">\n<td>{m.group(1)}</td>'
    if i > 0:
        html = html[:i] + re.sub(r'<tr>\s*<td>(.*?)</td>', tr, html[i:j]) + html[j:]
    def a(n): return f'<a href="#s{n}">「{titles[n]}」</a>'
    def ref(m):
        body, term = m.group(1), m.group(2)
        if term and term in terms and body == '三':
            return f'<a href="#t-{term}">名詞表的「{term}」</a>'
        r = re.match(r'([一二三四五六七八九十]+)到第([一二三四五六七八九十]+)$', body)
        if r: return f'{a(cn(r.group(1)))}到{a(cn(r.group(2)))}各節'
        ns = [cn(x) for x in body.split('、')]
        return '、'.join(a(n) for n in ns) + ('一節' if len(ns) == 1 else '兩節') + (f'「{term}」' if term else '')
    parts = re.split(r'(<h[1-6][^>]*>.*?</h[1-6]>)', html)
    for k in range(0, len(parts), 2):
        parts[k] = re.sub(r'第([一二三四五六七八九十、到第]+?)節(?:「([^」]+)」)?', ref, parts[k])
    return ''.join(parts)
ap = argparse.ArgumentParser()
ap.add_argument('--ver', required=True); ap.add_argument('--label', required=True); ap.add_argument('--date', required=True)
ap.add_argument('--md', required=True); ap.add_argument('--docx'); ap.add_argument('--note', default='')
a = ap.parse_args()

src = open(a.md, encoding='utf-8').read()
src = re.sub(r'\n## 附錄：檔案位置.*?(?=\n## )', '\n', src, flags=re.S)
src = re.sub(r'^# .*\n\s*\d{4}-\d{2}-\d{2}\s*\n', '', src, count=1)   # 標題與日期由頁面顯示
out = os.path.join(HERE, a.ver); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
for m in re.findall(r'!\[[^\]]*\]\(([^)]+)\)', src):            # 圖複製到版本資料夾
    shutil.copy(os.path.join(os.path.dirname(a.md), m), os.path.join(out, os.path.basename(m)))
    src = src.replace(f']({m})', f']({a.ver}/{os.path.basename(m)})')
html = markdown.markdown(src, extensions=['tables', 'sane_lists'])
html = link_sections(html)
html = link_regions(html)
open(os.path.join(out, 'report.html'), 'w', encoding='utf-8').write(html)
docx = None
if a.docx:
    docx = f'{a.ver}/' + os.path.basename(a.docx); shutil.copy(a.docx, os.path.join(HERE, docx))
vf = os.path.join(HERE, 'versions.json')
vs = json.load(open(vf, encoding='utf-8')) if os.path.exists(vf) else []
vs = [v for v in vs if v['id'] != a.ver]
vs.insert(0, dict(id=a.ver, label=a.label, date=a.date, html=f'{a.ver}/report.html', docx=docx, note=a.note))
json.dump(vs, open(vf, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('ok', a.ver, len(html), '字元；版本數', len(vs))
