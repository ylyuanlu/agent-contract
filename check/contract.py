#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
事实比对 —— 两组事实之间的一致性检查。

这是"事实之间互相比对"的检查，不依赖任何一条人工规则。
不一致不阻断（既有缺陷不是本次引入的），但必须落盘成台账。

机制本身与领域无关：左边一组事实给出"引用"，右边一组事实给出"实现"，
检查左边的每条引用在右边是否有对应实现。
用哪两组事实、字段叫什么，全部由项目层配置声明（见下）——
机制不内置任何具体领域的知识。

配置（项目层 project.json）：
    comparisons:
      - name: "<本次比对的标识>"
        left:  { kind: "<引用方事实的 kind>", scope: "<scope>",
                 path_field: "<存放路径的字段名>" }
        right: { kind: "<被引用方事实的 kind>", scope: "<scope>",
                 path_field: "<存放路径的字段名>",
                 group_field: "<分组字段名，可省略>" }
        prefix: "<引用路径里需要剥掉的前缀>"
        ignore_groups: []         # 右边不参与比对的分组
        extra_prefixes: []        # 右边路径上可能多出的前缀，比对时剥掉

比对规则：
    左边路径剥掉 prefix 后，第一段作为分组，其余作为尾部路径；
    尾部路径必须在右边的同分组里找到匹配（尾部路径允许多带 extra_prefixes）。
"""

import json
import os
import re

from core.context import CONTRACT_VERSION


def check_version(ctx, rep):
    """项目层声明的契约版本与当前契约层是否匹配。

    L0 演进不该静默弄坏已有项目层——版本对不上时必须说出来，
    让项目层有机会迁移，而不是在某个检查里莫名其妙地失败。
    """
    declared = ctx.get("contract_version")
    if not declared:
        rep.warning("[contract] 项目层未声明 contract_version（当前契约层 %s）"
                    % CONTRACT_VERSION)
        return
    if declared != CONTRACT_VERSION:
        rep.warning("[contract] 契约层版本不匹配：项目层声明 %s，当前 %s（需迁移）"
                    % (declared, CONTRACT_VERSION))


def norm_path(p):
    """归一化路径：模板变量与路径参数统一成 {}，压缩斜杠、去尾斜杠。"""
    p = re.sub(r"\$\{[^}]+\}", "{}", p)
    p = re.sub(r"\{[^}]*\}", "{}", p)
    return re.sub(r"/+", "/", p).rstrip("/")


def _segments(p):
    """把归一化后的路径拆成段。

    段里的 "{}" 表示该位置是路径变量。
    """
    return [s for s in p.split("/") if s]


def _path_matches(front, back):
    """前端请求路径能否命中后端路由。

    后端的一段是路径变量（{}）时，匹配前端任意一段——路径变量按定义
    接受任何值。前端的一段是变量时，只能命中后端的变量段：前端在运行期
    才决定传什么，若后端写死了字面量，那就是两回事，不能算命中。

    段数必须相等：少一段多一段都不是同一个接口。
    """
    fs, bs = _segments(front), _segments(back)
    if len(fs) != len(bs):
        return False
    for f, b in zip(fs, bs):
        if b == "{}":
            continue
        if f == "{}":
            return False
        if f != b:
            return False
    return True


def _items(facts, spec):
    """取某一组事实的条目。"""
    out = []
    for doc in facts.get(spec.get("kind", ""), []):
        if spec.get("scope") and doc.get("scope") != spec["scope"]:
            continue
        out.extend(doc.get("items", []))
    return out


def _compare(ctx, rep, cfg):
    name = cfg.get("name", "comparison")
    left_spec = cfg.get("left") or {}
    right_spec = cfg.get("right") or {}
    prefix = cfg.get("prefix", "")
    ignore = set(cfg.get("ignore_groups", []))
    extras = cfg.get("extra_prefixes", [])

    left_items = _items(ctx["facts"], left_spec)
    right_items = _items(ctx["facts"], right_spec)
    if not left_items or not right_items:
        rep.skipped("[contract] %s 缺少 %s 或 %s 事实，跳过"
                    % (name, left_spec.get("kind"), right_spec.get("kind")))
        return None

    left_path_field = left_spec.get("path_field", "path")
    right_path_field = right_spec.get("path_field", "path")
    right_group_field = right_spec.get("group_field", "")

    # 右边：分组 → 归一化路径集合
    right = {}
    for it in right_items:
        p = it.get(right_path_field)
        if not p:
            continue
        group = it.get(right_group_field, "") if right_group_field else ""
        right.setdefault(group, set()).add(norm_path(p))

    mismatched = []
    skipped_unknown = 0
    for it in left_items:
        raw = it.get(left_path_field)
        if not raw:
            continue
        u = norm_path(raw).lstrip("/")
        # 前缀归一化：不补前导斜杠会让所有调用被静默跳过，进而误报"完全一致"
        if prefix:
            if not u.startswith(prefix):
                continue
            u = u[len(prefix):]
        else:
            u = u.lstrip("/")
        parts = u.split("/")
        if len(parts) < 2:
            continue
        group, tail = parts[0], "/" + "/".join(parts[1:])
        if group in ignore or group not in right:
            skipped_unknown += 1
            continue
        cand = right[group]
        if any(_path_matches(tail, p) for p in cand):
            continue
        if any(_path_matches(tail, p.replace(extra, "", 1))
               for p in cand for extra in extras):
            continue
        mismatched.append({
            "path": raw,
            "group": group,
            "expected": tail,
            "file": it.get("file"),
        })

    if mismatched:
        rep.warning("[contract] %s 不一致 %d 条（已记录到 contract-mismatch.json）"
                    % (name, len(mismatched)))
    else:
        rep.passed("[contract] %s 一致（跳过 %d 条分组不在本仓）"
                   % (name, skipped_unknown))
    return {
        "name": name,
        "total": len(mismatched),
        "skipped_unknown_group": skipped_unknown,
        "items": mismatched,
    }


def run(ctx, rep):
    check_version(ctx, rep)

    specs = ctx.get("comparisons") or []
    if not specs:
        rep.skipped("[contract] 未配置 comparisons，跳过事实比对")
        return

    results = []
    for cfg in specs:
        r = _compare(ctx, rep, cfg)
        if r is not None:
            results.append(r)

    if not results:
        return

    out = os.path.join(ctx["ledger_dir"], "contract-mismatch.json")
    os.makedirs(ctx["ledger_dir"], exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({
            "note": "事实比对结果。每条是左侧引用在右侧找不到对应实现的记录，"
                    "性质需由人判断——可能是真实缺口，也可能是引用侧已废弃。",
            "comparisons": results,
        }, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
