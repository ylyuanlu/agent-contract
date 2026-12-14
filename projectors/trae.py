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
      - { dir: "rules", ext: ".md", target: ".trae/rules",
          only: ["group-a.md"], exclude: [] }
    entry_map: { "rules/_entry.md": ".trae/rules/00-workspace.md" }
    fields:  ["statement", "failure_mode", "escalation"]
    skip: ["_draft.md"]

## 作用域 → 平台生效方式

目录型加载点的意义在于**按需激活**：不是所有约束都该每轮进上下文。
真源在文件头 frontmatter 里写 `scope`（或块内写 `scope` 字段），本投影器把它
翻译成平台的生效方式：

    scope 存在 → alwaysApply: false + globs: <scope>   # 只在触碰匹配文件时进
    scope 缺失 → alwaysApply: true                      # 常驻

平台专有键名（globs / alwaysApply / description / scene）只出现在本文件里，
不污染 core/：换平台就是换一个投影器，机制层一行不用改。
"""

import os

from core.context import FIELD_RE, read_text, resolve
from core.project import render_blocks, selected_sources, parse_frontmatter

NAME = "trae"

# 本投影器消费的文件头 frontmatter 键。门禁按各 host 的并集校验白名单——
# 不认识就拒收，免得 frontmatter 变成 schema 管不到的暗区。
FRONTMATTER = ("scope", "alwaysApply", "description", "scene")


def _scope_of(fm, body):
    """取该文件的作用域：文件头优先，其次块内字段。

    门禁已保证同一文件内所有 scope 一致，所以取第一个就够了。
    """
    if fm.get("scope"):
        return fm["scope"]
    for line in body.splitlines():
        m = FIELD_RE.match(line)
        if m and m.group(1) == "scope" and m.group(2).strip():
            return m.group(2).strip()
    return ""


def _frontmatter(fm, scope):
    """生成加载点的 frontmatter 块。

    ## 键值必须用空格分隔，且冒号后不能有空格

    平台的 frontmatter 解析器按**空格**切分键值对，不是按行：

        n.split(" ")   →  ["alwaysApply:", "false", "globs:", "xxx"]

    由此得出两条硬要求（都是按实现实测出来的，不是从文档读来的）：

    1. **键值对之间用空格分隔，不能用换行。** 换行分隔时整段只切出一个
       键值对，后面的键全部丢失，模式退化成 Manual——规则永远不自动激活。
    2. **冒号后不能有空格。** `globs: xxx` 会被切成 `"globs:"` 与 `"xxx"`
       两段，前者取不到值，globs 变成空数组——规则同样永不激活，而且不报错。

    所以生成的形态是 `alwaysApply:false globs:<pattern>`。
    这与平台自己写文件的形态一致（它的序列化器用空格 join）。
    """
    parts = []
    if scope:
        parts.append("alwaysApply:false")
        parts.append("globs:%s" % scope)
    else:
        always = str(fm.get("alwaysApply", "true")).strip().lower()
        parts.append("alwaysApply:%s" % ("false" if always == "false" else "true"))
    for key in ("description", "scene"):
        if fm.get(key):
            parts.append("%s:%s" % (key, fm[key]))
    if not parts:
        return ""
    return "---\n" + " ".join(parts) + "\n---\n\n"


def selected(ctx, opts):
    """本 host 选中哪些真源文件（相对项目层目录）。"""
    return [rel for rel, _src in selected_sources(ctx, opts)]


def outputs(ctx, opts):
    """构造 (加载点绝对路径, 内容) 列表。

    跳过规则与门禁共用同一套（core.project.select_files）：
    下划线开头的示例文件、rule_files_skip 里的文件，都不下发给 agent。
    否则会出现"门禁跳过示例、投影却把它下发"的错位。
    例外：include 显式点名的文件、entry_map 显式指定的文件一律投影。
    """
    cfg_dir = ctx["config_dir"]
    entry_map = opts.get("entry_map") or {}
    keep = opts.get("fields")
    pairs = []

    for rel, src in selected_sources(ctx, opts):
        src_abs = os.path.join(cfg_dir, rel)
        fn = os.path.basename(rel)
        target = resolve(ctx, src["target"])
        pairs.append((src_abs, fn, os.path.join(target, fn)))

    # 入口文件常需要改名（如 _entry.md → 00-workspace.md）
    for src_rel, dst_rel in entry_map.items():
        src_abs = os.path.join(cfg_dir, src_rel)
        if not os.path.isfile(src_abs):
            continue
        fn = os.path.basename(src_abs)
        pairs = [p for p in pairs if p[1] != fn]
        pairs.append((src_abs, fn, resolve(ctx, dst_rel)))

    outs = []
    for src_abs, _fn, dst_abs in pairs:
        text = read_text(src_abs)
        if not text:
            continue
        fm, body, _bad = parse_frontmatter(text)
        scope = _scope_of(fm, body)
        body = render_blocks(body, keep)
        outs.append((dst_abs, _frontmatter(fm, scope) + body))
    return outs
