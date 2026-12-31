# -*- coding: utf-8 -*-
"""
build-weekly.py —— 财经热词周报：完整度自检 + 站点周报页渲染

配套技能：ranbing-weekly-hot

用法：
    # 检查某个自然周 7 天的归档是否齐全
    python scripts/build-weekly.py --check 2026-12-14 2026-12-20

    # 用叙事 JSON 渲染站点页（web/weekly/{week_start}.html + web/weekly/index.html）
    python scripts/build-weekly.py --build 2026-12-14

    # 只预览不落盘
    python scripts/build-weekly.py --build 2026-12-14 --dry-run

叙事 JSON 路径：web/data/weekly/{week_start}.json
字段见技能文档 SKILL.md 第 6 步。
"""
import argparse
import datetime
import re
import json
import os
import sys
from html import escape
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from story_lint import lint_narrative  # noqa: E402  风格闸门（scripts/story_lint.py）

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
ARCHIVE = os.path.join(WEB, "data", "hot-archive")
WEEKLY_DATA = os.path.join(WEB, "data", "weekly")
OUT = os.path.join(WEB, "weekly")
BASE = "https://dictionary.mangofolio.com"

CN_NUM = "零一二三四五六七八九"


def load_site_parts():
    """复用 build-hot-archive.py 的站点页头页脚，保证样式一致。"""
    path = os.path.join(ROOT, "scripts", "build-hot-archive.py")
    default_header = ('<header class="site-header">\n'
                      '  <a class="brand" href="/">投资词典<span class="brand-en">Invest Dictionary</span></a>\n'
                      '  <nav class="site-nav" aria-label="主导航">\n'
                      '    <a href="/dictionary">全部词条</a>\n'
                      '    <a href="/hot">热词归档</a>\n'
                      '    <a href="/weekly">每周回顾</a>\n'
                      '    <a href="/guide">使用指南</a>\n'
                      '  </nav>\n'
                      '</header>')
    default_footer = ('<footer class="site-footer" id="footer">\n'
                      '  <div class="wrap">\n'
                      '    <p class="disclaimer">本站内容与全部 AI 输出均为信息整理 / 知识科普 / 投教参考，不构成投资建议；'
                      '不承诺收益、不保本保息。投资有风险，决策需谨慎，请仔细甄别。</p>\n'
                      '  </div>\n'
                      '</footer>')
    if not os.path.exists(path):
        return default_header, default_footer
    try:
        src = open(path, encoding="utf-8").read()
        ns = {"__name__": "hot_archive_lib"}
        exec(compile(src, path, "exec"), ns)
        return ns.get("SITE_HEADER", default_header), ns.get("SITE_FOOTER", default_footer)
    except Exception:
        return default_header, default_footer


def parse_date(s):
    return datetime.date(*[int(x) for x in s.split("-")])


def cn_date(s):
    d = parse_date(s)
    return "%d月%d日" % (d.month, d.day)


def week_range(start, end):
    a, b = parse_date(start), parse_date(end)
    out = []
    cur = a
    while cur <= b:
        out.append(cur.isoformat())
        cur += datetime.timedelta(days=1)
    return out


def load_archive(day):
    p = os.path.join(ARCHIVE, day + ".json")
    if not os.path.exists(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return None


def term_index():
    """扫描全部归档，构建 词条名 -> 词条 URL 的索引，供周报页自动补内链。"""
    idx = {}
    if not os.path.isdir(ARCHIVE):
        return idx
    for name in sorted(os.listdir(ARCHIVE)):
        if not name.endswith(".json"):
            continue
        try:
            data = json.load(open(os.path.join(ARCHIVE, name), encoding="utf-8"))
        except Exception:
            continue
        for it in data.get("items", []):
            t = (it.get("title") or "").strip()
            u = (it.get("url") or "").strip()
            if t and u and t not in idx:
                idx[t] = u
    return idx


# ---------------- 自检 ----------------

def cmd_check(start, end):
    days = week_range(start, end)
    rows, gaps = [], []
    for d in days:
        data = load_archive(d)
        if data is None:
            gaps.append(d)
            rows.append((d, False, 0))
        else:
            items = data.get("items", [])
            rows.append((d, True, len(items)))
    print("周期 %s ~ %s（共 %d 天）" % (start, end, len(days)))
    print("-" * 46)
    for d, ok, n in rows:
        wd = "一二三四五六日"[parse_date(d).weekday()]
        if ok:
            print("  OK   %s 周%s  %d 条" % (d, wd, n))
        else:
            print("  MISS %s 周%s  无归档" % (d, wd))
    print("-" * 46)
    total = sum(n for _, ok, n in rows if ok)
    print("已归档 %d 天 / 缺 %d 天 / 热词合计 %d 条" % (len(days) - len(gaps), len(gaps), total))
    if gaps:
        print("缺口: " + ", ".join(gaps))
        return 2
    return 0


# ---------------- 渲染 ----------------

WEEKLY_CSS = """
.wk-hero { padding-block: 28px 22px; }
.wk-eyebrow { margin: 0 0 8px; font-size: 0.72rem; letter-spacing: .16em; font-weight: 700; text-transform: uppercase; opacity: .8; }
.wk-title { margin: 0; font-family: var(--mf-fonts-display); font-size: clamp(1.75rem, 4.6vw, 2.6rem); font-weight: 900; line-height: 1.16; }
.wk-lead { max-width: 44em; margin: 14px 0 0; font-size: 1.02rem; line-height: 1.85; }
.wk-meta { margin: 16px 0 0; font-size: 0.84rem; opacity: .86; }
.wk-meta span { margin-right: 14px; }
.wk-gap { margin: 14px 0 0; padding: 10px 14px; border-left: 3px solid #C2410C; background: #FDF3EC; font-size: 0.88rem; line-height: 1.75; }
.wk-main { padding-block: 30px 40px; }
.wk-thread { padding: 24px 0 26px; border-top: 1px solid var(--mf-colors-border-weak, #ECE5D6); }
.wk-thread:first-of-type { border-top: 0; padding-top: 0; }
.wk-thread__head { display: flex; align-items: baseline; gap: 10px; margin: 0 0 14px; }
.wk-thread__no { font-size: 0.72rem; font-variant-numeric: tabular-nums; letter-spacing: .08em; color: var(--mf-colors-text-weak); }
.wk-thread__title { margin: 0; font-size: 1.3rem; font-weight: 800; line-height: 1.4; }
.wk-thread p { margin: 0 0 14px; font-size: 0.95rem; line-height: 1.9; color: var(--mf-colors-text-body, #3A332C); }
.wk-thread__terms, .wk-thread__days { margin: 10px 0 0; font-size: 0.86rem; line-height: 1.9; color: var(--mf-colors-text-weak); }
.wk-thread__terms a, .wk-thread__days a { color: inherit; text-decoration: underline; text-underline-offset: 3px; }
.wk-thread__terms a:hover, .wk-thread__days a:hover { color: var(--mf-colors-text-accent-mango); }
.wk-read { margin: 0 0 16px; padding: 14px 18px 12px; border-left: 3px solid var(--mf-colors-text-accent-mango, #B45309); background: #FBF7F0; border-radius: 0 8px 8px 0; }
.wk-read__t { margin: 0 0 8px; font-size: 0.8rem; font-weight: 800; letter-spacing: .12em; color: var(--mf-colors-text-accent-mango, #B45309); }
.wk-read ul { margin: 0; padding-left: 18px; }
.wk-thread .wk-read li { margin: 0 0 8px; font-size: 0.93rem; line-height: 1.85; color: var(--mf-colors-text-body, #3A332C); }
.wk-thread .wk-read li:last-child { margin-bottom: 0; }
.wk-chart { margin: 6px 0 18px; padding: 16px 18px 12px; background: var(--mf-colors-background-neutral, #F7F5F2); border-radius: 10px; }
.wk-chart__t { margin: 0 0 2px; font-size: 0.92rem; font-weight: 800; line-height: 1.5; }
.wk-chart__sub { margin: 0 0 12px; font-size: 0.78rem; letter-spacing: .02em; opacity: .72; }
.wk-chart svg { display: block; width: 100%; height: auto; }
.wk-chart__v { font-size: 12px; font-weight: 700; fill: #3A332C; font-variant-numeric: tabular-nums; }
.wk-chart__lb { font-size: 12px; fill: #6B6257; }
.wk-chart__src { margin: 10px 0 0; font-size: 0.76rem; line-height: 1.7; opacity: .72; }
.wk-nav { margin-top: 30px; font-size: 0.88rem; line-height: 1.9; }
.wk-nav a { color: var(--mf-colors-text-accent-mango); text-decoration: none; margin-right: 16px; }
.wk-index__group { margin: 0 0 26px; }
.wk-index__group h2 { font-size: 1.05rem; font-weight: 800; margin: 0 0 10px; }
.wk-index__item { display: block; padding: 10px 0; border-top: 1px solid var(--mf-colors-border-weak, #ECE5D6); text-decoration: none; color: inherit; }
.wk-index__item:hover .wk-index__t { color: var(--mf-colors-text-accent-mango); }
.wk-index__d { font-size: 0.78rem; color: var(--mf-colors-text-weak); letter-spacing: .04em; }
.wk-index__t { display: block; margin-top: 3px; font-weight: 700; font-size: 1rem; line-height: 1.5; }
.wk-index__l { display: block; margin-top: 4px; font-size: 0.84rem; line-height: 1.75; color: var(--mf-colors-text-weak); }
"""


def head_html(title, desc, url, extra_ld=""):
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s">
<meta property="og:title" content="%s">
<meta property="og:description" content="%s">
<meta property="og:type" content="article">
<meta property="og:url" content="%s">
%s
<link rel="stylesheet" href="/css/mangofolio-tokens-v09.css">
<link rel="stylesheet" href="/css/site.css">
<style>%s</style>
<script defer data-site="a7s_IKhubrquCXoLVqQaKfLIxlIIwzkalZhLpJLOIpzBRqtxQJJUuWyPEvXnmJbLrHER" data-url-privacy="standard" referrerpolicy="no-referrer" src="https://a7s.ai/js/a7s-privacy.js"></script>
</head>
<body>
""" % (escape(title), escape(desc), url, escape(title), escape(desc), url, extra_ld, WEEKLY_CSS)


def ld_collection(title, desc, url, items, week_start):
    obj = {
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
                {"@type": "ListItem", "position": i + 1, "name": it.get("headline", ""),
                 "url": "%s/weekly/%s#t%d" % (BASE, week_start, i + 1)}
                for i, it in enumerate(items)
            ],
        },
    }
    return '<script type="application/ld+json">\n%s\n</script>' % json.dumps(obj, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 风格闸门
# 规则事实源：D:\ObsidianVault\00-Meta\内容线-写作SOP-行为文档.md 「表达纪律」
# 本节只做机械检索，命中必改；不替代人工读稿。

# 词表与匹配逻辑已抽为独立可复用模块（供其它项目复用）：
#   scripts/lint_rules.json —— 词表事实源（含分类、严重级别、消息模板、结构规则）
#   scripts/story_lint.py   —— 检查函数 + CLI，可对文本或 JSON 字段检查并输出结构化结果
# 旧签名 lint_narrative(data) -> (fatals, warns) 由新模块原样提供，行为不变。

def cmd_lint(week_start):
    src = os.path.join(WEEKLY_DATA, week_start + ".json")
    if not os.path.exists(src):
        print("找不到叙事 JSON：%s" % src)
        return 1
    data = json.load(open(src, encoding="utf-8"))
    fatals, warns = lint_narrative(data)
    print("风格闸门 · %s" % week_start)
    if fatals:
        print("必改 %d 处：" % len(fatals))
        for where, why in fatals:
            print("  [必改] %s：%s" % (where, why))
    else:
        print("必改 0 处")
    if warns:
        print("待定 %d 处（人工确认可否保留）：" % len(warns))
        for where, why in warns:
            print("  [待定] %s：%s" % (where, why))
    return 1 if fatals else 0


def _fmt_num(v, unit):
    s = ("%+.1f" % v) if abs(v - round(v)) > 1e-9 else ("%+d" % round(v))
    if unit == "%":
        return s + "%"
    return s


def render_chart(chart):
    """单图单观点：横向条形图，只用归档里已有的数字。"""
    items = chart.get("items") or []
    if not items:
        return ""
    unit = chart.get("unit", "")
    vals = [float(x.get("value", 0)) for x in items]
    maxabs = max(abs(v) for v in vals) or 1.0
    width, row_h, top, pad = 640, 46, 4, 4
    bar_w_max = width - pad * 2
    height = top + row_h * len(items) + 4

    out = ['<div class="wk-chart">']
    if chart.get("title"):
        out.append('<p class="wk-chart__t">%s</p>' % escape(chart["title"]))
    if chart.get("subtitle"):
        out.append('<p class="wk-chart__sub">%s</p>' % escape(chart["subtitle"]))
    out.append('<svg viewBox="0 0 %d %d" role="img" aria-label="%s">'
               % (width, height, escape(chart.get("title", "数据图"))))
    for i, it in enumerate(items):
        v = float(it.get("value", 0))
        y = top + i * row_h
        disp = it.get("disp") or _fmt_num(v, unit)
        color = "#F97316" if v >= 0 else "#C2410C"
        blen = max(3.0, abs(v) / maxabs * bar_w_max)
        out.append('<text class="wk-chart__lb" x="%d" y="%d">%s</text>'
                   % (pad, y + 13, escape(it.get("label", ""))))
        out.append('<text class="wk-chart__v" x="%d" y="%d" text-anchor="end">%s</text>'
                   % (width - pad, y + 13, escape(disp)))
        out.append('<rect x="%d" y="%d" width="%d" height="10" rx="3" fill="#EDE7DB"/>'
                   % (pad, y + 20, bar_w_max))
        out.append('<rect x="%d" y="%d" width="%.1f" height="10" rx="3" fill="%s"/>'
                   % (pad, y + 20, blen, color))
    out.append("</svg>")
    if chart.get("source"):
        out.append('<p class="wk-chart__src">%s</p>' % escape(chart["source"]))
    out.append("</div>")
    return "\n".join(out)


def render_week(data, weekly_list, header, footer):
    tidx = term_index()
    week_start = data["week_start"]
    week_end = data["week_end"]
    threads = data.get("threads", [])
    gaps = data.get("gaps", [])
    title = data.get("title", "每周回顾")
    lead = data.get("lead", "")
    url = "%s/weekly/%s" % (BASE, week_start)

    page_title = "%s - 投资词典每周回顾" % title
    desc = lead[:120] if lead else "%s 至 %s 的财经热点每周回顾" % (week_start, week_end)

    days = week_range(week_start, week_end)
    n_items = len(threads)

    parts = [head_html(page_title, desc, url, ld_collection(page_title, desc, url, threads, week_start)), header, "<main>"]
    parts.append('<section class="wk-hero"><div class="wrap">')
    parts.append('<p class="wk-eyebrow">每周回顾 · Weekly</p>')
    parts.append('<h1 class="wk-title">%s</h1>' % escape(title))
    if lead:
        parts.append('<p class="wk-lead">%s</p>' % escape(lead))
    parts.append('<p class="wk-meta"><span>%s – %s</span><span>%d 条主线</span></p>'
                 % (cn_date(week_start), cn_date(week_end), n_items))
    if gaps:
        parts.append('<p class="wk-gap">本周有 %d 天没有热词归档（%s），下面的梳理基于已归档的其余 %d 天。'
                     % (len(gaps), "、".join(cn_date(g) for g in gaps), len(days) - len(gaps)))
        parts.append('</p>')
    parts.append("</div></section>")

    parts.append('<section class="wk-main"><div class="wrap">')
    for i, t in enumerate(threads, 1):
        parts.append('<article class="wk-thread" id="t%d">' % i)
        parts.append('<div class="wk-thread__head"><span class="wk-thread__no">0%d</span>'
                     '<h2 class="wk-thread__title">%s</h2></div>' % (i, escape(t.get("headline", ""))))
        reads = [x for x in (t.get("read") or []) if (x or "").strip()]
        if reads:
            parts.append('<div class="wk-read"><p class="wk-read__t">怎么看</p><ul>')
            for x in reads:
                parts.append("<li>%s</li>" % escape(x.strip()))
            parts.append("</ul></div>")
        for para in [p for p in (t.get("body", "") or "").split("\n\n") if p.strip()]:
            parts.append("<p>%s</p>" % escape(para.strip()))
        if t.get("chart"):
            parts.append(render_chart(t["chart"]))
        terms = t.get("terms") or []
        if terms:
            links = []
            for x in terms:
                nm = (x.get("name") or "").strip()
                u = (x.get("url") or "").strip() or tidx.get(nm)
                links.append('<a href="%s">%s</a>' % (escape(u), escape(nm)) if u else escape(nm))
            parts.append('<p class="wk-thread__terms">涉及词条：%s</p>' % "、".join(links))
        tdays = t.get("days") or []
        if tdays:
            dlinks = "、".join('<a href="/hot/%s">%s</a>' % (d, cn_date(d)) for d in tdays)
            parts.append('<p class="wk-thread__days">当日热词：%s</p>' % dlinks)
        parts.append("</article>")

    parts.append('<div class="wk-nav"><a href="/weekly">全部每周回顾</a><a href="/hot">每日热词归档</a></div>')
    parts.append("</div></section></main>")
    parts.append(footer)
    parts.append("</body>\n</html>\n")
    return "\n".join(parts)


def render_index(weekly_all, header, footer):
    title = "每周回顾：一周财经热点串成一条线 - 投资词典"
    desc = "已收录 %d 期。每周一回顾上一周的财经热点，把分散的每日热词串成 3 条主线，说清楚发生了什么、对你的钱意味着什么。" % len(weekly_all)
    url = BASE + "/weekly"

    groups = {}
    for w in weekly_all:
        d = parse_date(w["week_start"])
        key = (d.year, d.month)
        groups.setdefault(key, []).append(w)

    parts = [head_html(title, desc, url), header, "<main>"]
    parts.append('<section class="wk-hero"><div class="wrap">')
    parts.append('<p class="wk-eyebrow">每周回顾 · Weekly</p>')
    parts.append('<h1 class="wk-title">每周回顾</h1>')
    parts.append('<p class="wk-lead">周一回顾上一周：把分散在每天的财经热词串成几条主线，说清楚发生了什么、'
                 '为什么同时发生、对你的钱意味着什么。</p>')
    parts.append('<p class="wk-meta"><span>已收录 %d 期</span></p>' % len(weekly_all))
    parts.append("</div></section>")

    parts.append('<section class="wk-main"><div class="wrap">')
    for key in sorted(groups.keys(), reverse=True):
        y, m = key
        parts.append('<div class="wk-index__group"><h2>%d 年 %d 月</h2>' % (y, m))
        for w in sorted(groups[key], key=lambda x: x["week_start"], reverse=True):
            parts.append('<a class="wk-index__item" href="/weekly/%s">' % w["week_start"])
            parts.append('<span class="wk-index__d">%s – %s</span>' % (cn_date(w["week_start"]), cn_date(w["week_end"])))
            parts.append('<span class="wk-index__t">%s</span>' % escape(w.get("title", "")))
            if w.get("lead"):
                parts.append('<span class="wk-index__l">%s</span>' % escape(w["lead"][:110]))
            parts.append("</a>")
        parts.append("</div>")
    parts.append("</div></section></main>")
    parts.append(footer)
    parts.append("</body>\n</html>\n")
    return "\n".join(parts)


def load_all_weekly():
    out = []
    if not os.path.isdir(WEEKLY_DATA):
        return out
    for name in sorted(os.listdir(WEEKLY_DATA)):
        if not name.endswith(".json"):
            continue
        try:
            out.append(json.load(open(os.path.join(WEEKLY_DATA, name), encoding="utf-8")))
        except Exception:
            continue
    return out


def cmd_build(week_start, dry_run=False):
    src = os.path.join(WEEKLY_DATA, week_start + ".json")
    if not os.path.exists(src):
        print("找不到叙事 JSON：%s" % src)
        print("先按 SKILL.md 第 6 步生成叙事 JSON 再来渲染。")
        return 1
    data = json.load(open(src, encoding="utf-8"))
    for k in ("week_start", "week_end", "title", "threads"):
        if not data.get(k):
            print("叙事 JSON 缺字段：%s" % k)
            return 1
    if data.get("next_week"):
        print("叙事 JSON 还带 next_week：按要求不写下周预测，先删掉再渲染。")
        return 1
    _f, _w = lint_narrative(data)
    if _f:
        print("风格闸门未过，%d 处必改，先跑 --lint 看清楚：不渲染。" % len(_f))
        return 1

    header, footer = load_site_parts()
    weekly_all = load_all_weekly()

    html = render_week(data, weekly_all, header, footer)
    idx = render_index(weekly_all, header, footer)

    if dry_run:
        print("[dry-run] 周报页 %d 字，索引 %d 字，未落盘" % (len(html), len(idx)))
        print("[dry-run] 主线 %d 条，缺口 %d 天" % (len(data["threads"]), len(data.get("gaps", []))))
        return 0

    os.makedirs(OUT, exist_ok=True)
    p1 = os.path.join(OUT, week_start + ".html")
    p2 = os.path.join(OUT, "index.html")
    open(p1, "w", encoding="utf-8", newline="\n").write(html)
    open(p2, "w", encoding="utf-8", newline="\n").write(idx)
    print("已生成：")
    print("  %s" % p1)
    print("  %s" % p2)
    print("线上地址：%s/weekly/%s" % (BASE, week_start))
    print("主线 %d 条，缺口 %d 天" % (len(data["threads"]), len(data.get("gaps", []))))
    return 0


def main():
    ap = argparse.ArgumentParser(description="财经热词周报：自检 + 渲染")
    ap.add_argument("--check", nargs=2, metavar=("START", "END"), help="检查区间内归档是否齐全")
    ap.add_argument("--build", metavar="WEEK_START", help="按叙事 JSON 渲染站点页")
    ap.add_argument("--lint", metavar="WEEK_START", help="按写作 SOP 表达纪律做风格闸门检查")
    ap.add_argument("--dry-run", action="store_true", help="只预览不落盘")
    args = ap.parse_args()

    if args.check:
        return cmd_check(args.check[0], args.check[1])
    if args.lint:
        return cmd_lint(args.lint)
    if args.build:
        return cmd_build(args.build, args.dry_run)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
