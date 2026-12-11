#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
受保护路径 —— 基线之外不许动，或动了必须留证据。

"框架只读项目"如果只写在文档里，就是一句愿望。本模块把它变成可执行的：
先记一次基线，之后任何改动都要报出来。

配置（项目层 project.json）：
    protected:
      baseline: "ledger/protected-baseline.json"
      exclude: ["node_modules", ".git", "target", "build", "dist", "__pycache__"]
      paths:
        - { pattern: "vendor/**",        mode: "readonly", reason: "第三方代码，只读" }
        - { pattern: "db/migrations/**", mode: "evidence", reason: "改表必须补迁移说明" }

    mode=readonly  改动即阻断
    mode=evidence  改动只警告，但要求补证据

基线由 `cli.py protect` 建立，是明确的人工动作，不会自动刷新。
"""

import fnmatch
import hashlib
import json
import os

DEFAULT_EXCLUDE = ("node_modules", ".git", "target", "build", "dist", "out",
                   "__pycache__", "venv", ".venv")


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _specs(ctx):
    return (ctx.get("protected") or {}).get("paths") or []


def _baseline_path(ctx):
    cfg = ctx.get("protected") or {}
    return os.path.join(ctx["config_dir"],
                        cfg.get("baseline", "ledger/protected-baseline.json"))


def snapshot(ctx):
    """对命中受保护模式的现有文件算指纹。"""
    specs = _specs(ctx)
    if not specs:
        return {}
    exclude = set((ctx.get("protected") or {}).get("exclude") or DEFAULT_EXCLUDE)
    root = ctx["project_root"]
    patterns = [s["pattern"] for s in specs]
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in exclude]
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if not any(fnmatch.fnmatch(rel, p) for p in patterns):
                continue
            try:
                out[rel] = _sha(full)
            except OSError:
                continue
    return out


def freeze(ctx):
    """建立基线，返回 (基线路径, 文件数)。"""
    snap = snapshot(ctx)
    path = _baseline_path(ctx)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"note": "受保护路径基线，由 cli.py protect 生成",
                   "files": snap}, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return path, len(snap)


def _mode_of(ctx, rel):
    for spec in _specs(ctx):
        if fnmatch.fnmatch(rel, spec["pattern"]):
            return spec.get("mode", "readonly")
    return "readonly"


def run(ctx, rep):
    if not ctx.get("protected"):
        rep.skipped("[protected] 未配置 protected，跳过受保护路径检查")
        return
    if not _specs(ctx):
        rep.skipped("[protected] protected.paths 为空，跳过")
        return

    path = _baseline_path(ctx)
    if not os.path.isfile(path):
        rep.failed("[protected] 受保护路径未建立基线（运行 cli.py protect）")
        return

    try:
        with open(path, encoding="utf-8") as f:
            old = (json.load(f) or {}).get("files") or {}
    except (OSError, ValueError):
        rep.failed("[protected] 基线文件损坏：%s" % path)
        return

    new = snapshot(ctx)
    groups = (
        ("修改", [r for r in new if r in old and new[r] != old[r]]),
        ("新增", [r for r in new if r not in old]),
        ("删除", [r for r in old if r not in new]),
    )

    dirty = 0
    for label, files in groups:
        for rel in sorted(files):
            dirty += 1
            msg = "[protected] 受保护文件%s：%s" % (label, rel)
            if _mode_of(ctx, rel) == "readonly":
                rep.failed(msg)
            else:
                rep.warning(msg + "（该路径要求补证据）")

    if not dirty:
        rep.passed("[protected] %d 个受保护文件未改动" % len(new))
