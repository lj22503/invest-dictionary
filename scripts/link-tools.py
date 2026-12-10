# -*- coding: utf-8 -*-
"""
link-tools.py —— 给词条页挂 fintools 计算器入口

背景（2026-12-10）：
  词条页原来只有 8 个工具链接，是当年手工贴在 HTML 里的散块，
  生成器不认，重建一次就全没了；而且 3 个挂错了词条
  （复利挂到「年化收益率」、储蓄目标挂到「零钱通」、心理账户挂到「消费主义陷阱」），
  tax / allocation / backtest / save-is-invest 四个工具零入口。

做法：
  单一事实源是 web/data/term-tool-map.json（词条 title → 工具 id）。
  本脚本按映射重写每个词条页的「想自己算算？」块，位置固定在
  词条导航之后、<div class="term-products"> 之前。
  先删旧块再插新块，所以重复跑结果一致；从映射里删掉的词条会被清空入口。

用法：
  python scripts/link-tools.py            # 干跑，只报告
  python scripts/link-tools.py --apply    # 写入词条页
"""
import os
import re
import sys
import json
import io

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
TERMS = os.path.join(WEB, "terms")
MAPFILE = os.path.join(WEB, "data", "term-tool-map.json")
HOST = "https://fintools.mangofolio.com/tools/"

# 旧块（含 font-family 写坏的版本）整块匹配：块内无嵌套 div，非贪婪即可
OLD_BLOCK = re.compile(r'<div class="ft-tool-link"[\s\S]*?</div>\s*')


def build_block(ids, tools):
    links = []
    for tid in ids:
        t = tools[tid]
        links.append(
            '<a href="%s%s" style="display:inline-block;margin-right:1.1em;'
            'color:var(--accent);text-decoration:none;white-space:nowrap;">'
            "用 %s 算一算 →</a>" % (HOST, t["path"], t["name"])
        )
    return (
        '<div class="ft-tool-link" style="max-width:720px;width:100%;'
        "margin:1rem auto 0;padding:0 1rem;font-size:0.9rem;\">"
        '<span style="color:var(--ink-light);">想自己算算？</span> '
        + "".join(links)
        + "</div>\n"
    )


def main(apply=False):
    cfg = json.load(io.open(MAPFILE, encoding="utf-8"))
    tools = cfg["tools"]
    mapping = cfg["map"]
    items = json.load(io.open(os.path.join(WEB, "dictionary.json"), encoding="utf-8"))
    by_title = {(x.get("title") or "").strip(): x for x in items}

    # 校验
    unknown_title = [t for t in mapping if t not in by_title]
    unknown_tool = sorted({tid for ids in mapping.values() for tid in ids if tid not in tools})
    too_many = [(t, len(ids)) for t, ids in mapping.items() if len(ids) > 2]
    if unknown_title:
        print("[错误] 映射里有 %d 个 title 在 dictionary.json 中不存在：" % len(unknown_title))
        for t in unknown_title:
            print("   ", t)
    if unknown_tool:
        print("[错误] 未知工具 id：%s" % "、".join(unknown_tool))
    if too_many:
        print("[错误] 一个词条最多挂 2 个工具：%s" % too_many)
    if unknown_title or unknown_tool or too_many:
        return 1

    # 每个词条应有几条链接
    want = {}
    for title, ids in mapping.items():
        fn = by_title[title].get("filename") or ""
        if not fn:
            print("[错误] title 有但 filename 为空：%s" % title)
            return 1
        want[fn] = ids

    changed, added, removed, missing = [], [], [], []
    for fn, ids in want.items():
        path = os.path.join(TERMS, fn)
        if not os.path.exists(path):
            missing.append(fn)
            continue
        src = io.open(path, encoding="utf-8", newline="").read()
        olds = OLD_BLOCK.findall(src)
        new = OLD_BLOCK.sub("", src)
        block = build_block(ids, tools)

        # 位置：产品互链注释之前 > term-products 之前 > </body> 之前
        anchor = "<!-- ===== 这个词被用在哪些成品里"
        if anchor in new:
            new = new.replace(anchor, block + anchor, 1)
        elif '<div class="term-products"' in new:
            new = new.replace('<div class="term-products"', block + '<div class="term-products"', 1)
        else:
            new = new.replace("</body>", block + "</body>", 1)

        if new != src:
            changed.append(fn)
            if not olds:
                added.append(fn)
            elif len(olds) != 1:
                removed.append(fn)
        if apply:
            io.open(path, "w", encoding="utf-8", newline="").write(new)

    # 统计旧块还没清的页（映射外的残留）
    stale = []
    for f in os.listdir(TERMS):
        if not f.endswith(".html") or f in want:
            continue
        p = os.path.join(TERMS, f)
        s = io.open(p, encoding="utf-8", newline="").read()
        if OLD_BLOCK.search(s):
            stale.append(f)
            if apply:
                io.open(p, "w", encoding="utf-8", newline="").write(OLD_BLOCK.sub("", s))

    n_links = sum(len(v) for v in want.values())
    print("映射词条 %d 个，链接 %d 条，涉及工具 %d 个" % (len(want), n_links, len({i for v in want.values() for i in v})))
    print("页面有改动 %d 个（其中新加 %d、旧块数量异常 %d）" % (len(changed), len(added), len(removed)))
    print("映射外残留旧块已清 %d 个：%s" % (len(stale), "、".join(stale[:10]) or "无"))
    if missing:
        print("[错误] dictionary 里有 filename 但文件不存在 %d 个：%s" % (len(missing), missing[:5]))
        return 1
    unused = sorted(set(tools) - {i for v in want.values() for i in v})
    print("没有词条可挂的工具：%s" % ("、".join(unused) or "无"))
    if not apply:
        print("\n干跑：未写入。加 --apply 落盘。")
    else:
        print("\n已写入。")
    return 0


if __name__ == "__main__":
    sys.exit(main(apply="--apply" in sys.argv))
