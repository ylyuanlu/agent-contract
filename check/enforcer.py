#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
执行通道校验 —— 约束的 `enforcer` 是否真的指向一个在跑的检查。

这是"约束的物理执行"这条链的完整性检查。三处对不上就报错：

1. **约束写了 enforcer，但插件没登记** —— 约束声称有人管，实际没人管。
2. **插件声明 ENFORCES 里有这个约束 ID，但约束的 enforcer 不是它** ——
   两边指向不一致，约束实际处于无人执行状态。
3. **插件归因到一个不存在的约束 ID** —— 插件在报告一件已经没有约束的事。

这三条就是"契约漂移"在执行层的形态：约束与执行它的东西对不上。
没有这个检查，`enforcer` 字段就只是给人看的装饰文字。

判定见 CHARTER.md §3。
"""

import os

from core.context import constraint_index
from core.plugins import collect


def run(ctx, rep):
    index = constraint_index(ctx)
    plugins = collect(ctx)
    plugin_names = {p[0] for p in plugins}

    if not index:
        rep.skipped("[enforcer] 无约束可校验")
        return

    # 1) 约束的 enforcer 指向的插件必须存在
    for cid, info in sorted(index.items()):
        name = info["enforcer"]
        if not name or name == "人工":
            continue
        if name not in plugin_names:
            rep.failed("[enforcer] %s / %s 的 enforcer 指向未登记的插件 %s"
                       % (info["file"], cid, name), cid)
        elif name not in _enforcers_of(plugins, cid):
            # 2) 双向一致：这条约束自己指向的插件，必须也声明管它。
            # 不分模式——模式只决定"违规算阻断还是告警"，不决定"算不算归因"。
            # 不归因的话，删除测试就看不出这条约束还在拦真实问题。
            rep.failed("[enforcer] %s / %s 由 %s 执行，但该插件未声明 ENFORCES 含 %s"
                       % (info["file"], cid, name, cid), cid)

    # 3) 插件归因到不存在的约束
    for name, mod, enforces, _opts, _path in plugins:
        for cid in enforces:
            if cid not in index:
                rep.failed("[enforcer] 插件 %s 声明执行 %s，但项目层没有这条约束"
                           % (name, cid), cid)

    if not rep.fail:
        rep.passed("[enforcer] %d 条约束的执行指向一致" % len(index))


def _enforcers_of(plugins, cid):
    """声明执行这条约束的插件名集合。"""
    out = set()
    for name, mod, enforces, _opts, _path in plugins:
        if cid in enforces:
            out.add(name)
    return out
