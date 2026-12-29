#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""没有 SELFTEST 的存量插件。"""

NAME = "scanner"
ENFORCES = ["RL-12"]


def run(ctx, options):
    return [("ok", "clean")]
