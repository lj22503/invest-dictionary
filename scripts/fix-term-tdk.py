# -*- coding: utf-8 -*-
"""
fix-term-tdk.py —— 批量改写词条页 title / description（P1 体检项）

问题（2026-12-08 审计，seo-site-audit）：
  - 946/1171 页 title 是同一句「{词}是什么意思？小白也能看懂的理财术语解读 - 投资词典」，
    最大单一句式占 57%。搜索引擎对成批同构标题按重复处理。
  - 517 页 description 是故事开头，里面根本没有词名；873 页中位 46 字，不到可用长度一半。

做法（只改 head 里的文字，不动正文、不动 URL、不动 canonical）：
  title       = 词名 + 本页第一张卡片标题（页面自己已有的一句话钩子）+ 站名（放得下才加）
                三种句式按词名哈希轮换，避免又变成一种模板。
  description = 本页第一段正文（多数页面本来就是定义句）+ 词名前置（不含词名时）+ 篇章名兜底，
                截断在句子边界，控制在 60–118 字。

用法：
    python scripts/fix-term-tdk.py            # dry-run，只打印样例与统计
    python scripts/fix-term-tdk.py --apply    # 落盘
"""
import glob
import html as htmllib
import json
import os
import re
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TERMS = os.path.join(ROOT, "web", "terms")
SITE = " - 投资词典"
TITLE_MAX = 32
DESC_MIN, DESC_MAX = 60, 118

# 这些钩子等于没说，或者重复出现，不能拿来区分页面
BAD_HOOKS = {"这是什么", "三把尺子", "三种募资", "先看这三个数", "三个数", "一张表看懂"}


def strip_tags(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = htmllib.unescape(s)
    s = s.replace("**", "").replace("`", "")
    s = re.sub(r"(?<!\d)\*(?!\d)", "", s)      # 正文里漏出来的 markdown 强调符
    s = re.sub(r"^[#>\-\s]+", "", s)
    s = re.sub(r"^[AQaq问答]\s*[:：]\s*", "", s)   # 问答体残留的「A：」「答：」
    s = re.sub(r"^一句话\s*[:：]\s*", "", s)        # 正文里充当小标题的「一句话：」
    return re.sub(r"\s+", " ", s).strip()


def term_base(term):
    """'LPR（贷款市场报价利率）' → 'LPR'；'M0 / M1 / M2（货币供应量）' → 'M0 / M1 / M2'"""
    return re.split(r"[（(]", term)[0].strip()


def squeeze(s):
    return re.sub(r"[\s/·、，,]", "", s)


def clean_title_marks(s):
    """标题里不留英文直角引号与多余标点，SERP 里显得脏。"""
    s = s.replace('"', "").replace("'", "")
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .,，。:：;；-—·")


def pick_hook(c1, term):
    h = clean_title_marks(c1)
    # 「这是什么：市场情绪的体温计」——前半句是废话，只留后半句
    h = re.sub(r"^(这是什么|它是什么|啥意思)[:：]\s*", "", h)
    if not h or h in BAD_HOOKS or len(h) < 6:
        return ""
    # 「什么是 4321 法则：工资到手，先分四份」→ 去掉重复的「什么是 X」，只留冒号后半句
    m = re.match(r"^什么是\s*[:：]?\s*(.+?)\s*[:：]\s*(.+)$", h)
    if m:
        h = m.group(2)
    m = re.match(r"^什么是\s*[:：]?\s*(.+)$", h)
    if m:
        h = m.group(1)
    h = h.replace(term, "").strip(" .,，。:：;；-—·")
    if "：" in h:                     # 「为什么重要：隐藏成本的大头」→ 只留后半句
        h = h.split("：")[-1].strip(" .,，。:：;；-—·")
    if "是什么意思" in h or "怎么理解" in h:
        return ""                     # 页面里的栏目名，不是钩子
    if h.startswith(("本周", "今天", "昨日", "近日", "今年", "目前", "现在")):
        return ""                     # 时效词，过两周就过期
    if h.endswith(("？", "?")) and len(h) < 20:
        return ""                     # 纯提问当标题没有信息量
    if h.endswith(("的", "了", "在", "和", "是", "把", "被", "与", "给", "就", "也", "都")):
        return ""       # 半句话，放标题里读不通
    return h if len(h) >= 6 else ""


def make_title(term, hook):
    """三种句式轮换；总长超 32 字就先丢站名，再截钩子。"""
    shortest = f"{term}是什么意思"
    if not hook:
        if len(shortest + SITE) <= TITLE_MAX:
            return shortest + SITE
        return shortest if len(shortest) <= TITLE_MAX else term

    k = zlib.crc32(term.encode("utf-8")) % 3
    forms = [
        "{t}是什么意思？{h}",
        "{t}：{h}",
        "{t}是什么：{h}",
    ]
    core = forms[k].format(t=term, h=hook)

    # 先试带站名
    if len(core) + len(SITE) <= TITLE_MAX:
        return core + SITE

    # 放不下站名：先把钩子截到标点处（不留半句话），截不动就只用词名问句
    room = TITLE_MAX - len(forms[k].format(t=term, h=""))
    if room >= 6:
        seg = hook[:room]
        cut = max(seg.rfind("，"), seg.rfind("、"), seg.rfind("："), seg.rfind("；"))
        if cut >= 8 and not seg[:cut].endswith(("的", "了", "在", "和", "是", "把", "被", "与", "给", "就", "也", "都")):
            return forms[k].format(t=term, h=seg[:cut])
        if len(seg) == len(hook) and not seg.endswith(("的", "了", "在", "和", "是", "把", "被", "与", "给", "就", "也", "都")):
            return forms[k].format(t=term, h=seg)
    # 词名本身太长：退回最短句式
    if len(shortest + SITE) <= TITLE_MAX:
        return shortest + SITE
    return shortest if len(shortest) <= TITLE_MAX else term


def cut_desc(text, limit=DESC_MAX):
    """超长按句末标点截断；找不到标点再按逗号，最后硬截。收尾不留半截标点。"""
    if len(text) <= limit:
        return _tidy_end(text)
    seg = text[: limit]
    for mark in ("。", "！", "？", "；"):
        i = seg.rfind(mark)
        if i >= int(limit * 0.5):
            return _tidy_end(seg[: i + 1])
    i = seg.rfind("，")
    if i >= int(limit * 0.5):
        return _tidy_end(seg[:i] + "。")
    return _tidy_end(seg.rstrip("，、；：") + "。")


def _tidy_end(s):
    s = s.strip()
    while s and s[-1] in "：；，、":
        s = s[:-1] + "。"
        break
    return s


def extract_paras(body_html):
    """正文候选句：卡片里的段落、引用块、列表项，按出现顺序。

    「两大类：」后面紧跟 <li> 的情况很常见，单独取那半句会断在冒号上，
    所以这里把冒号后面的列表项并按「；」接回去。
    """
    items = []
    for m in re.finditer(
            r'<(p|div class="card-quote"|li)[^>]*>(.*?)</(?:p|div|li)>', body_html, re.S):
        tag = m.group(1)
        kind = "quote" if tag.startswith("div") else ("li" if tag == "li" else "p")
        t = strip_tags(m.group(2))
        if t:
            items.append([kind, t])

    merged = []
    i = 0
    while i < len(items):
        kind, t = items[i]
        if kind == "p" and t.endswith(("：", ":")):
            j, extra = i + 1, []
            while j < len(items) and items[j][0] == "li" and len(extra) < 6:
                extra.append(items[j][1].rstrip("。；，"))
                j += 1
            if extra:
                t = t.rstrip("：:") + "：" + "；".join(extra) + "。"
            i = j
        else:
            i += 1
        merged.append((kind, t))
    return merged


def _score(text, kind, base):
    """挑「最像定义」的那一段：开头就点名该词条、带『是指/指的是』的优先。"""
    s = 0
    head = text[:40]
    if "=" in head or "＝" in head:
        s += 4
    if any(w in head for w in ("是指", "指的是", "叫做", "称为", "本质是")):
        s += 3
    if base and base in squeeze(head):
        s += 3
    if re.match(r"^第\s*[0-9一二三四五六七八九十]+\s*步", text) or "步骤" in head:
        s -= 6          # 「第 2 步：算养老缺口」这种操作指令不是定义
    if kind == "quote":
        s += 1
    if text.endswith("？") or text.endswith("?"):
        s -= 2
    if len(text) < 15:
        s -= 3
    if len(text) > 200:
        s -= 1
    return s


def make_desc(term, paras, chapter):
    """描述 = 首屏最能说明问题的那一段，不够 60 字就顺次接下一段。"""
    base = squeeze(term_base(term))
    cands = [(i, t, k) for i, (k, t) in enumerate(paras[:8]) if len(t) >= 12]
    if not cands:
        cands = [(i, t, k) for i, (k, t) in enumerate(paras) if len(t) >= 8]
    if not cands:
        return f"{term}（{chapter}）" if chapter else term

    start = max(cands, key=lambda c: (_score(c[1], c[2], base), -c[0]))
    joined = start[1]
    # 按原顺序把后续段落接上，直到够长（和已有内容雷同的直接跳过）
    for i, t, _k in sorted(cands, key=lambda c: c[0]):
        if len(joined) >= DESC_MIN:
            break
        if joined.endswith(("：", "，", "、")):      # 后半句是列表，接上去会断在冒号后
            break
        if i > start[0] and t[:16] not in joined:
            if not joined.endswith(("。", "！", "？", "；")):
                joined += "。"          # 两段直接拼会连成一句，读起来是断的
            joined += t
    body = cut_desc(joined)

    # 词名必须出现在描述里（D2 检查项）
    if base and base not in squeeze(body[:60]):
        body = cut_desc(f"{term}：{body}")
    # 太短就补篇章名，让搜索结果显示更多可判定信息
    if len(body) < DESC_MIN and chapter:
        body = cut_desc(f"{body.rstrip('。')}（{chapter}）")
    return body


def load_chapters():
    """词条 → 篇章名。以 dictionary.json 为准：部分页面副标题只写了站名、没有篇章。"""
    with open(os.path.join(ROOT, "web", "dictionary.json"), encoding="utf-8") as f:
        data = json.load(f)
    out = {}
    for e in data:
        ch = re.sub(r"^第[一二三四五六七八九十百]+篇：", "", e.get("chapter", "")).strip()
        if ch:
            out[e["filename"][:-5]] = ch
    return out


def load_desc_overrides():
    """dictionary.json 里人工写的 description（可选字段）。

    2026-12-11：18 条词条的 meta 描述是故事开头或半句话（最短 29 字），
    机器从正文首段挑句子挑到的还是故事，只能人工写。写在这里，
    收尾流水线每次都优先用它，避免下一次 commit 把人写的冲掉。
    """
    with open(os.path.join(ROOT, "web", "dictionary.json"), encoding="utf-8") as f:
        data = json.load(f)
    out = {}
    for e in data:
        v = (e.get("description") or "").strip()
        if v:
            out[e["filename"][:-5]] = v
    return out


def main():
    apply = "--apply" in sys.argv
    chapter_map = load_chapters()
    desc_overrides = load_desc_overrides()
    rows, changed, skipped, kept = [], 0, [], 0
    HOMOGENEOUS = ("小白也能看懂的理财术语解读", "小白也能看懂的理财术语解释", "说人话的理财术语解读")
    for path in sorted(glob.glob(os.path.join(TERMS, "*.html"))):
        name = os.path.basename(path)[:-5]
        h = open(path, encoding="utf-8").read()
        m_term = re.search(r'<h1 class="main-title">(.*?)</h1>', h, re.S)
        m_sub = re.search(r'<p class="subtitle">(.*?)</p>', h, re.S)
        card_titles = [strip_tags(x) for x in re.findall(r'<h2 class="card-title">(.*?)</h2>', h, re.S)]
        if not (m_term and re.search(r"<title>", h)):
            skipped.append(name)
            continue

        term = strip_tags(m_term.group(1)) or name
        sub = strip_tags(m_sub.group(1)) if m_sub else ""
        cm = re.search(r"投资词典\s*·\s*第[一二三四五六七八九十百]+篇：([^·]+)", sub)
        chapter = cm.group(1).strip() if cm else ""
        chapter = chapter_map.get(name, chapter)
        c1 = card_titles[0] if card_titles else ""

        # 正文候选段落：卡片里的 p / 引用块 / 列表项，按出现顺序
        body_html = h[: h.find('<nav class="term-pager"')] if '<nav class="term-pager"' in h else h
        paras = extract_paras(body_html)

        hook = ""
        for ct in card_titles[:4]:          # 第一张卡片的标题不好用就往后找
            hook = pick_hook(ct, term)
            if hook:
                break
        title = make_title(term, hook)
        desc = desc_overrides.get(name) or make_desc(term, paras, chapter)

        old_t = strip_tags(re.search(r"<title>(.*?)</title>", h, re.S).group(1))
        old_d = htmllib.unescape(
            (re.search(r'<meta name="description" content="(.*?)">', h, re.S) or [None, ""])[1])

        # 旧标题本来就说清了词名、长度合规、又不是那三种同质模板 —— 不动它。
        # 本脚本自己产出的三种句式（{词}是什么意思？X / {词}：X / {词}是什么：X）一律重算，
        # 否则第二次运行会把上一次的截断残句当成「好标题」永久保留。
        base = squeeze(term_base(term))
        ours = re.match(rf"^{re.escape(term)}(?:是什么意思？|：|是什么：)", old_t)
        tail = old_t[:-len(SITE)] if old_t.endswith(SITE) else old_t
        dangling = tail.endswith(("的", "了", "在", "和", "是", "把", "被", "：", "，", "、"))
        thin = tail == f"{term}是什么意思"        # 只有词名加问句，没有可用信息
        good_old = (
            old_t
            and len(old_t) <= TITLE_MAX
            and base and base in squeeze(old_t)
            and not any(x in old_t for x in HOMOGENEOUS)
            and len(old_t) >= 12
            and old_t.count("投资词典") <= 1      # 线上有 11 页标题重复写了两次站名
            and not ours
            and not dangling                       # 「北向资金：你盯了一年的」这种半句话
            and not thin
        )
        if good_old:
            title = old_t
            kept += 1
            rows.append((name, old_t, title, len(title), desc, len(desc), "keep"))
            if apply:
                h = _write_desc(h, desc)
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(h)
            continue

        if title != old_t:
            changed += 1
        rows.append((name, old_t, title, len(title), desc, len(desc), "rewrite"))

        if apply:
            h = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title}</title>", h, count=1, flags=re.S)
            h = _write_desc(h, desc)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(h)

    _report(rows, changed, kept, skipped, apply)


def _write_desc(h, desc):
    esc = htmllib.escape(desc, quote=True)
    h = re.sub(r'<meta name="description" content=".*?">',
               lambda _: f'<meta name="description" content="{esc}">', h, count=1, flags=re.S)
    h = re.sub(r'<meta property="og:description" content=".*?">',
               lambda _: f'<meta property="og:description" content="{esc}">', h, count=1, flags=re.S)
    h = re.sub(r'<meta name="twitter:description" content=".*?">',
               lambda _: f'<meta name="twitter:description" content="{esc}">', h, count=1, flags=re.S)
    return h


def _report(rows, changed, kept, skipped, apply):
    print(f"{'已改写' if apply else 'DRY-RUN'}：{len(rows)} 页，title 改写 {changed} 页、"
          f"保留原样 {kept} 页，跳过 {len(skipped)} 页")
    over = [r for r in rows if r[3] > TITLE_MAX]
    print(f"title 超 {TITLE_MAX} 字：{len(over)} 页")
    dshort = [r for r in rows if r[5] < DESC_MIN]
    print(f"desc 不足 {DESC_MIN} 字：{len(dshort)} 页，最长 {max(r[5] for r in rows)} 字")
    from collections import Counter
    pat = Counter(re.sub(re.escape(r[0]), "{KW}", r[2]) for r in rows)
    print("title 句式分布（top4）：")
    for p, n in pat.most_common(4):
        print(f"  {n:>4}  {p[:64]}")
    print("\n样例（每 90 页取 1）：")
    for r in rows[::90][:13]:
        print(f"\n  [{r[0]}] {r[6]}")
        print(f"    old: {r[1]}")
        print(f"    new: {r[2]}  ({r[3]} 字)")
        print(f"    desc({r[5]} 字): {r[4]}")


if __name__ == "__main__":
    main()
