# -*- coding: utf-8 -*-
"""
build-chapter-pages.py —— 由 dictionary.json + data/chapters.json 生成 22 个篇章聚合页

背景（2026-12-08 审计）：全站 22 个篇章、1171 个词条，但篇章只是首页锚点
（/#第十一篇...），站内没有一个可被收录的篇章 URL，22 个栏目级搜索词全丢；
1171 个词条页的面包屑也指向首页锚点，内链是星型（首页→内页），没有中间层。

产出：web/chapter/<slug>.html  （cleanUrls 下即 /chapter/<slug>）
  1. TDK 按「目录页」体例：title = 篇章名：kw1、kw2… N 个词条 - 投资词典
  2. 面包屑 投资词典 › 全部词条 › 本篇
  3. 词条列表（词名 + 卡片钩子），全量，不截断
  4. 上一篇 / 下一篇 + 全部词条
  5. JSON-LD：CollectionPage + ItemList + BreadcrumbList

用法：
    python scripts/build-chapter-pages.py            # dry-run，只报数字与超长告警
    python scripts/build-chapter-pages.py --apply    # 落盘
"""
import json
import os
import re
import sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DATA = os.path.join(WEB, "dictionary.json")
META = os.path.join(WEB, "data", "chapters.json")
OUT = os.path.join(WEB, "chapter")
BASE = "https://dictionary.mangofolio.com"
SAFE = "-_.!~*'()"

SITE_HEADER = """<header class="site-header">
  <a class="brand" href="/">投资词典<span class="brand-en">Invest Dictionary</span></a>
  <nav class="site-nav" aria-label="主导航">
    <a href="/dictionary">全部词条</a>
    <a href="/cheatsheet">速查表</a>
    <a href="/#daily-hot">今日热词</a>
    <a href="/#skills">7 个场景</a>
    <a href="/#howto">怎么用</a>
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
.ch-band { padding: 0; }
.ch-hero { padding-block: 26px 24px; }
.ch-eyebrow { margin: 0 0 6px; font-size: 0.74rem; letter-spacing: .14em; font-weight: 700; text-transform: uppercase; opacity: .82; }
.ch-title { margin: 0; font-family: var(--mf-fonts-display); font-size: clamp(1.9rem, 5vw, 2.8rem); font-weight: 900; line-height: 1.15; }
.ch-lead { max-width: 46em; margin: 12px 0 0; font-size: 1rem; line-height: 1.8; }
.ch-meta { margin: 14px 0 0; font-size: 0.84rem; opacity: .88; }
.ch-meta a { color: inherit; text-decoration: underline; text-underline-offset: 3px; }
.ch-crumb { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 0 0 18px; font-size: 0.8rem; color: var(--mf-colors-text-weak); }
.ch-crumb a { color: var(--mf-colors-text-weak); text-decoration: none; }
.ch-crumb a:hover { color: var(--mf-colors-text-accent-mango); }
.ch-main { padding-block: 32px 44px; }
.ch-sec { margin: 0 0 14px; font-size: 0.78rem; letter-spacing: .1em; font-weight: 700; color: var(--mf-colors-text-weak); }
.ch-sec--pager { margin-top: 34px; }
.ch-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2px 22px; }
.ch-item { display: grid; grid-template-columns: 2.2em minmax(0, 1fr); gap: 0 6px; padding: 9px 2px; border-bottom: 1px dashed var(--mf-colors-border); text-decoration: none; }
.ch-item:hover { background: var(--mf-colors-surface-soft, rgba(0,0,0,.02)); }
.ch-no { font-size: 0.72rem; font-variant-numeric: tabular-nums; color: var(--mf-colors-text-weak); padding-top: 3px; }
.ch-name { font-weight: 700; color: var(--mf-colors-text-strong); font-size: 0.97rem; }
.ch-hook { grid-column: 2; font-size: 0.82rem; color: var(--mf-colors-text-weak); line-height: 1.55; }
.ch-pager { display: flex; flex-wrap: wrap; gap: 10px; margin: 0 0 8px; }
.ch-pager a { flex: 1 1 200px; padding: 12px 14px; border: 1px solid var(--mf-colors-border); border-radius: 10px; text-decoration: none; color: var(--mf-colors-text-strong); font-size: 0.9rem; }
.ch-pager a:hover { border-color: var(--mf-colors-text-accent-mango); }
.ch-pager span { display: block; font-size: 0.72rem; color: var(--mf-colors-text-weak); margin-bottom: 4px; }
/* 手机页头：导航项多，右侧「随机一词」浮动按钮会压住文字，篇章页只留 3 项 */
@media (max-width: 660px) {
  .chapter-page .site-nav > a[href="/#daily-hot"],
  .chapter-page .site-nav > a[href="/#skills"],
  .chapter-page .site-nav > a[href="/#howto"],
  .chapter-page .site-nav > a[href="/guide"] { display: none; }
}
@media (max-width: 720px) {
  .ch-list { grid-template-columns: 1fr; }
  .ch-hero { padding-block: 20px 18px; }
  .ch-main { padding-block: 22px 40px; }
}
"""


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def clean_term(t):
    """词名去括注，用于 TDK 关键词。'风险（系统性…）' → '风险'。"""
    return re.split(r"[（(]", t)[0].strip()


def make_title(name, n, kws):
    """目录页 title：篇章名 + 关键词 + 词条数 + 站名，超过 32 字逐级退让。

    搜索结果里中文标题约 30–32 字就到头，超出的部分等于白写，所以宁可少一个关键词。
    """
    patterns = [
        f"{name}：{kws[0]}、{kws[1]}等 {n} 个词条 - 投资词典",   # 2 词 + 站名
        f"{name}：{kws[0]}等 {n} 个词条 - 投资词典",             # 1 词 + 站名
        f"{name}：{kws[0]}等 {n} 个词条",                        # 1 词，无站名
        f"{name} · {n} 个词条",
    ]
    for t in patterns:
        if len(t) <= 32:
            return t
    return patterns[-1]


def make_desc(name, n, kws, intro, limit=118):
    """目录页 description：词条数 + 前几个词名 + 篇章导语，超长按标点截断。

    导语本身已经点了词名（多数篇章都是这么写的），就不再重复列一遍关键词，
    否则会出现「共 151 个词条：GDP、CPI…。GDP、CPI…」这种重复。
    """
    listed = any(k and k in intro for k in kws[:2])
    head = f"{name}共 {n} 个词条。" if listed else f"{name}共 {n} 个词条：{'、'.join(kws[:4])}等。"
    body = head + intro
    if len(body) <= limit:
        return body
    body = f"{name}共 {n} 个词条。" + intro
    if len(body) <= limit:
        return body
    cut = body[:limit]
    for p in ("。", "；", "，"):
        k = cut.rfind(p)
        if k > limit * 0.6:
            return cut[:k + 1]
    return cut.rstrip("，、；") + "。"


def main():
    apply = "--apply" in sys.argv
    djson = json.load(open(DATA, encoding="utf-8"))
    meta = json.load(open(META, encoding="utf-8"))
    items = meta["items"]

    groups = {}
    for e in djson:
        groups.setdefault(e["chapter"], []).append(e)

    # 数据自检：章节名必须逐字对上，否则页面会空
    missing = [it["chapter"] for it in items if it["chapter"] not in groups]
    extra = [ch for ch in groups if ch not in {it["chapter"] for it in items}]
    if missing or extra:
        print("章节名对不上，已中止：")
        print("  chapters.json 有、dictionary.json 没有：", missing)
        print("  dictionary.json 有、chapters.json 没有：", extra)
        sys.exit(1)

    os.makedirs(OUT, exist_ok=True)
    warns = []
    total_bytes = 0

    for idx, it in enumerate(items):
        ch = it["chapter"]
        entries = groups[ch]
        n = len(entries)
        slug = it["slug"]
        prev_it = items[idx - 1] if idx > 0 else None
        next_it = items[idx + 1] if idx < len(items) - 1 else None

        kws = [clean_term(e["title"]) for e in entries]

        title = make_title(it["name"], n, kws)
        desc = make_desc(it["name"], n, kws, it["intro"])
        if len(title) > 34:
            warns.append(f"[title {len(title)}] {slug}")
        if not (60 <= len(desc) <= 130):
            warns.append(f"[desc {len(desc)}] {slug}")

        url = f"{BASE}/chapter/{quote(slug, safe=SAFE)}"

        rows = []
        for i, e in enumerate(entries, 1):
            href = "/terms/" + quote(e["filename"][:-5] if e["filename"].endswith(".html") else e["filename"], safe=SAFE)
            hook = (e.get("card_titles") or [""])[0]
            rows.append(
                f'      <a class="ch-item" href="{esc(href)}">'
                f'<span class="ch-no">{i:02d}</span>'
                f'<span class="ch-name">{esc(e["title"])}</span>'
                f'<span class="ch-hook">{esc(hook)}</span></a>'
            )

        pager = []
        if prev_it:
            pager.append(f'<a href="/chapter/{quote(prev_it["slug"], safe=SAFE)}"><span>← 上一篇</span>{esc(prev_it["name"])}</a>')
        pager.append('<a href="/dictionary"><span>全部</span>1171 个词条 · 22 个篇章</a>')
        if next_it:
            pager.append(f'<a href="/chapter/{quote(next_it["slug"], safe=SAFE)}"><span>下一篇 →</span>{esc(next_it["name"])}</a>')

        ld_collection = {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": title,
            "description": desc,
            "url": url,
            "isPartOf": {"@type": "WebSite", "name": "投资词典 · Invest Dictionary", "url": BASE + "/"},
            "mainEntity": {
                "@type": "ItemList",
                "numberOfItems": n,
                "itemListElement": [
                    {"@type": "ListItem", "position": i, "name": e["title"],
                     "url": f"{BASE}/terms/{quote(e['filename'][:-5] if e['filename'].endswith('.html') else e['filename'], safe=SAFE)}"}
                    for i, e in enumerate(entries, 1)
                ],
            },
        }
        ld_crumb = {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "投资词典", "item": BASE + "/"},
                {"@type": "ListItem", "position": 2, "name": "全部词条", "item": BASE + "/dictionary"},
                {"@type": "ListItem", "position": 3, "name": it["name"], "item": url},
            ],
        }

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="{esc('、'.join(kws[:8]))}">
<link rel="canonical" href="{esc(url)}">

<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{BASE}/og-cover.png">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">

<script type="application/ld+json">
{json.dumps(ld_collection, ensure_ascii=False, indent=2)}
</script>
<script type="application/ld+json">
{json.dumps(ld_crumb, ensure_ascii=False, indent=2)}
</script>

<link rel="stylesheet" href="/css/mangofolio-tokens-v09.css">
<link rel="stylesheet" href="/css/site.css">
<link rel="manifest" href="/manifest.json">
<style>
{PAGE_CSS}</style>
<script defer data-site="a7s_IKhubrquCXoLVqQaKfLIxlIIwzkalZhLpJLOIpzBRqtxQJJUuWyPEvXnmJbLrHER" data-url-privacy="standard" referrerpolicy="no-referrer" src="https://a7s.ai/js/a7s-privacy.js"></script>
</head>
<body class="chapter-page">
{SITE_HEADER}

<section class="band band--mango band--tight ch-band">
  <div class="wrap ch-hero">
    <p class="ch-eyebrow">INVEST DICTIONARY · 第 {it['no']} 篇</p>
    <h1 class="ch-title">{esc(it['name'])}</h1>
    <p class="ch-lead">{esc(it['intro'])}</p>
    <p class="ch-meta">{n} 个词条 · 点词进词条页，右侧「AI 解读」可生成提问提示词 · <a href="/dictionary">回到完整词库</a></p>
  </div>
</section>

<main class="band band--base ch-band" id="main">
  <div class="wrap ch-main">
    <nav class="ch-crumb" aria-label="面包屑导航">
      <a href="/">投资词典</a><span>›</span><a href="/dictionary">全部词条</a><span>›</span><span>{esc(it['name'])}</span>
    </nav>
    <h2 class="ch-sec">本篇 {n} 个词条</h2>
    <div class="ch-list">
{chr(10).join(rows)}
    </div>
    <h2 class="ch-sec ch-sec--pager">相邻篇章</h2>
    <nav class="ch-pager" aria-label="篇章导航">
      {chr(10).join('      ' + p for p in pager)}
    </nav>
  </div>
</main>

{SITE_FOOTER}
<script defer src="/js/tracker.js"></script>
</body>
</html>
"""
        total_bytes += len(html.encode("utf-8"))
        if apply:
            with open(os.path.join(OUT, slug + ".html"), "w", encoding="utf-8") as f:
                f.write(html)
        print(f"{it['no']:>2} {slug:<22} {n:>4} 词条  title {len(title):>2} 字  desc {len(desc):>3} 字  {len(html.encode('utf-8'))//1024} KB")

    print(f"\n{'已生成' if apply else 'DRY-RUN'}：{len(items)} 个篇章页，合计 {total_bytes/1024:.0f} KB")
    if warns:
        print("告警：")
        for w in warns:
            print("  ", w)


if __name__ == "__main__":
    main()
