#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影器：目录型加载点 —— 每个源文件投影成一个加载点文件。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。
真源位置、加载点位置、入口改名映射、跳过清单，全部来自配置。

设计立场：投影物是**生成物**，可随时删掉重建。谁手工改了加载点，
下一次 check 就会报"与真源不一致"，而不是让两份内容各自漂移。

配置（每个 host 一份）：
    projector:   "trae"
    sources:
      - { dir: "rules",  ext: ".md", target: ".trae/rules" }
    entry_map: { "rules/_entry.md": ".trae/rules/00-workspace.md" }
    skip: ["_draft.md"]

注：框架默认不启用本投影器（只投 AGENTS.md）。
它实现的是**通用**的"目录型"机制——平台原生规则槽在需要表达作用域时才会用上，
触发条件见 DECISIONS.md D10 与 ROADMAP.md 欠账 C。
"""

import os

from core.context import is_skipped, resolve
from core.project import read_text

NAME = "trae"


def outputs(ctx, opts):
    """构造 (加载点绝对路径, 内容) 列表。

    跳过规则与门禁共用同一套（core.context.is_skipped）：
    下划线开头的示例文件、rule_files_skip 里的文件，都不下发给 agent。
    否则会出现"门禁跳过示例、投影却把它下发"的错位。
    例外：entry_map 显式指定的文件一律投影（入口文件需要改名，语义上不同）。
    """
    cfg_dir = ctx["config_dir"]
    skip = set(opts.get("skip", []))
    entry_map = opts.get("entry_map") or {}
    pairs = []

    for src in opts.get("sources", []):
        d = os.path.join(cfg_dir, src["dir"])
        if not os.path.isdir(d):
            continue
        ext = src.get("ext", ".md")
        target = resolve(ctx, src["target"])
        if src.get("recursive"):
            walker = ((dp, fn) for dp, _, fs in os.walk(d) for fn in fs)
        else:
            walker = ((d, fn) for fn in os.listdir(d))
        for dp, fn in sorted(walker):
            if not fn.endswith(ext) or fn in skip:
                continue
            src_abs = os.path.join(dp, fn)
            # 相对路径统一用 /：entry_map 的键写的是 "rules/_entry.md"，
            # Windows 上拼出来的会是 "rules\_entry.md"，对不上。
            src_rel = os.path.relpath(src_abs, cfg_dir).replace(os.sep, "/")
            if src_rel not in entry_map and is_skipped(fn, ctx.get("rule_files_skip")):
                continue
            sub = os.path.relpath(dp, d)
            dst_abs = os.path.join(target, fn) if sub == "." \
                else os.path.join(target, sub, fn)
            pairs.append((src_abs, src_rel, dst_abs))

    # 入口文件常需要改名（如 _entry.md → 00-workspace.md）
    outs = []
    mapped = set()
    for src_rel, dst_rel in entry_map.items():
        src_abs = os.path.join(cfg_dir, src_rel)
        if not os.path.isfile(src_abs):
            continue
        pairs = [p for p in pairs if p[1] != src_rel]
        pairs.append((src_abs, src_rel, resolve(ctx, dst_rel)))
        mapped.add(resolve(ctx, dst_rel))

    for src_abs, _src_rel, dst_abs in pairs:
        content = read_text(src_abs)
        if content:
            outs.append((dst_abs, content))
    return outs
