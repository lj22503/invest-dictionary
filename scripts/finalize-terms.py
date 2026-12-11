# -*- coding: utf-8 -*-
"""
finalize-terms.py —— 新增/修改词条后的收尾流水线（一条命令跑完）

为什么需要它：每天的热词 cron 会直接产出新词条页，用的是旧模板标题
（「X是什么意思？小白也能看懂的理财术语解读」）。只加不修，900 多页同句式的
问题会一天天回来。这个脚本把 2026-12-08 那次改造的全部动作固化成流水线。

顺序（有依赖，不能换）：
  1. stamp-freshness.py     补/改 dateModified（口径=git 提交时间）
  2. fix-broken-jsonld.py   修 JSON-LD 里未转义引号（坏了 schema 等于作废）
  3. fix-term-tdk.py        重写 title/description（幂等，只改模板化的那些）
  4. sync_all_entries.py    同步 index.html / dictionary.html 的内联索引与词条数文案
  5. generate-sitemap.py    重建 sitemap（lastmod 与 dateModified 同源）

用法：
  python scripts/finalize-terms.py            # 干跑：只报告，不落盘
  python scripts/finalize-terms.py --apply    # 落盘
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPLY = "--apply" in sys.argv

# (名称, 脚本, 干跑参数, 落盘参数)；干跑参数为 None 表示该步没有干跑模式（干跑时跳过）
STEPS = [
    # 0. 先收孤儿页：热词生成直接写页面、不经过 add-term.py，字典里没有 → sitemap 缺条、
    #    计数不涨。放在最前面，后面的索引同步 / sitemap 才有正确的条数可同步。
    ("孤儿页入字典", "adopt-orphan-terms.py", [], []),
    ("dateModified 对齐", "stamp-freshness.py", ["--dry"], []),
    ("JSON-LD 合法性", "fix-broken-jsonld.py", [], ["--apply"]),
    ("TDK 重写", "fix-term-tdk.py", [], ["--apply"]),
    ("索引同步", "sync_all_entries.py", None, []),
    ("manifest 计数", "update-manifest-count.py", None, []),
    ("llms.txt 重建", "generate-llms.py", None, []),
    ("速查表重建", "build-cheatsheet.py", [], ["--apply"]),
    ("sitemap 重建", "generate-sitemap.py", None, []),
    ("短名 301 同步", "sync-short-redirects.py", [], ["--apply"]),
    ("工具入口重挂", "link-tools.py", [], ["--apply"]),
]


def run(script, args):
    path = os.path.join(ROOT, "scripts", script)
    cmd = [sys.executable, path] + args
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = (r.stdout or r.stderr or "").strip().split("\n")
    return r.returncode, tail[-3:]


def main():
    print(f"=== finalize-terms {'(落盘)' if APPLY else '(干跑)'} ===")
    failed, skipped = [], []
    for name, script, dry_args, apply_args in STEPS:
        args = apply_args if APPLY else dry_args
        if args is None:
            skipped.append(name)
            print(f"[skip] {name}（无干跑模式，只在 --apply 时执行）")
            continue
        code, tail = run(script, args)
        flag = "ok  " if code == 0 else "FAIL"
        print(f"[{flag}] {name}")
        for line in tail:
            if line.strip():
                print(f"        {line.strip()[:110]}")
        if code != 0:
            failed.append(name)
    print()
    if failed:
        print(f"失败步骤：{failed}（后续步骤可能依赖它，请先修）")
        sys.exit(1)
    if skipped:
        print(f"本次跳过：{skipped}")
    print("全部通过。" + ("" if APPLY else " 确认无误后加 --apply 落盘。"))


if __name__ == "__main__":
    main()
