#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""项目层抽取器：数一数代码文件里有多少行。用来产生可被篡改的事实。"""

import os

NAME = "counter"


def extract(ctx):
    base = ctx.scope_path()
    total = 0
    files = 0
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules")]
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    total += len(f.readlines())
                files += 1
            except OSError:
                continue
    return [{
        "kind": "counters",
        "scope": ctx.opt("scope_label", "demo"),
        "items": [{"key": "files", "value": files}, {"key": "lines", "value": total}],
    }]
