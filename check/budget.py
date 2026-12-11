#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
体积预算 —— 加载点是否还在 agent 一次能读完的规模内。

超限说明该收敛，而不是继续加规则。上限来自配置，不写死在代码里。
"""

import os

from core.context import resolve


def run(ctx, rep):
    cfg = ctx.get("budget")
    if not cfg:
        return
    limit = cfg.get("limit_bytes", 32768)
    total = 0
    for d in cfg.get("dirs", []):
        p = resolve(ctx, d)
        if not os.path.isdir(p):
            continue
        for fn in os.listdir(p):
            fp = os.path.join(p, fn)
            if os.path.isfile(fp):
                total += os.path.getsize(fp)
    for f in cfg.get("extra_files", []):
        p = resolve(ctx, f)
        if os.path.isfile(p):
            total += os.path.getsize(p)

    if total > limit:
        rep.failed("[budget] 加载点体积 %d B 超过上限 %d B" % (total, limit))
    else:
        rep.passed("[budget] 加载点体积 %d B / %d B" % (total, limit))
