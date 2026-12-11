# -*- coding: utf-8 -*-
"""
repair-dictionary-links.py —— 把 dictionary.json 里的 related / next 修成「现有标题」

背景（2026-12-11 体检）：
  - related 有 336 处、next 有 55 处写的不是任何现存词条的标题，也不等于文件名。
    典型是改名前的旧标题（「通货膨胀」→「通货膨胀（CPI）」）和文件名形式
    （「降息 _ 加息」）。现网页面是早先渲染好的，链接没错；但 _term-render.js
    重建页面时会按这些字段取链接，取不到就把条目降级成纯文本——等于重建一次丢一批内链。
  - next 还整体漂移：字段值是老顺序，和 dictionary.json 的数组顺序、以及现网页面
    的翻页条都对不上。翻页顺序的唯一权威是数组顺序，所以 next 一律按顺序重算。

规则（只改字典数据，不动任何页面、URL、canonical）：
  1. related 每项按「标题精确 → 文件名 → 别名唯一 → 现存标题以它开头的唯一一条」归一；
     归不到的原样保留（不猜：有歧义就留给渲染器降级成纯文本）。
  2. 去重、去掉指向自己的条目。
  3. next = 数组里的下一条标题；最后一条 = []。

用法：
    python scripts/repair-dictionary-links.py           # 干跑
    python scripts/repair-dictionary-links.py --apply   # 落盘
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "web", "dictionary.json")


def squeeze(s):
    return re.sub(r"[\s/·、，,]", "", s)


def aliases(title):
    """与 build-term-api.py 同一套别名规则，保证「索引能解析的」这里也能解析。"""
    out = set()
    for inner in re.findall(r"[（(]([^）)]+)[）)]", title):
        if inner.strip():
            out.add(inner.strip())
    main = re.sub(r"[（(][^）)]*[）)]", "", title)
    for part in re.split(r"[/／、]|\s+vs\.?\s+", main):
        if part.strip():
            out.add(part.strip())
    out.discard("")
    return out


def main():
    apply = "--apply" in sys.argv
    d = json.load(open(DATA, encoding="utf-8"))
    titles = [x["title"] for x in d]
    title_set = set(titles)
    stem_to_title = {os.path.splitext(x["filename"])[0]: x["title"] for x in d}
    alias_map = {}
    for t in titles:
        for a in aliases(t):
            alias_map.setdefault(squeeze(a), set()).add(t)
    by_squeeze = {squeeze(t): t for t in titles}

    def resolve(raw):
        """归一到现存标题；归不到返回 None（原样保留）。"""
        s = str(raw).strip()
        if s in title_set:
            return s
        s2 = re.sub(r"\.html$", "", s)
        if s2 in stem_to_title:
            return stem_to_title[s2]
        if s2 in title_set:
            return s2
        key = squeeze(s2)
        if key in by_squeeze:
            return by_squeeze[key]
        if len(alias_map.get(key, ())) == 1:
            return next(iter(alias_map[key]))
        pref = [t for t in titles if squeeze(t).startswith(key)]
        if len(pref) == 1:
            return pref[0]
        return None

    rel_fixed = rel_kept = rel_dropped = 0
    unresolved = {}
    for x in d:
        new = []
        for r in x.get("related", []):
            if isinstance(r, int) or str(r).strip().isdigit():
                continue
            t = resolve(r)
            if t is None:
                rel_kept += 1
                unresolved[str(r)] = unresolved.get(str(r), 0) + 1
                t = r
            elif t != r:
                rel_fixed += 1
            if t == x["title"] or t in new:
                rel_dropped += 1
                continue
            new.append(t)
        x["related"] = new

    next_changed = 0
    for i, x in enumerate(d):
        want = d[i + 1]["title"] if i + 1 < len(d) else []
        if x.get("next") != want:
            next_changed += 1
            x["next"] = want

    print(f"related：归一 {rel_fixed} 处，保留原样 {rel_kept} 处，去重/自指 {rel_dropped} 处")
    print(f"next：按数组顺序重算 {next_changed} 条")
    print(f"仍无法归一的不同写法 {len(unresolved)} 种：")
    for k, v in sorted(unresolved.items(), key=lambda kv: -kv[1])[:20]:
        print(f"  {v:>3}  {k}")

    if not apply:
        print("\n干跑结束，未落盘。加 --apply 写入。")
        return
    with open(DATA, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"\n已写入 {DATA}")


if __name__ == "__main__":
    main()
