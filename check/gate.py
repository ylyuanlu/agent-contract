#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
门禁 —— 双判据准入。

规则：一条约束必须同时给出 `failure_mode` 与 `retirement_signal`，否则**拒收**。
详见 CHARTER.md §3 与 schemas/constraint.md。

拒收是阻断，不是警告。"先合进去以后补"在这里不成立——
没有失效模式的约束是偏好，没有退役信号的约束是负债。

判据以 schemas/constraint.schema.json 为准（字段名、类型、必填、取值范围），
本模块只做两件 schema 不做的事：
1. 把"缺哪个字段"翻译成人能读懂的后果
2. 把正文（prose）视作合法的 statement——要求每条规则都写
   `statement:` 只是形式主义，正文同样是可读的陈述
"""

import os

from core.context import (STRUCTURAL_TITLES, block_id, content_files, iter_blocks,
                          parse_fields, prose, read_text)
from core.schema import check_order, load_schema, validate

# 缺字段的后果说明。schema 只说"缺哪个"，这里说"缺了会怎样"。
WHY = {
    "statement": "不知道要遵守什么",
    "failure_mode": "不知道违反会出什么事，无法判断该不该遵守",
    "retirement_signal": "永远删不掉，规则只增不减",
}

OPTIONAL = (
    ("evidence", "指针缺失，无法发现约束已失效"),
)

# 作用域类字段：框架目前不支持，但这是**已讨论的扩展点**，不是笔误。
#
# 出现这些字段，说明写的人想表达"这条约束只在某个范围内生效"。
# 而框架的约束 schema 里没有作用域维度——所有约束都是全项目适用。
# 这个事实有记录（DECISIONS.md D10、ROADMAP.md 欠账 C），所以报错时
# 必须指过去，而不是只说一句"未知字段"。
#
# 只列确属作用域/激活语义的字段，不猜其他。判据相同：加进来一个名字，
# 就等于承认框架认这个概念；认错了比不认更糟。
#
# 只列能被解析成字段的名字：core/context.py 的字段正则只认小写字母与下划线，
# 驼峰写法（如 alwaysApply）会被当成正文，不会走到这里。
SCOPE_FIELDS = {
    "scope": "按目录生效",
    "scopes": "按目录生效",
    "paths": "按路径生效",
    "globs": "按文件匹配生效",
    "scene": "平台专有场景（如提交信息）",
}

SCOPE_HINT = ("—— 这不是笔误，是已讨论的扩展点：作用域扩展见 "
               "DECISIONS.md D10 与 ROADMAP.md 欠账 C，不要在规则里绕过")

SCHEMAS_DIR = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "schemas")


def _rule_files(ctx):
    return content_files(ctx["rules_dir"], ctx.get("rule_files_skip"))


def _translate(err):
    """把 schema 的错误翻译成带后果说明的措辞。"""
    for key, why in WHY.items():
        if err == "缺少必填字段 %s" % key:
            return "缺少 %s（%s）" % (key, why)
    # 作用域类字段指回已讨论的扩展点，见 SCOPE_FIELDS 处的说明。
    for field, meaning in SCOPE_FIELDS.items():
        if err == "未知字段 %s" % field:
            return "未知字段 %s（%s）%s" % (field, meaning, SCOPE_HINT)
    return err


def run(ctx, rep):
    files = _rule_files(ctx)
    if not files:
        rep.skipped("约束目录为空，或无参与门禁的文件：%s" % ctx["rules_dir"])
        return

    schema = load_schema(SCHEMAS_DIR, "constraint")
    total = 0
    rejected = 0
    # ID 全局唯一：retest 按 ID 摘规则，重复 ID 会让它删错对象
    seen_ids = {}

    for fn in files:
        text = read_text(os.path.join(ctx["rules_dir"], fn))
        for title, body in iter_blocks(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            total += 1
            fields = parse_fields(body)
            cid = block_id(title)

            # 正文可以充当 statement
            checked = dict(fields)
            if not checked.get("statement") and prose(body):
                checked["statement"] = prose(body)

            if schema:
                for e in validate(checked, schema):
                    rejected += 1
                    rep.failed("[gate] %s / %s %s —— 拒收"
                               % (fn, title, _translate(e)), cid)
                for hint in check_order(checked, schema):
                    rep.warning("[gate] %s / %s %s" % (fn, title, hint), cid)
            else:
                # 没有 schema 就退回手写判据
                if not checked.get("statement"):
                    rejected += 1
                    rep.failed("[gate] %s / %s 缺少 statement（%s）—— 拒收"
                               % (fn, title, WHY["statement"]), cid)
                for k in ("failure_mode", "retirement_signal"):
                    if not checked.get(k):
                        rejected += 1
                        rep.failed("[gate] %s / %s 缺少 %s（%s）—— 拒收"
                                   % (fn, title, k, WHY[k]), cid)

            for k, why in OPTIONAL:
                if not fields.get(k):
                    rep.warning("[gate] %s / %s 未写 %s（%s）"
                                % (fn, title, k, why), cid)

            if not cid:
                rep.warning("[gate] %s / %s 未见 ID（建议 <域>-<序号>）"
                            % (fn, title))
            elif cid in seen_ids:
                rep.failed("[gate] %s / %s 的 ID %s 与 %s 重复"
                           % (fn, title, cid, seen_ids[cid]), cid)
            else:
                seen_ids[cid] = "%s / %s" % (fn, title)

    accepted = total - rejected
    if rejected:
        rep.warning("[gate] %d 条准入，%d 条拒收" % (accepted, rejected))
    elif total:
        rep.passed("[gate] %d 条约束全部满足双判据" % total)
