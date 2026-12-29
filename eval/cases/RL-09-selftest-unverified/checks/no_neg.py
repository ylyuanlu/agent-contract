#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""既没有 SELFTEST，也没有 NO_SELFTEST 的插件。"""

NAME = "no_neg"
ENFORCES = ["RL-09"]


def run(ctx, options):
    return [("ok", "未发现禁用标记")]
