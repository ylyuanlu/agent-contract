#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L1 校验引擎 —— 发现框架自身的漂移。

本文件属于 L1 机制层，**不得出现任何项目名或技术栈标识**。
内置检查是通用的；项目特定检查通过配置以插件形式加载。

内置检查（按序执行）：
    drift     事实是否随源码变化（重跑抽取并比对）
    evidence  规则引用的指针是否仍然有效
    contract  客户端调用与服务端路由是否对得上
    sync      加载点是否与真源一致
    budget    加载点体积是否超限

用法：
    python3 engine/verify.py <project-config.json> [--quiet]
"""

import importlib.util
import json
import os
import re
import subprocess
import sys

ENGINE_VERSION = "1.0.0"


class Report:
    """收集检查结果。fail 阻断交付，warn 不阻断。"""

    def __init__(self):
        self.ok = []
        self.warn = []
        self.fail = []

    def passed(self, msg):
        self.ok.append(msg)

    def warning(self, msg):
        self.warn.append(msg)

    def failed(self, msg):
        self.fail.append(msg)

    @property
    def exit_code(self):
        return 1 if self.fail else 0


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


# ---------------------------------------------------------------- 事实加载

def load_facts(facts_dir):
    """按 kind 归组加载事实。

    返回 {kind: [doc, ...]}。同 kind 多 scope 时保留全部，供契约比对配对。
    """
    out = {}
    if not os.path.isdir(facts_dir):
        return out
    for fn in sorted(os.listdir(facts_dir)):
        if not fn.endswith(".json"):
            continue
        try:
            doc = load_json(os.path.join(facts_dir, fn))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and "kind" in doc:
            out.setdefault(doc["kind"], []).append(doc)
    return out


# ---------------------------------------------------------------- drift

def check_drift(ctx, rep):
    """重跑抽取器，与已落盘事实比对。

    抽取器是事实层的唯一写入者，所以"重跑结果 != 已落盘内容"即漂移。
    """
    cfg_path = ctx["config_path"]
    engine_dir = os.path.dirname(os.path.abspath(__file__))
    before = {}
    fdir = ctx["facts_dir"]
    if os.path.isdir(fdir):
        for fn in sorted(os.listdir(fdir)):
            if fn.endswith(".json"):
                before[fn] = read_text(os.path.join(fdir, fn))

    r = subprocess.run([sys.executable, os.path.join(engine_dir, "extract.py"), cfg_path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        rep.failed("抽取器执行失败：%s" % (r.stderr.strip() or r.stdout.strip())[:400])
        return

    after = {}
    for fn in sorted(os.listdir(fdir)):
        if fn.endswith(".json"):
            after[fn] = read_text(os.path.join(fdir, fn))

    drift = []
    for fn in sorted(set(before) | set(after)):
        if fn not in before:
            drift.append("新增 %s" % fn)
        elif fn not in after:
            drift.append("消失 %s" % fn)
        elif before[fn] != after[fn]:
            drift.append("内容变化 %s" % fn)

    if drift:
        rep.failed("事实漂移 %d 处（需重新提交事实层）：%s"
                   % (len(drift), ", ".join(drift[:8])))
    else:
        rep.passed("事实层与源码一致（%d 份）" % len(after))


# ---------------------------------------------------------------- evidence

EVIDENCE_RE = re.compile(r"^evidence:\s*(.+)$", re.MULTILINE)
HEADING_RE = re.compile(r"^(#{2,3})\s+(.+)$", re.MULTILINE)


def _rule_blocks(text):
    """把规则文档切成 (标题, 正文) 块。"""
    blocks = []
    marks = [(m.start(), m.group(2).strip()) for m in HEADING_RE.finditer(text)]
    for i, (pos, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        blocks.append((title, text[pos:end]))
    return blocks


def _resolve_pointer(ctx, ptr, classes_index):
    """校验单个 evidence 指针。

    支持三种形式：
        Class#member          成员引用，查 classes 事实
        facts/xxx.json#key    事实文件引用
        path/to/File.java     源文件引用
    返回 None 表示有效，否则返回错误描述。
    """
    ptr = ptr.strip()

    if ptr.startswith("facts/"):
        fp = os.path.join(ctx["project_root"], ptr.split("#")[0])
        if not os.path.isfile(fp):
            return "指向不存在的事实文件 %s" % ptr
        return None

    if "#" in ptr and re.match(r"^[A-Z]\w*$", ptr.split("#")[0]):
        cls, member = ptr.split("#", 1)
        info = classes_index.get(cls)
        if info is None:
            return "引用了未抽取的类 %s" % cls
        if not info.get("exists"):
            return "引用了不存在的类 %s" % cls
        if member:
            members = set(info.get("members") or [])
            if members and member not in members:
                return "引用了 %s 中不存在的成员 %s" % (cls, member)
        return None

    if "/" in ptr or ptr.endswith((".java", ".js", ".py", ".ts", ".yml", ".yaml", ".xml")):
        fp = os.path.join(ctx["project_root"], ptr.split("#")[0].split(":")[0])
        if not os.path.exists(fp):
            return "指向不存在的文件 %s" % ptr
        return None

    if ptr in classes_index and not classes_index[ptr].get("exists"):
        return "引用了不存在的类 %s" % ptr
    return None


def check_evidence(ctx, rep):
    """校验规则层每条规则的 evidence 指针。"""
    rdir = ctx["rules_dir"]
    if not os.path.isdir(rdir):
        rep.warning("规则目录不存在：%s" % rdir)
        return

    skip = set(ctx.get("rule_files_skip", []))
    classes_index = {}
    for doc in ctx["facts"].get("classes", []):
        for it in doc.get("items", []):
            classes_index[it["name"]] = it

    total = 0
    broken = []
    missing = []
    for fn in sorted(os.listdir(rdir)):
        if not fn.endswith(".md") or fn in skip:
            continue
        text = read_text(os.path.join(rdir, fn))
        for title, body in _rule_blocks(text):
            if title.lower() in ("演进记录", "references", "目录"):
                continue
            m = EVIDENCE_RE.search(body)
            if not m:
                missing.append("%s / %s" % (fn, title))
                continue
            total += 1
            err = _resolve_pointer(ctx, m.group(1), classes_index)
            if err:
                broken.append("%s / %s：%s" % (fn, title, err))

    for b in broken:
        rep.failed("规则指针失效 —— %s" % b)
    for m in missing:
        rep.warning("规则缺少 evidence 指针 —— %s" % m)
    if not broken and not missing:
        rep.passed("规则层 %d 条指针全部有效" % total)


# ---------------------------------------------------------------- contract

def _norm_path(p):
    """归一化路径：模板变量与路径参数统一成 {}，压缩斜杠。"""
    p = re.sub(r"\$\{[^}]+\}", "{}", p)
    p = re.sub(r"\{[^}]*\}", "{}", p)
    return re.sub(r"/+", "/", p).rstrip("/")


def check_contract(ctx, rep):
    """客户端调用 vs 服务端路由。

    配置项：
        contract  { "client_scope": "frontend", "server_scope": "backend",
                    "url_prefix": "api/", "ignore_modules": ["auth"],
                    "extra_prefixes": ["/app"] }
    """
    cfg = ctx.get("contract")
    if not cfg:
        rep.warning("未配置 contract，跳过契约比对")
        return

    client_scope = cfg.get("client_scope", "frontend")
    server_scope = cfg.get("server_scope", "backend")
    prefix = cfg.get("url_prefix", "api/")
    ignore = set(cfg.get("ignore_modules", []))
    extras = cfg.get("extra_prefixes", [])

    literals = []
    for doc in ctx["facts"].get("api_literals", []):
        if doc.get("scope") == client_scope:
            literals.extend(doc.get("items", []))

    routes = {}
    for doc in ctx["facts"].get("routes", []):
        if doc.get("scope") != server_scope:
            continue
        for r in doc.get("items", []):
            routes.setdefault(r.get("module"), set()).add(_norm_path(r["path"]))

    if not literals or not routes:
        rep.warning("缺少 api_literals 或 routes 事实，跳过契约比对")
        return

    mismatched = []
    skipped_unknown = 0
    for it in literals:
        u = _norm_path(it["url"]).lstrip("/")
        if not u.startswith(prefix):
            continue
        rest = u[len(prefix):]          # 去掉 "api/" 之类的前缀
        parts = rest.split("/")
        if len(parts) < 2:
            continue
        module, tail = parts[0], "/" + "/".join(parts[1:])
        if module in ignore or module not in routes:
            skipped_unknown += 1
            continue
        cand = routes[module]
        if tail in cand:
            continue
        # 少数服务端在类级映射里带额外前缀（如 /app）
        if any(p.replace(extra, "", 1) == tail for p in cand for extra in extras):
            continue
        mismatched.append({"url": it["url"], "module": module,
                           "expected": tail, "file": it.get("file")})

    out = os.path.join(ctx["facts_dir"], "contract-mismatch.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({
            "note": "客户端调用了在服务端找不到的路由。既有不一致，非本次引入。",
            "total": len(mismatched),
            "skipped_unknown_module": skipped_unknown,
            "items": mismatched,
        }, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")

    if mismatched:
        rep.warning("契约不一致 %d 条（已记录到 facts/contract-mismatch.json）"
                    % len(mismatched))
    else:
        rep.passed("客户端调用与服务端路由完全一致（跳过 %d 条模块不在本仓的调用）"
                   % skipped_unknown)


# ---------------------------------------------------------------- sync

def check_sync(ctx, rep):
    """加载点是否与真源一致。

    直接调用引擎自带的同步器（--check 模式），项目无需提供脚本。
    """
    cfg = ctx.get("sync")
    if not cfg:
        rep.warning("未配置 sync，跳过加载点检查")
        return
    engine_dir = os.path.dirname(os.path.abspath(__file__))
    script = os.path.join(engine_dir, "sync.py")
    r = subprocess.run([sys.executable, script, ctx["config_path"], "--check"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        rep.failed("加载点与真源不一致：%s" % (r.stdout.strip() or r.stderr.strip())[:300])
    else:
        rep.passed(r.stdout.strip() or "加载点与真源一致")


# ---------------------------------------------------------------- budget

def check_budget(ctx, rep):
    """加载点体积是否超限。

    配置项：
        budget  { "dirs": [".trae/rules"], "extra_files": ["AGENTS.md"],
                  "limit_bytes": 32768 }
    """
    cfg = ctx.get("budget")
    if not cfg:
        return
    limit = cfg.get("limit_bytes", 32768)
    total = 0
    for d in cfg.get("dirs", []):
        p = os.path.join(ctx["project_root"], d)
        if not os.path.isdir(p):
            continue
        for fn in os.listdir(p):
            fp = os.path.join(p, fn)
            if os.path.isfile(fp):
                total += os.path.getsize(fp)
    for f in cfg.get("extra_files", []):
        p = os.path.join(ctx["project_root"], f)
        if os.path.isfile(p):
            total += os.path.getsize(p)

    if total > limit:
        rep.failed("加载点体积 %d B 超过上限 %d B" % (total, limit))
    else:
        rep.passed("加载点体积 %d B / %d B" % (total, limit))


# ---------------------------------------------------------------- 插件

def run_plugins(ctx, rep):
    """加载并执行项目特定检查插件。

    配置项：
        checks  [ {"module": "agent/checks/hallucination.py", "options": {...}}, ... ]

    插件须暴露 run(ctx, options) -> list[(level, message)]，level ∈ ok/warn/fail
    """
    for spec in ctx.get("checks", []):
        path = os.path.join(ctx["project_root"], spec["module"])
        if not os.path.isfile(path):
            rep.failed("检查插件不存在：%s" % spec["module"])
            continue
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            mspec = importlib.util.spec_from_file_location(name, path)
            mod = importlib.util.module_from_spec(mspec)
            mspec.loader.exec_module(mod)
            results = mod.run(ctx, spec.get("options") or {})
        except Exception as e:
            rep.failed("检查插件 %s 执行失败：%s" % (spec["module"], e))
            continue
        for level, msg in results or []:
            {"ok": rep.passed, "warn": rep.warning, "fail": rep.failed}.get(
                level, rep.warning)(msg)


# ---------------------------------------------------------------- main

BUILTIN = [
    ("drift", check_drift),
    ("evidence", check_evidence),
    ("contract", check_contract),
    ("sync", check_sync),
    ("budget", check_budget),
]


def main():
    if len(sys.argv) < 2:
        print("用法: python3 engine/verify.py <project-config.json> [--quiet]")
        return 2
    quiet = "--quiet" in sys.argv
    cfg_path = os.path.abspath(sys.argv[1])
    cfg = load_json(cfg_path)

    project_root = os.path.dirname(cfg_path)
    if "root" in cfg:
        project_root = os.path.abspath(os.path.join(project_root, cfg["root"]))

    ctx = dict(cfg)
    ctx.update({
        "config_path": cfg_path,
        "project_root": project_root,
        "facts_dir": os.path.join(project_root, cfg.get("facts_dir", "facts")),
        "rules_dir": os.path.join(project_root, cfg.get("rules_dir", "rules")),
        "facts": load_facts(os.path.join(project_root, cfg.get("facts_dir", "facts"))),
    })

    rep = Report()
    print("=" * 72)
    print("校验引擎 v%s · 项目 %s" % (ENGINE_VERSION, cfg.get("name", "?")))
    print("=" * 72)

    for name, fn in BUILTIN:
        if not quiet:
            print("\n[%s]" % name)
        try:
            fn(ctx, rep)
        except Exception as e:
            rep.failed("内置检查 %s 异常：%s" % (name, e))

    if cfg.get("checks"):
        if not quiet:
            print("\n[plugins]")
        run_plugins(ctx, rep)

    print("\n" + "=" * 72)
    for m in rep.ok:
        print("  OK    %s" % m)
    for m in rep.warn:
        print("  WARN  %s" % m)
    for m in rep.fail:
        print("  FAIL  %s" % m)
    print("=" * 72)
    print("结论：%d 阻断，%d 警告" % (len(rep.fail), len(rep.warn)))
    return rep.exit_code


if __name__ == "__main__":
    sys.exit(main())
