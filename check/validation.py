#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
验收门禁 —— 跑项目自己的验证命令，把结果落成证据。

约束门禁回答"有没有违反规则"，本模块回答"做出来的东西对不对"。
这两个问题不能互相替代：全部规则都遵守，测试照样可以红。

配置（项目层 project.json）：
    validation:
      evidence_dir: "ledger/evidence"  # 相对配置文件目录，证据落这里
      timeout: 600                    # 单条命令超时秒数
      commands:
        - { name: "unit-test", run: "make test", cwd: ".", expect_exit: 0 }
        - { name: "lint",      run: "make lint", expect_exit: 0 }

    expect_exit 可以是整数，也可以是数组（例如 lint 允许 0 与 1 两种非致命退出）。
"""

import json
import os
import subprocess
import time

from core.context import resolve
from core.schema import load_schema, validate

SCHEMAS_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "schemas")


def _ok(code, expect):
    if isinstance(expect, list):
        return code in expect
    return code == expect


def run(ctx, rep):
    cfg = ctx.get("validation")
    if not cfg:
        rep.skipped("[validation] 未配置 validation，跳过验收（本项目未声明「做成什么样算对」）")
        return

    commands = cfg.get("commands") or []
    if not commands:
        rep.skipped("[validation] validation.commands 为空，跳过验收")
        return

    schema = load_schema(SCHEMAS_DIR, "validation-command")
    if schema:
        for spec in commands:
            for e in validate(spec, schema):
                rep.failed("[validation] 验收命令不合规：%s" % e)

    ev_dir = os.path.join(ctx["config_dir"], cfg.get("evidence_dir", "ledger/evidence"))
    os.makedirs(ev_dir, exist_ok=True)
    timeout = cfg.get("timeout", 600)
    records = []

    for spec in commands:
        name = spec.get("name") or spec.get("run", "?")
        expect = spec.get("expect_exit", 0)
        cwd = resolve(ctx, spec.get("cwd", "."))
        started = time.time()

        try:
            # 固定按 UTF-8 解码：不用 text=True 的默认行为（走系统 locale），
            # 否则 Windows 的非 UTF-8 locale 下解不出中文输出，会抛
            # UnicodeDecodeError——验收门禁直接崩在读结果这一步。
            proc = subprocess.run(spec["run"], shell=True, cwd=cwd,
                                  capture_output=True, text=True, timeout=timeout,
                                  encoding="utf-8", errors="replace")
            code = proc.returncode
            out = (proc.stdout or "") + (proc.stderr or "")
        except subprocess.TimeoutExpired:
            code = None
            out = "超时 %d 秒" % timeout
        except OSError as e:
            code = None
            out = str(e)

        passed = _ok(code, expect)
        records.append({
            "name": name,
            "run": spec["run"],
            "cwd": spec.get("cwd", "."),
            "exit": code,
            "expect_exit": expect,
            "ok": passed,
            "duration_s": round(time.time() - started, 1),
            "tail": out[-2000:],
        })
        if passed:
            rep.passed("[validation] %s 通过（exit=%s）" % (name, code))
        else:
            rep.failed("[validation] %s 失败（exit=%s，期望 %s）—— %s"
                       % (name, code, expect, out.strip().splitlines()[-1:] or "无输出"))

    path = os.path.join(ev_dir, "validation.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"records": records}, f, ensure_ascii=False, indent=2)
        f.write("\n")

    rec_schema = load_schema(SCHEMAS_DIR, "evidence-record")
    if rec_schema:
        for rec in records:
            for e in validate(rec, rec_schema):
                rep.failed("[validation] 证据记录不合规：%s" % e)

    rep.passed("[validation] 证据已落盘 %s"
               % os.path.relpath(path, ctx["config_dir"]))
