# -*- coding: utf-8 -*-
"""
fix-broken-jsonld.py —— 修词条页 JSON-LD 里未转义的双引号

背景：7 个词条页的 JSON-LD description 值里有成对英文双引号（如 筛选"真赚钱"的算力股），
      JSON 解析直接失败 —— 结构化数据整体作废，Rich Results 报错，stamp-freshness 也会跳过这些页
      导致 dateModified 永远补不上。

修法：只动 description 值内部的引号，成对替换为中文引号（“”），不改其它字段、不改可见正文。
用法：python scripts/fix-broken-jsonld.py [--apply]
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TERMS = os.path.join(ROOT, "web", "terms")

BLOCK_RE = re.compile(r'(<script type="application/ld\+json">)(.*?)(</script>)', re.S)
DESC_RE = re.compile(r'("description"\s*:\s*")(.*?)("\s*[,\n])', re.S)


def fix_quotes(desc):
    """把值内部的英文双引号成对换成中文引号。"""
    out, open_q = [], True
    for ch in desc:
        if ch == '"':
            out.append("\u201c" if open_q else "\u201d")
            open_q = not open_q
        else:
            out.append(ch)
    return "".join(out)


def main():
    apply = "--apply" in sys.argv
    fixed, still = [], []
    for path in sorted(glob.glob(os.path.join(TERMS, "*.html"))):
        raw = open(path, encoding="utf-8").read()
        changed = False
        for m in BLOCK_RE.finditer(raw):
            blk = m.group(2)
            try:
                json.loads(blk)
                continue
            except Exception:
                pass
            def _sub(mm):
                return mm.group(1) + fix_quotes(mm.group(2)) + mm.group(3)
            nb, n = DESC_RE.subn(_sub, blk, count=1)
            if n == 0:
                continue          # 不是 description 的问题，留给人工
            try:
                json.loads(nb)
            except Exception:
                continue          # 修不好就不动
            raw = raw.replace(blk, nb, 1)
            changed = True
            break
        if changed:
            fixed.append(os.path.basename(path)[:-5])
            if apply:
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(raw)

    # 复查
    left = []
    for path in sorted(glob.glob(os.path.join(TERMS, "*.html"))):
        for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', open(path, encoding="utf-8").read(), re.S):
            try:
                json.loads(b)
            except Exception:
                left.append(os.path.basename(path)[:-5])
                break
    print(f"{'已修' if apply else 'DRY-RUN'} {len(fixed)} 页: {fixed}")
    print(f"仍非法: {len(left)} 页 {left}")


if __name__ == "__main__":
    main()
