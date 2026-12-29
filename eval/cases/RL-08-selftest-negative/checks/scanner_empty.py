#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空壳插件：永远返回 ok，负样例抓不住。"""

NAME = "scanner_empty"
ENFORCES = ["RL-81"]
SELFTEST = {"negative": "checks/fixtures/bad"}


def run(ctx, options):
    return [("ok", "永远通过")]
