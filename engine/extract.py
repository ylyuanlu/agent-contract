#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
L1 抽取引擎 —— 调度适配器，产出统一 schema 的事实。

本文件属于 L1 机制层，**不得出现任何项目名或技术栈标识**。
它通过配置了解项目，通过适配器接口了解技术栈，自身不做任何假设。

用法：
    python3 engine/extract.py <project-config.json>
"""

import importlib
import json
import os
import sys
import time

SCHEMA_VERSION = "1.0"
ENGINE_VERSION = "1.0.0"


class ExtractError(Exception):
    """抽取失败。引擎捕获后记录并继续，不中断其他适配器。"""


class Context:
    """传给适配器的上下文。

    适配器通过它访问文件、读取配置、记录警告。
    适配器不直接接触引擎内部状态。
    """

    def __init__(self, project_root, scope_root, options, adapter_name):
        self.project_root = project_root
        self.scope_root = scope_root
        self.options = options or {}
        self.adapter_name = adapter_name
        self.warnings = []

    # ---- 文件访问（路径统一相对项目根，适配器不自行拼接绝对路径）----

    def path(self, *parts):
        """相对项目根拼绝对路径。"""
        return os.path.join(self.project_root, *parts)

    def scope_path(self, *parts):
        """相对当前代码区根拼绝对路径。"""
        return os.path.join(self.scope_root, *parts)

    def read(self, path):
        """读取文本，失败返回空串（不抛异常，由调用方判断）。"""
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                return f.read()
        except OSError:
            return ""

    def walk(self, subdir="", ext=None, skip_dirs=()):
        """遍历代码区内的文件。

        ext: 只返回这些后缀（如 ('.java',)）；None 表示全部
        skip_dirs: 跳过的目录名（如 ('node_modules', '.git')）
        """
        root = self.scope_path(subdir) if subdir else self.scope_root
        skip = set(skip_dirs)
        for dirpath, dirnames, files in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip]
            for fn in sorted(files):
                if ext is None or fn.endswith(tuple(ext)):
                    yield os.path.join(dirpath, fn)

    def rel(self, path):
        """转成相对项目根的路径（事实里存相对路径，保证可移植）。"""
        try:
            return os.path.relpath(path, self.project_root)
        except ValueError:
            return path

    def warn(self, msg):
        self.warnings.append(msg)

    # ---- 选项读取（带默认值，缺配置不崩）----

    def opt(self, key, default=None):
        return self.options.get(key, default)


def load_adapters():
    """发现 adapters/ 下的适配器模块。

    适配器必须暴露：
        NAME        适配器名，与配置中的 name 对应
        extract(ctx) -> list[dict]   返回符合 schema 的事实文档
    """
    here = os.path.dirname(os.path.abspath(__file__))
    adir = os.path.join(os.path.dirname(here), "adapters")
    found = {}
    if not os.path.isdir(adir):
        return found
    sys.path.insert(0, os.path.dirname(here))
    for fn in sorted(os.listdir(adir)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        modname = "adapters." + fn[:-3]
        try:
            mod = importlib.import_module(modname)
        except Exception as e:  # 适配器加载失败不应拖垮引擎
            print("  [跳过] 适配器 %s 加载失败: %s" % (fn, e))
            continue
        if hasattr(mod, "NAME") and hasattr(mod, "extract"):
            found[mod.NAME] = mod
    return found


def validate(doc):
    """轻量 schema 校验（不引入第三方依赖）。

    只检查引擎自己依赖的字段，避免适配器产出引擎无法消费的东西。
    """
    errs = []
    for k in ("schema_version", "adapter", "kind", "items"):
        if k not in doc:
            errs.append("缺少必需字段 %s" % k)
    if doc.get("schema_version") != SCHEMA_VERSION:
        errs.append("schema_version 必须是 %s，实际 %r" % (SCHEMA_VERSION, doc.get("schema_version")))
    if not isinstance(doc.get("items"), list):
        errs.append("items 必须是数组")
    return errs


def write_doc(facts_dir, doc, name_hint):
    """写事实文件。文件名由 kind + scope 决定，保证稳定可重算。"""
    os.makedirs(facts_dir, exist_ok=True)
    scope = doc.get("scope")
    stem = "%s-%s" % (scope, doc["kind"]) if scope else doc["kind"]
    path = os.path.join(facts_dir, stem + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    return path


def main():
    if len(sys.argv) < 2:
        print("用法: python3 engine/extract.py <project-config.json>")
        return 2

    cfg_path = os.path.abspath(sys.argv[1])
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)

    project_root = os.path.dirname(cfg_path)
    if "root" in cfg:
        project_root = os.path.abspath(os.path.join(project_root, cfg["root"]))
    facts_dir = os.path.join(project_root, cfg.get("facts_dir", "facts"))

    adapters = load_adapters()
    if not adapters:
        print("ERROR: 未发现任何适配器（adapters/ 目录为空或全部加载失败）")
        return 1

    print("项目: %s" % cfg.get("name", project_root))
    print("根目录: %s" % project_root)
    print("适配器: %s" % ", ".join(sorted(adapters)))
    print()

    total_docs = 0
    total_items = 0
    failures = []

    for entry in cfg.get("adapters", []):
        name = entry["name"]
        if name not in adapters:
            failures.append("配置要求的适配器 %s 未找到" % name)
            continue
        mod = adapters[name]
        scope = entry.get("scope", name)
        scope_root = os.path.abspath(os.path.join(project_root, entry["root"]))
        if not os.path.isdir(scope_root):
            failures.append("适配器 %s 的代码区不存在: %s" % (name, scope_root))
            continue

        ctx = Context(project_root, scope_root, entry.get("options"), name)
        print("[%s] 代码区 %s" % (name, os.path.relpath(scope_root, project_root)))
        t0 = time.time()
        try:
            docs = mod.extract(ctx)
        except Exception as e:
            failures.append("适配器 %s 执行失败: %s" % (name, e))
            continue
        if not isinstance(docs, list):
            failures.append("适配器 %s 的 extract 必须返回 list" % name)
            continue

        for doc in docs:
            doc.setdefault("schema_version", SCHEMA_VERSION)
            doc.setdefault("adapter", name)
            errs = validate(doc)
            if errs:
                failures.append("适配器 %s 产出不合规: %s" % (name, "; ".join(errs)))
                continue
            p = write_doc(facts_dir, doc, name)
            n = len(doc["items"])
            total_docs += 1
            total_items += n
            print("    %-28s %6d 条" % (os.path.basename(p), n))

        for w in ctx.warnings:
            print("    [警告] %s" % w)
        print("    耗时 %.1fs" % (time.time() - t0))

    print()
    print("共 %d 份事实，%d 条记录" % (total_docs, total_items))
    if failures:
        print()
        print("失败 %d 项：" % len(failures))
        for f in failures:
            print("  - %s" % f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
