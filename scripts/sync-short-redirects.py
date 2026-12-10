# -*- coding: utf-8 -*-
"""
sync-short-redirects.py —— 短名 301：让「通货膨胀」也能进到「通货膨胀（CPI）」

背景（2026-12-10 查出来的）：
  词条文件名用全名（「通货膨胀（CPI）」「利率（基准利率）」「资产（金融资产 _ 实物资产 _ 无形资产）」），
  但用户和搜索引擎是按短名找的。426 个短名里绝大多数直接 404，
  而且这 426 个恰恰是搜索量最大的核心词：利率、资产、风险、财务自由、财务杠杆……
  用户搜「通货膨胀」进来是 404，搜「通货膨胀（CPI）」才有页面——没人会这么搜。

做法：
  从 dictionary.json 的 title 推导「短名 → 全名文件名」，写进 web/vercel.json 的
  redirects，301 到全名页。带 .html 与不带 .html 各一条（cleanUrls 下两种入口都存在）。

冲突处理：
  同一个短名能推出不止一个全名时不猜（例：「资产」→ 资产（金融资产…）还是 资产 _ 负债），
  跳过并列入报告，等人工定主条目。宁可继续 404，也不把用户送到错页面。

幂等：
  redirects 里已有的 source 不重复写，重复跑只补缺的。

用法：
  python scripts/sync-short-redirects.py            # 干跑，只报告
  python scripts/sync-short-redirects.py --apply    # 写入 vercel.json
"""
import os
import re
import sys
import json
import io
import collections
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
VD = os.path.join(WEB, "vercel.json")


def short_of(title):
    """词名取短名：括号前、并列分隔（空格斜杠空格）前第一段。"""
    s = re.split(r"[（(]", title)[0].strip()
    if " / " in s:
        s = s.split(" / ")[0].strip()
    return s


def main(apply=False):
    items = json.load(io.open(os.path.join(WEB, "dictionary.json"), encoding="utf-8"))
    terms = set(
        f[:-5]
        for f in os.listdir(os.path.join(WEB, "terms"))
        if f.endswith(".html") and ".bak" not in f
    )

    bucket = collections.defaultdict(list)
    skipped_illegal = []
    for x in items:
        title = (x.get("title") or "").strip()
        fn = x.get("filename") or ""
        if fn.endswith(".html"):
            fn = fn[:-5]
        if not title or not fn:
            continue
        s = short_of(title)
        if not s or s == fn or s in terms:
            continue  # 短名没有额外页面可指，或本身就是独立词条
        if len(s) < 2 or "/" in s:
            skipped_illegal.append((s, fn))
            continue
        bucket[s].append(fn)

    conflict = {k: sorted(set(v)) for k, v in bucket.items() if len(set(v)) > 1}
    mapping = {k: v[0] for k, v in bucket.items() if len(set(v)) == 1}

    cfg = json.load(io.open(VD, encoding="utf-8"))
    reds = cfg.get("redirects") or []
    have = {r.get("source") for r in reds}
    mismatch = []

    added = []
    for s in sorted(mapping):
        fn = mapping[s]
        for src in (quote("/terms/" + s, safe="/"), quote("/terms/" + s + ".html", safe="/")):
            if src in have:
                exist = next((r for r in reds if r.get("source") == src), None)
                if exist and exist.get("destination") != "/terms/" + fn:
                    mismatch.append((src, exist.get("destination"), "/terms/" + fn))
                continue
            reds.append({"source": src, "destination": "/terms/" + fn, "permanent": True})
            have.add(src)
            added.append((src, fn))

    print("可映射短名 %d 个（每个 2 条 301）" % len(mapping))
    print("新增 redirect %d 条，现共 %d 条" % (len(added), len(reds)))
    print("冲突跳过 %d 个：%s" % (len(conflict), "、".join(sorted(conflict)) or "无"))
    print("非法短名跳过 %d 个" % len(skipped_illegal))
    if mismatch:
        print("\n[注意] 已有 source 但目标不同（不改，人工确认）：")
        for src, old, new in mismatch[:10]:
            print("   %s  现有 %s  推导 %s" % (src, old, new))

    if not apply:
        print("\n干跑：未写入。加 --apply 落盘。")
        return 0

    if not added:
        print("\n已是最新，vercel.json 未改动。")
        return 0

    cfg["redirects"] = reds
    with io.open(VD, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("\n已写入 web/vercel.json（新增 %d 条）" % len(added))
    return 0


if __name__ == "__main__":
    sys.exit(main(apply="--apply" in sys.argv))
