# -*- coding: utf-8 -*-
"""
check-consistency.py —— invest-dictionary 提交前一致性门禁

覆盖（每项独立 PASS/FAIL）：
  1. 计数一致性：web/terms 页数 == dictionary.json 去重 filename 数；manifest.json / llms.txt 中的硬数字一致
  2. 唯一性：dictionary.json 的 id / slug / filename 无重复
  3. 页内断链：terms 页内相对 .html 链接目标文件必须存在（含 / -> _ 归一化校验）
  4. sitemap 覆盖：sitemap.xml 与磁盘页面双向差集为 0
  5. 失效域名残留：web/ 下不得出现 DEAD_HOSTS 里的死域名
     （invest-tools.mangofolio.app、investbuddy.mangofolio.com 均已 NXDOMAIN；
     现役：dictionary / brain / buddy / forge / fintools.mangofolio.com）
  6. 首页同步：index.html 内嵌 ALL_ENTRIES 与 dictionary.json 条目集合一致
  7. 文案条数：首页/词库页里的「N 个词条」必须等于真实条数（曾漂到 1142 / 1113）
  8. filename 不含路径分隔符（add-term 曾拿标题当文件名，带斜杠直接崩）
  9. dictionary 的 filename 必须全部落盘（索引 u / sitemap 都由它推导）

用法：python scripts/check-consistency.py      # 退出码 0 = 全通过
"""
import os
import re
import sys
import json
import html
import collections
from urllib.parse import unquote, quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
TERMS = os.path.join(WEB, "terms")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{('  ' + detail) if detail else ''}")


def main():
    items = json.load(open(os.path.join(WEB, "dictionary.json"), encoding="utf-8"))
    pages = sorted(f for f in os.listdir(TERMS) if f.endswith(".html") and ".bak" not in f)
    uniq = []
    for x in items:
        if x["filename"] not in uniq:
            uniq.append(x["filename"])

    # 1. 计数一致性
    ok = len(pages) == len(uniq)
    check("terms 页数 == dictionary 去重条数", ok, f"pages={len(pages)} uniq={len(uniq)}")
    for rel in ("manifest.json", "llms.txt"):
        t = open(os.path.join(WEB, rel), encoding="utf-8", errors="replace").read()
        nums = set(re.findall(r"(\d{2,4})\s*(?:个)?(?:词条|投资术语)", t))
        check(f"{rel} 硬数字与页数一致", nums <= {str(len(pages))}, f"found={sorted(nums)}")

    # 2. 唯一性
    for key in ("id", "slug", "filename"):
        c = collections.Counter(x.get(key) for x in items)
        dup = [k for k, v in c.items() if v > 1]
        check(f"dictionary {key} 唯一", not dup, f"dup={dup[:5]}")

    # 3. 页内断链
    broken = []
    for f in pages:
        t = open(os.path.join(TERMS, f), encoding="utf-8", errors="replace").read()
        for m in re.finditer(r'href="([^"]+)"', t):
            h = html.unescape(m.group(1))
            if h.startswith(("http", "#", "mailto", "javascript", "..")) or "'" in h:
                continue
            # 2026-12-10：此前一律跳过以「/」开头的链接，导致 /terms/xxx 这类站内
            # 绝对路径的死链从来没被检查过。除 /terms/ 之外的站内绝对路径（首页锚点等）
            # 仍然跳过。
            if h.startswith("/") and not h.startswith("/terms/"):
                continue
            tg = unquote(h.split("#")[0].split("?")[0])
            if tg.startswith("/terms/"):
                tg = tg[len("/terms/"):]
            if not tg:
                continue
            # P0-1 后站内链接已去 .html 后缀：补回后缀再做存在性判断，
            # 兼容带后缀与不带后缀两种写法
            cand = tg if tg.endswith(".html") else tg + ".html"
            if not os.path.exists(os.path.join(TERMS, cand)):
                broken.append(f"{f} -> {tg}")
    check("页内相对链接无断链", not broken, f"broken={len(broken)} {broken[:3]}")

    # 4. sitemap 覆盖
    sm = open(os.path.join(WEB, "sitemap.xml"), encoding="utf-8", errors="replace").read()
    declared = set()
    for l in re.findall(r"<loc>(.*?)</loc>", sm):
        u = unquote(html.unescape(l))
        if "/terms/" in u:
            fn = u.split("/terms/")[-1]
            declared.add(fn if fn.endswith(".html") else fn + ".html")
    missing, extra = set(pages) - declared, declared - set(pages)
    check("sitemap 与磁盘页面双向一致", not missing and not extra,
          f"missing={len(missing)} extra={len(extra)}")

    # 5. 失效域名残留
    # 2026-12-10：一次查出两个死域名，都是域名迁移后页脚没跟着改：
    #   ① invest-tools.mangofolio.app  → FinTools 已迁 fintools.mangofolio.com
    #   ② investbuddy.mangofolio.com   → Buddy 已迁 buddy.mangofolio.com
    # 两者 nslookup 均为 Non-existent domain。页脚在 1170+ 个词条页上各挂一个，
    # 站内审计查不出（只判本站链接），也没人点页脚验，只能靠黑名单挡住。
    #
    # 现役产品域名（页脚五个入口，2026-12-10 实测全 200）：
    #   dictionary.mangofolio.com / brain.mangofolio.com / buddy.mangofolio.com
    #   forge.mangofolio.com / fintools.mangofolio.com
    # 以后再加产品或迁移域名，先在这里登记，再把旧域名加进 DEAD_HOSTS。
    DEAD_HOSTS = ["//investbuddy.com", "invest-tools.mangofolio.app", "investbuddy.mangofolio.com"]
    resid = collections.defaultdict(list)
    for dirpath, _, filenames in os.walk(WEB):
        for n in filenames:
            if ".bak" in n or not n.endswith((".html", ".json", ".txt", ".xml", ".js", ".css")):
                continue
            p = os.path.join(dirpath, n)
            t = open(p, encoding="utf-8", errors="replace").read()
            for host in DEAD_HOSTS:
                if host in t:
                    resid[host].append(os.path.relpath(p, ROOT))
    hit = {k: v for k, v in resid.items() if v}
    detail = "；".join("%s 命中 %d 页" % (k, len(v)) for k, v in hit.items()) or "0"
    check("失效域名残留为 0", not hit, detail)

    # 6. 首页 ALL_ENTRIES 同步
    idx = open(os.path.join(WEB, "index.html"), encoding="utf-8", errors="replace").read()
    m = re.search(r"ALL_ENTRIES\s*=\s*(\[.*?\]);", idx, re.S)
    if not m:
        check("首页 ALL_ENTRIES 与 dictionary 同步", False, "未找到 ALL_ENTRIES")
    else:
        arr = json.loads(m.group(1))
        key = lambda a: a.get("file") or a.get("filename")
        a_set = collections.Counter(key(a) for a in arr)
        d_set = collections.Counter(x["filename"] for x in items)
        check("首页 ALL_ENTRIES 与 dictionary 同步", a_set == d_set,
              f"ALL_ENTRIES={len(arr)} dictionary={len(items)}")

    # 7. 文案条数：首页 / 词库页里的「N 个词条」必须等于真实条数
    bad = []
    for rel in ("index.html", "dictionary.html"):
        t = open(os.path.join(WEB, rel), encoding="utf-8", errors="replace").read()
        for m in re.finditer(r"(\d{2,4})\s*个(?:理财)?词条", t):
            if int(m.group(1)) != len(pages):
                bad.append("%s: %s" % (rel, m.group(0).strip()))
    check("首页/词库页「N 个词条」与真实条数一致", not bad, f"bad={bad[:5]}")

    # 8. 文件名不得含路径分隔符
    # 2026-12-10：add-term.py 曾直接拿标题当文件名，标题带斜杠（「资产 / 负债」）
    # 时在 Windows 上直接 FileNotFoundError，在类 Unix 上会写成子目录。
    bad_fn = [x["filename"] for x in items if "/" in x["filename"] or "\\" in x["filename"]]
    check("filename 不含路径分隔符", not bad_fn, f"bad={bad_fn[:3]}")

    # 9. dictionary 里的 filename 必须在磁盘上存在
    # 索引 u 与 sitemap 全部由 filename 推导，filename 漂了就是全站 404。
    missing_fn = [x["filename"] for x in items if not os.path.exists(os.path.join(TERMS, x["filename"]))]
    check("dictionary filename 全部落盘", not missing_fn, f"missing={missing_fn[:3]}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n合计 {len(RESULTS)} 项，PASS {len(RESULTS) - len(failed)}，FAIL {len(failed)}")
    if failed:
        print("未通过项：" + "；".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
