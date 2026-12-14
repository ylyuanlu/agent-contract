#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影校验 —— 加载点是否与真源一致。

投影器按配置挑选（projection.hosts），本文件不认识任何具体投影器。
加载点被手工改过，这里就会报。修法只有一个：改真源，重新投影。

可以同时投影多个 host——真源只有一份，加载点有几个由配置决定。

## 覆盖校验

多 host 分域之后，出现了一个新的静默失效：**一条约束没被任何 host 选中**，
就永远到不了 agent 面前，而门禁不会报错（门禁只管约束本身合不合规）、
投影比对也不会报错（比对的是"投出去的和真源一不一致"）。

这条约束就这么消失了，agent 照常写错代码，没有任何提示。
所以这里核对：**参与门禁的约束文件，每一份都至少被一个 host 选中**。
"""

import os

from core import project
from core.context import content_files
from projectors import registry


def _selected(ctx, hs):
    """全部 host 选中的真源文件集合（相对项目层目录）。"""
    out = set()
    for name, opts in hs:
        try:
            proj = registry.load(name)
        except RuntimeError:
            continue
        fn = getattr(proj, "selected", None)
        if fn is None:
            # 投影器没实现 selected 就算全部选中——不因为能力缺失而误报。
            for src in opts.get("sources", []):
                for fnm in os.listdir(os.path.join(ctx["config_dir"], src["dir"])):
                    out.add("%s/%s" % (src["dir"], fnm))
            continue
        for rel in fn(ctx, opts):
            out.add(rel)
    return out


def run(ctx, rep):
    if not ctx.get("projection"):
        rep.skipped("[projection] 未配置 projection，跳过加载点检查")
        return

    try:
        hs = registry.hosts(ctx)
    except RuntimeError as e:
        rep.failed("[projection] %s" % e)
        return

    bad = 0
    for name, opts in hs:
        try:
            proj = registry.load(name)
        except RuntimeError as e:
            rep.failed("[projection] %s" % e)
            return
        try:
            outs = project.collect(proj, ctx, opts)
        except RuntimeError as e:
            rep.failed("[projection] %s" % e)
            continue

        for dst, srcs in project.collisions(outs):
            rep.failed("[projection] %s：多份真源抢同一个加载点 %s"
                       % (name, os.path.relpath(dst, ctx["project_root"])))

        changed = project.diff(ctx, outs)
        if changed:
            bad += len(changed)
            rep.failed("[projection] %s：加载点与真源不一致 %d 处（运行 cli.py project）：%s"
                       % (name, len(changed),
                          ", ".join(os.path.relpath(d, ctx["project_root"])
                                    for d, _c in changed[:6])))
        else:
            rep.passed("[projection] %s：加载点与真源一致" % name)

    if not bad and not rep.fail:
        rep.passed("[projection] %d 个 host 全部同步" % len(hs))

    _coverage(ctx, rep, hs)


def _coverage(ctx, rep, hs):
    """每条参与门禁的约束，都必须至少被一个 host 选中。

    没被选中的约束不会出现在任何加载点里——agent 看不到它，
    而门禁与投影比对都不会报错。这类失效最难发现，所以在这里堵死。
    """
    rules_dir = ctx.get("rules_dir")
    if not rules_dir or not os.path.isdir(rules_dir):
        return

    selected = _selected(ctx, hs)
    missing = []
    for fn in content_files(rules_dir, ctx.get("rule_files_skip")):
        rel = "rules/%s" % fn
        if rel not in selected:
            missing.append(fn)

    if missing:
        rep.failed("[projection] %d 条约束没被任何 host 选中：%s —— "
                   "它们不会出现在任何加载点里，agent 看不到，"
                   "而门禁与投影比对都不会报错"
                   % (len(missing), "、".join(missing)))
