#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agent-contract 唯一入口。

    python cli.py init   <目标目录>        从 template/ 生成空项目层
    python cli.py extract [project.json]   抽取事实
    python cli.py check   [project.json]   门禁校验（gate/evidence/drift/contract/projection/budget）
                             [--skip a,b]   跳过指定检查模块
    python cli.py project [project.json]   真源 → agent 加载点
    python cli.py query   <子命令> [参数]   按需查事实
    python cli.py audit   [project.json]   退役审计（清单 + 机器可判的退役候选）
    python cli.py retest  <约束ID> [配置]   删除测试：干跑摘掉一条约束，看是否退化
    python cli.py selftest [配置]           负样例自检：证明 enforcer 真的会拦
    python cli.py retire  <约束ID> [配置]   退役：默认干跑；--apply 人工确认后事务化执行
    python cli.py protect [配置]            记录受保护路径基线
    python cli.py selfcheck                自检契约层自身（无技术栈标识）
    python cli.py version                  打印契约层版本（安装器以此为准）

上面写的是 `python`——Windows 上它是这个命令名，POSIX 上是 `python3`，
两个名字都装得上。

未给配置时按序查找：.agent-contract/project.json、agent.config.json、project.json。
"""

import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

# realpath 而不是 abspath：安装后入口常以软链形式出现（versions/<ver> 的
# current 链接、装到 PATH 上的 agentc），abspath 不解析软链，会把 ROOT 算成
# 软链所在目录，进而找不到 check/ core/。
ROOT = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, ROOT)

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import

from core.context import (Report, block_id, block_spans, build_context,
                          content_files, iter_blocks, parse_fields,
                          read_text)  # noqa: E402

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩。
# 必须在任何 print 之前做，且要连环境变量一起设——子进程是新解释器。
console.enable_utf8_output()

CONFIG_CANDIDATES = (
    os.path.join(".agent-contract", "project.json"),
    "agent.config.json",
    "project.json",
)

CHECK_MODULES = ("drift", "gate", "enforcer", "evidence", "knowledge", "contract",
                 "projection", "protected", "budget", "validation")


def find_config(explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    for c in CONFIG_CANDIDATES:
        p = os.path.join(os.getcwd(), c)
        if os.path.isfile(p):
            return p
    return None


def _load_check(name):
    path = os.path.join(ROOT, "check", name + ".py")
    spec = importlib.util.spec_from_file_location("check_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_plugins(ctx, rep):
    """项目层自定义检查。

    插件可归因到具体约束（返回 3 元组），归因结果落进 ctx，
    供删除测试判断"这条约束还在不在产生信号"。
    """
    from core.plugins import run_all
    attributed = run_all(ctx, rep)
    ctx["plugin_attributed"] = attributed
    return attributed


# ---------------------------------------------------------------- 子命令

def cmd_init(args):
    if not args:
        print("用法: cli.py init <目标目录>")
        return 2
    # 以 - 开头的一律不当目录名：曾经 `init --help` 会真的建出一个 `--help/` 目录。
    if args[0].startswith("-"):
        print("用法: cli.py init <目标目录>")
        print("（%s 不是目录名，未做任何改动）" % args[0])
        return 2
    dest = os.path.abspath(args[0])
    src = os.path.join(ROOT, "template")
    if os.path.isdir(dest) and os.listdir(dest):
        print("目标目录非空，拒绝覆盖：%s" % dest)
        return 1
    os.makedirs(dest, exist_ok=True)
    shutil.copytree(src, dest, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print("已生成项目层骨架：%s" % dest)
    print("下一步：先跑 agentc project && agentc check 确认链路，")
    print("        再填 project.json 的 adapters 与 root，然后 agentc extract")
    return 0


def cmd_extract(args):
    cfg = find_config(args[0] if args else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    return subprocess.call([sys.executable, os.path.join(ROOT, "core", "extract.py"), cfg])


def cmd_project(args):
    cfg = find_config(args[0] if args else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    from core import project
    from projectors import registry
    ctx = build_context(cfg)
    try:
        hs = registry.hosts(ctx)
    except RuntimeError as e:
        print("ERROR: %s" % e)
        return 1

    total_written = total_cleaned = total_pts = 0
    for name, opts in hs:
        try:
            proj = registry.load(name)
        except RuntimeError as e:
            print("ERROR: %s" % e)
            return 1
        try:
            outs = project.collect(proj, ctx, opts)
        except RuntimeError as e:
            print("ERROR: %s" % e)
            return 1
        written, cleaned, total = project.apply(ctx, outs, host=name)
        total_written += written
        total_cleaned += cleaned
        total_pts += total
        print("投影 %s：更新 %d 个，清理 %d 个，共 %d 个加载点"
              % (name, written, cleaned, total))

    print("投影完成：共更新 %d 个，清理 %d 个，%d 个加载点"
          % (total_written, total_cleaned, total_pts))
    return 0


def cmd_query(args):
    if not args:
        print("用法: cli.py query <子命令> [参数]")
        return 2
    if len(args) >= 2 and os.path.isfile(args[1]):
        cfg, rest = args[1], args[:1] + args[2:]
    else:
        cfg, rest = find_config(None), args
    if not cfg:
        print("未找到项目配置")
        return 2
    return subprocess.call([sys.executable, os.path.join(ROOT, "core", "query.py"), cfg] + rest)


def _parse_check_args(args):
    """拆出校验命令的参数。

    返回 (quiet, skip_modules, config_hint, run_validation)。
    --skip a,b      跳过指定检查模块
    --skip=a,b      同上
    --validate      显式运行 validation 验收命令（默认跳过，避免每次 check 编译）
    """
    quiet = False
    skip = set()
    cfg_hint = None
    run_validation = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--quiet":
            quiet = True
        elif a == "--validate":
            run_validation = True
        elif a == "--skip":
            i += 1
            if i < len(args):
                skip.update(x.strip() for x in args[i].split(",") if x.strip())
        elif a.startswith("--skip="):
            skip.update(x.strip() for x in a.split("=", 1)[1].split(",") if x.strip())
        elif not a.startswith("-"):
            cfg_hint = a
        i += 1
    return quiet, skip, cfg_hint, run_validation


def _report_path(ctx):
    """校验结果落盘位置。在项目层的 ledger/ 下，与其它台账同处。"""
    return os.path.join(ctx["ledger_dir"], "check-report.json")


def _write_report(ctx, rep):
    """把结构化校验结果落盘。

    删除测试靠比较前后两份结果判断"退化"，靠解析终端输出不可靠。
    落盘后，判据是数据而不是文本。
    """
    path = _report_path(ctx)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({
            "fail": len(rep.fail),
            "warn": len(rep.warn),
            "findings": rep.findings,
        }, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def _read_report(ctx):
    """读回上一次校验结果。读不到返回 None。"""
    path = _report_path(ctx)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _selftest_records(ctx):
    """运行负样例自检；失败不抛异常，返回一条 fail 记录以便报告。"""
    try:
        from core import selftest as selftest_mod
        return selftest_mod.verify(ctx)
    except Exception as e:
        return [{"name": "?", "constraints": [], "status": "fail",
                 "reason": str(e), "negative": None, "positive": None}]


def _enforce_selftest_on_changes(ctx, rep):
    """新写/修改的约束、或被修改的插件，必须先通过负样例自检。

    返回 (pending_cids, pending_plugins)：本次未通过、需要挂起的对象。
    首跑（无 constraints.json）视为存量基线，不追溯拦截。
    """
    from core import ledger, selftest as selftest_mod
    state = ledger.load_state(ctx)
    if state is None:
        return set(), set()
    current = ledger.collect_constraints(ctx)
    changed = set(ledger.new_or_changed(current, state))
    current_plugins = ledger.collect_plugins(ctx)
    changed_plugins = set(ledger.new_or_changed_plugins(current_plugins, state))

    required = set()
    for cid, info in current.items():
        enforcer = info.get("enforcer")
        if not enforcer or enforcer == "人工":
            continue
        if cid in changed or enforcer in changed_plugins:
            required.add(cid)
    if not required:
        return set(), set()

    records = _selftest_records(ctx)
    st_map = selftest_mod.status_by_constraint(records)
    pending_cids = set()
    pending_plugins = set()
    for cid in sorted(required):
        info = current.get(cid) or {}
        enforcer = info.get("enforcer")
        if st_map.get(cid) == "verified":
            continue
        detail = ""
        for r in records:
            if cid in (r.get("constraints") or []):
                detail = r.get("reason") or r.get("status") or ""
                break
        why = ("本次新写/修改" if cid in changed
               else "插件 %s 内容已变更" % enforcer)
        rep.failed(
            "[selftest] 约束 %s 为%s且由插件 %s 执行，但未通过负样例自检（%s）"
            "——请为插件提供 SELFTEST 负样例并运行 agentc selftest"
            % (cid, why, enforcer, detail or "未验证"), cid, "defect")
        pending_cids.add(cid)
        pending_plugins.add(enforcer)
    return pending_cids, pending_plugins


def cmd_check(args):
    quiet, skip, cfg_hint, run_validation = _parse_check_args(args)
    cfg = find_config(cfg_hint)
    if not cfg:
        print("未找到项目配置")
        return 2

    ctx = build_context(cfg)
    rep = Report()
    print("=" * 72)
    print("agent-contract 校验 · 项目 %s" % ctx.get("name", "?"))
    print("=" * 72)

    for name in CHECK_MODULES:
        if name in skip:
            if not quiet:
                print("\n[%s] 已跳过（--skip）" % name)
            continue
        if name == "validation" and not run_validation:
            if not quiet:
                print("\n[validation] 已跳过（默认；加 --validate 运行验收命令）")
            rep.skipped("[validation] 默认跳过（加 --validate 运行验收命令）")
            continue
        if not quiet:
            print("\n[%s]" % name)
        try:
            _load_check(name).run(ctx, rep)
        except Exception as e:
            rep.failed("检查 %s 异常：%s" % (name, e))

    if ctx.get("checks"):
        if not quiet:
            print("\n[plugins]")
        _run_plugins(ctx, rep)

    pending_cids, pending_plugins = _enforce_selftest_on_changes(ctx, rep)

    from core import ledger
    ledger.sync_after_check(ctx, rep, pending_cids=pending_cids,
                            pending_plugins=pending_plugins)

    print("\n" + "=" * 72)
    for m in rep.ok:
        print("  OK    %s" % m)
    for m in rep.warn:
        print("  WARN  %s" % m)
    for m in rep.fail:
        print("  FAIL  %s" % m)
    for m in rep.notice:
        print("  SKIP  %s" % m)
    print("=" * 72)
    print("结论：%d 阻断，%d 警告" % (len(rep.fail), len(rep.warn)))

    _write_report(ctx, rep)
    return rep.exit_code


def cmd_audit(args):
    """退役审计：只出清单，不动规则文件。流程见 AUDIT.md。"""
    plain = [a for a in args if not a.startswith("-")]
    fail_on_candidates = "--fail-on-candidates" in args
    cfg = find_config(plain[0] if plain else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    ctx = build_context(cfg)

    no_failure = []
    no_retire = []
    weak = []
    expired = []
    expired_knowledge = []
    no_trigger = []
    blocks = []

    d = ctx["rules_dir"]
    if os.path.isdir(d):
        for fn in content_files(d, ctx.get("rule_files_skip")):
            for title, body in iter_blocks(read_text(os.path.join(d, fn))):
                f = parse_fields(body)
                if not f.get("statement"):
                    continue
                ref = "%s / %s" % (fn, title)
                blocks.append({"id": block_id(title), "file": fn,
                               "title": title, "fields": f, "ref": ref})
                if not f.get("failure_mode"):
                    no_failure.append(ref)
                if not f.get("retirement_signal"):
                    no_retire.append(ref)
                if not f.get("enforcer"):
                    weak.append(ref)

    d = ctx["knowledge_dir"]
    if os.path.isdir(d):
        this_month = time.strftime("%Y-%m")
        for fn in content_files(d, ctx.get("rule_files_skip")):
            for title, body in iter_blocks(read_text(os.path.join(d, fn))):
                fields = parse_fields(body)
                if not fields.get("claim"):
                    continue
                if not fields.get("trigger"):
                    no_trigger.append("%s / %s" % (fn, title))
                exp = fields.get("expires")
                if exp and exp < this_month:
                    expired.append("%s / %s（%s）" % (fn, title, exp))
                    expired_knowledge.append({
                        "id": block_id(title) or title,
                        "file": fn,
                        "title": title,
                        "expires": exp,
                        "reason": "knowledge_expired",
                    })

    # ---- 机器可判的退役候选 ----
    from core import ledger, selftest as selftest_mod
    state = ledger.load_state(ctx) or {}
    state_map = state.get("constraints") or {}
    report = _read_report(ctx) or {}

    evidence_invalid = {}
    for f in report.get("findings", []):
        cid = f.get("constraint")
        msg = f.get("message", "")
        if cid and f.get("level") == "fail" and msg.startswith("[evidence] 约束"):
            evidence_invalid.setdefault(cid, []).append(msg)

    st_records = _selftest_records(ctx)
    st_map = selftest_mod.status_by_constraint(st_records)

    candidates = {}
    notes = []

    def add_candidate(cid, file, title, reason, detail=""):
        c = candidates.setdefault(cid, {
            "id": cid, "file": file, "title": title,
            "reasons": [], "details": []})
        if reason not in c["reasons"]:
            c["reasons"].append(reason)
        if detail and detail not in c["details"]:
            c["details"].append(detail)

    if ledger.load_state(ctx) is None:
        notes.append("尚无历史评估记录（ledger/%s 不存在）：连续两季判据数据不足"
                     % ledger.STATE_FILE)

    now = datetime.now(timezone.utc)
    for b in blocks:
        cid = b["id"]
        if not cid:
            continue
        if cid in evidence_invalid:
            add_candidate(cid, b["file"], b["title"], "evidence_invalid",
                          "；".join(evidence_invalid[cid]))
        st = state_map.get(cid)
        zero_two_quarters = False
        if st and st.get("status") == "active" and st.get("first_seen"):
            try:
                dt = datetime.strptime(st["first_seen"], "%Y-%m-%dT%H:%M:%SZ")
                dt = dt.replace(tzinfo=timezone.utc)
                age = (now - dt).total_seconds() / 86400.0
            except ValueError:
                age = None
            if age is not None and age >= ledger.TWO_QUARTERS_DAYS:
                if st.get("evaluation_count", 0) <= 0:
                    notes.append("%s（%s）：数据不足 —— 两季窗口内无评估记录"
                                 % (cid, b["ref"]))
                elif st.get("enforce_total", 0) == 0:
                    zero_two_quarters = True
                    add_candidate(
                        cid, b["file"], b["title"], "no_enforce_2q",
                        "自 %s 起评估 %d 次、enforce 0 次"
                        % (st.get("first_seen"), st.get("evaluation_count", 0)))
        if zero_two_quarters and not b["fields"].get("enforcer"):
            add_candidate(cid, b["file"], b["title"], "no_enforcer",
                          "无 enforcer 且两季零命中")
        status = st_map.get(cid)
        if status and status != "verified":
            add_candidate(cid, b["file"], b["title"], "enforcer_unverified",
                          "插件自检状态：%s" % status)

    def _norm_text(s):
        return "".join(ch for ch in (s or "").lower() if ch.isalnum())

    for field_name, reason in (("statement", "duplicate_statement"),
                               ("failure_mode", "duplicate_failure_mode")):
        groups = {}
        for b in blocks:
            if not b["id"]:
                continue
            key = _norm_text(b["fields"].get(field_name))
            if key:
                groups.setdefault(key, []).append(b)
        for group in groups.values():
            if len(group) < 2:
                continue
            ids = [g["id"] for g in group]
            for g in group:
                others = [x for x in ids if x != g["id"]]
                add_candidate(g["id"], g["file"], g["title"], reason,
                              "%s 与 %s 完全相同" % (field_name, "、".join(others)))

    enforce_stats = []
    for cid, st in sorted(state_map.items()):
        if st.get("status") == "active" and st.get("enforce_total", 0) > 0:
            enforce_stats.append({
                "id": cid,
                "file": st.get("file", ""),
                "enforce_total": st.get("enforce_total", 0),
                "evaluation_count": st.get("evaluation_count", 0),
                "last_enforce_at": st.get("last_enforce_at"),
            })

    escalation_rules = []
    missing_provenance = []
    for b in blocks:
        if not b["id"]:
            continue
        st = state_map.get(b["id"]) or {}
        esc = b["fields"].get("escalation")
        if esc:
            escalation_rules.append({
                "id": b["id"], "file": b["file"], "title": b["title"],
                "escalation": esc,
                "enforce_total": st.get("enforce_total", 0),
            })
        if not b["fields"].get("provenance"):
            missing_provenance.append(b["id"])

    unverified = [r for r in st_records if r.get("status") != "verified"]
    payload = {
        "schema": 1,
        "at": ledger.now_iso(),
        "candidates": [candidates[k] for k in sorted(candidates)],
        "notes": notes,
        "unverified_enforcers": unverified,
        "knowledge_candidates": expired_knowledge,
        "enforce_stats": enforce_stats,
        "escalation_rules": escalation_rules,
        "missing_provenance": sorted(missing_provenance),
    }
    cpath = ledger.ledger_path(ctx, ledger.CANDIDATES_FILE)
    os.makedirs(os.path.dirname(cpath), exist_ok=True)
    with open(cpath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")

    print("=" * 72)
    print("退役审计 · %s" % ctx.get("name", "?"))
    print("=" * 72)
    for label, items, action in (
        ("缺 failure_mode（须补，否则拒收）", no_failure, "补失效模式，补不出就退役"),
        ("缺 retirement_signal（须补，否则拒收）", no_retire, "写清什么条件下该删"),
        ("无 enforcer（弱约束）", weak, "连续两季无人违反即退役"),
        ("缺 trigger（agent 不知道何时加载）", no_trigger, "补触发条件，否则等于没写"),
        ("知识已过期", expired, "复核：更新或删除"),
    ):
        print("\n%s：%d 条" % (label, len(items)))
        for i in items:
            print("  - %s" % i)

    clist = payload["candidates"]
    print("\n退役候选（机器可给依据的）：%d 条" % len(clist))
    for c in clist:
        print("  - %s（%s / %s）：%s" % (
            c["id"], c["file"], c["title"], "、".join(c["reasons"])))
        for detail in c["details"]:
            print("      %s" % detail)
    if notes:
        print("\n数据不足 / 说明：%d 条" % len(notes))
        for n in notes:
            print("  - %s" % n)
    print("\n机器统计与辅助提示：")
    if enforce_stats:
        print("  约束命中统计（enforce_total>0）：")
        for s in enforce_stats:
            print("    - %s：%d 次命中 / %d 次评估，最近 %s"
                  % (s["id"], s["enforce_total"], s["evaluation_count"],
                     s.get("last_enforce_at") or "-"))
    else:
        print("  约束命中统计：暂无 enforce 记录")
    if escalation_rules:
        hit = sum(1 for e in escalation_rules if e["enforce_total"] > 0)
        print("  escalation 约定：%d 条，其中 %d 条有命中（需人工复核是否形成新规则/例外记录）"
              % (len(escalation_rules), hit))
    if missing_provenance:
        print("  缺 provenance（来源不明）：%d 条（详见 JSON）"
              % len(missing_provenance))
    if expired_knowledge:
        print("  过期知识候选：%d 条；可用 agentc retire <ID> 退役并留记录"
              % len(expired_knowledge))
    print("\n已写入 %s。" % os.path.relpath(cpath, ctx["config_dir"]))
    print("retirement_signal 命中与被更强约束覆盖仍归人工判断，"
          "由 agentc retire <ID> 发起；处理完请运行 check 确认阻断数不上升。")
    if fail_on_candidates and (clist or expired_knowledge):
        print("\nCI 判定：存在 %d 个约束候选、%d 个过期知识候选 —— 失败"
              % (len(clist), len(expired_knowledge)))
        return 1
    return 0


def cmd_selfcheck(args):
    """自检：契约层自身是否出现技术栈标识或领域概念（CHARTER §6 的机械检查）。"""
    hits = _load_check("selfcheck").scan(ROOT)
    if not hits:
        print("自检通过：core/ check/ projectors/ schemas/ 无技术栈标识、无领域概念")
        return 0
    print("自检失败：契约层出现 %d 处技术栈标识或领域概念" % len(hits))
    for rel, line, text, token in hits:
        print("  %s:%d  [%s]  %s" % (rel, line, token, text))
    return 1


def cmd_protect(args):
    """记录受保护路径的当前指纹。之后任何改动都会被 protected 检查报出来。"""
    cfg = find_config(args[0] if args and not args[0].startswith("-") else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    ctx = build_context(cfg)
    path, count = _load_check("protected").freeze(ctx)
    print("已记录受保护路径基线：%d 个文件 → %s"
          % (count, os.path.relpath(path, ctx["config_dir"])))
    return 0


def _run_check(cfg, skip=()):
    """跑一次 check，返回 (退出码, 结构化结果)。

    结果从落盘的报告读，不解析终端输出——文本会随措辞变化，数据不会。
    """
    cmd = [sys.executable, os.path.join(ROOT, "cli.py"), "check", cfg, "--quiet"]
    if skip:
        cmd.append("--skip=" + ",".join(skip))
    # 固定按 UTF-8 解码：不用 text=True 的默认行为（走系统 locale），
    # 否则 Windows 的非 UTF-8 locale 下解不出中文输出，会抛
    # UnicodeDecodeError——删除测试直接崩在读结果这一步。
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    ctx = build_context(cfg)
    report = _read_report(ctx)
    if report is None:
        return None, None
    return proc.returncode, report


def _other_problems(report, cid):
    """报告里不归因到这条约束的问题数（阻断与警告分别计）。

    归因到 cid 的问题单独统计——它们是"这条约束正在拦真实问题"的证据，
    摘掉约束后它们会消失，不能算成"别的变差了"。
    """
    fail = warn = 0
    for f in report.get("findings", []):
        if f.get("constraint") == cid:
            continue
        if f.get("level") == "fail":
            fail += 1
        elif f.get("level") == "warn":
            warn += 1
    return fail, warn


def _own_problems(report, cid, kind=None):
    """归因到这条约束的问题数。kind 可按需过滤。"""
    n = 0
    for f in report.get("findings", []):
        if f.get("constraint") != cid:
            continue
        if kind is not None and f.get("kind") != kind:
            continue
        n += 1
    return n


def _reproject(ctx):
    """重新投影，让加载点与真源一致。

    删除测试 --keep 之后必须调用，否则加载点还留着已退役的规则，
    agent 会继续遵守一条已经不存在的约束。
    """
    if not ctx.get("projection"):
        return
    from core import project
    from projectors import registry
    try:
        hs = registry.hosts(ctx)
    except RuntimeError as e:
        print("  跳过重新投影：%s" % e)
        return
    written = cleaned = total = 0
    for name, opts in hs:
        try:
            proj = registry.load(name)
        except RuntimeError as e:
            print("  跳过重新投影：%s" % e)
            return
        outs = project.collect(proj, ctx, opts)
        w, c, t = project.apply(ctx, outs, host=name)
        written += w
        cleaned += c
        total += t
    print("  已重新投影：更新 %d 个，清理 %d 个，共 %d 个加载点"
          % (written, cleaned, total))


def cmd_selftest(args):
    """负样例自检：每条带机器执行器的约束都要能证明插件真的会拦。"""
    cfg = find_config(args[0] if args else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    ctx = build_context(cfg)
    records = _selftest_records(ctx)
    print("=" * 72)
    print("负样例自检 · %s" % ctx.get("name", "?"))
    print("=" * 72)
    if not records:
        print("没有带机器执行器的约束，无需自检。")
        return 0
    labels = {"verified": "通过", "unverified": "未验证", "fail": "失败"}
    for r in records:
        print("\n[%s] 插件 %s · 约束：%s"
              % (labels.get(r.get("status"), r.get("status")),
                 r.get("name"), "、".join(r.get("constraints") or []) or "-"))
        print("  %s" % (r.get("reason") or ""))
        if r.get("negative"):
            print("  负样例：%s" % r["negative"])
        if r.get("positive"):
            print("  正样例：%s" % r["positive"])
    failed = [r for r in records if r.get("status") == "fail"]
    print("\n结论：%d 个插件，%d 通过，%d 未验证，%d 失败"
          % (len(records),
             sum(1 for r in records if r.get("status") == "verified"),
             sum(1 for r in records if r.get("status") == "unverified"),
             len(failed)))
    return 1 if failed else 0


def _find_constraint_blocks(ctx, cid):
    hits = []
    for fn in content_files(ctx["rules_dir"], ctx.get("rule_files_skip")):
        path = os.path.join(ctx["rules_dir"], fn)
        text = read_text(path)
        for title, start, end in block_spans(text):
            if block_id(title) == cid:
                hits.append((fn, title, path, text, start, end))
    return hits


def _find_knowledge_blocks(ctx, cid):
    hits = []
    d = ctx.get("knowledge_dir")
    if not d or not os.path.isdir(d):
        return hits
    for fn in content_files(d, ctx.get("rule_files_skip")):
        path = os.path.join(d, fn)
        text = read_text(path)
        for title, start, end in block_spans(text):
            fields = parse_fields(text[start:end])
            if not fields.get("claim"):
                continue
            kid = block_id(title) or title.strip()
            if kid == cid or title.strip() == cid:
                hits.append((fn, title, path, text, start, end))
    return hits


def _evaluate_ctx(ctx, skip=()):
    """在给定 ctx 上跑一次校验，返回结构化报告 dict（不写盘）。"""
    rep = Report()
    for name in CHECK_MODULES:
        if name in skip:
            continue
        try:
            _load_check(name).run(ctx, rep)
        except Exception as e:
            rep.failed("检查 %s 异常：%s" % (name, e))
    if ctx.get("checks"):
        _run_plugins(ctx, rep)
    return {"fail": len(rep.fail), "warn": len(rep.warn),
            "findings": rep.findings}


def _dry_delete_test(ctx, hit):
    """只读干跑删除测试：在临时副本上摘掉约束，不改真源、不写台账。"""
    fn, _title, _path, text, start, end = hit
    skip = ("projection", "drift", "validation")
    before = _evaluate_ctx(ctx, skip)
    tmp = tempfile.mkdtemp(prefix="ac-retire-")
    try:
        rules_copy = os.path.join(tmp, "rules")
        shutil.copytree(ctx["rules_dir"], rules_copy)
        target = os.path.join(rules_copy, fn)
        with open(target, "w", encoding="utf-8") as f:
            f.write(text[:start] + text[end:])
        ctx2 = dict(ctx)
        ctx2["rules_dir"] = rules_copy
        ctx2["ledger_dir"] = os.path.join(tmp, "ledger")
        os.makedirs(ctx2["ledger_dir"], exist_ok=True)
        after = _evaluate_ctx(ctx2, skip)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return before, after


def _judge_deletion(before, after, cid):
    b_fail, b_warn = _other_problems(before, cid)
    b_enforce = _own_problems(before, cid, kind="enforce")
    b_defect = _own_problems(before, cid, kind="defect")
    a_fail, a_warn = _other_problems(after, cid)
    a_enforce = _own_problems(after, cid, kind="enforce")
    a_defect = _own_problems(after, cid, kind="defect")
    catching = b_enforce > 0
    deps_degraded = a_fail > b_fail or a_warn > b_warn
    return {
        "before": {"fail": b_fail, "warn": b_warn,
                   "enforce": b_enforce, "defect": b_defect},
        "after": {"fail": a_fail, "warn": a_warn,
                  "enforce": a_enforce, "defect": a_defect},
        "catching": catching,
        "deps_degraded": deps_degraded,
        "degraded": catching or deps_degraded,
        "raw": {"before": before, "after": after},
    }


def _print_deletion_result(j):
    b = j["before"]
    a = j["after"]
    print("  删除前：%d 阻断，%d 警告（不归本约束），"
          "本约束被拦下 %d 处、自身缺陷 %d 处"
          % (b["fail"], b["warn"], b["enforce"], b["defect"]))
    print("  删除后：%d 阻断，%d 警告（不归本约束），"
          "本约束被拦下 %d 处、自身缺陷 %d 处"
          % (a["fail"], a["warn"], a["enforce"], a["defect"]))
    if j["degraded"]:
        if j["catching"]:
            print("  判定：退化 —— 它的 enforcer 正在拦下 %d 处真实问题。"
                  % b["enforce"])
        else:
            print("  判定：退化 —— 摘掉它后别处的阻断/警告变多。")
    else:
        print("  判定：无退化 —— 它不产生信号也没人依赖，退役候选。")


def _parse_retire_args(args):
    plain = []
    opts = {"apply": False, "yes": False, "keep": False,
            "trigger": "human", "detail": "", "approved_by": ""}
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--apply":
            opts["apply"] = True
        elif a == "--yes":
            opts["yes"] = True
        elif a == "--keep":
            opts["keep"] = True
        elif a in ("--trigger", "--detail", "--approved-by"):
            i += 1
            if i < len(args):
                opts[a[2:].replace("-", "_")] = args[i]
        elif a.startswith("--trigger="):
            opts["trigger"] = a.split("=", 1)[1]
        elif a.startswith("--detail="):
            opts["detail"] = a.split("=", 1)[1]
        elif a.startswith("--approved-by="):
            opts["approved_by"] = a.split("=", 1)[1]
        elif not a.startswith("-"):
            plain.append(a)
        i += 1
    return plain, opts


def _hash_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _plugin_cleanup_plan(ctx, cid):
    """退役带机器执行器的约束时，把它从插件 ENFORCES 里同步摘掉。

    只处理可安全解析的 `ENFORCES = [...]` 字面量赋值；遇到无法改写的
    写法就拒绝，让人手工处理，而不是猜着改坏插件。
    """
    from core.plugins import collect
    plans = []
    for name, _mod, enforces, _opts, path in collect(ctx):
        mod = _mod
        if cid not in enforces:
            continue
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            raise ValueError("无法读取插件 %s：%s" % (name, e))
        pat = re.compile(r"(?m)^(\s*ENFORCES\s*=\s*)\[[^\]]*\]")
        m = pat.search(text)
        if not m:
            raise ValueError(
                "插件 %s 的 ENFORCES 不是可自动改写的列表字面量；"
                "请先手工从 ENFORCES 移除 %s 后再退役" % (name, cid))
        raw = m.group(0)[m.group(0).find("["):]
        try:
            items = ast.literal_eval(raw)
        except (ValueError, SyntaxError):
            raise ValueError("插件 %s 的 ENFORCES 无法解析" % name)
        if not isinstance(items, list):
            raise ValueError("插件 %s 的 ENFORCES 不是列表" % name)
        remaining = [x for x in items if x != cid]
        selftest = getattr(mod, "SELFTEST", None)
        if remaining and isinstance(selftest, dict) and selftest.get("constraint") == cid:
            raise ValueError(
                "插件 %s 的 SELFTEST.constraint 指向待退役约束 %s；"
                "请先同步更新负样例与 constraint 后再退役" % (name, cid))
        new_text = pat.sub(m.group(1) + repr(remaining), text, count=1)
        plans.append({
            "name": name,
            "path": path,
            "rel": os.path.relpath(path, ctx["config_dir"]),
            "before": text,
            "new": new_text,
            "sha256_before": _hash_text(text),
        })
    return plans


def _snapshot_paths(paths):
    snap = {}
    for p in paths:
        try:
            with open(p, "rb") as f:
                snap[p] = f.read()
        except OSError:
            snap[p] = None
    return snap


def _restore_paths(snap):
    for p, data in snap.items():
        if data is None:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)


def _run_retire(cid, cfg, apply, trigger, detail, approved_by, yes):
    ctx = build_context(cfg)
    hits = _find_constraint_blocks(ctx, cid)
    if not hits:
        khits = _find_knowledge_blocks(ctx, cid)
        if not khits:
            print("未找到 ID 为 %s 的约束或知识（cli.py audit 可列出全部 ID / 主题）" % cid)
            return 1
        if len(khits) > 1:
            print("ID %s 在知识中出现 %d 处，无法确定退役哪一条：" % (cid, len(khits)))
            for fn, title, _p, _t, _s, _e in khits:
                print("  - %s / %s" % (fn, title))
            return 1
        return _run_retire_knowledge(cid, cfg, ctx, khits[0], apply,
                                     trigger, detail, approved_by, yes)
    if len(hits) > 1:
        print("ID %s 出现在 %d 处，无法确定退役哪一条：" % (cid, len(hits)))
        for fn, title, _p, _t, _s, _e in hits:
            print("  - %s / %s" % (fn, title))
        return 1
    hit = hits[0]
    fn, title, path, text, start, end = hit
    print("退役评估：%s / %s" % (fn, title))

    before, after = _dry_delete_test(ctx, hit)
    j = _judge_deletion(before, after, cid)
    _print_deletion_result(j)

    recs = _selftest_records(ctx)
    st_map = {}
    try:
        from core import selftest as selftest_mod
        st_map = selftest_mod.status_by_constraint(recs)
    except Exception:
        pass
    from core.context import constraint_index
    info = constraint_index(ctx).get(cid) or {}
    enforcer = info.get("enforcer") or ""
    if not enforcer or enforcer == "人工":
        neg_state = "n/a"
    else:
        neg_state = "pass" if st_map.get(cid) == "verified" else "missing"
    print("  负样例状态：%s　触发依据：%s" % (neg_state, trigger))

    valid_triggers = ("evidence_invalid", "signal_hit", "no_enforce_2q",
                      "covered_by", "human")
    if trigger not in valid_triggers:
        print("  触发类型非法：%s（允许：%s）"
              % (trigger, "、".join(valid_triggers)))
        return 1

    if not apply:
        print("  模式：干跑，未修改任何文件。")
        print("  确认后执行：agentc retire %s --apply --approved-by <确认人> "
              "--trigger %s --detail \"...\"" % (cid, trigger))
        return 0

    if j["degraded"]:
        print("  拒绝退役：删除测试判定为退化，这条约束仍有作用。")
        return 1
    if not approved_by:
        print("  拒绝退役：--apply 必须提供 --approved-by <确认人>（人工确认）。")
        return 1
    if not yes:
        if sys.stdin.isatty():
            ans = input("  确认退役约束 %s？[y/N] " % cid).strip().lower()
            if ans not in ("y", "yes"):
                print("  已取消。")
                return 1
        else:
            print("  拒绝退役：非交互环境必须显式加 --yes 确认。")
            return 1

    try:
        plugin_plans = _plugin_cleanup_plan(ctx, cid)
    except ValueError as e:
        print("  拒绝退役：%s" % e)
        return 1

    from core import ledger
    record_path = ledger.ledger_path(ctx, ledger.RETIRE_FILE)
    snapshot_paths = [
        path,
        ledger.ledger_path(ctx, ledger.STATE_FILE),
        ledger.ledger_path(ctx, ledger.KNOWLEDGE_STATE_FILE),
        ledger.ledger_path(ctx, ledger.KNOWLEDGE_CHANGES_FILE),
        ledger.ledger_path(ctx, ledger.HISTORY_FILE),
        record_path,
        ledger.ledger_path(ctx, "check-report.json"),
    ] + [p["path"] for p in plugin_plans]
    snapshot = _snapshot_paths(snapshot_paths)

    removed_file = False
    related = []
    try:
        new_text = text[:start] + text[end:]
        if not block_spans(new_text):
            os.remove(path)
            removed_file = True
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_text)
        for plan in plugin_plans:
            with open(plan["path"], "w", encoding="utf-8") as f:
                f.write(plan["new"])
            related.append({"file": plan["rel"],
                            "sha256_before": plan["sha256_before"]})

        record = {
            "id": cid,
            "at": ledger.now_iso(),
            "trigger": trigger,
            "trigger_detail": detail or trigger,
            "approved_by": approved_by,
            "rule_file": os.path.relpath(path, ctx["config_dir"]),
            "rule_sha256": _hash_text(text),
            "removed_content": text[start:end],
            "removed_file": removed_file,
            "before": {"fail": j["before"]["fail"], "warn": j["before"]["warn"]},
            "after": {"fail": j["after"]["fail"], "warn": j["after"]["warn"]},
            "negative_fixture": neg_state,
            "report_ref": "ledger/check-report.json",
            "related_changes": related,
        }
        ledger.record_retirement(ctx, record)
        if plugin_plans:
            # retire 联动修改插件 ENFORCES 属于人工确认过的退役动作，
            # 把新哈希记为已接受，避免终检把这次改动当成未自检的插件变更。
            ledger.accept_plugins(ctx, [p["name"] for p in plugin_plans])
        _reproject(ctx)
        code, report = _run_check(cfg, skip=("drift",))
        reason = None
        if report is None:
            reason = "终检无法读取结构化报告"
        elif code != 0:
            reason = "终检未通过（退出码 %s）" % code
        else:
            own = [f for f in report.get("findings", [])
                   if f.get("constraint") == cid]
            if own:
                reason = "终检仍出现该约束的问题"
        if reason:
            raise RuntimeError(reason)
    except Exception as e:
        print("  退役失败：%s，回滚中..." % e)
        _restore_paths(snapshot)
        _reproject(ctx)
        print("  已回滚：规则文件、插件、台账与加载点恢复原状。")
        return 1

    print("  退役完成：%s" % cid)
    print("  已写入 %s" % os.path.relpath(record_path, ctx["config_dir"]))
    print("  规则文件：%s%s" % (fn, "（无剩余约束，文件已删除）" if removed_file else ""))
    if related:
        print("  已从 %d 个插件的 ENFORCES 移除该约束" % len(related))
    return 0


def _run_retire_knowledge(cid, cfg, ctx, hit, apply, trigger, detail,
                          approved_by, yes):
    """知识条目退役：删除块/文件、写退役记录、重投影、终检，失败回滚。"""
    fn, title, path, text, start, end = hit
    print("退役评估（知识）：%s / %s" % (fn, title))
    print("  知识条目不影响门禁判据，直接走退役记录。")
    valid_triggers = ("evidence_invalid", "signal_hit", "no_enforce_2q",
                      "covered_by", "human")
    if trigger not in valid_triggers:
        print("  触发类型非法：%s（允许：%s）"
              % (trigger, "、".join(valid_triggers)))
        return 1
    if not apply:
        print("  模式：干跑，未修改任何文件。")
        print("  确认后执行：agentc retire %s --apply --approved-by <确认人> "
              "--trigger %s --detail \"...\"" % (cid, trigger))
        return 0
    if not approved_by:
        print("  拒绝退役：--apply 必须提供 --approved-by <确认人>（人工确认）。")
        return 1
    if not yes:
        if sys.stdin.isatty():
            ans = input("  确认退役知识 %s？[y/N] " % cid).strip().lower()
            if ans not in ("y", "yes"):
                print("  已取消。")
                return 1
        else:
            print("  拒绝退役：非交互环境必须显式加 --yes 确认。")
            return 1

    from core import ledger
    record_path = ledger.ledger_path(ctx, ledger.RETIRE_FILE)
    snapshot_paths = [
        path,
        ledger.ledger_path(ctx, ledger.STATE_FILE),
        ledger.ledger_path(ctx, ledger.KNOWLEDGE_STATE_FILE),
        ledger.ledger_path(ctx, ledger.KNOWLEDGE_CHANGES_FILE),
        ledger.ledger_path(ctx, ledger.HISTORY_FILE),
        record_path,
        ledger.ledger_path(ctx, "check-report.json"),
    ]
    snapshot = _snapshot_paths(snapshot_paths)

    removed_file = False
    try:
        new_text = text[:start] + text[end:]
        if not block_spans(new_text):
            os.remove(path)
            removed_file = True
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_text)
        record = {
            # 与台账索引键一致：优先标题里的 ID，没有 ID 时用标题本身
            "id": block_id(title) or title.strip(),
            "target": "knowledge",
            "at": ledger.now_iso(),
            "trigger": trigger,
            "trigger_detail": detail or trigger,
            "approved_by": approved_by,
            "rule_file": os.path.relpath(path, ctx["config_dir"]),
            "rule_sha256": _hash_text(text),
            "removed_content": text[start:end],
            "removed_file": removed_file,
            "before": {"fail": 0, "warn": 0},
            "after": {"fail": 0, "warn": 0},
            "negative_fixture": "n/a",
            "report_ref": "ledger/check-report.json",
            "related_changes": [],
        }
        ledger.record_retirement(ctx, record)
        _reproject(ctx)
        code, report = _run_check(cfg, skip=("drift",))
        if report is None:
            raise RuntimeError("终检无法读取结构化报告")
        if code != 0:
            raise RuntimeError("终检未通过（退出码 %s）" % code)
    except Exception as e:
        print("  退役失败：%s，回滚中..." % e)
        _restore_paths(snapshot)
        _reproject(ctx)
        print("  已回滚：知识文件、台账与加载点恢复原状。")
        return 1

    print("  退役完成：%s" % cid)
    print("  已写入 %s" % os.path.relpath(record_path, ctx["config_dir"]))
    print("  知识文件：%s%s" % (fn, "（无剩余条目，文件已删除）" if removed_file else ""))
    return 0


def cmd_retire(args):
    """退役单一入口：默认干跑；--apply 需人工确认并事务化执行。"""
    plain, opts = _parse_retire_args(args)
    if not plain:
        print("用法: cli.py retire <约束ID> [project.json] "
              "[--apply --approved-by <人> --yes] [--trigger TYPE] [--detail 说明]")
        return 2
    cfg = find_config(plain[1] if len(plain) > 1 else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    return _run_retire(plain[0], cfg, opts["apply"], opts["trigger"],
                       opts["detail"], opts["approved_by"], opts["yes"])


def cmd_retest(args):
    """删除测试：只读干跑摘掉一条约束看是否退化；--keep 委托给 retire。"""
    plain, opts = _parse_retire_args(args)
    if not plain:
        print("用法: cli.py retest <约束ID> [project.json] [--keep]")
        return 2
    cid = plain[0]
    cfg = find_config(plain[1] if len(plain) > 1 else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    if opts["keep"]:
        return _run_retire(cid, cfg, True, opts["trigger"], opts["detail"],
                           opts["approved_by"], opts["yes"])

    ctx = build_context(cfg)
    hits = _find_constraint_blocks(ctx, cid)
    if not hits:
        print("未找到 ID 为 %s 的约束（cli.py audit 可列出全部 ID）" % cid)
        return 1
    if len(hits) > 1:
        print("ID %s 出现在 %d 处，无法确定摘哪一条：" % (cid, len(hits)))
        for fn, title, _p, _t, _s, _e in hits:
            print("  - %s / %s" % (fn, title))
        print("请先修掉重复 ID（cli.py check 会报），或直接编辑文件。")
        return 1
    hit = hits[0]
    fn, title = hit[0], hit[1]
    print("删除测试：%s / %s" % (fn, title))
    before, after = _dry_delete_test(ctx, hit)
    j = _judge_deletion(before, after, cid)
    _print_deletion_result(j)
    if not j["degraded"]:
        print("  确认后可执行：agentc retire %s --apply --approved-by <确认人> "
              "--trigger <依据>" % cid)
    return 0


def cmd_version(args):
    """打印契约层版本。

    安装器与 `agentc` 都以这里为唯一版本来源——版本号只写在
    core/context.py 的 CONTRACT_VERSION 一处，避免 tag / 文档 / 代码三处分叉。
    """
    from core.context import CONTRACT_VERSION
    print(CONTRACT_VERSION)
    return 0


COMMANDS = {
    "init": cmd_init,
    "extract": cmd_extract,
    "check": cmd_check,
    "project": cmd_project,
    "query": cmd_query,
    "audit": cmd_audit,
    "retest": cmd_retest,
    "selftest": cmd_selftest,
    "retire": cmd_retire,
    "protect": cmd_protect,
    "selfcheck": cmd_selfcheck,
    "version": cmd_version,
}


def main():
    argv = sys.argv[1:]
    if argv and argv[0] in ("--version", "-V"):
        return cmd_version([])
    # `<子命令> --help` 只打印用法，绝不把 --help 当位置参数交给子命令执行
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    return COMMANDS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main())
