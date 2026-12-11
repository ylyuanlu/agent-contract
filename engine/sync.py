#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L1 同步引擎 —— 把真源投影到各平台加载点。

本文件属于 L1 机制层，**不得出现任何项目名或技术栈标识**。
真源与加载点位置、入口文件映射、跳过清单，全部来自配置。

用法：
    python3 engine/sync.py <project-config.json>           # 同步
    python3 engine/sync.py <project-config.json> --check   # 只检查
"""

import hashlib
import json
import os
import shutil
import sys


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def build_pairs(project_root, cfg):
    """构造 (真源相对路径, 加载点相对路径) 列表。

    配置项：
        sync:
          sources:
            - { dir: "rules",  ext: ".md",  target: ".trae/rules" }
            - { dir: "skills", ext: ".md",  target: ".trae/skills", recursive: true }
          entry_map:  { "rules/_entry.md": ".trae/rules/00-workspace.md" }
          skip:       ["lessons.md"]
    """
    spec = cfg.get("sync") or {}
    skip = set(spec.get("skip", []))
    entry_map = spec.get("entry_map", {})
    pairs = []

    for src in spec.get("sources", []):
        d = os.path.join(project_root, src["dir"])
        if not os.path.isdir(d):
            continue
        ext = src.get("ext", ".md")
        target = src["target"]
        if src.get("recursive"):
            for dp, _, files in os.walk(d):
                for fn in sorted(files):
                    if not fn.endswith(ext) or fn in skip:
                        continue
                    rel = os.path.relpath(os.path.join(dp, fn), project_root)
                    sub = os.path.relpath(dp, d)
                    tgt = os.path.join(target, sub, fn) if sub != "." \
                        else os.path.join(target, fn)
                    pairs.append((rel.replace(os.sep, "/"), tgt.replace(os.sep, "/")))
        else:
            for fn in sorted(os.listdir(d)):
                if not fn.endswith(ext) or fn in skip:
                    continue
                pairs.append((os.path.join(src["dir"], fn).replace(os.sep, "/"),
                              os.path.join(target, fn).replace(os.sep, "/")))

    # 入口文件单独映射（它常需要改名，如 _entry.md -> 00-workspace.md）
    mapped_sources = {s for s, _ in pairs}
    for src_rel, dst_rel in entry_map.items():
        if src_rel in mapped_sources:
            pairs = [(s, d) for s, d in pairs if s != src_rel]
        pairs.append((src_rel, dst_rel))

    return pairs


def main():
    if len(sys.argv) < 2:
        print("用法: python3 engine/sync.py <project-config.json> [--check]")
        return 2
    check_only = "--check" in sys.argv
    cfg_path = os.path.abspath(sys.argv[1])
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)

    project_root = os.path.dirname(cfg_path)
    if "root" in cfg:
        project_root = os.path.abspath(os.path.join(project_root, cfg["root"]))

    manifest_path = os.path.join(project_root, cfg.get("facts_dir", "facts"),
                                 "sync-manifest.json")
    pairs = build_pairs(project_root, cfg)
    if not pairs:
        print("没有可同步的文件（检查 sync.sources 配置）")
        return 0

    manifest = {}
    changed = []
    for src_rel, dst_rel in pairs:
        src = os.path.join(project_root, src_rel)
        if not os.path.isfile(src):
            continue
        h = sha256(src)
        manifest[dst_rel] = {"source": src_rel, "sha256": h}
        dst = os.path.join(project_root, dst_rel)
        if not os.path.isfile(dst) or sha256(dst) != h:
            changed.append((src_rel, dst_rel))
            if not check_only:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)

    if not check_only:
        # 清理加载点上已不存在于真源的陈旧文件
        for src in (cfg.get("sync") or {}).get("sources", []):
            tdir = os.path.join(project_root, src["target"])
            if not os.path.isdir(tdir):
                continue
            for dp, _, files in os.walk(tdir, topdown=False):
                for fn in files:
                    p = os.path.join(dp, fn)
                    relp = os.path.relpath(p, project_root).replace(os.sep, "/")
                    if relp not in manifest:
                        os.remove(p)
                        print("  清理陈旧文件 %s" % relp)

    os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")

    if check_only:
        if changed:
            print("以下加载点与真源不一致（需运行同步）：")
            for s, d in changed:
                print("  %s -> %s" % (s, d))
            return 1
        print("加载点与真源一致（%d 个文件）" % len(manifest))
        return 0

    print("已同步 %d 个文件" % len(manifest))
    for s, d in changed:
        print("  更新 %s -> %s" % (s, d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
