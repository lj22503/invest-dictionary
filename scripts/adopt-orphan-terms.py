# -*- coding: utf-8 -*-
"""
adopt-orphan-terms.py —— 把「有页面、没进字典」的词条收进 dictionary.json

背景（2026-12-11）：
  热词生成走的是 POST /api/term-page → 模型拿 HTML 落盘，不经过 add-term.py。
  于是页面有了、dictionary.json 没有 → sitemap（按字典生成）缺这一条、
  manifest / llms / 首页计数也不涨。2026-12-11 体检时磁盘上就躺着两个：
  「中央经济工作会议」「指数样本调整」，13 项门禁 5 项红。

规则（只收「明确接在末尾」的页，其余一律拒绝，不猜顺序）：
  1. 只处理 web/terms 里有 .html、字典里没有的词条。
  2. 读该页 pager 的「上一篇」；上一篇必须能在字典里找到，且它的 next 是空
     （即它当前就是末条）。多个孤儿按 pager 链排序后依次插入。
  3. 章节取页面副标题的「第X篇：Y」，取不到沿用上一篇的章节。
  4. related 取页面底部「相关词条」里能解析成现存标题的，解析不了的丢弃。
  5. 任何一步不满足 → 打印原因并 exit 1，不写文件。

用法：
    python scripts/adopt-orphan-terms.py              # 干跑
    python scripts/adopt-orphan-terms.py --apply      # 落盘
    python scripts/adopt-orphan-terms.py --apply --dict /tmp/dict.json   # 指定字典（测试用）
"""
import glob
import html as htmllib
import json
import os
import re
import sys
from urllib.parse import unquote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TERMS = os.path.join(ROOT, "web", "terms")
DEFAULT_DICT = os.path.join(ROOT, "web", "dictionary.json")


def strip_tags(s):
    return htmllib.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def text_of(p):
    return open(p, encoding="utf-8", errors="replace").read()


def pager_links(page_html):
    """返回 (prev_text, next_text)；没有就 None。"""
    m = re.search(r'<nav class="term-pager">([\s\S]*?)</nav>', page_html)
    if not m:
        return None, None
    inner = m.group(1)
    pm = re.search(r'<a[^>]*class="pager-prev"[^>]*>([\s\S]*?)</a>', inner)
    nm = re.search(r'<a[^>]*class="pager-next"[^>]*>([\s\S]*?)</a>', inner)
    prev = strip_tags(pm.group(1)).lstrip("← ").strip() if pm else None
    nxt = strip_tags(nm.group(1)).rstrip("→ ").strip() if nm else None
    return prev, nxt


def parse_page(path):
    h = text_of(path)
    stem = os.path.basename(path)[:-5]
    mt = re.search(r'<h1 class="main-title">([\s\S]*?)</h1>', h)
    title = strip_tags(mt.group(1)) if mt else stem
    cards = [strip_tags(x) for x in re.findall(r'<h2 class="card-title">([\s\S]*?)</h2>', h)]
    ms = re.search(r"投资词典\s*·\s*(第[一二三四五六七八九十百]+篇：([^·<\n]+))", h)
    chapter = ms.group(1).strip() if ms else ""
    rel_block = re.search(r'<div class="related-links">([\s\S]*?)</div>', h)
    related = [strip_tags(x) for x in re.findall(r"<a[^>]*>([\s\S]*?)</a>", rel_block.group(1))] if rel_block else []
    prev, nxt = pager_links(h)
    return {"stem": stem, "title": title, "cards": cards, "chapter": chapter,
            "related": [r for r in related if r], "prev": prev, "next": nxt}


def main():
    apply = "--apply" in sys.argv
    dict_path = DEFAULT_DICT
    if "--dict" in sys.argv:
        dict_path = sys.argv[sys.argv.index("--dict") + 1]
    d = json.load(open(dict_path, encoding="utf-8"))
    by_stem = {os.path.splitext(x["filename"])[0]: x for x in d}
    by_title = {x["title"]: x for x in d}

    orphans = []
    for p in sorted(glob.glob(os.path.join(TERMS, "*.html"))):
        stem = os.path.basename(p)[:-5]
        if stem not in by_stem:
            orphans.append(parse_page(p))
    if not orphans:
        print("没有孤儿页：磁盘上的词条页都在 dictionary.json 里。")
        return

    print(f"发现 {len(orphans)} 个孤儿页：{[o['title'] for o in orphans]}")
    # 按 pager 链排序：prev 指向另一个孤儿 → 排在它后面
    ordered, left = [], orphans[:]
    guard = 0
    while left and guard < 100:
        guard += 1
        progressed = False
        for o in left[:]:
            if not o["prev"] or o["prev"] not in [x["title"] for x in left]:
                ordered.append(o)
                left.remove(o)
                progressed = True
        if not progressed:
            print("pager 链成环或无法排序：", [o["title"] for o in left])
            sys.exit(1)

    problems = []
    insert_after = None  # 字典索引
    for o in ordered:
        prev = by_title.get(o["prev"] or "")
        if not prev:
            problems.append(f"{o['title']}：上一篇「{o['prev']}」不在字典里，无法确定位置")
            continue
        if insert_after is None:
            i = d.index(prev)
            nxt = prev.get("next")
            if nxt not in (None, "", []):
                problems.append(f"{o['title']}：上一篇「{prev['title']}」的 next 已指向「{nxt}」，不是末条")
                continue
            insert_after = i
        insert_after += 1
        if not o["chapter"]:
            o["chapter"] = d[insert_after - 1].get("chapter", "")
        item = {
            "id": max(x["id"] for x in d) + 1,
            "slug": o["title"],
            "title": o["title"],
            "chapter": o["chapter"],
            "card_titles": o["cards"],
            "related": [by_stem[r]["title"] if r in by_stem else r
                        for r in o["related"] if r in by_title or r in by_stem],
            "next": [],
            "filename": o["stem"] + ".html",
        }
        d.insert(insert_after, item)
        by_title[item["title"]] = item
        by_stem[o["stem"]] = item
        print(f"  收入：{item['title']}（id {item['id']}，章节 {item['chapter']}，"
              f"卡片 {len(item['card_titles'])}，相关 {len(item['related'])}）")

    if problems:
        print("\n有页面收不进去，未写文件：")
        for p in problems:
            print("  -", p)
        sys.exit(1)

    # 末条的 next 统一清空；链上每条 next 指向下一条
    for i, x in enumerate(d[:-1]):
        if x["next"] in (None, "", []) and i >= len(d) - 1 - len(ordered):
            x["next"] = d[i + 1]["title"]
    d[-1]["next"] = []

    if not apply:
        print("\n干跑结束，未落盘（--apply 写入）。")
        return
    with open(dict_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"\n已写入 {dict_path}：{len(d)} 条")


if __name__ == "__main__":
    main()
