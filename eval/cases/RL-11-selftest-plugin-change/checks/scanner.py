#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""没有 SELFTEST 的插件：基线放行，修改后必须被自检门禁拦下。"""

NAME = "scanner"
ENFORCES = ["RL-11"]


def run(ctx, options):
    return [("ok", "clean")]
