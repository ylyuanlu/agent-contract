#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描插件。故意不声明 ENFORCES，用来验证双向一致性检查。"""

NAME = "scanner"
ENFORCES = []


def run(ctx, options):
    return [("ok", "扫描完成")]
