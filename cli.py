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
    python cli.py audit   [project.json]   退役审计（只出清单，不改文件）
    python cli.py retest  <约束ID> [配置]   删除测试：摘掉一条约束，跑 check 看是否退化
    python cli.py protect [配置]            记录受保护路径基线
    python cli.py selfcheck                自检契约层自身（无技术栈标识）
    python cli.py version                  打印契约层版本（安装器以此为准）

上面写的是 `python`——Windows 上它是这个命令名，POSIX 上是 `python3`，
两个名字都装得上。

未给配置时按序查找：.agent-contract/project.json、agent.config.json、project.json。
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time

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
    print("")
    print("若你用 Trae：设置 > 规则与记忆 > 导入设置，打开「将 AGENTS.md 包含在上下文中」。")
    print("        Trae 默认不导入 AGENTS.md，不开这个开关，agent 读不到约束。")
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

    返回 (quiet, skip_modules, config_hint)。
    --skip a,b   跳过指定检查模块
    --skip=a,b   同上
    """
    quiet = False
    skip = set()
    cfg_hint = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--quiet":
            quiet = True
        elif a == "--skip":
            i += 1
            if i < len(args):
                skip.update(x.strip() for x in args[i].split(",") if x.strip())
        elif a.startswith("--skip="):
            skip.update(x.strip() for x in a.split("=", 1)[1].split(",") if x.strip())
        elif not a.startswith("-"):
            cfg_hint = a
        i += 1
    return quiet, skip, cfg_hint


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


def cmd_check(args):
    quiet, skip, cfg_hint = _parse_check_args(args)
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
    """退役审计：只出清单，不动文件。流程见 AUDIT.md。"""
    cfg = find_config(args[0] if args else None)
    if not cfg:
        print("未找到项目配置")
        return 2
    ctx = build_context(cfg)

    no_failure = []
    no_retire = []
    weak = []
    expired = []
    no_trigger = []

    d = ctx["rules_dir"]
    if os.path.isdir(d):
        for fn in content_files(d, ctx.get("rule_files_skip")):
            for title, body in iter_blocks(read_text(os.path.join(d, fn))):
                f = parse_fields(body)
                if not f.get("statement"):
                    continue
                ref = "%s / %s" % (fn, title)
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
    print("\n处理完请运行 check 确认阻断数不上升（见 AUDIT.md）。")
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


def cmd_retest(args):
    """删除测试：摘掉一条约束 → 跑 check → 看是否退化 → 恢复或删除。

    退化（阻断/警告上升）说明这条约束在拦真实问题，必须保留；
    无变化说明它已经不产生信号，是退役候选。
    """
    plain = [a for a in args if not a.startswith("-")]
    if not plain:
        print("用法: cli.py retest <约束ID> [project.json] [--keep]")
        return 2
    cid = plain[0]
    keep = "--keep" in args
    cfg = find_config(plain[1] if len(plain) > 1 else None)
    if not cfg:
        print("未找到项目配置")
        return 2

    ctx = build_context(cfg)
    hits = []
    for fn in content_files(ctx["rules_dir"], ctx.get("rule_files_skip")):
        path = os.path.join(ctx["rules_dir"], fn)
        text = read_text(path)
        for title, start, end in block_spans(text):
            if block_id(title) == cid:
                hits.append((fn, title, path, text, start, end))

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

    fn, title, path, text, start, end = hit
    print("删除测试：%s / %s" % (fn, title))

    _code, before = _run_check(cfg, skip=("projection",))
    if before is None:
        print("ERROR: 无法读取 check 结论，删除测试中止")
        return 1
    b_fail, b_warn = _other_problems(before, cid)
    b_enforce = _own_problems(before, cid, kind="enforce")
    b_defect = _own_problems(before, cid, kind="defect")
    print("  删除前：%d 阻断，%d 警告（不归本约束），"
          "本约束被拦下 %d 处、自身缺陷 %d 处"
          % (b_fail, b_warn, b_enforce, b_defect))

    with open(path, "w", encoding="utf-8") as f:
        f.write(text[:start] + text[end:])
    try:
        _code, after = _run_check(cfg, skip=("projection",))
    finally:
        if not keep:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)

    if after is None:
        print("  ERROR: 删除后 check 无输出，已恢复原文件")
        return 1
    a_fail, a_warn = _other_problems(after, cid)
    a_enforce = _own_problems(after, cid, kind="enforce")
    a_defect = _own_problems(after, cid, kind="defect")
    print("  删除后：%d 阻断，%d 警告（不归本约束），"
          "本约束被拦下 %d 处、自身缺陷 %d 处"
          % (a_fail, a_warn, a_enforce, a_defect))

    # 退化有两种形态，都要拦住退役：
    #   1) 它自己的 enforcer 刚才确实拦下了东西 —— 它在拦真实问题
    #   2) 摘掉它之后，别处的阻断/警告变多 —— 它撑着一个别处的依赖
    # 只有"它既不产生信号、也没人依赖它"才是退役候选。
    # 注意只认 kind=enforce（有人违反了它），不认 kind=defect（它自己写得不好）。
    catching = b_enforce > 0
    deps_degraded = a_fail > b_fail or a_warn > b_warn
    degraded = catching or deps_degraded

    if keep:
        print("  已保留删除（--keep）。")
        _reproject(ctx)
    elif degraded:
        if catching:
            print("  判定：退化 —— 它的 enforcer 正在拦下 %d 处真实问题，已恢复。"
                  % b_enforce)
        else:
            print("  判定：退化 —— 摘掉它后别处的阻断/警告变多，已恢复。")
    else:
        print("  判定：无退化 —— 它不产生信号也没人依赖，退役候选，"
              "确认后可用 --keep 删除。")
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
