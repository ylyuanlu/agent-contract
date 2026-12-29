#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识校验 —— 字段是否合规。

按 schemas/knowledge-entry.schema.json 校验字段名、类型、取值范围。
知识不进阻断门禁（违反约束是问题，沉淀格式不合规只是该改），
但字段名写错会让 agent 读不懂，所以错误报出来。

判据见 CHARTER.md §1.1 与 schemas/knowledge-entry.md。
"""

import os
import time

from core.context import (STRUCTURAL_TITLES, block_id, content_files, iter_blocks,
                          parse_fields, read_text)
from core.schema import check_order, load_schema, validate

SCHEMAS_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "schemas")


def run(ctx, rep):
    kdir = ctx["knowledge_dir"]
    if not os.path.isdir(kdir):
        rep.skipped("知识目录不存在：%s" % kdir)
        return

    schema = load_schema(SCHEMAS_DIR, "knowledge-entry")
    if not schema:
        rep.failed("[knowledge] 读不到 schemas/knowledge-entry.schema.json")
        return

    files = content_files(kdir, ctx.get("rule_files_skip"))
    if not files:
        rep.skipped("知识目录为空，或无参与校验的文件：%s" % kdir)
        return

    total = 0
    bad = 0
    seen = {}
    this_month = time.strftime("%Y-%m")
    for fn in files:
        text = read_text(os.path.join(kdir, fn))
        for title, body in iter_blocks(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            fields = parse_fields(body)
            if not fields.get("claim"):
                continue
            total += 1
            cid = block_id(title)
            kid = cid or title.strip()
            if kid in seen:
                bad += 1
                rep.warning(
                    "[knowledge] %s / %s 的标识 %s 与 %s / %s 重复 —— "
                    "每条知识应有唯一 ID" % (fn, title, kid,
                                            seen[kid][0], seen[kid][1]), kid)
            else:
                seen[kid] = (fn, title)
            for e in validate(fields, schema):
                bad += 1
                rep.warning("[knowledge] %s / %s 字段不合规：%s" % (fn, title, e), cid)
            for hint in check_order(fields, schema):
                rep.warning("[knowledge] %s / %s %s" % (fn, title, hint), cid)
            exp = fields.get("expires")
            if exp and exp < this_month:
                rep.warning("[knowledge] %s / %s 已过期（%s）—— 复核后更新 expires，"
                            "或用 agentc retire 退役并留记录" % (fn, title, exp), cid)

    if total and not bad:
        rep.passed("[knowledge] %d 条知识全部合规" % total)
