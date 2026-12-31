# -*- coding: utf-8 -*-
"""
stamp-freshness.py —— 全站「新鲜度信号」落章（SEO P0-3）

体检发现：sitemap 无 lastmod、词条页无 dateModified、页面上看不到任何日期，
爬虫与 AI 都无法判断内容是不是新的；YMYL（理财）领域尤其吃亏。

本脚本补齐两处，且必须幂等（cron 每天新增词条，脚本要能天天跑）：
  1. 词条页 JSON-LD 加 "dateModified":"YYYY-MM-DD"
  2. 词条页标题下可见一行「最后更新：YYYY-MM-DD」
  3. 主页面（index/dictionary/guide/about/privacy/terms-of-service）JSON-LD 同步 dateModified

日期口径的坑（踩过一次，别改回去）：
  ❌ 用 mtime —— 本脚本自己写文件就会刷新 mtime，下一轮把日期读到「今天」，
     于是每次跑全站日期跳一遍，816 页反复重写，是彻头彻尾的假新鲜度。
  ❌ 用「今天」 —— 同上。
  ✅ 用 git 最后一次改动该文件的提交时间（内容真变了才会变）；
     未入库的新文件回退到 mtime。写盘后再用 os.utime 把 mtime 还原回去，
     保证「跑脚本」这件事本身不算一次内容更新。

用法：python scripts/stamp-freshness.py [--dry]
"""
import hashlib
import io
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
TERMS = os.path.join(WEB, "terms")
TERMS_MD = os.path.join(WEB, "terms_md")

MAIN_PAGES = ["index.html", "dictionary.html", "guide.html", "about.html",
              "privacy.html", "terms-of-service.html"]

# 内容指纹台账：记录每个页面「去掉日期行之后」的内容指纹与已盖章日期。
# 有了它，日期只在内容真的变化时才前进；重建脚本无条件重写全部词条页、
# 提交动作本身、mtime 抖动，都不再推动日期。见 content_fp() 说明。
STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".stamp-state.json")

DRY = "--dry" in sys.argv


def ymd(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


_git_cache = None


def _git_exe():
    """定位 git 可执行文件。

    踩过的坑：本机 PATH 里没有 git，subprocess(["git", ...]) 直接抛
    FileNotFoundError，异常被静默吞掉后日期整体退回 mtime —— 而重建脚本
    每天重写全部页面，mtime 天天是当天，于是全站日期被伪造成「今天」。
    先按 PATH 找，再按盘符扫常见安装路径，最后才退回裸命令名。
    注意：git 不一定在 C 盘（本机就在 D:\Program Files\Git），所以不能只写 C。
    """
    import shutil
    found = shutil.which("git")
    if found:
        return found
    rels = (r"Program Files\Git\cmd\git.exe",
            r"Program Files (x86)\Git\cmd\git.exe",
            r"Git\cmd\git.exe")
    for drive in "CDEFGH":
        for rel in rels:
            cand = drive + ":\\" + rel
            if os.path.exists(cand):
                return cand
    user_level = os.path.expanduser(r"~\AppData\Local\Programs\Git\cmd\git.exe")
    if os.path.exists(user_level):
        return user_level
    return "git"


def git_mtimes():
    """一次性取全库「每个文件最后一次被提交改动的时间」。
    git log 默认按时间倒序，因此每个路径只记第一次出现即可。
    """
    global _git_cache
    if _git_cache is not None:
        return _git_cache
    _git_cache = {}
    try:
        import subprocess
        out = subprocess.run(
            [_git_exe(), "-C", ROOT, "log", "--pretty=format:T\t%ct", "--name-only"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180)
        cur = None
        for line in out.stdout.split("\n"):
            if line.startswith("T\t"):
                cur = int(line[2:].strip() or 0)
            elif line.strip() and cur and line not in _git_cache:
                _git_cache[line.strip()] = cur
    except Exception as exc:
        # 不再静默：日期口径一旦退回 mtime，就是「每天全站翻新」的来源，必须能被看见
        print("[warn] git 读取失败，日期将回退 mtime：%s" % exc, file=sys.stderr)
    return _git_cache


def stamp_date(html_path):
    """HTML 与其 md 源中较新的「真实变更时间」：git 提交时间优先，回退 mtime。"""
    rel = os.path.relpath(html_path, ROOT).replace("\\", "/")
    stem = os.path.splitext(os.path.basename(html_path))[0]
    rel_md = os.path.relpath(os.path.join(TERMS_MD, stem + ".md"), ROOT).replace("\\", "/")
    g = git_mtimes()
    ts = g.get(rel)
    if rel_md in g:
        ts = max(ts, g[rel_md]) if ts else g[rel_md]
    if ts:
        return ymd(ts)
    # 未入库的新文件：回退 mtime
    mts = os.path.getmtime(html_path)
    md = os.path.join(TERMS_MD, stem + ".md")
    if os.path.exists(md):
        mts = max(mts, os.path.getmtime(md))
    return ymd(mts)


DATE_KEY_RE = re.compile(r'"dateModified"\s*:\s*"[^"]*"')


def _collapse_dates(blk, date):
    r"""把块里所有 dateModified 收敛成一个，并写成目标日期。

    踩过的坑：早期实现只做「找不到就插一条」，判定用的是行首正则
    （^\s*"dateModified"），单行紧凑 JSON 里键在行中间永远匹配不到，
    于是每跑一次就多插一条。到 2026-12-09 已有 52 页堆到 5 个同名键——
    JSON 取最后一个值，日期反而变成旧的，还会让页面无限膨胀。
    """
    ms = list(DATE_KEY_RE.finditer(blk))
    if not ms:
        return blk, False
    # 第 2 个起：连它前面的逗号一起删掉，避免留下 ", ," 这种非法 JSON
    spans = []
    for m in ms[1:]:
        j = m.start() - 1
        while j >= 0 and blk[j] in " \t\r\n":
            j -= 1
        start = j if (j >= 0 and blk[j] == ",") else m.start()
        spans.append((start, m.end()))
    new = blk
    for s, e in reversed(spans):
        new = new[:s] + new[e:]
    new = DATE_KEY_RE.sub(lambda m: '"dateModified": "%s"' % date, new, count=1)
    return new, new != blk


def add_date_modified(blk, date):
    """给 JSON-LD 块补/改 dateModified。保持原缩进风格。"""
    fixed, ch = _collapse_dates(blk, date)
    if DATE_KEY_RE.search(fixed):
        return fixed, ch
    blk = fixed
    # 插到 "@context" 之后（多数块）或首行之后
    m = re.search(r'^((\s*)"@context"\s*:\s*"[^"]*",?\s*\n)', blk, re.M)
    if m:
        indent = m.group(2)
        ins = '%s"dateModified": "%s",\n' % (indent, date)
        return blk[:m.end()] + ins + blk[m.end():], True
    m = re.search(r'^(\s*\{\s*\n)', blk)
    if m:
        indent = "  "
        ins = '%s"dateModified": "%s",\n' % (indent, date)
        return blk[:m.end()] + ins + blk[m.end():], True
    # 单行 JSON-LD：{"@context": "...", "@type": ...}（早期 59 个词条页是这个写法，
    # 上面两条多行正则都匹配不到，会静默跳过 -> 日期永远补不上）
    m = re.search(r'\{\s*"@context"\s*:\s*"[^"]*"\s*,', blk)
    if m and "\n" not in blk.strip():
        ins = ' "dateModified": "%s",' % date
        return blk[:m.end()] + ins + blk[m.end():], True
    return blk, False


def _content_fp(text):
    """内容指纹：抹掉日期行之后算 sha1。

    为什么要有这层：原来日期取的是「该文件最后一次提交时间」，而盖章产生的
    提交本身又把这个时间往前推一天，第二天再跑就全部再改一遍，形成自激循环；
    本机 PATH 里没有 git 时更糟——git 调用抛错被吞掉，日期整体回退到 mtime，
    而重建脚本每天重写全部词条页，mtime 天天是当天，于是每天全量翻新。
    改成「内容指纹没变就沿用原日期」后，重建、提交、mtime 抖动都不再推动日期，
    只有正文真的改了才前进。
    """
    t = DATE_KEY_RE.sub('"dateModified": "X"', text)
    t = re.sub(r'最后更新：\d{4}-\d{2}-\d{2}', '最后更新：X', t)
    return hashlib.sha1(t.encode("utf-8")).hexdigest()


def _current_date(text):
    m = DATE_KEY_RE.search(text)
    if m:
        d = re.search(r'\d{4}-\d{2}-\d{2}', m.group(0))
        if d:
            return d.group(0)
    m = re.search(r'最后更新：(\d{4}-\d{2}-\d{2})', text)
    if m:
        return m.group(1)
    return None


def _load_state():
    try:
        with io.open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_state(st):
    if DRY:
        return
    with io.open(STATE_PATH, "w", encoding="utf-8", newline="") as f:
        json.dump(st, f, ensure_ascii=False, indent=1, sort_keys=True)


def process(path, with_visible, state=None):
    raw = io.open(path, encoding="utf-8", newline="").read()
    stat = os.stat(path)
    rel = os.path.relpath(path, ROOT).replace("\\", "/")
    fp = _content_fp(raw)
    prev = state.get(rel) if isinstance(state, dict) else None
    cur = _current_date(raw)

    if prev is not None and prev.get("h") == fp:
        # 内容没变：日期钉死在上次盖章值
        date = prev.get("d") or cur or stamp_date(path)
    elif prev is None:
        # 首次建账：沿用页面现有日期，避免一次性把历史页面全部改成今天
        date = cur or stamp_date(path)
    else:
        # 内容确实变了：用今天
        date = time.strftime("%Y-%m-%d")

    t = raw
    changed = False

    # ---- 1. JSON-LD dateModified ----
    parts = re.split(r'(<script type="application/ld\+json">.*?</script>)', t, flags=re.S)
    for i, seg in enumerate(parts):
        if not seg.startswith('<script type="application/ld+json">'):
            continue
        head = seg[:seg.find(">") + 1]
        tail = "</script>"
        blk = seg[len(head):-len(tail)]
        try:
            json.loads(blk)
        except Exception:
            continue  # 坏了的不碰（site-audit 会报）
        nb, ch = add_date_modified(blk, date)
        if ch:
            parts[i] = head + nb + tail
            changed = True
    t = "".join(parts)

    # ---- 2. 可见日期（仅词条页）----
    if with_visible:
        m = re.search(r'(<p class="subtitle">)(.*?)(</p>)', t, re.S)
        if m:
            base = re.sub(r'\s*[·•]\s*最后更新：\d{4}-\d{2}-\d{2}', '', m.group(2)).rstrip()
            new = base + " · 最后更新：" + date
            if new != m.group(2):
                t = t[:m.start()] + m.group(1) + new + m.group(3) + t[m.end():]
                changed = True

    if changed and not DRY and t != raw:
        io.open(path, "w", encoding="utf-8", newline="").write(t)
        # 还原 mtime：盖章不算内容更新，否则下一轮日期自引用漂移
        os.utime(path, (stat.st_atime, stat.st_mtime))
    if isinstance(state, dict):
        # 用写盘后的内容记指纹：只改了日期行，指纹与写盘前一致
        state[rel] = {"h": _content_fp(t), "d": date}
    return changed


def main():
    state = _load_state()
    n = 0
    for f in sorted(os.listdir(TERMS)):
        if not f.endswith(".html"):
            continue
        if process(os.path.join(TERMS, f), with_visible=True, state=state):
            n += 1
    m = 0
    for name in MAIN_PAGES:
        p = os.path.join(WEB, name)
        if os.path.exists(p) and process(p, with_visible=False, state=state):
            m += 1
    _save_state(state)
    print("%s词条页 %d 个 / 主页面 %d 个 已盖章（新鲜度 dateModified）"
          % ("[dry] " if DRY else "", n, m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
