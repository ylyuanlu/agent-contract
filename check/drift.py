#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
漂移校验 —— 已落盘事实是否仍等于源码算出来的结果。

抽取器是事实层的唯一写入者，所以"重跑结果 != 已落盘内容"即漂移。
漂移说明有人手改了事实，或代码变了而没重新生成。

只比对**重算事实**（带 adapter 与 schema_version 的那批）。
facts/ 里还有别的东西——比对台账、受保护基线、投影清单——它们由别的检查写，
不是抽取器的产物，混进来比会误报。
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

from core.context import load_facts, read_text

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
EXTRACT = os.path.join(ROOT, "core", "extract.py")


def _is_fact(path):
    """是否是抽取器产出的重算事实。"""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(doc, dict) and bool(doc.get("adapter")) and bool(doc.get("schema_version"))


def _snapshot(facts_dir):
    snap = {}
    if not os.path.isdir(facts_dir):
        return snap
    for fn in sorted(os.listdir(facts_dir)):
        if not fn.endswith(".json"):
            continue
        path = os.path.join(facts_dir, fn)
        if not _is_fact(path):
            continue
        snap[fn] = read_text(path)
    return snap


def run(ctx, rep):
    if not ctx.get("adapters"):
        rep.skipped("[drift] 未配置抽取器，跳过漂移检查（本项目不产事实）")
        return
    facts_dir = ctx["facts_dir"]
    before = _snapshot(facts_dir)
    tmp = tempfile.mkdtemp(prefix="ac-drift-")
    try:
        # 固定按 UTF-8 解码：不用 text=True 的默认行为（走系统 locale），
        # 否则 Windows 的非 UTF-8 locale 下解不出中文输出，会抛
        # UnicodeDecodeError——漂移检查直接崩在读结果这一步。
        r = subprocess.run([sys.executable, EXTRACT, ctx["config_path"], "--out", tmp],
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            rep.failed("[drift] 抽取器执行失败：%s"
                       % (r.stderr.strip() or r.stdout.strip())[:400])
            return
        after = _snapshot(tmp)
        # 后续检查（evidence/contract）必须用重抽后的事实，不能再用 build_context 时的旧快照
        ctx["facts"] = load_facts(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    drift = []
    for fn in sorted(set(before) | set(after)):
        if fn not in before:
            drift.append("新增 %s" % fn)
        elif fn not in after:
            drift.append("消失 %s" % fn)
        elif before[fn] != after[fn]:
            drift.append("内容变化 %s" % fn)

    if drift:
        rep.failed("[drift] 事实漂移 %d 处（需重新提交事实层）：%s"
                   % (len(drift), ", ".join(drift[:8])))
    else:
        rep.passed("[drift] 事实层与源码一致（%d 份）" % len(after))
