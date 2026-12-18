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
