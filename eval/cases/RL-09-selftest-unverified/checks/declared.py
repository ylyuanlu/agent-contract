#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""显式声明尚未提供负样例的插件。"""

NAME = "declared"
ENFORCES = ["RL-91"]
NO_SELFTEST = "负样例夹具将在接入真实扫描器后补充"


def run(ctx, options):
    return [("ok", "未发现禁用标记")]
