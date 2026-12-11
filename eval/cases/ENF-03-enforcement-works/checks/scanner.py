#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描插件：发现禁用标记就报，归因到 ENFORCES 里的约束。"""

import os
import re

NAME = "scanner"
ENFORCES = ["ENF-03"]


def run(ctx, options):
    rx = re.compile(options.get("pattern", "FORBIDDEN"))
    base = os.path.join(ctx["project_root"], "src")
    hits = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules")]
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, 1):
                        if rx.search(line):
                            hits.append("%s:%d" % (
                                os.path.relpath(path, ctx["project_root"]), i))
            except OSError:
                continue

    if not hits:
        return [("ok", "未发现禁用标记")]

    msg = "发现 %d 处禁用标记：%s" % (len(hits), "、".join(hits[:5]))
    cid = ENFORCES[0] if ENFORCES else None
    return [("fail", msg, cid)] if cid else [("fail", msg)]
