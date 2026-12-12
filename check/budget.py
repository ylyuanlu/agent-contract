#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
体积预算 —— 加载点是否还在 agent 一次能读完的规模内。

超限说明该收敛，而不是继续加规则。上限来自配置，不写死在代码里。

## 口径：算"所有加载点的合计"，不是"框架自己生成的那几个"

主流 IDE 对规则条数与总体积有硬限制，超了就截断——被截断的部分不是"没生效"，
是"agent 以为没有这条约束"。所以预算必须按**平台真实的读取口径**算：

    合计 = 平台会读取的所有规则文件的字节数

三个来源都要算，一个都不能少：

    1. 配置里的目录（budget.dirs）——框架生成，加载点目录
    2. 配置里的单文件（budget.extra_files）——框架生成的合并型加载点
    3. 平台会读、但框架不生成的文件（budget.host_files）——**用户手工建的**

第 3 项是本模块存在的理由。框架只生成 AGENTS.md，但用户可能手工建了
CLAUDE.md 或 CLAUDE.local.md——平台同样会读它们，同样占配额。
它们不在框架的投影清单里，不进 projection 检查，但它们真实消耗着
agent 能读到的额度。不算进来，预算就会报"还有富余"，然后平台截断。

**目录要递归算。** 平台读规则目录是递归的（子目录里的规则照样生效），
只算第一层会漏掉真实占用。

host_files 是配置项而不是常量：哪个平台读哪些文件是平台的事实，
写死在代码里就等于让机制层认识具体平台，换平台时改的是机制层——
这正是 CHARTER §6 禁止的污染。配置由项目层声明。
"""

import os

from core.context import resolve


def _dir_size(path):
    """目录内所有文件的字节数（递归）。"""
    total = 0
    for dp, _dirs, files in os.walk(path):
        for fn in files:
            fp = os.path.join(dp, fn)
            try:
                total += os.path.getsize(fp)
            except OSError:
                continue
    return total


def _collect(ctx, cfg):
    """返回 [(标签, 字节数)]，覆盖平台会读到的全部规则文件。"""
    items = []

    for d in cfg.get("dirs", []):
        p = resolve(ctx, d)
        if os.path.isdir(p):
            size = _dir_size(p)
            if size:
                items.append((d, size))

    for f in cfg.get("extra_files", []):
        p = resolve(ctx, f)
        if os.path.isfile(p):
            items.append((f, os.path.getsize(p)))

    # 平台会读、但框架不生成的文件（用户手工建的）。
    # 不存在就不算——没建过的东西不占额度。
    for f in cfg.get("host_files", []):
        p = resolve(ctx, f)
        if os.path.isfile(p):
            items.append((f, os.path.getsize(p)))

    return items


def run(ctx, rep):
    cfg = ctx.get("budget")
    if not cfg:
        return
    limit = cfg.get("limit_bytes", 32768)

    items = _collect(ctx, cfg)
    total = sum(size for _label, size in items)

    if total > limit:
        detail = "，".join("%s %d B" % (label, size) for label, size in items)
        rep.failed("[budget] 加载点体积 %d B 超过上限 %d B（%s）"
                   % (total, limit, detail))
    else:
        rep.passed("[budget] 加载点体积 %d B / %d B" % (total, limit))
