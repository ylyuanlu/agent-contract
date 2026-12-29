#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
示例检查插件 —— 照着它写自己的。

复制到项目层 `checks/` 下，在 project.json 的 checks 数组里登记，
然后把约束的 `enforcer` 字段写成这里的 NAME。

协议：
    NAME      插件名，缺省用文件名。约束的 enforcer 字段引用它
    ENFORCES  本插件负责执行的约束 ID。门禁会校验两边一致
    run(ctx, options) -> [(level, message)] 或 [(level, message, constraint_id)]

level 取 "fail" / "warn" / "ok"。带第三个元素（约束 ID）表示这条发现
归因于该约束——删除测试据此判断"这条约束是否还在拦真实问题"。

**归因后的级别由约束自己声明的模式决定**：约束写 `enforcer: example（阻断）`
就阻断，写 `（警告）` 就只告警。插件只需如实报告"发现了什么"。

ctx 提供什么见 core/context.py 的 build_context：
    ctx["project_root"]   项目根绝对路径
    ctx["rules_dir"]      项目层规则目录绝对路径
    ctx["facts"]          事实层内容
    ctx["config_dir"]     项目层配置目录绝对路径
"""

import os
import re

NAME = "example"
ENFORCES = []
# ENFORCES 列出本插件负责执行的约束 ID。门禁会校验两边一致：
# 约束的 enforcer 字段写了本插件，ENFORCES 里也必须有这条约束的 ID；
# 反过来，ENFORCES 里的 ID 在项目层必须真实存在。
# 写错任何一边，门禁都会阻断——因为那意味着"约束声称有人管，实际没人管"。
#
# 物理执行要能证明：让插件负责真实约束时，请提供负样例（agentc selftest 会跑）：
#   SELFTEST = {"negative": "checks/fixtures/bad",  # 相对项目层配置目录（project.json 所在目录）
#               "positive": "checks/fixtures/good", # 可选：合规基线
#               "constraint": "ARCH-01"}            # 多约束插件必须指定
# 暂时无法提供时显式声明原因，否则 selftest 会判失败：
#   NO_SELFTEST = "原因"


def run(ctx, options):
    """示例实现：检查项目里有没有留下 TODO 标记。

    这只是演示怎么写。换成你自己的检查——但保持一件事不变：
    发现问题时尽量带上约束 ID，让门禁能验证"谁在管这件事"。
    """
    pattern = options.get("pattern", "TODO")
    roots = options.get("roots") or ["."]
    rx = re.compile(pattern)
    # 项目层自己（约束、台账、插件配置）不是被检查的代码，跳过去——
    # 否则本插件会在自己的 options 里找到 pattern，报出一堆假命中。
    config_dir = os.path.abspath(ctx["config_dir"])

    hits = []
    for rel_root in roots:
        base = os.path.join(ctx["project_root"], rel_root)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            here = os.path.abspath(dirpath)
            if here == config_dir or here.startswith(config_dir + os.sep):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames
                           if d not in (".git", "node_modules", "__pycache__", "target")]
            for fn in sorted(filenames):
                path = os.path.join(dirpath, fn)
                try:
                    with open(path, encoding="utf-8", errors="ignore") as f:
                        for i, line in enumerate(f, 1):
                            if rx.search(line):
                                hits.append((os.path.relpath(path, ctx["project_root"]), i))
                except OSError:
                    continue

    if not hits:
        return [("ok", "未发现 %s 标记" % pattern)]

    shown = "、".join("%s:%d" % h for h in hits[:5])
    more = "（共 %d 处）" % len(hits) if len(hits) > 5 else ""
    msg = "发现 %d 处 %s 标记：%s%s" % (len(hits), pattern, shown, more)
    # 带上约束 ID（第三个元素），这条发现就归因到那条约束名下。
    # 门禁据此验证"谁在管这件事"，删除测试据此判断这条约束是否还在拦真实问题。
    cid = ENFORCES[0] if ENFORCES else None
    return [("warn", msg, cid)] if cid else [("warn", msg)]
