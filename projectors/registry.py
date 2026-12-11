#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
投影器注册表 —— 按配置挑选投影器，机制层不写死任何一个实现。

新增一个投影器只需要在 projectors/ 下放一个模块，暴露：

    NAME = "your_platform"
    def outputs(ctx, opts) -> [(目标绝对路径, 内容), ...]

配置里在 projection.hosts 里列出来：

    "projection": {
      "hosts": [
        { "projector": "your_platform", "target": "..." },
        { "projector": "another_one",  "target": "..." }
      ]
    }

每个 host 独立配置，投影层因此可以同时喂多个 agent——
真源只有一份，加载点有几个由配置决定。
core/ 与 check/ 一行不用改。
"""

import importlib
import os

HERE = os.path.dirname(os.path.realpath(__file__))
SKIP = {"registry.py"}


def available():
    """发现 projectors/ 下可用的投影器名（按文件名）。"""
    names = []
    for fn in sorted(os.listdir(HERE)):
        if not fn.endswith(".py") or fn in SKIP or fn.startswith("_"):
            continue
        names.append(fn[:-3])
    return names


def load(name):
    """按名字加载一个投影器模块。"""
    if name not in available():
        raise RuntimeError("投影器 %s 不存在，候选：%s" % (name, ", ".join(available())))
    return importlib.import_module("projectors." + name)


def hosts(ctx):
    """配置里的全部 host 声明。

    返回 [(投影器名, 该 host 的配置)]。
    配置缺失且只有一个候选投影器时，自动用它（单 host 的简单情形）。
    """
    spec = ctx.get("projection") or {}
    listed = spec.get("hosts")
    if not listed:
        names = available()
        if len(names) == 1:
            return [(names[0], {})]
        raise RuntimeError(
            "配置缺少 projection.hosts，候选投影器：%s" % ", ".join(names))
    out = []
    for h in listed:
        if not isinstance(h, dict):
            continue
        name = h.get("projector")
        if not name:
            continue
        out.append((name, h))
    if not out:
        raise RuntimeError("projection.hosts 里没有任何有效声明")
    return out


def pick(ctx):
    """兼容旧接口：取第一个 host 的投影器模块。"""
    hs = hosts(ctx)
    name, _opts = hs[0]
    return load(name)
