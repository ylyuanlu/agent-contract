#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
评估 runner —— 跑框架自身的回归用例。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

用法：
    python eval/run.py                跑全部用例
    python eval/run.py --list         列出用例
    python eval/run.py CASE-ID ...    只跑指定用例

退出码非 0 表示有用例失败。

用例的判据基于**结构化校验报告**（项目层 ledger/check-report.json），
不匹配终端文本——文本措辞会变，数据不会。
"""

import codecs
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "cli.py")
CASES_DIR = os.path.join(ROOT, "eval", "cases")

sys.path.insert(0, ROOT)

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import
from core.context import block_id, block_spans  # noqa: E402

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩
console.enable_utf8_output()

# 步骤的"跳过"标记：不是退出码，是一个不会与真实退出码撞上的哨兵。
# 用例在这台机器上跑不了（如 Windows 无权限建软链）时判它，
# 不该判 FAIL——那会把"环境限制"记成"机制坏了"。
SKIP = "SKIP"


def list_cases():
    """发现用例目录。"""
    if not os.path.isdir(CASES_DIR):
        return []
    out = []
    for fn in sorted(os.listdir(CASES_DIR)):
        d = os.path.join(CASES_DIR, fn)
        if os.path.isdir(d) and os.path.isfile(os.path.join(d, "case.json")):
            out.append(fn)
    return out


def load_case(cid):
    with open(os.path.join(CASES_DIR, cid, "case.json"), encoding="utf-8") as f:
        return json.load(f)


def build_project(cid, case, workdir):
    """把用例目录铺成一个临时项目层。

    返回 (项目根, 项目层目录)。
    """
    src = os.path.join(CASES_DIR, cid)
    root = os.path.join(workdir, "proj")
    layer = os.path.join(root, ".agent-contract")
    os.makedirs(layer, exist_ok=True)

    # 用例自带的 project.json 优先，否则用最小配置
    pj = os.path.join(src, "project.json")
    if os.path.isfile(pj):
        shutil.copyfile(pj, os.path.join(layer, "project.json"))
    else:
        cfg = {
            "name": cid,
            "contract_version": "0.3.2",
            "root": "..",
            "facts_dir": "facts",
            "rules_dir": "rules",
            "knowledge_dir": "knowledge",
            "rule_files_skip": [],
            "adapters": [],
            "checks": [],
        }
        with open(os.path.join(layer, "project.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)

    # 规则 / 知识 / 插件属于项目层（相对配置文件目录）
    for sub in ("rules", "knowledge", "checks", "extractors"):
        s = os.path.join(src, sub)
        if os.path.isdir(s):
            shutil.copytree(s, os.path.join(layer, sub), dirs_exist_ok=True)

    # 被检查的代码属于项目根
    s = os.path.join(src, "src")
    if os.path.isdir(s):
        shutil.copytree(s, os.path.join(root, "src"), dirs_exist_ok=True)

    # case.json 里声明的额外文件
    for rel, content in (case.get("files") or {}).items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(content)

    return root, layer


def run_steps(root, steps):
    """依次执行命令，返回每一步的 (退出码, 输出)。

    步骤可以是命令，也可以是伪命令：
        "tamper:<相对路径>"  往文件末尾追加一行，用于制造手改事实的场景
        "bom:<相对路径>"     把文件重写成带 UTF-8 BOM 的形式（Windows 编辑器常见写法）
        "via-symlink:<子命令>"  经由软链入口调用
        "via-cp1252:<子命令>"  在非 UTF-8 的 locale 下调用
    """
    out = []
    saved = {}
    for step in steps:
        if isinstance(step, str) and step.startswith("save:"):
            rel = step[len("save:"):]
            path = os.path.join(root, rel)
            with open(path, encoding="utf-8-sig") as f:
                saved[rel] = f.read()
            out.append((0, "saved %s" % rel))
            continue
        if isinstance(step, str) and step.startswith("restore:"):
            rel = step[len("restore:"):]
            path = os.path.join(root, rel)
            if rel in saved:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(saved[rel])
                out.append((0, "restored %s" % rel))
            else:
                out.append((1, "no saved content for %s" % rel))
            continue
        if isinstance(step, str) and step.startswith("drop-block:"):
            spec = step[len("drop-block:"):]
            rel, _, cid = spec.partition("#")
            path = os.path.join(root, rel)
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
            new_text = text
            for title, start, end in block_spans(text):
                if block_id(title) == cid:
                    new_text = text[:start] + text[end:]
                    break
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_text)
            out.append((0, "dropped block %s from %s" % (cid, rel)))
            continue
        if isinstance(step, str) and step.startswith("tamper:"):
            rel = step[len("tamper:"):]
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n<!-- 手改的内容 -->\n")
            out.append((0, "tampered %s" % rel))
            continue
        if isinstance(step, str) and step.startswith("bom:"):
            # 造一个带 BOM 的文件。用例源码本身必须是干净的 UTF-8——
            # 否则"文件带 BOM"这件事就藏在夹具里，看不出来是在测什么。
            rel = step[len("bom:"):]
            path = os.path.join(root, rel)
            with open(path, "rb") as f:
                data = f.read()
            if data.startswith(codecs.BOM_UTF8):
                data = data[len(codecs.BOM_UTF8):]
            with open(path, "wb") as f:
                f.write(codecs.BOM_UTF8 + data)
            out.append((0, "bom %s" % rel))
            continue
        if isinstance(step, str) and step.startswith("via-symlink:"):
            # 经由软链入口调用。安装后的 `agentc` 与 versions/<ver>/current 都是
            # 软链形态；entry 若用 abspath 解析自身，就会找不到 check/ core/。
            rel = step[len("via-symlink:"):]
            link_dir = tempfile.mkdtemp(prefix="ac-link-")
            link = os.path.join(link_dir, "agentc")
            try:
                os.symlink(CLI, link)
            except (OSError, NotImplementedError) as e:
                # Windows 建软链要管理员或开发者模式。建不出来不是用例失败，
                # 是这台机器没权限——判 SKIP，不判 FAIL。
                shutil.rmtree(link_dir, ignore_errors=True)
                out.append((SKIP, "无法创建符号链接（%s）；本用例在本机跳过" % e))
                continue
            cmd = [sys.executable, link] + (rel.split() if rel else [])
            proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
            out.append((proc.returncode, (proc.stdout or "") + (proc.stderr or "")))
            shutil.rmtree(link_dir, ignore_errors=True)
            continue
        if isinstance(step, str) and step.startswith("via-cp1252:"):
            # 在非 UTF-8 的 locale 下调用。
            #
            # stdout 是管道时，Python 按**系统 locale 编码**输出。Windows 英文
            # 环境是 cp1252，打印中文直接抛 UnicodeEncodeError——命令不是失败，
            # 是根本没跑完。CI 的 Windows runner 就是这个情形。
            #
            # `-X utf8=0` 关掉 UTF-8 模式（官方 Python 默认就是关的；
            # 部分发行版默认开），PYTHONIOENCODING 逼出 cp1252。
            rel = step[len("via-cp1252:"):]
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "cp1252"
            cmd = [sys.executable, "-X", "utf8=0", CLI] + (rel.split() if rel else [])
            proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True,
                                  text=True, encoding="utf-8", errors="replace")
            out.append((proc.returncode, (proc.stdout or "") + (proc.stderr or "")))
            continue
        args = step.split() if isinstance(step, str) else list(step)
        cmd = [sys.executable, CLI] + args
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        out.append((proc.returncode, (proc.stdout or "") + (proc.stderr or "")))
    return out


def read_report(root):
    """读结构化校验报告。"""
    p = os.path.join(root, ".agent-contract", "ledger", "check-report.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _worst_level(report, cid):
    """该约束归因到的最高级别问题，没有则 None。"""
    found = None
    for f in report.get("findings", []):
        if f.get("constraint") != cid:
            continue
        if f.get("level") == "fail":
            return "fail"
        if found is None:
            found = f.get("level")
    return found


def _file_digest(path):
    import hashlib
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def check_expect(case, steps_out, root, before_digests=None):
    """核对期望。返回失败原因列表，空表示通过。"""
    exp = case.get("expect") or {}
    errs = []
    last_code, last_out = steps_out[-1] if steps_out else (0, "")

    # 步骤被跳过（本机环境不允许，如 Windows 无权限建软链）：
    # 不是通过也不是失败——本机跑不了这条，用例在这台机器上不成立。
    if last_code == SKIP:
        return errs

    if "exit" in exp and last_code != exp["exit"]:
        errs.append("退出码应为 %s，实际 %s" % (exp["exit"], last_code))

    for s in exp.get("stdout_contains", []):
        if s not in last_out:
            errs.append("输出应包含 %r" % s)

    for s in exp.get("stdout_not_contains", []):
        if s in last_out:
            errs.append("输出不应包含 %r" % s)

    for pat in exp.get("stdout_regex", []):
        if not re.search(pat, last_out):
            errs.append("输出应匹配正则 %r" % pat)

    rex = exp.get("report")
    if rex:
        report = read_report(root)
        if report is None:
            errs.append("读不到结构化校验报告")
        else:
            if "fail" in rex and report.get("fail") != rex["fail"]:
                errs.append("阻断数应为 %s，实际 %s"
                            % (rex["fail"], report.get("fail")))
            if "warn" in rex and report.get("warn") != rex["warn"]:
                errs.append("警告数应为 %s，实际 %s"
                            % (rex["warn"], report.get("warn")))
            for cid, level in (rex.get("constraints") or {}).items():
                # 取该约束归因到的最高级别问题。
                # 一条约束可能同时有"缺 evidence"（警告）与"缺 failure_mode"（阻断），
                # 断言关心的是最严重的那条。
                found = _worst_level(report, cid)
                if level is None:
                    if found is not None:
                        errs.append("约束 %s 不该有问题，实际有 %s 级问题" % (cid, found))
                elif found != level:
                    errs.append("约束 %s 的问题级别应为 %s，实际 %s"
                                % (cid, level, found or "无"))

            # accepted：这些约束必须被门禁接受（没有 fail 级问题）
            for cid in rex.get("accepted", []):
                found = _worst_level(report, cid)
                if found == "fail":
                    errs.append("约束 %s 应被接受，实际有阻断级问题" % cid)

    for rel in exp.get("files_present", []):
        if not os.path.exists(os.path.join(root, rel)):
            errs.append("文件应存在：%s" % rel)

    for rel in exp.get("files_absent", []):
        if os.path.exists(os.path.join(root, rel)):
            errs.append("文件不应存在：%s" % rel)

    for rel in exp.get("files_unchanged", []):
        p = os.path.join(root, rel)
        now = _file_digest(p)
        before = (before_digests or {}).get(rel)
        if now != before:
            errs.append("文件不应被修改：%s" % rel)

    for rel, needle in (exp.get("files_contain") or {}).items():
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            errs.append("文件应存在：%s" % rel)
            continue
        with open(p, encoding="utf-8", errors="ignore") as f:
            if needle not in f.read():
                errs.append("文件 %s 应包含 %r" % (rel, needle))

    for rel, needle in (exp.get("files_not_contain") or {}).items():
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            errs.append("文件应存在：%s" % rel)
            continue
        with open(p, encoding="utf-8", errors="ignore") as f:
            if needle in f.read():
                errs.append("文件 %s 不应包含 %r" % (rel, needle))

    # 顺序断言：这些片段必须在文件里按给定先后出现。
    # 加载顺序就是优先级，用普通 contains 断言测不出来。
    for rel, needles in (exp.get("files_in_order") or {}).items():
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            errs.append("文件应存在：%s" % rel)
            continue
        with open(p, encoding="utf-8", errors="ignore") as f:
            text = f.read()
        pos = -1
        for needle in needles:
            idx = text.find(needle, pos + 1)
            if idx < 0:
                errs.append("文件 %s 里 %r 未按期望顺序出现" % (rel, needle))
                break
            pos = idx
    return errs


def run_case(cid, verbose=False):
    """跑一个用例。返回 (状态, 失败原因列表)。

    状态 ∈ {"pass", "fail", "skip"}。skip = 本机环境跑不了这条
    （如 Windows 建不了软链），既不算通过也不算失败。
    """
    case = load_case(cid)
    workdir = tempfile.mkdtemp(prefix="aceval-")
    try:
        root, _layer = build_project(cid, case, workdir)
        before_digests = {
            rel: _file_digest(os.path.join(root, rel))
            for rel in ((case.get("expect") or {}).get("files_unchanged") or [])
        }
        steps_out = run_steps(root, case.get("steps") or ["check"])
        last_code = steps_out[-1][0] if steps_out else 0
        if last_code == SKIP:
            reason = steps_out[-1][1] if steps_out else ""
            return "skip", [reason]
        errs = check_expect(case, steps_out, root, before_digests=before_digests)
        if verbose and errs:
            print("---- 步骤输出 ----")
            for i, (code, out) in enumerate(steps_out):
                print("[%d] exit=%s" % (i, code))
                print(out)
        return ("pass" if not errs else "fail"), errs
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main():
    args = sys.argv[1:]
    if "--list" in args:
        for cid in list_cases():
            case = load_case(cid)
            print("%-28s %s" % (cid, case.get("desc", "")))
        return 0

    wanted = [a for a in args if not a.startswith("-")]
    verbose = "-v" in args
    cases = wanted or list_cases()
    if not cases:
        print("没有可用用例")
        return 1

    passed = failed = skipped = 0
    for cid in cases:
        if not os.path.isdir(os.path.join(CASES_DIR, cid)):
            print("FAIL  %-28s 用例不存在" % cid)
            failed += 1
            continue
        status, errs = run_case(cid, verbose=verbose)
        case = load_case(cid)
        if status == "pass":
            passed += 1
            print("PASS  %-28s %s" % (cid, case.get("desc", "")))
        elif status == "skip":
            skipped += 1
            print("SKIP  %-28s %s" % (cid, case.get("desc", "")))
            for e in errs:
                print("        %s" % e)
        else:
            failed += 1
            print("FAIL  %-28s %s" % (cid, case.get("desc", "")))
            for e in errs:
                print("        %s" % e)

    print()
    print("评估结果：%d 通过，%d 失败，%d 跳过" % (passed, failed, skipped))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
