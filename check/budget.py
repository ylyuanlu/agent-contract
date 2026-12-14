#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
体积预算 —— 每个加载点是否还在自己的上限之内。

超限说明该收敛，而不是继续加规则。上限来自配置，不写死在代码里。

## 为什么是"每个加载点各限各的"

平台的限制不是一把尺子。合并型入口（AGENTS.md 这类单文件）和目录型规则槽
（`.trae/rules/` 这类可按目录/文件激活的目录）**上限本来就不一样**：前者一次
全量注入，后者只在相关文件被触碰时才带进来。

一个标量管全部会制造两种错误：小的那个把大的挤死，大的那个放过小的。
所以配置按加载点分组：

    budget.limits = [
      { name, paths: [...], limit_bytes }
    ]

`paths` 里是目录就**递归**算（平台读规则目录是递归的），是文件就按文件算。

## 口径：算"平台会读到的"，不是"框架生成的那几个"

超限时平台会截断——被截断的部分不是"没生效"，是"agent 以为没有这条约束"。
所以计数范围必须按平台真实读取口径：

    1. 框架生成的加载点（与 projection.target 一致）
    2. 平台会读、但框架不生成的文件（用户手工建的 CLAUDE.md 之类）

第 2 项是本模块存在的理由之一。它们不在投影清单里，不进 projection 检查，
但真实消耗额度。不算进来，预算会报"还有富余"，然后平台截断。
所以 **projection 的目标必须被 budget 覆盖**——这条由下面的覆盖校验强制，
否则改一个 target 就能让预算静默少算一个文件（假绿）。

## 估算注入量

字节数不等于上下文消耗。每池同时给出一个 token 估算（汉字≈1、其余≈1/3.5），
**只作观测，不参与判定**：真实上限与分词器口径都还没有可靠证据，
拿估算当门禁就是给假安全感（见 ROADMAP 欠账 D）。
"""

import os
import re

from core.context import resolve

CJK_RE = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")

# 0.3.0 之前的配置键。出现即拒收，不做兼容层——
# 静默接受旧形状等于继续用"一个标量管全部"，正是这次要修的东西。
LEGACY_KEYS = ("limit_bytes", "dirs", "extra_files", "host_files")


def _tokens(text):
    """粗估 token 数。只用于观测，不用于判定。"""
    cjk = len(CJK_RE.findall(text))
    return int(cjk + (len(text) - cjk) / 3.5)


def _read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def _measure(path):
    """返回 (字节数, 估算 token)。目录递归。不存在返回 (0, 0)。"""
    if os.path.isdir(path):
        total = 0
        chunks = []
        for dp, _dirs, files in os.walk(path):
            for fn in files:
                fp = os.path.join(dp, fn)
                try:
                    total += os.path.getsize(fp)
                except OSError:
                    continue
                chunks.append(_read(fp))
        return total, _tokens("\n".join(chunks))
    if os.path.isfile(path):
        try:
            size = os.path.getsize(path)
        except OSError:
            return 0, 0
        return size, _tokens(_read(path))
    return 0, 0


def _covers(target, paths):
    """加载点是否落在某个声明的路径之内（目录按前缀算）。"""
    for p in paths:
        if target == p or target.startswith(p.rstrip(os.sep) + os.sep):
            return True
    return False


def _coverage(ctx, rep, limits):
    """projection 产出的每个加载点都必须被某个 limit 覆盖。

    这条防的是假绿：改了 projection.target 却没改 budget，预算就会漏算
    那个文件、报"还有富余"，然后平台截断。
    """
    if not ctx.get("projection"):
        return
    from core import project
    from projectors import registry

    try:
        hosts = registry.hosts(ctx)
    except RuntimeError:
        return  # projection 检查自己会报，这里不重复

    declared = []
    for ent in limits:
        declared.extend(resolve(ctx, p) for p in (ent.get("paths") or []))

    for name, opts in hosts:
        try:
            proj = registry.load(name)
        except RuntimeError:
            continue
        try:
            outs = project.collect(proj, ctx, opts)
        except RuntimeError as e:
            rep.failed("[budget] %s" % e)
            return
        for dst, _content in outs:
            if _covers(os.path.abspath(dst), declared):
                continue
            rel = os.path.relpath(dst, ctx["project_root"]).replace(os.sep, "/")
            rep.failed("[budget] 加载点 %s 未被任何 budget.limits 覆盖 —— "
                       "改了 projection 却没同步预算，预算会报富余而平台实际截断" % rel)


def run(ctx, rep):
    cfg = ctx.get("budget")
    if not cfg:
        if ctx.get("projection"):
            rep.skipped("[budget] 未配置预算，加载点体积未受约束")
        return

    limits = cfg.get("limits")
    if not limits:
        stale = [k for k in LEGACY_KEYS if k in cfg]
        if stale:
            rep.failed("[budget] 配置形状已过期：budget.%s 自 0.3.0 起不再支持，"
                       "改用 budget.limits[]（按加载点分限）—— 见 CHANGELOG 0.3.0"
                       % stale[0])
        else:
            rep.skipped("[budget] budget.limits 为空，跳过体积检查")
        return

    for ent in limits:
        paths = ent.get("paths") or []
        name = ent.get("name") or "、".join(paths) or "(未命名)"
        limit = ent.get("limit_bytes")
        if not paths or limit is None:
            rep.failed("[budget] %s：缺少 paths 或 limit_bytes" % name)
            continue

        total = tokens = 0
        detail = []
        for rel in paths:
            size, tok = _measure(resolve(ctx, rel))
            if not size:
                continue
            total += size
            tokens += tok
            detail.append("%s %d B" % (rel, size))

        if not total:
            continue  # 路径还不存在（如尚未投影）：没东西就不占额度
        if total > limit:
            rep.failed("[budget] %s：%d B 超过上限 %d B（%s）"
                       % (name, total, limit, "，".join(detail)))
        else:
            rep.passed("[budget] %s：%d B / %d B（估算注入 ≈ %d tok）"
                       % (name, total, limit, tokens))

    _coverage(ctx, rep, limits)
