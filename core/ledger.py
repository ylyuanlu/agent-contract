#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
项目层台账 —— 约束状态索引、检查历史与退役记录。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。

为什么需要它：
    `check` 曾只覆盖一份 check-report.json，没有历史，导致"连续两季无人违反"
    这种退役判据根本无法度量；规则被手工删掉也没有任何记录能区分"故意退役"
    与"误删"。这里补上只追加/机器维护的台账：

    constraints.json          当前已知约束的状态索引（机器维护）
    knowledge.json            当前已知知识的状态索引（机器维护）
    check-history.jsonl       每次 check 的摘要（只追加）
    retirements.jsonl         退役事件记录（只追加，只能由 retire 写入）
    constraint-changes.jsonl  约束新增/修改/恢复记录（只追加）
    knowledge-changes.jsonl   知识新增/修改/恢复记录（只追加）

    约束或知识是否"消失但无退役记录"由 check 对照状态索引与
    retirements.jsonl 判定（静默删除检测）。
"""

import hashlib
import json
import os
import time

from core.context import (STRUCTURAL_TITLES, CONTRACT_VERSION, block_id,
                          block_spans, content_files, parse_enforcer,
                          parse_fields, read_text)

STATE_FILE = "constraints.json"
KNOWLEDGE_STATE_FILE = "knowledge.json"
KNOWLEDGE_CHANGES_FILE = "knowledge-changes.jsonl"
HISTORY_FILE = "check-history.jsonl"
RETIRE_FILE = "retirements.jsonl"
CANDIDATES_FILE = "retirement-candidates.json"
TWO_QUARTERS_DAYS = 183


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ledger_path(ctx, name):
    return os.path.join(ctx["ledger_dir"], name)


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _read_jsonl(path):
    out = []
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def append_jsonl(path, record):
    _ensure_dir(os.path.dirname(path))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def collect_constraints(ctx):
    """收集当前参与检查的全部约束。

    返回 {约束ID: {file,title,fields,enforcer,enforcer_mode,sha256,content}}。
    sha256 按**块**计算而不是整个文件：同一文件里改一条约束不应把同文件的
    其他约束也标成"变更"，否则会误触发新约束的负样例门禁。
    """
    out = {}
    rdir = ctx.get("rules_dir")
    if not rdir or not os.path.isdir(rdir):
        return out
    for fn in content_files(rdir, ctx.get("rule_files_skip")):
        text = read_text(os.path.join(rdir, fn))
        for title, start, end in block_spans(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            cid = block_id(title)
            if not cid:
                continue
            content = text[start:end]
            fields = parse_fields(content)
            name, mode = parse_enforcer(fields.get("enforcer"))
            out[cid] = {
                "file": fn,
                "title": title,
                "fields": fields,
                "enforcer": name,
                "enforcer_mode": mode,
                "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "content": content,
            }
    return out


def collect_knowledge(ctx):
    """收集当前参与检查的全部知识条目。

    键与 audit / retire 一致：标题里的 ID，没有 ID 时用标题本身。
    sha256 按块计算，便于区分单条修改。
    """
    out = {}
    kdir = ctx.get("knowledge_dir")
    if not kdir or not os.path.isdir(kdir):
        return out
    for fn in content_files(kdir, ctx.get("rule_files_skip")):
        text = read_text(os.path.join(kdir, fn))
        for title, start, end in block_spans(text):
            if title.lower() in STRUCTURAL_TITLES:
                continue
            content = text[start:end]
            fields = parse_fields(content)
            if not fields.get("claim"):
                continue
            kid = block_id(title) or title.strip()
            if not kid:
                continue
            out[kid] = {
                "file": fn,
                "title": title,
                "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "expires": fields.get("expires", ""),
                "provenance": fields.get("provenance", ""),
            }
    return out


def _load_index(ctx, name, key):
    doc = load_json(ledger_path(ctx, name))
    if not isinstance(doc, dict) or not isinstance(doc.get(key), dict):
        return None
    return doc


def _save_index(ctx, name, state):
    path = ledger_path(ctx, name)
    _ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def load_state(ctx):
    """读约束状态索引。文件不存在返回 None（首跑基线）。"""
    return _load_index(ctx, STATE_FILE, "constraints")


def save_state(ctx, state):
    _save_index(ctx, STATE_FILE, state)


def load_knowledge_state(ctx):
    """读知识状态索引。文件不存在返回 None（首跑基线）。"""
    return _load_index(ctx, KNOWLEDGE_STATE_FILE, "knowledge")


def save_knowledge_state(ctx, state):
    _save_index(ctx, KNOWLEDGE_STATE_FILE, state)


def load_retirements(ctx):
    return _read_jsonl(ledger_path(ctx, RETIRE_FILE))


def record_retirement(ctx, record):
    append_jsonl(ledger_path(ctx, RETIRE_FILE), record)


def collect_plugins(ctx):
    """收集已登记检查插件的模块哈希，用于把自检绑定到插件版本。"""
    out = {}
    for spec in ctx.get("checks") or []:
        rel = spec.get("module", "")
        path = os.path.join(ctx["config_dir"], rel)
        name = spec.get("name") or os.path.splitext(os.path.basename(path))[0]
        sha = None
        try:
            with open(path, "rb") as f:
                sha = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            sha = None
        out[name] = {"module": rel, "sha256": sha}
    return out


def new_or_changed(current, state):
    """本次 check 中首次出现或被修改过的约束 ID 列表。

    首跑（state is None）视为存量基线，全部不算"新写/修改"——
    迁移不能因为历史规则没写负样例就一次性把老项目拦死。
    """
    if state is None:
        return []
    prev = state.get("constraints") or {}
    changed = []
    for cid, info in sorted(current.items()):
        p = prev.get(cid)
        # 消失后原样恢复（missing + 同哈希）不算“新写/修改”，
        # 否则迁移前就存在的机器约束会因一次误删恢复被要求补负样例。
        if (p is None or p.get("sha256") != info["sha256"]
                or p.get("status") not in ("active", "missing")
                or p.get("pending_selftest")):
            changed.append(cid)
    return changed


def new_or_changed_plugins(current, state):
    """插件模块内容变化（或上次自检未通过仍挂起）的插件名。"""
    if state is None:
        return []
    # 从没有 plugins 段的旧台账迁移：本次只建立基线，不把全部插件当变更
    if "plugins" not in state:
        return []
    prev = state.get("plugins") or {}
    out = []
    for name, info in sorted(current.items()):
        p = prev.get(name)
        if (p is None or p.get("sha256") != info.get("sha256")
                or p.get("pending_selftest")):
            out.append(name)
    return out


def accept_plugins(ctx, names):
    """把指定插件的当前哈希记为已接受（退役联动清理 ENFORCES 时使用）。

    保留原有的 pending_selftest：若该插件原本就有未通过自检的挂起状态，
    不能借退役顺手清掉对剩余约束的阻断。调用前须已有状态文件；
    失败回滚由调用方快照恢复。
    """
    state = load_state(ctx)
    if state is None or not names:
        return
    cur = collect_plugins(ctx)
    plugs = state.setdefault("plugins", {})
    for name in names:
        if name in cur:
            prev = plugs.get(name) or {}
            plugs[name] = {
                "module": cur[name]["module"],
                "sha256": cur[name]["sha256"],
                "pending_selftest": bool(prev.get("pending_selftest", False)),
            }
    state["updated_at"] = now_iso()
    save_state(ctx, state)


def _enforce_counts(rep):
    counts = {}
    for f in rep.findings:
        if f.get("kind") != "enforce":
            continue
        cid = f.get("constraint")
        if cid:
            counts[cid] = counts.get(cid, 0) + 1
    return counts


def _sync_knowledge(ctx, rep, now, retired_at, last_record):
    """同步知识状态索引与变更记录；无退役记录的知识消失则阻断。

    知识不计 enforce 次数（不度量读取），只记录状态与评估次数。
    返回本次检测到的静默删除 ID 列表。
    """
    current = collect_knowledge(ctx)
    state = load_knowledge_state(ctx)
    baseline = state is None
    prev = (state or {}).get("knowledge") or {}
    newmap = {}

    for kid, info in sorted(current.items()):
        p = prev.get(kid) or {}
        preserve = (not baseline) and p.get("status") == "active"
        newmap[kid] = {
            "file": info["file"],
            "title": info["title"],
            "sha256": info["sha256"],
            "expires": info["expires"],
            "first_seen": (p.get("first_seen")
                           if preserve and p.get("first_seen") else now),
            "last_evaluated": now,
            "evaluation_count": (p.get("evaluation_count", 0)
                                 if preserve else 0) + 1,
            "status": "active",
            "retired_at": None,
        }

    silent = []
    for kid, p in sorted(prev.items()):
        if kid in current:
            continue
        q = dict(p)
        q["last_evaluated"] = now
        if p.get("status") == "retired":
            newmap[kid] = q
            continue
        if kid in retired_at:
            q["status"] = "retired"
            q["retired_at"] = retired_at[kid]
            newmap[kid] = q
            continue
        q["status"] = "missing"
        newmap[kid] = q
        silent.append(kid)
        rep.failed(
            "[ledger] 知识 %s（%s）已从知识中消失，但 %s 中没有退役记录 —— "
            "未走退役流程；请恢复知识，或执行 agentc retire %s"
            % (kid, p.get("file", "?"), RETIRE_FILE, kid),
            kid, "defect")

    for kid, at in sorted(retired_at.items()):
        if kid in newmap:
            continue
        rec = last_record.get(kid) or {}
        newmap[kid] = {
            "file": os.path.basename(rec.get("rule_file", "") or ""),
            "title": "",
            "sha256": rec.get("rule_sha256", ""),
            "expires": "",
            "first_seen": rec.get("at") or at,
            "last_evaluated": now,
            "evaluation_count": 0,
            "status": "retired",
            "retired_at": at,
        }

    save_knowledge_state(ctx, {
        "schema": 1, "updated_at": now, "knowledge": newmap})

    if not baseline:
        for kid, info in sorted(current.items()):
            p = prev.get(kid)
            if p is not None and p.get("status") in ("active", "missing") \
                    and p.get("sha256") == info["sha256"]:
                continue
            if p is None or p.get("status") == "retired":
                change = "added"
            elif p.get("status") == "missing":
                change = "restored"
            else:
                change = "modified"
            append_jsonl(ledger_path(ctx, KNOWLEDGE_CHANGES_FILE), {
                "at": now,
                "id": kid,
                "change": change,
                "sha256_before": (p or {}).get("sha256"),
                "sha256_after": info["sha256"],
                "expires": info["expires"],
                "provenance": info["provenance"],
            })
    return silent


def sync_after_check(ctx, rep, pending_cids=None, pending_plugins=None):
    """把本次 check 结果记进台账；发现无退役记录的约束/知识消失则阻断。

    pending_cids / pending_plugins：本次自检未通过、需要持续挂起的对象；
    挂起期间哈希照常记录，但 pending 标志使下一次 check 仍会要求自检，
    不能靠“失败一次后再跑一次”绕过门禁。

    返回 {"baseline": bool, "silent": [ids], "silent_knowledge": [ids],
          "current": {...}}。
    必须在汇总结论、写 check-report.json 之前调用，这样静默删除新增的
    阻断才会进入报告与退出码。
    """
    now = now_iso()
    pending_cids = set(pending_cids or ())
    pending_plugins = set(pending_plugins or ())
    current = collect_constraints(ctx)
    state = load_state(ctx)
    baseline = state is None
    prev = (state or {}).get("constraints") or {}

    retired_at = {}
    last_record = {}
    knowledge_retired_at = {}
    knowledge_last_record = {}
    for rec in load_retirements(ctx):
        rec_id = rec.get("id")
        if not rec_id:
            continue
        if rec.get("target") == "knowledge":
            knowledge_retired_at[rec_id] = rec.get("at") or now
            knowledge_last_record[rec_id] = rec
        else:
            retired_at[rec_id] = rec.get("at") or now
            last_record[rec_id] = rec

    enforce_counts = _enforce_counts(rep)
    newmap = {}

    for cid, info in sorted(current.items()):
        p = prev.get(cid) or {}
        preserve = (not baseline) and p.get("status") == "active"
        enforce_now = enforce_counts.get(cid, 0)
        first_seen = p.get("first_seen") if preserve and p.get("first_seen") else now
        eval_count = (p.get("evaluation_count", 0) if preserve else 0) + 1
        enforce_total = (p.get("enforce_total", 0) if preserve else 0) + enforce_now
        last_enforce_at = (now if enforce_now
                           else (p.get("last_enforce_at") if preserve else None))
        newmap[cid] = {
            "file": info["file"],
            "title": info["title"],
            "sha256": info["sha256"],
            "enforcer": info["enforcer"],
            "first_seen": first_seen,
            "last_evaluated": now,
            "evaluation_count": eval_count,
            "enforce_total": enforce_total,
            "last_enforce_at": last_enforce_at,
            "status": "active",
            "retired_at": None,
            "pending_selftest": cid in pending_cids,
        }

    silent = []
    for cid, p in sorted(prev.items()):
        if cid in current:
            continue
        q = dict(p)
        q["last_evaluated"] = now
        q["pending_selftest"] = False
        if p.get("status") == "retired":
            newmap[cid] = q
            continue
        if cid in retired_at:
            q["status"] = "retired"
            q["retired_at"] = retired_at[cid]
            newmap[cid] = q
            continue
        # 没有退役记录就消失：可能是误删、手改或没走 retire
        q["status"] = "missing"
        newmap[cid] = q
        silent.append(cid)
        rep.failed(
            "[ledger] 约束 %s（%s）已从规则中消失，但 %s 中没有退役记录 —— "
            "未走退役流程；请恢复规则，或执行 agentc retire %s"
            % (cid, p.get("file", "?"), RETIRE_FILE, cid),
            cid, "defect")

    # 直接 retire（此前没跑过 check、没有基线条目）也要在状态索引里留下 retired
    for cid, at in sorted(retired_at.items()):
        if cid in newmap:
            continue
        rec = last_record.get(cid) or {}
        newmap[cid] = {
            "file": os.path.basename(rec.get("rule_file", "") or ""),
            "title": "",
            "sha256": rec.get("rule_sha256", ""),
            "enforcer": "",
            "first_seen": rec.get("at") or at,
            "last_evaluated": now,
            "evaluation_count": 0,
            "enforce_total": 0,
            "last_enforce_at": None,
            "status": "retired",
            "retired_at": at,
            "pending_selftest": False,
        }

    plugins = {}
    for name, info in sorted(collect_plugins(ctx).items()):
        plugins[name] = {
            "module": info.get("module", ""),
            "sha256": info.get("sha256"),
            "pending_selftest": name in pending_plugins,
        }

    state = {
        "schema": 1,
        "updated_at": now,
        "constraints": newmap,
        "plugins": plugins,
    }
    save_state(ctx, state)

    # 约束变更记录：只记真正新增/改内容/退役后重加，自检挂起不重复记
    if not baseline:
        for cid, info in sorted(current.items()):
            p = prev.get(cid)
            if p is not None and p.get("status") in ("active", "missing") \
                    and p.get("sha256") == info["sha256"]:
                continue
            if p is None or p.get("status") == "retired":
                change = "added"
            elif p.get("status") == "missing":
                change = "restored"
            else:
                change = "modified"
            append_jsonl(ledger_path(ctx, "constraint-changes.jsonl"), {
                "at": now,
                "id": cid,
                "change": change,
                "sha256_before": (p or {}).get("sha256"),
                "sha256_after": info["sha256"],
                "provenance": info["fields"].get("provenance", ""),
            })

    silent_knowledge = _sync_knowledge(
        ctx, rep, now, knowledge_retired_at, knowledge_last_record)

    enforced_ids = sorted({f.get("constraint") for f in rep.findings
                           if f.get("kind") == "enforce" and f.get("constraint")})
    append_jsonl(ledger_path(ctx, HISTORY_FILE), {
        "at": now,
        "fail": len(rep.fail),
        "warn": len(rep.warn),
        "enforce": enforced_ids,
        "contract": CONTRACT_VERSION,
    })
    return {"baseline": baseline, "silent": silent,
            "silent_knowledge": silent_knowledge, "current": current}
