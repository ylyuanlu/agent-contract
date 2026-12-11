#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
事实查询 —— 按需取事实，而不是把整个事实层读进上下文。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。
它只认事实的通用结构（kind / scope / items），不认任何一种具体事实的语义。

用法：
    python core/query.py <project.json> kinds                 # 有哪些事实种类
    python core/query.py <project.json> items <kind> [scope]   # 列出某类事实
    python core/query.py <project.json> find <kind> <片段>     # 在某类事实里找
    python core/query.py <project.json> grep <关键词>           # 全文检索
    python core/query.py <project.json> mismatch [n]           # 比对台账
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import
from core.context import build_context, load_facts  # noqa: E402

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩
console.enable_utf8_output()

# 展示一条事实时优先取的标识字段，按顺序尝试。
IDENT_FIELDS = ("path", "url", "name", "key", "file")


def _cfg_path(path):
    return os.path.abspath(path)


def docs_of(facts, kind, scope=None):
    ds = facts.get(kind, [])
    if scope:
        ds = [d for d in ds if d.get("scope") == scope]
    return ds


def items_of(facts, kind, scope=None):
    out = []
    for d in docs_of(facts, kind, scope):
        out.extend(d.get("items", []))
    return out


def _identify(it):
    """给一条事实挑一个可读的标识。"""
    for f in IDENT_FIELDS:
        v = it.get(f)
        if v:
            return str(v)
    return json.dumps(it, ensure_ascii=False)[:120]


def _extra(it):
    """标识之外的补充信息：方法、成员等。"""
    bits = []
    if it.get("method"):
        bits.append(str(it["method"]))
    if it.get("value") is not None:
        v = it["value"]
        bits.append(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)[:60])
    if it.get("file"):
        bits.append(str(it["file"]))
    return "  ".join(bits)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cfg = _cfg_path(sys.argv[1])
    cmd, args = sys.argv[2], sys.argv[3:]
    ctx = build_context(cfg)
    facts = load_facts(ctx["facts_dir"])

    if cmd == "kinds":
        for k in sorted(facts):
            n = sum(len(d.get("items", [])) for d in facts[k])
            scopes = sorted({d.get("scope", "-") for d in facts[k]})
            print("%-14s %6d 条  scope=%s" % (k, n, ",".join(scopes)))
        return 0

    if cmd == "items":
        if not args:
            print("用法: query.py <config> items <kind> [scope]")
            return 1
        kind = args[0]
        scope = args[1] if len(args) > 1 else None
        if kind not in facts:
            print("没有 %s 这类事实（cli.py query kinds 看全部）" % kind)
            return 1
        for it in items_of(facts, kind, scope):
            print("%-56s %s" % (_identify(it), _extra(it)))
        print("--- 共 %d 条" % len(items_of(facts, kind, scope)))
        return 0

    if cmd == "find":
        if len(args) < 2:
            print("用法: query.py <config> find <kind> <片段>")
            return 1
        kind, pat = args[0], args[1]
        if kind not in facts:
            print("没有 %s 这类事实（cli.py query kinds 看全部）" % kind)
            return 1
        hit = []
        for it in items_of(facts, kind):
            blob = json.dumps(it, ensure_ascii=False)
            if pat in blob:
                hit.append(it)
        for it in hit:
            print("%-56s %s" % (_identify(it), _extra(it)))
        print("--- 共 %d 条命中" % len(hit))
        return 0

    if cmd == "grep":
        if not args:
            print("用法: query.py <config> grep <关键词>")
            return 1
        fdir = ctx["facts_dir"]
        hit = 0
        for fn in sorted(os.listdir(fdir)):
            if not fn.endswith(".json"):
                continue
            with open(os.path.join(fdir, fn), encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f, 1):
                    if args[0] in line:
                        print("%s:%d: %s" % (fn, i, line.strip()[:160]))
                        hit += 1
                        if hit >= 30:
                            print("--- 已截断")
                            return 0
        print("--- 共 %d 处" % hit)
        return 0

    if cmd == "mismatch":
        p = os.path.join(ctx["ledger_dir"], "contract-mismatch.json")
        if not os.path.isfile(p):
            print("无比对记录（先运行校验）")
            return 0
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        n = int(args[0]) if args and args[0].isdigit() else 40
        total = 0
        for c in d.get("comparisons", []):
            items = c.get("items", [])
            total += c.get("total", len(items))
            print("[%s] %d 条不一致" % (c.get("name", "?"), c.get("total", len(items))))
            for it in items[:n]:
                print("  %-52s -> %s" % (it.get("path", ""), it.get("expected", "")))
        print("--- 共 %d 条不一致" % total)
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
