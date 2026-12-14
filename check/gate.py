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

from core.context import (STRUCTURAL_TITLES, block_id, content_files,
                          parse_frontmatter, iter_blocks, parse_fields, prose,
                          read_text)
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

# 作用域类字段：这些名字不是本框架的约束字段，但它们是**已讨论的扩展点**，
# 不是笔误。出现即拒收，并指回记录。
#
# `scope` 已从本表移除：作用域自 0.3.0 起是一等字段（见 constraint.schema.json）。
# 但**只认 `scope` 这一个写法**——`globs`/`scopes`/`paths` 仍然拒收，
# 逼项目只用一个规范名，否则门禁、投影、平台三处各认一个名字，必然漂移。
SCOPE_FIELDS = {
    "scopes": "按目录生效（请改用 scope）",
    "paths": "按路径生效（请改用 scope）",
    "globs": "按文件匹配生效（请改用 scope）",
    "scene": "平台专有场景（写进文件头 frontmatter）",
}

SCOPE_HINT = ("—— 作用域用 `scope` 字段表达，语义见 "
              "DECISIONS.md D10 与 ROADMAP.md 欠账 C")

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


def _allowed_frontmatter(ctx):
    """文件头 frontmatter 的合法键：scope + 各启用投影器声明消费的键。

    平台专有键名（alwaysApply / description / scene）只出现在投影器里，
    门禁通过投影器的 FRONTMATTER 声明取并集——机制层不认识任何具体平台。
    不校验的话，frontmatter 就成了 schema 管不到的暗区，以后必然被塞满。
    """
    allowed = {"scope"}
    if not ctx.get("projection"):
        return allowed
    from projectors import registry
    try:
        hosts = registry.hosts(ctx)
    except RuntimeError:
        return allowed
    for name, _opts in hosts:
        try:
            mod = registry.load(name)
        except RuntimeError:
            continue
        for key in getattr(mod, "FRONTMATTER", ("scope",)):
            allowed.add(key)
    return allowed


def _scope_prefix_exists(ctx, pattern):
    """scope 的静态前缀是否真实存在——抓打错字。

    只查通配符之前那一段：`cldm_springcloud/**` 只看 `cldm_springcloud/`
    在不在。写错一个字会当场暴露；而这里要防的正是"写错路径导致规则静默空跑"。
    全树 glob 在大仓上代价太高，换不来更多保障。
    """
    head = pattern.replace("\\", "/")
    while head.startswith("./"):
        head = head[2:]
    head = head.lstrip("/")
    cut = len(head)
    for ch in "*?[":
        i = head.find(ch)
        if i >= 0:
            cut = min(cut, i)
    prefix = head[:cut].rstrip("/")
    if not prefix:
        return True  # 纯通配，无从校验
    return os.path.exists(os.path.join(ctx["project_root"], prefix))


def run(ctx, rep):
    files = _rule_files(ctx)
    if not files:
        rep.skipped("约束目录为空，或无参与门禁的文件：%s" % ctx["rules_dir"])
        return

    schema = load_schema(SCHEMAS_DIR, "constraint")
    allowed_fm = _allowed_frontmatter(ctx)
    total = 0
    rejected = 0
    # ID 全局唯一：retest 按 ID 摘规则，重复 ID 会让它删错对象
    seen_ids = {}

    for fn in files:
        text = read_text(os.path.join(ctx["rules_dir"], fn))

        # 文件头 frontmatter：作用域的声明位置。
        # 它不在任何 `##` 块里，按块解析是看不见的——所以必须单独校验，
        # 否则"写了 scope 但格式不对"会以空跑收场，一句话都不报。
        fm, _body, bad_lines = parse_frontmatter(text)
        for line in bad_lines:
            rejected += 1
            rep.failed("[gate] %s 文件头 frontmatter 无法解析：%s（只支持 key: value）"
                       % (fn, line))
        for key in fm:
            if key not in allowed_fm:
                rejected += 1
                rep.failed("[gate] %s 文件头 frontmatter 出现未知键 %s（允许：%s）"
                           % (fn, key, "、".join(sorted(allowed_fm))))

        scopes = set()
        if fm.get("scope"):
            scopes.add(fm["scope"])
            if not _scope_prefix_exists(ctx, fm["scope"]):
                rejected += 1
                rep.failed("[gate] %s frontmatter 的 scope 不命中任何真实路径：%s"
                           % (fn, fm["scope"]))

        for title, body in iter_blocks(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            total += 1
            fields = parse_fields(body)
            cid = block_id(title)

            # 块级 scope：允许单条约束单独声明作用域。
            # 同一文件内出现两个不同 scope 必须拒收——目录型加载点一个文件
            # 只有一个 frontmatter，不一致时投影出来就是错的（见 D10）。
            sc = fields.get("scope")
            if sc:
                scopes.add(sc)
                if not _scope_prefix_exists(ctx, sc):
                    rejected += 1
                    rep.failed("[gate] %s / %s 的 scope 不命中任何真实路径：%s"
                               % (fn, title, sc), cid)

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

        if len(scopes) > 1:
            rejected += 1
            rep.failed("[gate] %s 出现 %d 个不同 scope（%s）—— 目录型加载点"
                       "一个文件只能有一个 frontmatter，跨域的约束请拆文件"
                       % (fn, len(scopes), "、".join(sorted(scopes))))

    accepted = total - rejected
    if rejected:
        rep.warning("[gate] %d 条准入，%d 条拒收" % (accepted, rejected))
    elif total:
        rep.passed("[gate] %d 条约束全部满足双判据" % total)
