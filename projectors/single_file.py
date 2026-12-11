#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影器：单文件型加载点 —— 多个源文件合并成一个加载点。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

有些 agent 只读仓库根的一个文件（如 AGENTS.md、CLAUDE.md）。
这个投影器把项目层的真源按顺序合并进那一个文件，
让 agent 在一次开场里拿到全部约束与知识。

配置（每个 host 一份）：
    projector:   "single_file"
    target:      "AGENTS.md"          # 相对项目根
    sources:
      - { dir: "rules",     ext: ".md" }
      - { dir: "knowledge", ext: ".md" }
    entry_map:   { "rules/_entry.md": "rules/00-workspace.md" }
    skip:        []
    header:      "可选的抬头文本"

合并顺序按 sources 的顺序，同一目录下按文件名排序——
真源的顺序即加载顺序，agent 读到的优先级由此确定。
"""

import os

from core.context import is_skipped, resolve
from core.project import read_text

NAME = "single_file"


def outputs(ctx, opts):
    cfg_dir = ctx["config_dir"]
    skip = set(opts.get("skip", []))
    entry_map = opts.get("entry_map") or {}
    dst = resolve(ctx, opts.get("target", "AGENTS.md"))

    chunks = []
    header = opts.get("header")
    if header:
        chunks.append(header.rstrip() + "\n")

    for src in opts.get("sources", []):
        d = os.path.join(cfg_dir, src["dir"])
        if not os.path.isdir(d):
            continue
        ext = src.get("ext", ".md")
        files = []
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(ext) or fn in skip:
                continue
            src_abs = os.path.join(d, fn)
            # 相对路径统一用 /：entry_map 的键写的是 "rules/_entry.md"，
            # Windows 上拼出来的会是 "rules\_entry.md"，对不上。
            src_rel = os.path.relpath(src_abs, cfg_dir).replace(os.sep, "/")
            if src_rel not in entry_map and is_skipped(fn, ctx.get("rule_files_skip")):
                continue
            files.append(src_abs)
        for f in files:
            content = read_text(f)
            if content.strip():
                chunks.append(content.rstrip() + "\n")

    return [(dst, "\n".join(chunks))]
