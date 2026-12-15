#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
证据校验 —— 约束与知识引用的指针是否仍然有效。

指针三种合法写法见 schemas/evidence.md。
指针失效即约束失效，必须修指针或退役该条。

判定分三级，不能混：
    fail  确定失效（文件没了、成员没了）→ 阻断
    warn  无法校验（类没登记进 base_classes）→ 不阻断，但要人处理
    skip  无法校验且不该校验（外部 URL、提交号、事故单）→ 只记一条
把"没登记"报成"失效"会让合法约束被整条拒收，那是误报。

约束的指针失效是阻断：约束失去了证据锚点，等于没约束。
知识的 source 失效只告警：source 可以是事故单、提交、外部文档，
框架无从校验，拦住它等于不让沉淀经验。
"""

import json
import os
import re

from core.context import (STRUCTURAL_TITLES, block_id, content_files, iter_blocks,
                          parse_fields, read_text)

POINTER_SPLIT_RE = re.compile(r"[、,;；]")
CLASS_RE = re.compile(r"^[A-Z]\w*$")
URL_RE = re.compile(r"^(https?|ftp)://", re.IGNORECASE)


def _classes_index(facts):
    """索引所有带 name 的事实条目。

    不绑定任何一种事实种类——抽取器产出的类型结构都可能被指针引用。
    """
    idx = {}
    for docs in facts.values():
        for doc in docs:
            for it in doc.get("items", []):
                if it.get("name"):
                    idx[it["name"]] = it
    return idx


def _facts_files_index(ctx):
    """索引事实文件里所有可被指针引用的键。

    返回 {文件名: {键集合}}。键的三种来源都收进来：
        - 文档顶层键        （如某份事实文件的统计字段）
        - item 的 name/key 值（如某份事实文件里的一个具名条目）
        - item 内的字段名    （如某份事实文件的条目结构字段）

    ⚠️ 按**文件名**索引，不按 kind：ctx["facts"] 按 kind 分组，
    而同一个 kind 可能有多份（不同 scope），按 kind 定位会张冠李戴。
    指针里写的是文件名，这里就按文件名找。
    """
    idx = {}
    facts_dir = ctx.get("facts_dir")
    if not facts_dir or not os.path.isdir(facts_dir):
        return idx
    for fn in sorted(os.listdir(facts_dir)):
        if not fn.endswith(".json"):
            continue
        try:
            with open(os.path.join(facts_dir, fn), encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict):
            continue
        keys = set(doc.keys())
        for it in doc.get("items", []):
            if not isinstance(it, dict):
                continue
            keys.update(it.keys())
            for field in ("name", "key"):
                if it.get(field):
                    keys.add(it[field])
        idx[fn] = keys
    return idx


def _normalize_class(cls):
    """去掉类名上的文件后缀：`SomeClass.<ext>` → `SomeClass`。

    按"最后一个点后是标识符"判断，不认任何具体后缀，换语言不会漏检。
    """
    if "." in cls:
        head, _, tail = cls.rpartition(".")
        if head and tail and tail.isalnum():
            return head
    return cls

def resolve_pointer(ctx, ptr, classes, strict=True, facts_keys=None):
    r"""校验单个指针。有效返回 None，否则返回 (级别, 说明)。

    级别 ∈ {"fail", "warn", "skip"}。
    strict=True（约束）：写法不认识即 fail——作者写错了指针格式。
    strict=False（知识）：写法不认识即 skip——source 允许是事故单、提交号、
    自由文本，不该因为不是指针就报问题。
    指针里不带任何技术栈后缀白名单——路径只按"是否含路径分隔符"来识别，
    换语言不会漏检。分隔符认 "/" 与 "\" 两种：Windows 上写出来的路径
    带反斜杠，只认 "/" 会把一个真实指针当成类名，误判成"格式不认识"。
    facts_keys：事实文件里可被引用的键（见 _facts_files_index）。
    给了就校验 facts/ 指针的 #key 是否真实存在——只校验文件存在的话，
    锚点里的键名写错也没人知道，证据链是断的。
    """
    ptr = ptr.strip()
    if not ptr:
        return None

    unknown = ("fail", "指针写法无法识别 %s（见 schemas/evidence.md）" % ptr) \
        if strict else ("skip", "")

    # 0) 外部链接：框架无法校验，也不该校验
    if URL_RE.match(ptr):
        return ("skip", "外部链接，不校验")

    # 1) 事实文件引用
    if ptr.startswith("facts/") or ptr.startswith("facts\\"):
        rel, _, key = ptr.partition("#")
        rel = rel[len("facts/"):] if rel.startswith("facts/") else rel[len("facts\\"):]
        if not os.path.isfile(os.path.join(ctx["facts_dir"], rel)):
            return ("fail", "指向不存在的事实文件 %s" % ptr)
        # 文件在，但 #key 指向的东西不在 —— 锚点名写错了，等于没有锚点
        if key and facts_keys is not None:
            known = facts_keys.get(rel)
            if known is not None and key not in known:
                return ("fail", "指向的事实 %s 里没有 %s 这个键（键名写错或事实已变）"
                        % (rel, key))
        return None

    # 2) 源文件引用：只看有没有路径分隔符，不猜后缀
    if "/" in ptr or "\\" in ptr:
        rel = ptr.split("#")[0].split(":")[0]
        if not os.path.exists(os.path.join(ctx["project_root"], rel)):
            return ("fail", "指向不存在的文件 %s" % ptr)
        return None

    # 3) 类成员引用
    if "#" in ptr:
        cls, member = ptr.split("#", 1)
        cls = _normalize_class(cls.strip())
        if not CLASS_RE.match(cls):
            return unknown
        return _check_class(cls, member, classes)

    # 4) 裸类名
    if CLASS_RE.match(ptr):
        return _check_class(ptr, "", classes)

    return unknown


def _check_class(cls, member, classes):
    info = classes.get(cls)
    if info is None:
        return ("warn", "类 %s 未登记在 base_classes，无法校验%s"
                % (cls, "成员 %s" % member if member else ""))
    if not info.get("exists", True):
        return ("fail", "引用了不存在的类 %s" % cls)
    members = set(info.get("members") or [])
    if member and members and member not in members:
        return ("fail", "引用了 %s 中不存在的成员 %s" % (cls, member))
    return None


def _scan(ctx, rep, directory, label, field_names, level="fail"):
    """扫描目录里的指针。

    level="fail"：指针失效即阻断（约束的证据必须有效），写法不认识也算错。
    level="warn"：只告警（知识的 source 可以是事故单、提交、外部文档，
    框架无从校验，失效不该拦住沉淀）。
    """
    if not os.path.isdir(directory):
        rep.skipped("%s目录不存在：%s" % (label, directory))
        return 0
    strict = level == "fail"
    classes = _classes_index(ctx["facts"])
    facts_keys = _facts_files_index(ctx)
    total = 0
    broken = []

    for fn in content_files(directory, ctx.get("rule_files_skip")):
        text = read_text(os.path.join(directory, fn))
        for title, body in iter_blocks(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            fields = parse_fields(body)
            cid = block_id(title)
            ptrs = []
            for name in field_names:
                raw = fields.get(name)
                if raw:
                    ptrs.extend(p for p in POINTER_SPLIT_RE.split(raw) if p.strip())
            if not ptrs:
                continue
            total += len(ptrs)
            for p in ptrs:
                err = resolve_pointer(ctx, p, classes, strict=strict, facts_keys=facts_keys)
                if not err:
                    continue
                lvl, msg = err
                if lvl == "skip":
                    continue
                if lvl == "fail" and level == "fail":
                    broken.append(("[evidence] %s 指针失效 —— %s / %s：%s"
                                   % (label, fn, title, msg), cid))
                else:
                    rep.warning("[evidence] %s —— %s / %s：%s"
                                % (label, fn, title, msg), cid)

    for msg, cid in broken:
        rep.failed(msg, cid)
    if not broken and total:
        rep.passed("[evidence] %s %d 个指针全部有效" % (label, total))
    return total


def run(ctx, rep):
    _scan(ctx, rep, ctx["rules_dir"], "约束", ("evidence",), level="fail")
    _scan(ctx, rep, ctx["knowledge_dir"], "知识", ("source",), level="warn")
