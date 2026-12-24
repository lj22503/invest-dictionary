#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""story-lint —— 「说人话」表达纪律闸门的独立可复用模块。

唯一事实源：scripts/lint_rules.json（词表 + 分类 + 结构规则）。
本模块不写死任何词，只负责机械检索；命中的 fatal 为必改，warn 为待人工确认。

作为库使用：
    from story_lint import lint_narrative          # 兼容旧签名 -> (fatals, warns) 元组列表
    from story_lint import lint_text, lint_object  # 结构化结果 dict

作为 CLI 使用：
    python scripts/story_lint.py --week 2026-12-14        # 查词典周报 JSON（默认 text 输出）
    python scripts/story_lint.py --file 样稿.json --format json
    python scripts/story_lint.py --text "伤口愈合，说白了……"
    echo "下周关注什么" | python scripts/story_lint.py --stdin

退出码：检出 fatal 返回 1，否则 0；参数/文件错误返回 2。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(HERE, "lint_rules.json")
REPO_ROOT = os.path.dirname(HERE)

__all__ = [
    "RULES_PATH",
    "load_rules",
    "lint_text",
    "lint_object",
    "lint_narrative",
    "lint_narrative_report",
    "render_text",
]

# ---------------------------------------------------------------- 规则装载


def load_rules(path: str | None = None) -> dict:
    """读取并校验 lint_rules.json，返回带编译结果缓存的规则对象。"""
    path = path or RULES_PATH
    with open(path, encoding="utf-8") as f:
        rules = json.load(f)

    matchers: list[dict] = []
    for key, grp in (rules.get("lexicon") or {}).items():
        kind = grp.get("match", "substring")
        label = grp.get("label", key)
        severity = grp.get("severity", "warn")
        tpl = grp.get("message", "{match}")
        base = {
            "rule": key,
            "category": label,
            "severity": severity,
            "kind": kind,
            "template": tpl,
        }
        if kind == "regex" and not grp.get("items"):
            # 单条正则组（emoji）
            matchers.append(
                dict(base, regex=re.compile(grp["pattern"]), needle=None, extra=None)
            )
            continue
        for item in grp.get("items") or []:
            if kind == "regex":
                pat = item["pattern"]
                name = item.get("name", "")
                matchers.append(
                    dict(
                        base,
                        regex=re.compile(pat),
                        needle=pat,
                        extra={"name": name},
                        template=tpl,
                    )
                )
            else:
                if isinstance(item, dict):
                    word, why = item["word"], item.get("why", "")
                else:
                    word, why = item, ""
                matchers.append(
                    dict(base, regex=None, needle=word, extra={"why": why})
                )
    rules["_matchers"] = matchers
    return rules


_RULES_CACHE: dict | None = None


def _rules(rules: dict | None = None) -> dict:
    global _RULES_CACHE
    if rules is not None:
        return rules if "_matchers" in rules else load_rules()
    if _RULES_CACHE is None:
        _RULES_CACHE = load_rules()
    return _RULES_CACHE


# ---------------------------------------------------------------- 单体检查


def _pos(text: str, idx: int) -> tuple[int, int]:
    line = text.count("\n", 0, idx) + 1
    col = idx - (text.rfind("\n", 0, idx) + 1) + 1
    return line, col


def _hit(where, severity, matcher, match, start, end, text):
    line, col = _pos(text, start)
    extra = matcher.get("extra") or {}
    message = matcher["template"].format(
        match=match, why=extra.get("why", ""), name=extra.get("name", "")
    )
    return {
        "where": where,
        "severity": severity,
        "rule": matcher["rule"],
        "category": matcher["category"],
        "match": match,
        "message": message,
        "start": start,
        "end": end,
        "line": line,
        "column": col,
        "context": text[max(0, start - 18) : min(len(text), end + 18)].replace("\n", " "),
    }


def lint_text(text: str, where: str = "text", rules: dict | None = None,
              all_occurrences: bool = False) -> list[dict]:
    """检查一段文本，返回命中列表（含类别、严重级别、位置、片段）。"""
    if not isinstance(text, str) or not text:
        return []
    rules = _rules(rules)
    hits: list[dict] = []
    for m in rules["_matchers"]:
        sev = m["severity"]
        if m["regex"] is not None:
            if all_occurrences:
                for mo in m["regex"].finditer(text):
                    hits.append(_hit(where, sev, m, mo.group(0), mo.start(), mo.end(), text))
            else:
                mo = m["regex"].search(text)
                if mo:
                    hits.append(_hit(where, sev, m, mo.group(0), mo.start(), mo.end(), text))
        else:
            needle = m["needle"]
            if all_occurrences:
                idx = text.find(needle)
                while idx >= 0:
                    hits.append(_hit(where, sev, m, needle, idx, idx + len(needle), text))
                    idx = text.find(needle, idx + 1)
            else:
                idx = text.find(needle)
                if idx >= 0:
                    hits.append(_hit(where, sev, m, needle, idx, idx + len(needle), text))
    return hits


# ---------------------------------------------------------------- 跨字段检查


def _texts(data: dict, rules: dict | None = None):
    """按词典周报字段顺序产出 (定位标签, 文本)，顺序与旧实现完全一致。"""
    cfg = (_rules(rules).get("fields") or {}) if rules is not None else {}
    yield "title", data.get("title", "")
    yield "lead", data.get("lead", "")
    for i, t in enumerate(data.get("threads", []), 1):
        yield "主线%d headline" % i, t.get("headline", "")
        yield "主线%d body" % i, t.get("body", "")
        for j, x in enumerate(t.get("read") or [], 1):
            yield "主线%d read%d" % (i, j), x or ""
        ch = t.get("chart") or {}
        for k in cfg.get("chart_fields") or ("title", "subtitle", "source"):
            yield "主线%d chart.%s" % (i, k), ch.get(k, "") or ""
        for it in ch.get("items") or []:
            yield "主线%d chart.label" % i, it.get("label", "") or ""


def _structure_hits(data: dict, rules: dict) -> list[dict]:
    hits: list[dict] = []
    cfg = rules.get("structure") or {}

    for item in cfg.get("forbidden_top_fields") or []:
        if data.get(item["field"]):
            hits.append(
                {
                    "where": item["field"],
                    "severity": item.get("severity", "fatal"),
                    "rule": "forbidden_field:" + item["field"],
                    "category": "结构",
                    "match": item["field"],
                    "message": item["message"],
                    "start": -1,
                    "end": -1,
                    "line": 0,
                    "column": 0,
                    "context": "",
                }
            )

    threads = data.get("threads") or []
    for i, t in enumerate(threads, 1):
        where = "主线%d" % i
        reads = [x for x in (t.get("read") or []) if (x or "").strip()]
        ctx = {
            "no_chart": not t.get("chart"),
            "no_read": not reads,
            "read_gt": len(reads) > 3,
            "headline_missing_colon": "：" not in (t.get("headline") or ""),
        }
        for r in cfg.get("thread_rules") or []:
            cond = r.get("when")
            fired = ctx.get(cond, False)
            if cond == "read_gt" and fired and r.get("value") is not None:
                fired = len(reads) > int(r["value"])
            if not fired:
                continue
            hits.append(
                {
                    "where": where,
                    "severity": r.get("severity", "warn"),
                    "rule": "thread:" + cond,
                    "category": "结构",
                    "match": "",
                    "message": r["message"],
                    "start": -1,
                    "end": -1,
                    "line": 0,
                    "column": 0,
                    "context": "",
                }
            )
    return hits


def _dedup(hits: list[dict]) -> list[dict]:
    seen, out = set(), []
    for h in hits:
        key = (h["where"], h["message"])
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    return out


def lint_object(data, rules: dict | None = None, all_occurrences: bool = False) -> dict:
    """检查一份「词典周报」结构 JSON，返回结构化结果。"""
    rules = _rules(rules)
    hits: list[dict] = []
    for where, txt in _texts(data, rules):
        if not txt:
            continue
        hits.extend(lint_text(txt, where, rules, all_occurrences))
    hits.extend(_structure_hits(data, rules))
    hits = _dedup(hits)
    fatal = [h for h in hits if h["severity"] == "fatal"]
    warn = [h for h in hits if h["severity"] == "warn"]
    return {
        "ok": not fatal,
        "spec": rules.get("spec", "story-lint"),
        "version": rules.get("version", ""),
        "counts": {"fatal": len(fatal), "warn": len(warn), "total": len(hits)},
        "fatals": fatal,
        "warns": warn,
        "hits": hits,
    }


def lint_narrative(data: dict, rules: dict | None = None):
    """兼容旧签名：返回 (fatals, warns)，元素为 (定位, 原因) 元组，去重保序。"""
    report = lint_object(data, rules)
    fatals = [(h["where"], h["message"]) for h in report["fatals"]]
    warns = [(h["where"], h["message"]) for h in report["warns"]]
    return fatals, warns


def lint_narrative_report(data: dict, rules: dict | None = None) -> dict:
    return lint_object(data, rules)


# ---------------------------------------------------------------- 通用 JSON


def _walk(node, path="$", out=None):
    """递归取出 JSON 中所有字符串叶子（用于任意 JSON 字段检查）。"""
    out = [] if out is None else out
    if isinstance(node, str):
        out.append((path, node))
    elif isinstance(node, dict):
        for k, v in node.items():
            _walk(v, "%s.%s" % (path, k), out)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk(v, "%s[%d]" % (path, i), out)
    return out


def lint_json(data, rules: dict | None = None, all_occurrences: bool = False) -> dict:
    """检查任意 JSON 的所有字符串字段（不套用周报结构规则）。"""
    rules = _rules(rules)
    hits: list[dict] = []
    for path, txt in _walk(data):
        hits.extend(lint_text(txt, path, rules, all_occurrences))
    fatal = [h for h in hits if h["severity"] == "fatal"]
    warn = [h for h in hits if h["severity"] == "warn"]
    return {
        "ok": not fatal,
        "spec": rules.get("spec", "story-lint"),
        "version": rules.get("version", ""),
        "counts": {"fatal": len(fatal), "warn": len(warn), "total": len(hits)},
        "fatals": fatal,
        "warns": warn,
        "hits": hits,
    }


# ---------------------------------------------------------------- 输出渲染


def render_text(report: dict, title: str = "风格闸门") -> str:
    lines = ["%s · %s" % (title, report.get("target", "")) if report.get("target") else title]
    n = report["counts"]["fatal"]
    if n:
        lines.append("必改 %d 处：" % n)
        for h in report["fatals"]:
            lines.append("  [必改] %s：%s" % (h["where"], h["message"]))
    else:
        lines.append("必改 0 处")
    m = report["counts"]["warn"]
    if m:
        lines.append("待定 %d 处（人工确认可否保留）：" % m)
        for h in report["warns"]:
            lines.append("  [待定] %s：%s" % (h["where"], h["message"]))
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI


def _resolve_week(week: str) -> str:
    base = os.environ.get("STORY_LINT_WEEKLY") or os.path.join(
        REPO_ROOT, "web", "data", "weekly"
    )
    return os.path.join(base, week + ".json")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="story_lint.py",
        description="「说人话」表达纪律闸门（词表事实源：scripts/lint_rules.json）",
    )
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--week", "-w", help="查词典周报 JSON：web/data/weekly/<week>.json")
    src.add_argument("--file", "-f", help="查文件：.json 按 JSON 处理，其它按纯文本处理")
    src.add_argument("--text", "-t", help="直接检查一段文本")
    src.add_argument("--stdin", action="store_true", help="从标准输入读文本")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结构化结果")
    ap.add_argument("--all-occurrences", action="store_true", help="报告每一处出现（默认每字段每规则只报首次）")
    ap.add_argument("--no-structure", action="store_true", help="跳过周报结构规则（图表/read/标题）")
    ap.add_argument("--list-rules", action="store_true", help="打印词表构成与条数")
    ap.add_argument("--target", default="", help="结果中的目标标签（默认取输入来源）")
    args = ap.parse_args(argv)

    rules = load_rules()

    if args.list_rules:
        for key, grp in (rules.get("lexicon") or {}).items():
            n = len(grp.get("items") or []) or 1
            print("%-14s %-6s %-10s %d 条" % (key, grp.get("severity"), grp.get("label"), n))
        return 0

    target = args.target

    if args.week:
        path = _resolve_week(args.week)
        target = target or args.week
        if not os.path.exists(path):
            print("找不到叙事 JSON：%s" % path, file=sys.stderr)
            return 2
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        report = (
            lint_json(data, rules, args.all_occurrences)
            if args.no_structure
            else lint_object(data, rules, args.all_occurrences)
        )
    elif args.file:
        path = args.file
        target = target or os.path.basename(path)
        if not os.path.exists(path):
            print("找不到文件：%s" % path, file=sys.stderr)
            return 2
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        if path.lower().endswith(".json"):
            data = json.loads(raw)
            looks_weekly = isinstance(data, dict) and (
                "threads" in data or "lead" in data
            )
            report = (
                lint_object(data, rules, args.all_occurrences)
                if looks_weekly and not args.no_structure
                else lint_json(data, rules, args.all_occurrences)
            )
        else:
            report = _report_from_hits(lint_text(raw, "text", rules, args.all_occurrences), rules)
    elif args.text is not None or args.stdin:
        raw = args.text if args.text is not None else sys.stdin.read()
        report = _report_from_hits(lint_text(raw, "text", rules, args.all_occurrences), rules)
    else:
        ap.print_help()
        return 2

    report["target"] = target
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report, "风格闸门"))
    return 0 if report["ok"] else 1


def _report_from_hits(hits: list[dict], rules: dict) -> dict:
    fatal = [h for h in hits if h["severity"] == "fatal"]
    warn = [h for h in hits if h["severity"] == "warn"]
    return {
        "ok": not fatal,
        "spec": rules.get("spec", "story-lint"),
        "version": rules.get("version", ""),
        "counts": {"fatal": len(fatal), "warn": len(warn), "total": len(hits)},
        "fatals": fatal,
        "warns": warn,
        "hits": hits,
    }


if __name__ == "__main__":
    sys.exit(main())
