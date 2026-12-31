# -*- coding: utf-8 -*-
"""
build-hot-archive.py —— 每日热词落成可收录的静态归档页

背景（2026-12-09 审计 P1 backlog）：
  首页「今日热词」是 JS 从 /api/daily-hot 拉的，HTML 里只有一个空容器
  <div id="hotTrack">，爬虫抓不到任何一条内容；KV 只存 daily_hot 单键，
  历史取不回来。结果是每天 5 条花了成本产出的热词，只活一天、只有人看得见。

产出：
  web/hot/{YYYY-MM-DD}.html   每日归档页（cleanUrls 下即 /hot/2026-12-09）
  web/hot/index.html          归档索引（按月分组，列出每一天和当天热词名）
  web/data/hot-archive/*.json 标准化后的数据，重建页面的唯一源

页面内容（每条热词都有独立词条页 URL，所以这页同时是内链）：
  词名（链到 /terms）→ 新闻事实 desc → 一句人话 summary
  → 跟你有什么关系 relevance → 怎么做 action

用法：
    python scripts/build-hot-archive.py                        # dry-run
    python scripts/build-hot-archive.py --apply                # 重建全部页面
    python scripts/build-hot-archive.py --import-dir <目录>    # 批量导入历史 hotwords*.json
    python scripts/build-hot-archive.py --sync <hotwords.json> # 导入当天并重建（cron 用这个）
"""
import glob
import json
import os
import re
import shutil
import sys
from urllib.parse import quote, unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
OUT = os.path.join(WEB, "hot")
ARCHIVE = os.path.join(WEB, "data", "hot-archive")
BASE = "https://dictionary.mangofolio.com"
SAFE = "-_.!~*'()"

SITE_HEADER = """<header class="site-header">
  <a class="brand" href="/">投资词典<span class="brand-en">Invest Dictionary</span></a>
  <nav class="site-nav" aria-label="主导航">
    <a href="/dictionary">全部词条</a>
    <a href="/hot">热词归档</a>
    <a href="/#skills">7 个场景</a>
    <a href="/guide">使用指南</a>
    <a class="site-nav__cta" href="/?random=1">随机一词</a>
  </nav>
</header>"""

SITE_FOOTER = """<footer class="site-footer" id="footer">
  <div class="wrap">
    <p class="disclaimer">本站内容与全部 AI 输出均为信息整理 / 知识科普 / 投教参考，不构成投资建议；不承诺收益、不保本保息。投资有风险，决策需谨慎，请仔细甄别。</p>
    <p class="foot-links">
      <span>© 2026 Invest Dictionary · 投资词典</span>
      <a href="/about">关于我们</a>
      <a href="/guide">使用指南</a>
      <a href="/dictionary">词库</a>
      <a href="/privacy">隐私政策</a>
      <a href="/terms-of-service">用户协议</a>
    </p>
  </div>
</footer>"""

PAGE_CSS = """
.hw-band { padding: 0; }
.hw-hero { padding-block: 26px 24px; }
.hw-eyebrow { margin: 0 0 6px; font-size: 0.74rem; letter-spacing: .14em; font-weight: 700; text-transform: uppercase; opacity: .82; }
.hw-title { margin: 0; font-family: var(--mf-fonts-display); font-size: clamp(1.7rem, 4.4vw, 2.5rem); font-weight: 900; line-height: 1.18; }
.hw-lead { max-width: 46em; margin: 12px 0 0; font-size: 1rem; line-height: 1.8; }
.hw-meta { margin: 14px 0 0; font-size: 0.84rem; opacity: .88; }
.hw-meta a { color: inherit; text-decoration: underline; text-underline-offset: 3px; }
.hw-crumb { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 0 0 22px; font-size: 0.8rem; color: var(--mf-colors-text-weak); }
.hw-crumb a { color: var(--mf-colors-text-weak); text-decoration: none; }
.hw-crumb a:hover { color: var(--mf-colors-text-accent-mango); }
.hw-main { padding-block: 32px 44px; }

/* 单条热词 */
.hw-item { padding: 22px 0 24px; border-top: 1px solid var(--mf-colors-border-weak, #ECE5D6); }
.hw-item:first-of-type { border-top: 0; padding-top: 0; }
.hw-item__head { display: flex; align-items: baseline; gap: 10px; margin: 0 0 12px; }
.hw-item__no { font-size: 0.72rem; font-variant-numeric: tabular-nums; color: var(--mf-colors-text-weak); letter-spacing: .08em; }
.hw-item__title { margin: 0; font-size: 1.18rem; font-weight: 800; line-height: 1.4; }
.hw-item__title a { color: var(--mf-colors-text-strong); text-decoration: none; }
.hw-item__title a:hover { color: var(--mf-colors-text-accent-mango); text-decoration: underline; text-underline-offset: 4px; }
.hw-item__news { margin: 0 0 14px; font-size: 0.92rem; line-height: 1.85; color: var(--mf-colors-text-body, #3A332C); }
.hw-item__say { margin: 0 0 14px; padding: 12px 16px; border-left: 3px solid var(--mf-colors-text-accent-mango, #F97316); background: var(--mf-colors-background-neutral, #F7F5F2); font-size: 0.95rem; line-height: 1.8; font-weight: 600; }
.hw-item__row { display: grid; grid-template-columns: 7em minmax(0, 1fr); gap: 4px 12px; margin: 0 0 8px; font-size: 0.9rem; line-height: 1.8; }
.hw-item__row dt { color: var(--mf-colors-text-weak); font-size: 0.8rem; letter-spacing: .04em; padding-top: 2px; white-space: nowrap; }
.hw-item__row dd { margin: 0; color: var(--mf-colors-text-body, #3A332C); }
.hw-item__link { margin: 12px 0 0; font-size: 0.84rem; }
.hw-item__link a { color: var(--mf-colors-text-link, #B45309); text-decoration: none; }
.hw-item__link a:hover { text-decoration: underline; text-underline-offset: 3px; }

/* 日期导航 */
.hw-pager { display: flex; flex-wrap: wrap; gap: 10px; margin: 34px 0 0; }
.hw-pager a { flex: 1 1 200px; padding: 12px 14px; border: 1px solid var(--mf-colors-border); border-radius: 10px; text-decoration: none; color: var(--mf-colors-text-strong); font-size: 0.9rem; }
.hw-pager a:hover { border-color: var(--mf-colors-text-accent-mango); }
.hw-pager span { display: block; font-size: 0.72rem; color: var(--mf-colors-text-weak); margin-bottom: 4px; }

/* 索引页 */
.hw-month { margin: 30px 0 0; }
.hw-month__name { margin: 0 0 10px; font-size: 0.8rem; letter-spacing: .1em; font-weight: 700; color: var(--mf-colors-text-weak); }
.hw-day { display: grid; grid-template-columns: 8.6em minmax(0, 1fr); gap: 8px 16px; padding: 12px 2px; border-bottom: 1px dashed var(--mf-colors-border); }
.hw-day__date { font-weight: 700; color: var(--mf-colors-text-strong); font-size: 0.94rem; text-decoration: none; font-variant-numeric: tabular-nums; }
.hw-day__date:hover { color: var(--mf-colors-text-accent-mango); }
.hw-day__words { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 0.88rem; }
.hw-day__words a { color: var(--mf-colors-text-link, #B45309); text-decoration: none; }
.hw-day__words a:hover { text-decoration: underline; text-underline-offset: 3px; }
.hw-day__sum { grid-column: 2; margin: 0; font-size: 0.84rem; line-height: 1.7; color: var(--mf-colors-text-weak);
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.hw-sub { margin: 36px 0 0; padding: 18px 20px; border: 1px solid var(--mf-colors-border-weak, #ECE5D6); border-radius: 14px; background: var(--mf-colors-background-surface, #FFFDF9); font-size: 0.9rem; line-height: 1.8; }
.hw-sub a { font-weight: 700; }

@media (max-width: 720px) {
  .hw-hero { padding-block: 20px 18px; }
  .hw-main { padding-block: 22px 40px; }
  .hw-item__row { grid-template-columns: 1fr; gap: 2px; }
  .hw-day { grid-template-columns: 1fr; }
  .hw-day__sum { grid-column: 1; }
  .hw-page .site-nav > a[href="/#skills"] { display: none; }
}
"""

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def parse_date(d):
    """'2026-12-09' → (2026, 12, 9, '周三')"""
    import datetime
    y, m, dd = (int(x) for x in d.split("-"))
    return y, m, dd, WEEKDAYS[datetime.date(y, m, dd).weekday()]


def cn_date(d):
    y, m, dd, _ = parse_date(d)
    return "%d年%d月%d日" % (y, m, dd)


def short_date(d):
    y, m, dd, wd = parse_date(d)
    return "%d月%d日" % (m, dd), wd


def rel_url(u):
    """线上绝对地址转站内相对路径，便于本地预览与内链统计。"""
    u = (u or "").strip()
    if u.startswith(BASE):
        return u[len(BASE):] or "/"
    return u


def norm(d):
    """把任意一版 hotwords.json 标准化成固定字段，缺字段留空。"""
    items = []
    for it in (d.get("items") or []):
        if not (it.get("title") or "").strip():
            continue
        items.append({
            "title": (it.get("title") or "").strip(),
            "url": rel_url(it.get("url")),
            "desc": (it.get("desc") or "").strip(),
            "summary": (it.get("summary") or "").strip(),
            "relevance": (it.get("relevance") or "").strip(),
            "action": (it.get("action") or "").strip(),
        })
    return {
        "date": d.get("date", "").strip(),
        "summary": (d.get("summary") or "").strip(),
        "items": items,
    }


def import_file(path, apply):
    """导入单个 hotwords.json 到 archive，返回 (date, 状态)。"""
    try:
        raw = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, "读不了：%s" % e
    data = norm(raw)
    d = data["date"]
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", d) or not data["items"]:
        return None, "日期或内容为空，跳过"
    dst = os.path.join(ARCHIVE, d + ".json")
    if os.path.exists(dst):
        old = json.load(open(dst, encoding="utf-8"))
        if len(old.get("items", [])) >= len(data["items"]):
            return d, "已存在 %d 条，跳过" % len(old["items"])
    if apply:
        os.makedirs(ARCHIVE, exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    return d, "导入 %d 条" % len(data["items"])


def load_days():
    days = []
    for p in sorted(glob.glob(os.path.join(ARCHIVE, "*.json"))):
        try:
            d = json.load(open(p, encoding="utf-8"))
        except ValueError:
            continue
        if d.get("date") and d.get("items"):
            days.append(d)
    days.sort(key=lambda x: x["date"], reverse=True)
    return days


def make_title(d, items):
    """'12月9日财经热词：可控核聚变、液冷等 5 条 - 投资词典'，超长逐级退让。"""
    sd, _ = short_date(d)
    names = [i["title"] for i in items]
    n = len(items)
    cands = [
        "%s财经热词：%s、%s等 %d 条 - 投资词典" % (sd, names[0], names[1], n) if n > 1 else "%s财经热词：%s - 投资词典" % (sd, names[0]),
        "%s财经热词：%s等 %d 条 - 投资词典" % (sd, names[0], n),
        "%s财经热词 %d 条 - 投资词典" % (sd, n),
    ]
    for c in cands:
        if len(c) <= 32:
            return c
    return cands[-1]


def make_desc(d, data):
    sd, _ = short_date(d)
    names = "、".join(i["title"] for i in data["items"][:5])
    lead = data.get("summary") or ""
    body = "%s的 %d 条财经热词：%s。%s" % (cn_date(d), len(data["items"]), names, lead)
    if len(body) <= 118:
        return body
    cut = body[:118]
    for p in ("。", "；", "，"):
        k = cut.rfind(p)
        if k > 70:
            return cut[:k + 1]
    return cut.rstrip("，、；") + "。"


def render_day(data, days):
    d = data["date"]
    items = data["items"]
    sd, wd = short_date(d)
    title = make_title(d, items)
    desc = make_desc(d, data)

    keys = [i["title"] for i in items]
    url = "%s/hot/%s" % (BASE, d)

    # 相邻日导航（days 是倒序）
    idx = [x["date"] for x in days].index(d)
    newer = days[idx - 1] if idx > 0 else None
    older = days[idx + 1] if idx + 1 < len(days) else None

    blocks = []
    for i, it in enumerate(items, 1):
        link = ("/terms/" + quote(unquote(it["url"][len("/terms/"):]), safe=SAFE)
                if it["url"].startswith("/terms/") else it["url"])
        rows = []
        if it["relevance"]:
            rows.append('<div class="hw-item__row"><dt>跟你什么关系</dt><dd>%s</dd></div>' % esc(it["relevance"]))
        if it["action"]:
            rows.append('<div class="hw-item__row"><dt>怎么做</dt><dd>%s</dd></div>' % esc(it["action"]))
        blocks.append(
            '<article class="hw-item">\n'
            '  <div class="hw-item__head"><span class="hw-item__no">%02d</span>'
            '<h2 class="hw-item__title"><a href="%s">%s</a></h2></div>\n'
            '%s%s%s'
            '  <p class="hw-item__link"><a href="%s">查「%s」的完整词条 →</a></p>\n'
            '</article>'
            % (i, esc(link), esc(it["title"]),
               ('  <p class="hw-item__news">%s</p>\n' % esc(it["desc"])) if it["desc"] else "",
               ('  <p class="hw-item__say">%s</p>\n' % esc(it["summary"])) if it["summary"] else "",
               ("".join("  %s\n" % r for r in rows)) if rows else "",
               esc(link), esc(it["title"]))
        )

    pager = []
    if older:
        pager.append('<a href="/hot/%s"><span>← 前一天</span>%s</a>' % (older["date"], short_date(older["date"])[0]))
    pager.append('<a href="/hot"><span>全部</span>热词归档</a>')
    if newer:
        pager.append('<a href="/hot/%s"><span>后一天 →</span>%s</a>' % (newer["date"], short_date(newer["date"])[0]))

    ld_coll = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": desc,
        "url": url,
        "isPartOf": {"@type": "WebSite", "name": "投资词典 · Invest Dictionary", "url": BASE + "/"},
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(items),
            "itemListElement": [
                {"@type": "ListItem", "position": i, "name": it["title"],
                 "url": it["url"] if it["url"].startswith("http") else BASE + it["url"]}
                for i, it in enumerate(items, 1)
            ],
        },
    }
    ld_crumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "投资词典", "item": BASE + "/"},
            {"@type": "ListItem", "position": 2, "name": "每日财经热词", "item": BASE + "/hot"},
            {"@type": "ListItem", "position": 3, "name": cn_date(d), "item": url},
        ],
    }

    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
<meta name="keywords" content="%(keys)s">
<link rel="canonical" href="%(url)s">

<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:type" content="article">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="%(base)s/og-cover.png">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="%(title)s">
<meta name="twitter:description" content="%(desc)s">

<script type="application/ld+json">
%(ld1)s
</script>
<script type="application/ld+json">
%(ld2)s
</script>

<link rel="stylesheet" href="/css/mangofolio-tokens-v09.css">
<link rel="stylesheet" href="/css/site.css">
<link rel="manifest" href="/manifest.json">
<style>
%(css)s</style>
<script defer data-site="a7s_IKhubrquCXoLVqQaKfLIxlIIwzkalZhLpJLOIpzBRqtxQJJUuWyPEvXnmJbLrHER" data-url-privacy="standard" referrerpolicy="no-referrer" src="https://a7s.ai/js/a7s-privacy.js"></script>
</head>
<body class="hw-page">
%(header)s

<section class="band band--paper band--tight hw-band">
  <div class="wrap hw-hero">
    <p class="hw-eyebrow">HOT WORDS · %(wd)s</p>
    <h1 class="hw-title">%(cndate)s 财经热词</h1>
    <p class="hw-lead">%(lead)s</p>
    <p class="hw-meta">%(n)d 条 · 每条都链到对应词条页 · <a href="/hot">全部热词归档</a></p>
  </div>
</section>

<main class="band band--base hw-band" id="main">
  <div class="wrap hw-main">
    <nav class="hw-crumb" aria-label="面包屑导航">
      <a href="/">投资词典</a><span>›</span><a href="/hot">每日财经热词</a><span>›</span><span>%(sd)s</span>
    </nav>
%(blocks)s
    <nav class="hw-pager" aria-label="日期导航">
      %(pager)s
    </nav>
  </div>
</main>

%(footer)s
<script defer src="/js/tracker.js"></script>
</body>
</html>
""" % {
        "title": esc(title), "desc": esc(desc), "keys": esc("、".join(keys)),
        "url": url, "base": BASE, "css": PAGE_CSS, "header": SITE_HEADER,
        "footer": SITE_FOOTER, "wd": wd, "cndate": cn_date(d), "sd": sd,
        "lead": esc(data.get("summary") or ("%d 条热词，每条都给出新闻事实、一句人话和跟你有什么关系。" % len(items))),
        "n": len(items), "blocks": "\n".join(blocks),
        "pager": "\n      ".join(pager),
        "ld1": json.dumps(ld_coll, ensure_ascii=False, indent=2),
        "ld2": json.dumps(ld_crumb, ensure_ascii=False, indent=2),
    }


def render_index(days):
    title = "财经热词归档：每天 5 条市场热点词，可回看 - 投资词典"
    desc = ("投资词典每日财经热词归档，已收录 %d 天。每天 5 条市场热点词，"
            "每条都有新闻事实、一句人话解读和跟你有什么关系，全部可以回看。" % len(days))
    url = BASE + "/hot"

    months = {}
    for d in days:
        months.setdefault(d["date"][:7], []).append(d)

    secs = []
    for ym, ds in months.items():
        y, m = ym.split("-")
        rows = []
        for d in ds:
            sd, wd = short_date(d["date"])
            words = "".join('<a href="%s">%s</a>' % (esc("/hot/" + d["date"]), esc(i["title"]))
                            for i in d["items"])
            rows.append(
                '    <div class="hw-day">\n'
                '      <a class="hw-day__date" href="/hot/%s">%s %s</a>\n'
                '      <div class="hw-day__words">%s</div>\n'
                '%s'
                '    </div>'
                % (d["date"], sd, wd, words,
                   ('      <p class="hw-day__sum">%s</p>\n' % esc(d.get("summary") or "")) if d.get("summary") else "")
            )
        secs.append('  <section class="hw-month">\n    <h2 class="hw-month__name">%s 年 %s 月</h2>\n%s\n  </section>'
                    % (y, int(m), "\n".join(rows)))

    ld_coll = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "每日财经热词归档",
        "description": desc,
        "url": url,
        "isPartOf": {"@type": "WebSite", "name": "投资词典 · Invest Dictionary", "url": BASE + "/"},
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(days),
            "itemListElement": [
                {"@type": "ListItem", "position": i, "name": cn_date(d["date"]) + " 财经热词",
                 "url": "%s/hot/%s" % (BASE, d["date"])}
                for i, d in enumerate(days, 1)
            ],
        },
    }

    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>%(title)s</title>
<meta name="description" content="%(desc)s">
<meta name="keywords" content="财经热词,每日热词,今日财经热点,理财热点词,市场热点词">
<link rel="canonical" href="%(url)s">

<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:type" content="website">
<meta property="og:url" content="%(url)s">
<meta property="og:image" content="%(base)s/og-cover.png">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="%(title)s">
<meta name="twitter:description" content="%(desc)s">

<script type="application/ld+json">
%(ld)s
</script>

<link rel="stylesheet" href="/css/mangofolio-tokens-v09.css">
<link rel="stylesheet" href="/css/site.css">
<link rel="manifest" href="/manifest.json">
<style>
%(css)s</style>
<script defer data-site="a7s_IKhubrquCXoLVqQaKfLIxlIIwzkalZhLpJLOIpzBRqtxQJJUuWyPEvXnmJbLrHER" data-url-privacy="standard" referrerpolicy="no-referrer" src="https://a7s.ai/js/a7s-privacy.js"></script>
</head>
<body class="hw-page">
%(header)s

<section class="band band--paper band--tight hw-band">
  <div class="wrap hw-hero">
    <p class="hw-eyebrow">HOT WORDS ARCHIVE</p>
    <h1 class="hw-title">每日财经热词归档</h1>
    <p class="hw-lead">每天 5 条市场热点词，每条给出新闻事实、一句人话和跟你有什么关系。首页那张卡只显示今天，这里是全部历史，按日期回看。</p>
    <p class="hw-meta">已收录 %(n)d 天 · <a href="/dictionary">完整词库</a> · <a href="/#daily-hot">今天的 5 条</a></p>
  </div>
</section>

<main class="band band--base hw-band" id="main">
  <div class="wrap hw-main">
%(secs)s
    <div class="hw-sub">
      <b>想每天收到这 5 条？</b>首页可以订阅邮件，每天一封、三分钟看完，每周最多 7 封，随时退订。<a href="/#daily-hot">去订阅 →</a>
    </div>
  </div>
</main>

%(footer)s
<script defer src="/js/tracker.js"></script>
</body>
</html>
""" % {
        "title": esc(title), "desc": esc(desc), "url": url, "base": BASE,
        "css": PAGE_CSS, "header": SITE_HEADER, "footer": SITE_FOOTER,
        "n": len(days), "secs": "\n".join(secs),
        "ld": json.dumps(ld_coll, ensure_ascii=False, indent=2),
    }


def main():
    apply = "--apply" in sys.argv
    src_dir = None
    src_one = None
    for i, a in enumerate(sys.argv):
        if a == "--import-dir" and i + 1 < len(sys.argv):
            src_dir = sys.argv[i + 1]
        if a == "--sync" and i + 1 < len(sys.argv):
            src_one = sys.argv[i + 1]

    print("=" * 64)
    print("热词归档 —— %s" % ("已落盘" if apply else "DRY-RUN"))
    print("=" * 64)

    if src_dir:
        files = sorted(glob.glob(os.path.join(src_dir, "hotwords*")))
        print("扫描 %d 个候选文件" % len(files))
        seen = {}
        for f in files:
            if os.path.isdir(f):
                continue
            d, msg = import_file(f, apply)
            if d:
                seen.setdefault(d, []).append((os.path.getmtime(f), msg))
        for d in sorted(seen):
            print("  %s  %s" % (d, max(seen[d])[1]))
    if src_one:
        d, msg = import_file(src_one, apply)
        print("同步 %s：%s" % (d or "-", msg))

    days = load_days()
    if not days:
        print("归档目录为空，先 --import-dir 导入历史")
        return 1

    total = 0
    if apply:
        os.makedirs(OUT, exist_ok=True)
    for data in days:
        html = render_day(data, days)
        total += len(html.encode("utf-8"))
        if apply:
            with open(os.path.join(OUT, data["date"] + ".html"), "w", encoding="utf-8", newline="\n") as f:
                f.write(html)
        print("  %s  %d 条  %d KB" % (data["date"], len(data["items"]), len(html.encode("utf-8")) // 1024))

    idx = render_index(days)
    total += len(idx.encode("utf-8"))
    if apply:
        with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8", newline="\n") as f:
            f.write(idx)

    print("\n%s：%d 个日页 + 1 个索引页，合计 %.0f KB" % ("已生成" if apply else "DRY-RUN", len(days), total / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
