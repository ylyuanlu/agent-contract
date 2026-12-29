#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
负样例自检 —— 证明 enforcer 真的会拦，而不只是"指向一致"。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

为什么需要它：
    门禁原本只校验约束与插件的执行指向一致，一个永远返回 ok 的空壳插件
    也能通过；删除测试又只看当前这一跑，平时合规的有效约束反而会被判
    "没有信号"。负样例提供一个可随时重放的坏输入：插件必须在它上面报
    出 fail（且归因到目标约束），否则不能声称"有物理执行"。

插件声明方式（最简单的一档）：
    NAME = "scanner"
    ENFORCES = ["API-01"]
    SELFTEST = {
        "negative": "checks/fixtures/negative",  # 相对项目层配置目录
        "positive": "checks/fixtures/positive",  # 可选：合规基线
        "constraint": "API-01",                  # 多约束插件必须指定
        "options": {...},                        # 可选：覆盖 project.json 的 options
    }
或显式承认尚未验证：
    NO_SELFTEST = "原因"

负样例目录被当作一个最小 project_root 传给插件。为了使"跳过配置目录"
的插件也能扫到夹具，自检会把 ctx["config_dir"] 换成一个不与夹具重叠
的占位路径。
"""

import os

from core.context import constraint_index
from core.plugins import collect


def _load_plugin_map(ctx):
    out = {}
    for name, mod, enforces, options, path in collect(ctx):
        out[name] = {
            "name": name,
            "module": mod,
            "enforces": list(enforces or []),
            "options": options or {},
            "path": path,
        }
    return out


def _validate_results(results):
    """把插件结果规整成 [(level, cid)]；格式非法抛 ValueError。"""
    out = []
    for item in results or []:
        if not isinstance(item, (tuple, list)) or len(item) not in (2, 3):
            raise ValueError("插件返回项格式非法（应为 2 或 3 元组）")
        if len(item) == 3:
            level, _msg, cid = item
        else:
            level, _msg = item
            cid = None
        out.append((level, cid))
    return out


def _run_fixture(plugin, ctx, fixture_rel, options):
    fixture = os.path.join(ctx["config_dir"], fixture_rel)
    if not os.path.isdir(fixture):
        raise ValueError("负样例目录不存在：%s" % fixture_rel)
    ctx2 = dict(ctx)
    ctx2["project_root"] = os.path.abspath(fixture)
    ctx2["config_dir"] = os.path.join(os.path.abspath(fixture), "__selftest_config__")
    results = plugin["module"].run(ctx2, options)
    return _validate_results(results)


def _record(name, constraints, status, reason, negative=None, positive=None):
    return {
        "name": name,
        "constraints": sorted(constraints),
        "status": status,
        "reason": reason,
        "negative": negative,
        "positive": positive,
    }


def verify(ctx):
    """校验每条带机器执行器的约束是否有可证明的负样例。

    返回记录列表，每条对应一个被约束引用的插件：
        status = "verified"   负样例确实触发目标约束的 fail（正样例也通过）
                 "unverified" 插件显式声明 NO_SELFTEST 原因
                 "fail"       缺负样例且未说明、夹具缺失、未触发 fail 等
    """
    index = constraint_index(ctx)
    plugins = _load_plugin_map(ctx)

    by_name = {}
    for cid, info in index.items():
        name = info.get("enforcer")
        if not name or name == "人工":
            continue
        by_name.setdefault(name, []).append(cid)

    records = []
    for name in sorted(by_name):
        constraints = sorted(by_name[name])
        plugin = plugins.get(name)
        if plugin is None:
            records.append(_record(
                name, constraints, "fail",
                "enforcer 指向的插件未登记或加载失败：%s" % name))
            continue

        mod = plugin["module"]
        selftest = getattr(mod, "SELFTEST", None)
        no_reason = getattr(mod, "NO_SELFTEST", None)

        if not selftest:
            if no_reason:
                records.append(_record(
                    name, constraints, "unverified", str(no_reason)))
            else:
                records.append(_record(
                    name, constraints, "fail",
                    "未提供 SELFTEST 负样例，也未声明 NO_SELFTEST 原因"))
            continue

        if not isinstance(selftest, dict) or not selftest.get("negative"):
            records.append(_record(
                name, constraints, "fail",
                "SELFTEST 缺少 negative（负样例目录）"))
            continue

        target = selftest.get("constraint")
        if not target:
            if len(constraints) == 1:
                target = constraints[0]
            else:
                records.append(_record(
                    name, constraints, "fail",
                    "插件执行多条约束，SELFTEST 必须用 constraint 指定负样例对应的约束"))
                continue
        if target not in constraints:
            records.append(_record(
                name, constraints, "fail",
                "SELFTEST.constraint=%s 不在本插件负责的约束中（%s）"
                % (target, "、".join(constraints))))
            continue

        options = dict(plugin["options"])
        if isinstance(selftest.get("options"), dict):
            options.update(selftest["options"])

        negative = selftest.get("negative")
        positive = selftest.get("positive")
        try:
            neg_results = _run_fixture(plugin, ctx, negative, options)
        except Exception as e:
            records.append(_record(
                name, constraints, "fail",
                "负样例执行失败：%s" % e, negative=negative, positive=positive))
            continue

        caught = any(level == "fail" and cid == target
                     for level, cid in neg_results)
        if not caught:
            records.append(_record(
                name, constraints, "fail",
                "负样例未在目标约束 %s 上报出 fail —— 无法证明插件会拦"
                % target, negative=negative, positive=positive))
            continue

        if positive:
            try:
                pos_results = _run_fixture(plugin, ctx, positive, options)
            except Exception as e:
                records.append(_record(
                    name, constraints, "fail",
                    "正样例执行失败：%s" % e,
                    negative=negative, positive=positive))
                continue
            if any(level == "fail" for level, _cid in pos_results):
                records.append(_record(
                    name, constraints, "fail",
                    "正样例不该报 fail —— 插件会误杀合规内容",
                    negative=negative, positive=positive))
                continue

        records.append(_record(
            name, constraints, "verified",
            "负样例触发 %s 的 fail" % target,
            negative=negative, positive=positive))
    return records


def status_by_constraint(records):
    """{约束ID: 插件自检状态}，供新约束门禁与退役记录使用。"""
    out = {}
    for rec in records:
        for cid in rec.get("constraints", []):
            out[cid] = rec.get("status")
    return out
