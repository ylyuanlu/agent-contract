#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影器：单文件型加载点 —— 多个源文件合并成一个加载点。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

有些 agent 只读仓库根的一个文件（如 AGENTS.md、CLAUDE.md）。
这个投影器把项目层的真源按顺序合并进那一个文件。
**这里只该放"每次都必须在场"的约束**——需要按目录/任务才会用上的，
交给目录型投影器（projectors/trae.py），否则单一加载点会先被撑爆。

配置（每个 host 一份）：
    projector:   "single_file"
    target:      "AGENTS.md"          # 相对项目根
    sources:
      - { dir: "rules", ext: ".md",
          include: ["_entry.md"],          # 可选：强制加入（入口文件）
          only: ["_entry.md", "group-a.md"],   # 可选：白名单
          exclude: ["_draft.md"] }               # 可选：排除这些
    order:       ["_entry.md", "forbidden.md"]      # 加载优先级，按声明排
    fields:      ["statement", "failure_mode", "escalation"]   # 可选：下发哪些字段
    skip:        []
    header:      "可选的抬头文本"

不再支持 `entry_map`：合并成一个文件时"给源文件改名"没有意义。
需要控制顺序用 `order`，需要控制选材用 `include`/`exclude`。
（目录型投影器仍支持 entry_map，那里改名是真实的产物变化。）

`fields` 不写 = 整份下发；写了 = 只下发这些字段 + 正文。
给门禁看的维护字段（evidence / retirement_signal / enforcer / provenance）
不该进加载点——它们不帮 agent 做事，只占额度。
"""

import os

from core.context import read_text, resolve
from core.project import (render_blocks, select_files, strip_frontmatter)

NAME = "single_file"

# 本投影器认得文件头 frontmatter 里哪些键（供门禁校验白名单）。
# 合并不保留 frontmatter，这里只用于让门禁知道"作用域声明可以写在这里"。
FRONTMATTER = ("scope",)


def outputs(ctx, opts):
    if opts.get("entry_map"):
        raise RuntimeError(
            "single_file 不支持 entry_map（合并成一个文件时改名没有意义）"
            "——控制顺序用 order，控制选材用 sources[].include/exclude")
    cfg_dir = ctx["config_dir"]
    skip = opts.get("skip", [])
    rule_skip = ctx.get("rule_files_skip")
    order = opts.get("order", [])
    keep = opts.get("fields")
    dst = resolve(ctx, opts.get("target", "AGENTS.md"))

    chunks = []
    header = opts.get("header")
    if header:
        chunks.append(header.rstrip() + "\n")

    for src in opts.get("sources", []):
        d = os.path.join(cfg_dir, src["dir"])
        names = select_files(
            d,
            ext=src.get("ext", ".md"),
            only=src.get("only"),
            include=src.get("include"),
            exclude=src.get("exclude"),
            order=order,
            skip=skip,
            rule_skip=rule_skip,
        )
        for fn in names:
            text = strip_frontmatter(read_text(os.path.join(d, fn)))
            text = render_blocks(text, keep)
            if text.strip():
                chunks.append(text.rstrip() + "\n")

    return [(dst, "\n".join(chunks))]
