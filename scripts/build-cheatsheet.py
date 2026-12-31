# -*- coding: utf-8 -*-
"""
build-cheatsheet.py —— 全站速查表 /cheatsheet

为什么要有这一页（2026-12-10）：
  站点已有四种视图 —— 首页（门面）、/dictionary（词库导航，要点开）、
  /chapter × 22（一篇一篇看）、/terms × 1174（单个词的详情）。
  缺的是「一页扫完」：不想逐篇翻、也不想一个个点的人，需要一个地方
  把所有词和它的一句话摊在同一屏里，靠 Ctrl+F 或页内搜索直接命中。

  这是「浏览」和「查阅」的区别。浏览靠篇章，查阅靠一张表。

内容从哪来：
  每个词条页正文第一张卡的 .card-quote（「一句话：xxx」），全站覆盖 92%。
  这是现成文案，不新写、不编造。缺失的就留空，不补假话。

出链说明：
  这一页会输出约 1174 条词条链接。这不是「首页出链过多」那种问题 ——
  首页是门面，链接要收；速查表是索引，链接全量正是它的职责
  （glossary index 的标准形态）。审计脚本的出链阈值只对首页判定。

用法：
    python scripts/build-cheatsheet.py            # dry-run
    python scripts/build-cheatsheet.py --apply    # 落盘
"""
import importlib.util
import json
import os
import re
import sys
import datetime
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DICT = os.path.join(WEB, "dictionary.json")
META = os.path.join(WEB, "data", "chapters.json")
TERMS = os.path.join(WEB, "terms")
OUT = os.path.join(WEB, "cheatsheet.html")
BASE = "https://dictionary.mangofolio.com"
SAFE = "-_.!~*'()"

# 骨架与篇章页共用一份，避免页头页脚两处维护、日后改一处漏一处
_cp_path = os.path.join(ROOT, "scripts", "build-chapter-pages.py")
_spec = importlib.util.spec_from_file_location("build_chapter_pages", _cp_path)
_cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cp)
SITE_HEADER = _cp.SITE_HEADER
SITE_FOOTER = _cp.SITE_FOOTER
# 当前页在导航里要高亮，跟 /dictionary 的写法一致
SITE_HEADER = SITE_HEADER.replace(
    '<a href="/cheatsheet">速查表</a>',
    '<a href="/cheatsheet" class="is-active" aria-current="page">速查表</a>')

QUOTE_PRE = re.compile(r"^\s*一句话[^：:]{0,8}[：:]\s*")
MAX_LINE = 62

CSS = """
.cheat-page .ch-band { padding: 0; }
.cheat-page .ch-hero { padding-block: 24px 22px; }
.cheat-page .ch-eyebrow { margin: 0 0 6px; font-size: .74rem; letter-spacing: .14em; font-weight: 700; text-transform: uppercase; opacity: .82; }
.cheat-page .ch-title { margin: 0; font-family: var(--mf-fonts-display); font-size: clamp(1.85rem, 5vw, 2.7rem); font-weight: 900; line-height: 1.15; }
.cheat-page .ch-lead { max-width: 44em; margin: 12px 0 0; font-size: 1rem; line-height: 1.8; }
.cheat-page .ch-meta { margin: 12px 0 0; font-size: .84rem; opacity: .88; }

.cheat-main { padding-block: 26px 48px; }

/* 查找条 */
.cheat-find { position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
  padding: 10px 0 10px; margin: 0 0 6px; background: var(--mf-colors-background-base, #fff); border-bottom: 1px solid var(--mf-colors-border); }
.cheat-find input { flex: 1 1 240px; min-width: 0; padding: 9px 12px; font-size: .92rem; font-family: inherit;
  color: var(--mf-colors-text-strong); background: var(--mf-colors-background-surface, #FFFDF9);
  border: 1px solid var(--mf-colors-border-strong, #D9CDB8); border-radius: 10px;
  box-shadow: 0 1px 2px rgba(36, 22, 16, .06); }
.cheat-find input:focus { outline: 2px solid var(--mf-colors-text-accent-mango); outline-offset: 1px; border-color: transparent; }
.cheat-find__n { font-size: .82rem; color: var(--mf-colors-text-weak); font-variant-numeric: tabular-nums; white-space: nowrap; }
.cheat-find__n b { color: var(--mf-colors-text-strong); font-size: .95rem; }

/* 篇章锚点导航 */
.cheat-jump { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 26px; }
.cheat-jump a { padding: 5px 10px; font-size: .8rem; color: var(--mf-colors-text-weak); text-decoration: none;
  border: 1px solid var(--mf-colors-border-weak, #ECE5D6); border-radius: 999px; }
.cheat-jump a:hover { color: var(--mf-colors-text-accent-mango); border-color: var(--mf-colors-text-accent-mango); }

/* 分组 */
.cheat-sec { margin: 0 0 30px; scroll-margin-top: 66px; }
.cheat-sec__h { display: flex; align-items: baseline; gap: 10px; margin: 0 0 4px; padding: 0 0 6px;
  font-size: 1.02rem; font-weight: 800; color: var(--mf-colors-text-strong);
  border-bottom: 2px solid var(--mf-colors-text-accent-mango); }
.cheat-sec__h a { color: inherit; text-decoration: none; }
.cheat-sec__h a:hover { color: var(--mf-colors-text-accent-mango); }
.cheat-sec__n { font-size: .76rem; font-weight: 600; color: var(--mf-colors-text-weak); font-variant-numeric: tabular-nums; }

/* 表格：词 / 一句话 */
.cheat-tbl { width: 100%; border-collapse: collapse; table-layout: fixed; }
.cheat-tbl col.c1 { width: 21%; min-width: 148px; }
.cheat-tbl td { padding: 7px 0; vertical-align: top; border-bottom: 1px dashed var(--mf-colors-border-weak, #ECE5D6); }
.cheat-tbl tr:last-child td { border-bottom: 0; }
.cheat-tbl td.c1 { padding-right: 14px; }
.cheat-tbl td.c1 a { font-weight: 700; font-size: .9rem; color: var(--mf-colors-text-strong); text-decoration: none;
  word-break: break-word; }
.cheat-tbl td.c1 a:hover { color: var(--mf-colors-text-accent-mango); text-decoration: underline; text-underline-offset: 3px; }
.cheat-tbl td.c2 { font-size: .87rem; line-height: 1.7; color: var(--mf-colors-text-weak); }
.cheat-tbl td.c2.cheat-none { color: var(--mf-colors-text-weak); opacity: .5; }

.cheat-empty { margin: 40px 0; font-size: .95rem; color: var(--mf-colors-text-weak); text-align: center; }
[hidden] { display: none !important; }

@media (max-width: 680px) {
  .cheat-page .site-nav > a[href="/#daily-hot"],
  .cheat-page .site-nav > a[href="/#skills"],
  .cheat-page .site-nav > a[href="/#howto"],
  .cheat-page .site-nav > a[href="/guide"] { display: none; }
  .cheat-tbl, .cheat-tbl tbody, .cheat-tbl tr, .cheat-tbl td { display: block; width: auto; }
  .cheat-tbl col { display: none; }
  .cheat-tbl tr { padding: 8px 0; border-bottom: 1px dashed var(--mf-colors-border-weak, #ECE5D6); }
  .cheat-tbl tr:last-child { border-bottom: 0; }
  .cheat-tbl td { padding: 0; border: 0; }
  .cheat-tbl td.c1 { padding: 0 0 4px; }
  .cheat-tbl td.c2 { font-size: .84rem; }
  .cheat-jump { margin-bottom: 20px; }
  .cheat-sec { margin-bottom: 24px; }
}
"""

JS = """
(function () {
  var q = document.getElementById('cheatQ');
  if (!q) return;
  var rows = Array.prototype.slice.call(document.querySelectorAll('.cheat-tbl tbody tr'));
  var secs = Array.prototype.slice.call(document.querySelectorAll('.cheat-sec'));
  var nEl = document.getElementById('cheatN');
  var empty = document.getElementById('cheatEmpty');

  function run() {
    var k = q.value.trim().toLowerCase();
    var n = 0;
    rows.forEach(function (r) {
      var hit = !k || r.textContent.toLowerCase().indexOf(k) >= 0;
      r.hidden = !hit;
      if (hit) n++;
    });
    secs.forEach(function (s) {
      var leaves = s.querySelectorAll('tbody tr');
      var shown = 0;
      for (var i = 0; i < leaves.length; i++) if (!leaves[i].hidden) shown++;
      s.hidden = shown === 0;
      var badge = s.querySelector('.cheat-sec__n');
      if (badge) badge.textContent = shown;
    });
    if (nEl) nEl.textContent = n;
    if (empty) empty.hidden = n !== 0;
    var jump = document.querySelector('.cheat-jump');
    if (jump) jump.hidden = k.length > 0;
  }
  q.addEventListener('input', run);
  q.addEventListener('search', run);
  run();
})();
"""


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))


def strip_tags(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()


def one_line(fname):
    """取词条页 ① 号卡里的「一句话」。取不到返回空串，不编。"""
    p = os.path.join(TERMS, fname)
    if not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8") as f:
        h = f.read()
    m = re.search(r'<div class="card-quote">(.*?)</div>', h, re.S)
    if not m:
        return ""
    t = QUOTE_PRE.sub("", strip_tags(m.group(1)))
    if len(t) > MAX_LINE:
        t = t[:MAX_LINE - 1].rstrip("，、；：,;: ") + "…"
    return t


def term_href(item):
    return "/terms/" + quote(item["slug"], safe=SAFE)


def build(d):
    meta = json.load(open(META, encoding="utf-8"))
    chapters = meta["items"]
    today = datetime.date.today().isoformat()

    by_ch = {}
    for it in d:
        by_ch.setdefault(it["chapter"], []).append(it)

    total = len(d)
    with_line = 0

    L = []
    L.append('<!doctype html>')
    L.append('<html lang="zh-CN">')
    L.append('<head>')
    L.append('<meta charset="utf-8">')
    L.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    title = "理财术语速查表 · %d 个词条一句话说清 - 投资词典" % total
    desc = ("%d 个理财词条按 %d 个篇章排成一张速查表，每个词一句话说清是什么，"
            "不用逐个点开。扫一遍就知道哪个词该细看。不荐股、不预测涨跌。" % (total, len(chapters)))
    L.append('<title>%s</title>' % esc(title))
    L.append('<meta name="description" content="%s">' % esc(desc))
    L.append('<link rel="canonical" href="%s/cheatsheet">' % BASE)
    L.append('<meta property="og:type" content="website">')
    L.append('<meta property="og:title" content="%s">' % esc(title))
    L.append('<meta property="og:description" content="%s">' % esc(desc))
    L.append('<meta name="twitter:card" content="summary">')
    L.append('<link rel="stylesheet" href="/css/site.css">')
    L.append('<style>%s</style>' % CSS)
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "name": title, "description": desc,
             "url": BASE + "/cheatsheet", "inLanguage": "zh-CN",
             "isPartOf": {"@type": "WebSite", "name": "投资词典", "url": BASE}},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "投资词典", "item": BASE},
                {"@type": "ListItem", "position": 2, "name": "速查表", "item": BASE + "/cheatsheet"},
            ]},
        ],
    }
    L.append('<script type="application/ld+json">%s</script>'
             % json.dumps(ld, ensure_ascii=False, separators=(",", ":")))
    L.append('<script defer data-site="a7s_IKhubrquCXoLVqQaKfLIxlIIwzkalZhLpJLOIpzBRqtxQJJUuWyPEvXnmJbLrHER" data-url-privacy="standard" referrerpolicy="no-referrer" src="https://a7s.ai/js/a7s-privacy.js"></script>')
    L.append('</head>')
    L.append('<body class="cheat-page">')
    L.append(SITE_HEADER)
    L.append('')
    L.append('<section class="band band--mango band--tight ch-band">')
    L.append('  <div class="wrap ch-hero">')
    L.append('    <p class="ch-eyebrow">INVEST DICTIONARY · 速查</p>')
    L.append('    <h1 class="ch-title">理财术语速查表</h1>')
    L.append('    <p class="ch-lead">%d 个词，每个一句话，按 %d 个篇章排开。'
             '不想一篇篇翻的时候，在这页按 Ctrl+F 搜，或者用下面的框即时筛。</p>' % (total, len(chapters)))
    L.append('    <p class="ch-meta">共 %d 个词条 · 最后更新：%s · '
             '<a href="/dictionary">按篇章浏览</a></p>' % (total, today))
    L.append('  </div>')
    L.append('</section>')
    L.append('')
    L.append('<main class="wrap cheat-main">')
    L.append('  <div class="cheat-find">')
    L.append('    <input id="cheatQ" type="search" placeholder="输入词名或关键词，即时筛选" '
             'aria-label="筛选词条" autocomplete="off">')
    L.append('    <span class="cheat-find__n">显示 <b id="cheatN">%d</b> / %d</span>' % (total, total))
    L.append('  </div>')
    L.append('  <nav class="cheat-jump" aria-label="跳转到篇章">')
    for i, ch in enumerate(chapters, 1):
        L.append('    <a href="#ch-%02d">%s</a>' % (i, esc(ch["name"])))
    L.append('  </nav>')

    for i, ch in enumerate(chapters, 1):
        items = by_ch.get(ch["chapter"], [])
        L.append('  <section class="cheat-sec" id="ch-%02d">' % i)
        L.append('    <h2 class="cheat-sec__h"><a href="/chapter/%s">%s</a>'
                 '<span class="cheat-sec__n">%d</span></h2>'
                 % (quote(ch["slug"], safe=SAFE), esc(ch["chapter"]), len(items)))
        L.append('    <table class="cheat-tbl">')
        L.append('      <colgroup><col class="c1"><col></colgroup>')
        for it in items:
            line = one_line(it["filename"])
            if line:
                with_line += 1
                c2 = '<td class="c2">%s</td>' % esc(line)
            else:
                c2 = '<td class="c2 cheat-none">—</td>'
            L.append('      <tr><td class="c1"><a href="%s">%s</a></td>%s</tr>'
                     % (term_href(it), esc(it["title"]), c2))
        L.append('    </table>')
        L.append('  </section>')

    L.append('  <p class="cheat-empty" id="cheatEmpty" hidden>没有匹配的词。换个关键词试试，'
             '或者 <a href="/dictionary">按篇章浏览</a>。</p>')
    L.append('</main>')
    L.append('')
    L.append(SITE_FOOTER)
    L.append('<script>%s</script>' % JS)
    L.append('<script defer src="/js/tracker.js"></script>')
    L.append('</body>')
    L.append('</html>')
    return "\n".join(L), total, with_line


def main():
    apply = "--apply" in sys.argv
    d = json.load(open(DICT, encoding="utf-8"))
    html, total, with_line = build(d)
    old = 0
    if os.path.exists(OUT):
        old = os.path.getsize(OUT)
    print("[%s] %d 个词条，%d 条有「一句话」（%.0f%%）"
          % ("APPLY" if apply else "DRY", total, with_line, with_line * 100.0 / total))
    nbytes = len(html.encode("utf-8"))
    print("     页面体积 %d 字节（原 %d）" % (nbytes, old))
    if apply:
        with open(OUT, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        print("     已写入 %s" % OUT)
    else:
        print("     加 --apply 落盘")


if __name__ == "__main__":
    main()
