# -*- coding: utf-8 -*-
"""
link-chapters.py —— 把 1171 个词条页的面包屑从「首页锚点」改指真正的篇章页

改前：投资词典 › /#第十一篇：宏观风向标 › CPI（…）
改后：投资词典 › /dictionary › /chapter/宏观风向标 › CPI（…）

顺带修两类存量问题（2026-12-08 审计发现）：
  1. 部分词条页的末级面包屑写的是别的词条名（如 稀土永磁 写成「风格漂移」）；
  2. 部分页面根本没有篇章级，只有「投资词典 › 词名」。

只动 <nav class="term-breadcrumb"> 里的内容，正文与 head 一律不碰。

用法：
    python scripts/link-chapters.py            # dry-run
    python scripts/link-chapters.py --apply
"""
import json
import os
import re
import sys
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
TERMS = os.path.join(WEB, "terms")
SAFE = "-_.!~*'()"


def chapter_slug(short_name):
    return re.sub(r"\s*·\s*", "-", short_name).strip()


def short_name(ch):
    i = ch.find("：")
    return ch[i + 1:].strip() if i > 0 else ch


def main():
    apply = "--apply" in sys.argv
    djson = json.load(open(os.path.join(WEB, "dictionary.json"), encoding="utf-8"))

    changed = 0
    fixed_current = []
    fixed_missing_chapter = 0
    missing_file = 0

    for e in djson:
        fname = e.get("filename") or (e["slug"] + ".html")
        path = os.path.join(TERMS, fname)
        if not os.path.exists(path):
            missing_file += 1
            continue
        ch = e["chapter"]
        name = short_name(ch)
        slug = chapter_slug(name)
        title = e["title"]

        new_nav = (
            '<nav class="term-breadcrumb" aria-label="面包屑导航">\n'
            '  <a href="/">投资词典</a>\n'
            '  <span class="bc-sep">›</span>\n'
            '  <a href="/dictionary">全部词条</a>\n'
            '  <span class="bc-sep">›</span>\n'
            f'  <a href="/chapter/{quote(slug, safe=SAFE)}">{ch}</a>\n'
            '  <span class="bc-sep">›</span>\n'
            f'  <span class="bc-current">{title}</span>\n'
            '</nav>'
        )

        html = open(path, encoding="utf-8").read()
        m = re.search(r'<nav class="term-breadcrumb".*?</nav>', html, re.S)
        if not m:
            fixed_missing_chapter += 1
            continue
        old = m.group(0)
        cur = re.search(r'<span class="bc-current">(.*?)</span>', old)
        if cur and cur.group(1) != title:
            fixed_current.append((fname, cur.group(1), title))
        if old != new_nav:
            html = html[:m.start()] + new_nav + html[m.end():]
            if apply:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(html)
            changed += 1

    print(f"{'已改' if apply else '将改'} {changed} 个词条页面包屑；无面包屑 {fixed_missing_chapter}；磁盘缺文件 {missing_file}")
    print(f"末级面包屑写错词名的：{len(fixed_current)} 个")
    for f, old, new in fixed_current[:10]:
        print(f"  {f}: 「{old}」 → 「{new}」")


if __name__ == "__main__":
    main()
