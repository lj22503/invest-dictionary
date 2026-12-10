# -*- coding: utf-8 -*-
"""
build-static-terms.py —— 把词条静态写进 HTML（P0-2：词条链接服务端可见）

问题：
  首页与词库页的词条此前 100% 由 JS 从 ALL_ENTRIES 渲染，HTML 源码里没有任何
  词条链接。不执行 JS 的爬虫（含多数 AI 抓取器、部分 SEO 工具）抓不到任何一个词条页。

方案（渐进增强，不破坏现有交互）：
  1. dictionary.html  静态输出完整 chapter/term 结构，样式与 JS 版完全一致。
     JS 启动后 el.chapters.innerHTML='' 会接管，用户无感；爬虫拿到静态版。
  2. index.html       静态输出「22 个篇章」卡片网格（2026-12-09 改）。
     原来这里是一个 <details> 折叠列表，把 1174 个词条全部直链摊在首页，
     首页出链 1245 条（审计阈值 300）。改成篇章卡片后：每张卡 1 条篇章
     链接 + 4 个入门词，首页出链降到 130 左右，同时把「首页 → 词条」的
     星型内链换成「首页 → 篇章 → 词条」三层。全量索引仍留在 /dictionary
     与 22 个 /chapter 页。

数据源：web/dictionary.json（唯一源），副标题优先复用 ALL_ENTRIES.card_titles[0]。

标记：插入内容被 <!-- STATIC-TERMS:BEGIN --> / <!-- STATIC-TERMS:END --> 包裹，
      重复执行会替换而非累积（幂等）。

用法：
  python scripts/build-static-terms.py            # dry-run
  python scripts/build-static-terms.py --apply    # 落盘
"""
import os
import re
import sys
import json
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
DATA = os.path.join(WEB, "dictionary.json")
META = os.path.join(WEB, "data", "chapters.json")
INDEX = os.path.join(WEB, "index.html")
DICT = os.path.join(WEB, "dictionary.html")

BEGIN = "<!-- STATIC-TERMS:BEGIN -->"
END = "<!-- STATIC-TERMS:END -->"
SAFE = "-_.!~*'()"


def js_encode(s):
    """模拟 JS encodeURIComponent：保留 A-Za-z0-9 与 -_.!~*'()"""
    return quote(s, safe=SAFE)


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def pad(n):
    return ("0" if n < 10 else "") + str(n)


def split_chapter(name):
    s = str(name or "")
    for sep in ("：", ":"):
        i = s.find(sep)
        if i > 0:
            return s[:i], (s[i + 1:].strip() or s)
    return "", s


def load():
    items = json.load(open(DATA, encoding="utf-8"))
    # 章节按首次出现顺序分组
    order, groups = [], {}
    for x in items:
        ch = x.get("chapter") or "未分类"
        if ch not in groups:
            groups[ch] = []
            order.append(ch)
        groups[ch].append(x)

    # 副标题：优先首页 ALL_ENTRIES 的 card_titles[0]（与站点展示一致）
    html = open(INDEX, encoding="utf-8", errors="replace").read()
    m = re.search(r"var ALL_ENTRIES = (\[.*?\]);", html, re.S)
    cards = {}
    if m:
        try:
            for e in json.loads(m.group(1)):
                k = e.get("file") or e.get("filename")
                ct = e.get("card_titles") or []
                if k and ct:
                    cards[k] = ct[0]
        except json.JSONDecodeError:
            pass
    return items, order, groups, cards


def load_meta():
    """篇章元数据（intro 导读 + 正式 slug），按 chapter 全名索引。"""
    try:
        m = json.load(open(META, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {it["chapter"]: it for it in m.get("items", []) if it.get("chapter")}


def link(x):
    fn = x.get("filename", "")
    stem = fn[:-5] if fn.endswith(".html") else fn
    return "terms/" + js_encode(stem)


def chapter_slug(short_name):
    """篇章短名 → /chapter 路径段。与 build-chapter-pages.py 的 slug 同一规则：
    "投资武器库 · 股票篇" → "投资武器库-股票篇"。"""
    return re.sub(r"\s*·\s*", "-", short_name).strip()


def one_liner(x, cards):
    return cards.get(x.get("filename", "")) or x.get("description") or ""


def short_name(x):
    """卡片 chips 用的短名：取词名第一个括号之前的部分。

    22 张卡每张只放 4 个入门词，首页宽度放不下「资产（金融资产 / 实物资产 /
    无形资产）」这种 20 多字的全名。链接仍指向全名 URL，只是显示更短。
    """
    full = str(x.get("title") or x.get("slug") or "")
    cut = full
    for sep in ("（", "("):
        i = full.find(sep)
        if i > 0:
            cut = full[:i]
            break
    cut = cut.strip()
    return cut if len(cut) >= 2 else full


def dict_html(order, groups, cards):
    """dictionary.html #chapters 的静态内容，结构/类名与 JS 渲染完全一致（紧凑排版省体积）。"""
    parts = []
    for ci, ch in enumerate(order):
        no, name = split_chapter(ch)
        entries = groups[ch]
        parts.append('<section class="chapter" id="ch-%d" data-chapter="%s" data-tone="%s">'
                     % (ci + 1, esc(ch), "base" if ci % 2 == 0 else "paper"))
        parts.append('<div class="chapter__head"><div class="chapter__id">'
                     '<span class="chapter__no">%s</span>'
                     '<h2 class="chapter__title"><a href="/chapter/%s">%s</a></h2>'
                     '<span class="chapter__count">%d 条</span>'
                     '</div></div>'
                     % (esc(no or pad(ci + 1)), quote(chapter_slug(name), safe=SAFE), esc(name), len(entries)))
        parts.append('<div class="chapter__body" id="body-%d"><div class="chapter__grid">' % (ci + 1))
        for i, x in enumerate(entries):
            desc = one_liner(x, cards)
            d = ('<span class="term__desc">%s</span>' % esc(desc)) if desc else ""
            parts.append('<a class="term" href="%s"><span class="term__no">%s</span>'
                         '<span class="term__body"><span class="term__name">%s</span>%s</span></a>'
                         % (link(x), pad(i + 1), esc(x.get("title") or x.get("slug")), d))
        parts.append('</div></div></section>')
    return "\n".join(parts)


def index_html(order, groups, cards, meta):
    """index.html 的篇章卡片网格。

    每张卡：篇章序号 + 名称（链接到 /chapter）+ 词条数 + 一段导读 + 4 个入门词。
    出链预算：22 × (1 + 4) = 110，加导航与热词约 130 条，远低于 300 阈值。
    """
    total = sum(len(groups[c]) for c in order)
    PREVIEW = 4
    L = []
    L.append('<section class="band band--base" id="terms">')
    L.append('  <div class="wrap">')
    L.append('    <div class="sec-head">')
    L.append('      <div class="sec-head__main">')
    L.append('        <h2 class="sec-title">%d 个篇章 · 按主题查词</h2>' % len(order))
    L.append('        <p>%d 个词条按主题分成 %d 篇。每篇先列几个入门词，点篇章名看全篇；'
             '要一次浏览全部，去<a href="/dictionary">完整词库</a>；'
             '只想扫一遍看个大概，用<a href="/cheatsheet">速查表</a>。</p>'
             % (total, len(order)))
    L.append('      </div>')
    L.append('      <div class="sec-head__aside">'
             '<a href="/cheatsheet">速查表 →</a> · '
             '<a href="/dictionary">完整词库 →</a></div>')
    L.append('    </div>')
    L.append('    <div class="chapter-grid">')
    for ci, ch in enumerate(order):
        no, name = split_chapter(ch)
        entries = groups[ch]
        m = meta.get(ch) or {}
        intro = (m.get("intro") or "").strip()
        slug = m.get("slug") or chapter_slug(name)
        L.append('      <article class="chapter-card">')
        L.append('        <div class="chapter-card__head">')
        L.append('          <span class="chapter-card__no">%s</span>' % esc(no or "第%s篇" % pad(ci + 1)))
        L.append('          <h3 class="chapter-card__title"><a href="/chapter/%s">%s</a></h3>'
                 % (quote(slug, safe=SAFE), esc(name)))
        L.append('          <span class="chapter-card__count">%d</span>' % len(entries))
        L.append('        </div>')
        if intro:
            L.append('        <p class="chapter-card__intro">%s</p>' % esc(intro))
        L.append('        <p class="chapter-card__terms">%s<span class="chapter-card__more">'
                 '<a href="/chapter/%s">全部 %d 条 →</a></span></p>'
                 % (" · ".join('<a href="%s">%s</a>' % (link(x), esc(short_name(x)))
                               for x in entries[:PREVIEW]),
                    quote(slug, safe=SAFE), len(entries)))
        L.append('      </article>')
    L.append('    </div>')
    L.append('  </div>')
    L.append('</section>')
    return "\n".join(L)


def inject(path, html_part, apply):
    """把 html_part 注入标记之间；已存在则替换（幂等）。

    dictionary.html 必须注入到 <div id="chapters"> 容器【内部】，
    这样 JS 启动时的 el.chapters.innerHTML='' 会顺带清掉静态版，
    避免静态版与 JS 渲染版同时出现在页面上（重复内容）。
    """
    src = open(path, encoding="utf-8", errors="replace").read()
    block = BEGIN + "\n" + html_part + "\n" + END
    pat = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)

    if pat.search(src):
        mode, out = "替换已有静态块", pat.sub(lambda m: block, src, count=1)
    else:
        # 首次注入：定位到 #chapters 容器内（loadingState 占位一并替换掉）
        holder = re.search(
            r'(<div id="chapters">\s*)(?:<p class="state" id="loadingState">.*?</p>\s*)?', src)
        if holder:
            mode = "注入 #chapters 容器内"
            out = src[:holder.end()] + "\n" + block + "\n" + src[holder.end():]
        else:
            anchor = '<footer class="site-footer" id="footer">'
            i = src.find(anchor)
            if i < 0:
                return None, "未找到注入锚点"
            mode = "注入 footer 前"
            out = src[:i] + block + "\n\n" + src[i:]

    if apply:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(out)
    return mode, len(out) - len(src)


def sync_count_text(path, total, apply):
    """把页面里的「N 个（理财）词条」校准到真实条数。

    2026-12-09：词库页 TDK 写的是 1113 个，实际 1174；首页历史上也漂过
    1142。数字散在手写 meta 里，加词条不会自动跟着走，所以每次重建时
    统一按 dictionary.json 的真实条数校准（幂等，已正确时不动文件）。
    """
    src = open(path, encoding="utf-8", errors="replace").read()
    found = re.findall(r"(\d{2,4})(\s*个(?:理财)?词条)", src)
    bad = sorted({f[0] for f in found if int(f[0]) != total})
    if not bad:
        return None, len(found)
    new = re.sub(r"\d{2,4}(\s*个(?:理财)?词条)", lambda m: str(total) + m.group(1), src)
    if apply:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new)
    return "%s → %d" % ("/".join(bad), total), len(found)


def main():
    apply = "--apply" in sys.argv
    items, order, groups, cards = load()
    meta = load_meta()
    print("=" * 60)
    print("P0-2 词条静态化 —— %s" % ("已落盘" if apply else "DRY-RUN"))
    print("=" * 60)
    print("词条 %d 条 / 章节 %d 个" % (len(items), len(order)))
    print()
    for path, part, label in ((DICT, dict_html(order, groups, cards), "dictionary.html #chapters"),
                              (INDEX, index_html(order, groups, cards, meta), "index.html 篇章卡片区")):
        mode, delta = inject(path, part, apply)
        if mode is None:
            print("[FAIL] %s：%s" % (label, delta))
            continue
        print("[OK] %-34s %s，体积变化 %+d 字节" % (label, mode, delta))

    total = len(items)
    for path in (INDEX, DICT):
        msg, hits = sync_count_text(path, total, apply)
        name = os.path.basename(path) + " 文案条数"
        print("[%s] %-34s %s（命中 %d 处）"
              % ("OK" if msg is None else "FIX", name, msg or "已与 dictionary 一致", hits))

    if not apply:
        print("\n>>> 预览。执行：python scripts/build-static-terms.py --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
