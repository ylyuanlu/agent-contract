#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
项目层检查插件 —— 契约层唯一的"物理执行"通道。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

## 为什么存在

约束里那行 `enforcer:` 曾经只是给人看的文字：它说"这条由某个检查负责"，
但没有任何代码读过它。结果是"约束的行为"从未被执行，agent 读到那行会以为
有检查在跑，实际没有。

现在 `enforcer` 是一份**可校验的指向**：门禁会确认它指向的插件真实存在、
插件声明的约束 ID 真实存在，两边对不上就报错。这条链一断，约束的
"物理执行"就是假的。

## 插件协议 v2

放在项目层 `checks/` 下的一个 .py 文件，在 project.json 的 `checks` 数组里登记：

    NAME = "custom_sql"              # 可选，缺省用文件名
    ENFORCES = ["CRUD-03"]           # 可选，本插件负责执行哪些约束的 ID
    def run(ctx, options) -> [(level, message)] 或 [(level, message, constraint_id)]

三级返回：
    ("fail", msg, "CRUD-03")   归因到某条约束
    ("warn", msg, "CRUD-03")   归因到某条约束
    ("fail", msg)              无归因——全局问题（如插件自身配置错误）

带 constraint_id 的结果会被门禁归到那条约束名下。
**归因后的级别由约束自己声明的模式决定**：约束写 `enforcer: xxx（阻断）` 就阻断，
写 `（警告）` 就只告警。插件只负责"发现问题有多严重"，这条约束有多重由约束自己说。

带 constraint_id 的结果会被门禁归到那条约束名下：
约束没写 `enforcer`，或者写的不是这个插件，就是"约束指向与执行不一致"。
这正是"契约漂移"在执行层的形态。
"""

import importlib.util
import os

from core.context import constraint_index

LEVELS = ("fail", "warn", "ok")


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _module_name(spec, path):
    if spec.get("name"):
        return spec["name"]
    return os.path.splitext(os.path.basename(path))[0]


def collect(ctx):
    """收集项目层登记的插件。

    返回 [(名字, 模块, 声明的 ENFORCES, options)]。
    加载失败的插件跳过并记录，由调用方报告。
    """
    out = []
    for spec in ctx.get("checks", []):
        path = os.path.join(ctx["config_dir"], spec["module"])
        if not os.path.isfile(path):
            continue
        name = _module_name(spec, path)
        try:
            mod = _load(path, "plugin_" + name)
        except Exception:
            continue
        enforces = list(getattr(mod, "ENFORCES", []) or [])
        out.append((name, mod, enforces, spec.get("options") or {}, path))
    return out


def run_all(ctx, rep):
    """执行全部插件，把结果按约束归因后写进报告。

    返回归因字典 {约束ID: [(level, msg)]}，供删除测试判断"这条约束是否还在产生信号"。

    归因的发现，级别由**约束自己声明的模式**决定，不由插件决定：
    约束写 `enforcer: xxx（阻断）` 就阻断，写 `（警告）` 就只告警。
    插件只负责"发现问题有多严重"，这条约束有多重由约束自己说——
    否则同一条约束在不同项目里的严重程度就没法由约束本身表达。
    """
    attributed = {}
    index = constraint_index(ctx)
    for spec in ctx.get("checks", []):
        path = os.path.join(ctx["config_dir"], spec["module"])
        if not os.path.isfile(path):
            rep.failed("[plugin] 检查插件不存在：%s" % spec["module"])
            continue
        name = _module_name(spec, path)
        try:
            mod = _load(path, "plugin_" + name)
        except Exception as e:
            rep.failed("[plugin] 检查插件加载失败：%s（%s）" % (spec["module"], e))
            continue

        try:
            results = mod.run(ctx, spec.get("options") or {})
        except Exception as e:
            rep.failed("[plugin] 检查插件执行失败：%s（%s）" % (spec["module"], e))
            continue

        for item in results or []:
            if len(item) == 3:
                level, msg, cid = item
            elif len(item) == 2:
                level, msg = item
                cid = None
            else:
                rep.failed("[plugin] %s 返回项格式非法（应为 2 或 3 元组）" % name)
                continue
            if level not in LEVELS:
                rep.failed("[plugin] %s 返回未知级别 %r" % (name, level))
                continue
            if cid:
                info = index.get(cid)
                mode = (info or {}).get("enforcer_mode") or "block"
                level = "fail" if mode == "block" else "warn"
                attributed.setdefault(cid, []).append((level, msg))
                rep.extend(level, "[plugin:%s] %s —— %s" % (name, cid, msg), cid)
            else:
                rep.extend(level, "[plugin:%s] %s" % (name, msg))
    return attributed
