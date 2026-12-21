# -*- coding: utf-8 -*-
"""
check-term-pages.py —— 词条页「产出前自检清单」的可执行版本

对应 invest-dictionary 每日热词任务的 10 项自检。不通过就不该进仓库，
但 1174 个存量页面里有一批历史遗留写法，所以错误分两级：

  ERR  —— 阻断提交。缺结构、缺元数据、占位符残留、页脚缺失、关联链接死链。
  WARN —— 只提示。品牌外色值兜底、字体链缺 emoji 段、圆角不规范等
          （基准页自身用了 var(--token, #fffdf9) 这类旧兜底，属待修项）

用法：
  python scripts/check-term-pages.py --staged        # 检查本次暂存的词条页（提交钩子用）
  python scripts/check-term-pages.py --added         # 只看新增的（最严格，默认阻断）
  python scripts/check-term-pages.py 液冷 可控核聚变   # 指定词条名或相对路径
  python scripts/check-term-pages.py --all           # 全量体检（只报告，不阻断）

退出码：目标页存在 ERR 时返回 1。
"""
import glob
import os
import re
import subprocess
import sys
import urllib.parse

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
TERMS = os.path.join(WEB, "terms")
SITE = "https://dictionary.mangofolio.com"

# 品牌色板（小写，无 # 前缀也行）
PALETTE_HEX = {
    "ffffff", "fff", "f97316", "e05e0a", "3a332c", "8a7d70", "241610",
}
PALETTE_RGBA = (
    (36, 22, 16),      # 墨色系
    (249, 115, 22),    # 芒果橙系
    (255, 255, 255),   # 玻璃底
)
EMOJI_SEG = ("Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji")
SUBTITLE = "投资词典 · Invest Dictionary"
FOOTER_LINKS = ("投资词典", "投资大脑", "投资伙伴", "市场观察", "财务工具箱")
DISCLAIMER = "内容由 AI 生成，仅供学习参考，不构成投资建议"
PLACEHOLDER_RE = re.compile(r"\{\{|\}\}|TODO|lorem ipsum|XX%|待填", re.I)
# 固定结构顺序：类名必须出现且顺序不可颠倒
STRUCTURE = [
    ("copy-toast", "复制提示"),
    ("term-breadcrumb", "面包屑"),
    ("share-bar", "分享条"),
    ('class="paper"', ".paper 主体"),
    ("main-title", "H1 主标题"),
    ("subtitle", "副标题"),
    ("card-number", "卡片编号"),
    ("term-pager", "上下篇"),
    ("term-related", "关联词条"),
    ("term-back", "返回投资词典"),
    ("mangofolio-nav", "页脚"),
]


def strip_blocks(html, tags=("style", "script")):
    """去掉 script/style 内容，避免 CSS/JS 里的类名误判结构。"""
    out = html
    for t in tags:
        out = re.sub(rf"<{t}[^>]*>.*?</{t}>", " ", out, flags=re.S)
    return out


def css_text(html):
    return "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S))


def before_var(text, start):
    """判断某个 hex/rgba 出现的位置是不是 var(--x, #hex) 的兜底值。"""
    seg = text[max(0, start - 40):start]
    # var(--a, ...) 内：最近一个 "var(" 之后没有 ")" 闭合
    i_var = seg.rfind("var(")
    i_close = seg.rfind(")")
    return i_var > i_close


def check_colors(css):
    err, warn = [], []
    # 只看声明值（属性: 值;），跳过选择器
    for decl in re.finditer(r"([-a-z]+)\s*:\s*([^;{}]+)", css, re.I):
        prop, val = decl.group(1).lower(), decl.group(2)
        if prop in ("background-image", "background") and "gradient" in val:
            if "repeating-linear-gradient" not in val:
                warn.append(f"C2 非品牌渐变：{val.strip()[:60]}")
            continue
        for m in re.finditer(r"#([0-9A-Fa-f]{3,8})\b", val):
            hexv = m.group(1).lower()
            # 3 位缩写归一成 6 位再比对
            if len(hexv) == 3:
                hexv = "".join(c * 2 for c in hexv)
            if hexv in PALETTE_HEX or hexv in {"ffffff"}:
                continue
            msg = f"C2 品牌外色值 #{m.group(1)}（{prop}）"
            (warn if before_var(val, m.start()) else err).append(msg)
        for m in re.finditer(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)", val):
            rgb = tuple(int(m.group(i)) for i in (1, 2, 3))
            if rgb in PALETTE_RGBA:
                continue
            msg = f"C2 品牌外色值 rgba{m.groups()[:3]}（{prop}）"
            (warn if before_var(val, m.start()) else err).append(msg)
    return err, warn


def check_fonts(css):
    warn = []
    for m in re.finditer(r"font-family\s*:\s*([^;{}]+)", css, re.I):
        fam = m.group(1)
        low = fam.lower()
        if "times" in low:
            warn.append("C3 字体链出现 Times")
        if any(e.lower() in low for e in EMOJI_SEG):
            continue
        warn.append(f"C3 字体链缺 emoji 段：{fam.strip()[:60]}")
    return warn


def check_radii(css):
    warn = []
    ok_fixed = {2, 3, 4, 6, 8, 10, 12, 16}
    for m in re.finditer(r"border-radius\s*:\s*([^;{}]+)", css, re.I):
        val = m.group(1).strip().lower()
        if val.startswith("var(") or val in ("50%", "0"):
            continue
        # 拆成单个值：先按 / 分层，再按空格拆四个角
        parts = []
        for layer in val.split("/"):
            parts += [p for p in layer.split() if p]
        for p in parts:
            if p in ("50%", "0") or p.startswith("var("):
                continue
            if re.fullmatch(r"9999px", p):
                continue
            mm = re.fullmatch(r"(\d+(?:\.\d+)?)(px|rem|em)", p)
            if not mm:
                warn.append(f"C4 圆角写法可疑：{val[:40]}")
                break
            num = float(mm.group(1))
            if mm.group(2) == "px" and int(num) in ok_fixed:
                continue
            if mm.group(2) != "px":
                continue
            warn.append(f"C4 圆角取值 {p}（允许 16 / 9999 / 2~12 / 50%）")
            break
    return warn


def check_meta(html, name):
    err = []
    if not re.search(r"<title>[^<]{6,}</title>", html):
        err.append("C9 缺 title")
    if not re.search(r'<meta name="description" content="[^"]{20,}"', html):
        err.append("C9 缺 description")

    m = re.search(r'<link rel="canonical" href="([^"]+)"', html)
    if not m:
        err.append("C9 缺 canonical")
    else:
        url = m.group(1)
        if not url.startswith(SITE):
            err.append(f"C9 canonical 非正式域名：{url[:60]}")
        elif url.endswith(".html"):
            err.append("C9 canonical 带 .html 后缀")

    for prop, label in (("og:title", "og:title"), ("og:description", "og:description"),
                        ("og:url", "og:url"), ("og:type", "og:type")):
        if f'property="{prop}"' not in html:
            err.append(f"C9 缺 {label}")
    for prop in ("twitter:card", "twitter:title", "twitter:description"):
        if f'name="{prop}"' not in html:
            err.append(f"C9 缺 {prop}")

    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    if not blocks:
        err.append("C9 缺 Schema.org JSON-LD")
    else:
        import json
        hit = False
        for b in blocks:
            try:
                data = json.loads(b)
            except Exception as e:
                err.append(f"C9 JSON-LD 无法解析：{str(e)[:40]}")
                continue
            txt = json.dumps(data, ensure_ascii=False)
            if "DefinedTerm" in txt or "Article" in txt:
                hit = True
        if not hit:
            err.append("C9 JSON-LD 不是 DefinedTerm/Article")
    return err


def check_footer(html):
    err = []
    n = len(re.findall(r'<footer class="mangofolio-nav"', html))
    if n != 1:
        err.append(f"C5 页脚出现 {n} 次（应恰好 1 次）")
    footer = re.search(r'<footer class="mangofolio-nav".*?</footer>', html, re.S)
    if footer:
        f = footer.group(0)
        miss = [k for k in FOOTER_LINKS if k not in f]
        if miss:
            err.append(f"C5 页脚缺链接：{'/'.join(miss)}")
        if DISCLAIMER not in f:
            err.append("C5 页脚缺免责声明")
    return err


def check_structure(html):
    err = []
    body = strip_blocks(html)
    pos, last = {}, -1
    for token, label in STRUCTURE:
        i = body.find(token)
        if i < 0:
            err.append(f"C8 缺结构：{label}")
            continue
        pos[label] = i
    seq = [pos[l] for t, l in STRUCTURE if l in pos]
    if seq != sorted(seq):
        order = sorted(pos.items(), key=lambda kv: kv[1])
        err.append("C8 结构顺序异常：" + " → ".join(k for k, _ in order))
    # 卡片数量 2~4
    cards = len(re.findall(r'<article class="card"', body))
    if not 2 <= cards <= 4:
        err.append(f"C8 卡片数 {cards}（应 2~4）")
    return err


def check_subtitle(html):
    m = re.search(r'<p class="subtitle">(.*?)</p>', html, re.S)
    if not m:
        return ["C6 缺 subtitle"]
    txt = re.sub(r"<[^>]+>", "", m.group(1)).strip()
    core = txt.replace("——", "").replace("—", "").strip()
    if SUBTITLE not in core:
        return [f"C6 subtitle 非固定文案：{txt[:40]}"]
    return []


def check_placeholders(html):
    hits = PLACEHOLDER_RE.findall(html)
    return [f"C7 占位符残留：{hits[:3]}"] if hits else []


def check_related(html):
    err = []
    body = strip_blocks(html)
    links = re.findall(r'href="(/terms/[^"#?]+)"', body)
    seen = set()
    for href in links:
        name = urllib.parse.unquote(href[len("/terms/"):])
        if name in seen:
            continue
        seen.add(name)
        if not os.path.exists(os.path.join(TERMS, name + ".html")):
            err.append(f"C10 关联链接 404：{name}")
    return err


def check_page(path):
    name = os.path.basename(path)[:-5]
    html = open(path, encoding="utf-8").read()
    css = css_text(html)
    err, warn = [], []

    if ":root" not in css:
        warn.append("C1 无 :root 变量块")

    e, w = check_colors(css)
    err += e
    warn += w
    warn += check_fonts(css)
    warn += check_radii(css)
    err += check_footer(html)
    err += check_subtitle(html)
    err += check_placeholders(html)
    err += check_structure(html)
    err += check_meta(html, name)
    err += check_related(html)

    # 去重保序
    err = list(dict.fromkeys(err))
    warn = list(dict.fromkeys(warn))
    return name, err, warn


def staged_terms(added_only=False):
    flag = "--diff-filter=A" if added_only else "--diff-filter=ACM"
    r = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--cached", "--name-only", "-z", flag,
                        "--", "web/terms"],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    # 用 NUL 分隔，避免含空格/中文的文件名被 split() 切断
    return [os.path.join(ROOT, p.replace("/", os.sep))
            for p in r.stdout.split("\0") if p.endswith(".html")]


def resolve(args):
    out = []
    for a in args:
        if a.startswith("--"):
            continue
        p = a if os.path.isabs(a) else os.path.join(TERMS, a if a.endswith(".html") else a + ".html")
        if os.path.exists(p):
            out.append(p)
        else:
            print(f"跳过（找不到）：{a}")
    return out


def main():
    args = sys.argv[1:]
    # 只有新增页（本次上线的新词条）才阻断；存量页历史写法各异，只报告
    strict = "--added" in args or "--strict" in args
    if "--all" in args:
        paths = sorted(glob.glob(os.path.join(TERMS, "*.html")))
    elif "--staged" in args:
        paths = staged_terms()
    elif "--added" in args:
        paths = staged_terms(added_only=True)
    else:
        paths = resolve(args)
    if not paths:
        print("没有需要检查的词条页。")
        return 0

    bad, warned = [], []
    for p in paths:
        name, err, warn = check_page(p)
        if err:
            bad.append((name, err))
        if warn:
            warned.append((name, warn))

    mode = "新增页·阻断模式" if strict else "报告模式（不阻断存量页）"
    print(f"=== 词条页自检：{len(paths)} 页 · {mode} ===")
    if bad:
        tag = "阻断" if strict else "记录"
        print(f"\n[{tag}] {len(bad)} 页有 ERR：")
        for name, err in bad:
            print(f"  {name}")
            for x in err[:8]:
                print(f"     ✗ {x}")
    if warned:
        print(f"\n[提示] {len(warned)} 页有 WARN（不阻断）：")
        for name, warn in warned[:10]:
            print(f"  {name}")
            for x in warn[:4]:
                print(f"     · {x}")
        if len(warned) > 10:
            print(f"  …还有 {len(warned) - 10} 页")
    if not bad and not warned:
        print("10 项全部通过。")
    elif not bad:
        print(f"\nERR 0，WARN {len(warned)} —— 可提交。")
    elif not strict:
        print(f"\nERR {len(bad)}（存量页，仅提示）—— 不阻断。")
    return 1 if (bad and strict) else 0


if __name__ == "__main__":
    sys.exit(main())
