#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L1 事实查询工具 —— 按需取事实，而不是把整个事实层读进上下文。

本文件属于 L1 机制层，**不得出现任何项目名或技术栈标识**。

用法：
    python3 engine/query.py <config> kinds                 # 有哪些事实种类
    python3 engine/query.py <config> routes [scope] [模块] # 路由
    python3 engine/query.py <config> find <路径片段>        # 反查路由
    python3 engine/query.py <config> class <类名>          # 类结构
    python3 engine/query.py <config> members <类名>        # 类的成员
    python3 engine/query.py <config> modules [scope]       # 模块与基类
    python3 engine/query.py <config> stack [scope]         # 技术栈实测值
    python3 engine/query.py <config> env [scope]           # 环境约束
    python3 engine/query.py <config> literals [scope]      # 客户端调用
    python3 engine/query.py <config> mismatch [n]          # 契约不一致
    python3 engine/query.py <config> grep <关键词>          # 全文检索
"""

import json
import os
import sys


def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    root = os.path.dirname(os.path.abspath(path))
    if "root" in cfg:
        root = os.path.abspath(os.path.join(root, cfg["root"]))
    return cfg, root


def load_facts(root, cfg):
    fdir = os.path.join(root, cfg.get("facts_dir", "facts"))
    out = {}
    if not os.path.isdir(fdir):
        return out
    for fn in sorted(os.listdir(fdir)):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(fdir, fn), encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and "kind" in doc:
            out.setdefault(doc["kind"], []).append(doc)
    return out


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


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cfg, root = load_cfg(sys.argv[1])
    cmd, args = sys.argv[2], sys.argv[3:]
    facts = load_facts(root, cfg)

    if cmd == "kinds":
        for k in sorted(facts):
            n = sum(len(d.get("items", [])) for d in facts[k])
            scopes = sorted({d.get("scope", "-") for d in facts[k]})
            print("%-14s %6d 条  scope=%s" % (k, n, ",".join(scopes)))
        return 0

    if cmd == "routes":
        scope = args[0] if args else None
        module = args[1] if len(args) > 1 else None
        rs = items_of(facts, "routes", scope)
        if module:
            rs = [r for r in rs if r.get("module") == module]
        for r in rs:
            print("%-7s %-52s [%s]" % (r["method"], r["path"], r.get("module", "-")))
        print("--- 共 %d 条" % len(rs))
        return 0

    if cmd == "find":
        if not args:
            print("用法: query.py <config> find <路径片段>")
            return 1
        pat = args[0]
        # 服务端内部路径不含网关前缀，两种写法都试
        alts = {pat}
        if pat.startswith("/api/"):
            alts.add(pat[5:])
        else:
            alts.add("/api/" + pat.lstrip("/"))
        rs = [r for r in items_of(facts, "routes")
              if any(a in r["path"] or a.lstrip("/") in r["path"] for a in alts)]
        for r in rs:
            print("%-10s %-7s %-46s %s" % (r.get("module", "-"), r["method"],
                                            r["path"], r.get("file", "")))
        print("--- 共 %d 条" % len(rs))
        return 0

    if cmd in ("class", "members"):
        if not args:
            print("用法: query.py <config> %s <类名>" % cmd)
            return 1
        name = args[0]
        for it in items_of(facts, "classes"):
            if it.get("name") != name:
                continue
            if cmd == "members":
                for m in it.get("members") or []:
                    print(m)
                return 0
            print(json.dumps(it, ensure_ascii=False, indent=2))
            return 0
        print("未找到类 %s（先确认它已在配置的 base_classes 中）" % name)
        return 1

    if cmd == "modules":
        scope = args[0] if args else None
        for it in items_of(facts, "tree", scope):
            bases = it.get("bases") or {}
            print("%-14s %s" % (it["name"],
                                " ".join("%s=%s" % (k, v) for k, v in sorted(bases.items()))))
        return 0

    if cmd in ("stack", "env"):
        scope = args[0] if args else None
        for it in items_of(facts, cmd, scope):
            v = it.get("value")
            s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
            if len(s) > 160:
                s = s[:160] + " …"
            print("%-28s %s" % (it["key"], s))
        return 0

    if cmd == "literals":
        scope = args[0] if args else None
        ls = items_of(facts, "api_literals", scope)
        for it in ls:
            print(it["url"])
        print("--- 共 %d 条" % len(ls))
        return 0

    if cmd == "mismatch":
        p = os.path.join(root, cfg.get("facts_dir", "facts"), "contract-mismatch.json")
        if not os.path.isfile(p):
            print("无契约不一致记录（先运行校验）")
            return 0
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        n = int(args[0]) if args and args[0].isdigit() else 40
        for it in d.get("items", [])[:n]:
            print("%-58s -> %s" % (it["url"], it.get("expected", "")))
        print("--- 共 %d 条不一致" % d.get("total", 0))
        return 0

    if cmd == "grep":
        if not args:
            print("用法: query.py <config> grep <关键词>")
            return 1
        fdir = os.path.join(root, cfg.get("facts_dir", "facts"))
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

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
