#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影校验 —— 加载点是否与真源一致。

投影器按配置挑选（projection.hosts），本文件不认识任何具体投影器。
加载点被手工改过，这里就会报。修法只有一个：改真源，重新投影。

可以同时投影多个 host——真源只有一份，加载点有几个由配置决定。
"""

import os

from core import project
from projectors import registry


def run(ctx, rep):
    if not ctx.get("projection"):
        rep.skipped("[projection] 未配置 projection，跳过加载点检查")
        return

    try:
        hs = registry.hosts(ctx)
    except RuntimeError as e:
        rep.failed("[projection] %s" % e)
        return

    bad = 0
    for name, opts in hs:
        try:
            proj = registry.load(name)
        except RuntimeError as e:
            rep.failed("[projection] %s" % e)
            return
        try:
            outs = project.collect(proj, ctx, opts)
        except RuntimeError as e:
            rep.failed("[projection] %s" % e)
            continue

        for dst, srcs in project.collisions(outs):
            rep.failed("[projection] %s：多份真源抢同一个加载点 %s"
                       % (name, os.path.relpath(dst, ctx["project_root"])))

        changed = project.diff(ctx, outs)
        if changed:
            bad += len(changed)
            rep.failed("[projection] %s：加载点与真源不一致 %d 处（运行 cli.py project）：%s"
                       % (name, len(changed),
                          ", ".join(os.path.relpath(d, ctx["project_root"])
                                    for d, _c in changed[:6])))
        else:
            rep.passed("[projection] %s：加载点与真源一致" % name)

    if not bad and not rep.fail:
        rep.passed("[projection] %d 个 host 全部同步" % len(hs))
