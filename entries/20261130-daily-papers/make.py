# -*- coding: utf-8 -*-
"""每日新論文條目的產生程式。
來源：days/YYYYMMDD.md（每天一份，由 mb_wiki 每日排程寫入；第一行是「# 標題」）。
產出：
  days/YYYYMMDD.html  每天一頁（可前後翻）
  desc.html           條目頁：簡介＋最新一天的全文＋全部日期清單
  meta.json 的 date   改成最新一天，讓首頁把本條目排在前面
用法：python3 make.py（之後在 fly_concepts 根目錄跑 build.py）"""
import glob, html, json, os, re
import markdown

HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = os.path.join(HERE, "days")
EXT = ["tables", "sane_lists"]


def fmt(d):  # 20261130 → 2026-11-30
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def load(path):
    t = open(path, encoding="utf-8").read()
    m = re.match(r"#\s+(.+)\n", t)
    title = m.group(1).strip() if m else fmt(os.path.basename(path)[:8])
    body = t[m.end():] if m else t
    papers = re.findall(r"^##\s+(.+)$", body, re.M)
    return title, body, papers


def render(body, shift=0):
    h = markdown.markdown(body, extensions=EXT)
    if shift:  # 條目頁裡把 h2→h3，避免和條目頁自己的標題層級打架
        for lv in (4, 3, 2):
            h = h.replace(f"<h{lv}>", f"<h{lv+shift}>").replace(f"</h{lv}>", f"</h{lv+shift}>")
    return h.replace("<a href=\"http", "<a target=\"_blank\" rel=\"noopener\" href=\"http")


def picker(prefix, current=None):
    """日期下拉選單：選了就跳到那一天。prefix＝從目前頁面到 days/ 的相對路徑。"""
    opts = ['<option value="">選日期看報告（共 %d 天）</option>' % len(ids)]
    for f, d in reversed(list(zip(files, ids))):
        _, _, papers = load(f)
        sub = "；".join(re.sub(r"^第\s*\S{1,2}?\s*篇[：:]\s*", "", re.sub(r"[*_`]", "", p)) for p in papers)
        if len(sub) > 46: sub = sub[:45] + "…"
        sel = " selected" if d == current else ""
        opts.append(f'<option value="{prefix}{d}.html"{sel}>{fmt(d)}　{html.escape(sub)}</option>')
    return ('<p><select style="max-width:100%;font-size:1rem;padding:4px" '
            'onchange="if(this.value)location.href=this.value">' + "".join(opts) + '</select></p>')


def by_month(prefix):
    """全部標題，依月份收合（預設收起）。"""
    months = {}
    for f, d in zip(files, ids):
        months.setdefault(d[:6], []).append((f, d))
    out = ["<h2>依月份看全部標題</h2>"]
    for m in sorted(months, reverse=True):
        items = months[m]
        out.append(f'<details><summary>{m[:4]} 年 {int(m[4:])} 月（{len(items)} 天）</summary><ul>')
        for f, d in reversed(items):
            _, _, papers = load(f)
            sub = "；".join(html.escape(re.sub(r"[*_`]", "", p)) for p in papers)
            out.append(f'<li><a href="{prefix}{d}.html">{fmt(d)}</a>　{sub}</li>')
        out.append("</ul></details>")
    return "\n".join(out)


files = sorted(glob.glob(os.path.join(DAYS, "*.md")))
ids = [os.path.basename(f)[:8] for f in files]
css = "../../../lib/style.css"
for i, (f, d) in enumerate(zip(files, ids)):
    title, body, _ = load(f)
    nav = ['<a href="../">← 回每日新論文</a>']
    if i > 0: nav.append(f'<a href="{ids[i-1]}.html">前一天（{fmt(ids[i-1])}）</a>')
    if i < len(ids) - 1: nav.append(f'<a href="{ids[i+1]}.html">後一天（{fmt(ids[i+1])}）</a>')
    navh = '<p>' + '　｜　'.join(nav) + '</p>'
    top = navh + picker("", d)
    page = (f'<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>'
            f'<link rel="stylesheet" href="{css}"></head><body><div class="wrap">{top}'
            f'<header><h1>{html.escape(title)}</h1></header><div class="desc">{render(body)}</div>{navh}</div></body></html>')
    open(os.path.join(DAYS, d + ".html"), "w", encoding="utf-8").write(page)

out = ["<p>每天介紹兩篇新找到的果蠅學習與記憶論文，寫給沒有神經科學背景的讀者。"
       "論文由 Claude 每天凌晨自動搜尋、下載合法的免費全文並讀完後撰寫，之後會收錄進"
       '<a href="https://marginli.github.io/mb_wiki/" target="_blank" rel="noopener">果蠅學習與記憶知識庫（mb_wiki）</a>。'
       "最新一天的全文在下面，過去每一天各有一頁。</p>"]
if files:
    title, body, _ = load(files[-1])
    out.append(picker("days/"))
    out.append(f'<h2>最新：{html.escape(title)}</h2>')
    out.append(f'<p><a href="days/{ids[-1]}.html">單獨開這一天的頁面</a></p>')
    out.append(render(body, shift=1))
    out.append(by_month("days/"))
else:
    out.append("<p>（還沒有報告。第一份會在排程第一次跑完後出現。）</p>")
open(os.path.join(HERE, "desc.html"), "w", encoding="utf-8").write("\n".join(out))

mp = os.path.join(HERE, "meta.json")
meta = json.load(open(mp, encoding="utf-8"))
if ids:
    meta["date"] = fmt(ids[-1])
json.dump(meta, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"{len(ids)} 天；最新 {fmt(ids[-1]) if ids else '無'}")
