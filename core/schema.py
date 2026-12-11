#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
内置 JSON Schema 校验器 —— 只实现本仓用到的子集，不引第三方依赖。

支持：type、required、properties、additionalProperties、enum、
      minLength、pattern、minimum、items、fieldOrder（自定义：提示字段顺序）

为什么不用 jsonschema 库：本框架的硬约束是"零第三方依赖"，
契约层多一个依赖就多一处版本冲突与供应链风险。
只实现用到的子集，代价是新增关键字要自己加——但新增时是显式的、可审的。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。
"""

import json
import os
import re

TYPE_MAP = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
    "null": type(None),
}


def load_schema(schemas_dir, name):
    """读一份 schema 文件。读不到返回 None。"""
    path = os.path.join(schemas_dir, name + ".schema.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _type_ok(value, want):
    if isinstance(want, list):
        return any(_type_ok(value, w) for w in want)
    if want == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if want == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if want == "boolean":
        return isinstance(value, bool)
    py = TYPE_MAP.get(want)
    if py is None:
        return True
    if py is dict or py is list or py is str:
        return isinstance(value, py)
    return isinstance(value, py)


def validate(instance, schema):
    """校验一个对象，返回错误信息列表。

    错误信息格式："<字段路径>: <说明>"。
    """
    errs = []
    if not isinstance(schema, dict):
        return errs

    want = schema.get("type")
    if want and not _type_ok(instance, want):
        errs.append("类型应为 %s，实际 %s"
                    % (want if isinstance(want, str) else "/".join(want),
                       type(instance).__name__))
        return errs

    if "enum" in schema and instance not in schema["enum"]:
        errs.append("取值应为 %s 之一，实际 %r"
                    % ("/".join(str(x) for x in schema["enum"]), instance))

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errs.append("内容过短（至少 %d 字）" % schema["minLength"])
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errs.append("格式不符 %s" % schema["pattern"])

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errs.append("不应小于 %s" % schema["minimum"])

    if isinstance(instance, list):
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(instance):
                for e in validate(item, item_schema):
                    errs.append("[%d]%s" % (i, e))

    if isinstance(instance, dict):
        props = schema.get("properties") or {}
        for key in schema.get("required", []):
            if key not in instance or instance[key] in (None, ""):
                errs.append("缺少必填字段 %s" % key)
        for key, value in instance.items():
            sub = props.get(key)
            if sub is None:
                if schema.get("additionalProperties") is False:
                    errs.append("未知字段 %s" % key)
                continue
            for e in validate(value, sub):
                errs.append("%s: %s" % (key, e) if e else key)

    return errs


def check_order(instance, schema):
    """字段顺序提示。schema.fieldOrder 是本仓自定义关键字。

    顺序不强制（不返回错误），只用来给建议——
    沉淀是给人看、给 agent 读的，可读性值得提示但不值得阻断。
    """
    order = schema.get("fieldOrder")
    if not order or not isinstance(instance, dict):
        return []
    seq = [k for k in order if k in instance]
    for i in range(1, len(seq)):
        if order.index(seq[i]) < order.index(seq[i - 1]):
            return ["字段顺序建议：%s 放在 %s 之前" % (seq[i], seq[i - 1])]
    return []
