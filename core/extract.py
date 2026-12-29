#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
抽取机制 —— 调度抽取器，产出统一 schema 的事实。

本文件属于契约层机制，**不得出现任何项目名或技术栈标识**。
它通过配置了解项目，通过抽取器接口了解技术栈，自身不做任何假设。

事实层只有本文件（及其调用的抽取器）能写。见 CHARTER.md §6。

用法：
    python core/extract.py <project.json>
    python core/extract.py <project.json> --out <目录>   # 写到指定目录（漂移比对用，不触碰事实层）
"""

import importlib
import importlib.util
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import console  # noqa: E402  路径要在 sys.path 设好之后才能 import
from core.context import SCHEMA_VERSION, build_context  # noqa: E402

# 输出切到 UTF-8：stdout 是管道时 Python 按 locale 编码，中文会崩
console.enable_utf8_output()


class ExtractError(Exception):
    """抽取失败。机制捕获后记录并继续，不中断其他抽取器。"""


class Context:
    """传给抽取器的上下文。

    抽取器通过它访问文件、读取配置、记录警告。
    抽取器不直接接触机制内部状态。
    """

    def __init__(self, project_root, scope_root, options, adapter_name):
        self.project_root = project_root
        self.scope_root = scope_root
        self.options = options or {}
        self.adapter_name = adapter_name
        self.warnings = []

    # ---- 文件访问（路径统一相对项目根，抽取器不自行拼接绝对路径）----

    def path(self, *parts):
        """相对项目根拼绝对路径。"""
        return os.path.join(self.project_root, *parts)

    def scope_path(self, *parts):
        """相对当前代码区根拼绝对路径。"""
        return os.path.join(self.scope_root, *parts)

    def read(self, path):
        """读取文本，失败返回空串（不抛异常，由调用方判断）。

        用 utf-8-sig：带 BOM 的源文件按 utf-8 读会把 \ufeff 留在首行，
        行首锚定的正则（package / import / 注解）会全部匹配失败——
        抽取结果静默变空，而不是报错。
        """
        try:
            with open(path, encoding="utf-8-sig", errors="ignore") as f:
                return f.read()
        except OSError:
            return ""

    def walk(self, subdir="", ext=None, skip_dirs=()):
        """遍历代码区内的文件。

        ext: 只返回这些后缀（如 ('.ext',)）；None 表示全部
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
        """转成相对项目根的路径（事实里存相对路径，保证可移植）。

        分隔符统一成 `/`：事实层是要提交进 git 的，同一份代码在 Windows
        上算出来是 `src\\api.py`、在 macOS 上是 `src/api.py`——两份事实
        会让漂移检查误报"内容变化"。事实里存的是路径，不是文件名，
        用与平台无关的写法才对。
        """
        try:
            rel = os.path.relpath(path, self.project_root)
        except ValueError:
            return path
        return rel.replace(os.sep, "/")

    def warn(self, msg):
        self.warnings.append(msg)

    # ---- 选项读取（带默认值，缺配置不崩）----

    def opt(self, key, default=None):
        return self.options.get(key, default)


def load_extractors(project_dir=None):
    """发现抽取器模块。

    两处来源：
    - 契约层 extractors/：内置的、认识某个技术栈的抽取器
    - 项目层 checks 同级目录：项目自带的抽取器（在 project.json 的
      extractors 数组里登记）

    项目自带抽取器是为了避免"某个项目需要特殊抽取就得改契约层"——
    项目语义属于项目层。

    抽取器必须暴露：
        NAME        抽取器名，与配置中的 name 对应
        extract(ctx) -> list[dict]   返回符合 schema 的事实文档
    """
    here = os.path.dirname(os.path.abspath(__file__))
    adir = os.path.join(os.path.dirname(here), "extractors")
    found = {}
    if os.path.isdir(adir):
        for fn in sorted(os.listdir(adir)):
            if not fn.endswith(".py") or fn.startswith("_"):
                continue
            modname = "extractors." + fn[:-3]
            try:
                mod = importlib.import_module(modname)
            except Exception as e:  # 抽取器加载失败不应拖垮引擎
                print("  [跳过] 抽取器 %s 加载失败: %s" % (fn, e))
                continue
            if hasattr(mod, "NAME") and hasattr(mod, "extract"):
                found[mod.NAME] = mod
    return found


def load_project_extractors(ctx_cfg):
    """加载项目层登记的抽取器。

    配置（项目层 project.json）：
        "extractors": [
          { "name": "my_extractor", "module": "extractors/my_extractor.py" }
        ]
    """
    found = {}
    for spec in ctx_cfg.get("extractors", []) or []:
        rel = spec.get("module")
        if not rel:
            continue
        path = os.path.join(ctx_cfg["config_dir"], rel)
        if not os.path.isfile(path):
            print("  [跳过] 项目层抽取器不存在：%s" % rel)
            continue
        name = spec.get("name") or os.path.splitext(os.path.basename(path))[0]
        try:
            mspec = importlib.util.spec_from_file_location("proj_extractor_" + name, path)
            mod = importlib.util.module_from_spec(mspec)
            mspec.loader.exec_module(mod)
        except Exception as e:
            print("  [跳过] 项目层抽取器 %s 加载失败: %s" % (rel, e))
            continue
        if hasattr(mod, "NAME") and hasattr(mod, "extract"):
            found[mod.NAME] = mod
        else:
            found[name] = mod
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
        print("用法: python core/extract.py <project.json>")
        return 2

    ctx_cfg = build_context(sys.argv[1])
    project_root = ctx_cfg["project_root"]
    facts_dir = ctx_cfg["facts_dir"]
    # 只读比对：把重算结果写到临时目录，check 不再写回事实层
    out_override = None
    if len(sys.argv) >= 4 and sys.argv[2] == "--out":
        out_override = os.path.abspath(sys.argv[3])
        os.makedirs(out_override, exist_ok=True)
        facts_dir = out_override

    extractors = load_extractors()
    extractors.update(load_project_extractors(ctx_cfg))
    if not extractors:
        print("ERROR: 未发现任何抽取器（extractors/ 目录为空或全部加载失败）")
        return 1

    print("项目: %s" % ctx_cfg.get("name", project_root))
    print("根目录: %s" % project_root)
    print("抽取器: %s" % ", ".join(sorted(extractors)))
    print()

    total_docs = 0
    total_items = 0
    failures = []
    written = set()

    for entry in ctx_cfg.get("adapters", []):
        name = entry["name"]
        if name not in extractors:
            failures.append("配置要求的抽取器 %s 未找到" % name)
            continue
        mod = extractors[name]
        scope = entry.get("scope", name)
        scope_root = os.path.abspath(os.path.join(project_root, entry["root"]))
        if not os.path.isdir(scope_root):
            failures.append("抽取器 %s 的代码区不存在: %s" % (name, scope_root))
            continue

        ctx = Context(project_root, scope_root, entry.get("options"), name)
        print("[%s] 代码区 %s" % (name, os.path.relpath(scope_root, project_root)))
        t0 = time.time()
        try:
            docs = mod.extract(ctx)
        except Exception as e:
            failures.append("抽取器 %s 执行失败: %s" % (name, e))
            continue
        if not isinstance(docs, list):
            failures.append("抽取器 %s 的 extract 必须返回 list" % name)
            continue

        for doc in docs:
            doc.setdefault("schema_version", SCHEMA_VERSION)
            doc.setdefault("adapter", name)
            errs = validate(doc)
            if errs:
                failures.append("抽取器 %s 产出不合规: %s" % (name, "; ".join(errs)))
                continue
            p = write_doc(facts_dir, doc, name)
            written.add(os.path.abspath(p))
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

    if out_override:
        return 0
    orphans = _clean_orphans(facts_dir, written)
    if orphans:
        print()
        print("清理孤儿事实 %d 份：%s" % (len(orphans), ", ".join(orphans)))
    return 0


def _clean_orphans(facts_dir, written):
    """删除"上次产出、这次没产出"的事实文件。

    例如从配置里删掉一个抽取器，它的旧事实不该永久残留而不报错。

    不按文件名猜，按内容判定：带 adapter 与 schema_version 的才是抽取器产物，
    插件写的台账（契约不一致、子仓漂移）不会被误删。
    只在本次抽取全部成功时调用——一次失败不该把事实层清空。
    """
    out = []
    if not os.path.isdir(facts_dir):
        return out
    for fn in sorted(os.listdir(facts_dir)):
        if not fn.endswith(".json"):
            continue
        path = os.path.abspath(os.path.join(facts_dir, fn))
        if path in written:
            continue
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("adapter") and doc.get("schema_version"):
            os.remove(path)
            out.append(fn)
    return out


if __name__ == "__main__":
    sys.exit(main())
